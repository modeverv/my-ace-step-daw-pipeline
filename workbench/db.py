from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from workbench.utils import new_id, slugify, utc_now


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    reference_path TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidates (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    review_status TEXT NOT NULL DEFAULT 'unreviewed'
        CHECK (review_status IN ('unreviewed', 'starred', 'kept', 'rejected')),
    note TEXT NOT NULL DEFAULT '',
    profile TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt TEXT NOT NULL,
    lyrics TEXT NOT NULL,
    request_json TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    stems_dir TEXT,
    export_path TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_candidates_project_created
ON candidates(project_id, created_at DESC);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('generate', 'separate', 'export')),
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    candidate_id TEXT REFERENCES candidates(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    progress REAL NOT NULL DEFAULT 0.0,
    message TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL,
    log_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_project_created
ON jobs(project_id, created_at DESC);
"""


class Database:
    """Small SQLite repository used from the single-process workbench."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            str(path),
            timeout=30,
            isolation_level=None,
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA synchronous=NORMAL")
            self._connection.execute("PRAGMA busy_timeout=30000")
            self._connection.executescript(SCHEMA)
        self.fail_interrupted_jobs()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except Exception:
                self._connection.execute("ROLLBACK")
                raise
            else:
                self._connection.execute("COMMIT")

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def fail_interrupted_jobs(self) -> None:
        now = utc_now()
        with self._lock:
            self._connection.execute(
                """
                UPDATE jobs
                SET status = 'failed',
                    message = 'Workbench restarted before this job completed.',
                    updated_at = ?
                WHERE status IN ('queued', 'running')
                """,
                (now,),
            )

    def create_project(self, name: str) -> dict[str, Any]:
        now = utc_now()
        project_id = new_id()
        record = {
            "id": project_id,
            "name": name,
            "slug": slugify(name),
            "reference_path": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._connection.execute(
                """
                INSERT INTO projects
                    (id, name, slug, reference_path, created_at, updated_at)
                VALUES
                    (:id, :name, :slug, :reference_path, :created_at, :updated_at)
                """,
                record,
            )
        return record

    def list_projects(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT p.*,
                       COUNT(c.id) AS candidate_count
                FROM projects p
                LEFT JOIN candidates c ON c.project_id = p.id
                GROUP BY p.id
                ORDER BY p.updated_at DESC, p.created_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
        return self._row(row)

    def set_project_reference(self, project_id: str, path: str | None) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            cursor = self._connection.execute(
                """
                UPDATE projects
                SET reference_path = ?, updated_at = ?
                WHERE id = ?
                """,
                (path, now, project_id),
            )
        if cursor.rowcount != 1:
            raise KeyError(f"unknown project: {project_id}")
        project = self.get_project(project_id)
        assert project is not None
        return project

    def create_candidate(
        self,
        *,
        project_id: str,
        profile: str,
        model: str,
        prompt: str,
        lyrics: str,
        request: dict[str, Any],
        metadata: dict[str, Any],
        audio_path: str,
        candidate_id: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        record = {
            "id": candidate_id or new_id(),
            "project_id": project_id,
            "review_status": "unreviewed",
            "note": "",
            "profile": profile,
            "model": model,
            "prompt": prompt,
            "lyrics": lyrics,
            "request_json": json.dumps(request, ensure_ascii=False, sort_keys=True),
            "metadata_json": json.dumps(metadata, ensure_ascii=False, sort_keys=True),
            "audio_path": audio_path,
            "stems_dir": None,
            "export_path": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._connection.execute(
                """
                INSERT INTO candidates (
                    id, project_id, review_status, note, profile, model,
                    prompt, lyrics, request_json, metadata_json, audio_path,
                    stems_dir, export_path, created_at, updated_at
                ) VALUES (
                    :id, :project_id, :review_status, :note, :profile, :model,
                    :prompt, :lyrics, :request_json, :metadata_json, :audio_path,
                    :stems_dir, :export_path, :created_at, :updated_at
                )
                """,
                record,
            )
            self._connection.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?",
                (now, project_id),
            )
        return record

    def list_candidates(self, project_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT * FROM candidates
                WHERE project_id = ?
                ORDER BY created_at DESC
                """,
                (project_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM candidates WHERE id = ?",
                (candidate_id,),
            ).fetchone()
        return self._row(row)

    def update_candidate(self, candidate_id: str, **changes: Any) -> dict[str, Any]:
        allowed = {
            "review_status",
            "note",
            "metadata_json",
            "stems_dir",
            "export_path",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"unsupported candidate fields: {sorted(unknown)}")
        if not changes:
            candidate = self.get_candidate(candidate_id)
            if candidate is None:
                raise KeyError(f"unknown candidate: {candidate_id}")
            return candidate

        changes["updated_at"] = utc_now()
        assignments = ", ".join(f"{name} = ?" for name in changes)
        values = [changes[name] for name in changes]
        values.append(candidate_id)
        with self._lock:
            cursor = self._connection.execute(
                f"UPDATE candidates SET {assignments} WHERE id = ?",
                values,
            )
        if cursor.rowcount != 1:
            raise KeyError(f"unknown candidate: {candidate_id}")
        candidate = self.get_candidate(candidate_id)
        assert candidate is not None
        return candidate

    def create_job(
        self,
        *,
        kind: str,
        project_id: str,
        candidate_id: str | None,
        payload: dict[str, Any],
        log_path: str,
        job_id: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        record = {
            "id": job_id or new_id(),
            "kind": kind,
            "project_id": project_id,
            "candidate_id": candidate_id,
            "status": "queued",
            "progress": 0.0,
            "message": "Queued",
            "payload_json": json.dumps(payload, ensure_ascii=False, sort_keys=True),
            "log_path": log_path,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._connection.execute(
                """
                INSERT INTO jobs (
                    id, kind, project_id, candidate_id, status, progress,
                    message, payload_json, log_path, created_at, updated_at
                ) VALUES (
                    :id, :kind, :project_id, :candidate_id, :status, :progress,
                    :message, :payload_json, :log_path, :created_at, :updated_at
                )
                """,
                record,
            )
        return record

    def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        progress: float | None = None,
        message: str | None = None,
        candidate_id: str | None = None,
    ) -> dict[str, Any]:
        changes: dict[str, Any] = {}
        if status is not None:
            changes["status"] = status
        if progress is not None:
            changes["progress"] = max(0.0, min(1.0, progress))
        if message is not None:
            changes["message"] = message[:2000]
        if candidate_id is not None:
            changes["candidate_id"] = candidate_id
        if not changes:
            job = self.get_job(job_id)
            if job is None:
                raise KeyError(f"unknown job: {job_id}")
            return job

        changes["updated_at"] = utc_now()
        assignments = ", ".join(f"{name} = ?" for name in changes)
        values = [changes[name] for name in changes]
        values.append(job_id)
        with self._lock:
            cursor = self._connection.execute(
                f"UPDATE jobs SET {assignments} WHERE id = ?",
                values,
            )
        if cursor.rowcount != 1:
            raise KeyError(f"unknown job: {job_id}")
        job = self.get_job(job_id)
        assert job is not None
        return job

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
        return self._row(row)

    def list_jobs(
        self,
        *,
        project_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        with self._lock:
            if project_id is None:
                rows = self._connection.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = self._connection.execute(
                    """
                    SELECT * FROM jobs
                    WHERE project_id = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (project_id, limit),
                ).fetchall()
        return [dict(row) for row in rows]
