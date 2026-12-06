# retro-sfx

A game prototype needs a jump, a coin, a laser — and every free pack comes with a licence
file, a download page, and a sound that fits someone else's art. **retro-sfx** makes those
sounds on your machine in one command: eight chiptune presets, a real synthesis path
(waveform, envelope, sweep, arpeggio, filter, bitcrush), and a 16-bit WAV out. Standard
library only, no download, no attribution string, and the same seed always gives the same
bytes so the file can be regenerated from a one-line command in your build notes.

```bash
pip install git+https://github.com/Gamttae/retro-sfx.git
```

## What it does

```console
$ retro-sfx coin
coin.wav  0.360 s  22050 Hz  16-bit mono  peak -1.0 dBFS  (7938 frames)

$ retro-sfx inspect coin.wav
coin.wav
  format     16-bit PCM, 1 ch, 22050 Hz
  length     0.360 s (7938 frames)
  peak       -1.0 dBFS
  rms        -6.4 dBFS
  dc offset  +0.000239
  clipping   none
```

That is the whole loop: render, measure, drop the file into `res://audio/sfx/`.

## Presets

Python 3.9 or newer, no runtime dependencies; `python -m retro_sfx coin` runs from a checkout
without installing.

```console
$ retro-sfx list
NAME          LENGTH  WAVE      WHAT IT IS
jump          0.220 s  square    short rising square chirp for platformers
coin          0.360 s  square    two-note rising arpeggio, the classic pickup
laser         0.250 s  saw       falling saw with bite, for shots and beams
explosion     0.650 s  noise     filtered noise burst that darkens as it decays
hit           0.090 s  square    blunt low thud with a little noise on top
powerup       0.330 s  square    four-note ascending arpeggio with a thin pulse
blip          0.045 s  square    tiny UI acknowledgement
select        0.100 s  square    two quick notes for menu confirmations
```

Every preset is a starting point. Any option below overrides the preset for this run:

```bash
retro-sfx coin -o pickup.wav                       # rename the output
retro-sfx jump --freq 180 --slide-to 900           # deeper, faster rise
retro-sfx laser --crush 5 --decimate 3             # more grit
retro-sfx explosion --duration 1.2 --lowpass 3000:150
retro-sfx select --wave triangle --duty 0.125
```

Output defaults to `<preset>.wav` in the current directory; `-o` takes a file name or an
existing directory.

## The synthesis path

| Option | What it does |
| --- | --- |
| `--wave square\|saw\|triangle\|sine\|noise` | Oscillator shape |
| `--duty 0.125` | Square wave duty cycle (`0.5` = square, `0.125` = thin pulse) |
| `--duration 0.25` | Length in seconds |
| `--freq 440` / `--slide-to 880` | Start frequency and sweep target |
| `--slide exp\|linear` | Sweep curve (exponential by default, like most arcade hardware) |
| `--slide-steps 8` | Steps the sweep instead of gliding — the classic `delta` laser |
| `--attack 0.002 --decay 0.08 --sustain 0.4 --release 0.05` | ADSR, in seconds and 0..1 level |
| `--vibrato 12:40` | 12 Hz, 40 cents of pitch wobble |
| `--arp 880,1108,1318 --arp-step 0.04` | Play notes in sequence instead of a single pitch |
| `--noise-mix 0.2` | Blend white noise into a tonal wave |
| `--lowpass 4000` or `--lowpass 4000:200` | One-pole low-pass, fixed or swept |
| `--highpass 200` | One-pole high-pass (removes rumble and DC) |
| `--crush 6` | Quantise to 6 bits (1..16, 16 is clean) |
| `--decimate 3` | Hold every 3rd sample, for a lower sample rate feel |
| `--rate 22050\|44100` | Output sample rate |
| `--peak -1` | Peak target in dBFS (default `-1`, so nothing clips) |

The chain is oscillator → vibrato → ADSR → low-pass → high-pass → bitcrush → sample-hold →
peak normalise. Peak normalisation runs last, so a crushed sound never clips and `inspect`
reports `-1.0 dBFS` for every preset.

## Variation and repeatability

```bash
$ retro-sfx laser --vary 2 -o laser.wav
laser_01.wav  0.273 s  22050 Hz  16-bit mono  peak -1.0 dBFS  (6017 frames)
laser_02.wav  0.237 s  22050 Hz  16-bit mono  peak -1.0 dBFS  (5220 frames)
```

