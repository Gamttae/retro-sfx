"""Command line interface for retro-sfx."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import __version__
from .presets import PRESET_DESCRIPTIONS, PRESET_ORDER, get_preset
from .synth import WAVES, Sound, render, vary
from .wav import WavError, analyze, format_dbfs, read_wav, write_wav16

EXIT_OK = 0
EXIT_ERROR = 1


class CliError(Exception):
    """A problem with the arguments or the input."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        sys.stderr.write("error: %s\n" % message)
        raise SystemExit(2)


def _add_sound_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("preset", nargs="?", help="preset to render: %s" % ", ".join(PRESET_ORDER))
    parser.add_argument("--from-preset", metavar="FILE", help="load a sound from a preset JSON")
    parser.add_argument("--save-preset", metavar="FILE", help="write the rendered sound to JSON")
    parser.add_argument("-o", "--out", metavar="PATH", help="output file, or a directory")
    parser.add_argument("--seed", type=int, help="random seed; the same seed gives the same bytes")
    parser.add_argument(
        "--vary",
        type=int,
        default=1,
        metavar="N",
        help="render N variations (writes name_01.wav ... name_0N.wav)",
    )
    parser.add_argument("--rate", type=int, help="sample rate in Hz (22050 or 44100 are typical)")
    parser.add_argument("--wave", choices=WAVES, help="oscillator waveform")
    parser.add_argument("--duration", type=float, metavar="SEC", help="length in seconds")
    parser.add_argument("--freq", type=float, metavar="HZ", help="starting frequency")
    parser.add_argument("--slide-to", type=float, metavar="HZ", help="sweep target frequency")
    parser.add_argument("--slide", choices=("exp", "linear"), help="sweep shape")
    parser.add_argument(
        "--slide-steps",
        type=int,
        metavar="N",
        help="0 glides, 2 or more steps the sweep (chip style)",
    )
    parser.add_argument("--duty", type=float, metavar="RATIO", help="square wave duty cycle")
    parser.add_argument("--attack", type=float, metavar="SEC")
    parser.add_argument("--decay", type=float, metavar="SEC")
    parser.add_argument("--sustain", type=float, metavar="LEVEL", help="sustain level 0..1")
    parser.add_argument("--release", type=float, metavar="SEC")
    parser.add_argument(
        "--vibrato", metavar="RATE:CENTS", help="vibrato, for example 12:40 (12 Hz, 40 cents)"
    )
    parser.add_argument(
        "--arp",
        metavar="HZ,HZ,...",
        help="comma separated notes played in order, for example 880,1108",
    )
    parser.add_argument("--arp-step", type=float, metavar="SEC", help="seconds per arpeggio note")
    parser.add_argument(
        "--noise-mix", type=float, metavar="RATIO", help="blend in white noise 0..1"
    )
    parser.add_argument(
        "--lowpass", metavar="HZ[:HZ]", help="low-pass cutoff, or START:END for a sweep"
    )
    parser.add_argument("--highpass", type=float, metavar="HZ", help="high-pass cutoff")
    parser.add_argument(
        "--crush", type=int, metavar="BITS", help="bit depth 1..16 (16 leaves it clean)"
    )
    parser.add_argument("--decimate", type=int, metavar="N", help="hold every Nth sample")
    parser.add_argument("--peak", type=float, metavar="DBFS", help="peak target, default -1")
    parser.add_argument("--quiet", action="store_true", help="print nothing on success")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="retro-sfx",
        description=(
            "Generate 8-bit game sound effects from the standard library: "
            "eight presets, waveforms, ADSR, sweeps, arpeggios, filters and bitcrush."
        ),
        epilog=(
            "commands: retro-sfx list | retro-sfx inspect FILE... | "
            "retro-sfx PRESET [options]. Exit codes: 0 ok, 1 input error, 2 usage error."
        ),
    )
    parser.add_argument("--version", action="version", version="retro-sfx " + __version__)
    _add_sound_options(parser)
    return parser


