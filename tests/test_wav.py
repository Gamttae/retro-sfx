"""WAV reading, writing and measurement."""

import math
import struct

import pytest

from retro_sfx.wav import WavError, WavFile, analyze, format_dbfs, read_wav, write_wav16


def make_wav(pcm, rate=8000, channels=1, bits=16, format_code=1, extra_chunk=False):
    block = max(channels * bits // 8, 1)
    fmt = struct.pack("<HHIIHH", format_code, channels, rate, rate * block, block, bits)
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt
    if extra_chunk:
        payload = b"INFOname"
        chunks += b"LIST" + struct.pack("<I", len(payload)) + payload
    chunks += b"data" + struct.pack("<I", len(pcm)) + pcm
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks


def test_write_and_read_round_trip(tmp_path):
    path = tmp_path / "tone.wav"
    frames = write_wav16(path, [0.0, 0.5, -0.5, 0.25], 8000)
    wav = read_wav(path)
    assert frames == 4
    assert wav.frames == 4
    assert wav.sample_rate == 8000
    assert wav.channels == 1
    assert wav.bits == 16
    assert wav.format_label == "16-bit PCM"
    assert wav.duration == pytest.approx(4 / 8000.0)
    assert wav.samples[1] == pytest.approx(0.5, abs=1e-4)
    assert wav.samples[2] == pytest.approx(-0.5, abs=1e-4)


def test_audio_above_full_scale_is_clamped(tmp_path):
    path = tmp_path / "hot.wav"
    write_wav16(path, [2.0, -2.0], 8000)
    samples = read_wav(path).samples
    assert max(samples) <= 1.0
    assert min(samples) >= -1.0


def test_reads_eight_bit_pcm(tmp_path):
    path = tmp_path / "eight.wav"
    path.write_bytes(make_wav(bytes([128, 192, 64]), bits=8))
    samples = read_wav(path).samples
    assert samples[0] == pytest.approx(0.0)
    assert samples[1] == pytest.approx(0.5)
    assert samples[2] == pytest.approx(-0.5)


def test_reads_twenty_four_bit_pcm(tmp_path):
    path = tmp_path / "twentyfour.wav"
    raw = (0).to_bytes(3, "little") + (0x400000).to_bytes(3, "little")
    raw += ((-0x400000) & 0xFFFFFF).to_bytes(3, "little")
    path.write_bytes(make_wav(raw, bits=24))
    wav = read_wav(path)
    assert wav.bits == 24
    assert wav.format_label == "24-bit PCM"
    assert wav.samples[1] == pytest.approx(0.5, abs=1e-6)
    assert wav.samples[2] == pytest.approx(-0.5, abs=1e-6)


def test_reads_float_wav(tmp_path):
    path = tmp_path / "float.wav"
    path.write_bytes(make_wav(struct.pack("<3f", 0.0, 0.25, -0.25), bits=32, format_code=3))
    wav = read_wav(path)
    assert wav.format_label == "32-bit float"
    assert wav.samples[1] == pytest.approx(0.25)


def test_extra_chunks_are_skipped(tmp_path):
    path = tmp_path / "chunky.wav"
    path.write_bytes(make_wav(struct.pack("<2h", 0, 16384), extra_chunk=True))
    wav = read_wav(path)
    assert wav.frames == 2
    assert wav.samples[1] == pytest.approx(0.5, abs=1e-4)


def test_stereo_frames_are_counted_per_channel(tmp_path):
    path = tmp_path / "stereo.wav"
    path.write_bytes(make_wav(struct.pack("<4h", 0, 0, 16384, 0), channels=2))
    wav = read_wav(path)
    assert wav.channels == 2
    assert wav.frames == 2
    assert len(wav.samples) == 4


def test_non_wav_file_is_rejected(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("hello", encoding="utf-8")
    with pytest.raises(WavError):
        read_wav(path)


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(WavError):
        read_wav(tmp_path / "nope.wav")


def test_wav_without_data_chunk_is_rejected(tmp_path):
    path = tmp_path / "empty.wav"
    fmt = struct.pack("<HHIIHH", 1, 1, 8000, 16000, 2, 16)
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt
    path.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks)
    with pytest.raises(WavError):
        read_wav(path)


def test_unsupported_format_is_rejected(tmp_path):
    path = tmp_path / "compressed.wav"
    path.write_bytes(make_wav(b"\x00" * 8, format_code=6))
    with pytest.raises(WavError):
        read_wav(path)


def test_analyze_peak_and_rms():
    wav = WavFile(
        path="memory.wav",
        sample_rate=8000,
        channels=1,
        bits=16,
        format_code=1,
        samples=[0.5, -0.5, 0.0, 0.0],
        frames=4,
    )
    metrics = analyze(wav)
    assert metrics["peak"] == pytest.approx(0.5)
    assert metrics["peak_dbfs"] == pytest.approx(-6.0206, abs=1e-3)
    assert metrics["rms_dbfs"] == pytest.approx(-9.0309, abs=1e-3)
    assert metrics["dc_offset"] == pytest.approx(0.0)
    assert metrics["clipping_samples"] == 0


def test_analyze_clipping_and_dc_offset(tmp_path):
    path = tmp_path / "clipped.wav"
    write_wav16(path, [1.0, 1.0, 0.5, 0.5], 8000)
    metrics = analyze(read_wav(path))
    assert metrics["clipping_samples"] == 2
    assert metrics["clipping_ratio"] == pytest.approx(0.5)
    assert metrics["dc_offset"] > 0.5


def test_analyze_stereo_dc_offsets(tmp_path):
    path = tmp_path / "stereo.wav"
    path.write_bytes(make_wav(struct.pack("<4h", 16384, 0, 16384, 0), channels=2))
    metrics = analyze(read_wav(path))
    assert len(metrics["dc_offsets"]) == 2
    assert metrics["dc_offsets"][0] == pytest.approx(0.5, abs=1e-4)
    assert abs(metrics["dc_offsets"][1]) < 1e-6


def test_format_dbfs_handles_silence():
    assert format_dbfs(None) == "silent"
    assert format_dbfs(-6.02) == "-6.0 dBFS"


def test_analyze_silence_is_silent(tmp_path):
    path = tmp_path / "silence.wav"
    write_wav16(path, [0.0] * 8, 8000)
    metrics = analyze(read_wav(path))
    assert metrics["peak_dbfs"] is None
    assert metrics["rms_dbfs"] is None
    assert math.isclose(metrics["duration"], 0.001)
