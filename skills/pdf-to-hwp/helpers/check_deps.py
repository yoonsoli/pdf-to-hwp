#!/usr/bin/env python3
"""pdf-to-hwp helper: 의존성 확인 (크로스 플랫폼: macOS/Linux/Windows)

사용법: python3 check_deps.py
"""
import importlib.util
import os
import platform
import shutil
import sys
from pathlib import Path

# Windows 콘솔/파이프의 cp949 기본 인코딩으로 한글 출력이 깨지는 것 방지
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

IS_WINDOWS = platform.system() == "Windows"
EXE = ".exe" if IS_WINDOWS else ""

HINTS = {
    "Darwin": {
        "poppler": "brew install poppler",
        "imagemagick": "brew install imagemagick",
    },
    "Linux": {
        "poppler": "sudo apt install poppler-utils",
        "imagemagick": "sudo apt install imagemagick",
    },
    "Windows": {
        "poppler": "choco install poppler  (또는 scoop install poppler / pip install pymupdf)",
        "imagemagick": "winget install ImageMagick.ImageMagick  (또는 pip install pillow)",
    },
}


def hint(pkg):
    return HINTS.get(platform.system(), HINTS["Linux"])[pkg]


def has_module(name):
    return importlib.util.find_spec(name) is not None


def check(cmd, desc):
    if shutil.which(cmd):
        print(f"[OK]    {cmd} — {desc}")
        return True
    print(f"[MISS]  {cmd} — {desc}")
    return False


def check_module(name, label, desc):
    if has_module(name):
        print(f"[OK]    {label} — {desc}")
        return True
    print(f"[MISS]  {label} — {desc}")
    return False


def main():
    ok = True
    default_bin = Path.home() / "workspace" / "rhwp" / "target" / "release" / f"rhwp{EXE}"
    rhwp_bin = Path(os.environ.get("RHWP_BIN", default_bin))

    print(f"=== pdf-to-hwp 의존성 점검 ({platform.system()}) ===")
    print()

    print("[필수]")
    if rhwp_bin.is_file():
        print(f"[OK]    {rhwp_bin} — rhwp 바이너리")
    elif shutil.which("rhwp"):
        print("[OK]    rhwp — PATH에 설치됨")
    else:
        print(f"[MISS]  rhwp 바이너리 — ~/workspace/rhwp 에서 'cargo build --release' 필요")
        ok = False

    print()
    print("[PDF 입력] — 아래 중 하나면 충분")
    p1 = check("pdftoppm", "PDF → PNG (poppler, 권장)")
    p2 = check_module("fitz", "PyMuPDF", "PDF → PNG (pip install pymupdf)")
    if not (p1 or p2):
        print(f"        설치: {hint('poppler')}")
        ok = False
    check("pdftotext", "PDF 텍스트 layer 추출 (선택, 정확도 향상 — PyMuPDF 있으면 대체됨)")

    print()
    print("[이미지 자르기] — 아래 중 하나면 충분")
    i1 = check_module("PIL", "Pillow", "이미지 자르기 (pip install pillow, 권장)")
    i2 = check("magick", "ImageMagick 7")
    if not (i1 or i2):
        print(f"        설치: {hint('imagemagick')}")
        ok = False

    print()
    print("[DOCX 입력 (선택)]")
    if has_module("docx"):
        print("[OK]    python-docx — DOCX 정밀 추출")
    else:
        print("[INFO]  python-docx 없음 — fallback (정규식 추출) 사용. 설치 권장: 'pip install python-docx'")

    print()
    if ok:
        print("결과: 모든 필수 의존성 충족")
        sys.exit(0)
    print("결과: 누락된 필수 의존성 있음")
    sys.exit(1)


if __name__ == "__main__":
    main()
