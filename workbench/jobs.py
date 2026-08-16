from __future__ import annotations

import asyncio
import json
import shutil
import traceback
from pathlib import Path
from typing import Any

from workbench.db import Database
from workbench.profiles import ProfileSet
from workbench.services.acestep import AceStepClient
from workbench.services.exporter import DawExporter
from workbench.services.pymss import PymssRunner
from workbench.settings import Settings
from workbench.utils import dump_json, ensure_within, new_id, utc_now


class JobManager:
    """Single-worker queue that serializes all accelerator-heavy operations."""

    def __init__(
        self,
        *,
        db: Database,
        settings: Settings,
        profiles: ProfileSet,
        ace: AceStepClient,
        pymss: PymssRunner,
        exporter: DawExporter,
    ):
        self.db = db
        self.settings = settings
        self.profiles = profiles
        self.ace = ace
        self.pymss = pymss
        self.exporter = exporter
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self._worker_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if self._worker_task is None:
            self._worker_task = asyncio.create_task(
                self._worker(),
                name="ace-music-workbench-job-worker",
            )

    async def stop(self) -> None:
        if self._worker_task is None:
            return
        self._worker_task.cancel()
        try:
            await self._worker_task
        except asyncio.CancelledError:
            pass
        self._worker_task = None

    async def enqueue(
        self,
        *,
        kind: str,
        project_id: str,
        candidate_id: str | None,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        job_id = new_id()
        log_path = self.settings.job_logs_path / f"{job_id}.log"
        job = self.db.create_job(
            kind=kind,
            project_id=project_id,
            candidate_id=candidate_id,
            payload=payload,
            log_path=str(log_path),
            job_id=job_id,
        )
        await self.queue.put(job_id)
        return job

    async def _worker(self) -> None:
        while True:
            job_id = await self.queue.get()
            try:
                await self._execute(job_id)
            finally:
                self.queue.task_done()

    async def _execute(self, job_id: str) -> None:
        job = self.db.get_job(job_id)
        if job is None:
            return
        log_path = Path(job["log_path"])
        log_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(job["payload_json"])

        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"[{utc_now()}] start job={job_id} kind={job['kind']}\n")
            log.write(dump_json(payload) + "\n")

        self.db.update_job(
            job_id,
            status="running",
            progress=0.01,
            message=f"Running {job['kind']}",
        )

        async def progress(fraction: float, message: str) -> None:
            self.db.update_job(job_id, progress=fraction, message=message)

        try:
            if job["kind"] == "generate":
                await self._generate(job, payload, log_path, progress)
            elif job["kind"] == "separate":
                await self._separate(job, log_path, progress)
            elif job["kind"] == "export":
                await self._export(job, log_path, progress)
            else:
                raise ValueError(f"unknown job kind: {job['kind']}")
            current = self.db.get_job(job_id)
            message = current["message"] if current else "Completed"
            self.db.update_job(
                job_id,
                status="succeeded",
                progress=1.0,
                message=message,
            )
            with log_path.open("a", encoding="utf-8") as log:
                log.write(f"[{utc_now()}] succeeded\n")
        except asyncio.CancelledError:
            self.db.update_job(
                job_id,
                status="failed",
                message="Workbench stopped while the job was running.",
            )
            raise
        except Exception as exc:
            with log_path.open("a", encoding="utf-8") as log:
                log.write(f"[{utc_now()}] failed: {exc}\n")
                log.write(traceback.format_exc() + "\n")
            self.db.update_job(
                job_id,
                status="failed",
                message=f"{type(exc).__name__}: {exc}",
            )

    async def _generate(
        self,
        job: dict[str, Any],
        request: dict[str, Any],
        log_path: Path,
        progress: Any,
    ) -> None:
        project = self.db.get_project(job["project_id"])
        if project is None:
            raise KeyError(f"unknown project: {job['project_id']}")

        profile = self.profiles.get(request["profile"])
        parameters = profile.api_parameters()
        parameters.update(
            {
                "prompt": request.get("prompt", ""),
                "lyrics": request.get("lyrics", ""),
                "vocal_language": request.get("vocal_language", "ja"),
                "audio_duration": request.get("duration"),
                "bpm": request.get("bpm"),
                "key_scale": request.get("key_scale", ""),
                "time_signature": request.get("time_signature", "4"),
                "batch_size": request.get("batch_size", 1),
                "use_random_seed": request.get("use_random_seed", True),
                "seed": request.get("seed", -1),
                "audio_cover_strength": request.get("reference_strength", 0.2),
                "audio_format": "wav",
                "task_type": "text2music",
            }
        )
        parameters = {key: value for key, value in parameters.items() if value is not None}

        reference: Path | None = None
        reference_path = request.get("reference_path")
        if reference_path:
            reference = ensure_within(
                reference_path,
                self.settings.data_path,
                must_exist=True,
            )

        generation_root = ensure_within(
            self.settings.projects_path
            / project["id"]
            / "generations"
            / job["id"],
            self.settings.data_path,
        )
        generation_root.mkdir(parents=True, exist_ok=True)

        task_id, records, downloaded, task = await self.ace.generate(
            parameters,
            reference_audio=reference,
            output_dir=generation_root / "downloads",
            timeout_seconds=self.settings.generation_timeout_seconds,
            poll_seconds=self.settings.ace_poll_seconds,
            progress=progress,
        )

        created_candidates: list[str] = []
        for index, (record, downloaded_path) in enumerate(
            zip(records, downloaded, strict=True),
            start=1,
        ):
            candidate_id = new_id()
            candidate_dir = ensure_within(
                generation_root / candidate_id,
                self.settings.data_path,
            )
            candidate_dir.mkdir(parents=True, exist_ok=True)
            mix_path = candidate_dir / "mix.wav"
            downloaded_path.replace(mix_path)

            metadata = {
                "ace_task_id": task_id,
                "take_index": index,
                "ace_result": record,
                "ace_task": task,
                "reference_path": str(reference) if reference else None,
                "generated_at": utc_now(),
            }
            candidate = self.db.create_candidate(
                project_id=project["id"],
                profile=profile.name,
                model=str(record.get("dit_model") or profile.model),
                prompt=str(record.get("prompt") or request.get("prompt", "")),
                lyrics=str(record.get("lyrics") or request.get("lyrics", "")),
                request={
                    "ui": request,
                    "ace_parameters": parameters,
                },
                metadata=metadata,
                audio_path=str(mix_path),
                candidate_id=candidate_id,
            )
            created_candidates.append(candidate["id"])
            if index == 1:
                self.db.update_job(job["id"], candidate_id=candidate["id"])

        shutil.rmtree(generation_root / "downloads", ignore_errors=True)
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"ACE task_id={task_id}\n")
            log.write(f"created_candidates={created_candidates}\n")
        self.db.update_job(
            job["id"],
            progress=0.99,
            message=f"Generated {len(created_candidates)} candidate(s)",
        )

    async def _separate(
        self,
        job: dict[str, Any],
        log_path: Path,
        progress: Any,
    ) -> None:
        candidate_id = job.get("candidate_id")
        if not candidate_id:
            raise ValueError("separation job has no candidate_id")
        candidate = self.db.get_candidate(candidate_id)
        if candidate is None:
            raise KeyError(f"unknown candidate: {candidate_id}")
        mix = ensure_within(
            candidate["audio_path"],
            self.settings.data_path,
            must_exist=True,
        )

        stems_root = ensure_within(mix.parent / "stems", self.settings.data_path)
        stems_root.mkdir(parents=True, exist_ok=True)
        stage_root = ensure_within(
            stems_root / f".stage-{job['id']}",
            self.settings.data_path,
        )
        backup_root = ensure_within(
            stems_root / f".backup-{job['id']}",
            self.settings.data_path,
        )
        shutil.rmtree(stage_root, ignore_errors=True)
        shutil.rmtree(backup_root, ignore_errors=True)
        raw_stage = stage_root / "raw"
        normalized_stage = stage_root / "normalized"

        try:
            await progress(0.08, "Starting pymss 4-stem separation")
            stems = await self.pymss.separate(
                input_audio=mix,
                raw_output_dir=raw_stage,
                normalized_output_dir=normalized_stage,
                log_path=log_path,
            )

            # Keep the previous successful stems available while pymss runs.
            # Swap both directories only after all four new stems were verified.
            backup_root.mkdir(parents=True, exist_ok=True)
            backed_up: list[str] = []
            installed: list[str] = []
            try:
                for name in ("raw", "normalized"):
                    current = stems_root / name
                    if current.exists():
                        current.replace(backup_root / name)
                        backed_up.append(name)
                for name in ("raw", "normalized"):
                    (stage_root / name).replace(stems_root / name)
                    installed.append(name)
            except BaseException:
                for name in installed:
                    shutil.rmtree(stems_root / name, ignore_errors=True)
                for name in backed_up:
                    saved = backup_root / name
                    if saved.exists():
                        saved.replace(stems_root / name)
                raise
            else:
                shutil.rmtree(backup_root, ignore_errors=True)

            normalized_dir = stems_root / "normalized"
            self.db.update_candidate(candidate_id, stems_dir=str(normalized_dir))
            await progress(0.98, "Separated: " + ", ".join(sorted(stems)))
        finally:
            shutil.rmtree(stage_root, ignore_errors=True)

    async def _export(
        self,
        job: dict[str, Any],
        log_path: Path,
        progress: Any,
    ) -> None:
        candidate_id = job.get("candidate_id")
        if not candidate_id:
            raise ValueError("export job has no candidate_id")
        candidate = self.db.get_candidate(candidate_id)
        if candidate is None:
            raise KeyError(f"unknown candidate: {candidate_id}")
        project = self.db.get_project(candidate["project_id"])
        if project is None:
            raise KeyError(f"unknown project: {candidate['project_id']}")

        await progress(0.08, "Preparing DAW export")
        export_path = await self.exporter.export(
            project=project,
            candidate=candidate,
            log_path=log_path,
        )
        self.db.update_candidate(candidate_id, export_path=str(export_path))
        await progress(0.98, f"Exported to {export_path}")
