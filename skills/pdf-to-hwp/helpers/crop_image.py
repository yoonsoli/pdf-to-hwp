#!/usr/bin/env python3
"""pdf-to-hwp helper: bbox 기반 이미지 자르기 (크로스 플랫폼: macOS/Linux/Windows)

사용법:
    python3 crop_image.py <source.png> <x> <y> <w> <h> <out.png>

좌표는 source.png의 픽셀 단위. (x, y)는 좌상단.

백엔드 우선순위: Pillow → ImageMagick(magick)
(Windows System32의 convert.exe와 충돌하므로 'convert' 명령은 사용하지 않음)
"""
import shutil
import subprocess
import sys
from pathlib import Path

# Windows 콘솔/파이프의 cp949 기본 인코딩으로 한글 출력이 깨지는 것 방지
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def crop_pillow(src: Path, x: int, y: int, w: int, h: int, out: Path) -> bool:
    try:
        from PIL import Image
    except ImportError:
        return False
    with Image.open(src) as im:
        im.crop((x, y, x + w, y + h)).save(out)
    return True


def crop_imagemagick(src: Path, x: int, y: int, w: int, h: int, out: Path) -> bool:
    if not shutil.which("magick"):
        return False
    r = subprocess.run(
        ["magick", str(src), "-crop", f"{w}x{h}+{x}+{y}", "+repage", str(out)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        print(f"magick 실패: {r.stderr.strip()}", file=sys.stderr)
        return False
    return True


def main():
    if len(sys.argv) != 7:
        print(__doc__, file=sys.stderr)
        sys.exit(1)
    src = Path(sys.argv[1])
    x, y, w, h = (int(v) for v in sys.argv[2:6])
    out = Path(sys.argv[6])

    if not src.is_file():
        print(f"오류: source 이미지가 없습니다: {src}", file=sys.stderr)
        sys.exit(1)
    out.parent.mkdir(parents=True, exist_ok=True)

    if not (crop_pillow(src, x, y, w, h, out) or crop_imagemagick(src, x, y, w, h, out)):
        print("오류: 이미지 자르기 도구가 없습니다. 다음 중 하나를 설치하세요:", file=sys.stderr)
        print("  - Pillow      — pip install pillow (모든 OS, 권장)", file=sys.stderr)
        print("  - ImageMagick — macOS: brew install imagemagick / Windows: winget install ImageMagick.ImageMagick", file=sys.stderr)
        sys.exit(2)

    if out.is_file():
        print(f"완료: {out} ({out.stat().st_size} bytes, {w}x{h}px from {x},{y})")
    else:
        print("오류: 자르기 실패 — 출력 파일이 생성되지 않음", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
