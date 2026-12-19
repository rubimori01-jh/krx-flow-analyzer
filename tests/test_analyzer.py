"""Unit tests for KRX weekly/monthly supply-demand analytics & Saturday scheduling."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src import analyzer, db, scheduler

KST = timezone(timedelta(hours=9))


class TestAnalyzerAndScheduler(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_flow.db"
        conn = db.init_db(self.db_path)

        now = "2026-12-19T09:00:00+09:00"
        db.upsert_sectors(
            conn,
            [
                {"id": 1, "name": "반도체", "stock_count": 2, "change_rate": 2.5, "updated_at": now},
                {"id": 2, "name": "조선", "stock_count": 2, "change_rate": -1.2, "updated_at": now},
            ],
        )
        db.upsert_themes(
            conn,
            [
                {"id": 10, "name": "AI반도체", "stock_count": 2, "change_rate": 3.0, "updated_at": now},
                {"id": 20, "name": "친환경선박", "stock_count": 2, "change_rate": -1.0, "updated_at": now},
            ],
        )
        db.upsert_stocks(
            conn,
            [
                {
                    "code": "005930",
                    "name": "삼성전자",
                    "market": "KOSPI",
                    "sector_id": 1,
                    "sector_name": "반도체",
                    "close_price": 100000,
                    "market_cap_eok": 500000.0,
                    "fluctuation_rate": 2.0,
                    "updated_at": now,
                },
                {
                    "code": "000660",
                    "name": "SK하이닉스",
                    "market": "KOSPI",
                    "sector_id": 1,
                    "sector_name": "반도체",
                    "close_price": 200000,
                    "market_cap_eok": 200000.0,
                    "fluctuation_rate": 3.0,
                    "updated_at": now,
                },
                {
                    "code": "009540",
                    "name": "HD한국조선해양",
                    "market": "KOSPI",
                    "sector_id": 2,
                    "sector_name": "조선",
                    "close_price": 150000,
                    "market_cap_eok": 100000.0,
                    "fluctuation_rate": -1.5,
                    "updated_at": now,
                },
                {
                    "code": "042660",
                    "name": "한화오션",
                    "market": "KOSDAQ",
                    "sector_id": 2,
                    "sector_name": "조선",
                    "close_price": 50000,
                    "market_cap_eok": 50000.0,
                    "fluctuation_rate": -1.0,
                    "updated_at": now,
                },
                {
                    "code": "000001",
                    "name": "보조종목",
                    "market": "KOSDAQ",
                    "sector_id": 1,
                    "sector_name": "반도체",
                    "close_price": 10000,
                    "market_cap_eok": 5000.0,
                    "fluctuation_rate": 1.0,
                    "updated_at": now,
                },
            ],
        )
        db.replace_stock_themes(
            conn,
            [
                ("005930", 10),
                ("000660", 10),
                ("009540", 20),
                ("042660", 20),
            ],
        )

        # Create 20 synthetic trading days (20261121 .. 20261218)
        dates = [f"202611{d:02d}" for d in range(11, 26)] + [f"202612{d:02d}" for d in range(14, 19)]
        flow_rows = []
        idx_rows = []
        for idx, d in enumerate(dates):
            is_last_week = d >= "20261214"
            # Semiconductor: strong twin buy in last week, modest earlier
            semi_f = 100.0 if is_last_week else 10.0
            semi_o = 80.0 if is_last_week else 10.0
            # Shipbuilding: twin sell in last week (profit taking after earlier buying)
            ship_f = -60.0 if is_last_week else 20.0
            ship_o = -40.0 if is_last_week else 20.0

            for code, f_eok, o_eok, px in [
                ("005930", semi_f, semi_o, 90000 + idx * 500),
                ("000660", semi_f * 0.5, semi_o * 0.5, 180000 + idx * 1000),
                ("000001", 5.0, 5.0, 10000 + idx * 50),
                ("009540", ship_f, ship_o, 160000 - idx * 300),
                ("042660", ship_f * 0.5, ship_o * 0.5, 52000 - idx * 100),
            ]:
                flow_rows.append(
                    {
                        "stock_code": code,
                        "bizdate": d,
                        "close_price": px,
                        "volume": 100000,
                        "foreigner_qty": 1000,
                        "institution_qty": 1000,
                        "individual_qty": -2000,
                        "foreigner_eok": f_eok,
                        "institution_eok": o_eok,
                        "individual_eok": -(f_eok + o_eok),
                        "foreigner_hold_ratio": 30.0,
                    }
                )
            idx_rows.append(
                {
                    "index_code": "KOSPI",
                    "bizdate": d,
                    "close_price": 5000.0 + idx * 5.0,
                    "change_value": 5.0,
                    "change_rate": 0.1,
                }
            )
            idx_rows.append(
                {
                    "index_code": "KOSDAQ",
                    "bizdate": d,
                    "close_price": 900.0 + idx * 1.0,
                    "change_value": 1.0,
                    "change_rate": 0.1,
                }
            )

        db.upsert_daily_flows(conn, flow_rows)
        db.upsert_index_prices(conn, idx_rows)
        conn.commit()
        conn.close()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_weekly_and_monthly_aggregation(self) -> None:
        report = analyzer.build_analysis_report(db_path=self.db_path, snapshot_date="2026-12-19")
        self.assertEqual(report["windows"]["1w"]["trading_days"], 5)
        self.assertEqual(report["windows"]["1m"]["trading_days"], 20)

        w_sectors = report["windows"]["1w"]["markets"]["ALL"]["sectors"]
        self.assertEqual(w_sectors[0]["name"], "반도체")
        self.assertTrue(w_sectors[0]["is_twin_buy"])
        # 5 days * (100+80 + 50+40 + 5+5) = 5 * 280 = 1400.0
        self.assertAlmostEqual(w_sectors[0]["smart_money_eok"], 1400.0, places=1)
        self.assertEqual(w_sectors[0]["signal_label"], "신규 집중 유입")

        # Shipbuilding turned from 1m net positive to 1w twin sell -> 차익실현 전환
        ship_1w = next(s for s in w_sectors if s["name"] == "조선")
        self.assertTrue(ship_1w["is_twin_sell"])
        self.assertEqual(ship_1w["signal_label"], "차익실현 전환")

        # Theme ranking
        w_themes = report["windows"]["1w"]["markets"]["ALL"]["themes"]
        self.assertEqual(w_themes[0]["name"], "AI반도체")
        self.assertTrue(w_themes[0]["is_twin_buy"])

        # Snapshot persisted in SQLite
        conn = db.init_db(self.db_path)
        snaps = db.list_snapshots(conn)
        conn.close()
        self.assertEqual(len(snaps), 1)
        self.assertEqual(snaps[0]["snapshot_date"], "2026-12-19")

    def test_next_saturday_schedule_calculation(self) -> None:
        # Friday 2026-12-18 18:00 KST -> Saturday 2026-12-19 09:00 KST
        fri = datetime(2026, 12, 18, 18, 0, tzinfo=KST)
        nxt = scheduler._next_saturday_run(fri, hour=9, minute=0)
        self.assertEqual(nxt.strftime("%Y-%m-%d %H:%M"), "2026-12-19 09:00")

        # Saturday 2026-12-19 09:05 KST -> Next Saturday 2026-12-26 09:00 KST
        sat_after = datetime(2026, 12, 19, 9, 5, tzinfo=KST)
        nxt2 = scheduler._next_saturday_run(sat_after, hour=9, minute=0)
        self.assertEqual(nxt2.strftime("%Y-%m-%d %H:%M"), "2026-12-26 09:00")


if __name__ == "__main__":
    unittest.main()
