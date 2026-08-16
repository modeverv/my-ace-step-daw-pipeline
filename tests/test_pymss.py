from pathlib import Path

import pytest

from workbench.services.pymss import PymssError, PymssRunner


def make_runner(tmp_path: Path) -> PymssRunner:
    executable = tmp_path / "pymss"
    executable.write_text("#!/bin/sh\n")
    executable.chmod(0o755)
    registry = tmp_path / "registry.json"
    return PymssRunner(
        executable=executable,
        model_alias="melband_4stem_ft_large",
        device="mlx",
        registry_file=registry,
        data_root=tmp_path / "data",
        timeout_seconds=10,
    )


def test_build_command_is_fixed_argument_vector(tmp_path: Path) -> None:
    runner = make_runner(tmp_path)
    source = tmp_path / "data" / "mix.wav"
    output = tmp_path / "data" / "stems" / "raw"
    source.parent.mkdir(parents=True)
    output.mkdir(parents=True)
    source.write_bytes(b"x")

    command = runner.build_command(source, output)
    assert command == [
        str(runner.executable),
        "infer",
        "melband_4stem_ft_large",
        "-i",
        str(source.resolve()),
        "-o",
        str(output.resolve()),
        "--save-as-folder",
        "--device",
        "mlx",
        "--format",
        "wav",
    ]


def test_build_command_rejects_outside_input(tmp_path: Path) -> None:
    runner = make_runner(tmp_path)
    outside = tmp_path / "outside.wav"
    outside.write_bytes(b"x")
    output = tmp_path / "data" / "stems"
    output.mkdir(parents=True)
    with pytest.raises(ValueError):
        runner.build_command(outside, output)


def test_discover_four_stems(tmp_path: Path) -> None:
    raw = tmp_path / "raw" / "mix"
    raw.mkdir(parents=True)
    for stem in ("drums", "bass", "other", "vocals"):
        (raw / f"mix_{stem}.wav").write_bytes(stem.encode())
    found = PymssRunner.discover_stems(tmp_path / "raw")
    assert set(found) == {"drums", "bass", "other", "vocals"}


def test_discover_stems_fails_when_missing(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "mix_vocals.wav").write_bytes(b"x")
    with pytest.raises(PymssError, match="missing expected stems"):
        PymssRunner.discover_stems(raw)
