@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ========================================================
echo   국장 주간·월간 수급 리서치 보드 (내 PC 데스크톱 실행)
echo ========================================================

where python >nul 2>&1
if errorlevel 1 (
    echo [오류] Python 3.10 이상이 설치되어 있지 않습니다.
    echo https://www.python.org/downloads/ 에서 Python 설치 시 "Add python.exe to PATH"를 체크해 주세요.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] 가상환경(.venv)을 생성하고 필요한 패키지를 설치합니다...
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install --upgrade pip >nul
    .venv\Scripts\pip.exe install -r requirements.txt
)

if not exist "data\krx_flow.db" (
    echo [2/4] 최초 실행 감지: 최근 1주·1개월 국장 수급 데이터를 수집합니다 (약 30초 소요)...
    .venv\Scripts\python.exe -m src.scheduler --run-now --max-stocks 750 --days 30
)

echo [3/4] 로컬 PC 대시보드 서버를 시작합니다 (http://127.0.0.1:8000)
echo       서버가 실행되면 자동으로 브라우저가 열립니다. 종료하려면 이 창을 닫으세요.
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
.venv\Scripts\python.exe -m uvicorn src.server:app --host 127.0.0.1 --port 8000
endlocal
