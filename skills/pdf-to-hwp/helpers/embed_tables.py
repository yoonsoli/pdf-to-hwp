#!/usr/bin/env python3
"""pdf-to-hwp helper: 진짜 HWP 표(<hp:tbl>) 삽입.

본문에 `#tbl:<id>#` 텍스트만 있는 문단을 tables.json에 정의된 실제 편집 가능한
표로 치환한다. 셀 배경색/글자색/굵게/정렬/병합(colspan)을 지원해 원본 표의
색감을 재현한다. header.xml에 필요한 borderFill/charPr/paraPr를 추가한다
(rhwp 파서가 id 대신 배열 인덱스로 참조하므로 반드시 연속 번호로 발급).

tables.json 스키마:
{
  "<표id>": {
    "width_mm": 178,               // 표 전체 폭
    "col_widths_mm": [30, 70, 78], // 열 폭 (합계=width_mm)
    "font_pt": 9.5,                // 기본 글자 크기
    "border_color": "#C5D3EA",     // 격자선 색
    "align": "l",                  // 기본 셀 정렬 l/c/r
    "rows": [
      {"h_mm": 8,                  // 선택: 최소 행 높이 (한컴이 내용에 맞게 늘림)
       "cells": [
         "단순 텍스트",             // 문자열 또는 객체
         {"text": "값", "bg": "#1F3864", "color": "#FFFFFF",
          "bold": true, "align": "c", "colspan": 3}
       ]}
    ]
  }
}
- 셀 text 안 "\n" → 셀 내 여러 문단. "**...**" → 굵게 run.

사용법: embed_tables.py <in.hwpx> <tables.json> [out.hwpx]
"""
import json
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


class StylePool:
    """header.xml에 추가할 borderFill/charPr/paraPr를 연속 인덱스로 관리."""

    def __init__(self, header):
        self.header = header
        self.n_border = len(re.findall(r"<hh:borderFill id=", header))
        self.n_char = len(re.findall(r"<hh:charPr id=", header))
        self.n_para = len(re.findall(r"<hh:paraPr id=", header))
        self.base_char = re.search(
            r'<hh:charPr id="0".*?</hh:charPr>', header, re.S).group(0)
        self.base_para = re.search(
            r'<hh:paraPr id="0".*?</hh:paraPr>', header, re.S).group(0)
        self.borders, self.chars, self.paras = {}, {}, {}
        self.border_xml, self.char_xml, self.para_xml = [], [], []

    def border(self, line_color, bg):
        key = (line_color, bg)
        if key in self.borders:
            return self.borders[key]
        self.n_border += 1
        bid = self.n_border
        fill = (f'<hc:fillBrush><hc:winBrush faceColor="{bg}" '
                f'hatchColor="#000000" alpha="0"/></hc:fillBrush>') if bg else ""
        side = f'type="SOLID" width="0.12 mm" color="{line_color}"'
        self.border_xml.append(
            f'<hh:borderFill id="{bid}" threeD="0" shadow="0" centerLine="NONE" '
            f'breakCellSeparateLine="0">'
            f'<hh:slash type="NONE" Crooked="0" isCounter="0"/>'
            f'<hh:backSlash type="NONE" Crooked="0" isCounter="0"/>'
            f'<hh:leftBorder {side}/><hh:rightBorder {side}/>'
            f'<hh:topBorder {side}/><hh:bottomBorder {side}/>{fill}</hh:borderFill>')
        self.borders[key] = bid
        return bid

    def charpr(self, size_pt, bold, color):
        key = (size_pt, bold, color)
        if key in self.chars:
            return self.chars[key]
        cid = self.n_char
        self.n_char += 1
        pr = re.sub(r'id="\d+"', f'id="{cid}"', self.base_char, count=1)
        pr = re.sub(r'height="\d+"', f'height="{round(size_pt * 100)}"', pr, count=1)
        if color:
            pr = re.sub(r'textColor="#000000"', f'textColor="{color}"', pr, count=1)
        if bold:
            pr = pr.replace("</hh:charPr>", "<hh:bold/></hh:charPr>")
        self.char_xml.append(pr)
        self.chars[key] = cid
        return cid

    def parapr(self, align):
        if align in self.paras:
            return self.paras[align]
        pid = self.n_para
        self.n_para += 1
        pr = re.sub(r'id="\d+"', f'id="{pid}"', self.base_para, count=1)
        hwp_align = {"l": "LEFT", "c": "CENTER", "r": "RIGHT"}[align]
        pr = re.sub(r'horizontal="JUSTIFY"', f'horizontal="{hwp_align}"', pr)
        pr = re.sub(r'(<hh:lineSpacing type="PERCENT" value=")\d+', r"\g<1>130", pr)
        self.para_xml.append(pr)
        self.paras[align] = pid
        return pid

    def flush(self):
        h = self.header
        if self.border_xml:
            h = h.replace("</hh:borderFills>",
                          "".join(self.border_xml) + "</hh:borderFills>")
            h = re.sub(r'<hh:borderFills itemCnt="\d+"',
                       f'<hh:borderFills itemCnt="{self.n_border}"', h, count=1)
        if self.char_xml:
            h = h.replace("</hh:charProperties>",
                          "".join(self.char_xml) + "</hh:charProperties>")
            h = re.sub(r'<hh:charProperties itemCnt="\d+"',
                       f'<hh:charProperties itemCnt="{self.n_char}"', h, count=1)
        if self.para_xml:
            h = h.replace("</hh:paraProperties>",
                          "".join(self.para_xml) + "</hh:paraProperties>")
            h = re.sub(r'<hh:paraProperties itemCnt="\d+"',
                       f'<hh:paraProperties itemCnt="{self.n_para}"', h, count=1)
        return h


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# 셀 내 줄 단위 스타일 마커: "#f:10,b,#FFFFFF,c# 제목 줄"
LINE_RE = re.compile(r"^#f:([^#]*(?:#[0-9A-Fa-f]{6}[^#]*)*)# ")


