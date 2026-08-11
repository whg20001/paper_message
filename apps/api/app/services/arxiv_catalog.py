import json
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any

CATALOG_VERSION = "arxiv-taxonomy-2026-07-30"
CATALOG_SOURCE_URL = "https://arxiv.org/category_taxonomy"
_OAI_SET_SEGMENT = re.compile(r"^[A-Za-z0-9_!'()*+.-]+$")


@dataclass(frozen=True, slots=True)
class ArxivCategory:
    code: str
    display_name: str
    group_code: str
    group_name: str
    archive_code: str | None
    active: bool

    @property
    def path_label(self) -> str:
        if self.archive_code and self.archive_code != self.group_code:
            return f"{self.group_name} · {self.archive_code} · {self.display_name}"
        return f"{self.group_name} · {self.display_name}"


def arxiv_oai_set_spec(category: ArxivCategory) -> str:
    segments: tuple[str, ...]
    if "." in category.code:
        code_archive, category_suffix = category.code.split(".", 1)
        archive = category.archive_code or code_archive
        if code_archive != archive:
            raise RuntimeError("arXiv category archive is inconsistent with its code")
        segments = (category.group_code, archive, category_suffix)
    else:
        if category.archive_code is None or category.archive_code != category.code:
            raise RuntimeError("arXiv archive-only category is inconsistent")
        segments = (category.group_code, category.archive_code)
    if any(not segment or _OAI_SET_SEGMENT.fullmatch(segment) is None for segment in segments):
        raise RuntimeError("arXiv category cannot produce a valid OAI SetSpec")
    return ":".join(segments)


@lru_cache(maxsize=1)
def load_arxiv_categories() -> tuple[ArxivCategory, ...]:
    payload = json.loads(
        files("app.data").joinpath("arxiv_categories.json").read_text(encoding="utf-8")
    )
    if not isinstance(payload, dict):
        raise RuntimeError("arXiv category catalog root is invalid")
    if payload.get("catalog_version") != CATALOG_VERSION:
        raise RuntimeError("arXiv category catalog version is invalid")
    if payload.get("source_url") != CATALOG_SOURCE_URL:
        raise RuntimeError("arXiv category catalog source is invalid")
    raw_items = payload.get("items")
    if not isinstance(raw_items, list):
        raise RuntimeError("arXiv category catalog items are invalid")
    result: list[ArxivCategory] = []
    seen: set[str] = set()
    for raw in raw_items:
        category = _parse_category(raw)
        if category.code in seen:
            raise RuntimeError("arXiv category catalog has duplicate codes")
        seen.add(category.code)
        result.append(category)
    if not result:
        raise RuntimeError("arXiv category catalog is empty")
    set_specs = [arxiv_oai_set_spec(category) for category in result]
    if len(set(set_specs)) != len(set_specs):
        raise RuntimeError("arXiv category catalog has duplicate OAI SetSpecs")
    return tuple(sorted(result, key=lambda item: (item.group_name, item.code)))


def search_arxiv_categories(query: str | None, *, limit: int) -> tuple[ArxivCategory, ...]:
    normalized = (query or "").strip().casefold()
    items = (
        category
        for category in load_arxiv_categories()
        if category.active
        and (
            not normalized
            or normalized in category.code.casefold()
            or normalized in category.display_name.casefold()
            or normalized in category.path_label.casefold()
        )
    )
    return tuple(list(items)[:limit])


def resolve_arxiv_categories(codes: list[str] | tuple[str, ...]) -> tuple[ArxivCategory, ...]:
    catalog = {category.code.casefold(): category for category in load_arxiv_categories()}
    resolved: list[ArxivCategory] = []
    seen: set[str] = set()
    for code in codes:
        key = code.strip().casefold()
        category = catalog.get(key)
        if category is None or not category.active:
            raise ValueError(f"Unknown or inactive arXiv category: {code}")
        if category.code in seen:
            raise ValueError("arXiv category codes must be unique")
        seen.add(category.code)
        resolved.append(category)
    return tuple(resolved)


def _parse_category(raw: Any) -> ArxivCategory:
    if not isinstance(raw, dict):
        raise RuntimeError("arXiv category catalog item is invalid")
    required = ("code", "display_name", "group_code", "group_name", "active")
    if any(key not in raw for key in required):
        raise RuntimeError("arXiv category catalog item is incomplete")
    values = {key: raw[key] for key in required}
    if any(not isinstance(values[key], str) for key in required[:-1]):
        raise RuntimeError("arXiv category catalog text is invalid")
    if not isinstance(values["active"], bool):
        raise RuntimeError("arXiv category catalog activity is invalid")
    archive = raw.get("archive_code")
    if archive is not None and not isinstance(archive, str):
        raise RuntimeError("arXiv category archive is invalid")
    return ArxivCategory(
        code=values["code"],
        display_name=values["display_name"],
        group_code=values["group_code"],
        group_name=values["group_name"],
        archive_code=archive,
        active=values["active"],
    )
