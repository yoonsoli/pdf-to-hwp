#!/usr/bin/env bash
# 하위호환 래퍼 — 실제 구현은 pdf_to_pngs.py (크로스 플랫폼)
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3 || command -v python)"
exec "$PY" "$DIR/pdf_to_pngs.py" "$@"
