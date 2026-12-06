"""Synthesis engine: waveforms, envelope, sweeps, arpeggios and grit."""

import math

import pytest

from retro_sfx.synth import (
    Sound,
    bitcrush,
    decimate,
    envelope,
    frequency_curve,
    highpass,
    lowpass,
    normalize,
    peak_db,
    render,
    vary,
)


def sine(duration=0.1, freq=440.0, rate=22050, **kwargs):
    return Sound(wave="sine", duration=duration, freq=freq, rate=rate, **kwargs)


# -- oscillators -------------------------------------------------------------


def test_square_duty_cycle_is_respected():
    samples = render(
        Sound(wave="square", duty=0.25, duration=0.2, freq=100.0, attack=0, decay=0,
              sustain=1.0, release=0)
    )
    high = sum(1 for sample in samples if sample > 0)
    assert high / len(samples) == pytest.approx(0.25, abs=0.02)


def test_saw_ramps_upwards_within_one_period():
    samples = render(
        Sound(wave="saw", duration=1 / 100.0, freq=100.0, rate=10000, attack=0, decay=0,
              sustain=1.0, release=0, peak=0)
    )
    assert samples[0] == pytest.approx(-1.0, abs=0.05)
    assert samples[len(samples) // 2] == pytest.approx(0.0, abs=0.1)


def test_triangle_stays_in_range_and_hits_both_peaks():
    samples = render(
        Sound(wave="triangle", duration=0.1, freq=100.0, attack=0, decay=0, sustain=1.0,
              release=0, peak=0)
    )
    assert max(samples) == pytest.approx(1.0, abs=0.02)
    assert min(samples) == pytest.approx(-1.0, abs=0.02)


def test_sine_frequency_from_zero_crossings():
    rate = 22050
    samples = render(
        Sound(wave="sine", duration=0.5, freq=440.0, rate=rate, attack=0, decay=0,
              sustain=1.0, release=0)
    )
    crossings = sum(
        1
        for previous, current in zip(samples, samples[1:])
        if previous <= 0 < current
    )
    assert crossings == pytest.approx(220, abs=2)


def test_noise_is_not_periodic():
    samples = render(Sound(wave="noise", duration=0.05, attack=0, decay=0, sustain=1.0, release=0))
    assert len(set(samples)) > len(samples) // 2


def test_noise_mix_adds_grit_to_a_square():
    clean = render(Sound(wave="square", duration=0.05, seed=1, attack=0, decay=0,
                         sustain=1.0, release=0))
    gritty = render(Sound(wave="square", duration=0.05, seed=1, noise_mix=0.5, attack=0,
                          decay=0, sustain=1.0, release=0))
    assert clean != gritty


# -- envelope ----------------------------------------------------------------


def test_envelope_attack_starts_at_zero_and_rises():
    sound = Sound(duration=0.05, attack=0.01, decay=0.0, sustain=1.0, release=0.0, rate=10000)
    gains = envelope(sound, 500)
    assert gains[0] == 0.0
    assert gains[50] < gains[99]
    assert gains[100] == pytest.approx(1.0)


def test_envelope_release_ends_at_zero():
    sound = Sound(duration=0.05, attack=0.0, decay=0.0, sustain=1.0, release=0.01, rate=10000)
    gains = envelope(sound, 500)
    assert gains[-1] == 0.0
    assert gains[-10] < 0.15


def test_envelope_sustain_level_is_held():
    sound = Sound(duration=0.05, attack=0.0, decay=0.01, sustain=0.4, release=0.01, rate=10000)
    gains = envelope(sound, 500)
    assert gains[250] == pytest.approx(0.4)


def test_envelope_compresses_when_times_exceed_duration():
    sound = Sound(duration=0.02, attack=0.5, decay=0.5, sustain=1.0, release=0.5, rate=8000)
    gains = envelope(sound, 160)
    assert len(gains) == 160
    assert max(gains) <= 1.0
    assert min(gains) >= 0.0


def test_envelope_length_always_matches_frames():
    sound = Sound(duration=0.01, attack=0.003, decay=0.002, release=0.004, rate=8000)
    frames = 80
    assert len(envelope(sound, frames)) == frames


# -- frequency ---------------------------------------------------------------


def test_constant_frequency_without_a_sweep():
    curve = frequency_curve(Sound(freq=440.0, duration=0.1), 100)
    assert set(curve) == {440.0}


def test_exponential_slide_lands_on_the_target():
    sound = Sound(freq=200.0, freq_end=800.0, slide="exp", duration=0.1)
    curve = frequency_curve(sound, 200)
    assert curve[0] == pytest.approx(200.0)
    assert curve[-1] == pytest.approx(800.0)
    assert curve[100] == pytest.approx(400.0, rel=0.01)


def test_linear_slide_is_a_straight_line():
    sound = Sound(freq=100.0, freq_end=300.0, slide="linear", duration=0.1)
    curve = frequency_curve(sound, 201)
    assert curve[100] == pytest.approx(200.0, abs=0.5)


def test_stepped_slide_uses_a_finite_set_of_frequencies():
    sound = Sound(freq=100.0, freq_end=900.0, slide_steps=5, duration=0.1)
    curve = frequency_curve(sound, 500)
    assert len(set(curve)) == 5
    assert curve[0] == pytest.approx(100.0)
    assert curve[-1] == pytest.approx(900.0)


def test_arpeggio_switches_notes_in_order():
    sound = Sound(arpeggio=(440.0, 550.0, 660.0), arp_step=0.01, duration=0.03, rate=8000)
    curve = frequency_curve(sound, 240)
    assert curve[0] == 440.0
    assert curve[80] == 550.0
    assert curve[160] == 660.0
    assert curve[-1] == 660.0


def test_vibrato_modulates_the_pitch():
    steady = render(sine(duration=0.2, vibrato_rate=0.0))
    wobbling = render(sine(duration=0.2, vibrato_rate=8.0, vibrato_cents=100.0))
    assert steady != wobbling


# -- filters and grit --------------------------------------------------------


def test_lowpass_reduces_a_high_tone():
    samples = render(sine(freq=8000.0, duration=0.1))
    filtered = lowpass(samples, 400.0, 22050)
    rms_in = math.sqrt(sum(sample ** 2 for sample in samples) / len(samples))
    rms_out = math.sqrt(sum(sample ** 2 for sample in filtered) / len(filtered))
    assert rms_out < rms_in / 5


def test_highpass_removes_a_constant_offset():
    samples = [0.5] * 1000
    filtered = highpass(samples, 100.0, 22050)
    assert abs(filtered[-1]) < 0.01


def test_highpass_keeps_a_high_tone():
    samples = render(sine(freq=4000.0, duration=0.05))
    filtered = highpass(samples, 300.0, 22050)
    assert max(abs(sample) for sample in filtered) > 0.5


def test_bitcrush_quantises_to_the_requested_depth():
    samples = [0.123, -0.456, 0.789, -0.987]
    crushed = bitcrush(samples, 3)
    step = 1.0 / 4.0
    for sample in crushed:
        assert abs(sample / step - round(sample / step)) < 1e-9
    assert crushed != samples


def test_bitcrush_at_sixteen_bits_is_a_no_op():
    samples = [0.123, -0.456]
    assert bitcrush(samples, 16) == samples


def test_decimate_holds_each_sample():
    samples = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    held = decimate(samples, 3)
    assert held == [0.1, 0.1, 0.1, 0.4, 0.4, 0.4]


def test_decimate_by_one_changes_nothing():
    samples = [0.1, -0.2, 0.3]
    assert decimate(samples, 1) == samples


def test_normalize_hits_the_target_peak():
    samples = normalize([0.1, -0.2, 0.05], -6.0)
    assert max(abs(sample) for sample in samples) == pytest.approx(10 ** (-6.0 / 20.0))


def test_normalize_handles_silence():
    assert normalize([0.0, 0.0], -1.0) == [0.0, 0.0]


def test_peak_db_of_silence_is_none():
    assert peak_db([0.0, 0.0]) is None
    assert peak_db([0.5, -0.5]) == pytest.approx(-6.0206, abs=1e-3)


# -- validation and presets --------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"wave": "organ"},
        {"slide": "curved"},
        {"duration": -1},
        {"duration": 31},
        {"freq": 0},
        {"freq_end": 0},
        {"duty": 0.0},
        {"duty": 1.0},
        {"attack": -0.1},
        {"sustain": 1.5},
        {"vibrato_rate": -1},
        {"vibrato_cents": 5000},
        {"arpeggio": (0.0, 440.0)},
        {"arp_step": 0},
        {"noise_mix": 2},
        {"lowpass": 5},
        {"highpass": 30000},
        {"crush": 0},
        {"crush": 17},
        {"decimate": 0},
        {"rate": 1000},
        {"peak": 3},
        {"slide_steps": -1},
    ],
)
def test_invalid_settings_are_rejected(kwargs):
    with pytest.raises(ValueError):
        Sound(**kwargs)


