import re
import unicodedata
from dataclasses import dataclass
from typing import Any

CLASSIFIER_VERSION = "ruleset-2026-08-01-v1"


@dataclass(frozen=True, slots=True)
class MatchFilterSpec:
    include_keywords: tuple[str, ...]
    exclude_keywords: tuple[str, ...]
    taxonomy_node_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class PaperMatchInput:
    title: str
    keywords: tuple[str, ...]
    topic_ancestor_ids: tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class MatchResult:
    score: int
    matched_rules: tuple[dict[str, Any], ...]


def normalize_match_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", normalized).strip()


def match_paper(spec: MatchFilterSpec, paper: PaperMatchInput) -> MatchResult | None:
    normalized_title = normalize_match_text(paper.title)
    title_tokens = _tokens(normalized_title)
    normalized_keywords = {normalize_match_text(value) for value in paper.keywords}

    for value in spec.exclude_keywords:
        normalized = normalize_match_text(value)
        if _title_matches(normalized, normalized_title, title_tokens):
            return None
        if normalized in normalized_keywords:
            return None

    score = 0
    rules: list[dict[str, Any]] = []
    for value in spec.include_keywords:
        normalized = normalize_match_text(value)
        title_score = _title_score(normalized, normalized_title, title_tokens)
        if title_score:
            score += title_score
            rules.append(
                {
                    "rule": "title_phrase" if title_score == 5 else "title_token",
                    "value": value,
                    "score": title_score,
                }
            )
        if normalized in normalized_keywords:
            score += 3
            rules.append({"rule": "source_keyword", "value": value, "score": 3})

    selected = set(spec.taxonomy_node_ids)
    matched_taxonomy: set[int] = set()
    for ancestor_path in paper.topic_ancestor_ids:
        for node_id in ancestor_path:
            if node_id in selected:
                matched_taxonomy.add(node_id)
                break
    for node_id in sorted(matched_taxonomy):
        score += 3
        rules.append({"rule": "taxonomy", "taxonomy_node_id": node_id, "score": 3})

    if score <= 0:
        return None
    return MatchResult(score=score, matched_rules=tuple(rules))


def _title_matches(normalized: str, title: str, title_tokens: tuple[str, ...]) -> bool:
    return _title_score(normalized, title, title_tokens) > 0


def _title_score(normalized: str, title: str, title_tokens: tuple[str, ...]) -> int:
    if not normalized:
        return 0
    if _contains_cjk(normalized):
        return 5 if normalized in title else 0
    filter_tokens = _tokens(normalized)
    if not filter_tokens:
        return 0
    if len(filter_tokens) == 1:
        return 3 if filter_tokens[0] in title_tokens else 0
    width = len(filter_tokens)
    matched = any(
        title_tokens[index : index + width] == filter_tokens
        for index in range(len(title_tokens) - width + 1)
    )
    return 5 if matched else 0


def _tokens(value: str) -> tuple[str, ...]:
    tokens: list[str] = []
    current: list[str] = []
    for character in value:
        category = unicodedata.category(character)
        if category.startswith(("L", "N")):
            current.append(character)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tuple(tokens)


def _contains_cjk(value: str) -> bool:
    return any(
        "CJK" in unicodedata.name(character, "")
        or "HIRAGANA" in unicodedata.name(character, "")
        or "KATAKANA" in unicodedata.name(character, "")
        or "HANGUL" in unicodedata.name(character, "")
        for character in value
    )
