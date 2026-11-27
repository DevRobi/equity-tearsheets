#!/bin/sh
# Cron wrapper for the fundamentals ingester.
#
# Always runs from backend/ so the relative DATABASE_URL and cache dir resolve
# to the same files the API server uses, and always uses the repo venv.
#
# Usage (mirrors the python CLI):
#   scripts/ingest_fundamentals.sh --market sec
#   scripts/ingest_fundamentals.sh --market intl
#   scripts/ingest_fundamentals.sh --forever
#
# Crontab examples (crontab -e):
#   30 2 * * *  /path/to/equity-tearsheets/backend/scripts/ingest_fundamentals.sh --market sec  >> /path/to/equity-tearsheets/backend/logs/ingest_sec.log 2>&1
#   30 5 * * *  /path/to/equity-tearsheets/backend/scripts/ingest_fundamentals.sh --market intl >> /path/to/equity-tearsheets/backend/logs/ingest_intl.log 2>&1
set -eu

BACKEND_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$BACKEND_DIR"
mkdir -p logs

exec "$BACKEND_DIR/.venv/bin/python" -m app.jobs.ingest_fundamentals "$@"
