# 국장 주간·월간 수급 분석기 (KRX Flow Analyzer)

매주 **토요일 오전 09:00 KST**마다 국내 증시(**KOSPI · KOSDAQ**)의 **외국인 · 기관 · 개인** 일별 순매수 데이터를 누적 수집·종합하여, **최근 1주일(5영업일)** 및 **최근 1개월(20영업일)** 동안 자금이 집중된 **섹터(업종 78개)**와 **테마(264개)**를 분석·시각화하는 파이프라인 및 대시보드입니다.

## 주요 기능

- **실시간 KRX 종목/섹터/테마 수급 수집 (`src/collector.py`)**
  - Naver Stock 공개 JSON API 기반으로 전체 78개 업종(ETF/ETN 제외), 264개 테마, 시가총액 최상위 핵심 종목(기본 750+종목, 시총 커버리지 90%+, `--max-stocks 0`으로 전 종목 확장 가능)의 최근 30영업일 외국인·기관·개인 순매수 수량 및 종가 기반 추정 순매수대금(억원)을 수집합니다.
- **SQLite 누적 저장 & 토요일 주차별 스냅샷 (`src/db.py`)**
  - 일별 종목 수급(`daily_flows`), 지수 종가(`index_prices`), 매주 토요일 분석 스냅샷(`snapshots`)을 `data/krx_flow.db`에 영구 누적 저장하고, `data/reports/YYYY-MM-DD.json` 및 `latest.json`으로 내보냅니다.
- **1주일 / 1개월 수급 분석 엔진 (`src/analyzer.py`)**
  - 외국인·기관 **쌍끌이 매집** 탐지 및 랭킹
  - 대형 섹터 편향을 보정한 **시가총액 대비 수급 강도(bp)** 계산
  - 단일 종목 착시를 걸러내는 **매수 확산도(%)** 집계
  - 1개월 기준선 대비 최근 1주 모멘텀 시그널 (`신규 집중 유입`, `지속 쌍끌이 매집`, `외국인 주도`, `기관 주도`, `차익실현 전환`, `개인 역매수`)
  - 섹터/테마별 **주도 종목 TOP 8 드릴다운** 및 자동 한국어 수급 브리핑
- **토요일 정기 자동화 (`src/scheduler.py`, `scripts/`, `.github/workflows/`)**
  - Crontab 원클릭 설치 (`scripts/install_cron.sh`), Python 내장 토요일 데몬 스케줄러 (`--daemon`), GitHub Actions 주간 스케줄러 지원
- **인터랙티브 웹 대시보드 (`src/server.py`, `static/`)**
  - 1주일/1개월 전환, KOSPI/KOSDAQ 필터, 외국인×기관 수급 사분면 차트, 일별 누적 수급 곡선, 섹터/테마/종목 테이블, 주도주 드릴다운 드로어 제공

## 빠른 시작

```bash
cd /home/antigravity/krx-flow-analyzer

# 1. 즉시 1회 수급 수집 및 1주/1개월 분석 실행
python3 -m src.scheduler --run-now

# (옵션) 전 종목(~2,500개) 전체 수집
python3 -m src.scheduler --run-now --max-stocks 0

# 2. 웹 대시보드 서버 실행
uvicorn src.server:app --host 0.0.0.0 --port 8000
```

## 매주 토요일 자동 실행 설정

### 방법 A: Linux Crontab 등록 (매주 토요일 09:00 KST)
```bash
bash scripts/install_cron.sh
```

### 방법 B: Python 상주 스케줄러 (Docker/VM 환경)
```bash
python3 -m src.scheduler --daemon --hour 9 --minute 0 --run-on-start
```

### 방법 C: GitHub Actions
`.github/workflows/saturday_collect.yml`이 매주 토요일 `00:00 UTC`(= `09:00 KST`)에 자동 실행되어 JSON 리포트와 SQLite DB를 아티팩트로 저장합니다.

## 테스트 실행

```bash
python3 -m unittest discover -s tests -v
```
