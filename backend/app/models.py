from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobSource(StrEnum):
    YANDEX = "yandex"
    TWO_GIS = "two_gis"
    BOTH = "both"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    ACTION_REQUIRED = "action_required"
    COMPLETED = "completed"
    CANCELED = "canceled"
    FAILED = "failed"


class SearchFilters(BaseModel):
    no_site: bool = True
    require_phone: bool = True
    require_email: bool = False
    require_social: bool = False
    open_now: bool = False
    min_rating: float | None = Field(default=4.0, ge=0, le=5)
    min_reviews: int | None = Field(default=10, ge=0)


class JobCreate(BaseModel):
    source: JobSource = JobSource.BOTH
    city: str = Field(min_length=2, max_length=120)
    category: str = Field(min_length=2, max_length=160)
    limit: int = Field(default=500, ge=1, le=5000)
    filters: SearchFilters = Field(default_factory=SearchFilters)

    @field_validator("city", "category")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class JobSnapshot(BaseModel):
    id: str
    source: JobSource
    city: str
    category: str
    limit: int
    filters: SearchFilters
    status: JobStatus
    progress: int = 0
    processed: int = 0
    leads: int = 0
    duplicates: int = 0
    errors: int = 0
    message: str = ""
    created_at: datetime
    updated_at: datetime


class CompanyRecord(BaseModel):
    source: str
    source_id: str
    name: str
    category: str
    categories: list[str] = Field(default_factory=list)
    address: str = ""
    city: str = ""
    phones: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    website: str | None = None
    socials: dict[str, str] = Field(default_factory=dict)
    rating: float | None = None
    reviews: int | None = None
    hours: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    map_url: str = ""
    collected_at: datetime = Field(default_factory=utc_now)
    raw: dict[str, Any] = Field(default_factory=dict, exclude=True)

    @property
    def has_site(self) -> bool:
        return bool(self.website and self.website.strip())

    @property
    def has_phone(self) -> bool:
        return any(phone.strip() for phone in self.phones)


class AppConfig(BaseModel):
    demo_mode: bool
    browser_mode: str
    browser_launch_available: bool
    api_key_configured: bool
    storage: str = "SQLite"


class BrowserLaunchResponse(BaseModel):
    status: str
    message: str


class HealthResponse(BaseModel):
    status: str = "ok"
    demo_mode: bool
    browser_available: bool
