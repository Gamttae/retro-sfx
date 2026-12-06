"""Render one WAV per preset next to this file.

    python examples/make_examples.py
"""

from pathlib import Path

from retro_sfx import PRESET_ORDER, get_preset, render, write_wav16


def main() -> None:
    here = Path(__file__).parent
    for name in PRESET_ORDER:
        sound = get_preset(name)
        target = here / (name + ".wav")
        write_wav16(target, render(sound), sound.rate)
        print("%s  %.3f s  %d Hz" % (target.name, sound.duration, sound.rate))


if __name__ == "__main__":
    main()
