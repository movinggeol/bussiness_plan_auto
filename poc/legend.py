"""설비 마스터로 범례 그림을 만든다(기본은 기획팀 범례 생성기와 같은 모양, 업체 양식에 맞춰 바꿀 수 있다).

색 규칙(사용자 결정): 빨간색 금지. 신규 도입 장비 번호 원은 보라·주황·노랑 계열 모두 선택 가능(미지정 시 보라),
기존 장비는 파랑 계열.
수량 표기: 신규 2·기존 1 -> '2(1)'(띄어쓰기 설정 시 '2 (1)'), 기존만 -> '(1)'. 기존만 있는 설비는 기본 순서에서 아래쪽에 둔다.
번호 순서(numbering), 범례 포함(in_legend), 모양(legend: 단 수, 머리줄 색, 번호 원 색, 띄어쓰기)은 마스터에 둔다.
설계는 docs/hw_diagram_legend_plan.md 4장.
"""
from __future__ import annotations

import re
import unicodedata

from PIL import Image, ImageDraw, ImageFont

from equipment import Project, project_colors

FONT_B = "C:/Windows/Fonts/malgunbd.ttf"
ROW_FILLS = ("#D9D9D9", "#EDEDED")


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _ink_on(hex_color: str) -> str:
    """배경색 위 글자색: 밝은 색(노랑 등)이면 검정, 어두우면 흰색."""
    r, g, b = _rgb(hex_color)
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 170 else "#FFFFFF"


def _center_text(draw, box, text, font, fill):
    x0, y0, x1, y1 = box
    l, t, r, b = draw.textbbox((0, 0), text, font=font)
    draw.text((x0 + (x1 - x0 - (r - l)) / 2 - l, y0 + (y1 - y0 - (b - t)) / 2 - t), text, font=font, fill=fill)


LEGEND_DEFAULTS = {
    "columns": 1,              # 표의 단 수: 1 또는 2(2단이면 설비를 반씩 나눠 왼쪽·오른쪽 표에 넣는다)
    "header": "#2F1670",       # 머리줄(NO. | 구분 | 수량 | 이미지) 바탕색
    "badge": "kind",           # 번호 원의 색: kind(신규·기존 장비 색) | single(badge_color 한 가지)
    "badge_color": "#5B9BD5",  # badge 가 single 일 때의 번호 원 색
    "qty_space": False,        # 수량 표기에 띄어쓰기: 2(1) | 2 (1)
}


def default_in_legend(e) -> bool:
    """범례에 넣는 기본값: H/W 설비는 넣고 N/W 구축비 항목(VPN 라우터 등)은 넣지 않는다."""
    return e.cost_type == "HW"


def in_legend(e) -> bool:
    return default_in_legend(e) if e.in_legend is None else bool(e.in_legend)


def normalize_legend_style(raw: dict | None) -> dict:
    """범례 모양 입력을 확인해 기본값과 다른 값만 돌려준다. 잘못된 값이나 빨간색은 ValueError."""
    from equipment import color_hex
    raw = raw or {}
    if not isinstance(raw, dict):
        raise ValueError("범례 모양 값이 올바르지 않습니다.")
    out = {}
    for key, default in LEGEND_DEFAULTS.items():
        v = raw.get(key, default)
        if key == "columns":
            if v not in (1, 2):
                raise ValueError("범례 표는 1단 또는 2단이어야 합니다.")
        elif key == "badge":
            if v not in ("kind", "single"):
                raise ValueError("번호 원 색은 kind 또는 single 이어야 합니다.")
        elif key in ("header", "badge_color"):
            v = color_hex(str(v), default)        # #RRGGBB 형식 확인, 빨간색 거부
        elif key == "qty_space":
            v = bool(v)
        if v != default:
            out[key] = v
    return out


def legend_style(prj: Project) -> dict:
    """마스터의 범례 모양(기본값을 채운 것). 저장된 값이 잘못됐으면 그 값은 기본값을 쓴다."""
    out = dict(LEGEND_DEFAULTS)
    for key, value in (prj.legend or {}).items():
        try:
            out.update(normalize_legend_style({key: value}))
        except ValueError:
            pass
    return out