def test_to_dict_round_trip():
    original = Sound(name="test", wave="saw", arpeggio=(440.0, 880.0), crush=8)
    restored = Sound.from_dict(original.to_dict())
    assert restored == original
    assert isinstance(restored.arpeggio, tuple)


def test_from_dict_accepts_a_preset_envelope():
    sound = Sound.from_dict({"software": "retro-sfx", "version": 1, "sound": {"freq": 330.0}})
    assert sound.freq == 330.0


def test_from_dict_rejects_unknown_fields():
    with pytest.raises(ValueError) as excinfo:
        Sound.from_dict({"freq": 440.0, "wobble": 3})
    assert "wobble" in str(excinfo.value)


def test_from_dict_coerces_numbers():
    sound = Sound.from_dict({"freq": "440", "duration": "0.2", "crush": "8"})
    assert sound.freq == 440.0
    assert sound.duration == 0.2
    assert sound.crush == 8


def test_vary_is_deterministic():
    base = Sound(wave="square", duration=0.1, freq=440.0, seed=3)
    assert vary(base, 0) == vary(base, 0)
    assert vary(base, 0) != vary(base, 1)


def test_vary_keeps_pitch_musical():
    base = Sound(duration=0.1, freq=440.0)
    for index in range(8):
        variant = vary(base, index)
        ratio = variant.freq / 440.0
        assert 0.9 < ratio < 1.12


def test_vary_names_files_in_order():
    base = Sound(name="coin", duration=0.1)
    assert [vary(base, index).name for index in range(3)] == ["coin_01", "coin_02", "coin_03"]
