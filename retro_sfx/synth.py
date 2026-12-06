"""Procedural 8-bit sound synthesis: waveforms, envelopes, sweeps and grit."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

WAVES = ("square", "saw", "triangle", "sine", "noise")
SLIDES = ("exp", "linear")
SOUND_VERSION = 1

_FIELDS = (
    "name",
    "wave",
    "duration",
    "freq",
    "freq_end",
    "slide",
    "slide_steps",
    "duty",
    "attack",
    "decay",
    "sustain",
    "release",
    "vibrato_rate",
    "vibrato_cents",
    "arpeggio",
    "arp_step",
    "noise_mix",
    "lowpass",
    "lowpass_end",
    "highpass",
    "crush",
    "decimate",
    "rate",
    "seed",
    "peak",
)


def _clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


@dataclass(frozen=True)
class Sound:
    """One sound: oscillator, envelope, optional grit, output settings."""

    name: str = "custom"
    wave: str = "square"
    duration: float = 0.2
    freq: float = 440.0
    freq_end: Optional[float] = None
    slide: str = "exp"
    slide_steps: int = 0
    duty: float = 0.5
    attack: float = 0.004
    decay: float = 0.05
    sustain: float = 0.6
    release: float = 0.05
    vibrato_rate: float = 0.0
    vibrato_cents: float = 0.0
    arpeggio: Tuple[float, ...] = field(default_factory=tuple)
    arp_step: Optional[float] = None
    noise_mix: float = 0.0
    lowpass: Optional[float] = None
    lowpass_end: Optional[float] = None
    highpass: Optional[float] = None
    crush: int = 16
    decimate: int = 1
    rate: int = 22050
    seed: int = 0
    peak: float = -1.0

    def __post_init__(self) -> None:
        if self.wave not in WAVES:
            raise ValueError(
                "wave must be one of %s, got %r" % (", ".join(WAVES), self.wave)
            )
        if self.slide not in SLIDES:
            raise ValueError("slide must be one of %s, got %r" % (", ".join(SLIDES), self.slide))
        if not math.isfinite(self.duration) or not 0 < self.duration <= 30:
            raise ValueError("duration must be greater than 0 and at most 30 seconds")
        if not math.isfinite(self.freq) or not 1 <= self.freq <= 20000:
            raise ValueError("freq must be between 1 and 20000 Hz")
        if self.freq_end is not None and not 1 <= self.freq_end <= 20000:
            raise ValueError("freq_end must be between 1 and 20000 Hz")
        if self.slide_steps < 0 or self.slide_steps > 512:
            raise ValueError("slide_steps must be between 0 and 512")
        if not 0.01 <= self.duty <= 0.99:
            raise ValueError("duty must be between 0.01 and 0.99")
        if min(self.attack, self.decay, self.release) < 0:
            raise ValueError("attack, decay and release cannot be negative")
        if not 0 <= self.sustain <= 1:
            raise ValueError("sustain must be between 0 and 1")
        if self.vibrato_rate < 0 or self.vibrato_cents < 0:
            raise ValueError("vibrato rate and depth cannot be negative")
        if self.vibrato_cents > 2400:
            raise ValueError("vibrato depth above 2400 cents is not usable")
        if any(note <= 0 for note in self.arpeggio):
            raise ValueError("arpeggio notes must be positive frequencies")
        if self.arp_step is not None and self.arp_step <= 0:
            raise ValueError("arp_step must be positive")
        if not 0 <= self.noise_mix <= 1:
            raise ValueError("noise_mix must be between 0 and 1")
        for name, cutoff in (("lowpass", self.lowpass), ("lowpass_end", self.lowpass_end)):
            if cutoff is not None and not 10 <= cutoff <= 20000:
                raise ValueError("%s must be between 10 and 20000 Hz" % name)
        if self.highpass is not None and not 10 <= self.highpass <= 20000:
            raise ValueError("highpass must be between 10 and 20000 Hz")
        if not 1 <= self.crush <= 16:
            raise ValueError("crush must be between 1 and 16 bits")
        if not 1 <= self.decimate <= 64:
            raise ValueError("decimate must be between 1 and 64")
        if not 8000 <= self.rate <= 192000:
            raise ValueError("rate must be between 8000 and 192000 Hz")
        if not -60 <= self.peak <= 0:
            raise ValueError("peak must be between -60 and 0 dBFS")

    # -- serialisation ----------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for name in _FIELDS:
            value = getattr(self, name)
            if isinstance(value, tuple):
                value = list(value)
            data[name] = value
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Sound:
        if "sound" in data and isinstance(data["sound"], Mapping):
            data = data["sound"]
        unknown = sorted(set(data) - set(_FIELDS) - {"software", "version", "description"})
        if unknown:
            raise ValueError(
                "unknown preset field(s): %s (known: %s)"
                % (", ".join(unknown), ", ".join(_FIELDS))
            )
        allowed = {name: data[name] for name in _FIELDS if name in data}
        if "arpeggio" in allowed:
            allowed["arpeggio"] = tuple(float(note) for note in allowed["arpeggio"])
        for key in ("duration", "freq", "duty", "attack", "decay", "sustain", "release"):
            if key in allowed:
                allowed[key] = float(allowed[key])
        for key in ("freq_end", "arp_step", "lowpass", "lowpass_end", "highpass"):
            if key in allowed and allowed[key] is not None:
                allowed[key] = float(allowed[key])
        for key in ("crush", "decimate", "rate", "seed", "slide_steps"):
            if key in allowed:
                allowed[key] = int(allowed[key])
        if "vibrato_rate" in allowed:
            allowed["vibrato_rate"] = float(allowed["vibrato_rate"])
        if "vibrato_cents" in allowed:
            allowed["vibrato_cents"] = float(allowed["vibrato_cents"])
        if "noise_mix" in allowed:
            allowed["noise_mix"] = float(allowed["noise_mix"])
        if "peak" in allowed:
            allowed["peak"] = float(allowed["peak"])
        return cls(**allowed)

    def preset_dict(self, description: str = "") -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "software": "retro-sfx",
            "version": SOUND_VERSION,
            "sound": self.to_dict(),
        }
        if description:
            payload["description"] = description
        return payload


# ---------------------------------------------------------------------------
# oscillator and shaping helpers
# ---------------------------------------------------------------------------


def _interpolate(start: float, end: float, fraction: float, mode: str) -> float:
    fraction = _clamp(fraction, 0.0, 1.0)
    if mode == "exp" and start > 0 and end > 0:
        return start * (end / start) ** fraction
    return start + (end - start) * fraction


def frequency_curve(sound: Sound, frames: int) -> List[float]:
    """Per-sample oscillator frequency: arpeggio notes, stepped sweep or glide."""
    if sound.arpeggio:
        step = sound.arp_step if sound.arp_step is not None else sound.duration / len(
            sound.arpeggio
        )
        step_frames = max(int(round(step * sound.rate)), 1)
        return [
            sound.arpeggio[min(index // step_frames, len(sound.arpeggio) - 1)]
            for index in range(frames)
        ]
    end = sound.freq_end
    if end is None or abs(end - sound.freq) < 1e-9:
        return [sound.freq] * frames
    if sound.slide_steps > 1:
        steps = sound.slide_steps
        step_frames = max(frames // steps, 1)
        curve = []
        for index in range(frames):
            step_index = min(index // step_frames, steps - 1)
            fraction = step_index / (steps - 1)
            curve.append(_interpolate(sound.freq, end, fraction, "linear"))
        return curve
    last = max(frames - 1, 1)
    return [
        _interpolate(sound.freq, end, index / last, sound.slide) for index in range(frames)
    ]


def envelope(sound: Sound, frames: int) -> List[float]:
    """ADSR gain curve, compressed proportionally when the times exceed the duration."""
    attack = max(int(round(sound.attack * sound.rate)), 0)
    decay = max(int(round(sound.decay * sound.rate)), 0)
    release = max(int(round(sound.release * sound.rate)), 0)
    if attack + decay + release > frames:
        scale = frames / float(attack + decay + release)
        attack = int(attack * scale)
        decay = int(decay * scale)
        release = int(release * scale)
    if attack + decay + release > frames:
        release = max(frames - attack - decay, 0)
    body = max(frames - attack - decay - release, 0)
    sustain = _clamp(sound.sustain, 0.0, 1.0)
    gains: List[float] = []
    for index in range(attack):
        gains.append(index / float(attack))
    for index in range(decay):
        position = (index + 1) / float(decay)
        gains.append(1.0 + (sustain - 1.0) * position)
    gains.extend([sustain] * body)
    for index in range(release):
        gains.append(sustain * (1.0 - (index + 1) / float(release)))
    if len(gains) < frames:
        gains.extend([0.0] * (frames - len(gains)))
    return gains[:frames]


def _oscillator(wave: str, phase: float, duty: float, rng: random.Random) -> float:
    if wave == "noise":
        return rng.uniform(-1.0, 1.0)
    position = (phase / (2.0 * math.pi)) % 1.0
    if wave == "square":
        return 1.0 if position < duty else -1.0
    if wave == "saw":
        return 2.0 * position - 1.0
    if wave == "triangle":
        return 1.0 - 4.0 * abs(position - 0.5)
    return math.sin(phase)


def lowpass(samples: Sequence[float], cutoff: float, rate: int) -> List[float]:
    alpha = 1.0 - math.exp(-2.0 * math.pi * _clamp(cutoff, 10, rate / 2.0) / rate)
    state = 0.0
    out: List[float] = []
    for sample in samples:
        state += alpha * (sample - state)
        out.append(state)
    return out


def highpass(samples: Sequence[float], cutoff: float, rate: int) -> List[float]:
    low = lowpass(samples, cutoff, rate)
    return [sample - bass for sample, bass in zip(samples, low)]


def bitcrush(samples: Sequence[float], bits: int) -> List[float]:
    if bits >= 16:
        return list(samples)
    levels = float(2 ** (bits - 1))
    return [round(_clamp(sample, -1.0, 1.0) * levels) / levels for sample in samples]


def decimate(samples: Sequence[float], factor: int) -> List[float]:
    if factor <= 1:
        return list(samples)
    out: List[float] = []
    held = 0.0
    for index, sample in enumerate(samples):
        if index % factor == 0:
            held = sample
        out.append(held)
    return out


def normalize(samples: Sequence[float], peak_db: float) -> List[float]:
    peak = max((abs(sample) for sample in samples), default=0.0)
    if peak <= 0:
        return list(samples)
    target = 10.0 ** (peak_db / 20.0)
    scale = target / peak
    return [_clamp(sample * scale, -1.0, 1.0) for sample in samples]


def _lowpass_curve(sound: Sound, frames: int) -> Optional[List[float]]:
    if sound.lowpass is None:
        return None
    if sound.lowpass_end is None:
        return [sound.lowpass] * frames
    last = max(frames - 1, 1)
    return [
        _interpolate(sound.lowpass, sound.lowpass_end, index / last, "exp")
        for index in range(frames)
    ]


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------


def render(sound: Sound) -> List[float]:
    """Render one sound to float samples in [-1, 1]."""
    frames = max(int(round(sound.duration * sound.rate)), 1)
    rng = random.Random(sound.seed)
    freqs = frequency_curve(sound, frames)
    gains = envelope(sound, frames)
    two_pi = 2.0 * math.pi
    phase = 0.0
    raw: List[float] = []
    for index in range(frames):
        freq = freqs[index]
        if sound.vibrato_cents and sound.vibrato_rate:
            seconds = index / float(sound.rate)
            depth = sound.vibrato_cents / 1200.0
            freq *= 2.0 ** (depth * math.sin(two_pi * sound.vibrato_rate * seconds))
        phase += two_pi * freq / sound.rate
        value = _oscillator(sound.wave, phase, sound.duty, rng)
        if sound.noise_mix:
            value = (1.0 - sound.noise_mix) * value + sound.noise_mix * rng.uniform(-1.0, 1.0)
        raw.append(value * gains[index])

    cutoffs = _lowpass_curve(sound, frames)
    if cutoffs is not None:
        state = 0.0
        filtered: List[float] = []
        for sample, cutoff in zip(raw, cutoffs):
            alpha = 1.0 - math.exp(
                -two_pi * _clamp(cutoff, 10, sound.rate / 2.0) / sound.rate
            )
            state += alpha * (sample - state)
            filtered.append(state)
        raw = filtered
    if sound.highpass is not None:
        raw = highpass(raw, sound.highpass, sound.rate)
    raw = bitcrush(raw, sound.crush)
    raw = decimate(raw, sound.decimate)
    return normalize(raw, sound.peak)


def to_pcm16(samples: Sequence[float]) -> List[int]:
    return [
        max(-32768, min(32767, int(round(_clamp(sample, -1.0, 1.0) * 32767.0))))
        for sample in samples
    ]


def peak_db(samples: Sequence[float]) -> Optional[float]:
    peak = max((abs(sample) for sample in samples), default=0.0)
    if peak <= 0:
        return None
    return 20.0 * math.log10(peak)


def vary(sound: Sound, index: int) -> Sound:
    """A deterministic variation of ``sound``: slightly different pitch and length."""
    rng = random.Random((sound.seed + 1) * 7919 + index)
    pitch = 2.0 ** (rng.uniform(-1.6, 1.6) / 12.0)
    stretch = rng.uniform(0.9, 1.1)
    decay = rng.uniform(0.8, 1.25)
    changes: Dict[str, Any] = {
        "name": "%s_%02d" % (sound.name, index + 1),
        "freq": _clamp(sound.freq * pitch, 1.0, 20000.0),
        "freq_end": (
            None if sound.freq_end is None else _clamp(sound.freq_end * pitch, 1.0, 20000.0)
        ),
        "arpeggio": tuple(_clamp(note * pitch, 1.0, 20000.0) for note in sound.arpeggio),
        "duration": _clamp(sound.duration * stretch, 0.01, 30.0),
        "decay": max(sound.decay * decay, 0.0),
        "release": max(sound.release * rng.uniform(0.85, 1.2), 0.0),
        "seed": sound.seed + index + 1,
    }
    return replace(sound, **changes)
