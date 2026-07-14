#!/usr/bin/env python3
"""pdf-to-hwp helper: HWPX에 이미지 실제 임베드.

rhwp build-from-ingest(v0.7.18, 이슈 #182)는 image 블록을 `[이미지: <ref>]`
플레이스홀더 텍스트로만 출력하고 BinData를 넣지 않는다. 이 스크립트는:
1. section*.xml에서 `[이미지: <ref>]` 텍스트 런을 찾아 인라인 <hp:pic>으로 치환
2. media 디렉토리의 PNG를 BinData/imageN.png로 zip에 추가
3. Contents/content.hpf manifest에 opf:item 등록

크기는 ingest.json의 media[].target_w_mm(기본 100mm)를 폭으로 쓰고,
PNG 실제 픽셀 비율로 높이를 계산한다.

사용법: embed_images.py <in.hwpx> <ingest.json> <media_dir> [out.hwpx]
"""
import json
import re
import shutil
import struct
import sys
import tempfile
import zipfile

# Windows 콘솔/파이프의 cp949 기본 인코딩으로 한글 출력이 깨지는 것 방지
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HWPUNIT_PER_MM = 7200 / 25.4        # 283.46...
HWPUNIT_PER_PX = 7200 / 96          # 75 (96dpi 기준 이미지 논리 크기)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"PNG 아님: {path}")
    w, h = struct.unpack(">II", head[16:24])
    return w, h


def pic_xml(item_id, w_hwp, h_hwp, dim_w, dim_h, uid):
    return (
        f'<hp:pic id="{2000000000 + uid}" zOrder="{uid}" numberingType="PICTURE" '
        f'textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" '
        f'href="" groupLevel="0" instid="{900000000 + uid}" reverse="0">'
        f'<hp:offset x="0" y="0"/>'
        f'<hp:orgSz width="{w_hwp}" height="{h_hwp}"/>'
        f'<hp:curSz width="{w_hwp}" height="{h_hwp}"/>'
        f'<hp:flip horizontal="0" vertical="0"/>'
        f'<hp:rotationInfo angle="0" centerX="{w_hwp // 2}" centerY="{h_hwp // 2}" rotateimage="1"/>'
        f'<hp:renderingInfo>'
        f'<hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        f'<hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        f'<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        f'</hp:renderingInfo>'
        f'<hc:img binaryItemIDRef="{item_id}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/>'
        f'<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{w_hwp}" y="0"/>'
        f'<hc:pt2 x="{w_hwp}" y="{h_hwp}"/><hc:pt3 x="0" y="{h_hwp}"/></hp:imgRect>'
        f'<hp:imgClip left="0" right="{dim_w}" top="0" bottom="{dim_h}"/>'
        f'<hp:inMargin left="0" right="0" top="0" bottom="0"/>'
        f'<hp:imgDim dimwidth="{dim_w}" dimheight="{dim_h}"/>'
        f'<hp:effects/>'
        f'<hp:sz width="{w_hwp}" widthRelTo="ABSOLUTE" height="{h_hwp}" heightRelTo="ABSOLUTE" protect="0"/>'
        f'<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
        f'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" '
        f'horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
        f'<hp:outMargin left="0" right="0" top="0" bottom="0"/>'
        f'<hp:shapeComment></hp:shapeComment>'
        f'</hp:pic>'
    )


def main(src, ingest_path, media_dir, dst):
    ingest = json.load(open(ingest_path, encoding="utf-8"))
    media_specs = {}
    for q in ingest.get("questions", []):
        for m in q.get("media", []):
            media_specs[m["id"]] = m

    with tempfile.NamedTemporaryFile(suffix=".hwpx", delete=False) as tmp:
        tmp_path = tmp.name

    embeds = []          # (item_id, zip_name, file_path)
    uid_counter = [0]

    def replace_placeholder(match, text):
        ref = match.group(1)
        path = f"{media_dir}/{ref}"
        try:
            px_w, px_h = png_size(path)
        except (OSError, ValueError) as e:
            print(f"경고: {ref} 임베드 실패({e}) — 플레이스홀더 유지")
            return match.group(0)
        uid_counter[0] += 1
        uid = uid_counter[0]
        item_id = f"image{uid}"
        spec = media_specs.get(ref, {})
        w_mm = spec.get("target_w_mm", 100)
        w_hwp = round(w_mm * HWPUNIT_PER_MM)
        h_hwp = round(w_hwp * px_h / px_w)
        dim_w, dim_h = round(px_w * HWPUNIT_PER_PX), round(px_h * HWPUNIT_PER_PX)
        embeds.append((item_id, f"BinData/{item_id}.png", path))
        return pic_xml(item_id, w_hwp, h_hwp, dim_w, dim_h, uid)

    with zipfile.ZipFile(src) as zin:
        entries = {i.filename: zin.read(i.filename) for i in zin.infolist()}

    for name in list(entries):
        if re.search(r"section\d+\.xml$", name):
            text = entries[name].decode("utf-8")
            # <hp:t>[이미지: ref]</hp:t> 런 텍스트를 인라인 pic으로 치환
            text = re.sub(
                r"<hp:t>\[이미지: ([^\]]+)\]</hp:t>",
                lambda m: replace_placeholder(m, text),
                text,
            )
            entries[name] = text.encode("utf-8")

    if embeds:
        hpf = entries["Contents/content.hpf"].decode("utf-8")
        items = "".join(
            f'<opf:item id="{iid}" href="{zname}" media-type="image/png" isEmbeded="1"/>'
            for iid, zname, _ in embeds
        )
        if "</opf:manifest>" in hpf:
            hpf = hpf.replace("</opf:manifest>", items + "</opf:manifest>")
        entries["Contents/content.hpf"] = hpf.encode("utf-8")

    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, data)
        for _, zname, path in embeds:
            zout.write(path, zname)

    shutil.move(tmp_path, dst)
    print(f"이미지 임베드 완료: {dst} ({len(embeds)}개 — "
          + ", ".join(i for i, _, _ in embeds) + ")" if embeds
          else f"임베드할 이미지 없음: {dst}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2], sys.argv[3],
         sys.argv[4] if len(sys.argv) > 4 else sys.argv[1])