def legend_items(prj: Project) -> list:
    """범례에 넣는 설비와 그 순서. 번호는 이 순서(1부터)이고 업체 안에서 통일된다(2.3 숫자원, 설치 장비 목록, 범례).

    - 넣는 설비: 범례 포함(in_legend, 기본은 H/W 설비)이고 수량(신규 또는 기존)이 있는 설비.
    - 순서: 마스터의 numbering(범례 창이나 설비 목록의 번호에서 정한 순서)에 있는 설비가 먼저 그 순서로, 나머지는
      마스터 순서로 뒤에 붙는다. 신규·기존으로 나누어 줄 세우지 않는다(2026-11-20 사용자 결정).
    """
    cand = [e for e in prj.equipment if in_legend(e) and (e.new_total or e.existing_total)]
    order = {eid: k for k, eid in enumerate(prj.numbering or [])}
    return sorted((e for e in cand if e.id in order), key=lambda e: order[e.id]) + [e for e in cand if e.id not in order]


def render_legend(prj: Project, out_path: str, new_color: str | None = None,
                  header_color: str | None = None, size: tuple[int, int] = (750, 646)) -> list[str]:
    """범례 PNG(흰 배경)를 만든다. 표에 넣은 설비명 순서를 돌려준다. 모양은 마스터의 범례 설정(legend_style)을 따른다."""
    new_hex, old_hex = project_colors(prj, new_color)
    style = legend_style(prj)
    header_color = header_color or style["header"]
    items = legend_items(prj)
    W, H = size
    ncol = style["columns"]
    per = -(-len(items) // ncol) if items else 0
    title_h, header_h = int(H * 0.14), int(H * 0.085)
    row_h = (H - title_h - header_h) / max(per, 1)
    gap = int(W * 0.03) if ncol == 2 else 0
    part_w = (W - gap * (ncol - 1)) / ncol
    rel = [0, 0.12, 0.50, 0.65, 1.0] if ncol == 1 else [0, 0.15, 0.55, 0.70, 1.0]   # NO. | 구분 | 수량 | 이미지

    # 투명 배경은 한글 출력에서 글자 가장자리가 거칠어지므로 흰 배경으로 그린다(문서 바탕이 흰색).
    im = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    f_title = ImageFont.truetype(FONT_B, int(title_h * 0.62))
    f_head = ImageFont.truetype(FONT_B, int(header_h * (0.42 if ncol == 1 else 0.36)))
    # 글자·번호 원의 상한은 그림 너비에 비례한다(기준 너비 750). 고정값이면 문서의 범례 그림이 클 때(토백이젓갈 1482, 서광테크 3850 화소)
    # 글자가 그림에 비해 아주 작게 그려져 읽을 수 없다(2026-11-24 한글 PDF 확인)
    scale = W / 750
    f_cell = ImageFont.truetype(FONT_B, max(12, int(min(row_h * 0.26, (24 if ncol == 1 else 18) * scale))))
    f_mark = ImageFont.truetype(FONT_B, int(title_h * 0.20))

    d.text((4, title_h * 0.12), "범례", font=f_title, fill="#404040")
    # 오른쪽 위 표시: ● 신규도입장비  ● 기존 장비
    r = int(title_h * 0.11)
    label_new, label_old = "신규도입장비", "기존 장비"
    w_new = d.textlength(label_new, font=f_mark)
    w_old = d.textlength(label_old, font=f_mark)
    box_w = int(w_new + w_old + 6 * r + 40)
    bx0, by0, by1 = W - box_w - 4, int(title_h * 0.30), int(title_h * 0.72)
    d.rectangle([bx0, by0, W - 4, by1], fill="#FFFFFF", outline="#7F7F7F", width=2)
    cy = (by0 + by1) / 2
    x = bx0 + 10
    for color, label, wl in ((new_hex, label_new, w_new), (old_hex, label_old, w_old)):
        d.ellipse([x, cy - r, x + 2 * r, cy + r], fill=color)
        x += 2 * r + 6
        _center_text(d, (x, by0, x + wl, by1), label, f_mark, "#000000")
        x += wl + 16

    for part in range(ncol):
        x0 = part * (part_w + gap)
        cols = [x0 + part_w * f for f in rel]
        y = title_h
        d.rectangle([x0, y, x0 + part_w, y + header_h], fill=header_color)
        for i, head in enumerate(("NO.", "구분", "수량", "이미지")):
            _center_text(d, (cols[i], y, cols[i + 1], y + header_h), head, f_head, _ink_on(header_color))
        y += header_h
        for n, e in list(enumerate(items, start=1))[part * per:(part + 1) * per]:
            y0, y1 = int(y), int(y + row_h)
            d.rectangle([x0, y0, x0 + part_w, y1], fill=ROW_FILLS[(n - 1 - part * per) % 2])
            d.line([x0, y1, x0 + part_w, y1], fill="#FFFFFF", width=2)
            badge = style["badge_color"] if style["badge"] == "single" else (new_hex if e.new_total else old_hex)
            rad = min(row_h * 0.22, 20 * scale)
            bcx, cyy = (cols[0] + cols[1]) / 2, (y0 + y1) / 2
            d.ellipse([bcx - rad, cyy - rad, bcx + rad, cyy + rad], fill=badge)
            _center_text(d, (bcx - rad, cyy - rad, bcx + rad, cyy + rad), str(n),
                         ImageFont.truetype(FONT_B, int(rad * 1.1)), _ink_on(badge))
            # 긴 설비명은 칸 너비에 들어갈 때까지 글자를 줄인다(2단 범례에서 "스마트 대용량 충진기"가 번호 원과 겹쳤다, 2026-11-24)
            f_name, size = f_cell, f_cell.size
            while d.textlength(e.name, font=f_name) > (cols[2] - cols[1]) * 0.96 and size > 8:
                size -= 1
                f_name = ImageFont.truetype(FONT_B, size)
            _center_text(d, (cols[1], y0, cols[2], y1), e.name, f_name, "#000000")
            _center_text(d, (cols[2], y0, cols[3], y1), e.qty_label(style["qty_space"]), f_cell, "#000000")
            if e.image:
                try:
                    with Image.open(prj.image_path(e)) as src:
                        pic = src.convert("RGBA")
                    pad = row_h * 0.10
                    bw, bh = cols[4] - cols[3] - 2 * pad, row_h - 2 * pad
                    k = min(bw / pic.width, bh / pic.height)
                    pic = pic.resize((max(1, int(pic.width * k)), max(1, int(pic.height * k))), Image.LANCZOS)
                    im.alpha_composite(pic, (int(cols[3] + (cols[4] - cols[3] - pic.width) / 2),
                                             int(y0 + (row_h - pic.height) / 2)))
                except OSError:
                    _center_text(d, (cols[3], y0, cols[4], y1), "(그림 없음)", f_cell, "#7F7F7F")
            y += row_h
    im.save(out_path)
    return [e.name for e in items]


def detect_legend_style(png: bytes) -> dict:
    """문서의 범례 그림에서 머리줄 색과 단 수를 짐작한다(업체 양식을 따르기 위한 제안값). 찾지 못한 값은 넣지 않는다.

    머리줄: 그림 위쪽 60% 안에서, 한 가지 진한 색이 가로로 가장 넓게 칠해진 줄. 단 수: 그 줄에서 그 색이 끊긴 덩어리 수.
    """
    import io
    from equipment import is_red

    with Image.open(io.BytesIO(png)) as src:
        im = src.convert("RGB")
    k = 400 / im.width if im.width > 400 else 1
    im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))))
    w, h = im.size
    px = im.load()
    best = None
    for y in range(int(h * 0.05), int(h * 0.6)):
        counts: dict = {}
        for x in range(w):
            c = px[x, y]
            if max(c) - min(c) < 40 and max(c) > 150:          # 흰색·옅은 회색(바탕, 줄 색)은 건너뛴다
                continue
            q = tuple(v // 8 * 8 for v in c)
            counts[q] = counts.get(q, 0) + 1
        if counts:
            q, n = max(counts.items(), key=lambda kv: kv[1])
            if n > w * 0.4 and (best is None or n > best[2]):
                best = (y, q, n)
    if best is None:
        return {}
    y, q, _ = best
    runs, inside = 0, False
    for x in range(w):
        hit = all(abs(a - b) <= 12 for a, b in zip(px[x, y], q))
        if hit and not inside:
            runs += 1
        inside = hit
    color = "#%02X%02X%02X" % tuple(min(255, v + 4) for v in q)
    out = {"columns": 2 if runs >= 2 else 1}
    if not is_red(color):
        out["header"] = color
    return out


LEGEND_TAG = "bpa:legend"      # 그림 설명문 첫 줄에 남기는 표시(bpa = business plan auto)


def find_legend_picture(doc, heading: str | None = None, index: int = 1):
    """범례 그림을 찾는다. 돌려주는 값: (hp:pic, id, BinData 경로, 찾은 방법).

    1) 표시: 설명문 첫 줄이 LEGEND_TAG 인 그림(이 도구가 한 번이라도 교체한 그림)
    2) 원본 이름: 설명문의 '원본 그림의 이름'에 '범례'가 든 그림(한글이 그림을 넣을 때 자동으로 적는다)
    3) 위치: heading 절 안의 index 번째(0부터) 그림. 절 밖(다음 번호 제목 뒤)의 그림은 고르지 않는다
       (공고 양식처럼 2.3 에 그림이 하나뿐이면 2.4 SW 구성도 그림을 범례로 잘못 잡았다).
    """
    hit = doc.find_picture(LEGEND_TAG)
    if hit:
        return (*hit, "표시")
    for pic, ref, href, comment in doc.pictures():
        # 맥에서 만든 파일 이름은 자모가 풀린 형태(NFD)로 들어오므로 합친 형태(NFC)로 바꿔 비교한다
        m = re.search(r"원본 그림의 이름\s*:\s*(.+)", unicodedata.normalize("NFC", comment))
        if m and "범례" in m.group(1):
            return pic, ref, href, "원본 이름"
    from form_config import heading as form_heading
    pics = doc.pictures_in_section(heading or form_heading(doc, "layout"))   # 기본: 양식 설정의 2.3 제목
    if len(pics) > index:
        return (*pics[index][:3], "위치")
    return None


def apply_legend(doc, prj: Project, color: str | None = None, found=None, grow: bool = False) -> str:
    """문서의 범례 그림을 마스터로 다시 그려 교체하고 표시를 남긴다.

    원래 그림의 픽셀 크기를 유지해 문서 안 표시 비율을 지킨다. 찾지 못하면 ValueError.
    found: 미리 찾아 둔 그림(find_legend_picture 의 값, 문서 반영 계획에서 정한 자리). 없으면 여기서 찾는다.
    """
    import io
    import tempfile
    from pathlib import Path

    from hwpx_doc import set_picture_tag

    found = found or find_legend_picture(doc)
    if found is None:
        raise ValueError("범례 그림을 찾지 못했습니다")
    pic, ref, href, how = found
    with Image.open(io.BytesIO(doc.data[href])) as im:
        size = im.size
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "legend.png"
        render_legend(prj, str(png), new_color=color, size=size)
        doc.replace_bin(href, png.read_bytes())
    set_picture_tag(pic, LEGEND_TAG, "설비 마스터로 자동 생성한 범례 그림입니다. 이 줄을 지우지 마십시오.")
    if grow:                                    # 양식 초안: 그림 틀을 본문 너비로 키운다(HwpxDoc.grow_picture)
        doc.grow_picture(pic, size)
    return f"{ref} {href} {size[0]}x{size[1]}, 찾은 방법: {how}"
