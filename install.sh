#!/usr/bin/env bash
# pdf-to-hwp 스킬 실행 환경 셋업 (macOS/Linux, 1회 실행)
# Windows는 install.ps1을 사용하세요: powershell -ExecutionPolicy Bypass -File install.ps1
#
# 설치 내용:
#   1. Rust 툴체인 (rustup, 미설치 시)
#   2. poppler(pdftoppm/pdftotext), ImageMagick (Homebrew)
#   3. rhwp 소스 클론 (~/workspace/rhwp) + 릴리즈 빌드
#
# 사용법: bash install.sh

set -euo pipefail

RHWP_DIR="$HOME/workspace/rhwp"

echo "=== [1/3] Rust 툴체인 확인 ==="
if [ -x "$HOME/.cargo/bin/cargo" ] || command -v cargo >/dev/null 2>&1; then
    echo "cargo 있음 — 건너뜀"
else
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
fi
export PATH="$HOME/.cargo/bin:$PATH"

echo "=== [2/3] poppler / ImageMagick 확인 ==="
if command -v brew >/dev/null 2>&1; then
    command -v pdftoppm >/dev/null 2>&1 || brew install poppler
    command -v magick >/dev/null 2>&1 || brew install imagemagick
elif command -v apt-get >/dev/null 2>&1; then
    command -v pdftoppm >/dev/null 2>&1 || sudo apt-get install -y poppler-utils
    command -v magick >/dev/null 2>&1 || sudo apt-get install -y imagemagick
else
    echo "경고: brew/apt 없음 — poppler와 ImageMagick을 수동 설치하거나 'pip install pymupdf pillow'로 대체하세요" >&2
fi

echo "=== [3/3] rhwp 클론 + 빌드 ==="
if [ ! -d "$RHWP_DIR" ]; then
    git clone https://github.com/edwardkim/rhwp.git "$RHWP_DIR"
fi
if [ ! -x "$RHWP_DIR/target/release/rhwp" ]; then
    (cd "$RHWP_DIR" && cargo build --release)
fi

echo
echo "=== 셋업 완료 ==="
"$RHWP_DIR/target/release/rhwp" --version 2>/dev/null || true
SKILL_DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3 || command -v python)"
"$PY" "$SKILL_DIR/skills/pdf-to-hwp/helpers/check_deps.py" || true
echo
echo "Claude Code에서 'PDF를 HWP로 변환해줘'라고 요청하면 스킬이 동작합니다."
