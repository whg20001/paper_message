import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any, Literal

from app.services.arxiv_catalog import (
    CATALOG_VERSION,
    ArxivCategory,
    load_arxiv_categories,
)

RECOMMENDATION_VERSION = "arxiv-topic-recommendations-2026-08-01-v1"
REVIEWED_AT = "2026-08-01"
AMBIGUOUS_ACRONYM_WARNING = "该缩写可能有其他含义；请确认建议，并优先使用完整英文短语。"
AliasKind = Literal["name", "phrase", "acronym"]
MatchKind = Literal["exact", "prefix", "tokens", "substring", "typo", "featured"]


@dataclass(frozen=True, slots=True)
class TopicAlias:
    value: str
    kind: AliasKind
    ambiguous: bool


@dataclass(frozen=True, slots=True)
class RecommendedCategory:
    category: ArxivCategory
    reason_zh: str
    reason_en: str


@dataclass(frozen=True, slots=True)
class TopicProfile:
    topic_id: str
    editorial_order: int
    display_name_en: str
    display_name_zh: str
    featured: bool
    aliases: tuple[TopicAlias, ...]
    categories: tuple[RecommendedCategory, ...]
    suggested_include_keywords: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TopicSuggestion:
    profile: TopicProfile
    score: int
    match_kind: MatchKind
    matched_aliases: tuple[str, ...]
    ambiguous_acronym: bool


@dataclass(frozen=True, slots=True)
class TopicSuggestionResult:
    items: tuple[TopicSuggestion, ...]
    direct_categories: tuple[ArxivCategory, ...]


@lru_cache(maxsize=1)
def load_topic_profiles() -> tuple[TopicProfile, ...]:
    payload = json.loads(
        files("app.data").joinpath("arxiv_topic_recommendations.json").read_text(encoding="utf-8")
    )
    _require_keys(
        payload,
        {"recommendation_version", "category_catalog_version", "reviewed_at", "profiles"},
        "recommendation catalog",
    )
    if payload["recommendation_version"] != RECOMMENDATION_VERSION:
        raise RuntimeError("arXiv topic recommendation version is invalid")
    if payload["category_catalog_version"] != CATALOG_VERSION:
        raise RuntimeError("arXiv topic recommendation category version is invalid")
    if payload["reviewed_at"] != REVIEWED_AT:
        raise RuntimeError("arXiv topic recommendation review date is invalid")
    raw_profiles = payload["profiles"]
    if not isinstance(raw_profiles, list) or len(raw_profiles) != 20:
        raise RuntimeError("arXiv topic recommendation catalog must contain 20 profiles")

    categories = {item.code: item for item in load_arxiv_categories() if item.active}
    profiles = tuple(_parse_profile(raw, categories) for raw in raw_profiles)
    topic_ids = [item.topic_id for item in profiles]
    orders = [item.editorial_order for item in profiles]
    if len(set(topic_ids)) != len(topic_ids):
        raise RuntimeError("arXiv topic recommendation IDs must be unique")
    if len(set(orders)) != len(orders):
        raise RuntimeError("arXiv topic recommendation editorial orders must be unique")
    return tuple(sorted(profiles, key=lambda item: (item.editorial_order, item.topic_id)))


def search_topic_suggestions(query: str | None, *, limit: int) -> TopicSuggestionResult:
    if not 1 <= limit <= 20:
        raise ValueError("Topic suggestion limit must be between 1 and 20")
    normalized = normalize_topic_text(query or "")
    profiles = load_topic_profiles()
    if not normalized:
        featured = tuple(
            TopicSuggestion(
                profile=profile,
                score=100,
                match_kind="featured",
                matched_aliases=(),
                ambiguous_acronym=False,
            )
            for profile in profiles
            if profile.featured
        )
        return TopicSuggestionResult(items=featured[:limit], direct_categories=())

    suggestions: list[TopicSuggestion] = []
    for profile in profiles:
        suggestion = _match_profile(profile, normalized)
        if suggestion is not None:
            suggestions.append(suggestion)
    suggestions.sort(
        key=lambda item: (-item.score, item.profile.editorial_order, item.profile.topic_id)
    )

    direct: list[tuple[int, ArxivCategory]] = []
    for category in load_arxiv_categories():
        if not category.active:
            continue
        score, _ = _best_text_score(
            normalized,
            (
                normalize_topic_text(category.code),
                normalize_topic_text(category.display_name),
                normalize_topic_text(category.path_label),
            ),
        )
        if score > 0:
            direct.append((score, category))
    direct.sort(key=lambda item: (-item[0], item[1].group_name, item[1].code))
    return TopicSuggestionResult(
        items=tuple(suggestions[:limit]),
        direct_categories=tuple(category for _, category in direct[:limit]),
    )


