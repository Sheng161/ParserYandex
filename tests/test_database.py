from pathlib import Path

from backend.app.database import Database, dedupe_key, normalize_phone
from backend.app.models import CompanyRecord, JobCreate


def test_phone_normalization() -> None:
    assert normalize_phone("8 (999) 111-22-33") == "79991112233"


def test_company_dedupe_prefers_phone() -> None:
    company = CompanyRecord(
        source="yandex",
        source_id="1",
        name="Компания",
        category="Рестораны",
        phones=["+7 999 111-22-33"],
    )
    assert dedupe_key(company) == "phone:79991112233"


def test_database_job_and_company_roundtrip(tmp_path: Path) -> None:
    database = Database(tmp_path / "leadmap.db")
    database.initialize()
    job = database.create_job(JobCreate(city="Москва", category="Рестораны", limit=10))
    company = CompanyRecord(
        source="two_gis",
        source_id="42",
        name="Тёплый ветер",
        category="Рестораны",
        city="Москва",
        address="Москва, Покровка, 17",
        phones=["+7 999 000-11-22"],
    )
    assert database.add_company(job.id, company) is True
    assert database.add_company(job.id, company) is False
    restored = database.list_companies(job.id)
    assert len(restored) == 1
    assert restored[0].name == company.name

