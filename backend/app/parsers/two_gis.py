from __future__ import annotations

from urllib.parse import quote

from .browser import BrowserCardParser
from ..models import JobCreate


class TwoGisBrowserParser(BrowserCardParser):
    source_name = "two_gis"
    search_link_selector = "a[href*='/firm/']"
    address_selectors = (
        "[itemprop='address']",
        "[class*='_address']",
        "[class*='address']",
    )
    rating_selectors = ("[class*='_rating']", "[class*='rating']")
    reviews_selectors = ("[class*='_reviews']", "[class*='reviewCount']")
    hours_selectors = ("[class*='_workHours']", "[class*='schedule']")
    excluded_website_hosts = ("2gis.", "2gis.com", "2gis.ru")

    def build_search_url(self, request: JobCreate) -> str:
        query = quote(f"{request.city} {request.category}")
        return f"https://2gis.ru/search/{query}"

