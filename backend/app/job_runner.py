from __future__ import annotations

import asyncio
import math
from collections.abc import Callable

from .config import Settings
from .database import Database
from .models import CompanyRecord, JobCreate, JobSnapshot, JobSource, JobStatus
from .parsers import (
    BaseParser,
    DemoParser,
    ParserActionRequired,
    TwoGisBrowserParser,
    YandexBrowserParser,
)


class JobRunner:
    def __init__(self, database: Database, settings: Settings):
        self.database = database
        self.settings = settings
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.run_events: dict[str, asyncio.Event] = {}
        self.browser_lock = asyncio.Lock()

    def schedule(self, job_id: str, payload: JobCreate) -> None:
        active = self.tasks.get(job_id)
        if active and not active.done():
            return
        event = self.run_events.setdefault(job_id, asyncio.Event())
        event.set()
        self.tasks[job_id] = asyncio.create_task(self._run(job_id, payload))

    def pause(self, job_id: str) -> JobSnapshot:
        event = self.run_events.setdefault(job_id, asyncio.Event())
        event.clear()
        return self.database.update_job(
            job_id,
            status=JobStatus.PAUSED,
            message="Задание приостановлено",
        )

    def resume(self, job_id: str) -> JobSnapshot:
        job = self.database.get_job(job_id)
        event = self.run_events.setdefault(job_id, asyncio.Event())
        event.set()
        active = self.tasks.get(job_id)
        if not active or active.done():
            payload = JobCreate(
                source=job.source,
                city=job.city,
                category=job.category,
                limit=job.limit,
                filters=job.filters,
            )
            self.schedule(job_id, payload)
        return self.database.update_job(
            job_id,
            status=JobStatus.RUNNING,
            message="Задание продолжено",
        )

    async def cancel(self, job_id: str) -> JobSnapshot:
        task = self.tasks.get(job_id)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        event = self.run_events.pop(job_id, None)
        if event:
            event.set()
        self.tasks.pop(job_id, None)
        return self.database.update_job(
            job_id,
            status=JobStatus.CANCELED,
            message="Сбор отменён. Chromium освобождён",
        )

    async def _run(self, job_id: str, payload: JobCreate) -> None:
        self.database.update_job(
            job_id,
            status=JobStatus.QUEUED,
            message="Ожидаем свободный Chromium",
        )
        async with self.browser_lock:
            await self._run_with_browser(job_id, payload)

    async def _run_with_browser(self, job_id: str, payload: JobCreate) -> None:
        event = self.run_events.setdefault(job_id, asyncio.Event())
        event.set()

        async def control() -> None:
            await event.wait()

        job = self.database.get_job(job_id)
        processed = job.processed
        leads = job.leads
        duplicates = job.duplicates
        errors = job.errors
        self.database.update_job(job_id, status=JobStatus.RUNNING, message="Запускаем браузерный модуль")

        parsers = self._build_parsers(payload)
        per_parser = math.ceil(payload.limit / len(parsers))
        target = min(payload.limit, per_parser * len(parsers))

        try:
            for parser_index, parser in enumerate(parsers):
                source_limit = min(per_parser, target - parser_index * per_parser)
                async for company in parser.collect(payload, source_limit, control):
                    processed += 1
                    if self._matches_filters(company, payload):
                        if self.database.add_company(job_id, company):
                            leads += 1
                        else:
                            duplicates += 1
                    if processed % 5 == 0 or processed >= target:
                        progress = min(99, round(processed / max(target, 1) * 100))
                        self.database.update_job(
                            job_id,
                            progress=progress,
                            processed=processed,
                            leads=leads,
                            duplicates=duplicates,
                            errors=errors,
                            message=f"Обрабатываем {parser.source_name}",
                        )
            self.database.update_job(
                job_id,
                status=JobStatus.COMPLETED,
                progress=100,
                processed=processed,
                leads=leads,
                duplicates=duplicates,
                errors=errors,
                message="Сбор завершён",
            )
        except ParserActionRequired as exc:
            event.clear()
            self.database.update_job(
                job_id,
                status=JobStatus.ACTION_REQUIRED,
                processed=processed,
                leads=leads,
                duplicates=duplicates,
                errors=errors,
                message=str(exc),
            )
        except Exception as exc:
            self.database.update_job(
                job_id,
                status=JobStatus.FAILED,
                processed=processed,
                leads=leads,
                duplicates=duplicates,
                errors=errors + 1,
                message=f"{type(exc).__name__}: {exc}",
            )

    def _build_parsers(self, payload: JobCreate) -> list[BaseParser]:
        source_names = {
            JobSource.YANDEX: ["yandex"],
            JobSource.TWO_GIS: ["two_gis"],
            JobSource.BOTH: ["yandex", "two_gis"],
        }[payload.source]
        if self.settings.parser_demo_mode:
            return [DemoParser(source_name) for source_name in source_names]

        factories: dict[str, Callable[[], BaseParser]] = {
            "yandex": lambda: YandexBrowserParser(
                self.settings.parser_profile_dir / "yandex",
                self.settings.parser_headless,
                self.settings.parser_min_delay_seconds,
                self.settings.parser_max_delay_seconds,
            ),
            "two_gis": lambda: TwoGisBrowserParser(
                self.settings.parser_profile_dir / "two_gis",
                self.settings.parser_headless,
                self.settings.parser_min_delay_seconds,
                self.settings.parser_max_delay_seconds,
            ),
        }
        return [factories[source_name]() for source_name in source_names]

    @staticmethod
    def _matches_filters(company: CompanyRecord, payload: JobCreate) -> bool:
        filters = payload.filters
        if filters.no_site and company.has_site:
            return False
        if filters.require_phone and not company.has_phone:
            return False
        if filters.require_email and not company.emails:
            return False
        if filters.require_social and not company.socials:
            return False
        if filters.open_now and not company.hours:
            return False
        if filters.min_rating is not None and (company.rating is None or company.rating < filters.min_rating):
            return False
        if filters.min_reviews is not None and (company.reviews is None or company.reviews < filters.min_reviews):
            return False
        return True
