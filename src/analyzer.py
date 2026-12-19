"""Supply-demand analytics engine for 1-week (5D) and 1-month (20D) KRX sector & theme capital flows."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import db

KST = timezone(timedelta(hours=9))

WINDOW_TRADING_DAYS = {
    "1w": 5,   # 최근 1주일 (직전 월~금 5영업일)
    "1m": 20,  # 최근 1개월 (직전 약 4주 20영업일)
}


def _fmt_date(yyyymmdd: str) -> str:
    if len(yyyymmdd) == 8:
        return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}"
    return yyyymmdd


def _most_recent_saturday(ref_dt: datetime | None = None) -> str:
    dt = ref_dt or datetime.now(KST)
    # Python weekday(): Monday=0 ... Saturday=5, Sunday=6
    days_since_sat = (dt.weekday() - 5) % 7
    sat = dt - timedelta(days=days_since_sat)
    return sat.strftime("%Y-%m-%d")


def _classify_signal(
    w_f: float,
    w_o: float,
    w_i: float,
    m_smart: float | None = None,
) -> tuple[str, str]:
    """Return (label, tone) describing supply-demand regime."""
    w_smart = w_f + w_o
    is_twin_buy = w_f > 0 and w_o > 0
    is_twin_sell = w_f < 0 and w_o < 0

    if is_twin_buy:
        if m_smart is not None:
            if m_smart <= 0 or (m_smart > 0 and w_smart / max(m_smart, 1.0) >= 0.55):
                return "신규 집중 유입", "surge"
            return "지속 쌍끌이 매집", "twin_buy"
        return "쌍끌이 매집", "twin_buy"

    if is_twin_sell:
        if m_smart is not None and m_smart > 0:
            return "차익실현 전환", "sell_turn"
        if w_i > 0:
            return "개인 역매수", "retail"
        return "동반 순매도", "twin_sell"

    if w_smart > 0:
        if w_f > w_o and w_f > 0:
            return "외국인 주도", "foreign"
        if w_o >= w_f and w_o > 0:
            return "기관 주도", "inst"

    if w_i > 0 and w_smart < 0:
        return "개인 매수 쏠림", "retail"

    return "혼조세", "neutral"


def _get_trading_dates(conn: sqlite3.Connection, limit: int = 30) -> list[str]:
    rows = conn.execute(
        """
        SELECT bizdate, COUNT(*) AS cnt
        FROM daily_flows
        GROUP BY bizdate
        HAVING cnt >= 5
        ORDER BY bizdate DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [r["bizdate"] for r in rows]


def _load_stock_period_metrics(
    conn: sqlite3.Connection,
    dates: list[str],
    market_filter: str = "ALL",
) -> dict[str, dict[str, Any]]:
    if not dates:
        return {}

    placeholders = ",".join("?" for _ in dates)
    start_date = min(dates)
    end_date = max(dates)

    market_clause = ""
    params: list[Any] = list(dates)
    if market_filter in ("KOSPI", "KOSDAQ"):
        market_clause = "AND s.market = ?"
        params.append(market_filter)

    rows = conn.execute(
        f"""
        SELECT
            f.stock_code,
            s.name,
            s.market,
            s.sector_id,
            s.sector_name,
            s.market_cap_eok,
            s.close_price AS latest_close,
            SUM(f.foreigner_eok) AS foreigner_eok,
            SUM(f.institution_eok) AS institution_eok,
            SUM(f.individual_eok) AS individual_eok,
            COUNT(DISTINCT f.bizdate) AS days_count
        FROM daily_flows f
        JOIN stocks s ON s.code = f.stock_code
        WHERE f.bizdate IN ({placeholders})
          {market_clause}
        GROUP BY f.stock_code
        """,
        params,
    ).fetchall()

    # Compute period price return using earliest and latest close in window
    price_rows = conn.execute(
        f"""
        SELECT stock_code, bizdate, close_price
        FROM daily_flows
        WHERE bizdate IN (?, ?)
        """,
        (start_date, end_date),
    ).fetchall()

    start_prices: dict[str, int] = {}
    end_prices: dict[str, int] = {}
    for pr in price_rows:
        if pr["bizdate"] == start_date:
            start_prices[pr["stock_code"]] = pr["close_price"]
        if pr["bizdate"] == end_date:
            end_prices[pr["stock_code"]] = pr["close_price"]

    result: dict[str, dict[str, Any]] = {}
    for r in rows:
        code = r["stock_code"]
        sp = start_prices.get(code, 0)
        ep = end_prices.get(code, r["latest_close"] or 0)
        ret_pct = round(((ep - sp) / sp * 100.0), 2) if sp > 0 and ep > 0 else 0.0
        f_eok = round(float(r["foreigner_eok"] or 0.0), 1)
        o_eok = round(float(r["institution_eok"] or 0.0), 1)
        i_eok = round(float(r["individual_eok"] or 0.0), 1)
        result[code] = {
            "code": code,
            "name": r["name"],
            "market": r["market"],
            "sector_id": r["sector_id"],
            "sector_name": r["sector_name"] or "미분류",
            "market_cap_eok": round(float(r["market_cap_eok"] or 0.0), 1),
            "close_price": int(ep or r["latest_close"] or 0),
            "return_pct": ret_pct,
            "foreigner_eok": f_eok,
            "institution_eok": o_eok,
            "individual_eok": i_eok,
            "smart_money_eok": round(f_eok + o_eok, 1),
            "days_count": int(r["days_count"]),
        }
    return result


