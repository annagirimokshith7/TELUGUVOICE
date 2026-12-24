"""Canonical 16-bit PCM WAV output for TELUGUVOICE.

Writes the 44-byte canonical RIFF header (RIFF/WAVE, single 16-byte
``fmt `` chunk, PCM, mono, 22050 Hz, 16-bit little-endian) and validates
that layout strictly, raising :class:`ValueError` on malformed data.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path
from typing import Sequence, Union

from engine.phones import SAMPLE_RATE

#: ``<4sI4s4sIHHIIHH4sI`` -> RIFF size, WAVE, "fmt ", 16, PCM, 1 ch, rate,
#: byte rate, block align, 16 bits, "data", data size.
_HEADER = struct.Struct("<4sI4s4sIHHIIHH4sI")
#: fmt payload: chunk size (I), audio format (H), channels (H), sample
#: rate (I), byte rate (I), block align (H), bits (H).
_FMT_FIELDS = struct.Struct("<IHHIIHH")


def _to_int16(samples: Sequence[float]) -> list[int]:
    """Map float samples in [-1, 1] (clamped) to int16 values."""
    values: list[int] = []
    for s in samples:
        if s < -1.0:
            s = -1.0
        elif s > 1.0:
            s = 1.0
        values.append(int(round(s * 32767)))
    return values


def write_wav(
    samples: Sequence[float],
    path: Union[str, os.PathLike[str], None] = None,
    sample_rate: int = SAMPLE_RATE,
) -> bytes:
    """Encode ``samples`` as a canonical 16-bit PCM WAV.

    Returns the complete WAV file as bytes; when ``path`` is given the
    same bytes are also written to that file (parent directories are
    created as needed).
    """
    values = _to_int16(samples)
    data = struct.pack(f"<{len(values)}h", *values)
    channels = 1
    bits = 16
    block_align = channels * bits // 8
    header = _HEADER.pack(
        b"RIFF",
        36 + len(data),
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM
        channels,
        sample_rate,
        sample_rate * block_align,
        block_align,
        bits,
        b"data",
        len(data),
    )
    wav = header + data
    if path is not None:
        target = Path(path)
        if not target.parent.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(wav)
    return wav


def validate_wav(data: Union[bytes, bytearray, memoryview]) -> dict[str, Union[int, float]]:
    """Validate a canonical 44-byte PCM WAV and return its metadata.

    Returns a dict with ``sample_rate``, ``channels``, ``bits``,
    ``duration`` (seconds) and ``frames``.  Raises :class:`ValueError`
    for anything that is not a structurally valid canonical WAV file.
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ValueError("WAV data must be a bytes-like object")
    if len(data) < 44:
        raise ValueError("WAV data too short for a 44-byte canonical header")
    if bytes(data[0:4]) != b"RIFF":
        raise ValueError("missing RIFF magic")
    if bytes(data[8:12]) != b"WAVE":
        raise ValueError("missing WAVE magic")
    if bytes(data[12:16]) != b"fmt ":
        raise ValueError("missing fmt chunk")
    fmt_size, audio_format, channels, sample_rate, byte_rate, block_align, bits = _FMT_FIELDS.unpack_from(
        data, 16
    )
    if fmt_size != 16:
        raise ValueError("non-canonical fmt chunk size")
    if audio_format != 1:
        raise ValueError("only PCM (audio format 1) is supported")
    if channels < 1:
        raise ValueError("invalid channel count")
    if sample_rate < 1:
        raise ValueError("invalid sample rate")
    if bits < 8 or bits % 8 != 0:
        raise ValueError("invalid bit depth")
    if block_align != channels * bits // 8:
        raise ValueError("inconsistent block alignment")
    if byte_rate != sample_rate * channels * bits // 8:
        raise ValueError("inconsistent byte rate")
    if bytes(data[36:40]) != b"data":
        raise ValueError("missing data chunk")
    riff_size = struct.unpack_from("<I", data, 4)[0]
    data_size = struct.unpack_from("<I", data, 40)[0]
    if riff_size != len(data) - 8:
        raise ValueError("RIFF chunk size does not match payload")
    if data_size != len(data) - 44:
        raise ValueError("data chunk size does not match payload")
    frames = data_size // block_align
    return {
        "sample_rate": sample_rate,
        "channels": channels,
        "bits": bits,
        "duration": frames / sample_rate,
        "frames": frames,
    }
