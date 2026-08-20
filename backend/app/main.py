from __future__ import annotations

from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .browser_launcher import BrowserLauncher
from .config import ROOT, get_settings
from .database import Database
from .exporter import build_workbook
from .job_runner import JobRunner
from .models import (
    AppConfig,
    BrowserLaunchResponse,
    CompanyRecord,
    HealthResponse,
    JobCreate,
    JobSnapshot,
    JobStatus,
)
from .security import require_api_key


settings = get_settings()
database = Database(settings.parser_database_path)
runner = JobRunner(database, settings)
browser_launcher = BrowserLauncher(settings.parser_profile_dir / "yandex")


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.initialize()
    database.recover_interrupted_jobs()
    yield


app = FastAPI(
    title="LeadMap Parser API",
    version="0.1.0",
    description="Local-first browser parser for Yandex Maps and 2GIS.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_job_or_404(job_id: str) -> JobSnapshot:
    try:
        return database.get_job(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found") from exc


def create_and_schedule(payload: JobCreate) -> JobSnapshot:
    job = database.create_job(payload)
    runner.schedule(job.id, payload)
    return job


def export_job(job_id: str) -> FileResponse:
    job = get_job_or_404(job_id)
    companies = database.list_companies(job_id)
    path = build_workbook(job, companies, settings.parser_export_dir)
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        demo_mode=settings.parser_demo_mode,
        browser_available=not settings.parser_demo_mode,
    )


@app.get("/api/ui/config", response_model=AppConfig)
def ui_config() -> AppConfig:
    return AppConfig(
        demo_mode=settings.parser_demo_mode,
        browser_mode="headless" if settings.parser_headless else "visible",
        browser_launch_available=not bool(os.getenv("VERCEL")),
        api_key_configured=bool(settings.parser_api_key),
    )


@app.post("/api/ui/browser/open", response_model=BrowserLaunchResponse)
def ui_open_browser() -> BrowserLaunchResponse:
    try:
        launch_status, message = browser_launcher.open()
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if launch_status == "unavailable":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)
    return BrowserLaunchResponse(status=launch_status, message=message)


@app.get("/api/ui/categories", response_model=list[str])
def categories() -> list[str]:
    return [
        "Рестораны",
        "Кафе",
        "Стоматологии",
        "Салоны красоты",
        "Магазины цветов",
        "Автосервисы",
        "Юридические услуги",
        "Фитнес-клубы",
    ]


@app.post("/api/ui/jobs", response_model=JobSnapshot, status_code=status.HTTP_201_CREATED)
async def ui_create_job(payload: JobCreate) -> JobSnapshot:
    browser_launcher.close()
    return create_and_schedule(payload)


@app.get("/api/ui/jobs", response_model=list[JobSnapshot])
def ui_list_jobs() -> list[JobSnapshot]:
    return database.list_jobs()


@app.get("/api/ui/jobs/{job_id}", response_model=JobSnapshot)
def ui_get_job(job_id: str) -> JobSnapshot:
    return get_job_or_404(job_id)


@app.post("/api/ui/jobs/{job_id}/pause", response_model=JobSnapshot)
async def ui_pause_job(job_id: str) -> JobSnapshot:
    get_job_or_404(job_id)
    return runner.pause(job_id)


@app.post("/api/ui/jobs/{job_id}/resume", response_model=JobSnapshot)
async def ui_resume_job(job_id: str) -> JobSnapshot:
    get_job_or_404(job_id)
    return runner.resume(job_id)


@app.post("/api/ui/jobs/{job_id}/cancel", response_model=JobSnapshot)
async def ui_cancel_job(job_id: str) -> JobSnapshot:
    job = get_job_or_404(job_id)
    if job.status not in {
        JobStatus.QUEUED,
        JobStatus.RUNNING,
        JobStatus.PAUSED,
        JobStatus.ACTION_REQUIRED,
    }:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Задание уже завершено")
    canceled = await runner.cancel(job_id)
    browser_launcher.close()
    return canceled


@app.get("/api/ui/jobs/{job_id}/results", response_model=list[CompanyRecord])
def ui_results(job_id: str) -> list[CompanyRecord]:
    get_job_or_404(job_id)
    return database.list_companies(job_id)


@app.get("/api/ui/jobs/{job_id}/export.xlsx")
def ui_export(job_id: str) -> FileResponse:
    return export_job(job_id)


@app.post(
    "/api/v1/jobs",
    response_model=JobSnapshot,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
)
async def crm_create_job(payload: JobCreate) -> JobSnapshot:
    return create_and_schedule(payload)


@app.post(
    "/api/v1/jobs/{job_id}/cancel",
    response_model=JobSnapshot,
    dependencies=[Depends(require_api_key)],
)
async def crm_cancel_job(job_id: str) -> JobSnapshot:
    job = get_job_or_404(job_id)
    if job.status not in {
        JobStatus.QUEUED,
        JobStatus.RUNNING,
        JobStatus.PAUSED,
        JobStatus.ACTION_REQUIRED,
    }:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Задание уже завершено")
    canceled = await runner.cancel(job_id)
    browser_launcher.close()
    return canceled


@app.get(
    "/api/v1/jobs/{job_id}",
    response_model=JobSnapshot,
    dependencies=[Depends(require_api_key)],
)
def crm_get_job(job_id: str) -> JobSnapshot:
    return get_job_or_404(job_id)


@app.get(
    "/api/v1/jobs/{job_id}/results",
    response_model=list[CompanyRecord],
    dependencies=[Depends(require_api_key)],
)
def crm_results(job_id: str) -> list[CompanyRecord]:
    get_job_or_404(job_id)
    return database.list_companies(job_id)


@app.get(
    "/api/v1/jobs/{job_id}/export.xlsx",
    dependencies=[Depends(require_api_key)],
)
def crm_export(job_id: str) -> FileResponse:
    return export_job(job_id)


frontend_dist = ROOT / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
