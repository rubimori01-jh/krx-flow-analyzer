"""Saturday scheduled pipeline runner & CLI for KRX weekly/monthly supply-demand analysis."""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import analyzer, collector, db, gemini_brief

KST = timezone(timedelta(hours=9))
ROOT_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT_DIR / "data" / "reports"
DOCS_DIR = ROOT_DIR / "docs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run_saturday_pipeline(
    db_path: Path | str = db.DEFAULT_DB_PATH,
    reports_dir: Path | str = REPORTS_DIR,
    docs_dir: Path | str = DOCS_DIR,
    dashboard_url: str = "",
    max_stocks: int = 750,
    days_to_fetch: int = 30,
    skip_collect: bool = False,
) -> dict[str, Any]:
    """Execute full collection + 1W/1M analysis + snapshot & mobile/Gemini bundle export."""
    collect_summary: dict[str, Any] | None = None
    if not skip_collect:
        collect_summary = collector.collect_market_data(
            db_path=db_path,
            max_stocks=max_stocks,
            days_to_fetch=days_to_fetch,
        )

    report = analyzer.build_analysis_report(db_path=db_path)

    out_dir = Path(reports_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    snap_date = report["meta"]["snapshot_date"]

    latest_path = out_dir / "latest.json"
    dated_path = out_dir / f"{snap_date}.json"
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    latest_path.write_text(serialized, encoding="utf-8")
    dated_path.write_text(serialized, encoding="utf-8")

    # Maintain an index of all exported Saturday snapshots
    conn = db.init_db(db_path)
    snaps = db.list_snapshots(conn)
    conn.close()
    (out_dir / "index.json").write_text(
        json.dumps(snaps, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Export Gemini Scheduled Actions summary.md + mobile-first static index.html
    bundle = gemini_brief.export_mobile_and_gemini_bundle(
        report,
        docs_dir=docs_dir,
        dashboard_url=dashboard_url,
    )

    logger.info("Saved Saturday snapshot & Gemini mobile bundle: %s", bundle["summary_md"])
    return {
        "collect": collect_summary,
        "snapshot_date": snap_date,
        "last_trading_date": report["meta"]["last_trading_date"],
        "latest_report_path": str(latest_path),
        "dated_report_path": str(dated_path),
        "gemini_bundle": bundle,
    }


def _next_saturday_run(now_kst: datetime, hour: int = 9, minute: int = 0) -> datetime:
    """Compute the next Saturday HH:MM KST datetime strictly after now_kst."""
    days_ahead = (5 - now_kst.weekday()) % 7  # Saturday == 5
    candidate = now_kst.replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(
        days=days_ahead
    )
    if candidate <= now_kst:
        candidate += timedelta(days=7)
    return candidate


def run_scheduler_daemon(
    hour_kst: int = 9,
    minute_kst: int = 0,
    max_stocks: int = 750,
    days_to_fetch: int = 30,
    run_on_start: bool = False,
) -> None:
    """Block and execute the pipeline every Saturday at hour_kst:minute_kst KST."""
    if run_on_start:
        logger.info("Running initial pipeline immediately (--run-on-start)...")
        run_saturday_pipeline(max_stocks=max_stocks, days_to_fetch=days_to_fetch)

    while True:
        now_kst = datetime.now(KST)
        target = _next_saturday_run(now_kst, hour=hour_kst, minute=minute_kst)
        wait_sec = max(1.0, (target - now_kst).total_seconds())
        logger.info(
            "다음 토요일 정기 수급 집계 예약: %s (약 %.1f시간 후)",
            target.strftime("%Y-%m-%d %H:%M KST"),
            wait_sec / 3600.0,
        )
        # Sleep in 60s chunks so SIGINT/SIGTERM stays responsive
        while True:
            rem = (target - datetime.now(KST)).total_seconds()
            if rem <= 0:
                break
            time.sleep(min(60.0, rem))

        try:
            logger.info("토요일 정기 수급 수집 및 주간/월간 분석을 시작합니다...")
            run_saturday_pipeline(max_stocks=max_stocks, days_to_fetch=days_to_fetch)
        except Exception as exc:
            logger.exception("정기 수집 실패: %s", exc)
            time.sleep(60)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="국장(KOSPI/KOSDAQ) 토요일 정기 주간·월간 수급 수집/분석 스케줄러"
    )
    parser.add_argument(
        "--run-now",
        action="store_true",
        help="즉시 수집 및 1주/1개월 분석을 1회 실행",
    )
    parser.add_argument(
        "--skip-collect",
        action="store_true",
        help="기존 SQLite DB 데이터만으로 1주/1개월 분석 리포트 재생성",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="매주 토요일 지정 시각(KST)마다 자동 실행하는 상주 스케줄러 모드로 실행",
    )
    parser.add_argument(
        "--run-on-start",
        action="store_true",
        help="--daemon 모드 시작 시 즉시 1회 실행 후 다음 토요일 대기",
    )
    parser.add_argument(
        "--hour",
        type=int,
        default=9,
        help="토요일 실행 시각 (KST 시, 기본 9시)",
    )
    parser.add_argument(
        "--minute",
        type=int,
        default=0,
        help="토요일 실행 분 (KST 분, 기본 0분)",
    )
    parser.add_argument(
        "--max-stocks",
        type=int,
        default=750,
        help="수집 대상 시가총액 상위 종목 수 (0이면 전 종목 수집, 기본 750)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="종목당 조회할 최근 영업일 수 (기본 30영업일 > 1개월)",
    )
    parser.add_argument(
        "--dashboard-url",
        type=str,
        default="",
        help="모바일 대시보드 공개 URL (summary.md에 링크 포함)",
    )
    args = parser.parse_args()

    if args.daemon:
        run_scheduler_daemon(
            hour_kst=args.hour,
            minute_kst=args.minute,
            max_stocks=args.max_stocks,
            days_to_fetch=args.days,
            run_on_start=args.run_on_start,
        )
    else:
        result = run_saturday_pipeline(
            max_stocks=args.max_stocks,
            days_to_fetch=args.days,
            skip_collect=args.skip_collect,
            dashboard_url=args.dashboard_url,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
