from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Iterable, Sequence


@dataclass(frozen=True)
class ContentItem:
    """
    Minimal in-memory representation used by the recommender.

    Note: The persistence layer (DB) can have additional fields; this model only
    captures what the scoring + API response needs.
    """

    id: str
    title: str
    url: str
    summary: str
    published_at: datetime
    related_symbols: tuple[str, ...]
    tags: tuple[str, ...]


@dataclass(frozen=True)
class RecommendedItem:
    id: str
    title: str
    url: str
    summary: str
    published_at: datetime
    score: float
    reason: str


ASSET_CLASS_TAGS: tuple[str, ...] = ("crypto", "metal", "stock")


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _parse_dt(dt: datetime | str) -> datetime:
    if isinstance(dt, datetime):
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    # Accept ISO-8601 strings, including "Z".
    s = dt.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    parsed = datetime.fromisoformat(s)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _recency_boost(published_at: datetime, now: datetime, window_days: int = 7) -> float:
    """
    Linearly boost up to +0.2 inside the recency window.
    - Published now => +0.2
    - Published >= window => +0.0
    """

    window = timedelta(days=window_days)
    age = now - published_at
    if age <= timedelta(0):
        return 0.2
    if age >= window:
        return 0.0
    # age in [0, window] => boost in [0.2, 0.0]
    return 0.2 * (1.0 - (age / window))


def _first_match_symbol(holdings_symbols: set[str], related_symbols: Sequence[str]) -> str | None:
    for sym in related_symbols:
        if sym in holdings_symbols:
            return sym
    return None


def _match_asset_class(holdings_asset_classes: set[str], tags: Sequence[str]) -> str | None:
    tagset = {t.lower() for t in tags}
    for cls in ASSET_CLASS_TAGS:
        if cls in holdings_asset_classes and cls in tagset:
            return cls
    return None


def _build_reason(
    *,
    matched_symbol: str | None,
    matched_asset_class: str | None,
    recency: float,
    content: ContentItem,
) -> str:
    """
    Build a one-sentence explanation.
    Priority:
      1) matched symbol
      2) matched asset class tag
      3) recent publish
    """

    if matched_symbol:
        # Keep it one sentence, but include a bit more context if possible.
        if content.tags:
            return f"与你持仓 {matched_symbol} 相关：该条内容涉及 {matched_symbol}，并包含标签 {content.tags[0]}。"
        return f"与你持仓 {matched_symbol} 相关：该条内容涉及 {matched_symbol}。"

    if matched_asset_class:
        return f"与你关注的资产类别相关：该条内容属于 {matched_asset_class} 方向。"

    if recency > 0.0:
        return "该条内容为近期发布：可能对你当前投资决策更及时。"

    # Fallback (should be rare if the caller pre-filters well).
    return "根据你的持仓与内容标签匹配，为你推送此条内容。"


def score_content_item(
    *,
    holdings_symbols: set[str],
    holdings_asset_classes: set[str],
    content: ContentItem,
    now: datetime,
) -> tuple[float, str]:
    """
    Rule-based explainable scoring.

    Scoring (clamped to [0, 1]):
      - +0.6 if related_symbols intersects holdings_symbols
      - +0.2 if tags contain asset class (crypto/metal/stock) AND user holds that class
      - +0.0~+0.2 recency boost (linear inside 7 days)
    """

    now_dt = _parse_dt(now)
    published = _parse_dt(content.published_at)

    matched_symbol = _first_match_symbol(holdings_symbols, content.related_symbols)
    matched_asset_class = _match_asset_class(holdings_asset_classes, content.tags)
    recency = _recency_boost(published, now_dt, window_days=7)

    score = 0.0
    if matched_symbol:
        score += 0.6
    if matched_asset_class:
        score += 0.2
    score += recency

    score = _clamp01(score)
    reason = _build_reason(
        matched_symbol=matched_symbol,
        matched_asset_class=matched_asset_class,
        recency=recency,
        content=content,
    )
    return score, reason


def recommend(
    *,
    holdings_symbols: Iterable[str],
    holdings_asset_classes: Iterable[str] = (),
    contents: Sequence[ContentItem],
    limit: int = 30,
    now: datetime | None = None,
) -> list[RecommendedItem]:
    """
    Compute top-N recommendations for a user.
    """

    now_dt = _parse_dt(now or datetime.now(tz=UTC))
    hs = {s.upper() for s in holdings_symbols if s}
    hc = {c.lower() for c in holdings_asset_classes if c}

    scored: list[RecommendedItem] = []
    for c in contents:
        score, reason = score_content_item(
            holdings_symbols=hs,
            holdings_asset_classes=hc,
            content=c,
            now=now_dt,
        )
        scored.append(
            RecommendedItem(
                id=c.id,
                title=c.title,
                url=c.url,
                summary=c.summary,
                published_at=_parse_dt(c.published_at),
                score=float(score),
                reason=reason,
            )
        )

    # Sort by score desc, then by recency desc as a stable tie-breaker.
    scored.sort(
        key=lambda x: (
            -x.score,
            -x.published_at.timestamp() if x.published_at.tzinfo else -math.inf,
            x.id,
        )
    )
    return scored[: max(0, int(limit))]

