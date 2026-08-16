from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

from workbench.services.pymss import EXPECTED_STEMS
from workbench.utils import ensure_within, sha256_file, utc_now


class ExportError(RuntimeError):
    pass


class DawExporter:
    def __init__(
        self,
        *,
        ffmpeg_bin: str,
        sample_rate: int,
        data_root: Path,
        output_root: Path,
        timeout_seconds: float = 1800.0,
        model_alias: str = "melband_4stem_ft_large",
        model_type: str = "mel_band_roformer",
    ):
        self.ffmpeg_bin = ffmpeg_bin
        self.sample_rate = sample_rate
        self.data_root = data_root
        self.output_root = output_root
        self.timeout_seconds = timeout_seconds
        self.model_alias = model_alias
        self.model_type = model_type

    async def _convert(self, source: Path, destination: Path, log_path: Path) -> None:
        command = [
            self.ffmpeg_bin,
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            str(source),
            "-map_metadata",
            "-1",
            "-vn",
            "-ar",
            str(self.sample_rate),
            "-ac",
            "2",
            "-c:a",
            "pcm_f32le",
            str(destination),
        ]
        with log_path.open("ab") as log:
            log.write(("\n$ " + " ".join(command) + "\n").encode())
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=log,
                stderr=asyncio.subprocess.STDOUT,
            )
            try:
                return_code = await asyncio.wait_for(
                    process.wait(),
                    timeout=self.timeout_seconds,
                )
            except asyncio.CancelledError:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=10)
                except TimeoutError:
                    process.kill()
                    await process.wait()
                raise
            except TimeoutError:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=10)
                except TimeoutError:
                    process.kill()
                    await process.wait()
                raise TimeoutError(
                    f"ffmpeg export timed out after {self.timeout_seconds:.0f}s"
                ) from None
        if return_code != 0:
            raise ExportError(f"ffmpeg failed with code {return_code}; see {log_path}")

    async def export(
        self,
        *,
        project: dict[str, Any],
        candidate: dict[str, Any],
        log_path: Path,
    ) -> Path:
        mix = ensure_within(candidate["audio_path"], self.data_root, must_exist=True)
        stems_dir = candidate.get("stems_dir")
        if not stems_dir:
            raise ExportError("candidate has not been separated")
        stems_root = ensure_within(stems_dir, self.data_root, must_exist=True)

        stem_paths: dict[str, Path] = {}
        for stem in EXPECTED_STEMS:
            path = ensure_within(stems_root / f"{stem}.wav", self.data_root, must_exist=True)
            stem_paths[stem] = path

        project_folder = f"{project['slug']}__{project['id'][:8]}"
        final_dir = ensure_within(
            self.output_root / project_folder / candidate["id"],
            self.output_root,
        )
        stage_dir = final_dir.with_name(final_dir.name + ".stage")
        backup_dir = final_dir.with_name(final_dir.name + ".old")
        shutil.rmtree(stage_dir, ignore_errors=True)
        stage_dir.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            original_mix = stage_dir / "00_mix_original.wav"
            shutil.copy2(mix, original_mix)
            await self._convert(mix, stage_dir / "00_mix.wav", log_path)

            ordered = {
                "drums": "01_drums.wav",
                "bass": "02_bass.wav",
                "other": "03_other.wav",
                "vocals": "04_vocals.wav",
            }
            for stem, filename in ordered.items():
                await self._convert(stem_paths[stem], stage_dir / filename, log_path)

            (stage_dir / "prompt.txt").write_text(
                candidate.get("prompt", "") + "\n",
                encoding="utf-8",
            )
            (stage_dir / "lyrics.txt").write_text(
                candidate.get("lyrics", "") + "\n",
                encoding="utf-8",
            )

            manifest = {
                "schema_version": 1,
                "exported_at": utc_now(),
                "project": {
                    "id": project["id"],
                    "name": project["name"],
                    "slug": project["slug"],
                    "reference_path": project.get("reference_path"),
                },
                "candidate": {
                    "id": candidate["id"],
                    "profile": candidate["profile"],
                    "model": candidate["model"],
                    "review_status": candidate["review_status"],
                    "note": candidate.get("note", ""),
                    "created_at": candidate["created_at"],
                    "request": json.loads(candidate["request_json"]),
                    "metadata": json.loads(candidate["metadata_json"]),
                },
                "separation": {
                    "model_alias": self.model_alias,
                    "model_type": self.model_type,
                    "expected_stems": list(EXPECTED_STEMS),
                },
                "audio_contract": {
                    "sample_rate": self.sample_rate,
                    "channels": 2,
                    "codec": "pcm_f32le",
                    "normalization": False,
                    "timeline_start_seconds": 0,
                },
                "files": {},
            }
            for path in sorted(stage_dir.glob("*")):
                if path.is_file() and path.name != "manifest.json":
                    manifest["files"][path.name] = {
                        "bytes": path.stat().st_size,
                        "sha256": sha256_file(path),
                    }

            (stage_dir / "README_IMPORT.txt").write_text(
                "\n".join(
                    [
                        "DAW / ACE Studio import",
                        "=======================",
                        "",
                        "1. 01_drums.wav, 02_bass.wav, 03_other.wav, 04_vocals.wav",
                        "   を同時に選択して、同じタイムライン位置（0秒）へ配置します。",
                        "2. 00_mix.wav は比較用。00_mix_original.wav は生成原本です。",
                        "3. 書き出し時のラウドネス正規化、EQ、リミットはしていません。",
                        f"4. 全DAW用WAVは {self.sample_rate} Hz / stereo / 32-bit float PCMです。",
                        "5. ACE Studioでは必要なステムだけをdragし、AI Vocal等へ引き継ぎます。",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            # README was created after the first hash pass, so record it now.
            readme = stage_dir / "README_IMPORT.txt"
            manifest["files"][readme.name] = {
                "bytes": readme.stat().st_size,
                "sha256": sha256_file(readme),
            }
            (stage_dir / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

            shutil.rmtree(backup_dir, ignore_errors=True)
            if final_dir.exists():
                final_dir.replace(backup_dir)
            stage_dir.replace(final_dir)
            shutil.rmtree(backup_dir, ignore_errors=True)
            return final_dir
        except BaseException:
            shutil.rmtree(stage_dir, ignore_errors=True)
            if backup_dir.exists() and not final_dir.exists():
                backup_dir.replace(final_dir)
            raise
