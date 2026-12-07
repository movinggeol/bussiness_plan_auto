"""설비 마스터로 범례 그림을 만든다(기본은 기획팀 범례 생성기와 같은 모양, 업체 양식에 맞춰 바꿀 수 있다).

색 규칙(사용자 결정): 빨간색 금지. 신규 도입 장비 번호 원은 보라·주황·노랑 계열 모두 선택 가능(미지정 시 보라),
기존 장비는 파랑 계열.
수량 표기: 신규 2·기존 1 -> '2(1)'(띄어쓰기 설정 시 '2 (1)'), 기존만 -> '(1)'. 기존만 있는 설비는 기본 순서에서 아래쪽에 둔다.
번호 순서(numbering), 범례 포함(in_legend), 모양(legend: 단 수, 머리줄 색, 번호 원 색, 띄어쓰기)은 마스터에 둔다.
설계는 docs/hw_diagram_legend_plan.md 4장.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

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
    "kind_mark": True,         # 오른쪽 위 신규·기존 표시(● 신규도입장비 ● 기존 장비)를 넣는다(2026-12-04 사용자 요청: 넣을지 고른다)
    # 문서 범례에서 가져온 표의 자리와 비율(1단만, detect_legend_style). 없으면 기본 배치.
    # {"box": [왼, 위, 오른, 아래](그림 대비 비율), "header_h": 머리줄 높이 비율, "cols": [열 경계 3개](표 너비 대비),
    #  "rows": [줄 바탕색 1~2개(번갈아)], "line": 열 구분선 색}
    "frame": None,
}


def _frame(v) -> dict | None:
    """frame 값을 확인한다(잘못되면 ValueError). 색은 #RRGGBB(사용자가 고른 빨간색도 받는다, 2026-12-02)."""
    from equipment import color_hex
    if v is None:
        return None
    bad = ValueError("범례 표의 자리 값이 올바르지 않습니다.")
    if not isinstance(v, dict):
        raise bad
    box, head = v.get("box"), v.get("header_h")
    nums = lambda xs: all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in xs)     # noqa: E731
    if not (isinstance(box, list) and len(box) == 4 and nums(box) and box[0] < box[2] and box[1] < box[3]
            and isinstance(head, (int, float)) and 0 < head < box[3] - box[1]):
        raise bad
    out = {"box": [float(x) for x in box], "header_h": float(head)}
    cols = v.get("cols")
    if cols is not None:
        if not (isinstance(cols, list) and len(cols) == 3 and nums(cols) and 0 < cols[0] < cols[1] < cols[2] < 1):
            raise bad
        out["cols"] = [float(x) for x in cols]
    rows = v.get("rows")
    if rows is not None:
        if not (isinstance(rows, list) and 1 <= len(rows) <= 2):
            raise bad
        out["rows"] = [color_hex(str(c), "#D9D9D9") for c in rows]
    if v.get("line") is not None:
        out["line"] = color_hex(str(v["line"]), "#FFFFFF")
    return out


def default_in_legend(e) -> bool:
    """범례에 넣는 기본값: H/W 설비는 넣고 N/W 구축비 항목(VPN 라우터 등)은 넣지 않는다."""
    return e.cost_type == "HW"


def in_legend(e) -> bool:
    return default_in_legend(e) if e.in_legend is None else bool(e.in_legend)


def normalize_legend_style(raw: dict | None) -> dict:
    """범례 모양 입력을 확인해 기본값과 다른 값만 돌려준다. 잘못된 값은 ValueError(사용자가 고른 빨간색은 받는다, 2026-12-02)."""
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
            v = color_hex(str(v), default)        # #RRGGBB 형식 확인
        elif key in ("qty_space", "kind_mark"):
            v = bool(v)
        elif key == "frame":
            v = _frame(v)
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


