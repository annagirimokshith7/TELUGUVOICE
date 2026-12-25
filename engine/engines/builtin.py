"""``builtin`` engine — the deterministic offline formant synthesizer.

Wraps the original TELUGUVOICE formant core (G2P + resonator bank).
It is always available, needs no network and no dependencies, and is the
final fallback of the auto chain.  Telugu only; quality is intentionally
marked STANDARD (robotic by design, instant and bit-reproducible).
"""

from __future__ import annotations

from engine.engines import SynthesisResult, TTSEngine, TIER_STANDARD, VoiceInfo


class BuiltinFormantEngine(TTSEngine):
    """Offline formant synthesis for Telugu (always available)."""

    name = "builtin"
    title = "Offline formant synthesizer (instant, no deps)"
    tier = TIER_STANDARD
    offline = True
    languages = frozenset({"te"})

    def voices(self, language: str) -> list[VoiceInfo]:
        return [
            VoiceInfo(
                id="formant",
                name="Formant synth",
                language="te",
                gender="neutral",
                description="Deterministic offline synthesis (robotic by design)",
            )
        ]

    def synthesize(
        self,
        text: str,
        language: str,
        voice: str | None = None,
        rate: float = 1.0,
        **kwargs,
    ) -> SynthesisResult:
        from engine import to_phones
        from engine.languages import get
        from engine.synth import synthesize as formant_synthesize

        lang = get(language)
        if lang.code != "te":
            raise ValueError(f"builtin engine supports Telugu only, got {lang.code!r}")
        phones, _warnings = to_phones(text)
        if all(phone["type"] == "pause" for phone in phones):
            raise ValueError("text must contain pronounceable content")
        clamped = min(1.5, max(0.5, float(rate)))
        samples = formant_synthesize(phones, rate=clamped)
        return self._wav_result(
            samples,
            22050,
            voice or "formant",
            "te",
            meta={"kind": "formant", "phones": len(phones)},
        )


ENGINE = BuiltinFormantEngine()