def _aggregate_groups(
    group_defs: dict[int, dict[str, Any]],
    group_to_codes: dict[int, list[str]],
    stock_metrics: dict[str, dict[str, Any]],
    monthly_smart_by_group: dict[int, float] | None = None,
    min_stocks: int = 1,
) -> list[dict[str, Any]]:
    aggregated = []
    for gid, meta in group_defs.items():
        codes = [c for c in group_to_codes.get(gid, []) if c in stock_metrics]
        if len(codes) < min_stocks:
            continue

        members = [stock_metrics[c] for c in codes]
        f_sum = round(sum(m["foreigner_eok"] for m in members), 1)
        o_sum = round(sum(m["institution_eok"] for m in members), 1)
        i_sum = round(sum(m["individual_eok"] for m in members), 1)
        smart_sum = round(f_sum + o_sum, 1)
        mcap_sum = round(sum(m["market_cap_eok"] for m in members), 1)

        # Flow intensity in basis points (1bp = 0.01% of market cap)
        intensity_bp = round((smart_sum / mcap_sum * 10000.0), 2) if mcap_sum > 0 else 0.0
        f_intensity_bp = round((f_sum / mcap_sum * 10000.0), 2) if mcap_sum > 0 else 0.0
        o_intensity_bp = round((o_sum / mcap_sum * 10000.0), 2) if mcap_sum > 0 else 0.0

        # Market-cap weighted return
        if mcap_sum > 0:
            weighted_ret = round(
                sum(m["return_pct"] * m["market_cap_eok"] for m in members) / mcap_sum, 2
            )
        else:
            weighted_ret = round(sum(m["return_pct"] for m in members) / len(members), 2)

        smart_buyers = sum(1 for m in members if m["smart_money_eok"] > 0)
        twin_buyers = sum(
            1 for m in members if m["foreigner_eok"] > 0 and m["institution_eok"] > 0
        )
        breadth_pct = round(smart_buyers / len(members) * 100.0, 1)

        m_smart = monthly_smart_by_group.get(gid) if monthly_smart_by_group is not None else None
        signal_label, signal_tone = _classify_signal(f_sum, o_sum, i_sum, m_smart=m_smart)

        # Top leading stocks sorted by absolute smart-money contribution (preferring same direction)
        if smart_sum >= 0:
            leaders = sorted(members, key=lambda x: x["smart_money_eok"], reverse=True)[:8]
        else:
            leaders = sorted(members, key=lambda x: x["smart_money_eok"])[:8]

        aggregated.append(
            {
                "id": gid,
                "name": meta["name"],
                "tracked_count": len(members),
                "total_count": int(meta.get("stock_count") or len(members)),
                "market_cap_eok": mcap_sum,
                "foreigner_eok": f_sum,
                "institution_eok": o_sum,
                "individual_eok": i_sum,
                "smart_money_eok": smart_sum,
                "is_twin_buy": f_sum > 0 and o_sum > 0,
                "is_twin_sell": f_sum < 0 and o_sum < 0,
                "intensity_bp": intensity_bp,
                "foreigner_intensity_bp": f_intensity_bp,
                "institution_intensity_bp": o_intensity_bp,
                "breadth_pct": breadth_pct,
                "twin_buy_stocks": twin_buyers,
                "weighted_return_pct": weighted_ret,
                "signal_label": signal_label,
                "signal_tone": signal_tone,
                "top_stocks": [
                    {
                        "code": s["code"],
                        "name": s["name"],
                        "market": s["market"],
                        "close_price": s["close_price"],
                        "market_cap_eok": s["market_cap_eok"],
                        "return_pct": s["return_pct"],
                        "foreigner_eok": s["foreigner_eok"],
                        "institution_eok": s["institution_eok"],
                        "individual_eok": s["individual_eok"],
                        "smart_money_eok": s["smart_money_eok"],
                    }
                    for s in leaders
                ],
            }
        )

    aggregated.sort(key=lambda x: x["smart_money_eok"], reverse=True)
    return aggregated