LEGEND_TITLE = "[범례]"       # 범례 그림 왼쪽 위 제목(2026-12-04 사용자 요청, 전에는 "범례")
TITLE_RATE = 0.052            # 제목 글자 크기 / 그림 너비(기획팀 문서의 범례: 너비 175 에 글자 높이 9)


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
    ox, tw, bottom = 0, W, H                       # 표의 왼쪽, 너비, 아래(기본은 그림 전체)
    rel = [0, 0.12, 0.50, 0.65, 1.0] if ncol == 1 else [0, 0.15, 0.55, 0.70, 1.0]   # NO. | 구분 | 수량 | 이미지
    fills = ROW_FILLS
    fr = style.get("frame") if ncol == 1 else None
    if fr:                                         # 문서 범례의 표 자리·비율·줄 색(2026-11-24 사용자 요청: 모양은 그대로, 내용만 내 설비)
        ox, tw, bottom = fr["box"][0] * W, (fr["box"][2] - fr["box"][0]) * W, fr["box"][3] * H
        title_h, header_h = int(fr["box"][1] * H), int(fr["header_h"] * H)
        rel = [0, *fr["cols"], 1.0] if fr.get("cols") else rel
        fills = fr.get("rows") or ROW_FILLS
    row_h = (bottom - title_h - header_h) / max(per, 1)
    gap = int(tw * 0.03) if ncol == 2 else 0
    part_w = (tw - gap * (ncol - 1)) / ncol

    # 투명 배경은 한글 출력에서 글자 가장자리가 거칠어지므로 흰 배경으로 그린다(문서 바탕이 흰색).
    im = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    # 제목은 "[범례]"를 그림 너비의 5% 남짓 글자로(2026-12-04 사용자 요청: 기획팀 문서의 범례처럼. 전에는 "범례"를 제목 칸 높이의 62%로
    # 크게 써서 문서 쪽에서 절 제목의 두 배 넘게 보였다)
    f_title = ImageFont.truetype(FONT_B, max(12, int(min(W * TITLE_RATE, title_h * 0.62))))
    f_head = ImageFont.truetype(FONT_B, int(header_h * (0.42 if ncol == 1 else 0.36)))
    # 글자·번호 원의 상한은 그림 너비에 비례한다(기준 너비 750). 고정값이면 문서의 범례 그림이 클 때(토백이젓갈 1482, 서광테크 3850 화소)
    # 글자가 그림에 비해 아주 작게 그려져 읽을 수 없다(2026-11-24 한글 PDF 확인)
    scale = W / 750
    f_cell = ImageFont.truetype(FONT_B, max(12, int(min(row_h * 0.26, (24 if ncol == 1 else 18) * scale))))
    f_mark = ImageFont.truetype(FONT_B, int(title_h * 0.20))

    # 오른쪽 위 표시: ● 신규도입장비  ● 기존 장비. 제목은 이 상자와 같은 높이의 가운데에 둔다
    r = int(title_h * 0.11)
    label_new, label_old = "신규도입장비", "기존 장비"
    w_new = d.textlength(label_new, font=f_mark)
    w_old = d.textlength(label_old, font=f_mark)
    box_w = int(w_new + w_old + 6 * r + 40)
    right = ox + tw if fr else W - 4                # 표시 상자는 표의 오른쪽 끝에 맞춘다
    bx0, by0, by1 = right - box_w, int(title_h * 0.30), int(title_h * 0.72)
    cy = (by0 + by1) / 2
    d.text((ox + 4 if fr else 4, cy), LEGEND_TITLE, font=f_title, fill="#202020" if fr else "#404040", anchor="lm")
    if style["kind_mark"]:                         # 신규·기존 표시를 빼면 제목만 둔다
        d.rectangle([bx0, by0, right, by1], fill="#FFFFFF", outline="#7F7F7F", width=2)
        x = bx0 + 10
        for color, label, wl in ((new_hex, label_new, w_new), (old_hex, label_old, w_old)):
            d.ellipse([x, cy - r, x + 2 * r, cy + r], fill=color)
            x += 2 * r + 6
            _center_text(d, (x, by0, x + wl, by1), label, f_mark, "#000000")
            x += wl + 16

    for part in range(ncol):
        x0 = ox + part * (part_w + gap)
        cols = [x0 + part_w * f for f in rel]
        y = title_h
        d.rectangle([x0, y, x0 + part_w, y + header_h], fill=header_color)
        for i, head in enumerate(("NO.", "구분", "수량", "이미지")):
            _center_text(d, (cols[i], y, cols[i + 1], y + header_h), head, f_head, _ink_on(header_color))
        y += header_h
        for n, e in list(enumerate(items, start=1))[part * per:(part + 1) * per]:
            y0, y1 = int(y), int(y + row_h)
            d.rectangle([x0, y0, x0 + part_w, y1], fill=fills[(n - 1 - part * per) % len(fills)])
            d.line([x0, y1, x0 + part_w, y1], fill="#FFFFFF", width=2)
            if fr and fr.get("line"):                  # 문서 범례의 열 구분선
                for cx in cols[1:4]:
                    d.line([cx, y0, cx, y1], fill=fr["line"], width=max(1, round(W / 750)))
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
        rgba = src.convert("RGBA")
    # 투명 바탕은 흰 바탕에 얹어 읽는다. 그냥 RGB 로 바꾸면 투명한 곳이 검정이 되어, 바탕 전체를 머리줄로 읽었다(풀잎라인 v5.0 범례
    # 머리줄 초록을 #040404 로 읽음, 2026-11-24)
    im = Image.new("RGB", rgba.size, "#FFFFFF")
    im.paste(rgba, mask=rgba.getchannel("A"))
    frame_src = im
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
    # 머리줄 칸 사이의 가는 흰 선(열 구분선)과 글자는 끊김으로 세지 않는다. 2단 표 사이처럼 그림 너비의 2% 넘게 비어야 다른 표로 본다
    runs, last = 0, None
    for x in range(w):
        if all(abs(a - b) <= 12 for a, b in zip(px[x, y], q)):
            if last is None or x - last > w * 0.02:
                runs += 1
            last = x
    color = "#%02X%02X%02X" % tuple(min(255, v + 4) for v in q)
    out = {"columns": 2 if runs >= 2 else 1}
    if not is_red(color):
        out["header"] = color
        if out["columns"] == 1:
            fr = _detect_frame(frame_src, q)
            if fr:
                out["frame"] = fr
                # 머리줄 색은 줄이지 않은 그림에서 다시 읽는다(줄인 그림은 흰 글자와 섞여 옅어진다: #3D7A3D 를 #4C844C 로 읽음)
                fw, fh = frame_src.size
                yy = int((fr["box"][1] + fr["header_h"] / 2) * fh)
                seen: dict = {}
                for x in range(int(fr["box"][0] * fw), int(fr["box"][2] * fw)):
                    c = frame_src.getpixel((x, yy))
                    if all(abs(a - b) <= 24 for a, b in zip(c, q)):
                        seen[c] = seen.get(c, 0) + 1
                if seen:
                    exact = "#%02X%02X%02X" % max(seen.items(), key=lambda kv: kv[1])[0]
                    if not is_red(exact):
                        out["header"] = exact
    return out


