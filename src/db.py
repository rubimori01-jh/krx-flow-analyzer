"""SQLite storage layer for KRX stock metadata, sectors, themes, daily investor flows, and Saturday snapshots."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "krx_flow.db"


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS stocks (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    market TEXT NOT NULL,              -- 'KOSPI' or 'KOSDAQ'
    sector_id INTEGER,
    sector_name TEXT,
    close_price INTEGER DEFAULT 0,
    market_cap_eok REAL DEFAULT 0.0,   -- 시가총액 (억원)
    fluctuation_rate REAL DEFAULT 0.0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sectors (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    stock_count INTEGER DEFAULT 0,
    change_rate REAL DEFAULT 0.0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS themes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    stock_count INTEGER DEFAULT 0,
    change_rate REAL DEFAULT 0.0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stock_themes (
    stock_code TEXT NOT NULL,
    theme_id INTEGER NOT NULL,
    PRIMARY KEY (stock_code, theme_id)
);

CREATE TABLE IF NOT EXISTS daily_flows (
    stock_code TEXT NOT NULL,
    bizdate TEXT NOT NULL,             -- YYYYMMDD
    close_price INTEGER NOT NULL,
    volume INTEGER DEFAULT 0,
    foreigner_qty INTEGER DEFAULT 0,
    institution_qty INTEGER DEFAULT 0,
    individual_qty INTEGER DEFAULT 0,
    foreigner_eok REAL DEFAULT 0.0,    -- 순매수 추정금액 (억원)
    institution_eok REAL DEFAULT 0.0,
    individual_eok REAL DEFAULT 0.0,
    foreigner_hold_ratio REAL,
    PRIMARY KEY (stock_code, bizdate)
);

CREATE INDEX IF NOT EXISTS idx_daily_flows_bizdate ON daily_flows (bizdate);
CREATE INDEX IF NOT EXISTS idx_stocks_sector ON stocks (sector_id);
CREATE INDEX IF NOT EXISTS idx_stock_themes_theme ON stock_themes (theme_id);

CREATE TABLE IF NOT EXISTS index_prices (
    index_code TEXT NOT NULL,          -- 'KOSPI' or 'KOSDAQ'
    bizdate TEXT NOT NULL,             -- YYYYMMDD
    close_price REAL NOT NULL,
    change_value REAL DEFAULT 0.0,
    change_rate REAL DEFAULT 0.0,
    PRIMARY KEY (index_code, bizdate)
);

CREATE TABLE IF NOT EXISTS market_daily_trends (
    index_code TEXT NOT NULL,          -- 'KOSPI' or 'KOSDAQ'
    bizdate TEXT NOT NULL,
    foreigner_eok REAL DEFAULT 0.0,
    institution_eok REAL DEFAULT 0.0,
    individual_eok REAL DEFAULT 0.0,
    PRIMARY KEY (index_code, bizdate)
);

CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_date TEXT PRIMARY KEY,    -- Saturday YYYY-MM-DD (KST)
    last_trading_date TEXT NOT NULL,   -- Latest YYYYMMDD included
    created_at TEXT NOT NULL,
    stock_universe_count INTEGER DEFAULT 0,
    report_json TEXT NOT NULL
);
"""


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = get_connection(db_path)
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    return conn


def upsert_sectors(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO sectors (id, name, stock_count, change_rate, updated_at)
        VALUES (:id, :name, :stock_count, :change_rate, :updated_at)
        ON CONFLICT(id) DO UPDATE SET
            name = excluded.name,
            stock_count = excluded.stock_count,
            change_rate = excluded.change_rate,
            updated_at = excluded.updated_at
        """,
        rows,
    )


def upsert_themes(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO themes (id, name, stock_count, change_rate, updated_at)
        VALUES (:id, :name, :stock_count, :change_rate, :updated_at)
        ON CONFLICT(id) DO UPDATE SET
            name = excluded.name,
            stock_count = excluded.stock_count,
            change_rate = excluded.change_rate,
            updated_at = excluded.updated_at
        """,
        rows,
    )


