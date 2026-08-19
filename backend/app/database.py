from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .models import CompanyRecord, JobCreate, JobSnapshot, JobStatus


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    return digits


def dedupe_key(company: CompanyRecord) -> str:
    phones = sorted(filter(None, (normalize_phone(phone) for phone in company.phones)))
    if phones:
        return f"phone:{phones[0]}"
    normalized = re.sub(r"\W+", "", f"{company.name}{company.address}".casefold())
    return f"identity:{normalized}"


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    city TEXT NOT NULL,
                    category TEXT NOT NULL,
                    item_limit INTEGER NOT NULL,
                    filters_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    processed INTEGER NOT NULL DEFAULT 0,
                    leads INTEGER NOT NULL DEFAULT 0,
                    duplicates INTEGER NOT NULL DEFAULT 0,
                    errors INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS companies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    dedupe_key TEXT NOT NULL,
                    source TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    categories_json TEXT NOT NULL,
                    address TEXT NOT NULL,
                    city TEXT NOT NULL,
                    phones_json TEXT NOT NULL,
                    emails_json TEXT NOT NULL,
                    website TEXT,
                    socials_json TEXT NOT NULL,
                    rating REAL,
                    reviews INTEGER,
                    hours TEXT,
                    latitude REAL,
                    longitude REAL,
                    map_url TEXT NOT NULL,
                    collected_at TEXT NOT NULL,
                    UNIQUE(job_id, dedupe_key)
                );
                CREATE INDEX IF NOT EXISTS idx_companies_job_id ON companies(job_id);
                """
            )

    def recover_interrupted_jobs(self) -> None:
        with self.connect() as connection:
            connection.execute(
                "UPDATE jobs SET status = ?, message = ?, updated_at = ? WHERE status = ?",
                (JobStatus.PAUSED, "Остановлено при завершении приложения", now_iso(), JobStatus.RUNNING),
            )

    def create_job(self, payload: JobCreate) -> JobSnapshot:
        job_id = str(uuid.uuid4())
        timestamp = now_iso()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO jobs (
                    id, source, city, category, item_limit, filters_json,
                    status, created_at, updated_at, message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    payload.source,
                    payload.city,
                    payload.category,
                    payload.limit,
                    payload.filters.model_dump_json(),
                    JobStatus.QUEUED,
                    timestamp,
                    timestamp,
                    "Задание добавлено в очередь",
                ),
            )
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> JobSnapshot:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(job_id)
        return self._job_from_row(row)

    def list_jobs(self, limit: int = 50) -> list[JobSnapshot]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._job_from_row(row) for row in rows]

    def update_job(self, job_id: str, **values: object) -> JobSnapshot:
        allowed = {
            "status",
            "progress",
            "processed",
            "leads",
            "duplicates",
            "errors",
            "message",
        }
        selected = {key: value for key, value in values.items() if key in allowed}
        if not selected:
            return self.get_job(job_id)
        selected["updated_at"] = now_iso()
        assignments = ", ".join(f"{key} = ?" for key in selected)
        with self.connect() as connection:
            connection.execute(
                f"UPDATE jobs SET {assignments} WHERE id = ?",  # noqa: S608 - keys are allowlisted
                (*selected.values(), job_id),
            )
        return self.get_job(job_id)

    def add_company(self, job_id: str, company: CompanyRecord) -> bool:
        try:
            with self.connect() as connection:
                connection.execute(
                    """
                    INSERT INTO companies (
                        job_id, dedupe_key, source, source_id, name, category,
                        categories_json, address, city, phones_json, emails_json,
                        website, socials_json, rating, reviews, hours, latitude,
                        longitude, map_url, collected_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        dedupe_key(company),
                        company.source,
                        company.source_id,
                        company.name,
                        company.category,
                        json.dumps(company.categories, ensure_ascii=False),
                        company.address,
                        company.city,
                        json.dumps(company.phones, ensure_ascii=False),
                        json.dumps(company.emails, ensure_ascii=False),
                        company.website,
                        json.dumps(company.socials, ensure_ascii=False),
                        company.rating,
                        company.reviews,
                        company.hours,
                        company.latitude,
                        company.longitude,
                        company.map_url,
                        company.collected_at.isoformat(),
                    ),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def list_companies(self, job_id: str, limit: int = 5000) -> list[CompanyRecord]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM companies WHERE job_id = ? ORDER BY id LIMIT ?",
                (job_id, limit),
            ).fetchall()
        return [self._company_from_row(row) for row in rows]

    @staticmethod
    def _job_from_row(row: sqlite3.Row) -> JobSnapshot:
        return JobSnapshot.model_validate(
            {
                "id": row["id"],
                "source": row["source"],
                "city": row["city"],
                "category": row["category"],
                "limit": row["item_limit"],
                "filters": json.loads(row["filters_json"]),
                "status": row["status"],
                "progress": row["progress"],
                "processed": row["processed"],
                "leads": row["leads"],
                "duplicates": row["duplicates"],
                "errors": row["errors"],
                "message": row["message"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )

    @staticmethod
    def _company_from_row(row: sqlite3.Row) -> CompanyRecord:
        return CompanyRecord.model_validate(
            {
                "source": row["source"],
                "source_id": row["source_id"],
                "name": row["name"],
                "category": row["category"],
                "categories": json.loads(row["categories_json"]),
                "address": row["address"],
                "city": row["city"],
                "phones": json.loads(row["phones_json"]),
                "emails": json.loads(row["emails_json"]),
                "website": row["website"],
                "socials": json.loads(row["socials_json"]),
                "rating": row["rating"],
                "reviews": row["reviews"],
                "hours": row["hours"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
                "map_url": row["map_url"],
                "collected_at": row["collected_at"],
            }
        )