`--vary N` writes `N` variants (`name_01.wav` ... `name_0N.wav`), each with a deterministic
pitch shift of up to ±1.6 semitones, up to ±10% length and a different decay. `--seed N` pins
the random generator: the same preset (or JSON) plus the same seed produces byte-identical
files, so a build script can regenerate the exact audio it shipped.

## Saving a sound as JSON

```bash
retro-sfx coin --save-preset coin.json -o coin.wav
```

`--save-preset` writes the full parameter set next to the audio:

```text
{
  "software": "retro-sfx",
  "version": 1,
  "sound": {
    "name": "coin", "wave": "square", "duration": 0.36, "freq": 987.77,
    "slide": "exp", "duty": 0.5, "attack": 0.001, "decay": 0.12,
    "sustain": 0.45, "release": 0.08,
    "arpeggio": [987.77, 1318.51], "arp_step": 0.07,
    "crush": 16, "decimate": 1, "rate": 22050, "seed": 0, "peak": -1.0
  },
  "description": "two-note rising arpeggio, the classic pickup"
}
```

Hand it to a teammate, tweak it in a text editor, or re-render it with overrides:

```bash
retro-sfx --from-preset coin.json --freq 1100 --decay 0.2 -o coin.bright.wav
```

The JSON is the recipe, so `coin.json` in a repository is enough to rebuild the asset. Player
and tool versions of the file use the same schema (`/sound`), and unknown fields are rejected
with a message rather than silently ignored.

## Inspecting a WAV

```bash
retro-sfx inspect sfx/*.wav
retro-sfx inspect coin.wav --json
```

```
coin.wav
  format     16-bit PCM, 1 ch, 22050 Hz
  length     0.360 s (7938 frames)
  peak       -1.0 dBFS
  rms        -6.4 dBFS
  dc offset  +0.000239
  clipping   none
```

`inspect` also reads WAVs it did not write: 8/16/24/32-bit PCM and 32/64-bit float, mono or
multichannel, with unknown chunks skipped. `--json` gives the same numbers (plus `peak`,
`rms`, `dc_offsets` per channel) for a build step.

## Library use

```python
from dataclasses import replace
from retro_sfx import get_preset, render, write_wav16

sound = replace(get_preset("coin"), freq=1100.0, seed=7)
write_wav16("coin.wav", render(sound), sound.rate)
```

`Sound` is a frozen dataclass and validates itself on construction, so a bad parameter fails
at the call site instead of turning into silence.

## CLI reference

```
retro-sfx [PRESET] [options]     render a preset
retro-sfx list                   show the presets
retro-sfx inspect FILE... [--json]
retro-sfx --from-preset FILE [options]
```

Exit codes: `0` success, `1` input or parameter error, `2` usage error.

## Development

```bash
git clone https://github.com/Gamttae/retro-sfx.git
cd retro-sfx
pip install -e ".[dev]"
python -m pytest          # 163 tests
ruff check .
python examples/make_examples.py   # one WAV per preset
```

## Caveats and limits

- **Mono, one sound per file.** No stereo, panning, reverb, delay or layering; those belong in
  the game engine or a DAW. Render stems and mix there.
- **Naive oscillators alias.** There is no band-limiting, so high notes at 22050 Hz fold back
  into the audible range. That grit is the point of the tool, but it is not clean synthesis and
  a 96000 Hz render will not make it audiophile.
- **Peak normalization is not loudness normalization.** Two presets can hit `-1 dBFS` and still
  feel very different in volume; `inspect` prints RMS so you can balance by ear and by number.
- **`--vary` is a variation generator, not a design search.** It jitters pitch, length and
  decay only; for a different character, change an option or edit the JSON.
- **Same seed, same bytes — on the same Python version.** Reproducibility relies on Python's
  seeded `random`, which is stable in practice, but a future major Python change could alter
  the stream. Commit the WAV you shipped, and keep the preset JSON next to it.
- **Presets are starting points.** They cover the eight sounds a prototype asks for first, not
  a genre library; the eight names are not a substitute for sound design.
- **`inspect` measures, it does not fix.** It reports clipping, DC offset and levels; trim or
  regenerate the file instead.

## License

MIT
