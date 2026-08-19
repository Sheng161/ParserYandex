from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import CompanyRecord, JobSnapshot


HEADERS = [
    "Название",
    "Категория",
    "Адрес",
    "Город",
    "Телефоны",
    "Email",
    "Сайт",
    "Социальные сети",
    "Рейтинг",
    "Отзывы",
    "Время работы",
    "Источник",
    "Ссылка на карточку",
    "Дата сбора",
]


def build_workbook(job: JobSnapshot, companies: list[CompanyRecord], output_dir: Path) -> Path:
    workbook = Workbook()
    leads_sheet = workbook.active
    leads_sheet.title = "Компании"
    leads_sheet.append(HEADERS)
    for company in companies:
        leads_sheet.append(
            [
                company.name,
                company.category,
                company.address,
                company.city,
                ", ".join(company.phones),
                ", ".join(company.emails),
                company.website or "",
                ", ".join(company.socials.values()),
                company.rating,
                company.reviews,
                company.hours or "",
                company.source,
                company.map_url,
                company.collected_at.astimezone().strftime("%Y-%m-%d %H:%M:%S"),
            ]
        )

    header_fill = PatternFill("solid", fgColor="1F7A60")
    for cell in leads_sheet[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center")
    leads_sheet.freeze_panes = "A2"
    leads_sheet.auto_filter.ref = leads_sheet.dimensions

    widths = [28, 22, 38, 18, 24, 26, 30, 30, 10, 10, 24, 12, 44, 20]
    for index, width in enumerate(widths, start=1):
        leads_sheet.column_dimensions[get_column_letter(index)].width = width

    settings_sheet = workbook.create_sheet("Параметры сбора")
    settings_sheet.append(["Параметр", "Значение"])
    settings_sheet.append(["Город", job.city])
    settings_sheet.append(["Категория", job.category])
    settings_sheet.append(["Источник", job.source])
    settings_sheet.append(["Лимит", job.limit])
    settings_sheet.append(["Только без сайта", "Да" if job.filters.no_site else "Нет"])
    settings_sheet.append(["Требовать телефон", "Да" if job.filters.require_phone else "Нет"])

    stats_sheet = workbook.create_sheet("Статистика")
    stats_sheet.append(["Показатель", "Значение"])
    stats_sheet.append(["Обработано", job.processed])
    stats_sheet.append(["Сохранено лидов", job.leads])
    stats_sheet.append(["Удалено дублей", job.duplicates])
    stats_sheet.append(["Ошибок", job.errors])

    output_dir.mkdir(parents=True, exist_ok=True)
    safe_category = "".join(character for character in job.category if character.isalnum() or character in "-_ ").strip()
    path = output_dir / f"{safe_category or 'leads'}-{job.id[:8]}.xlsx"
    workbook.save(path)
    return path