def upsert_stocks(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO stocks (
            code, name, market, sector_id, sector_name,
            close_price, market_cap_eok, fluctuation_rate, updated_at
        )
        VALUES (
            :code, :name, :market, :sector_id, :sector_name,
            :close_price, :market_cap_eok, :fluctuation_rate, :updated_at
        )
        ON CONFLICT(code) DO UPDATE SET
            name = excluded.name,
            market = excluded.market,
            sector_id = COALESCE(excluded.sector_id, stocks.sector_id),
            sector_name = COALESCE(excluded.sector_name, stocks.sector_name),
            close_price = excluded.close_price,
            market_cap_eok = excluded.market_cap_eok,
            fluctuation_rate = excluded.fluctuation_rate,
            updated_at = excluded.updated_at
        """,
        rows,
    )


def replace_stock_themes(conn: sqlite3.Connection, pairs: list[tuple[str, int]]) -> None:
    conn.execute("DELETE FROM stock_themes")
    conn.executemany(
        "INSERT OR IGNORE INTO stock_themes (stock_code, theme_id) VALUES (?, ?)",
        pairs,
    )


def upsert_daily_flows(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO daily_flows (
            stock_code, bizdate, close_price, volume,
            foreigner_qty, institution_qty, individual_qty,
            foreigner_eok, institution_eok, individual_eok,
            foreigner_hold_ratio
        )
        VALUES (
            :stock_code, :bizdate, :close_price, :volume,
            :foreigner_qty, :institution_qty, :individual_qty,
            :foreigner_eok, :institution_eok, :individual_eok,
            :foreigner_hold_ratio
        )
        ON CONFLICT(stock_code, bizdate) DO UPDATE SET
            close_price = excluded.close_price,
            volume = excluded.volume,
            foreigner_qty = excluded.foreigner_qty,
            institution_qty = excluded.institution_qty,
            individual_qty = excluded.individual_qty,
            foreigner_eok = excluded.foreigner_eok,
            institution_eok = excluded.institution_eok,
            individual_eok = excluded.individual_eok,
            foreigner_hold_ratio = excluded.foreigner_hold_ratio
        """,
        rows,
    )


def upsert_index_prices(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO index_prices (index_code, bizdate, close_price, change_value, change_rate)
        VALUES (:index_code, :bizdate, :close_price, :change_value, :change_rate)
        ON CONFLICT(index_code, bizdate) DO UPDATE SET
            close_price = excluded.close_price,
            change_value = excluded.change_value,
            change_rate = excluded.change_rate
        """,
        rows,
    )


def upsert_market_daily_trends(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO market_daily_trends (
            index_code, bizdate, foreigner_eok, institution_eok, individual_eok
        )
        VALUES (:index_code, :bizdate, :foreigner_eok, :institution_eok, :individual_eok)
        ON CONFLICT(index_code, bizdate) DO UPDATE SET
            foreigner_eok = excluded.foreigner_eok,
            institution_eok = excluded.institution_eok,
            individual_eok = excluded.individual_eok
        """,
        rows,
    )


def save_snapshot(
    conn: sqlite3.Connection,
    snapshot_date: str,
    last_trading_date: str,
    created_at: str,
    stock_universe_count: int,
    report: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO snapshots (
            snapshot_date, last_trading_date, created_at,
            stock_universe_count, report_json
        )
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(snapshot_date) DO UPDATE SET
            last_trading_date = excluded.last_trading_date,
            created_at = excluded.created_at,
            stock_universe_count = excluded.stock_universe_count,
            report_json = excluded.report_json
        """,
        (
            snapshot_date,
            last_trading_date,
            created_at,
            stock_universe_count,
            json.dumps(report, ensure_ascii=False),
        ),
    )


def list_snapshots(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT snapshot_date, last_trading_date, created_at, stock_universe_count
        FROM snapshots
        ORDER BY snapshot_date DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def load_snapshot(conn: sqlite3.Connection, snapshot_date: str | None = None) -> dict[str, Any] | None:
    if snapshot_date:
        row = conn.execute(
            "SELECT report_json FROM snapshots WHERE snapshot_date = ?",
            (snapshot_date,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT report_json FROM snapshots ORDER BY snapshot_date DESC LIMIT 1"
        ).fetchone()
    if not row:
        return None
    return json.loads(row["report_json"])
