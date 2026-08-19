from __future__ import annotations

import asyncio
import hashlib
import random
from collections.abc import AsyncIterator

from .base import BaseParser, ControlHook
from ..models import CompanyRecord, JobCreate


STREETS = [
    "Тверская",
    "Покровка",
    "Мясницкая",
    "Садовая",
    "Большая Дмитровка",
    "Никольская",
    "Пятницкая",
]
NAMES = ["Мята", "Тёплый ветер", "Северный двор", "Хлеб и соль", "Лаванда", "Уголок", "Город"]


class DemoParser(BaseParser):
    def __init__(self, source_name: str):
        self.source_name = source_name

    async def collect(
        self,
        request: JobCreate,
        limit: int,
        control: ControlHook,
    ) -> AsyncIterator[CompanyRecord]:
        seed_text = f"{self.source_name}:{request.city}:{request.category}"
        seed = int(hashlib.sha256(seed_text.encode()).hexdigest()[:10], 16)
        randomizer = random.Random(seed)
        for index in range(limit):
            await control()
            if index % 8 == 0:
                await asyncio.sleep(0.015)
            shared_id = index if index % 5 == 0 else f"{self.source_name}-{index}"
            phone_number = f"+7 9{randomizer.randint(10, 99)} {randomizer.randint(100, 999)}-{randomizer.randint(10, 99)}-{randomizer.randint(10, 99)}"
            website = None if index % 4 else f"https://company-{index}.example"
            emails = [f"hello{index}@example.ru"] if index % 9 == 0 else []
            socials = {"telegram": f"https://t.me/company{index}"} if index % 7 == 0 else {}
            yield CompanyRecord(
                source=self.source_name,
                source_id=str(shared_id),
                name=f"{randomizer.choice(NAMES)} {index + 1}",
                category=request.category,
                categories=[request.category],
                address=f"{request.city}, ул. {randomizer.choice(STREETS)}, {index + 1}",
                city=request.city,
                phones=[] if index % 11 == 0 else [phone_number],
                emails=emails,
                website=website,
                socials=socials,
                rating=round(3.5 + randomizer.random() * 1.5, 1),
                reviews=randomizer.randint(5, 600),
                hours="Ежедневно, 10:00–22:00",
                latitude=55.75 + randomizer.uniform(-0.08, 0.08),
                longitude=37.61 + randomizer.uniform(-0.12, 0.12),
                map_url=f"https://example.test/{self.source_name}/{shared_id}",
            )

