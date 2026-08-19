from pathlib import Path

from backend.app.parsers.yandex import YandexBrowserParser


def parser() -> YandexBrowserParser:
    return YandexBrowserParser(Path("browser-profile"), True, 0, 0)


def test_yandex_link_is_reduced_to_the_company_card() -> None:
    link = "https://yandex.ru/maps/org/galki/115736401897/reviews/?ll=37.6%2C55.7"

    assert parser().normalize_search_link(link) == "https://yandex.ru/maps/org/galki/115736401897/"


def test_source_id_supports_yandex_slug() -> None:
    assert parser()._source_id("https://yandex.ru/maps/org/galki/115736401897/", 0) == "115736401897"


def test_review_count_ignores_leading_whitespace() -> None:
    assert parser()._first_integer("  1 234 отзыва") == 1234


def test_whatsapp_link_is_used_as_phone_fallback() -> None:
    assert parser()._phones_from_links(["https://wa.me/79991234567?text=hello"]) == ["79991234567"]


def test_vk_ru_is_a_social_network_not_a_website() -> None:
    website, socials = parser()._classify_links(["https://vk.ru/example"])

    assert website is None
    assert socials == {"vk": "https://vk.ru/example"}
