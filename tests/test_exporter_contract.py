import json
import shutil
from pathlib import Path

import pytest

from workbench.services.exporter import DawExporter


class CopyingExporter(DawExporter):
    async def _convert(self, source: Path, destination: Path, log_path: Path) -> None:
        shutil.copy2(source, destination)


@pytest.mark.asyncio
async def test_export_contract(tmp_path: Path) -> None:
    data = tmp_path / "data"
    output = tmp_path / "output"
    candidate_dir = data / "projects" / "p" / "generations" / "j" / "c"
    stems = candidate_dir / "stems" / "normalized"
    stems.mkdir(parents=True)
    output.mkdir()
    mix = candidate_dir / "mix.wav"
    mix.write_bytes(b"mix")
    for stem in ("drums", "bass", "other", "vocals"):
        (stems / f"{stem}.wav").write_bytes(stem.encode())

    exporter = CopyingExporter(
        ffmpeg_bin="ffmpeg",
        sample_rate=44100,
        data_root=data,
        output_root=output,
        model_alias="custom_alias",
        model_type="custom_type",
    )
    project = {
        "id": "project12345678",
        "name": "Project",
        "slug": "project",
        "reference_path": None,
    }
    candidate = {
        "id": "candidate1",
        "project_id": project["id"],
        "review_status": "kept",
        "note": "",
        "profile": "quality",
        "model": "acestep-v15-xl-sft",
        "prompt": "prompt",
        "lyrics": "lyrics",
        "request_json": "{}",
        "metadata_json": "{}",
        "audio_path": str(mix),
        "stems_dir": str(stems),
        "created_at": "2026-01-01T00:00:00+00:00",
    }

    result = await exporter.export(
        project=project,
        candidate=candidate,
        log_path=data / "log.txt",
    )
    expected = {
        "00_mix.wav",
        "00_mix_original.wav",
        "01_drums.wav",
        "02_bass.wav",
        "03_other.wav",
        "04_vocals.wav",
        "prompt.txt",
        "lyrics.txt",
        "manifest.json",
        "README_IMPORT.txt",
    }
    assert {path.name for path in result.iterdir()} == expected
    manifest = json.loads((result / "manifest.json").read_text())
    assert manifest["audio_contract"]["sample_rate"] == 44100
    assert manifest["audio_contract"]["normalization"] is False
    assert manifest["separation"]["model_alias"] == "custom_alias"
    assert manifest["separation"]["model_type"] == "custom_type"
