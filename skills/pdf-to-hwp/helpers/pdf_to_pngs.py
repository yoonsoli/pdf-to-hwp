#!/usr/bin/env python3
"""pdf-to-hwp helper: PDF → 페이지별 PNG (크로스 플랫폼: macOS/Linux/Windows)

사용법:
    python3 pdf_to_pngs.py <input.pdf> <out_dir> [<dpi>]

출력: <out_dir>/page_001.png, page_002.png, ... (+ text.txt — 텍스트 layer 있으면)

변환 백엔드 우선순위: pdftoppm(poppler) → PyMuPDF(fitz) → ImageMagick(magick)
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Windows 콘솔/파이프의 cp949 기본 인코딩으로 한글 출력이 깨지는 것 방지
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def which(cmd):
    return shutil.which(cmd)


def run(args):
    return subprocess.run(args, capture_output=True, text=True)


def rename_pdftoppm_pages(outdir: Path):
    # pdftoppm은 page-1.png / page-01.png 형식 → page_001.png으로 통일
    for f in sorted(outdir.glob("page-*.png")):
        m = re.match(r"page-(\d+)\.png$", f.name)
        if m:
            f.rename(outdir / f"page_{int(m.group(1)):03d}.png")


def convert_pdftoppm(inp: Path, outdir: Path, dpi: int) -> bool:
    r = run(["pdftoppm", "-r", str(dpi), "-png", str(inp), str(outdir / "page"), "-f", "1"])
    if r.returncode != 0:
        print(f"pdftoppm 실패: {r.stderr.strip()}", file=sys.stderr)
        return False
    rename_pdftoppm_pages(outdir)
    return True


def convert_pymupdf(inp: Path, outdir: Path, dpi: int) -> bool:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return False
    with fitz.open(str(inp)) as doc:
        for i, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi)
            pix.save(str(outdir / f"page_{i:03d}.png"))
    return True


def convert_imagemagick(inp: Path, outdir: Path, dpi: int) -> bool:
    # Windows의 System32 convert.exe(파일시스템 변환기)와 충돌하므로 'magick'만 사용
    if not which("magick"):
        return False
    r = run(["magick", "-density", str(dpi), str(inp), str(outdir / "page_%03d.png")])
    if r.returncode != 0:
        print(f"magick 실패: {r.stderr.strip()}", file=sys.stderr)
        return False
    # magick은 0부터 번호 매김 → 1부터로 보정
    pages = sorted(outdir.glob("page_*.png"))
    if pages and pages[0].name == "page_000.png":
        for f in reversed(pages):
            n = int(f.stem.split("_")[1])
            f.rename(outdir / f"page_{n + 1:03d}.png")
    return True


def extract_text(inp: Path, outdir: Path):
    """텍스트 layer 추출 (보조 자료, 실패해도 무시)"""
    txt = outdir / "text.txt"
    if which("pdftotext"):
        r = run(["pdftotext", "-layout", str(inp), str(txt)])
        if r.returncode == 0:
            return
    try:
        import fitz
        with fitz.open(str(inp)) as doc:
            text = "\n\f\n".join(page.get_text() for page in doc)
        if text.strip():
            txt.write_text(text, encoding="utf-8")
    except ImportError:
        pass


def main():
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        sys.exit(1)
    inp = Path(sys.argv[1])
    outdir = Path(sys.argv[2])
    dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 300

    if not inp.is_file():
        print(f"오류: 입력 PDF가 존재하지 않습니다: {inp}", file=sys.stderr)
        sys.exit(1)
    outdir.mkdir(parents=True, exist_ok=True)

    ok = False
    if which("pdftoppm"):
        ok = convert_pdftoppm(inp, outdir, dpi)
    if not ok:
        ok = convert_pymupdf(inp, outdir, dpi)
    if not ok:
        ok = convert_imagemagick(inp, outdir, dpi)
    if not ok:
        print("오류: PDF 변환 도구가 없습니다. 다음 중 하나를 설치하세요:", file=sys.stderr)
        print("  - poppler (pdftoppm)  — macOS: brew install poppler / Windows: choco install poppler", file=sys.stderr)
        print("  - PyMuPDF             — pip install pymupdf (모든 OS)", file=sys.stderr)
        print("  - ImageMagick (magick)", file=sys.stderr)
        sys.exit(2)

    extract_text(inp, outdir)

    count = len(list(outdir.glob("page_*.png")))
    print(f"완료: {count} 페이지 → {outdir}/page_NNN.png")
    if (outdir / "text.txt").is_file():
        print(f"텍스트 layer: {outdir / 'text.txt'}")


if __name__ == "__main__":
    main()
