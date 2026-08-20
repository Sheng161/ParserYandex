from __future__ import annotations

import re
from urllib.parse import quote

from .browser import BrowserCardParser
from ..models import JobCreate


class YandexBrowserParser(BrowserCardParser):
    source_name = "yandex"
    search_link_selector = "a[href*='/org/']"
    address_selectors = (
        "[itemprop='address']",
        "[class*='business-contacts-view__address']",
        "[class*='orgpage-header-view__address']",
    )
    rating_selectors = (
        "[class*='business-rating-badge-view__rating-text']",
        "[class*='rating-badge-view__rating-text']",
    )
    reviews_selectors = (
        "[class*='business-rating-amount-view']",
        "[class*='rating-badge-view__rating-count']",
    )
    hours_selectors = ("[class*='business-working-status-view']", "[class*='working-status-view']")
    excluded_website_hosts = ("yandex.", "ya.ru", "yandex.com")

    def build_search_url(self, request: JobCreate) -> str:
        query = quote(f"{request.city} {request.category}")
        return f"https://yandex.ru/maps/?text={query}"

    def normalize_search_link(self, link: str) -> str:
        match = re.search(r"(https://yandex\.ru/maps/org/[^/?#]+/\d+)", link)
        return f"{match.group(1)}/" if match else link.split("?", 1)[0]
