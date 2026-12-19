"""Concurrent KRX (KOSPI/KOSDAQ) investor flow, sector, and theme collector via Naver Stock public API."""

from __future__ import annotations

import json
import logging
import math
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import db

logger = logging.getLogger(__name__)

KST = timezone(timedelta(hours=9))
BASE_URL = "https://m.stock.naver.com/api"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Naver industry #25 ('기타') contains mostly ETFs/ETNs/SPACs; exclude non-stock sectors.
EXCLUDED_SECTOR_IDS = {25}


def _parse_int(val: Any) -> int:
    if val is None:
        return 0
    s = str(val).strip().replace(",", "").replace("+", "")
    if not s or s in ("-", "N/A"):
        return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def _parse_float(val: Any) -> float:
    if val is None:
        return 0.0
    s = str(val).strip().replace(",", "").replace("+", "").replace("%", "")
    if not s or s in ("-", "N/A"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _fetch_json(url: str, retries: int = 3, timeout: int = 12) -> Any:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            last_err = err
            if attempt < retries - 1:
                time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


def fetch_all_sectors() -> list[dict[str, Any]]:
    data = _fetch_json(f"{BASE_URL}/stocks/industry?page=1&pageSize=100")
    groups = data.get("groups", [])
    return [g for g in groups if int(g["no"]) not in EXCLUDED_SECTOR_IDS]


def fetch_all_themes() -> list[dict[str, Any]]:
    first = _fetch_json(f"{BASE_URL}/stocks/theme?page=1&pageSize=100")
    total = int(first.get("totalCount", 0))
    groups = list(first.get("groups", []))
    total_pages = max(1, math.ceil(total / 100))
    for page in range(2, total_pages + 1):
        res = _fetch_json(f"{BASE_URL}/stocks/theme?page={page}&pageSize=100")
        groups.extend(res.get("groups", []))
    return groups


def _fetch_group_stocks(kind: str, group_no: int, max_pages: int = 4) -> list[dict[str, Any]]:
    first = _fetch_json(f"{BASE_URL}/stocks/{kind}/{group_no}?page=1&pageSize=100")
    total = int(first.get("totalCount", 0))
    stocks = list(first.get("stocks", []))
    pages = min(max_pages, max(1, math.ceil(total / 100)))
    for page in range(2, pages + 1):
        res = _fetch_json(f"{BASE_URL}/stocks/{kind}/{group_no}?page={page}&pageSize=100")
        stocks.extend(res.get("stocks", []))
    return [s for s in stocks if s.get("stockEndType") == "stock"]


def fetch_index_history(index_code: str, page_size: int = 35) -> list[dict[str, Any]]:
    rows = _fetch_json(f"{BASE_URL}/index/{index_code}/price?page=1&pageSize={page_size}")
    parsed = []
    for item in rows:
        bizdate = str(item.get("localTradedAt", "")).replace("-", "")[:8]
        if len(bizdate) != 8:
            continue
        parsed.append(
            {
                "index_code": index_code,
                "bizdate": bizdate,
                "close_price": _parse_float(item.get("closePrice")),
                "change_value": _parse_float(item.get("compareToPreviousClosePrice")),
                "change_rate": _parse_float(item.get("fluctuationsRatio")),
            }
        )
    return parsed


def fetch_market_latest_trend(index_code: str) -> dict[str, Any] | None:
    try:
        item = _fetch_json(f"{BASE_URL}/index/{index_code}/trend")
        bizdate = str(item.get("bizdate", ""))
        if len(bizdate) != 8:
            return None
        return {
            "index_code": index_code,
            "bizdate": bizdate,
            "foreigner_eok": _parse_float(item.get("foreignValue")),
            "institution_eok": _parse_float(item.get("institutionalValue")),
            "individual_eok": _parse_float(item.get("personalValue")),
        }
    except Exception as exc:
        logger.warning("Failed to fetch market trend for %s: %s", index_code, exc)
        return None


def fetch_stock_daily_flows(stock_code: str, page_size: int = 30) -> list[dict[str, Any]]:
    data = _fetch_json(f"{BASE_URL}/stock/{stock_code}/trend?page=1&pageSize={page_size}")
    if not isinstance(data, list):
        return []
    rows = []
    for item in data:
        bizdate = str(item.get("bizdate", ""))
        if len(bizdate) != 8:
            continue
        close_price = _parse_int(item.get("closePrice"))
        f_qty = _parse_int(item.get("foreignerPureBuyQuant"))
        o_qty = _parse_int(item.get("organPureBuyQuant"))
        i_qty = _parse_int(item.get("individualPureBuyQuant"))
        # Estimated net buy amount in 억원 (100M KRW) using closing price
        f_eok = round((f_qty * close_price) / 1e8, 2)
        o_eok = round((o_qty * close_price) / 1e8, 2)
        i_eok = round((i_qty * close_price) / 1e8, 2)
        rows.append(
            {
                "stock_code": stock_code,
                "bizdate": bizdate,
                "close_price": close_price,
                "volume": _parse_int(item.get("accumulatedTradingVolume")),
                "foreigner_qty": f_qty,
                "institution_qty": o_qty,
                "individual_qty": i_qty,
                "foreigner_eok": f_eok,
                "institution_eok": o_eok,
                "individual_eok": i_eok,
                "foreigner_hold_ratio": _parse_float(item.get("foreignerHoldRatio")),
            }
        )
    return rows


def collect_market_data(
    db_path: Path | str = db.DEFAULT_DB_PATH,
    max_stocks: int = 750,
    min_per_sector: int = 8,
    days_to_fetch: int = 30,
    max_workers: int = 18,
    progress_cb=None,
) -> dict[str, Any]:
    """
    Collect Korean market sectors, themes, stock master, index history, and daily investor flows.

    Args:
        db_path: SQLite database path.
        max_stocks: Maximum number of top market-cap stocks to fetch daily flows for.
                    Set to 0 to collect every common stock (~2,500 stocks).
        min_per_sector: Guarantee at least this many top stocks per sector so smaller sectors
                        remain accurately represented.
        days_to_fetch: Trading days per stock to fetch (30 covers >1 calendar month).
        max_workers: Concurrent worker threads for Naver Stock API requests.
    """
    t0 = time.time()
    now_iso = datetime.now(KST).isoformat(timespec="seconds")
    conn = db.init_db(db_path)

    def _emit(msg: str) -> None:
        logger.info(msg)
        if progress_cb:
            progress_cb(msg)

    _emit("1/5 업종(섹터) 및 테마 목록 수집 중...")
    sectors_raw = fetch_all_sectors()
    themes_raw = fetch_all_themes()

    sector_rows = [
        {
            "id": int(g["no"]),
            "name": str(g["name"]).strip(),
            "stock_count": int(g.get("totalCount", 0)),
            "change_rate": _parse_float(g.get("changeRate")),
            "updated_at": now_iso,
        }
        for g in sectors_raw
    ]
    theme_rows = [
        {
            "id": int(g["no"]),
            "name": str(g["name"]).strip(),
            "stock_count": int(g.get("totalCount", 0)),
            "change_rate": _parse_float(g.get("changeRate")),
            "updated_at": now_iso,
        }
        for g in themes_raw
    ]
    db.upsert_sectors(conn, sector_rows)
    db.upsert_themes(conn, theme_rows)
    conn.commit()

    _emit(f"2/5 {len(sector_rows)}개 업종별 구성 종목 수집 중...")
    stocks_by_code: dict[str, dict[str, Any]] = {}
    sector_stock_lists: dict[int, list[str]] = {}

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_fetch_group_stocks, "industry", s["id"]): s for s in sector_rows
        }
        for fut in as_completed(futures):
            sec = futures[fut]
            try:
                items = fut.result()
            except Exception as exc:
                logger.warning("Sector %s (%s) failed: %s", sec["id"], sec["name"], exc)
                continue
            codes_in_sec = []
            for s in items:
                code = str(s.get("itemCode", "")).strip()
                if not code:
                    continue
                market = "KOSPI" if str(s.get("sosok")) == "0" else "KOSDAQ"
                mcap_raw = _parse_float(s.get("marketValueRaw"))
                mcap_eok = (
                    round(mcap_raw / 1e8, 2)
                    if mcap_raw > 0
                    else _parse_float(s.get("marketValue"))
                )
                stocks_by_code[code] = {
                    "code": code,
                    "name": str(s.get("stockName", code)).strip(),
                    "market": market,
                    "sector_id": sec["id"],
                    "sector_name": sec["name"],
                    "close_price": _parse_int(s.get("closePriceRaw") or s.get("closePrice")),
                    "market_cap_eok": mcap_eok,
                    "fluctuation_rate": _parse_float(s.get("fluctuationsRatio")),
                    "updated_at": now_iso,
                }
                codes_in_sec.append(code)
            sector_stock_lists[sec["id"]] = codes_in_sec

    db.upsert_stocks(conn, list(stocks_by_code.values()))
    conn.commit()

    _emit(f"3/5 {len(theme_rows)}개 테마별 종목 매핑 수집 중...")
    theme_pairs: list[tuple[str, int]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_fetch_group_stocks, "theme", t["id"], 2): t for t in theme_rows
        }
        for fut in as_completed(futures):
            thm = futures[fut]
            try:
                items = fut.result()
            except Exception as exc:
                logger.warning("Theme %s (%s) failed: %s", thm["id"], thm["name"], exc)
                continue
            for s in items:
                code = str(s.get("itemCode", "")).strip()
                if code:
                    theme_pairs.append((code, thm["id"]))

    db.replace_stock_themes(conn, theme_pairs)
    conn.commit()

    # Select target universe for daily investor flows
    sorted_all = sorted(
        stocks_by_code.values(),
        key=lambda x: x["market_cap_eok"],
        reverse=True,
    )
    if max_stocks <= 0 or max_stocks >= len(sorted_all):
        target_codes = [s["code"] for s in sorted_all]
    else:
        selected: set[str] = {s["code"] for s in sorted_all[:max_stocks]}
        # Also ensure top `min_per_sector` stocks in every sector are included
        for sec_id, codes in sector_stock_lists.items():
            ranked = sorted(
                codes,
                key=lambda c: stocks_by_code[c]["market_cap_eok"],
                reverse=True,
            )
            for c in ranked[:min_per_sector]:
                selected.add(c)
        target_codes = sorted(
            selected,
            key=lambda c: stocks_by_code[c]["market_cap_eok"],
            reverse=True,
        )

    _emit(
        f"4/5 핵심 종목 {len(target_codes)}개(전체 {len(stocks_by_code)}개 중 시총 커버리지 최상위) "
        f"최근 {days_to_fetch}영업일 외국인·기관·개인 수급 수집 중..."
    )
    all_flow_rows: list[dict[str, Any]] = []
    failed_count = 0

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(fetch_stock_daily_flows, code, days_to_fetch): code
            for code in target_codes
        }
        for fut in as_completed(futures):
            try:
                rows = fut.result()
                all_flow_rows.extend(rows)
            except Exception:
                failed_count += 1

    db.upsert_daily_flows(conn, all_flow_rows)
    conn.commit()

    _emit("5/5 KOSPI·KOSDAQ 지수 일별 데이터 수집 중...")
    index_rows = fetch_index_history("KOSPI", page_size=days_to_fetch + 5) + fetch_index_history(
        "KOSDAQ", page_size=days_to_fetch + 5
    )
    db.upsert_index_prices(conn, index_rows)

    latest_trends = []
    for idx_code in ("KOSPI", "KOSDAQ"):
        tr = fetch_market_latest_trend(idx_code)
        if tr:
            latest_trends.append(tr)
    if latest_trends:
        db.upsert_market_daily_trends(conn, latest_trends)
    conn.commit()

    total_mcap = sum(s["market_cap_eok"] for s in stocks_by_code.values())
    covered_mcap = sum(stocks_by_code[c]["market_cap_eok"] for c in target_codes)
    coverage_pct = round((covered_mcap / total_mcap * 100.0), 2) if total_mcap > 0 else 0.0
    elapsed = round(time.time() - t0, 2)
    conn.close()

    summary = {
        "sectors_count": len(sector_rows),
        "themes_count": len(theme_rows),
        "total_stocks_cataloged": len(stocks_by_code),
        "tracked_stocks": len(target_codes),
        "market_cap_coverage_pct": coverage_pct,
        "daily_flow_rows": len(all_flow_rows),
        "failed_stocks": failed_count,
        "elapsed_sec": elapsed,
        "collected_at": now_iso,
    }
    _emit(
        f"수집 완료 ({elapsed}s): {len(target_codes)}개 종목 "
        f"(시총 커버리지 {coverage_pct}%), {len(all_flow_rows):,}건 일별 수급 적재."
    )
    return summary
