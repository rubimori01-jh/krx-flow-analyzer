#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "========================================================"
echo "  국장 주간·월간 수급 리서치 보드 (macOS / Linux PC 실행)"
echo "========================================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[오류] python3가 설치되어 있지 않습니다. https://www.python.org/downloads/ 에서 설치해 주세요."
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/3] 가상환경(.venv)을 생성하고 패키지를 설치합니다..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/pip install -r requirements.txt
fi

if [ ! -f "data/krx_flow.db" ]; then
  echo "[2/3] 최초 실행 감지: 최근 1주·1개월 국장 수급 데이터를 수집합니다 (약 30초 소요)..."
  .venv/bin/python -m src.scheduler --run-now --max-stocks 750 --days 30
fi

echo "[3/3] 로컬 대시보드 서버 시작: http://127.0.0.1:8000"
(sleep 2 && (open "http://127.0.0.1:8000" 2>/dev/null || xdg-open "http://127.0.0.1:8000" 2>/dev/null || true)) &
exec .venv/bin/python -m uvicorn src.server:app --host 127.0.0.1 --port 8000
