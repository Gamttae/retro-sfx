"""WAV output, WAV reading and the measurements behind ``inspect``."""

from __future__ import annotations

import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union

from .synth import to_pcm16

PCM = 1
FLOAT = 3
EXTENSIBLE = 0xFFFE


class WavError(Exception):
    """Raised when a file is not a WAV this tool can read."""


@dataclass
class WavFile:
    path: str
    sample_rate: int
    channels: int
    bits: int
    format_code: int
    samples: List[float]
    frames: int

    @property
    def duration(self) -> float:
        return self.frames / float(self.sample_rate)

    @property
    def format_label(self) -> str:
        kind = "float" if self.format_code == FLOAT else "PCM"
        return "%d-bit %s" % (self.bits, kind)


def write_wav16(path: Union[str, Path], samples: Sequence[float], rate: int) -> int:
    """Write mono 16-bit PCM and return the number of frames written."""
    pcm = to_pcm16(samples)
    payload = struct.pack("<%dh" % len(pcm), *pcm)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(payload)
    return len(pcm)


def _decode_pcm(raw: bytes, bits: int, format_code: int) -> List[float]:
    if format_code == FLOAT:
        if bits == 32:
            count = len(raw) // 4
            return list(struct.unpack("<%df" % count, raw[: count * 4]))
        if bits == 64:
            count = len(raw) // 8
            return list(struct.unpack("<%dd" % count, raw[: count * 8]))
        raise WavError("float WAV with %d bits is not supported" % bits)
    if bits == 8:
        return [(byte - 128) / 128.0 for byte in raw]
    if bits == 16:
        count = len(raw) // 2
        return [value / 32768.0 for value in struct.unpack("<%dh" % count, raw[: count * 2])]
    if bits == 24:
        out: List[float] = []
        for index in range(0, len(raw) - 2, 3):
            value = raw[index] | (raw[index + 1] << 8) | (raw[index + 2] << 16)
            if value & 0x800000:
                value -= 0x1000000
            out.append(value / 8388608.0)
        return out
    if bits == 32:
        count = len(raw) // 4
        return [value / 2147483648.0 for value in struct.unpack("<%di" % count, raw[: count * 4])]
    raise WavError("%d-bit PCM is not supported" % bits)


def read_wav(path: Union[str, Path]) -> WavFile:
    """Read a PCM or float WAV, keeping every channel interleaved."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise WavError("cannot read %s: %s" % (path, exc.strerror or exc)) from None
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise WavError("%s is not a RIFF/WAVE file" % path)
    position = 12
    fmt_body: Optional[bytes] = None
    payload: Optional[bytes] = None
    while position + 8 <= len(data):
        chunk_id = data[position : position + 4]
        (size,) = struct.unpack("<I", data[position + 4 : position + 8])
        body = data[position + 8 : position + 8 + size]
        if chunk_id == b"fmt " and fmt_body is None:
            fmt_body = body
        elif chunk_id == b"data" and payload is None:
            payload = body
        position += 8 + size + (size & 1)
    if fmt_body is None or len(fmt_body) < 16:
        raise WavError("%s has no fmt chunk" % path)
    if payload is None:
        raise WavError("%s has no data chunk" % path)
    format_code, channels, rate, _byte_rate, block_align, bits = struct.unpack(
        "<HHIIHH", fmt_body[:16]
    )
    if format_code == EXTENSIBLE and len(fmt_body) >= 26:
        format_code = struct.unpack("<H", fmt_body[24:26])[0]
    if format_code not in (PCM, FLOAT):
        raise WavError(
            "%s uses WAV format %d; only PCM and float are supported" % (path, format_code)
        )
    if channels < 1:
        raise WavError("%s reports no channels" % path)
    samples = _decode_pcm(payload, bits, format_code)
    frame_bytes = max(block_align, 1)
    frames = len(payload) // frame_bytes if frame_bytes else len(samples) // channels
    return WavFile(
        path=str(path),
        sample_rate=rate,
        channels=channels,
        bits=bits,
        format_code=format_code,
        samples=samples,
        frames=frames,
    )


def _db(value: float) -> Optional[float]:
    if value <= 0:
        return None
    return 20.0 * math.log10(value)


def analyze(wav: WavFile) -> Dict[str, object]:
    """Peak, RMS, DC offset and clipping for a decoded WAV."""
    samples = wav.samples
    peak = max((abs(sample) for sample in samples), default=0.0)
    energy = sum(sample * sample for sample in samples)
    rms = math.sqrt(energy / len(samples)) if samples else 0.0
    dc_offsets: List[float] = []
    for channel in range(wav.channels):
        channel_samples = samples[channel :: wav.channels]
        if channel_samples:
            dc_offsets.append(sum(channel_samples) / len(channel_samples))
        else:
            dc_offsets.append(0.0)
    clipping = sum(1 for sample in samples if abs(sample) >= 0.999969)
    return {
        "format": wav.format_label,
        "sample_rate": wav.sample_rate,
        "channels": wav.channels,
        "bits": wav.bits,
        "frames": wav.frames,
        "duration": wav.duration,
        "peak": peak,
        "peak_dbfs": _db(peak),
        "rms": rms,
        "rms_dbfs": _db(rms),
        "dc_offsets": dc_offsets,
        "dc_offset": max((abs(value) for value in dc_offsets), default=0.0),
        "clipping_samples": clipping,
        "clipping_ratio": clipping / len(samples) if samples else 0.0,
    }


def format_dbfs(value: Optional[float]) -> str:
    if value is None:
        return "silent"
    return "%.1f dBFS" % value
