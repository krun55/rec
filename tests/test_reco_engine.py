from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path


# Allow `import app...` when running tests from repo root.
sys.path.append(str(Path(__file__).resolve().parents[1] / "apps" / "api"))


from app.services.reco_engine import ContentItem, recommend  # noqa: E402


def test_btc_holding_ranks_btc_content_high() -> None:
    now = datetime(2026, 1, 31, 10, 0, 0, tzinfo=UTC)

    contents = [
        ContentItem(
            id="btc1",
            title="BTC rally continues",
            url="https://example.com/btc",
            summary="Bitcoin moves higher on strong demand.",
            published_at=now - timedelta(days=2),
            related_symbols=("BTC",),
            tags=("crypto", "bitcoin"),
        ),
        ContentItem(
            id="macro1",
            title="Macro update",
            url="https://example.com/macro",
            summary="Markets digest macro data.",
            published_at=now - timedelta(hours=2),
            related_symbols=(),
            tags=("macro",),
        ),
    ]

    recs = recommend(
        holdings_symbols=["BTC"],
        holdings_asset_classes=["crypto"],
        contents=contents,
        limit=10,
        now=now,
    )

    assert recs[0].id == "btc1"
    assert "BTC" in recs[0].reason