def normalize_topic_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = re.sub(r"[^\w]+", " ", normalized, flags=re.UNICODE)
    return re.sub(r"\s+", " ", normalized).strip()


def _parse_profile(raw: Any, categories: dict[str, ArxivCategory]) -> TopicProfile:
    _require_keys(
        raw,
        {
            "topic_id",
            "editorial_order",
            "display_name_en",
            "display_name_zh",
            "featured",
            "aliases",
            "categories",
            "suggested_include_keywords",
        },
        "recommendation profile",
    )
    topic_id = _required_text(raw["topic_id"], "topic ID", 100)
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", topic_id):
        raise RuntimeError("arXiv topic recommendation ID is invalid")
    editorial_order = raw["editorial_order"]
    if (
        not isinstance(editorial_order, int)
        or isinstance(editorial_order, bool)
        or editorial_order <= 0
    ):
        raise RuntimeError("arXiv topic recommendation editorial order is invalid")
    if not isinstance(raw["featured"], bool):
        raise RuntimeError("arXiv topic recommendation featured flag is invalid")

    raw_aliases = raw["aliases"]
    raw_categories = raw["categories"]
    raw_keywords = raw["suggested_include_keywords"]
    if not isinstance(raw_aliases, list) or not raw_aliases:
        raise RuntimeError("arXiv topic recommendation aliases are invalid")
    if not isinstance(raw_categories, list) or not 1 <= len(raw_categories) <= 10:
        raise RuntimeError("arXiv topic recommendation categories are invalid")
    if not isinstance(raw_keywords, list) or not 1 <= len(raw_keywords) <= 6:
        raise RuntimeError("arXiv topic recommendation keywords are invalid")

    aliases = tuple(_parse_alias(item) for item in raw_aliases)
    if len({_identity_text(item.value) for item in aliases}) != len(aliases):
        raise RuntimeError("arXiv topic recommendation aliases must be unique")

    recommendations = tuple(_parse_category(item, categories) for item in raw_categories)
    if len({item.category.code for item in recommendations}) != len(recommendations):
        raise RuntimeError("arXiv topic recommendation categories must be unique")

    keywords = tuple(_required_text(item, "suggested keyword", 100) for item in raw_keywords)
    if len({_identity_text(item) for item in keywords}) != len(keywords):
        raise RuntimeError("arXiv topic recommendation keywords must be unique")

    return TopicProfile(
        topic_id=topic_id,
        editorial_order=editorial_order,
        display_name_en=_required_text(raw["display_name_en"], "English display name", 200),
        display_name_zh=_required_text(raw["display_name_zh"], "Chinese display name", 200),
        featured=raw["featured"],
        aliases=aliases,
        categories=recommendations,
        suggested_include_keywords=keywords,
    )


def _parse_alias(raw: Any) -> TopicAlias:
    _require_keys(raw, {"value", "kind", "ambiguous"}, "recommendation alias")
    kind = raw["kind"]
    if kind not in {"name", "phrase", "acronym"}:
        raise RuntimeError("arXiv topic recommendation alias kind is invalid")
    if not isinstance(raw["ambiguous"], bool):
        raise RuntimeError("arXiv topic recommendation alias ambiguity is invalid")
    return TopicAlias(
        value=_required_text(raw["value"], "alias", 100),
        kind=kind,
        ambiguous=raw["ambiguous"],
    )


