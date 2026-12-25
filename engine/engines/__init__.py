"""Multi-engine TTS core: engine API, registry and result types.

Every engine implements :class:`TTSEngine` and produces a
:class:`SynthesisResult` carrying ready-to-write audio bytes (canonical
16-bit PCM WAV for local engines, MP3 for the streaming ``edge``
engine).  The registry is populated lazily by :func:`register_default`
so that importing this package never pulls in torch.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from engine.wav import write_wav

#: Quality tiers (higher is better); used for auto-selection ranking.
TIER_EXPERIMENTAL = 1
TIER_STANDARD = 2
TIER_HIGH = 3
TIER_PREMIUM = 4


class TTSEngineError(RuntimeError):
    """Raised when an engine cannot synthesize (missing deps, bad voice...)."""


@dataclass(frozen=True)
class VoiceInfo:
    """One voice offered by an engine for a language."""

    id: str
    name: str
    language: str
    gender: str = "unknown"
    description: str = ""


@dataclass
class SynthesisResult:
    """Audio bytes plus metadata about how they were produced."""

    audio: bytes
    sample_rate: int
    fmt: str  # "wav" | "mp3"
    engine: str
    voice: str
    language: str
    meta: dict = field(default_factory=dict)

    @property
    def extension(self) -> str:
        return "wav" if self.fmt == "wav" else "mp3"


class TTSEngine(ABC):
    """Base class for all synthesis engines."""

    name: str = ""
    title: str = ""
    tier: int = TIER_STANDARD
    offline: bool = False          # works with no network at all
    needs_gpu: bool = False        # meaningful only with a real GPU
    languages: frozenset[str] = frozenset()

    # ------------------------------------------------------------------
    # Hooks
    # ------------------------------------------------------------------
    def available(self) -> bool:
        """True when the engine's dependencies are importable."""
        return True

    def voices(self, language: str) -> list[VoiceInfo]:
        """Voices offered for ``language`` (default: one anonymous voice)."""
        return [VoiceInfo(id="default", name="Default", language=language)]

    @abstractmethod
    def synthesize(
        self,
        text: str,
        language: str,
        voice: str | None = None,
        rate: float = 1.0,
        **kwargs,
    ) -> SynthesisResult:
        """Synthesize ``text`` and return a :class:`SynthesisResult`."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def supports(self, language: str) -> bool:
        from engine.languages import normalize_code

        try:
            code = normalize_code(language)
        except ValueError:
            return False
        return code in self.languages

    def _wav_result(
        self,
        samples,
        sample_rate: int,
        voice: str,
        language: str,
        meta: dict | None = None,
    ) -> SynthesisResult:
        """Pack float samples ([-1, 1]) as canonical WAV bytes."""
        audio = write_wav(samples, sample_rate=sample_rate)
        return SynthesisResult(
            audio=audio,
            sample_rate=sample_rate,
            fmt="wav",
            engine=self.name,
            voice=voice,
            language=language,
            meta=meta or {},
        )


class EngineRegistry:
    """Name-keyed registry with quality-ranked selection helpers."""

    def __init__(self) -> None:
        self._engines: dict[str, TTSEngine] = {}

    def register(self, engine: TTSEngine) -> TTSEngine:
        if not engine.name:
            raise ValueError("engine must have a name")
        self._engines[engine.name] = engine
        return engine

    def get(self, name: str) -> TTSEngine:
        try:
            return self._engines[name]
        except KeyError:
            known = ", ".join(sorted(self._engines))
            raise TTSEngineError(f"unknown engine {name!r} (known: {known})") from None

    def names(self) -> list[str]:
        return sorted(self._engines)

    def all(self) -> list[TTSEngine]:
        return [self._engines[name] for name in sorted(self._engines)]

    def available(self) -> list[TTSEngine]:
        return [engine for engine in self.all() if engine.available()]

    def ranked_for(self, language: str) -> list[TTSEngine]:
        """Engines that support ``language``, best tier first, available only."""
        usable = [
            engine
            for engine in self.all()
            if engine.supports(language)
            and engine.available()
            and engine.voices(language)
        ]
        return sorted(usable, key=lambda engine: (-engine.tier, engine.name))


REGISTRY = EngineRegistry()
_REGISTERED = False


def register_default() -> EngineRegistry:
    """Import and register every bundled engine exactly once."""
    global _REGISTERED
    if _REGISTERED:
        return REGISTRY
    from engine.engines import builtin, edge, indicf5, kokoro, mms, omnivoice

    for module in (builtin, edge, mms, kokoro, indicf5, omnivoice):
        REGISTRY.register(module.ENGINE)
    _REGISTERED = True
    return REGISTRY
