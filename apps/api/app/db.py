from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator


DB_PATH = Path(__file__).resolve().parent / "data.sqlite3"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        _init_schema(conn)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _init_schema(conn: sqlite3.Connection) -> None:
    """
    Minimal schema for the demo.

    Note: In a real project this would be managed by migrations. We keep it
    intentionally small to satisfy the MVP requirements.
    """

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS holdings (
          user_id TEXT NOT NULL,
          symbol TEXT NOT NULL,
          asset_class TEXT,
          PRIMARY KEY (user_id, symbol)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS content_items (
          id TEXT PRIMARY KEY,
          title TEXT NOT NULL,
          url TEXT NOT NULL,
          summary TEXT NOT NULL,
          published_at TEXT NOT NULL,
          related_symbols_json TEXT NOT NULL,
          tags_json TEXT NOT NULL
        )
        """
    )


@dataclass(frozen=True)
class HoldingRow:
    user_id: str
    symbol: str
    asset_class: str | None


@dataclass(frozen=True)
class ContentRow:
    id: str
    title: str
    url: str
    summary: str
    published_at: str
    related_symbols: tuple[str, ...]
    tags: tuple[str, ...]


def get_user_holdings(user_id: str) -> list[HoldingRow]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT user_id, symbol, asset_class FROM holdings WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    return [
        HoldingRow(
            user_id=str(r["user_id"]),
            symbol=str(r["symbol"]).upper(),
            asset_class=(str(r["asset_class"]).lower() if r["asset_class"] is not None else None),
        )
        for r in rows
    ]


def get_recent_content(limit: int = 200) -> list[ContentRow]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, title, url, summary, published_at, related_symbols_json, tags_json
            FROM content_items
            ORDER BY published_at DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()

    out: list[ContentRow] = []
    for r in rows:
        related = tuple(json.loads(r["related_symbols_json"]))
        tags = tuple(json.loads(r["tags_json"]))
        out.append(
            ContentRow(
                id=str(r["id"]),
                title=str(r["title"]),
                url=str(r["url"]),
                summary=str(r["summary"]),
                published_at=str(r["published_at"]),
                related_symbols=tuple(str(x).upper() for x in related),
                tags=tuple(str(x) for x in tags),
            )
        )
    return out


def upsert_holding(*, user_id: str, symbol: str, asset_class: str | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO holdings (user_id, symbol, asset_class)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, symbol) DO UPDATE SET asset_class = excluded.asset_class
            """,
            (user_id, symbol.upper(), asset_class.lower() if asset_class else None),
        )


def upsert_content_item(
    *,
    id: str,
    title: str,
    url: str,
    summary: str,
    published_at: datetime,
    related_symbols: list[str],
    tags: list[str],
) -> None:
    published_at_str = published_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO content_items (
              id, title, url, summary, published_at, related_symbols_json, tags_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              title = excluded.title,
              url = excluded.url,
              summary = excluded.summary,
              published_at = excluded.published_at,
              related_symbols_json = excluded.related_symbols_json,
              tags_json = excluded.tags_json
            """,
            (
                id,
                title,
                url,
                summary,
                published_at_str,
                json.dumps([s.upper() for s in related_symbols]),
                json.dumps(tags),
            ),
        )


def count_content_items() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(1) AS n FROM content_items").fetchone()
    return int(row["n"]) if row is not None else 0