# ---------------------------------------------------------------------------
# argument helpers
# ---------------------------------------------------------------------------


def _parse_pair(value: str, label: str, cast=float) -> Tuple[Any, Any]:
    left, _, right = value.partition(":")
    if not right:
        raise CliError("%s needs two values separated by a colon, for example 12:40" % label)
    try:
        return cast(left), cast(right)
    except ValueError:
        raise CliError("%s must be two numbers, got %r" % (label, value)) from None


def _parse_notes(value: str) -> Tuple[float, ...]:
    notes: List[float] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            notes.append(float(part))
        except ValueError:
            raise CliError("--arp must be comma separated numbers, got %r" % part) from None
    if not notes:
        raise CliError("--arp needs at least one frequency")
    return tuple(notes)


def _overrides(args: argparse.Namespace) -> Dict[str, Any]:
    values: Dict[str, Any] = {}
    simple = {
        "wave": args.wave,
        "duration": args.duration,
        "freq": args.freq,
        "freq_end": args.slide_to,
        "slide": args.slide,
        "slide_steps": args.slide_steps,
        "duty": args.duty,
        "attack": args.attack,
        "decay": args.decay,
        "sustain": args.sustain,
        "release": args.release,
        "arp_step": args.arp_step,
        "noise_mix": args.noise_mix,
        "highpass": args.highpass,
        "crush": args.crush,
        "decimate": args.decimate,
        "rate": args.rate,
        "seed": args.seed,
        "peak": args.peak,
    }
    for key, value in simple.items():
        if value is not None:
            values[key] = value
    if args.vibrato:
        rate, cents = _parse_pair(args.vibrato, "--vibrato")
        values["vibrato_rate"] = rate
        values["vibrato_cents"] = cents
    if args.arp:
        values["arpeggio"] = _parse_notes(args.arp)
    if args.lowpass:
        if ":" in args.lowpass:
            start, end = _parse_pair(args.lowpass, "--lowpass")
            values["lowpass"] = start
            values["lowpass_end"] = end
        else:
            try:
                values["lowpass"] = float(args.lowpass)
            except ValueError:
                raise CliError("--lowpass must be a frequency, got %r" % args.lowpass) from None
    return values


def _load_sound(args: argparse.Namespace) -> Sound:
    if args.from_preset:
        if args.preset:
            raise CliError(
                "--from-preset already contains the whole sound; drop the preset name %r"
                % args.preset
            )
        path = Path(args.from_preset)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise CliError("cannot read %s: %s" % (path, exc.strerror or exc)) from None
        except json.JSONDecodeError as exc:
            raise CliError("%s is not valid JSON (%s)" % (path, exc.msg)) from None
        if not isinstance(payload, dict):
            raise CliError("%s must contain a JSON object" % path)
        return replace(Sound.from_dict(payload), **_overrides(args))
    if not args.preset:
        raise CliError(
            "choose a preset (%s), or pass --from-preset FILE" % ", ".join(PRESET_ORDER)
        )
    try:
        base = get_preset(args.preset)
    except KeyError:
        raise CliError(
            "unknown preset %r; available: %s" % (args.preset, ", ".join(PRESET_ORDER))
        ) from None
    return replace(base, **_overrides(args))


def _target_paths(out: Optional[str], name: str, count: int) -> List[Path]:
    if out:
        base = Path(out)
        if base.is_dir():
            base = base / (name + ".wav")
    else:
        base = Path(name + ".wav")
    if base.suffix.lower() != ".wav":
        base = base.with_suffix(".wav")
    if count == 1:
        return [base]
    return [
        base.with_name("%s_%02d%s" % (base.stem, index + 1, base.suffix))
        for index in range(count)
    ]


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------


