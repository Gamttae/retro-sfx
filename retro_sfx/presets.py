"""Built-in sound presets for the eight sounds people ask for first."""

from __future__ import annotations

from typing import Dict, List, Tuple

from .synth import Sound

PRESETS: Dict[str, Sound] = {
    "jump": Sound(
        name="jump",
        wave="square",
        duration=0.22,
        freq=220.0,
        freq_end=660.0,
        slide="exp",
        duty=0.5,
        attack=0.002,
        decay=0.06,
        sustain=0.45,
        release=0.05,
        rate=22050,
    ),
    "coin": Sound(
        name="coin",
        wave="square",
        duration=0.36,
        freq=987.77,
        arpeggio=(987.77, 1318.51),
        arp_step=0.07,
        duty=0.5,
        attack=0.001,
        decay=0.12,
        sustain=0.45,
        release=0.08,
    ),
    "laser": Sound(
        name="laser",
        wave="saw",
        duration=0.25,
        freq=1800.0,
        freq_end=220.0,
        slide="exp",
        duty=0.5,
        attack=0.001,
        decay=0.10,
        sustain=0.25,
        release=0.05,
        crush=8,
        decimate=2,
        vibrato_rate=24.0,
        vibrato_cents=30.0,
    ),
    "explosion": Sound(
        name="explosion",
        wave="noise",
        duration=0.65,
        freq=220.0,
        attack=0.001,
        decay=0.35,
        sustain=0.15,
        release=0.20,
        lowpass=1600.0,
        lowpass_end=180.0,
        crush=6,
        decimate=2,
    ),
    "hit": Sound(
        name="hit",
        wave="square",
        duration=0.09,
        freq=420.0,
        freq_end=90.0,
        slide="exp",
        duty=0.5,
        attack=0.001,
        decay=0.03,
        sustain=0.20,
        release=0.02,
        noise_mix=0.15,
        crush=10,
    ),
    "powerup": Sound(
        name="powerup",
        wave="square",
        duration=0.33,
        freq=523.25,
        arpeggio=(523.25, 659.25, 783.99, 1046.50),
        arp_step=0.055,
        duty=0.25,
        attack=0.001,
        decay=0.08,
        sustain=0.6,
        release=0.06,
    ),
    "blip": Sound(
        name="blip",
        wave="square",
        duration=0.045,
        freq=1000.0,
        duty=0.5,
        attack=0.001,
        decay=0.01,
        sustain=0.4,
        release=0.02,
    ),
    "select": Sound(
        name="select",
        wave="square",
        duration=0.1,
        freq=880.0,
        arpeggio=(880.0, 1174.66),
        arp_step=0.035,
        duty=0.25,
        attack=0.001,
        decay=0.03,
        sustain=0.3,
        release=0.02,
    ),
}

PRESET_ORDER: Tuple[str, ...] = (
    "jump",
    "coin",
    "laser",
    "explosion",
    "hit",
    "powerup",
    "blip",
    "select",
)

PRESET_DESCRIPTIONS: Dict[str, str] = {
    "jump": "short rising square chirp for platformers",
    "coin": "two-note rising arpeggio, the classic pickup",
    "laser": "falling saw with bite, for shots and beams",
    "explosion": "filtered noise burst that darkens as it decays",
    "hit": "blunt low thud with a little noise on top",
    "powerup": "four-note ascending arpeggio with a thin pulse",
    "blip": "tiny UI acknowledgement",
    "select": "two quick notes for menu confirmations",
}


def preset_names() -> List[str]:
    return list(PRESET_ORDER)


def get_preset(name: str) -> Sound:
    try:
        return PRESETS[name]
    except KeyError:
        raise KeyError(name) from None
