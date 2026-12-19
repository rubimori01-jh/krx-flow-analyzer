# 국장 주간·월간 수급 분석기 (KRX Flow Analyzer)

매주 **토요일**마다 국내 증시(**KOSPI · KOSDAQ**)의 **외국인 · 기관 · 개인** 일별 순매수 데이터를 누적 수집·종합하여, **최근 1주일(5영업일)** 및 **최근 1개월(20영업일)** 동안 자금이 집중된 **섹터(업종 78개)**와 **테마(264개)**를 분석·시각화하는 대시보드 및 자동화 파이프라인입니다.

- **라이브 대시보드 (PC · 모바일 겸용)**: https://rubimori01-jh.github.io/krx-flow-analyzer/
- **제미나이 예약 작업 요약(.md)**: https://rubimori01-jh.github.io/krx-flow-analyzer/summary.md

---

## 내 컴퓨터에서 대시보드 실행하기

### 방법 1: 설치 없이 바로 PC 바탕화면 앱으로 설치 (가장 간편)
1. Chrome 또는 Edge에서 https://rubimori01-jh.github.io/krx-flow-analyzer/ 에 접속합니다.
2. 주소창 오른쪽의 **앱 설치(또는 메뉴 → 전송, 저장 및 공유 → 앱으로 페이지 설치)** 를 클릭합니다.
3. 바탕화면에 전용 아이콘이 생성되며, 매주 토요일 08:30 KST에 자동 갱신된 최신 PC 풀 대시보드(수급 사분면·누적 추이 차트·드리다운 포함)를 별도 프로그램 설치 없이 열어볼 수 있습니다.

### 방법 2: 내 컴퓨터에서 직접 로컬 서버 실행 (과거 토요일 히스토리 DB + 즉시 수동 갱신)
```bash
git clone https://github.com/rubimori01-jh/krx-flow-analyzer.git
cd krx-flow-analyzer
```
- **Windows**: 폴더 안의 `start_dashboard.bat` 더블클릭 (자동으로 가상환경 생성·패키지 설치·수급 수집·브라우저 실행)
  - 매주 토요일 오전 9시 자동 수집 등록(Windows 작업 스케줄러): PowerShell에서 `.\scripts\install_windows_task.ps1` 실행
- **macOS / Linux**: `start_dashboard.command` 더블클릭 또는 터미널에서 `./start_dashboard.command` 실행
  - 매주 토요일 오전 9시 자동 수집 등록(cron): `bash scripts/install_cron.sh`

---

## 주요 기능

- **실시간 KRX 종목/섹터/테마 수급 수집 (`src/collector.py`)**: 78개 업종(ETF/ETN 제외), 264개 테마, 시총 최상위 핵심 종목(시총 커버리지 97%+, `--max-stocks 0`으로 전 종목 확장 가능) 최근 30영업일 수집
- **SQLite 누적 저장 & 토요일 주차별 스냅샷 (`src/db.py`)**: `data/krx_flow.db`에 일별 수급 및 매주 토요일 스냅샷 영구 누적
- **1주일 / 1개월 수급 분석 엔진 (`src/analyzer.py`)**: 외국인·기관 쌍끌이 탐지, 시총 대비 수급 강도(bp), 매수 확산도(%), 1개월 대비 1주 모멘텀 시그널, 섹터/테마별 주도주 드릴다운
- **자동 배포 (`src/gemini_brief.py`, `.github/workflows/saturday_collect.yml`)**: 매주 토요일 08:30 KST 자동 수집 후 GitHub Pages(`index.html`, `summary.md`, `latest.json`) 자동 배포

## 테스트 실행

```bash
python3 -m unittest discover -s tests -v
```