def _cmd_generate(argv: Sequence[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv))
    sound = _load_sound(args)
    count = max(args.vary, 1)
    if args.vary < 0:
        raise CliError("--vary needs a positive count")
    if count > 64:
        raise CliError("--vary is limited to 64 files")
    sounds = [sound] if count == 1 else [vary(sound, index) for index in range(count)]
    targets = _target_paths(args.out, sound.name, count)

    if args.save_preset:
        payload = sound.preset_dict(description=PRESET_DESCRIPTIONS.get(sound.name, ""))
        try:
            Path(args.save_preset).write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8"
            )
        except OSError as exc:
            raise CliError(
                "cannot write %s: %s" % (args.save_preset, exc.strerror or exc)
            ) from None

    for variant, target in zip(sounds, targets):
        samples = render(variant)
        try:
            write_wav16(target, samples, variant.rate)
        except OSError as exc:
            raise CliError("cannot write %s: %s" % (target, exc.strerror or exc)) from None
        if not args.quiet:
            sys.stdout.write(
                "%s  %.3f s  %d Hz  16-bit mono  peak %s  (%d frames)\n"
                % (
                    target,
                    len(samples) / float(variant.rate),
                    variant.rate,
                    format_dbfs(_peak_dbfs(samples)),
                    len(samples),
                )
            )
    return EXIT_OK


def _peak_dbfs(samples: Sequence[float]) -> Optional[float]:
    peak = max((abs(sample) for sample in samples), default=0.0)
    return 20.0 * math.log10(peak) if peak > 0 else None


def _cmd_list(argv: Sequence[str]) -> int:
    if argv:
        raise CliError("list takes no arguments")
    sys.stdout.write("%-10s %9s  %-9s %s\n" % ("NAME", "LENGTH", "WAVE", "WHAT IT IS"))
    for name in PRESET_ORDER:
        sound = get_preset(name)
        sys.stdout.write(
            "%-10s %8.3f s  %-9s %s\n"
            % (name, sound.duration, sound.wave, PRESET_DESCRIPTIONS.get(name, ""))
        )
    return EXIT_OK


def _inspect_text(wav, metrics: Dict[str, Any]) -> str:
    lines = [wav.path]
    lines.append(
        "  format     %s, %d ch, %d Hz" % (metrics["format"], wav.channels, wav.sample_rate)
    )
    lines.append("  length     %.3f s (%d frames)" % (metrics["duration"], metrics["frames"]))
    lines.append("  peak       %s" % format_dbfs(metrics["peak_dbfs"]))
    lines.append("  rms        %s" % format_dbfs(metrics["rms_dbfs"]))
    lines.append("  dc offset  %+.6f" % metrics["dc_offset"])
    if metrics["clipping_samples"]:
        lines.append(
            "  clipping   %d samples (%.2f%% of all samples)"
            % (metrics["clipping_samples"], metrics["clipping_ratio"] * 100.0)
        )
    else:
        lines.append("  clipping   none")
    return "\n".join(lines) + "\n"


def _cmd_inspect(argv: Sequence[str]) -> int:
    parser = _Parser(
        prog="retro-sfx inspect", description="Measure generated or existing WAV files."
    )
    parser.add_argument("files", nargs="+", metavar="FILE")
    parser.add_argument("--json", action="store_true", help="print the measurements as JSON")
    args = parser.parse_args(list(argv))
    results: List[Dict[str, Any]] = []
    for name in args.files:
        wav = read_wav(name)
        metrics = analyze(wav)
        metrics["path"] = str(name)
        results.append(metrics)
        if not args.json:
            sys.stdout.write(_inspect_text(wav, metrics))
    if args.json:
        payload = results[0] if len(results) == 1 else {"files": results}
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        if arguments and arguments[0] == "list":
            return _cmd_list(arguments[1:])
        if arguments and arguments[0] == "inspect":
            return _cmd_inspect(arguments[1:])
        return _cmd_generate(arguments)
    except CliError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return EXIT_ERROR
    except WavError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return EXIT_ERROR
    except ValueError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return EXIT_ERROR
    except BrokenPipeError:
        return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
