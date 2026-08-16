from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from workbench.db import Database
from workbench.jobs import JobManager
from workbench.models import CandidatePatch, GenerationRequest, ProjectCreate, RevealRequest
from workbench.profiles import ProfileSet, load_profiles
from workbench.services.acestep import AceStepClient, AceStepError
from workbench.services.exporter import DawExporter
from workbench.services.pymss import EXPECTED_STEMS, PymssRunner
from workbench.settings import Settings, get_settings
from workbench.utils import (
    ensure_within,
    load_json,
    new_id,
    relative_media_url,
    safe_filename_suffix,
)


PACKAGE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(PACKAGE_DIR / "templates"))


def _not_found(kind: str, object_id: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{kind} not found: {object_id}")


def _serialize_project(project: dict[str, Any], settings: Settings) -> dict[str, Any]:
    value = dict(project)
    reference = value.get("reference_path")
    value["reference_url"] = None
    if reference and Path(reference).is_file():
        value["reference_url"] = relative_media_url(
            Path(reference),
            settings.data_path,
            settings.output_path,
        )
    return value


def _serialize_candidate(candidate: dict[str, Any], settings: Settings) -> dict[str, Any]:
    value = dict(candidate)
    value["request"] = load_json(value.pop("request_json"), {})
    value["metadata"] = load_json(value.pop("metadata_json"), {})
    audio = Path(value["audio_path"])
    value["audio_url"] = (
        relative_media_url(audio, settings.data_path, settings.output_path)
        if audio.is_file()
        else None
    )
    value["stems"] = {}
    stems_dir = value.get("stems_dir")
    if stems_dir:
        root = Path(stems_dir)
        for stem in EXPECTED_STEMS:
            path = root / f"{stem}.wav"
            if path.is_file():
                value["stems"][stem] = relative_media_url(
                    path,
                    settings.data_path,
                    settings.output_path,
                )
    return value


def _serialize_job(job: dict[str, Any]) -> dict[str, Any]:
    value = dict(job)
    value["payload"] = load_json(value.pop("payload_json"), {})
    return value


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    resolved_settings.ensure_directories()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        profiles = load_profiles(resolved_settings.profiles_path)
        db = Database(resolved_settings.database_file)
        ace = AceStepClient(
            base_url=resolved_settings.acestep_api_base,
            api_key=resolved_settings.acestep_api_key,
        )
        pymss = PymssRunner(
            executable=resolved_settings.pymss_executable,
            model_alias=resolved_settings.pymss_model_alias,
            device=resolved_settings.pymss_device,
            registry_file=resolved_settings.pymss_registry_file,
            data_root=resolved_settings.data_path,
            timeout_seconds=resolved_settings.separation_timeout_seconds,
        )
        exporter = DawExporter(
            ffmpeg_bin=resolved_settings.ffmpeg_bin,
            sample_rate=resolved_settings.export_sample_rate,
            data_root=resolved_settings.data_path,
            output_root=resolved_settings.output_path,
            timeout_seconds=resolved_settings.export_timeout_seconds,
            model_alias=resolved_settings.pymss_model_alias,
            model_type=resolved_settings.pymss_model_type,
        )
        jobs = JobManager(
            db=db,
            settings=resolved_settings,
            profiles=profiles,
            ace=ace,
            pymss=pymss,
            exporter=exporter,
        )
        app.state.settings = resolved_settings
        app.state.profiles = profiles
        app.state.db = db
        app.state.ace = ace
        app.state.jobs = jobs
        await jobs.start()
        try:
            yield
        finally:
            await jobs.stop()
            await ace.close()
            db.close()

    app = FastAPI(
        title="ACE Music Workbench",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.mount(
        "/static",
        StaticFiles(directory=str(PACKAGE_DIR / "static")),
        name="static",
    )

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={"title": "ACE Music Workbench"},
        )

    @app.get("/api/health")
    async def health(request: Request) -> dict[str, Any]:
        ace_state: dict[str, Any]
        try:
            ace_state = {"ok": True, "data": await request.app.state.ace.health()}
        except Exception as exc:
            ace_state = {"ok": False, "error": str(exc)}
        return {
            "ok": True,
            "workbench": "ready",
            "queue_size": request.app.state.jobs.queue.qsize(),
            "ace_step": ace_state,
        }

    @app.get("/api/acestep/models")
    async def ace_models(request: Request) -> dict[str, Any]:
        try:
            return {"ok": True, "data": await request.app.state.ace.models()}
        except AceStepError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/bootstrap")
    async def bootstrap(
        request: Request,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        settings: Settings = request.app.state.settings
        profiles: ProfileSet = request.app.state.profiles
        db: Database = request.app.state.db

        projects = [_serialize_project(item, settings) for item in db.list_projects()]
        if project_id is None and projects:
            project_id = projects[0]["id"]

        project = db.get_project(project_id) if project_id else None
        candidates: list[dict[str, Any]] = []
        jobs: list[dict[str, Any]] = []
        if project is not None:
            candidates = [
                _serialize_candidate(item, settings)
                for item in db.list_candidates(project["id"])
            ]
            jobs = [
                _serialize_job(item)
                for item in db.list_jobs(project_id=project["id"], limit=50)
            ]

        return {
            "projects": projects,
            "project": _serialize_project(project, settings) if project else None,
            "candidates": candidates,
            "jobs": jobs,
            "profiles": {
                name: {
                    "name": profile.name,
                    "label": profile.label,
                    "model": profile.model,
                    "inference_steps": profile.inference_steps,
                    "description": profile.description,
                }
                for name, profile in profiles.profiles.items()
            },
            "limits": {
                "min_duration": profiles.limits.min_duration,
                "max_duration": profiles.limits.max_duration,
                "max_batch_size": profiles.limits.max_batch_size,
                "default_duration": profiles.limits.default_duration,
                "default_batch_size": profiles.limits.default_batch_size,
                "default_reference_strength": profiles.limits.default_reference_strength,
            },
        }

    @app.post("/api/projects", status_code=201)
    async def create_project(request: Request, body: ProjectCreate) -> dict[str, Any]:
        db: Database = request.app.state.db
        settings: Settings = request.app.state.settings
        project = db.create_project(body.name)
        (settings.projects_path / project["id"]).mkdir(parents=True, exist_ok=True)
        return _serialize_project(project, settings)

    @app.post("/api/projects/{project_id}/reference")
    async def upload_reference(
        request: Request,
        project_id: str,
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        db: Database = request.app.state.db
        settings: Settings = request.app.state.settings
        project = db.get_project(project_id)
        if project is None:
            raise _not_found("project", project_id)

        try:
            suffix = safe_filename_suffix(file.filename)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        reference_dir = ensure_within(
            settings.projects_path / project_id / "reference",
            settings.data_path,
        )
        reference_dir.mkdir(parents=True, exist_ok=True)
        upload_id = new_id()
        temporary = reference_dir / f"{upload_id}{suffix}.part"
        destination = reference_dir / f"{upload_id}{suffix}"
        total = 0
        try:
            with temporary.open("wb") as target:
                while chunk := await file.read(1024 * 1024):
                    total += len(chunk)
                    if total > settings.max_upload_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"upload exceeds {settings.max_upload_mb} MB",
                        )
                    target.write(chunk)
            if total == 0:
                raise HTTPException(status_code=400, detail="uploaded file is empty")
            temporary.replace(destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        finally:
            await file.close()

        # Uploads are immutable. Older references are retained so queued jobs and
        # historical candidate metadata never point at overwritten bytes.
        updated = db.set_project_reference(project_id, str(destination))
        return _serialize_project(updated, settings)

    @app.delete("/api/projects/{project_id}/reference")
    async def delete_reference(request: Request, project_id: str) -> dict[str, Any]:
        db: Database = request.app.state.db
        settings: Settings = request.app.state.settings
        project = db.get_project(project_id)
        if project is None:
            raise _not_found("project", project_id)
        # Clear the active pointer but retain immutable reference bytes for
        # reproducibility and for jobs already queued with this reference.
        updated = db.set_project_reference(project_id, None)
        return _serialize_project(updated, settings)

    @app.post("/api/projects/{project_id}/generate", status_code=202)
    async def generate(
        request: Request,
        project_id: str,
        body: GenerationRequest,
    ) -> dict[str, Any]:
        db: Database = request.app.state.db
        profiles: ProfileSet = request.app.state.profiles
        project = db.get_project(project_id)
        if project is None:
            raise _not_found("project", project_id)
        try:
            profiles.get(body.profile)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not profiles.limits.min_duration <= body.duration <= profiles.limits.max_duration:
            raise HTTPException(status_code=400, detail="duration is outside profile limits")
        if body.batch_size > profiles.limits.max_batch_size:
            raise HTTPException(status_code=400, detail="batch_size is outside profile limits")

        payload = body.model_dump()
        payload["reference_path"] = project.get("reference_path")
        job = await request.app.state.jobs.enqueue(
            kind="generate",
            project_id=project_id,
            candidate_id=None,
            payload=payload,
        )
        return _serialize_job(job)

    @app.patch("/api/candidates/{candidate_id}")
    async def patch_candidate(
        request: Request,
        candidate_id: str,
        body: CandidatePatch,
    ) -> dict[str, Any]:
        db: Database = request.app.state.db
        settings: Settings = request.app.state.settings
        if db.get_candidate(candidate_id) is None:
            raise _not_found("candidate", candidate_id)
        changes: dict[str, Any] = {}
        if body.status is not None:
            changes["review_status"] = body.status
        if body.note is not None:
            changes["note"] = body.note
        updated = db.update_candidate(candidate_id, **changes)
        return _serialize_candidate(updated, settings)

    @app.post("/api/candidates/{candidate_id}/separate", status_code=202)
    async def separate(request: Request, candidate_id: str) -> dict[str, Any]:
        db: Database = request.app.state.db
        candidate = db.get_candidate(candidate_id)
        if candidate is None:
            raise _not_found("candidate", candidate_id)
        job = await request.app.state.jobs.enqueue(
            kind="separate",
            project_id=candidate["project_id"],
            candidate_id=candidate_id,
            payload={},
        )
        return _serialize_job(job)

    @app.post("/api/candidates/{candidate_id}/export", status_code=202)
    async def export_candidate(request: Request, candidate_id: str) -> dict[str, Any]:
        db: Database = request.app.state.db
        candidate = db.get_candidate(candidate_id)
        if candidate is None:
            raise _not_found("candidate", candidate_id)
        if not candidate.get("stems_dir"):
            raise HTTPException(status_code=409, detail="run stem separation first")
        job = await request.app.state.jobs.enqueue(
            kind="export",
            project_id=candidate["project_id"],
            candidate_id=candidate_id,
            payload={},
        )
        return _serialize_job(job)

    @app.get("/api/jobs/{job_id}")
    async def get_job(request: Request, job_id: str) -> dict[str, Any]:
        job = request.app.state.db.get_job(job_id)
        if job is None:
            raise _not_found("job", job_id)
        return _serialize_job(job)

    @app.post("/api/candidates/{candidate_id}/reveal")
    async def reveal_candidate(
        request: Request,
        candidate_id: str,
        body: RevealRequest,
    ) -> dict[str, Any]:
        db: Database = request.app.state.db
        settings: Settings = request.app.state.settings
        candidate = db.get_candidate(candidate_id)
        if candidate is None:
            raise _not_found("candidate", candidate_id)

        if body.target == "candidate":
            path = Path(candidate["audio_path"])
        elif body.target == "stems":
            if not candidate.get("stems_dir"):
                raise HTTPException(status_code=409, detail="candidate has no stems")
            path = Path(candidate["stems_dir"])
        else:
            if not candidate.get("export_path"):
                raise HTTPException(status_code=409, detail="candidate has no export")
            path = Path(candidate["export_path"])

        try:
            safe_path = ensure_within(
                path,
                [settings.data_path, settings.output_path],
                must_exist=True,
            )
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        command = ["open", "-R", str(safe_path)] if safe_path.is_file() else ["open", str(safe_path)]
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            raise HTTPException(
                status_code=500,
                detail=stderr.decode(errors="replace").strip() or "open command failed",
            )
        return {"ok": True, "path": str(safe_path)}

    @app.post("/api/open/ace-studio")
    async def open_ace_studio() -> dict[str, Any]:
        process = await asyncio.create_subprocess_exec(
            "open",
            "-a",
            "ACE Studio",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            raise HTTPException(
                status_code=500,
                detail=stderr.decode(errors="replace").strip()
                or "ACE Studio could not be opened",
            )
        return {"ok": True}

    @app.get("/media/{namespace}/{relative_path:path}")
    async def media(
        request: Request,
        namespace: str,
        relative_path: str,
    ) -> FileResponse:
        settings: Settings = request.app.state.settings
        roots = {
            "data": settings.data_path,
            "output": settings.output_path,
        }
        root = roots.get(namespace)
        if root is None:
            raise HTTPException(status_code=404, detail="unknown media namespace")
        try:
            path = ensure_within(root / relative_path, root, must_exist=True)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail="media path is not a file")
        try:
            safe_filename_suffix(path.name)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="media type is not exposed") from exc
        return FileResponse(path)

    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "workbench.main:app",
        host=settings.workbench_bind,
        port=settings.workbench_port,
        log_level=settings.workbench_log_level,
        reload=False,
    )


if __name__ == "__main__":
    run()
