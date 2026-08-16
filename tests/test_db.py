from pathlib import Path

from workbench.db import Database


def test_database_round_trip(tmp_path: Path) -> None:
    db = Database(tmp_path / "db.sqlite3")
    project = db.create_project("Test project")
    candidate = db.create_candidate(
        project_id=project["id"],
        profile="draft",
        model="acestep-v15-xl-turbo",
        prompt="prompt",
        lyrics="lyrics",
        request={"seed": 1},
        metadata={"seed_value": "1"},
        audio_path="/tmp/mix.wav",
    )
    job = db.create_job(
        kind="separate",
        project_id=project["id"],
        candidate_id=candidate["id"],
        payload={},
        log_path="/tmp/job.log",
    )

    assert db.get_project(project["id"])["name"] == "Test project"
    assert db.get_candidate(candidate["id"])["profile"] == "draft"
    assert db.get_job(job["id"])["status"] == "queued"

    updated = db.update_candidate(
        candidate["id"],
        review_status="kept",
        note="good",
    )
    assert updated["review_status"] == "kept"
    assert updated["note"] == "good"
    db.close()


def test_interrupted_jobs_fail_on_reopen(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite3"
    db = Database(path)
    project = db.create_project("Test")
    job = db.create_job(
        kind="generate",
        project_id=project["id"],
        candidate_id=None,
        payload={},
        log_path="/tmp/job.log",
    )
    db.update_job(job["id"], status="running")
    db.close()

    reopened = Database(path)
    assert reopened.get_job(job["id"])["status"] == "failed"
    reopened.close()