def _load_daily_series(
    conn: sqlite3.Connection,
    dates: list[str],
    market_filter: str = "ALL",
) -> list[dict[str, Any]]:
    if not dates:
        return []
    asc_dates = sorted(dates)
    placeholders = ",".join("?" for _ in asc_dates)
    market_clause = ""
    params: list[Any] = list(asc_dates)
    if market_filter in ("KOSPI", "KOSDAQ"):
        market_clause = "AND s.market = ?"
        params.append(market_filter)

    rows = conn.execute(
        f"""
        SELECT
            f.bizdate,
            SUM(f.foreigner_eok) AS foreigner_eok,
            SUM(f.institution_eok) AS institution_eok,
            SUM(f.individual_eok) AS individual_eok
        FROM daily_flows f
        JOIN stocks s ON s.code = f.stock_code
        WHERE f.bizdate IN ({placeholders})
          {market_clause}
        GROUP BY f.bizdate
        ORDER BY f.bizdate ASC
        """,
        params,
    ).fetchall()

    # Load index prices for overlay
    idx_rows = conn.execute(
        f"""
        SELECT index_code, bizdate, close_price, change_rate
        FROM index_prices
        WHERE bizdate IN ({placeholders})
        """,
        asc_dates,
    ).fetchall()
    idx_map: dict[tuple[str, str], dict[str, float]] = {}
    for ir in idx_rows:
        idx_map[(ir["index_code"], ir["bizdate"])] = {
            "close": float(ir["close_price"]),
            "rate": float(ir["change_rate"]),
        }

    series = []
    cum_f = cum_o = cum_i = 0.0
    for r in rows:
        d = r["bizdate"]
        f_val = round(float(r["foreigner_eok"] or 0.0), 1)
        o_val = round(float(r["institution_eok"] or 0.0), 1)
        i_val = round(float(r["individual_eok"] or 0.0), 1)
        cum_f = round(cum_f + f_val, 1)
        cum_o = round(cum_o + o_val, 1)
        cum_i = round(cum_i + i_val, 1)
        series.append(
            {
                "bizdate": d,
                "date": _fmt_date(d),
                "foreigner_eok": f_val,
                "institution_eok": o_val,
                "individual_eok": i_val,
                "cum_foreigner_eok": cum_f,
                "cum_institution_eok": cum_o,
                "cum_individual_eok": cum_i,
                "kospi_close": idx_map.get(("KOSPI", d), {}).get("close"),
                "kosdaq_close": idx_map.get(("KOSDAQ", d), {}).get("close"),
            }
        )
    return series


