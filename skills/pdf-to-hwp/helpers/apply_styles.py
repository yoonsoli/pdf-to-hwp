#!/usr/bin/env python3
"""pdf-to-hwp helper: 마커 기반 문단/글자 스타일 적용.

rhwp build-from-ingest는 모든 문단을 단일 스타일(10pt, JUSTIFY)로 출력한다.
이 스크립트는 ingest 텍스트에 심어둔 마커를 해석해 HWPX charPr/paraPr를
header.xml에 추가하고 해당 문단에 배정한 뒤 마커를 제거한다.

주의: rhwp 파서는 charPr/paraPr의 id 속성을 무시하고 문서 내 등장 순서
(배열 인덱스)로 참조를 해석한다. 따라서 새 스타일 id는 반드시 기존 개수에
이어지는 연속 번호여야 한다 (한컴은 id 기반이라 양쪽 모두 호환).

범용 마커 (원본 충실 재현용 — 권장):
  #s:<토큰,...># 텍스트
  토큰: 숫자      → 글자 크기 pt (예: 14, 11.5)
        b         → 굵게
        #RRGGBB   → 글자 색
        c / r / l → 가운데 / 오른쪽 / 왼쪽 정렬 (기본 양쪽 정렬)
        i<mm>     → 왼쪽 들여쓰기 mm (예: i5)
        sb<pt>    → 문단 위 여백 pt / sa<pt> → 문단 아래 여백 pt
  예: "#s:14,b# □ 추진 배경", "#s:11.5,i5# ○ 세부 과제", "#s:9,#595959,c# 캡션"

프리셋 마커 (빠른 지정용):
  #t#(20pt 굵게 가운데) #st#(11pt 회색 가운데) #(16pt 굵게) ##(13pt) ###(11pt)
  #c#(가운데) #li#/#li2#(들여쓰기) #cap#(8.5pt 회색 가운데)

인라인 마커: **굵게** — 문단 스타일이 굵게가 아닐 때 해당 구간만 굵게 처리
(#s: 문단에서는 같은 크기/색의 굵게 변형을 자동 생성)

사용법: apply_styles.py <in.hwpx> [out.hwpx]   (out 생략 시 in-place)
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

# 논리 스타일 정의: (charPr 변형, paraPr 변형)
CHAR_DEFS = {
    "title":    dict(height="2000", bold=True),
    "subtitle": dict(height="1100", color="#404040"),
    "h1":       dict(height="1600", bold=True),
    "h2":       dict(height="1300", bold=True),
    "h3":       dict(height="1100", bold=True),
    "caption":  dict(height="850", color="#595959"),
    "bold":     dict(bold=True),
    "small":    dict(height="900"),
}
PARA_DEFS = {
    "title":    dict(align="CENTER", prev="400", nxt="600"),
    "subtitle": dict(align="CENTER", nxt="800"),
    "h1":       dict(prev="800", nxt="400", keep_next=True),
    "h2":       dict(prev="600", nxt="300", keep_next=True),
    "h3":       dict(prev="400", nxt="200", keep_next=True),
    "center":   dict(align="CENTER"),
    "caption":  dict(align="CENTER", prev="200", nxt="600"),
    "li":       dict(left="1500", nxt="100"),
    "li2":      dict(left="3000", nxt="100"),
    # 이미지 전용: 줄간격 100% — 160%면 한컴이 이미지 높이의 60%만큼 위아래 여백을 만든다
    "imgpara":  dict(align="CENTER", line_spacing="100", prev="100", nxt="100"),
}
# (마커, char 스타일, para 스타일) — 긴 마커 먼저 매칭
MARKERS = [
    ("#t# ",   "title",   "title"),
    ("#st# ",  "subtitle", "subtitle"),
    ("#cap# ", "caption", "caption"),
    ("#c# ",   None,      "center"),
    ("#li2# ", None,      "li2"),
    ("#li# ",  None,      "li"),
    ("### ",   "h3",      "h3"),
    ("## ",    "h2",      "h2"),
    ("# ",     "h1",      "h1"),
]


HWPUNIT_PER_MM = 7200 / 25.4


def parse_spec(spec):
    """'#s:14,b,#1F4E79,c,i5#'의 토큰부를 스타일 dict로 파싱."""
    out = {"char": {}, "para": {}}
    for tok in spec.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if tok == "b":
            out["char"]["bold"] = True
        elif tok.startswith("#") and len(tok) == 7:
            out["char"]["color"] = tok
        elif tok in ("c", "r", "l"):
            out["para"]["align"] = {"c": "CENTER", "r": "RIGHT", "l": "LEFT"}[tok]
        elif tok.startswith("i"):
            out["para"]["left"] = str(round(float(tok[1:]) * HWPUNIT_PER_MM))
        elif tok.startswith("sb"):
            out["para"]["prev"] = str(round(float(tok[2:]) * 100))
        elif tok.startswith("sa"):
            out["para"]["nxt"] = str(round(float(tok[2:]) * 100))
        else:
            try:
                out["char"]["height"] = str(round(float(tok) * 100))
            except ValueError:
                pass
    return out


def make_charpr(base, new_id, height=None, color=None, bold=False):
    pr = re.sub(r'id="\d+"', f'id="{new_id}"', base, count=1)
    if height:
        pr = re.sub(r'height="\d+"', f'height="{height}"', pr, count=1)
    if color:
        pr = re.sub(r'textColor="#000000"', f'textColor="{color}"', pr, count=1)
    if bold:
        pr = pr.replace("</hh:charPr>", "<hh:bold/></hh:charPr>")
    return pr


def make_parapr(base, new_id, align=None, prev=None, nxt=None, keep_next=False,
                left=None, line_spacing=None):
    pr = re.sub(r'id="\d+"', f'id="{new_id}"', base, count=1)
    if align:
        pr = re.sub(r'horizontal="JUSTIFY"', f'horizontal="{align}"', pr)
    if prev is not None:
        pr = re.sub(r'<hc:prev value="\d+"', f'<hc:prev value="{prev}"', pr)
    if nxt is not None:
        pr = re.sub(r'<hc:next value="\d+"', f'<hc:next value="{nxt}"', pr)
    if left is not None:
        pr = re.sub(r'<hc:left value="\d+"', f'<hc:left value="{left}"', pr)
    if line_spacing is not None:
        pr = re.sub(r'(<hh:lineSpacing type="PERCENT" value=")\d+',
                    rf"\g<1>{line_spacing}", pr)
    if keep_next:
        pr = pr.replace('keepWithNext="0"', 'keepWithNext="1"')
    return pr


def extend_header(header):
    """새 charPr/paraPr를 연속 인덱스로 추가하고 (header, char_ids, para_ids) 반환."""
    base_char = re.search(r'<hh:charPr id="0".*?</hh:charPr>', header, re.S).group(0)
    n_char = len(re.findall(r"<hh:charPr id=", header))
    char_ids, chunks = {}, []
    for i, (name, spec) in enumerate(CHAR_DEFS.items()):
        char_ids[name] = str(n_char + i)
        chunks.append(make_charpr(base_char, n_char + i, **spec))
    header = header.replace("</hh:charProperties>",
                            "".join(chunks) + "</hh:charProperties>")

    base_para = re.search(r'<hh:paraPr id="0".*?</hh:paraPr>', header, re.S).group(0)
    n_para = len(re.findall(r"<hh:paraPr id=", header))
    para_ids, chunks = {}, []
    for i, (name, spec) in enumerate(PARA_DEFS.items()):
        para_ids[name] = str(n_para + i)
        chunks.append(make_parapr(base_para, n_para + i, **spec))
    header = header.replace("</hh:paraProperties>",
                            "".join(chunks) + "</hh:paraProperties>")

    header = re.sub(r'<hh:charProperties itemCnt="\d+"',
                    f'<hh:charProperties itemCnt="{n_char + len(CHAR_DEFS)}"',
                    header, count=1)
    header = re.sub(r'<hh:paraProperties itemCnt="\d+"',
                    f'<hh:paraProperties itemCnt="{n_para + len(PARA_DEFS)}"',
                    header, count=1)
    return header, char_ids, para_ids


def split_bold_runs(p_xml, t_elem, text, normal_id, bold_id):
    """<hp:t> 텍스트의 **...** 구간을 볼드 run으로 분할."""
    if text.count("**") < 2:
        return p_xml.replace(t_elem, f"<hp:t>{text}</hp:t>", 1)
    parts = re.split(r"\*\*(.+?)\*\*", text)
    runs = []
    for i, part in enumerate(parts):
        if part == "":
            continue
        pr = bold_id if i % 2 == 1 else normal_id
        runs.append(f'<hp:run charPrIDRef="{pr}"><hp:t>{part}</hp:t></hp:run>')
    whole_run = re.search(
        r'<hp:run charPrIDRef="\d+">' + re.escape(t_elem) + r"</hp:run>",
        p_xml, re.S)
    if whole_run:
        return p_xml.replace(whole_run.group(0), "".join(runs), 1)
    return p_xml.replace(t_elem, f"<hp:t>{text.replace('**', '')}</hp:t>", 1)


SPEC_RE = re.compile(r"^#s:([^#]*(?:#[0-9A-Fa-f]{6}[^#]*)*)# ")


def style_paragraph(p_xml, char_ids, para_ids, spec_ids):
    m = re.search(r"<hp:t>(.*?)</hp:t>", p_xml, re.S)
    if not m:
        return p_xml
    text = m.group(1)

    # 0) #pb# — 이 문단부터 새 페이지 (원본 페이지 경계 유지용). 다른 마커와 조합 가능.
    if text.startswith("#pb#"):
        text = text[len("#pb#"):]
        p_xml = p_xml.replace(m.group(0), f"<hp:t>{text}</hp:t>", 1)
        p_xml = re.sub(r'(<hp:p[^>]*pageBreak=")\d+', r"\g<1>1", p_xml, count=1)
        m = re.search(r"<hp:t>(.*?)</hp:t>", p_xml, re.S)
        text = m.group(1)

    # 1) 범용 #s: 마커 (원본 충실 재현)
    sm = SPEC_RE.match(text)
    if sm and sm.group(1) in spec_ids:
        ids = spec_ids[sm.group(1)]      # (char_id, char_bold_id, para_id)
        stripped = text[sm.end():]
        p_xml = re.sub(r'(<hp:p[^>]*paraPrIDRef=")\d+',
                       rf"\g<1>{ids[2]}", p_xml, count=1)
        p_xml = re.sub(r'(<hp:run charPrIDRef=")\d+', rf"\g<1>{ids[0]}", p_xml)
        return split_bold_runs(p_xml, m.group(0), stripped, ids[0], ids[1])

    # 2) 프리셋 마커
    for marker, char_style, para_style in MARKERS:
        if text.startswith(marker):
            stripped = text[len(marker):]
            p_xml = re.sub(r'(<hp:p[^>]*paraPrIDRef=")\d+',
                           rf"\g<1>{para_ids[para_style]}", p_xml, count=1)
            if char_style:
                # 제목류: 전체가 이미 굵게/크게 — 인라인 마커는 제거만
                p_xml = p_xml.replace(
                    m.group(0), f"<hp:t>{stripped.replace('**', '')}</hp:t>", 1)
                p_xml = re.sub(r'(<hp:run charPrIDRef=")\d+',
                               rf"\g<1>{char_ids[char_style]}", p_xml)
            else:
                # 본문 계열(li/li2/center): 인라인 볼드 유지
                p_xml = split_bold_runs(p_xml, m.group(0), stripped,
                                        "0", char_ids["bold"])
            return p_xml

    # 3) 마커 없는 일반 문단: **...** 인라인 볼드만 처리
    return split_bold_runs(p_xml, m.group(0), text, "0", char_ids["bold"])


def main(src, dst):
    with tempfile.NamedTemporaryFile(suffix=".hwpx", delete=False) as tmp:
        tmp_path = tmp.name

    with zipfile.ZipFile(src) as zin:
        entries = {i.filename: zin.read(i.filename) for i in zin.infolist()}

    header_name = next(n for n in entries if n.endswith("header.xml"))
    header, char_ids, para_ids = extend_header(entries[header_name].decode("utf-8"))

    # #s: 스펙 사전 수집 → 스펙별 charPr(일반/굵게) + paraPr 동적 생성
    spec_strs = []
    for name in entries:
        if re.search(r"section\d+\.xml$", name):
            for sm in re.finditer(
                r"<hp:t>(?:#pb#)?#s:([^#<]*(?:#[0-9A-Fa-f]{6}[^#<]*)*)# ",
                entries[name].decode("utf-8"),
            ):
                if sm.group(1) not in spec_strs:
                    spec_strs.append(sm.group(1))

    spec_ids = {}
    if spec_strs:
        base_char = re.search(r'<hh:charPr id="0".*?</hh:charPr>', header, re.S).group(0)
        base_para = re.search(r'<hh:paraPr id="0".*?</hh:paraPr>', header, re.S).group(0)
        n_char = len(re.findall(r"<hh:charPr id=", header))
        n_para = len(re.findall(r"<hh:paraPr id=", header))
        char_chunks, para_chunks = [], []
        for spec_str in spec_strs:
            spec = parse_spec(spec_str)
            cid, cbid, pid = n_char, n_char + 1, n_para
            char_chunks.append(make_charpr(base_char, cid, **spec["char"]))
            char_chunks.append(
                make_charpr(base_char, cbid, **{**spec["char"], "bold": True}))
            para_chunks.append(make_parapr(base_para, pid, **spec["para"]))
            spec_ids[spec_str] = (str(cid), str(cbid), str(pid))
            n_char += 2
            n_para += 1
        header = header.replace("</hh:charProperties>",
                                "".join(char_chunks) + "</hh:charProperties>")
        header = header.replace("</hh:paraProperties>",
                                "".join(para_chunks) + "</hh:paraProperties>")
        header = re.sub(r'<hh:charProperties itemCnt="\d+"',
                        f'<hh:charProperties itemCnt="{n_char}"', header, count=1)
        header = re.sub(r'<hh:paraProperties itemCnt="\d+"',
                        f'<hh:paraProperties itemCnt="{n_para}"', header, count=1)

    entries[header_name] = header.encode("utf-8")

    styled = 0
    for name in entries:
        if re.search(r"section\d+\.xml$", name):
            text = entries[name].decode("utf-8")

            def repl(m):
                nonlocal styled
                out = style_paragraph(m.group(0), char_ids, para_ids, spec_ids)
                if out != m.group(0):
                    styled += 1
                return out

            text = re.sub(r"<hp:p .*?</hp:p>", repl, text, flags=re.S)

            # 이미지/표 문단: 줄간격 100% 전용 paraPr로 교체 — 본문 줄간격(160%)이
            # 이미지·표 라인에 적용되면 한컴에서 개체 높이의 60%만큼 여백이 생긴다.
            def fix_img_para(m):
                p = m.group(0)
                if "<hp:pic " not in p and "<hp:tbl " not in p:
                    return p
                return re.sub(r'(<hp:p[^>]*paraPrIDRef=")\d+',
                              rf"\g<1>{para_ids['imgpara']}", p, count=1)

            text = re.sub(r"<hp:p .*?</hp:p>", fix_img_para, text, flags=re.S)

            # 꼬리말 정규화: 빌더가 존재하지 않는 charPr를 참조(댕글링)하므로
            # 전용 9pt + 가운데 정렬로 강제한다.
            def fix_footer(m):
                f = m.group(0)
                f = re.sub(r'paraPrIDRef="\d+"',
                           f'paraPrIDRef="{para_ids["center"]}"', f)
                f = re.sub(r'charPrIDRef="\d+"',
                           f'charPrIDRef="{char_ids["small"]}"', f)
                return f

            text = re.sub(r"<hp:footer\b.*?</hp:footer>", fix_footer, text,
                          flags=re.S)
            entries[name] = text.encode("utf-8")

    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, data)

    shutil.move(tmp_path, dst)
    print(f"스타일 적용 완료: {dst} (문단 {styled}개, "
          f"charPr {char_ids} / paraPr {para_ids})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else sys.argv[1])
