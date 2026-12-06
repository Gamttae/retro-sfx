"""retro-sfx: procedural 8-bit game sound effects, standard library only."""

from .presets import PRESET_DESCRIPTIONS, PRESET_ORDER, PRESETS, get_preset
from .synth import WAVES, Sound, render, to_pcm16, vary
from .wav import WavError, WavFile, analyze, read_wav, write_wav16

__version__ = "0.1.0"

__all__ = [
    "PRESETS",
    "PRESET_DESCRIPTIONS",
    "PRESET_ORDER",
    "WAVES",
    "Sound",
    "WavError",
    "WavFile",
    "analyze",
    "get_preset",
    "read_wav",
    "render",
    "to_pcm16",
    "vary",
    "write_wav16",
    "__version__",
]
