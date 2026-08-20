from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import urljoin

from .base import BaseParser, ControlHook, ParserActionRequired, ParserUnavailable
from ..models import CompanyRecord, JobCreate


SOCIAL_HOSTS = {
    "vk.com": "vk",
    "vk.ru": "vk",
    "t.me": "telegram",
    "telegram.me": "telegram",
    "instagram.com": "instagram",
    "wa.me": "whatsapp",
    "youtube.com": "youtube",
    "ok.ru": "ok",
}

PHONE_PATTERN = re.compile(r"(?:\+?7|8)(?:[\s()\-]*\d){10}")


class BrowserCardParser(BaseParser):
    search_link_selector: str
    address_selectors: tuple[str, ...]
    rating_selectors: tuple[str, ...]
    reviews_selectors: tuple[str, ...]
    hours_selectors: tuple[str, ...]
    excluded_website_hosts: tuple[str, ...]

    def __init__(
        self,
        profile_dir: Path,
        headless: bool,
        min_delay: float,
        max_delay: float,
    ):
        self.profile_dir = profile_dir
        self.headless = headless
        self.min_delay = min_delay
        self.max_delay = max(max_delay, min_delay)

    def build_search_url(self, request: JobCreate) -> str:
        raise NotImplementedError

    async def collect(
        self,
        request: JobCreate,
        limit: int,
        control: ControlHook,
    ) -> AsyncIterator[CompanyRecord]:
        try:
            from playwright.async_api import TimeoutError as PlaywrightTimeoutError
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise ParserUnavailable(
                "Playwright не установлен. Выполните: pip install playwright && playwright install chromium"
            ) from exc

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        async with async_playwright() as playwright:
            try:
                context = await playwright.chromium.launch_persistent_context(
                    str(self.profile_dir),
                    headless=self.headless,
                    viewport={"width": 1440, "height": 920},
                    locale="ru-RU",
                )
            except Exception as exc:  # Playwright reports several platform-specific launch errors.
                executable = Path(playwright.chromium.executable_path)
                if executable.exists() and (self.profile_dir / "lockfile").exists():
                    raise ParserUnavailable(
                        "Профиль Chromium занят. Закройте окно Chromium парсера и повторите сбор."
                    ) from exc
                if executable.exists():
                    raise ParserUnavailable(f"Не удалось запустить Chromium: {exc}") from exc
                raise ParserUnavailable(
                    "Chromium не установлен. Выполните: python -m playwright install chromium"
                ) from exc

            page = context.pages[0] if context.pages else await context.new_page()
            try:
                await page.goto(self.build_search_url(request), wait_until="domcontentloaded", timeout=60_000)
                await self._check_action_required(page)
                await page.wait_for_timeout(2_500)
                links = await self._collect_links(page, limit)
                for index, link in enumerate(links[:limit]):
                    await control()
                    await page.goto(link, wait_until="domcontentloaded", timeout=60_000)
                    await self._check_action_required(page)
                    await page.locator("h1").first.wait_for(state="visible", timeout=15_000)
                    await page.wait_for_timeout(1_500)
                    try:
                        record = await self._extract_company(page, request, link, index)
                    except PlaywrightTimeoutError:
                        continue
                    if record:
                        yield record
                    delay = self.min_delay + ((index % 7) / 7) * (self.max_delay - self.min_delay)
                    await asyncio.sleep(delay)
            finally:
                await context.close()

    async def _collect_links(self, page, limit: int) -> list[str]:
        links: list[str] = []
        previous_count = -1
        stalled_rounds = 0
        scroll_container = page.locator(".scroll__container").first
        has_scroll_container = await scroll_container.count() > 0
        for _ in range(80):
            await self._check_action_required(page)
            locator = page.locator(self.search_link_selector)
            count = await locator.count()
            for index in range(count):
                href = await locator.nth(index).get_attribute("href")
                if href:
                    absolute = self.normalize_search_link(urljoin(page.url, href))
                    if absolute not in links:
                        links.append(absolute)
            if len(links) >= limit:
                break
            stalled_rounds = stalled_rounds + 1 if len(links) == previous_count else 0
            if stalled_rounds >= 8:
                break
            previous_count = len(links)
            if has_scroll_container:
                await scroll_container.evaluate(
                    "element => element.scrollBy(0, Math.max(1400, element.clientHeight * 1.8))"
                )
            else:
                await page.mouse.wheel(0, 2500)
            await asyncio.sleep(1.2)
        return links

    async def _extract_company(
        self,
        page,
        request: JobCreate,
        link: str,
        index: int,
    ) -> CompanyRecord | None:
        name = await self._first_text(page, ("h1", "[itemprop='name']"))
        if not name:
            return None
        address = await self._first_text(page, self.address_selectors)
        rating_text = await self._first_text(page, self.rating_selectors)
        reviews_text = await self._first_text(page, self.reviews_selectors)
        hours = await self._first_text(page, self.hours_selectors)
        await self._reveal_phone(page)
        phones = await self._attribute_values(page, "a[href^='tel:']", "href", strip_prefix="tel:")
        emails = await self._attribute_values(page, "a[href^='mailto:']", "href", strip_prefix="mailto:")
        all_links = await self._attribute_values(page, "a[href^='http']", "href")
        if not phones:
            phones = await self._phone_text_values(page)
        if not phones:
            phones = self._phones_from_links(all_links)
        website, socials = self._classify_links(all_links)
        source_id = self._source_id(link, index)
        return CompanyRecord(
            source=self.source_name,
            source_id=source_id,
            name=name,
            category=request.category,
            categories=[request.category],
            address=address or "",
            city=request.city,
            phones=phones,
            emails=emails,
            website=website,
            socials=socials,
            rating=self._first_number(rating_text),
            reviews=self._first_integer(reviews_text),
            hours=hours,
            map_url=link,
        )

    def normalize_search_link(self, link: str) -> str:
        return link

    @staticmethod
    async def _reveal_phone(page) -> None:
        for label in ("Показать телефон", "Показать номер"):
            button = page.get_by_role("button", name=re.compile(label, re.IGNORECASE)).first
            if await button.count() and await button.is_visible():
                try:
                    await button.click(timeout=5_000)
                    await page.wait_for_timeout(400)
                except Exception:
                    pass
                return

    async def _check_action_required(self, page) -> None:
        text = (await page.locator("body").inner_text(timeout=15_000)).casefold()
        markers = ("captcha", "капча", "я не робот", "подтвердите, что вы не робот")
        if any(marker in text for marker in markers):
            raise ParserActionRequired(
                "В браузере требуется ручная проверка. Решите капчу и продолжите задание."
            )

    @staticmethod
    async def _first_text(page, selectors: tuple[str, ...]) -> str | None:
        for selector in selectors:
            locator = page.locator(selector).first
            if await locator.count():
                text = (await locator.inner_text()).strip()
                if text:
                    return text
        return None

    @staticmethod
    async def _attribute_values(
        page,
        selector: str,
        attribute: str,
        strip_prefix: str = "",
    ) -> list[str]:
        values: list[str] = []
        locator = page.locator(selector)
        for index in range(await locator.count()):
            value = await locator.nth(index).get_attribute(attribute)
            if value:
                value = value.removeprefix(strip_prefix).strip()
                if value and value not in values:
                    values.append(value)
        return values

    @staticmethod
    async def _phone_text_values(page) -> list[str]:
        values: list[str] = []
        locator = page.locator(
            "[class*='business-contacts-view__phone'], [class*='card-phones-view']"
        )
        for index in range(await locator.count()):
            text = await locator.nth(index).inner_text()
            for match in PHONE_PATTERN.findall(text):
                phone = match.strip()
                if phone not in values:
                    values.append(phone)
        return values

    @staticmethod
    def _phones_from_links(links: list[str]) -> list[str]:
        phones: list[str] = []
        for link in links:
            match = re.search(r"wa\.me/(\d{10,15})", link, re.IGNORECASE)
            if match and match.group(1) not in phones:
                phones.append(match.group(1))
        return phones

    def _classify_links(self, links: list[str]) -> tuple[str | None, dict[str, str]]:
        website: str | None = None
        socials: dict[str, str] = {}
        for link in links:
            host = link.casefold().split("/", 3)[2] if "/" in link else ""
            social_name = next((name for domain, name in SOCIAL_HOSTS.items() if domain in host), None)
            if social_name:
                if "/yandex.maps" in link.casefold() or "mapsyandex" in link.casefold():
                    continue
                socials.setdefault(social_name, link)
                continue
            if any(excluded in host for excluded in self.excluded_website_hosts):
                continue
            website = website or link
        return website, socials

    @staticmethod
    def _source_id(link: str, fallback: int) -> str:
        match = re.search(r"/(?:org|firm)/(?:[^/]+/)?(\d+)(?:/|$)", link)
        return match.group(1) if match else str(fallback)

    @staticmethod
    def _first_number(value: str | None) -> float | None:
        if not value:
            return None
        match = re.search(r"\d+(?:[.,]\d+)?", value)
        return float(match.group(0).replace(",", ".")) if match else None

    @staticmethod
    def _first_integer(value: str | None) -> int | None:
        if not value:
            return None
        match = re.search(r"\d[\d\s]*", value)
        return int(re.sub(r"\D", "", match.group(0))) if match else None