def line_style(spec, d_size, d_color, d_align):
    size, bold, color, align = d_size, False, d_color, d_align
    for tok in spec.split(","):
        tok = tok.strip()
        if tok == "b":
            bold = True
        elif tok.startswith("#") and len(tok) == 7:
            color = tok
        elif tok in ("l", "c", "r"):
            align = tok
        elif tok:
            try:
                size = float(tok)
            except ValueError:
                pass
    return size, bold, color, align


def cell_paragraphs(text, pool, d_size, d_color, d_align, cell_bold):
    """셀 텍스트를 <hp:p> 시퀀스로. 개행(\\n)·**볼드**·#f: 줄 마커 지원."""
    paras = []
    for line in text.split("\\n") if "\\n" in text else text.split("\n"):
        m = LINE_RE.match(line)
        if m:
            size, bold, color, align = line_style(m.group(1), d_size, d_color, d_align)
            line = line[m.end():]
        else:
            size, bold, color, align = d_size, cell_bold, d_color, d_align
        char_id = pool.charpr(size, bold, color)
        bold_id = pool.charpr(size, True, color)
        para_id = pool.parapr(align)
        runs = []
        parts = re.split(r"\*\*(.+?)\*\*", line)
        for i, part in enumerate(parts):
            if part == "":
                continue
            pr = bold_id if i % 2 == 1 else char_id
            runs.append(f'<hp:run charPrIDRef="{pr}"><hp:t>{esc(part)}</hp:t></hp:run>')
        if not runs:
            runs = [f'<hp:run charPrIDRef="{char_id}"><hp:t></hp:t></hp:run>']
        paras.append(
            f'<hp:p id="0" paraPrIDRef="{para_id}" styleIDRef="0" pageBreak="0" '
            f'columnBreak="0" merged="0">{"".join(runs)}</hp:p>')
    return "".join(paras)


