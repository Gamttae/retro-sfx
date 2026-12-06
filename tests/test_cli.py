"""CLI behaviour: file names, presets, inspection and repeatability."""

import json
import subprocess
import sys

import pytest

from retro_sfx import __version__
from retro_sfx.cli import main


def run(*args):
    return main([str(arg) for arg in args])


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as excinfo:
        run("--version")
    assert excinfo.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_list_command(capsys):
    assert run("list") == 0
    out = capsys.readouterr().out
    for name in ("jump", "coin", "laser", "explosion", "hit", "powerup", "blip", "select"):
        assert name in out
    assert "NAME" in out


def test_list_rejects_arguments(capsys):
    assert run("list", "extra") == 1
    assert "no arguments" in capsys.readouterr().err


def test_generate_uses_the_preset_name(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert run("coin") == 0
    assert (tmp_path / "coin.wav").exists()
    assert "coin.wav" in capsys.readouterr().out


def test_output_path(tmp_path):
    target = tmp_path / "pickup.wav"
    assert run("coin", "-o", target) == 0
    assert target.exists()
    assert target.stat().st_size > 44


def test_output_suffix_is_added(tmp_path):
    target = tmp_path / "pickup"
    assert run("blip", "-o", target) == 0
    assert (tmp_path / "pickup.wav").exists()


def test_output_into_an_existing_directory(tmp_path):
    out_dir = tmp_path / "sfx"
    out_dir.mkdir()
    assert run("select", "-o", out_dir) == 0
    assert (out_dir / "select.wav").exists()


def test_vary_creates_numbered_files(tmp_path, capsys):
    assert run("laser", "--vary", 3, "-o", tmp_path / "laser.wav") == 0
    names = sorted(path.name for path in tmp_path.iterdir())
    assert names == ["laser_01.wav", "laser_02.wav", "laser_03.wav"]
    assert capsys.readouterr().out.count("laser_0") == 3


def test_vary_variants_differ(tmp_path):
    assert run("coin", "--vary", 2, "-o", tmp_path / "coin.wav") == 0
    first = (tmp_path / "coin_01.wav").read_bytes()
    second = (tmp_path / "coin_02.wav").read_bytes()
    assert first != second


def test_vary_zero_is_treated_as_one(tmp_path):
    assert run("blip", "--vary", 0, "-o", tmp_path / "blip.wav") == 0
    assert (tmp_path / "blip.wav").exists()


def test_vary_upper_bound(tmp_path, capsys):
    assert run("blip", "--vary", 65, "-o", tmp_path / "blip.wav") == 1
    assert "64" in capsys.readouterr().err


def test_same_seed_same_bytes(tmp_path):
    first = tmp_path / "a.wav"
    second = tmp_path / "b.wav"
    assert run("explosion", "--seed", 42, "-o", first) == 0
    assert run("explosion", "--seed", 42, "-o", second) == 0
    assert first.read_bytes() == second.read_bytes()


def test_different_seed_changes_the_bytes(tmp_path):
    first = tmp_path / "a.wav"
    second = tmp_path / "b.wav"
    assert run("explosion", "--seed", 1, "-o", first) == 0
    assert run("explosion", "--seed", 2, "-o", second) == 0
    assert first.read_bytes() != second.read_bytes()


def test_rate_option_changes_the_header(tmp_path):
    target = tmp_path / "fast.wav"
    assert run("coin", "--rate", 44100, "-o", target) == 0
    assert int.from_bytes(target.read_bytes()[24:28], "little") == 44100


def test_duration_override_controls_frames(tmp_path, capsys):
    assert run("coin", "--duration", 0.5, "-o", tmp_path / "long.wav") == 0
    out = capsys.readouterr().out
    assert "0.500 s" in out


def test_frequency_and_wave_overrides(tmp_path, capsys):
    assert run("blip", "--wave", "sine", "--freq", 220, "-o", tmp_path / "low.wav") == 0
    assert "low.wav" in capsys.readouterr().out


def test_arpeggio_and_vibrato_options(tmp_path):
    target = tmp_path / "custom.wav"
    assert run("blip", "--arp", "440,660,880", "--arp-step", 0.02,
               "--vibrato", "12:40", "-o", target) == 0
    assert target.exists()


def test_lowpass_sweep_option(tmp_path):
    target = tmp_path / "sweep.wav"
    assert run("explosion", "--lowpass", "2000:200", "-o", target) == 0
    assert target.exists()


def test_bad_vibrato_is_reported(tmp_path, capsys):
    assert run("blip", "--vibrato", "12", "-o", tmp_path / "x.wav") == 1
    assert "--vibrato" in capsys.readouterr().err


def test_save_and_reload_preset(tmp_path):
    preset = tmp_path / "coin.json"
    first = tmp_path / "first.wav"
    second = tmp_path / "second.wav"
    assert run("coin", "--save-preset", preset, "-o", first) == 0
    payload = json.loads(preset.read_text(encoding="utf-8"))
    assert payload["software"] == "retro-sfx"
    assert payload["sound"]["name"] == "coin"
    assert payload["sound"]["arpeggio"] == [987.77, 1318.51]
    assert payload["description"]
    assert run("--from-preset", preset, "-o", second) == 0
    assert first.read_bytes() == second.read_bytes()


def test_from_preset_applies_overrides(tmp_path, capsys):
    preset = tmp_path / "coin.json"
    assert run("coin", "--save-preset", preset, "--quiet", "-o", tmp_path / "coin.wav") == 0
    assert run("--from-preset", preset, "--duration", 0.2, "-o", tmp_path / "short.wav") == 0
    assert "0.200 s" in capsys.readouterr().out


def test_from_preset_with_a_preset_name_is_rejected(tmp_path, capsys):
    preset = tmp_path / "coin.json"
    assert run("coin", "--save-preset", preset, "--quiet", "-o", tmp_path / "coin.wav") == 0
    assert run("coin", "--from-preset", preset, "-o", tmp_path / "x.wav") == 1
    assert "--from-preset" in capsys.readouterr().err


def test_from_preset_missing_file(tmp_path, capsys):
    assert run("--from-preset", tmp_path / "nope.json") == 1
    assert "cannot read" in capsys.readouterr().err


def test_from_preset_broken_json(tmp_path, capsys):
    preset = tmp_path / "bad.json"
    preset.write_text("{oops", encoding="utf-8")
    assert run("--from-preset", preset) == 1
    assert "not valid JSON" in capsys.readouterr().err


def test_from_preset_unknown_field(tmp_path, capsys):
    preset = tmp_path / "odd.json"
    preset.write_text(json.dumps({"freq": 440, "wobble": 2}), encoding="utf-8")
    assert run("--from-preset", preset) == 1
    assert "wobble" in capsys.readouterr().err


def test_unknown_preset(tmp_path, capsys):
    assert run("kazoo", "-o", tmp_path / "k.wav") == 1
    assert "unknown preset" in capsys.readouterr().err


def test_missing_preset_explains_the_choices(capsys):
    assert run() == 1
    assert "coin" in capsys.readouterr().err


def test_quiet_prints_nothing(tmp_path, capsys):
    assert run("blip", "--quiet", "-o", tmp_path / "blip.wav") == 0
    assert capsys.readouterr().out == ""


def test_inspect_text(tmp_path, capsys):
    target = tmp_path / "coin.wav"
    assert run("coin", "-o", target, "--quiet") == 0
    assert run("inspect", target) == 0
    out = capsys.readouterr().out
    assert "16-bit PCM, 1 ch, 22050 Hz" in out
    assert "0.360 s (7938 frames)" in out
    assert "peak       -1.0 dBFS" in out
    assert "clipping   none" in out


def test_inspect_json(tmp_path, capsys):
    target = tmp_path / "coin.wav"
    assert run("coin", "-o", target, "--quiet") == 0
    assert run("inspect", "--json", target) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["sample_rate"] == 22050
    assert payload["frames"] == 7938
    assert payload["peak_dbfs"] == pytest.approx(-1.0, abs=0.05)
    assert payload["clipping_samples"] == 0


def test_inspect_multiple_files_json(tmp_path, capsys):
    assert run("blip", "-o", tmp_path / "blip.wav", "--quiet") == 0
    assert run("select", "-o", tmp_path / "select.wav", "--quiet") == 0
    assert run("inspect", "--json", tmp_path / "blip.wav", tmp_path / "select.wav") == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["files"]) == 2


def test_inspect_missing_file(tmp_path, capsys):
    assert run("inspect", tmp_path / "nope.wav") == 1
    assert "cannot read" in capsys.readouterr().err


def test_inspect_non_wav(tmp_path, capsys):
    path = tmp_path / "x.wav"
    path.write_text("not audio", encoding="utf-8")
    assert run("inspect", path) == 1
    assert "not a RIFF/WAVE" in capsys.readouterr().err


def test_usage_error_exits_two(capsys):
    with pytest.raises(SystemExit) as excinfo:
        run("--nope")
    assert excinfo.value.code == 2


def test_invalid_option_value_is_exit_one(tmp_path, capsys):
    assert run("blip", "--rate", 100, "-o", tmp_path / "x.wav") == 1
    assert "rate" in capsys.readouterr().err


def test_module_entry_point(tmp_path):
    target = tmp_path / "blip.wav"
    result = subprocess.run(
        [sys.executable, "-m", "retro_sfx", "blip", "-o", str(target), "--quiet"],
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0
    assert target.exists()
