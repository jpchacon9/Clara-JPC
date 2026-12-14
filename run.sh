#!/bin/sh
# One command: ./run.sh [data_folder] [output_file]
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
exec "$PY" -m billpay review --data "${1:-data}" --out "${2:-company_review.csv}"
