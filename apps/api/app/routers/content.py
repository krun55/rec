from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Header, Query
from pydantic import BaseModel, Field

from app.db import count_content_items, get_recent_content, get_user_holdings, upsert_content_item, upsert_holding
from app.services.reco_engine import ContentItem, recommend


router = APIRouter(prefix="/api/content", tags=["content"])


def _parse_iso_dt(s: str) -> datetime:
    ss = s.strip()
    if ss.endswith("Z"):
        ss = ss[:-1] + "+00:00"
    dt = datetime.fromisoformat(ss)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _to_iso_z(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


class RecommendationItemOut(BaseModel):
    id: str
    title: str
    url: str
    summary: str
    published_at: str
    score: float = Field(ge=0.0, le=1.0)
    reason: str


class RecommendationsResponse(BaseModel):
    items: list[RecommendationItemOut]


@router.get("/recommendations", response_model=RecommendationsResponse)
def get_recommendations(
    limit: int = Query(30, ge=1, le=100),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> RecommendationsResponse:
    """
    Return explainable personalized content recommendations.

    This MVP uses a simple header-based user id to avoid implementing auth.
    """

    user_id = (x_user_id or "demo").strip() or "demo"

    holdings = get_user_holdings(user_id)
    holdings_symbols = [h.symbol for h in holdings]
    holdings_asset_classes = [h.asset_class for h in holdings if h.asset_class]

    rows = get_recent_content(limit=200)
    contents: list[ContentItem] = []
    for r in rows:
        contents.append(
            ContentItem(
                id=r.id,
                title=r.title,
                url=r.url,
                summary=r.summary,
                published_at=_parse_iso_dt(r.published_at),
                related_symbols=r.related_symbols,
                tags=r.tags,
            )
        )

    recs = recommend(
        holdings_symbols=holdings_symbols,
        holdings_asset_classes=holdings_asset_classes,
        contents=contents,
        limit=limit,
        now=datetime.now(tz=UTC),
    )

    return RecommendationsResponse(
        items=[
            RecommendationItemOut(
                id=r.id,
                title=r.title,
                url=r.url,
                summary=r.summary,
                published_at=_to_iso_z(r.published_at),
                score=r.score,
                reason=r.reason,
            )
            for r in recs
        ]
    )


class MockIngestResponse(BaseModel):
    inserted: int
    total_content_items: int


@router.get("/mock_ingest", response_model=MockIngestResponse)
def mock_ingest(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> MockIngestResponse:
    """
    Insert 10-20 mock content items to ensure the demo has data.
    """

    user_id = (x_user_id or "demo").strip() or "demo"

    # Seed holdings for the demo user (symbols + asset classes).
    upsert_holding(user_id=user_id, symbol="BTC", asset_class="crypto")
    upsert_holding(user_id=user_id, symbol="TSLA", asset_class="stock")
    upsert_holding(user_id=user_id, symbol="GLD", asset_class="metal")

    now = datetime.now(tz=UTC)
    payloads = [
        # BTC / crypto
        dict(
            title="BTC breaks above key level as ETF inflows accelerate",
            url="https://example.com/crypto/btc-etf-inflows",
            summary="Bitcoin saw renewed momentum as ETF inflows picked up and on-chain activity improved.",
            published_at=now - timedelta(hours=4),
            related_symbols=["BTC"],
            tags=["crypto", "bitcoin", "market"],
        ),
        dict(
            title="Macro risk-on lifts crypto majors; BTC volatility compresses",
            url="https://example.com/crypto/macro-risk-on",
            summary="Risk appetite improved across markets, supporting crypto majors while implied volatility fell.",
            published_at=now - timedelta(days=1, hours=3),
            related_symbols=["BTC", "ETH"],
            tags=["crypto", "macro"],
        ),
        # TSLA / stock
        dict(
            title="EV demand outlook: what to watch ahead of TSLA earnings",
            url="https://example.com/stocks/tsla-earnings-preview",
            summary="Analysts focus on margin trends, deliveries, and guidance for the next quarter.",
            published_at=now - timedelta(days=2, hours=6),
            related_symbols=["TSLA"],
            tags=["stock", "earnings", "ev"],
        ),
        # Gold / metal
        dict(
            title="Gold steady as real yields ease; GLD sees modest inflows",
            url="https://example.com/metals/gold-real-yields",
            summary="Gold prices held firm with softer real yields and cautious positioning ahead of data releases.",
            published_at=now - timedelta(days=3, hours=2),
            related_symbols=["GLD"],
            tags=["metal", "gold", "macro"],
        ),
        # Mixed / general
        dict(
            title="Weekly markets wrap: rates, equities, and commodities",
            url="https://example.com/markets/weekly-wrap",
            summary="A quick overview of the week across major asset classes and key upcoming catalysts.",
            published_at=now - timedelta(days=4, hours=5),
            related_symbols=[],
            tags=["macro", "stock", "metal", "crypto"],
        ),
        dict(
            title="Tech sector rotation: megacaps vs. cyclicals",
            url="https://example.com/stocks/sector-rotation",
            summary="Investors weigh earnings resilience against valuation as leadership shifts in equities.",
            published_at=now - timedelta(days=6),
            related_symbols=["AAPL", "MSFT"],
            tags=["stock", "equities"],
        ),
        dict(
            title="Inflation print preview: scenarios for risk assets",
            url="https://example.com/macro/inflation-preview",
            summary="Three scenarios and what they could mean for bonds, equities, and crypto correlations.",
            published_at=now - timedelta(days=7, hours=1),
            related_symbols=[],
            tags=["macro"],
        ),
        dict(
            title="Crypto security notes: exchange flows and custody best practices",
            url="https://example.com/crypto/security-notes",
            summary="A practical checklist for custody, withdrawal hygiene, and monitoring exchange flow metrics.",
            published_at=now - timedelta(days=5, hours=8),
            related_symbols=["BTC"],
            tags=["crypto", "security"],
        ),
        dict(
            title="EV supply chain: lithium pricing and demand signals",
            url="https://example.com/stocks/ev-supply-chain",
            summary="Lithium price action and inventory data provide new signals for the EV supply chain.",
            published_at=now - timedelta(days=5),
            related_symbols=["TSLA"],
            tags=["stock", "ev", "commodities"],
        ),
        dict(
            title="Gold vs. Bitcoin: diversification in a shifting macro regime",
            url="https://example.com/markets/gold-vs-bitcoin",
            summary="Comparing drawdowns, correlations, and liquidity for two popular diversifiers.",
            published_at=now - timedelta(days=1, hours=12),
            related_symbols=["BTC", "GLD"],
            tags=["metal", "crypto", "macro"],
        ),
        # A few filler items for variety
        dict(
            title="Oil volatility cools as inventories surprise",
            url="https://example.com/commodities/oil-inventories",
            summary="Crude prices stabilized after inventory data surprised expectations.",
            published_at=now - timedelta(days=2, hours=18),
            related_symbols=["USO"],
            tags=["commodities", "macro"],
        ),
        dict(
            title="Treasury auction recap: what it signals for risk appetite",
            url="https://example.com/macro/auction-recap",
            summary="Auction metrics improved modestly, with implications for broader risk sentiment.",
            published_at=now - timedelta(days=3, hours=22),
            related_symbols=[],
            tags=["macro"],
        ),
    ]

    inserted = 0
    for p in payloads:
        upsert_content_item(
            id=str(uuid4()),
            title=p["title"],
            url=p["url"],
            summary=p["summary"],
            published_at=p["published_at"],
            related_symbols=p["related_symbols"],
            tags=p["tags"],
        )
        inserted += 1

    return MockIngestResponse(inserted=inserted, total_content_items=count_content_items())

