#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${PROJECT_DIR}/data/logs"
mkdir -p "${LOG_DIR}"

export TZ="Asia/Seoul"
STAMP="$(date +%Y-%m-%d_%H%M%S)"
LOG_FILE="${LOG_DIR}/saturday_job_${STAMP}.log"

cd "${PROJECT_DIR}"
echo "[$(date '+%Y-%m-%d %H:%M:%S KST')] Starting Saturday KRX supply-demand pipeline..." | tee -a "${LOG_FILE}"
python3 -m src.scheduler --run-now --max-stocks 750 --days 30 2>&1 | tee -a "${LOG_FILE}"
echo "[$(date '+%Y-%m-%d %H:%M:%S KST')] Finished." | tee -a "${LOG_FILE}"