def _load_index_summary(conn: sqlite3.Connection, dates: list[str]) -> dict[str, Any]:
    if not dates:
        return {}
    asc = sorted(dates)
    start_d, end_d = asc[0], asc[-1]
    out: dict[str, Any] = {}
    for code in ("KOSPI", "KOSDAQ"):
        rows = conn.execute(
            """
            SELECT bizdate, close_price, change_rate
            FROM index_prices
            WHERE index_code = ? AND bizdate <= ?
            ORDER BY bizdate DESC
            LIMIT 35
            """,
            (code, end_d),
        ).fetchall()
        by_date = {r["bizdate"]: float(r["close_price"]) for r in rows}
        end_val = by_date.get(end_d)
        # Prefer the trading day right before start_d for accurate period return
        prior_candidates = [r["bizdate"] for r in rows if r["bizdate"] < start_d]
        base_d = prior_candidates[0] if prior_candidates else start_d
        base_val = by_date.get(base_d)
        period_ret = (
            round((end_val - base_val) / base_val * 100.0, 2)
            if end_val and base_val and base_val > 0
            else 0.0
        )
        out[code] = {
            "close": round(end_val, 2) if end_val is not None else None,
            "period_return_pct": period_ret,
        }
    return out


def _generate_insights(
    window_key: str,
    period_label: str,
    totals: dict[str, float],
    sectors: list[dict[str, Any]],
    themes: list[dict[str, Any]],
) -> list[dict[str, str]]:
    insights: list[dict[str, str]] = []
    twin_sectors = [s for s in sectors if s["is_twin_buy"]]
    twin_themes = [t for t in themes if t["is_twin_buy"] and t["tracked_count"] >= 3]

    # 1. Market-wide investor balance
    f_t, o_t, i_t = totals["foreigner_eok"], totals["institution_eok"], totals["individual_eok"]
    lead_actor = max(
        [("외국인", f_t), ("기관", o_t), ("개인", i_t)],
        key=lambda x: x[1],
    )
    insights.append(
        {
            "tag": "시장 수급 요약",
            "text": (
                f"{period_label} 국장 핵심 종목 누적 수급은 {lead_actor[0]}이 "
                f"{lead_actor[1]:+,.0f}억원으로 매수를 주도했습니다 "
                f"(외국인 {f_t:+,.0f}억 / 기관 {o_t:+,.0f}억 / 개인 {i_t:+,.0f}억)."
            ),
        }
    )

    # 2. Top twin-buy sector
    if twin_sectors:
        top_s = twin_sectors[0]
        leaders = ", ".join(st["name"] for st in top_s["top_stocks"][:3])
        insights.append(
            {
                "tag": "쌍끌이 1위 섹터",
                "text": (
                    f"외국인·기관 동반 순매수 1위 섹터는 '{top_s['name']}'입니다 "
                    f"(합산 {top_s['smart_money_eok']:+,.0f}억: 외인 {top_s['foreigner_eok']:+,.0f}억, "
                    f"기관 {top_s['institution_eok']:+,.0f}억 / 주도주: {leaders})."
                ),
            }
        )
    elif sectors:
        top_s = sectors[0]
        insights.append(
            {
                "tag": "수급 1위 섹터",
                "text": (
                    f"외인+기관 합산 순매수 1위 섹터는 '{top_s['name']}' "
                    f"({top_s['smart_money_eok']:+,.0f}억원, {top_s['signal_label']})입니다."
                ),
            }
        )

    # 3. Highest intensity (small/mid-cap adjusted) sector
    meaningful_sectors = [s for s in sectors if s["tracked_count"] >= 3 and s["smart_money_eok"] > 0]
    if meaningful_sectors:
        top_int = max(meaningful_sectors, key=lambda x: x["intensity_bp"])
        insights.append(
            {
                "tag": "시총 대비 수급 강도",
                "text": (
                    f"시가총액 대비 수급 집중도가 가장 높은 섹터는 '{top_int['name']}' "
                    f"(+{top_int['intensity_bp']:.1f}bp, 합산 {top_int['smart_money_eok']:+,.0f}억, "
                    f"매수 확산도 {top_int['breadth_pct']:.0f}%)입니다."
                ),
            }
        )

    # 4. Top twin-buy theme
    if twin_themes:
        top_th = twin_themes[0]
        top_th_names = ", ".join(t["name"] for t in twin_themes[:3])
        insights.append(
            {
                "tag": "핵심 수급 테마",
                "text": (
                    f"외국인·기관 쌍끌이 테마 상위권은 {top_th_names} 순이며, "
                    f"1위 '{top_th['name']}'에 총 {top_th['smart_money_eok']:+,.0f}억원"
                    f"(평균 수익률 {top_th['weighted_return_pct']:+.2f}%)이 유입되었습니다."
                ),
            }
        )

    # 5. Retail inflow / divergence alert
    retail_sectors = sorted(
        [s for s in sectors if s["individual_eok"] > 0 and s["smart_money_eok"] < 0],
        key=lambda x: x["individual_eok"],
        reverse=True,
    )
    if retail_sectors:
        rs = retail_sectors[0]
        insights.append(
            {
                "tag": "개인 집중·역매수",
                "text": (
                    f"외인·기관 차익실현 물량을 개인이 받아낸 대표 섹터는 '{rs['name']}'입니다 "
                    f"(개인 {rs['individual_eok']:+,.0f}억 vs 외인+기관 {rs['smart_money_eok']:+,.0f}억)."
                ),
            }
        )

    return insights