def build_table(spec, pool, uid):
    width = round(spec["width_mm"] * HWPUNIT_PER_MM)
    col_mm = spec.get("col_widths_mm")
    if not col_mm:
        n = max(len(r["cells"]) for r in spec["rows"])
        col_mm = [spec["width_mm"] / n] * n
    col_w = [round(w * HWPUNIT_PER_MM) for w in col_mm]
    n_cols = len(col_w)
    font_pt = spec.get("font_pt", 9.5)
    line_color = spec.get("border_color", "#000000")
    default_align = spec.get("align", "l")
    grid_bid = pool.border(line_color, None)

    rows_xml = []
    total_h = 0
    for r_idx, row in enumerate(spec["rows"]):
        h_mm = row.get("h_mm", 8)
        row_h = round(h_mm * HWPUNIT_PER_MM)
        total_h += row_h
        tcs = []
        col_cursor = 0
        for cell in row["cells"]:
            if isinstance(cell, str):
                cell = {"text": cell}
            span = cell.get("colspan", 1)
            w = sum(col_w[col_cursor:col_cursor + span])
            bg = cell.get("bg")
            color = cell.get("color")
            bold = cell.get("bold", False)
            align = cell.get("align", default_align)
            size = cell.get("size", font_pt)
            bid = pool.border(cell.get("border_color", line_color), bg)
            paras = cell_paragraphs(cell.get("text", ""), pool, size, color,
                                    align, bold)
            tcs.append(
                f'<hp:tc name="" header="0" hasMargin="0" protect="0" editable="0" '
                f'dirty="0" borderFillIDRef="{bid}">'
                f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" '
                f'vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" '
                f'textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">{paras}'
                f'</hp:subList>'
                f'<hp:cellAddr colAddr="{col_cursor}" rowAddr="{r_idx}"/>'
                f'<hp:cellSpan colSpan="{span}" rowSpan="1"/>'
                f'<hp:cellSz width="{w}" height="{row_h}"/>'
                f'<hp:cellMargin left="141" right="141" top="141" bottom="141"/>'
                f'</hp:tc>')
            col_cursor += span
        rows_xml.append("<hp:tr>" + "".join(tcs) + "</hp:tr>")

    return (
        f'<hp:tbl id="{1800000000 + uid}" zOrder="{500 + uid}" numberingType="TABLE" '
        f'textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" '
        f'pageBreak="CELL" repeatHeader="1" rowCnt="{len(spec["rows"])}" '
        f'colCnt="{n_cols}" cellSpacing="0" borderFillIDRef="{grid_bid}" noAdjust="0">'
        f'<hp:sz width="{width}" widthRelTo="ABSOLUTE" height="{total_h}" '
        f'heightRelTo="ABSOLUTE" protect="0"/>'
        f'<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" '
        f'allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" '
        f'vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
        f'<hp:outMargin left="0" right="0" top="140" bottom="140"/>'
        f'<hp:inMargin left="510" right="510" top="140" bottom="140"/>'
        + "".join(rows_xml) + "</hp:tbl>")


def main(src, tables_path, dst):
    tables = json.load(open(tables_path, encoding="utf-8"))
    with zipfile.ZipFile(src) as zin:
        entries = {i.filename: zin.read(i.filename) for i in zin.infolist()}

    header_name = next(n for n in entries if n.endswith("header.xml"))
    pool = StylePool(entries[header_name].decode("utf-8"))

    inserted = []
    uid = [0]
    for name in list(entries):
        if not re.search(r"section\d+\.xml$", name):
            continue
        text = entries[name].decode("utf-8")

        def repl(m):
            tid = m.group(1)
            if tid not in tables:
                print(f"경고: tables.json에 '{tid}' 정의 없음 — 플레이스홀더 유지")
                return m.group(0)
            uid[0] += 1
            inserted.append(tid)
            return build_table(tables[tid], pool, uid[0])

        text = re.sub(r"<hp:t>#tbl:([^#<]+)#</hp:t>", repl, text)
        entries[name] = text.encode("utf-8")

    entries[header_name] = pool.flush().encode("utf-8")

    with tempfile.NamedTemporaryFile(suffix=".hwpx", delete=False) as tmp:
        tmp_path = tmp.name
    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, data)
    shutil.move(tmp_path, dst)
    print(f"표 삽입 완료: {dst} ({len(inserted)}개 — {', '.join(inserted)})")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2],
         sys.argv[3] if len(sys.argv) > 3 else sys.argv[1])
