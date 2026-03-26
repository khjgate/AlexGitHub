from typing import Dict, Iterable

NON_OPERATING_TEXT_KEYWORDS = [
    "폐업",
    "휴업",
    "휴장",
    "영업종료",
    "운영종료",
    "미운영",
    "폐점",
    "closed",
    "permanently closed",
    "temporarily closed",
    "abandoned",
    "disused",
    "construction",
    "공사중",
    "조성중",
    "운영예정",
    "개장예정",
    "준공예정",
    "오픈예정",
]

LIFECYCLE_TAG_KEYS = [
    "disused",
    "abandoned",
    "construction",
    "proposed",
    "planned",
    "demolished",
    "was:leisure",
    "disused:leisure",
    "abandoned:leisure",
    "construction:leisure",
    "proposed:leisure",
]

TRUTHY_VALUES = {"yes", "true", "1", "golf_course", "golf", "club", "course"}


def contains_non_operating_keyword(texts: Iterable[str]) -> bool:
    """문자열 묶음에 휴장/폐업/공사중 등의 비운영 키워드가 있는지 확인한다."""
    joined = " ".join(str(text or "") for text in texts).casefold()
    return any(keyword in joined for keyword in NON_OPERATING_TEXT_KEYWORDS)


def is_non_operating_osm_tags(tags: Dict) -> bool:
    """OSM lifecycle 태그를 이용해 비운영 시설 여부를 판정한다."""
    for key in LIFECYCLE_TAG_KEYS:
        value = str(tags.get(key, "")).strip().casefold()
        if value and value in TRUTHY_VALUES:
            return True

    leisure = str(tags.get("leisure", "")).strip().casefold()
    if leisure in {"abandoned", "construction", "disused", "proposed"}:
        return True

    return False


def is_actually_operating(
    name: str,
    address: str = "",
    category: str = "",
    source_note: str = "",
    tags: Dict | None = None,
) -> bool:
    """시설명이 실제 운영 중 골프장/연습장으로 볼 수 있는지 판정한다."""
    if contains_non_operating_keyword([name, address, category, source_note]):
        return False

    if tags and is_non_operating_osm_tags(tags):
        return False

    return True