def build_analysis_report(
    db_path: Path | str = db.DEFAULT_DB_PATH,
    snapshot_date: str | None = None,
) -> dict[str, Any]:
    """Build complete weekly (1w) & monthly (1m) cumulative supply-demand analysis report."""
    conn = db.init_db(db_path)

    all_dates = _get_trading_dates(conn, limit=30)
    if not all_dates:
        conn.close()
        raise RuntimeError("수집된 일별 수급 데이터가 없습니다. 먼저 데이터 수집을 실행하세요.")

    last_trading_date = all_dates[0]
    snap_date = snapshot_date or _most_recent_saturday()
    generated_at = datetime.now(KST).isoformat(timespec="seconds")

    # Load sector & theme metadata + mappings
    sector_defs = {
        int(r["id"]): dict(r)
        for r in conn.execute("SELECT id, name, stock_count, change_rate FROM sectors").fetchall()
    }
    theme_defs = {
        int(r["id"]): dict(r)
        for r in conn.execute("SELECT id, name, stock_count, change_rate FROM themes").fetchall()
    }

    sector_to_codes: dict[int, list[str]] = defaultdict(list)
    for r in conn.execute("SELECT code, sector_id FROM stocks WHERE sector_id IS NOT NULL").fetchall():
        sector_to_codes[int(r["sector_id"])].append(r["code"])

    theme_to_codes: dict[int, list[str]] = defaultdict(list)
    for r in conn.execute("SELECT stock_code, theme_id FROM stock_themes").fetchall():
        theme_to_codes[int(r["theme_id"])].append(r["stock_code"])

    total_tracked = conn.execute(
        "SELECT COUNT(DISTINCT stock_code) FROM daily_flows WHERE bizdate = ?",
        (last_trading_date,),
    ).fetchone()[0]
    total_cataloged = conn.execute("SELECT COUNT(*) FROM stocks").fetchone()[0]

    windows_output: dict[str, Any] = {}

    # Compute 1m first so 1w can compare momentum against 1m baseline!
    monthly_sector_smart: dict[str, dict[int, float]] = {}
    monthly_theme_smart: dict[str, dict[int, float]] = {}

    for window_key in ("1m", "1w"):
        n_days = WINDOW_TRADING_DAYS[window_key]
        window_dates = all_dates[: min(n_days, len(all_dates))]
        start_d = min(window_dates)
        end_d = max(window_dates)
        period_label = (
            f"최근 1주간 ({_fmt_date(start_d)} ~ {_fmt_date(end_d)}, {len(window_dates)}영업일)"
            if window_key == "1w"
            else f"최근 1개월 ({_fmt_date(start_d)} ~ {_fmt_date(end_d)}, {len(window_dates)}영업일)"
        )

        index_summary = _load_index_summary(conn, window_dates)
        markets_payload: dict[str, Any] = {}

        for mkt in ("ALL", "KOSPI", "KOSDAQ"):
            stock_metrics = _load_stock_period_metrics(conn, window_dates, market_filter=mkt)
            totals = {
                "foreigner_eok": round(sum(s["foreigner_eok"] for s in stock_metrics.values()), 1),
                "institution_eok": round(
                    sum(s["institution_eok"] for s in stock_metrics.values()), 1
                ),
                "individual_eok": round(
                    sum(s["individual_eok"] for s in stock_metrics.values()), 1
                ),
                "smart_money_eok": round(
                    sum(s["smart_money_eok"] for s in stock_metrics.values()), 1
                ),
                "tracked_stocks": len(stock_metrics),
            }

            sectors_agg = _aggregate_groups(
                sector_defs,
                sector_to_codes,
                stock_metrics,
                monthly_smart_by_group=(
                    monthly_sector_smart.get(mkt) if window_key == "1w" else None
                ),
                min_stocks=1,
            )
            themes_agg = _aggregate_groups(
                theme_defs,
                theme_to_codes,
                stock_metrics,
                monthly_smart_by_group=(
                    monthly_theme_smart.get(mkt) if window_key == "1w" else None
                ),
                min_stocks=2,
            )

            if window_key == "1m":
                monthly_sector_smart[mkt] = {s["id"]: s["smart_money_eok"] for s in sectors_agg}
                monthly_theme_smart[mkt] = {t["id"]: t["smart_money_eok"] for t in themes_agg}

            # Top individual stocks across the market
            all_stocks_list = list(stock_metrics.values())
            top_stocks = {
                "smart_buy": sorted(
                    all_stocks_list, key=lambda x: x["smart_money_eok"], reverse=True
                )[:20],
                "foreign_buy": sorted(
                    all_stocks_list, key=lambda x: x["foreigner_eok"], reverse=True
                )[:20],
                "inst_buy": sorted(
                    all_stocks_list, key=lambda x: x["institution_eok"], reverse=True
                )[:20],
                "retail_buy": sorted(
                    all_stocks_list, key=lambda x: x["individual_eok"], reverse=True
                )[:20],
                "smart_sell": sorted(
                    all_stocks_list, key=lambda x: x["smart_money_eok"]
                )[:20],
            }

            daily_series = _load_daily_series(conn, window_dates, market_filter=mkt)
            insights = _generate_insights(
                window_key, period_label, totals, sectors_agg, themes_agg
            )

            markets_payload[mkt] = {
                "totals": totals,
                "daily_series": daily_series,
                "sectors": sectors_agg,
                "themes": themes_agg,
                "top_stocks": top_stocks,
                "insights": insights,
            }

        windows_output[window_key] = {
            "window": window_key,
            "trading_days": len(window_dates),
            "start_date": _fmt_date(start_d),
            "end_date": _fmt_date(end_d),
            "period_label": period_label,
            "indices": index_summary,
            "markets": markets_payload,
        }

    report = {
        "meta": {
            "snapshot_date": snap_date,
            "last_trading_date": _fmt_date(last_trading_date),
            "generated_at": generated_at,
            "tracked_stocks": total_tracked,
            "cataloged_stocks": total_cataloged,
            "sectors_total": len(sector_defs),
            "themes_total": len(theme_defs),
            "schedule": "매주 토요일 09:00 KST 자동 누적 집계 (1주일·1개월)",
            "unit": "억원 (종가 기준 추정 순매수대금)",
        },
        "windows": {
            "1w": windows_output["1w"],
            "1m": windows_output["1m"],
        },
    }

    db.save_snapshot(
        conn,
        snapshot_date=snap_date,
        last_trading_date=last_trading_date,
        created_at=generated_at,
        stock_universe_count=total_tracked,
        report=report,
    )
    conn.commit()
    conn.close()
    return report