def _detect_frame(im, q) -> dict | None:
    """1단 범례 그림에서 표의 자리(머리줄 위·아래, 좌우, 표 아래), 열 경계, 줄 바탕색, 열 구분선 색을 읽는다(_frame 형식).
    q: 머리줄 색(8 단위로 묶은 값). 읽지 못하면 None."""
    k = 800 / im.width if im.width > 800 else 1
    im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))))
    w, h = im.size
    px = im.load()
    near = lambda c, r, tol: all(abs(a - b) <= tol for a, b in zip(c, r))        # noqa: E731
    hit = [sum(near(px[x, y], q, 16) for x in range(w)) for y in range(h)]
    ys = [y for y in range(h) if hit[y] > w * 0.4]
    if not ys:
        return None
    top = bot = ys[0]
    while bot + 1 < h and hit[bot + 1] > w * 0.4:
        bot += 1
    xs = [x for x in range(w) if near(px[x, (top + bot) // 2], q, 16)]
    x0, x1 = xs[0], xs[-1]
    # 줄 바탕: 번호 칸 왼쪽 끝(번호 원 밖)을 위에서 아래로 훑어 옅은 회색을 차례로 모은다. 흰 줄(줄 사이)은 건너뛴다
    sx = min(x1, x0 + max(2, (x1 - x0) // 100))
    fills, bottom = [], bot
    for y in range(bot + 1, h):
        c = px[sx, y]
        if max(c) - min(c) < 24 and 150 <= max(c) < 250:
            bottom = y
            qc = tuple(v // 4 * 4 for v in c)
            if not any(near(f, qc, 6) for f in fills):
                fills.append(qc)
        elif bottom > bot and y - bottom > max(3, h * 0.02):
            break
    if bottom - bot < h * 0.1 or not fills:
        return None
    # 열 경계: 데이터 줄 전체에서 줄 바탕색이 아닌 화소가 끊기지 않고 이어지는 세로줄(글자·그림은 일부 줄에만 있다)
    span = range(bot + 1, bottom + 1)
    cand = []
    for x in range(x0 + int((x1 - x0) * 0.02), x1 - int((x1 - x0) * 0.02)):
        other = sum(not any(near(px[x, y], f, 10) for f in fills) for y in span)
        if other > len(span) * 0.85:
            cand.append(x)
    groups = []
    for x in cand:
        if groups and x - groups[-1][-1] <= 2:
            groups[-1].append(x)
        else:
            groups.append([x])
    out = {"box": [round(x0 / w, 4), round(top / h, 4), round((x1 + 1) / w, 4), round((bottom + 1) / h, 4)],
           "header_h": round((bot - top + 1) / h, 4),
           "rows": ["#%02X%02X%02X" % f for f in fills[:2]]}
    if len(groups) == 3:
        mids = [(g[0] + g[-1]) / 2 for g in groups]
        out["cols"] = [round((m - x0) / (x1 + 1 - x0), 4) for m in mids]
        c = px[int(mids[0]), (bot + bottom) // 2]
        out["line"] = "#%02X%02X%02X" % c
    return out


LEGEND_TAG = "bpa:legend"      # 그림 설명문 첫 줄에 남기는 표시(bpa = business plan auto)
# 양식 초안에서 범례 그림의 너비(본문 너비에 대한 비율). 사용자가 보여 준 제출본(설비 5개 범례)의 비율이다. 전에는 본문 너비로
# 키워, 설비가 적으면 범례가 한 쪽의 절반 가까이를 차지했다(2026-11-26 사용자 요청)
LEGEND_WIDTH_RATIO = 0.47
LEGEND_PX_WIDTH = 900          # 초안 범례 그림의 화소 너비


def natural_size(prj: Project, width: int = LEGEND_PX_WIDTH) -> tuple[int, int]:
    """설비 줄 수에 맞춘 범례 그림 크기(화소). 기본 크기(750x646, 설비 5줄)의 제목·머리글 높이와 줄 높이 비율을 따른다.
    그림 크기를 정해 두면 render_legend 가 줄 높이를 늘려 채우므로, 설비가 한두 개인 범례의 줄이 아주 높게 그려졌다."""
    items = legend_items(prj)
    per = -(-len(items) // legend_style(prj)["columns"]) if items else 1
    return width, int(width * (0.194 + 0.133 * max(per, 1)))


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


# ---- 사업계획서 버전의 범례 그림과 짐작한 모양(범례 창의 '문서의 범례')
# 2026-12-04 사용자 요청: 범례 창을 열 때마다 문서를 열어 그림을 찾고 모양을 짐작해 오래 걸렸다(풀잎라인 50MB 문서에서 2초 남짓, 그림을
# 받을 때 문서를 다시 열어 0.4초). 버전을 등록할 때(.hwp 는 한글 변환을 마친 뒤) 한 번 찾아 plans/<id>.legend.json 과 그림 사본
# plans/<id>.legend.<확장자> 로 저장해 두고, 범례 창은 읽기만 한다. 저장한 것이 없거나(그 전에 등록한 버전) 문서 파일이 바뀌었으면
# (이름·크기·수정 시각) 처음 열 때 한 번 만들어 저장한다.
def _plan_legend_meta(pdir, pid: str) -> Path:
    return Path(pdir) / "plans" / f"{pid}.legend.json"


def cached_plan_legend(pdir, pid: str) -> dict | None:
    """저장해 둔 범례 정보(문서 파일과 맞는 것만). 없거나 맞지 않으면 None."""
    from workspace import plan_hwpx
    src, meta = plan_hwpx(pdir, pid), _plan_legend_meta(pdir, pid)
    if src is None or not meta.is_file():
        return None
    try:
        info = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    st = src.stat()
    if (info.get("file"), info.get("size"), info.get("mtime")) != (src.name, st.st_size, st.st_mtime_ns):
        return None
    if info.get("ok") and not (meta.parent / str(info.get("image") or "")).is_file():
        return None
    return info


def store_plan_legend(pdir, pid: str) -> dict:
    """사업계획서 버전에서 범례 그림을 찾아 모양을 짐작하고 저장한다. 돌려주는 값: {"ok", "href", "how", "style"} 또는 {"ok": False, "errors"}."""
    from equipment import atomic_write
    from form_config import open_doc
    from workspace import plan_hwpx
    src = plan_hwpx(pdir, pid)
    if src is None:
        return {"ok": False, "errors": ["한글 변환을 마친 사업계획서 버전을 선택하십시오."]}
    st = src.stat()
    doc = open_doc(src, pdir)
    found = find_legend_picture(doc)
    info = {"file": src.name, "size": st.st_size, "mtime": st.st_mtime_ns}
    meta = _plan_legend_meta(pdir, pid)
    meta.parent.mkdir(exist_ok=True)        # plans.json 없이 폴더 바로 아래 .hwpx 를 쓰는 고객사는 plans 폴더가 없다
    if found is None:
        info.update(ok=False, errors=["이 문서에서 범례 그림을 찾지 못했습니다."])
    else:
        href, how = found[2], found[3]
        data = doc.data[href]
        image = f"{pid}.legend{Path(href).suffix.lower() or '.png'}"
        tmp = meta.parent / (image + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, meta.parent / image)
        info.update(ok=True, href=href, how=how, style=detect_legend_style(data), image=image)
    atomic_write(meta, json.dumps(info, ensure_ascii=False))
    return info


def read_plan_legend(pdir, pid: str) -> dict:
    """범례 창이 쓰는 범례 정보: 저장해 둔 것, 없으면 만들어 저장한 것."""
    return cached_plan_legend(pdir, pid) or store_plan_legend(pdir, pid)


def plan_legend_image(pdir, pid: str, href: str) -> bytes | None:
    """저장해 둔 범례 그림 사본(href 가 그 범례 그림일 때만). 없으면 None(문서에서 꺼낸다)."""
    info = cached_plan_legend(pdir, pid)
    if not info or not info.get("ok") or info.get("href") != href:
        return None
    return (_plan_legend_meta(pdir, pid).parent / info["image"]).read_bytes()


def apply_legend(doc, prj: Project, color: str | None = None, found=None, grow: bool = False) -> str:
    """문서의 범례 그림을 마스터로 다시 그려 교체하고 표시를 남긴다.

    원래 그림의 픽셀 크기를 유지해 문서 안 표시 비율을 지킨다. 찾지 못하면 ValueError.
    grow(양식 초안): 설비 줄 수에 맞춘 크기(natural_size)로 그리고 틀을 본문 너비의 LEGEND_WIDTH_RATIO 로 둔다.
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
    if grow:                                    # 양식 초안: 자리 그림의 크기가 아니라 설비 줄 수에 맞춘 크기로 그린다
        size = natural_size(prj)
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "legend.png"
        render_legend(prj, str(png), new_color=color, size=size)
        doc.replace_bin(href, png.read_bytes())
    set_picture_tag(pic, LEGEND_TAG, "설비 마스터로 자동 생성한 범례 그림입니다. 이 줄을 지우지 마십시오.")
    if grow:                                    # 양식 초안: 그림 틀을 본문 너비의 LEGEND_WIDTH_RATIO 로(HwpxDoc.grow_picture, 가운데 정렬)
        doc.grow_picture(pic, size, width_ratio=LEGEND_WIDTH_RATIO)
    return f"{ref} {href} {size[0]}x{size[1]}, 찾은 방법: {how}"
