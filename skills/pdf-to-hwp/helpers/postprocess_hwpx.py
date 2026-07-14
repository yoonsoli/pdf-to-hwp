#!/usr/bin/env python3
"""pdf-to-hwp helper: rhwp build-from-ingest 산출 HWPX 후처리.

rhwp v0.7.18 기준 build-from-ingest 산출물의 두 가지 문제를 정정한다:
1. 각 문단에 lineseg 캐시가 1개(전체 텍스트 폭)로 저장되어, rhwp export-pdf 등
   저장된 lineseg를 신뢰하는 렌더러에서 문단이 한 줄로 압축된다.
   → <hp:linesegarray> 제거로 재배치(reflow)를 강제한다.
2. 일반 문단용 borderFill id="1"이 SOLID 0.1mm로 생성되어 모든 문단에
   테두리 박스가 그려진다. → 4변 테두리를 NONE으로 바꾼다.
   (boxed 블록용 borderFill id="2"는 건드리지 않는다.)

추가로 --margins 로 페이지 여백을 조절할 수 있다 (빌더 기본값은
좌우 30mm/상 20mm/하 15mm — 일반 문서는 20,20,20,15 권장).

사용법: postprocess_hwpx.py <in.hwpx> [out.hwpx] [--margins L,R,T,B[,머리말,꼬리말]]
        (out 생략 시 in-place, 여백 단위는 mm)
"""
import re
import shutil
import sys
import tempfile
import zipfile

# Windows 콘솔/파이프의 cp949 기본 인코딩으로 한글 출력이 깨지는 것 방지
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HWPUNIT_PER_MM = 7200 / 25.4


def apply_margins(text: str, margins) -> str:
    l, r, t, b = margins[:4]
    header = margins[4] if len(margins) > 4 else 15
    footer = margins[5] if len(margins) > 5 else 15
    mm = lambda v: round(v * HWPUNIT_PER_MM)
    return re.sub(
        r'<hp:margin header="\d+" footer="\d+" gutter="(\d+)" '
        r'left="\d+" right="\d+" top="\d+" bottom="\d+"/>',
        f'<hp:margin header="{mm(header)}" footer="{mm(footer)}" gutter="\\1" '
        f'left="{mm(l)}" right="{mm(r)}" top="{mm(t)}" bottom="{mm(b)}"/>',
        text,
    )


def postprocess(src: str, dst: str, margins=None) -> None:
    with tempfile.NamedTemporaryFile(suffix=".hwpx", delete=False) as tmp:
        tmp_path = tmp.name

    seg_removed = 0
    border_fixed = False
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(
        tmp_path, "w", zipfile.ZIP_DEFLATED
    ) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            name = item.filename
            if re.search(r"section\d+\.xml$", name):
                text = data.decode("utf-8")
                seg_removed += text.count("<hp:linesegarray>")
                text = re.sub(
                    r"<hp:linesegarray>.*?</hp:linesegarray>", "", text, flags=re.S
                )
                if margins:
                    text = apply_margins(text, margins)
                data = text.encode("utf-8")
            elif name.endswith("header.xml"):
                text = data.decode("utf-8")
                m = re.search(
                    r'<hh:borderFill id="1".*?</hh:borderFill>', text, flags=re.S
                )
                if m and 'type="SOLID"' in m.group(0):
                    fixed = m.group(0).replace('type="SOLID"', 'type="NONE"')
                    text = text[: m.start()] + fixed + text[m.end() :]
                    border_fixed = True
                data = text.encode("utf-8")
            zout.writestr(item, data)

    shutil.move(tmp_path, dst)
    print(f"후처리 완료: {dst} (lineseg {seg_removed}개 제거, "
          f"기본 문단 테두리 {'NONE 처리' if border_fixed else '변경 없음'}"
          + (f", 여백 {'x'.join(str(m) for m in margins)}mm" if margins else "")
          + ")")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    margins = None
    for a in sys.argv[1:]:
        if a.startswith("--margins"):
            val = a.split("=", 1)[1] if "=" in a else sys.argv[sys.argv.index(a) + 1]
            margins = [float(x) for x in val.split(",")]
            if val in args:
                args.remove(val)
    if not args:
        print(__doc__)
        sys.exit(1)
    src = args[0]
    dst = args[1] if len(args) > 1 else args[0]
    postprocess(src, dst, margins)
