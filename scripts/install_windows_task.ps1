# Windows 작업 스케줄러 등록 스크립트 — 매주 토요일 오전 09:00 자동 수급 수집
$ErrorActionPreference = "Stop"

$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$PythonExe  = if (Test-Path $VenvPython) { $VenvPython } else { (Get-Command python).Source }

$TaskName = "KRX-Flow-Analyzer-Saturday"
$Action   = New-ScheduledTaskAction -Execute $PythonExe `
              -Argument "-m src.scheduler --run-now --max-stocks 750 --days 30" `
              -WorkingDirectory $ProjectDir
$Trigger  = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Saturday -At 9:00AM
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null

Write-Host "등록 완료: 매주 토요일 오전 09:00에 국장 수급 자동 수집 작업('$TaskName')이 실행됩니다."
Write-Host "참고: 토요일 오전 9시에 PC가 꺼져 있었더라도, 이후 PC를 켜면 자동으로 실행됩니다 (-StartWhenAvailable)."
