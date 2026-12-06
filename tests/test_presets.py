"""Presets: shapes, lengths, levels and byte-for-byte repeatability."""

import math
import struct
from dataclasses import FrozenInstanceError

import pytest

from retro_sfx.presets import PRESET_DESCRIPTIONS, PRESET_ORDER, PRESETS, get_preset
from retro_sfx.synth import Sound, render, to_pcm16
from retro_sfx.wav import analyze, read_wav, write_wav16


def test_eight_presets_in_a_fixed_order():
    assert PRESET_ORDER == (
        "jump",
        "coin",
        "laser",
        "explosion",
        "hit",
        "powerup",
        "blip",
        "select",
    )
    assert set(PRESETS) == set(PRESET_ORDER)


def test_every_preset_has_a_description():
    for name in PRESET_ORDER:
        assert PRESET_DESCRIPTIONS[name].strip()
        assert PRESETS[name].name == name


def test_unknown_preset_raises_key_error():
    with pytest.raises(KeyError):
        get_preset("kazoo")


@pytest.mark.parametrize("name", PRESET_ORDER)
def test_preset_renders_audible_length(name):
    samples = render(PRESETS[name])
    sound = PRESETS[name]
    assert len(samples) == int(round(sound.duration * sound.rate))
    assert len(samples) > 0
    assert any(abs(sample) > 0.01 for sample in samples)


@pytest.mark.parametrize("name", PRESET_ORDER)
def test_preset_peak_is_normalised(name):
    samples = render(PRESETS[name])
    peak = max(abs(sample) for sample in samples)
    assert peak == pytest.approx(10 ** (-1.0 / 20.0), abs=1e-4)
    assert peak < 1.0


@pytest.mark.parametrize("name", PRESET_ORDER)
def test_preset_wav_header(name, tmp_path):
    path = tmp_path / (name + ".wav")
    sound = PRESETS[name]
    frames = write_wav16(path, render(sound), sound.rate)
    data = path.read_bytes()
    assert data[:4] == b"RIFF"
    assert data[8:12] == b"WAVE"
    assert data[12:16] == b"fmt "
    assert struct.unpack("<I", data[16:20])[0] == 16
    assert struct.unpack("<H", data[20:22])[0] == 1  # PCM
    assert struct.unpack("<H", data[22:24])[0] == 1  # mono
    assert struct.unpack("<I", data[24:28])[0] == sound.rate
    assert struct.unpack("<H", data[34:36])[0] == 16  # bits
    assert struct.unpack("<I", data[40:44])[0] == len(data) - 44
    assert frames * 2 == len(data) - 44
    assert frames == int(round(sound.duration * sound.rate))


@pytest.mark.parametrize("name", PRESET_ORDER)
def test_preset_has_no_clipping(name, tmp_path):
    path = tmp_path / (name + ".wav")
    sound = PRESETS[name]
    write_wav16(path, render(sound), sound.rate)
    metrics = analyze(read_wav(path))
    assert metrics["clipping_samples"] == 0
    assert metrics["peak_dbfs"] == pytest.approx(-1.0, abs=0.05)


@pytest.mark.parametrize("name", PRESET_ORDER)
def test_same_seed_gives_identical_bytes(name, tmp_path):
    sound = PRESETS[name]
    first = tmp_path / "first.wav"
    second = tmp_path / "second.wav"
    write_wav16(first, render(sound), sound.rate)
    write_wav16(second, render(sound), sound.rate)
    assert first.read_bytes() == second.read_bytes()


def test_presets_are_all_different():
    rendered = {name: repr(render(PRESETS[name])) for name in PRESET_ORDER}
    assert len(set(rendered.values())) == len(PRESET_ORDER)


def test_pcm16_conversion_is_clipped():
    pcm = to_pcm16([2.0, -2.0, 0.0])
    assert pcm == [32767, -32767, 0]


def test_seed_changes_noise_preset():
    first = render(Sound(wave="noise", duration=0.05, seed=1))
    second = render(Sound(wave="noise", duration=0.05, seed=2))
    assert first != second


def test_zero_duration_is_rejected():
    with pytest.raises(ValueError):
        Sound(duration=0)


def test_preset_sound_is_immutable():
    sound = PRESETS["coin"]
    with pytest.raises(FrozenInstanceError):
        sound.freq = 1.0  # type: ignore[misc]


def test_coin_is_a_two_note_arpeggio():
    assert len(PRESETS["coin"].arpeggio) == 2
    assert PRESETS["coin"].arpeggio[0] < PRESETS["coin"].arpeggio[1]


def test_explosion_uses_noise_and_a_darkening_filter():
    sound = PRESETS["explosion"]
    assert sound.wave == "noise"
    assert sound.lowpass is not None
    assert sound.lowpass_end is not None
    assert sound.lowpass_end < sound.lowpass


def test_jump_sweeps_upwards():
    sound = PRESETS["jump"]
    assert sound.freq_end is not None and sound.freq_end > sound.freq


def test_powerup_has_four_rising_notes():
    notes = PRESETS["powerup"].arpeggio
    assert len(notes) == 4
    assert list(notes) == sorted(notes)


def test_render_length_matches_rounded_duration():
    sound = Sound(duration=0.1234, rate=44100)
    assert len(render(sound)) == int(round(0.1234 * 44100))


def test_render_peak_matches_requested_level():
    samples = render(Sound(wave="sine", duration=0.1, peak=-6.0))
    peak_db = 20 * math.log10(max(abs(sample) for sample in samples))
    assert peak_db == pytest.approx(-6.0, abs=1e-6)