def _parse_category(raw: Any, categories: dict[str, ArxivCategory]) -> RecommendedCategory:
    _require_keys(raw, {"code", "reason_zh", "reason_en"}, "recommended category")
    code = _required_text(raw["code"], "category code", 32)
    category = categories.get(code)
    if category is None:
        raise RuntimeError("arXiv topic recommendation references an inactive category")
    return RecommendedCategory(
        category=category,
        reason_zh=_required_text(raw["reason_zh"], "Chinese category reason", 300),
        reason_en=_required_text(raw["reason_en"], "English category reason", 300),
    )


def _match_profile(profile: TopicProfile, query: str) -> TopicSuggestion | None:
    candidates: list[tuple[str, TopicAlias | None]] = [
        (normalize_topic_text(profile.topic_id), None),
        (normalize_topic_text(profile.display_name_en), None),
        (normalize_topic_text(profile.display_name_zh), None),
    ]
    candidates.extend((normalize_topic_text(alias.value), alias) for alias in profile.aliases)
    score, kind = _best_text_score(query, tuple(value for value, _ in candidates))
    if score == 0 or kind is None:
        return None
    matched = tuple(
        alias.value
        for value, alias in candidates
        if alias is not None and _text_score(query, value)[0] == score
    )
    ambiguous = any(
        alias.ambiguous and _text_score(query, value) == (100, "exact")
        for value, alias in candidates
        if alias is not None
    )
    return TopicSuggestion(
        profile=profile,
        score=score,
        match_kind=kind,
        matched_aliases=matched,
        ambiguous_acronym=ambiguous,
    )


def _best_text_score(query: str, candidates: tuple[str, ...]) -> tuple[int, MatchKind | None]:
    best: tuple[int, MatchKind | None] = (0, None)
    for candidate in candidates:
        current = _text_score(query, candidate)
        if current[0] > best[0]:
            best = current
    return best


def _text_score(query: str, candidate: str) -> tuple[int, MatchKind | None]:
    if not query or not candidate:
        return 0, None
    if query == candidate:
        return 100, "exact"
    if candidate.startswith(query) or query.startswith(candidate):
        return 85, "prefix"
    query_tokens = tuple(query.split())
    candidate_tokens = set(candidate.split())
    if query_tokens and all(token in candidate_tokens for token in query_tokens):
        return 70, "tokens"
    minimum = 2 if _contains_cjk(query) else 3
    if len(query.replace(" ", "")) >= minimum and (query in candidate or candidate in query):
        return 60, "substring"
    if 5 <= len(query) <= 40:
        allowed = 1 if len(query) <= 12 else 2
        if _bounded_edit_distance(query, candidate, allowed) <= allowed:
            return 40, "typo"
    return 0, None


def _bounded_edit_distance(left: str, right: str, maximum: int) -> int:
    if abs(len(left) - len(right)) > maximum:
        return maximum + 1
    previous = list(range(len(right) + 1))
    for left_index, left_character in enumerate(left, start=1):
        current = [left_index]
        row_minimum = current[0]
        for right_index, right_character in enumerate(right, start=1):
            current.append(
                min(
                    current[right_index - 1] + 1,
                    previous[right_index] + 1,
                    previous[right_index - 1] + (left_character != right_character),
                )
            )
            row_minimum = min(row_minimum, current[-1])
        if row_minimum > maximum:
            return maximum + 1
        previous = current
    return previous[-1]


def _contains_cjk(value: str) -> bool:
    return any(
        "CJK" in unicodedata.name(character, "")
        or "HIRAGANA" in unicodedata.name(character, "")
        or "KATAKANA" in unicodedata.name(character, "")
        or "HANGUL" in unicodedata.name(character, "")
        for character in value
    )


def _identity_text(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value).casefold()).strip()


def _required_text(value: Any, label: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise RuntimeError(f"arXiv topic recommendation {label} is invalid")
    cleaned = value.strip()
    if not 1 <= len(cleaned) <= maximum:
        raise RuntimeError(f"arXiv topic recommendation {label} is invalid")
    return cleaned


def _require_keys(raw: Any, expected: set[str], label: str) -> None:
    if not isinstance(raw, dict) or set(raw) != expected:
        raise RuntimeError(f"arXiv topic {label} schema is invalid")
