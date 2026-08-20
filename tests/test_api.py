from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.database import Database
from backend.app.job_runner import JobRunner
from backend.app.models import JobStatus
import backend.app.main as main_module


def test_demo_job_runs_and_exports_excel(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(
        parser_demo_mode=True,
        parser_database_path=tmp_path / "leadmap.db",
        parser_export_dir=tmp_path / "exports",
        parser_profile_dir=tmp_path / "profiles",
    )
    database = Database(settings.parser_database_path)
    runner = JobRunner(database, settings)
    monkeypatch.setattr(main_module, "settings", settings)
    monkeypatch.setattr(main_module, "database", database)
    monkeypatch.setattr(main_module, "runner", runner)

    payload = {
        "source": "both",
        "city": "Москва",
        "category": "Рестораны",
        "limit": 8,
        "filters": {
            "no_site": False,
            "require_phone": False,
            "require_email": False,
            "require_social": False,
            "open_now": False,
            "min_rating": None,
            "min_reviews": None,
        },
    }

    with TestClient(main_module.app) as client:
        response = client.post("/api/ui/jobs", json=payload)
        assert response.status_code == 201
        job_id = response.json()["id"]

        deadline = time.monotonic() + 3
        snapshot = response.json()
        while time.monotonic() < deadline:
            snapshot = client.get(f"/api/ui/jobs/{job_id}").json()
            if snapshot["status"] == JobStatus.COMPLETED:
                break
            time.sleep(0.02)

        assert snapshot["status"] == JobStatus.COMPLETED
        assert snapshot["processed"] == 8
        results = client.get(f"/api/ui/jobs/{job_id}/results")
        assert results.status_code == 200
        assert len(results.json()) == 8

        exported = client.get(f"/api/ui/jobs/{job_id}/export.xlsx")
        assert exported.status_code == 200
        assert exported.content.startswith(b"PK")


def test_running_job_can_be_canceled(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(
        parser_demo_mode=True,
        parser_database_path=tmp_path / "cancel.db",
        parser_export_dir=tmp_path / "exports",
        parser_profile_dir=tmp_path / "profiles",
    )
    database = Database(settings.parser_database_path)
    runner = JobRunner(database, settings)
    monkeypatch.setattr(main_module, "settings", settings)
    monkeypatch.setattr(main_module, "database", database)
    monkeypatch.setattr(main_module, "runner", runner)

    payload = {
        "source": "yandex",
        "city": "Москва",
        "category": "Рестораны",
        "limit": 5000,
        "filters": {"no_site": False, "require_phone": False},
    }

    with TestClient(main_module.app) as client:
        created = client.post("/api/ui/jobs", json=payload)
        job_id = created.json()["id"]
        canceled = client.post(f"/api/ui/jobs/{job_id}/cancel")

        assert canceled.status_code == 200
        assert canceled.json()["status"] == JobStatus.CANCELED
        assert "Chromium освобождён" in canceled.json()["message"]
