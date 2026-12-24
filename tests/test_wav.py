"""Canonical 44-byte WAV writer/validator tests."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from engine import SAMPLE_RATE, synthesize, to_phones, write_wav
from engine.wav import validate_wav

SAMPLES = [0.0, 0.5, -0.5, 1.0, -1.0, 0.25, -0.75, 0.85]


def test_header_is_canonical_44_byte() -> None:
    wav = write_wav(SAMPLES)
    assert len(wav) == 44 + 2 * len(SAMPLES)
    assert wav[0:4] == b"RIFF"
    assert struct.unpack("<I", wav[4:8])[0] == len(wav) - 8
    assert wav[8:12] == b"WAVE"
    assert wav[12:16] == b"fmt "
    assert struct.unpack("<I", wav[16:20])[0] == 16
    # PCM, 1 channel, 22050 Hz, 44100 byte/s, block align 2, 16 bits.
    assert struct.unpack("<HHIIHH", wav[20:36]) == (1, 1, 22050, 44100, 2, 16)
    assert wav[36:40] == b"data"
    assert struct.unpack("<I", wav[40:44])[0] == 2 * len(SAMPLES)


def test_int16_encoding() -> None:
    wav = write_wav(SAMPLES)
    assert struct.unpack("<8h", wav[44:]) == (
        0, 16384, -16384, 32767, -32767, 8192, -24575, 27852,
    )


def test_out_of_range_inputs_are_clamped() -> None:
    wav = write_wav([2.0, -2.0])
    assert struct.unpack("<2h", wav[44:]) == (32767, -32767)


def test_validate_roundtrip() -> None:
    info = validate_wav(write_wav(SAMPLES))
    assert info == {
        "sample_rate": 22050,
        "channels": 1,
        "bits": 16,
        "duration": 8 / 22050,
        "frames": 8,
    }


def test_validate_speech() -> None:
    samples = synthesize(to_phones("హలో")[0])
    info = validate_wav(write_wav(samples))
    assert info["sample_rate"] == SAMPLE_RATE == 22050
    assert info["channels"] == 1
    assert info["bits"] == 16
    assert info["frames"] == len(samples)
    assert info["duration"] == pytest.approx(len(samples) / 22050)


def test_write_to_file(tmp_path: Path) -> None:
    target = tmp_path / "out.wav"
    wav = write_wav(SAMPLES, path=target)
    assert target.read_bytes() == wav
    assert validate_wav(target.read_bytes())["frames"] == 8


def test_write_to_file_creates_parent_dirs(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "dir" / "out.wav"
    write_wav(SAMPLES, path=target)
    assert validate_wav(target.read_bytes())["frames"] == 8


def test_empty_samples() -> None:
    wav = write_wav([])
    assert len(wav) == 44
    assert validate_wav(wav) == {
        "sample_rate": 22050,
        "channels": 1,
        "bits": 16,
        "duration": 0.0,
        "frames": 0,
    }


def _valid() -> bytearray:
    return bytearray(write_wav(SAMPLES))


@pytest.mark.parametrize(
    "mangle",
    [
        "empty",
        "short",
        "not_bytes",
        "riff_magic",
        "wave_magic",
        "fmt_magic",
        "fmt_size",
        "not_pcm",
        "data_magic",
        "riff_size",
        "data_size",
        "zero_channels",
        "trailing_byte",
    ],
)
def test_malformed_raises(mangle: str) -> None:
    if mangle == "not_bytes":
        with pytest.raises(ValueError):
            validate_wav("not wav data")  # type: ignore[arg-type]
        return
    wav = _valid()
    if mangle == "empty":
        bad = b""
    elif mangle == "short":
        bad = bytes(wav[:40])
    else:
        if mangle == "riff_magic":
            wav[0:4] = b"RIFX"
        elif mangle == "wave_magic":
            wav[8:12] = b"WAVX"
        elif mangle == "fmt_magic":
            wav[12:16] = b"fm t"
        elif mangle == "fmt_size":
            struct.pack_into("<I", wav, 16, 18)
        elif mangle == "not_pcm":
            struct.pack_into("<H", wav, 20, 3)
        elif mangle == "data_magic":
            wav[36:40] = b"datA"
        elif mangle == "riff_size":
            struct.pack_into("<I", wav, 4, len(wav) - 9)
        elif mangle == "data_size":
            struct.pack_into("<I", wav, 40, len(wav) - 45)
        elif mangle == "zero_channels":
            struct.pack_into("<H", wav, 22, 0)
        elif mangle == "trailing_byte":
            wav.extend(b"\x00")
        bad = bytes(wav)
    with pytest.raises(ValueError):
        validate_wav(bad)
