"""GPU / device management for local neural inference.

Written for laptop-class GPUs such as the NVIDIA GeForce RTX 4050
(6 GB VRAM): auto-detects CUDA > MPS > CPU, selects fp16 on accelerated
devices, and reports VRAM so the engine layer can make model-size
decisions.  ``torch`` is an optional dependency — every helper degrades
gracefully when it is absent, and the offline engines never need it.
"""

from __future__ import annotations

import functools
from typing import Any


def torch_available() -> bool:
    """True when ``torch`` is importable."""
    try:
        import torch  # noqa: F401
    except ImportError:
        return False
    return True


def _torch():
    """Import torch or raise a clear RuntimeError."""
    try:
        import torch
    except ImportError as error:  # pragma: no cover - env dependent
        raise RuntimeError(
            "PyTorch is not installed — install the 'gpu' extra "
            "(see docs/GPU.md): pip install torch"
        ) from error
    return torch


def prepare_torch():
    """Import torch, apply version-compat shims, and return the module.

    TorchScript was removed in torch >= 2.16 while some transformers
    modules still decorate functions with ``@torch.jit.script``; for
    inference-only use the decorator is a pure optimization annotation,
    so a pass-through shim keeps those imports working.
    """
    torch = _torch()
    if not hasattr(torch.jit, "script"):
        torch.jit.script = lambda fn: fn  # type: ignore[attr-defined]
    return torch


def best_device() -> str:
    """Best available torch device: ``cuda`` > ``mps`` > ``cpu``."""
    if not torch_available():
        return "cpu"
    torch = _torch()
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def best_dtype() -> str:
    """Recommended dtype name: fp16 on GPU/MPS (speed, half the VRAM), fp32 on CPU."""
    return "float16" if best_device() in ("cuda", "mps") else "float32"


def gpu_name() -> str | None:
    """Human-readable GPU name, or ``None``."""
    if not torch_available() or best_device() != "cuda":
        return None
    torch = _torch()
    try:
        return torch.cuda.get_device_name(0)
    except Exception:  # pragma: no cover - driver dependent
        return None


def _vram_bytes(which: str) -> int | None:
    """Total or free VRAM in bytes on CUDA devices, else ``None``."""
    if not torch_available() or best_device() != "cuda":
        return None
    torch = _torch()
    try:
        props = torch.cuda.get_device_properties(0)
        if which == "total":
            return int(props.total_memory)
        free, _total = torch.cuda.mem_get_info()
        return int(free)
    except Exception:  # pragma: no cover - driver dependent
        return None


def vram_total_gb() -> float | None:
    """Total VRAM in GiB (CUDA only), e.g. 6.0 on an RTX 4050 laptop."""
    total = _vram_bytes("total")
    return round(total / 1024**3, 2) if total else None


def vram_free_gb() -> float | None:
    """Free VRAM in GiB (CUDA only)."""
    free = _vram_bytes("free")
    return round(free / 1024**3, 2) if free else None


def fits_in_vram(needed_gb: float) -> bool:
    """True when ``needed_gb`` plausibly fits the current device.

    Conservative: on non-CUDA devices the answer is True (CPU/MPS use
    shared memory and simply run slower).
    """
    free = vram_free_gb()
    if free is None:
        return True
    return needed_gb <= free + 0.25


def clear_gpu_cache() -> None:
    """Release cached CUDA blocks (call after unloading big models)."""
    if torch_available() and best_device() == "cuda":
        try:
            _torch().cuda.empty_cache()
        except Exception:  # pragma: no cover
            pass


def describe() -> dict[str, Any]:
    """Machine-readable environment report (used by /api/gpu and doctor)."""
    return {
        "torch_installed": torch_available(),
        "device": best_device(),
        "dtype": best_dtype(),
        "gpu": gpu_name(),
        "vram_total_gb": vram_total_gb(),
        "vram_free_gb": vram_free_gb(),
    }
