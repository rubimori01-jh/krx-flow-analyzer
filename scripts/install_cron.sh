#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
JOB_SCRIPT="${PROJECT_DIR}/scripts/run_saturday_job.sh"
chmod +x "${JOB_SCRIPT}"

# Run every Saturday at 09:00 KST (CRON_TZ=Asia/Seoul supported by modern Vixie/cronie;
# fallback UTC equivalent is 00:00 UTC on Saturday: "0 0 * * 6").
CRON_TAG="# krx-flow-analyzer-saturday"
CRON_LINE="0 0 * * 6 TZ=Asia/Seoul ${JOB_SCRIPT} >> ${PROJECT_DIR}/data/logs/cron.log 2>&1 ${CRON_TAG}"

mkdir -p "${PROJECT_DIR}/data/logs"
(crontab -l 2>/dev/null | grep -v "${CRON_TAG}" || true; echo "${CRON_LINE}") | crontab -

echo "설치 완료: 매주 토요일 09:00 KST (00:00 UTC) 자동 수급 집계 크론이 등록되었습니다."
crontab -l | grep "${CRON_TAG}"
