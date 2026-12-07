"""설비 도면을 PPT로 내보내기: 설치 위치도(도면마다 한 장), 범례, 2.1 HW 구성도를 개별 도형으로 만든다(2026-11-20 사용자 요청).

PowerPoint에서 번호 원, 카드, 지시선, 위치점, 제목, 색 설명, 설치 장비 목록, 구성도 상자·선·글자·사진을 하나씩 골라 고칠 수 있다.
위치·크기·색은 문서에 넣는 그림(layout.render_layout, legend.render_legend, hw_diagram.draw_hw)과 같은 식으로 계산한다.
도면 그림 자체는 맨 아래의 그림 한 장이다(도면 안의 선은 고칠 수 없다).

- 설치 위치도의 카드(번호+사진)는 카드 테두리·사진·번호 원을 한 묶음으로 둔다(함께 옮기고, 묶음 안에서 하나씩 고칠 수 있다).
- 꺾인 지시선은 PowerPoint의 '점 편집'으로 꺾이는 점을 옮길 수 있다.
- 색은 기준정보의 신규·기존 색이다(빨간색은 쓰지 않는다).
설계: docs/ppt_export.md
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from equipment import Project, project_colors
from legend import FONT_B, LEGEND_TITLE, ROW_FILLS, TITLE_RATE, _ink_on, legend_items, legend_style
from pptx_writer import Deck, Slide

FONT_R = "C:/Windows/Fonts/malgun.ttf"
NL = chr(10)                 # 여러 줄 글자 상자의 줄바꿈
_PROBE = ImageDraw.Draw(Image.new("RGB", (1, 1)))


def _tw(text: str, size: float, bold: bool = True) -> float:
    """글자 너비(단위). 문서 그림과 같은 글꼴로 잰다."""
    return _PROBE.textlength(text, font=ImageFont.truetype(FONT_B if bold else FONT_R, max(1, int(size))))


# ---------- 설치 위치도 ----------
def _element(s: Slide, prj: Project, el: dict, x: float, y: float, new_hex: str, old_hex: str, style: str, tag=None) -> None:
    """꾸밈 요소(layout.draw_element 와 같은 모양). tag: 다시 읽을 표시(docs/ppt_roundtrip.md 3장)."""
    from layout import KEY_LABELS, LIST_TITLE
    size = float(el.get("size") or 12)
    kind = el.get("type")
    if kind == "text":
        text = el.get("text") or " "
        pad, line = size * 0.2, size * 1.4
        s.text(x, y, _tw(text, size) + 2 * pad, line + 2 * pad, text, size=size, bold=True, color="#1F1F1F", name="제목", tag=tag)
    elif kind == "key":
        mark, gap, pad, between = size * 1.1, size * 0.45, size * 0.7, size * 1.1
        mark_w = mark if style == "dot" else mark * 1.6
        labels = list(zip(KEY_LABELS, (new_hex, old_hex)))
        widths = [_tw(t, size) for t, _ in labels]
        w = 2 * pad + sum(mark_w + gap + wl for wl in widths) + between * (len(labels) - 1)
        h = size * 2.2
        s.begin_group()
        s.round_rect(x, y, w, h, fill="#FFFFFF", line="#7F7F7F", line_w=size * 0.09, radius=size * 0.35, name="색 설명 틀")
        cx, y0 = x + pad, y + (h - mark) / 2
        for (text, col), wl in zip(labels, widths):
            if style == "dot":
                s.ellipse(cx, y0, mark, mark, fill=col, name="색 표시")
            else:
                s.rect(cx, y0, mark_w, mark, line=col, line_w=size * 0.16, dash=True, name="색 표시")
            s.text(cx + mark_w + gap, y, wl, h, text, size=size, bold=True, name="색 설명")
            cx += mark_w + gap + wl + between
        s.end_group("색 설명 상자", tag=tag)
    elif kind == "list":
        width = float(el.get("w") or 600)
        title = el.get("text", LIST_TITLE)
        r, row_h, gap, between = size * 0.75, size * 2.3, size * 0.5, size * 1.6
        cy0 = size * 2.2 if title else 0
        cx, placed = 0.0, []
        for n, e in enumerate(legend_items(prj), start=1):
            entry_w = 2 * r + gap + _tw(e.name, size, bold=False)
            if cx and cx + entry_w > width:
                cx, cy0 = 0, cy0 + row_h
            placed.append((cx, cy0, n, e))
            cx += entry_w + between
        s.begin_group()
        if title:
            s.text(x, y + size * 0.2, _tw(title, size * 1.15) + 4, size * 1.6, title, size=size * 1.15, bold=True,
                   color="#1F1F1F", align="l", name="목록 제목")
        for ex, ey, n, e in placed:
            col = new_hex if e.new_total else old_hex
            cy = y + ey + row_h / 2
            s.ellipse(x + ex, cy - r, 2 * r, 2 * r, fill=col, text=str(n), size=size * 0.85, bold=True, color=_ink_on(col),
                      name=f"번호 {n}")
            s.text(x + ex + 2 * r + gap, y + ey, _tw(e.name, size, bold=False) + 2, row_h, e.name, size=size,
                   color="#1F1F1F", align="l", name="설비 명칭")
        s.end_group("설치 장비 목록", tag=tag)


def add_layout_slide(deck: Deck, prj: Project, layout: dict, pdir: Path, title: str, color: str | None = None) -> Slide:
    """설치 위치도 한 장. 좌표 단위는 도면 픽셀이고 그림 영역(canvas_bounds) 전체를 슬라이드에 맞춘다."""
    from layout import canvas_bounds, style_of
    drawing = Path(pdir) / layout["drawing"]
    with Image.open(drawing) as im:
        size = im.size
    bx0, by0, bx1, by1 = canvas_bounds(prj, layout, size, color)
    s = deck.slide(bx1 - bx0, by1 - by0, title)
    s.info = {"bx0": bx0, "by0": by0, "style": style_of(layout)}
    s.picture(drawing, -bx0, -by0, size[0], size[1], fit=False, name="도면")
    _layout_shapes(s, prj, layout, size[0], bx0, by0, color)
    return s


def _layout_shapes(s: Slide, prj: Project, layout: dict, width: int, bx0: float, by0: float, color: str | None = None,
                   tagged: bool = True) -> None:
    """설치 위치도의 꾸밈 요소(제목, 색 설명, 설치 장비 목록)와 설비 표시(번호, 지시선, 위치점, 카드)를 도형 하나하나로 그린다.
    좌표는 도면 픽셀에서 (bx0, by0)을 뺀 값이다. tagged 가 거짓이면 다시 읽을 표시를 붙이지 않는다(데이터 집계 포인트 슬라이드:
    설비 위치는 설치 위치도 슬라이드에서 고친다). 2026-12-01 사용자 요청으로 집계 포인트 슬라이드도 통 그림 대신 이 도형들을 쓴다."""
    from layout import CARD, DOT_R, card_at, card_size, elements_of, leader_of, point_of, route_of, shows_card, style_of
    new_hex, old_hex = project_colors(prj, color)
    tg = (lambda t: t) if tagged else (lambda t: None)    # noqa: E731

    def X(v):
        return v - bx0

    def Y(v):
        return v - by0

    card = card_size(layout, width)
    u = card / CARD
    style = style_of(layout)
    for j, el in enumerate(elements_of(layout, width)):
        _element(s, prj, el, X(el["x"]), Y(el["y"]), new_hex, old_hex, style, tag=tg(f"el{j}"))
    by_id = {e.id: e for e in legend_items(prj)}
    number = {eid: i for i, eid in enumerate(by_id, start=1)}
    items = [(i, it, by_id[it["eq"]], new_hex if it["kind"] == "new" else old_hex)
             for i, it in enumerate(layout.get("items", [])) if it["eq"] in by_id]
    for i, it, e, col in items:
        n = number.get(e.id, "?")
        label = f"{n} {e.name}({'신규' if it['kind'] == 'new' else '기존'})"
        if not shows_card(layout, it):
            x, y = point_of(it)
            r = DOT_R * u
            s.ellipse(X(x) - r, Y(y) - r, 2 * r, 2 * r, fill=col, line="#FFFFFF", line_w=1.5 * u, text=str(n),
                      size=r * 1.15, bold=True, color=_ink_on(col), name=label, tag=tg(f"it{i}:dot"))
            continue
        if style != "card":                           # 번호+사진(photo)은 지시선·위치점이 없다
            continue
        pts = [(X(px), Y(py)) for px, py in route_of(it)]
        s.polyline(pts, col, width=2 * u, dash=leader_of(layout) == "dash", name=f"지시선 {label}", tag=tg(f"it{i}:lead"))
        ax, ay = pts[-1]
        s.rect(ax - 6 * u, ay - 6 * u, 12 * u, 12 * u, fill=col, line="#FFFFFF", line_w=u, name=f"위치점 {label}", tag=tg(f"it{i}:pt"))
    for i, it, e, col in items:                         # 카드는 선 위에 둔다
        if not shows_card(layout, it):
            continue
        n = number.get(e.id, "?")
        cx, cy = card_at(layout, it)
        x0, y0 = X(cx) - card / 2, Y(cy) - card / 2
        s.begin_group()
        s.rect(x0, y0, card, card, fill="#FFFFFF", line=col, line_w=2 * u, dash=True, name="카드 틀")
        if e.image:
            m = (CARD - 12) * u
            s.picture(prj.image_path(e), x0 + (card - m) / 2 + 3 * u, y0 + (card - m) / 2 + 3 * u, m, m, name=f"사진 {e.name}")
        r = 9 * u
        s.ellipse(x0 - 2 * u, y0 - 2 * u, 2 * r, 2 * r, fill=col, line="#FFFFFF", line_w=u, text=str(n), size=r * 1.15,
                  bold=True, color=_ink_on(col), name=f"번호 {n}")
        s.end_group(f"카드 {n} {e.name}", tag=tg(f"it{i}:card"))


# ---------- 범례 ----------
def add_legend_slide(deck: Deck, prj: Project, color: str | None = None, size: tuple[int, int] = (750, 646)) -> Slide:
    """범례 표(legend.render_legend 와 같은 배치). 칸마다 바탕·번호 원·명칭·수량·사진이 개별 도형이다."""
    new_hex, old_hex = project_colors(prj, color)
    style = legend_style(prj)
    header = style["header"]
    items = legend_items(prj)
    W, H = size
    ncol = style["columns"]
    per = -(-len(items) // ncol) if items else 0
    title_h, header_h = H * 0.14, H * 0.085
    row_h = (H - title_h - header_h) / max(per, 1)
    gap = W * 0.03 if ncol == 2 else 0
    part_w = (W - gap * (ncol - 1)) / ncol
    rel = [0, 0.12, 0.50, 0.65, 1.0] if ncol == 1 else [0, 0.15, 0.55, 0.70, 1.0]
    f_head = header_h * (0.42 if ncol == 1 else 0.36)
    f_cell = max(12, min(row_h * 0.26, 24 if ncol == 1 else 18))
    f_mark = title_h * 0.20
    s = deck.slide(W, H, "범례")
    r = title_h * 0.11
    f_title = max(12, min(W * TITLE_RATE, title_h * 0.62))      # 그림(legend.render_legend)과 같은 제목과 크기(2026-12-04)
    s.text(4, title_h * 0.51 - f_title * 0.7, _tw(LEGEND_TITLE, f_title) + 8, f_title * 1.4, LEGEND_TITLE, size=f_title, bold=True,
           color="#404040", align="l", name="범례 제목")
    w_new, w_old = _tw("신규도입장비", f_mark), _tw("기존 장비", f_mark)
    box_w = w_new + w_old + 6 * r + 40
    bx0, by0, by1 = W - box_w - 4, title_h * 0.30, title_h * 0.72
    if style["kind_mark"]:                  # 범례 모양에서 신규·기존 표시를 뺐으면 그리지 않는다(legend.render_legend 와 같다)
        s.begin_group()
        s.rect(bx0, by0, box_w, by1 - by0, fill="#FFFFFF", line="#7F7F7F", line_w=2, name="색 설명 틀")
        cy, x = (by0 + by1) / 2, bx0 + 10
        for col, label, wl in ((new_hex, "신규도입장비", w_new), (old_hex, "기존 장비", w_old)):
            s.ellipse(x, cy - r, 2 * r, 2 * r, fill=col, name="색 표시")
            x += 2 * r + 6
            s.text(x, by0, wl, by1 - by0, label, size=f_mark, bold=True, name="색 설명")
            x += wl + 16
        s.end_group("색 설명 상자")
    for part in range(ncol):
        x0 = part * (part_w + gap)
        cols = [x0 + part_w * f for f in rel]
        y = title_h
        s.begin_group()
        s.rect(x0, y, part_w, header_h, fill=header, name="머리줄")
        for i, head in enumerate(("NO.", "구분", "수량", "이미지")):
            s.text(cols[i], y, cols[i + 1] - cols[i], header_h, head, size=f_head, bold=True, color=_ink_on(header), name="머리글")
        s.end_group("범례 머리줄")
        y += header_h
        for n, e in list(enumerate(items, start=1))[part * per:(part + 1) * per]:
            s.begin_group()
            s.rect(x0, y, part_w, row_h, fill=ROW_FILLS[(n - 1 - part * per) % 2], line="#FFFFFF", line_w=1, name="행 바탕")
            badge = style["badge_color"] if style["badge"] == "single" else (new_hex if e.new_total else old_hex)
            rad = min(row_h * 0.22, 20)
            bcx, cyy = (cols[0] + cols[1]) / 2, y + row_h / 2
            s.ellipse(bcx - rad, cyy - rad, 2 * rad, 2 * rad, fill=badge, text=str(n), size=rad * 1.1, bold=True,
                      color=_ink_on(badge), name=f"번호 {n}")
            s.text(cols[1], y, cols[2] - cols[1], row_h, e.name, size=f_cell, bold=True, name="구분")
            s.text(cols[2], y, cols[3] - cols[2], row_h, e.qty_label(style["qty_space"]), size=f_cell, bold=True, name="수량")
            if e.image:
                pad = row_h * 0.10
                if not s.picture(prj.image_path(e), cols[3] + pad, y + pad, cols[4] - cols[3] - 2 * pad, row_h - 2 * pad,
                                 name=f"사진 {e.name}"):
                    s.text(cols[3], y, cols[4] - cols[3], row_h, "(그림 없음)", size=f_cell, color="#7F7F7F", name="이미지")
            s.end_group(f"범례 {n} {e.name}")
            y += row_h
    return s


# ---------- 2.1 HW 구성도 ----------
def add_hw_slide(deck: Deck, prj: Project, col: dict, color: str | None = None) -> Slide:
    """2.1 HW 구성도(hw_diagram.draw_hw 와 같은 배치). 좌표 단위는 너비 2400 의 그림 픽셀이다."""
    from collection import display_name
    from diagrams import _qty_suffix
    from hw_diagram import (FRAME, INK, NET, PROCESS_FILL, UPPER_PIC_W, W, _any, _pic, _tint, frame_radius, input_label, layout_hw,
                            link_fill, link_pill, load_offsets, name_lines, part_boxes, qty_mark)

    new_hex, old_hex = project_colors(prj, color)

    def kc(k):
        return new_hex if k == "new" else old_hex

    from hw_diagram import saved_layout
    geo = saved_layout(prj, col)                       # 저장한 배치(좌표 방식 '수정2' 를 쓰는 그림이면 그 좌표, 아니면 위치 조정)
    s = deck.slide(geo["w"], geo["h"], "HW 구성도")
    lw = 4
    from hw_diagram import z_order
    for b in z_order(geo["boxes"]):
        if b["kind"] == "frame" and not b.get("inner"):      # 라인 틀 안의 그룹 틀(inner)은 그리지 않는다(그림과 같다)
            s.shape("round2DiagRect", b["x"], b["y"], b["w"], b["h"], fill="#FFFFFF", line=FRAME, line_w=lw,     # 양식의 공간 틀
                    radius=b.get("r", frame_radius(b["w"], b["h"])), shadow=True, name="그룹 영역", tag=f"box:{b['id']}")
        elif b["kind"] == "line":
            s.rect(b["x"], b["y"], b["w"], b["h"], fill=_tint(new_hex), text=b["name"], size=40, bold=True, color=INK, name="라인명",
                   tag=f"box:{b['id']}")
    def line_shape(ln):
        s.polyline(ln["pts"], ln["color"], width=ln.get("w", lw), dash=ln["dash"], name="연결선", arrow=ln.get("arrow"))   # 공정 순서 화살촉(2026-12-02)
        if ln.get("dot"):
            x, y = ln["dot"]
            s.ellipse(x - 9, y - 9, 18, 18, fill=ln["color"], name="연결점")
    for ln in geo["lines"]:
        if "z" not in ln:                              # 앞뒤 값이 있는 지시선은 상자와 함께 아래에서(그림과 같다, hw_diagram.draw_stack)
            line_shape(ln)
    for wb in geo.get("wraps") or []:
        s.rect(wb["x"], wb["y"], wb["w"], wb["h"], line=kc(wb["color"]), line_w=lw, dash=True, name="집계 장치·PLC 묶음")
    from hw_diagram import draw_stack
    for what, b in draw_stack(geo["boxes"], geo["lines"]):   # 앞뒤 순서(그림과 같다)
        if what == "line":
            line_shape(b)
            continue
        x0, y0, w, h = b["x"], b["y"], b["w"], b["h"]
        x1, y1 = x0 + w, y0 + h
        k = b["kind"]
        if k in ("frame", "line"):
            continue
        pt = b.get("parts") or part_boxes(b)          # 사진·명칭·설명(개별 요소, 작업판에서 옮긴 자리)

        def at(key):                                  # (x, y, 너비, 높이)
            r = pt[key]
            return r[0], r[1], r[2] - r[0], r[3] - r[1]

        def ptag(key):                                # 상자 안 개별 요소의 표시(작업판에서 따로 옮기는 요소만)
            return f"box:{b['id']}#{key}" if b.get("parts") and key in b["parts"] else None
        s.begin_group()
        if k == "legend":
            s.rect(x0, y0, w, h, fill="#FFFFFF", line=INK, line_w=3, name="범례 틀")
            x = x0 + 18
            from hw_diagram import LEGEND_ITEMS, legend_rows
            if b.get("dir") == "vertical":            # 세로 범례(2026-12-07, 그림과 같은 자리)
                for (mark, at_), label, c in zip(legend_rows(b), LEGEND_ITEMS, (new_hex, old_hex)):
                    s.rect(mark[0], mark[1], mark[2] - mark[0], mark[3] - mark[1], line=c, line_w=3, dash=True, name="색 표시")
                    t = ": " + label
                    s.text(at_[0], at_[1], _tw(t, 24) + 4, 30, t, size=24, bold=True, color=INK, align="l", anchor="t", name="색 설명")
            for label, c in zip(LEGEND_ITEMS, (new_hex, old_hex)) if b.get("dir") != "vertical" else ():
                s.rect(x, y0 + 20, 50, h - 40, line=c, line_w=3, dash=True, name="색 표시")
                t = ": " + label
                s.text(x + 60, y0 + 18, _tw(t, 24) + 4, 30, t, size=24, bold=True, color=INK, align="l", anchor="t", name="색 설명")
                x += 60 + _tw(t, 24) + 30
            name = "범례"
        elif k == "upper":
            if b.get("pic") is not None:              # 왼쪽 사진(로고), 오른쪽 이름
                s.round_rect(x0, y0, w, h, fill="#FFFFFF", line="#7F7F7F", line_w=lw, radius=h * 0.45, name="상위 시스템")
                s.picture(b["pic"], x0 + 40, y0 + 10, UPPER_PIC_W, h - 20, name="사진")
                s.text(x0 + 40 + UPPER_PIC_W, y0, w - 70 - UPPER_PIC_W, h, b["name"], size=40, bold=True, color=INK, name="명칭")
            else:
                s.round_rect(x0, y0, w, h, fill="#FFFFFF", line="#7F7F7F", line_w=lw, radius=h * 0.45, text=b["name"], size=40,
                             bold=True, color=INK, name="상위 시스템")
            name = b["name"]
        elif k == "unote":                            # 상위 시스템 옆 상자·메모(2026-11-30), 도면에서 추가한 메모(2026-12-02, docs/hw_notes.md)
            from hw_diagram import NOTE_EDGE, NOTE_FILL, NOTE_LINE, NOTE_RADIUS, NOTE_SUB, note_pic_rects, note_runs
            memo = b.get("style") == "memo"
            rnd = b.get("round") is True                 # 둥근 모서리(그림과 같다. 정하지 않으면 각지게)
            box0_ = (lambda *a, **kw: s.round_rect(*a, radius=NOTE_RADIUS, **kw)) if rnd else s.rect
            pr_ = note_pic_rects(b)                      # 이미지가 있는 메모(2026-12-07): 상자, 이미지, 글을 따로 둔다(그림과 같은 자리)

            def box_(*a, text=None, size=12, bold=False, color="#000000", **kw):
                if pr_ is None:
                    return box0_(*a, text=text, size=size, bold=bold, color=color, **kw)
                box0_(*a, **kw)
                s.picture(b["pic"], pr_[0][0], pr_[0][1], pr_[0][2] - pr_[0][0], pr_[0][3] - pr_[0][1], name="이미지")
                s.text(pr_[1][0], y0, pr_[1][1] - pr_[1][0], h, text, size=size, bold=bold, color=color, name="메모 글")

            def runs_(base_ink):                      # 줄마다 글 조각(글 일부의 색·굵게). 색을 정하지 않은 조각은 그 줄의 색
                return [[(t, c or (b.get("ink") or (INK if (j == 0 or memo) else base_ink)), True if bo else None)
                         for t, c, bo in note_runs(ln, [q for q in b.get("spans") or [] if q["l"] == j])]
                        for j, ln in enumerate(b["lines"])]
            if "fill" in b or "border" in b:          # 모양을 정한 메모(2026-12-01): 배경색 유무, 외곽선 점선·실선(그림과 같다)
                fill_ = b.get("fill") or (NOTE_FILL if memo else "#FFFFFF")
                edge = b.get("border") or ("none" if memo else "solid")
                box_(x0, y0, w, h, fill=None if fill_ == "none" else fill_, line=None if edge == "none" else (b.get("edge") or NOTE_EDGE), line_w=lw,
                     dash=edge == "dashed", text=runs_(INK), size=round((b.get("size") or 26) * 24 / 26), bold=False,
                     color=b.get("ink") or INK, name="메모")
            elif memo:                                # 글자 크기·색(2026-12-01): 그림의 26 이 PPT 24 다
                box_(x0, y0, w, h, fill=NOTE_FILL, text=runs_(INK), size=round((b.get("size") or 26) * 24 / 26), bold=True,
                     color=b.get("ink") or INK, name="메모")
            else:
                box_(x0, y0, w, h, fill="#FFFFFF", line=NOTE_LINE, line_w=lw, text=runs_(NOTE_SUB), size=26,
                     bold=True, color=INK, name="옆 상자")
            name = b["lines"][0]
        elif k == "phead":                            # 공정명 띠(공간 틀 바로 위의 분홍 띠)
            s.rect(x0, y0, w, h, fill=PROCESS_FILL, text=b["name"], size=46, bold=True, color=INK, name="공정명")
            name = b["name"]
        elif k == "zone":                             # 구역(2026-11-30): 장비 색 점선 테두리
            s.rect(x0, y0, w, h, line=kc(b["color"]), line_w=lw, dash=True, name="구역")
            name = "구역"
        elif k in ("ztext", "zlist"):                 # 구역의 글 상자·데이터 목록
            s.rect(x0, y0, w, h, fill="#FFFFFF", line="#8C8C8C" if k == "ztext" else INK, line_w=2, dash=True, text=NL.join(b["lines"]),
                   size=24, color=INK, name="글 상자" if k == "ztext" else "데이터 목록")
            name = b["lines"][0]
        elif k == "zdev":                             # 구역의 기기: 사진과 이름
            if b.get("pic") is not None:
                s.picture(b["pic"], *at("pic"), name="사진", tag=ptag("pic"))
                s.text(*at("name"), b["name"], size=28, bold=True, color=INK, name="명칭", tag=ptag("name"))
            else:
                s.text(x0, y0, w, h, b["name"], size=28, bold=True, color=INK, name="명칭")
            name = b["name"]
        elif k == "device":
            s.rect(x0, y0, w, h, fill="#FFFFFF", name="상자")
            s.text(*at("name"), b["name"], size=28, bold=True, color=INK, name="명칭", tag=ptag("name"))
            s.picture(b.get("pic"), *at("pic"), name="사진", tag=ptag("pic"))
            name = b["name"]
        elif k == "collector":
            line = FRAME if b.get("wrapped") else kc(b["color"])    # 묶음 상자 안이면 회색 점선
            s.rect(x0, y0, w, h, fill="#FFFFFF", line=line, line_w=3 if b.get("wrapped") else lw, dash=True, name="상자")
            name = display_name(prj, b["ref"]) + qty_mark(prj, b, geo["boxes"])
            s.text(*at("name"), name, size=28, bold=True, color=INK, name="명칭", tag=ptag("name"))
            s.picture(_pic(prj, col, b["ref"]), *at("pic"), name="사진", tag=ptag("pic"))
            if "text" in pt:                          # 데이터 항목은 한 글자 상자에 줄로 넣는다(한 번에 고친다)
                s.text(*at("text"), NL.join(b["lines"]), size=22, color=INK, name="데이터 항목", tag=ptag("text"))
            name += "(집계)"
        elif k == "plc":
            pic = _pic(prj, col, "PLC")
            if pic is not None:
                s.rect(x0, y0, w, h, fill="#FFFFFF", name="상자")
                s.text(*at("name"), "PLC", size=28, bold=True, color=INK, align="l", name="명칭", tag=ptag("name"))
                s.picture(pic, *at("pic"), name="사진", tag=ptag("pic"))
            else:
                s.rect(x0, y0, w, h, fill="#F2F2F2", line=FRAME, line_w=lw, text="PLC", size=40, bold=True, color=INK, name="PLC")
            name = "PLC"
        else:                                         # target, input, office(사무실 기기는 상자 없이 사진과 이름)
            # 외곽선을 정한 연결 기기는 틀에 붙여도(input) 붙이지 않은 기기와 같이 그린다(그림과 같다, hw_diagram.paint, 2026-12-07).
            # 연결 기기의 외곽선(office_style)도 도형으로 둔다(전에는 그림에만 있고 PPT 에는 없었다)
            office_like = k == "office" or (k == "input" and b.get("outline") and b.get("okey"))
            if not office_like:
                s.rect(x0, y0, w, h, fill="#FFFFFF", line=kc(b["color"]), line_w=lw, dash=True, name="상자")
            else:
                st = (col.get("office_style") or {}).get(b.get("okey"))
                if st and st["border"] != "none":
                    s.rect(x0, y0, w, h, line=st.get("edge") or kc(b["color"]), line_w=lw, dash=st["border"] != "solid", name="외곽선")
            e = _any(prj, b["ref"])
            name = (e.name if e else b["ref"]) + qty_mark(prj, b, geo["boxes"])
            pic = _pic(prj, col, b["ref"])
            if k == "target":
                s.text(*at("name"), NL.join(name_lines(name, at("name")[2]) if "name_rows" in b else [name]), size=28, bold=True,
                       color=INK, name="명칭", tag=ptag("name"))
                if pic is not None:
                    s.picture(pic, *at("pic"), name="사진", tag=ptag("pic"))
            elif office_like:
                if pic is not None:
                    s.picture(pic, *at("pic"), name="사진", tag=ptag("pic"))
                    s.text(*at("name"), name, size=28, bold=True, color=INK, name="명칭", tag=ptag("name"))
                else:
                    s.text(x0, y0, w, h, name, size=28, bold=True, color=INK, name="명칭")
            else:
                if b.get("wide"):                     # 넓은 입력 장치: 왼쪽 제목 칸, 오른쪽 데이터 목록 칸(그림과 같다, 2026-11-30)
                    from hw_diagram import WIDE_SIDE, WIDE_TEXT
                    if b.get("title"):
                        s.rect(x0 + 16, y0 + 16, w * WIDE_SIDE - 16, h - 32, fill="#FFFFFF", line="#8C8C8C", line_w=2, dash=True,
                               text=b["title"], size=24, color=INK, name="제목")
                    if b.get("lines"):
                        s.rect(x0 + w - w * WIDE_TEXT, y0 + 16, w * WIDE_TEXT - 16, h - 32, line=INK, line_w=2, dash=True, name="데이터 칸")
                    b = {**b, "title": None}
                if pic is not None:
                    s.picture(pic, *at("pic"), name="사진", tag=ptag("pic"))
                label = input_label(prj, b, geo["boxes"])     # 그림과 같은 줄로 나눈다(좁은 상자는 여러 줄)
                s.text(*at("name"), NL.join(name_lines(label, at("name")[2]) if "name_rows" in b else [label]), size=28, bold=True,
                       color=INK, name="명칭", tag=ptag("name"))
                if "text" in pt:
                    s.text(*at("text"), NL.join(b["lines"]), size=22, color=INK, anchor="t", name="데이터 항목", tag=ptag("text"))
        s.end_group(name, tag=f"box:{b['id']}")
    for lb in geo["labels"]:
        tw = _tw(lb["text"], 24)
        if lb.get("boxed"):                           # 통신 표기: 선 바로 위의 둥근 띠(hw_diagram.link_pill)
            x0, y0, x1, y1 = link_pill(lb, _tw(lb["text"], 28))
            s.round_rect(x0, y0, x1 - x0, y1 - y0, fill=link_fill(lb["text"]), radius=(y1 - y0) / 2,
                         text=lb["text"], size=28, bold=True, color=INK, name="통신 표시", tag=f"box:{lb['id']}" if lb.get("id") else None)
        else:
            s.text(lb["x"], lb["y"], tw + 4, 32, lb["text"], size=24, bold=True, color=lb["color"], align="l", anchor="t",
                   name="선 이름")
    return s


# ---------- 2.7.1 데이터 집계 포인트 ----------
def add_collect_slide(deck: Deck, prj: Project, col: dict, layout: dict, pdir: Path, did: str, title: str, skip=(),
                      color: str | None = None) -> Slide:
    """2.7.1 데이터 집계 포인트(collect_diagram.draw_collect 와 같은 배치, 2026-11-26 사용자 요청으로 추가). 좌표 단위는 너비 2400 의
    그림 픽셀이다. 바탕은 도면 그림 한 장이고, 그 위에 집계 영역(반투명 타원), 설치 위치도의 꾸밈 요소와 설비 표시(번호, 지시선,
    카드, 2026-12-01 사용자 요청: 통 그림 대신 요소마다 도형, 설비 위치는 설치 위치도 슬라이드에서 고친다), 상위 시스템 묶음,
    도면에 없는 그룹 상자, 연결선, 통신 표기를 도형으로 둔다.
    집계 영역·상위 시스템·그룹 상자에는 다시 읽을 표시(box:<collect_layout.json 식별자>)를 붙인다."""
    from collect_diagram import area_style, layout_collect, load_offsets, load_zones
    from hw_diagram import INK, UPPER_PIC_W, _tint, link_fill, link_pill, part_boxes

    new_hex, old_hex = project_colors(prj, color)
    geo = layout_collect(prj, col, layout, pdir, load_offsets(pdir, did), color, skip, load_zones(pdir, did))
    s = deck.slide(geo["w"], geo["h"], title)
    band, ox, f = geo["band"], geo.get("ox", 0), geo["f"]
    bx0, by0 = geo["bounds"][0], geo["bounds"][1]
    drawing = Path(pdir) / geo["view"]["drawing"]
    with Image.open(drawing) as im:
        size = im.size

    def in_drawing(draw) -> None:
        """도면 좌표로 그린다: 슬라이드의 단위 비율과 원점을 잠시 바꿔 도면 좌표(bx0, by0 기준) -> 그림 좌표(ox + (x - bx0) x f)가 되게 한다.
        선 굵기·글자 크기도 같은 배율로 줄어 설치 위치도 그림(render_layout 을 너비 W 로 줄인 것)과 같은 크기가 된다."""
        k0, ox0, oy0 = s.k, s.ox, s.oy
        s.k, s.ox, s.oy = k0 * f, ox0 + ox * k0, oy0 + band * k0
        try:
            draw()
        finally:
            s.k, s.ox, s.oy = k0, ox0, oy0

    in_drawing(lambda: s.picture(drawing, -bx0, -by0, size[0], size[1], fit=False, name="도면"))
    for a in geo["areas"]:
        c, alpha, kind = area_style(a, new_hex, old_hex)            # 집계 원에 정한 색·투명도·외곽선(2026-11-27)
        s.ellipse(a["cx"] - a["rx"], a["cy"] - a["ry"], 2 * a["rx"], 2 * a["ry"], fill=_tint(c, 0.6), alpha=alpha,
                  line=None if kind == "none" else c, line_w=3, dash=kind == "dash", name=f"집계 영역 {a['label']}", tag=f"box:{a['key']}")
    in_drawing(lambda: _layout_shapes(s, prj, geo["view"], size[0], bx0, by0, color, tagged=False))   # 영역 위, 선·상자 아래
    for ln in geo["lines"]:
        s.polyline(ln["pts"], ln["color"], width=4, dash=ln["dash"], arrow=ln.get("arrow"), name="연결선")   # 집계 선의 화살촉(그림과 같다)
        if ln.get("dot"):
            x, y = ln["dot"]
            s.ellipse(x - 9, y - 9, 18, 18, fill=ln["color"], name="연결점")
    if geo["uppers"]:
        s.begin_group()
        for b in geo["uppers"]:
            x0, y0, w, h = b["x"], b["y"], b["w"], b["h"]
            if b["kind"] == "device":
                pt = part_boxes(b)
                s.rect(x0, y0, w, h, fill="#FFFFFF", name="상자")
                r = pt["name"]
                s.text(r[0], r[1], r[2] - r[0], r[3] - r[1], b["name"], size=28, bold=True, color=INK, name="명칭")
                r = pt["pic"]
                s.picture(b.get("pic"), r[0], r[1], r[2] - r[0], r[3] - r[1], name="사진")
            elif b.get("pic") is not None:
                s.round_rect(x0, y0, w, h, fill="#FFFFFF", line="#7F7F7F", line_w=4, radius=h * 0.45, name="상위 시스템")
                s.picture(b["pic"], x0 + 40, y0 + 10, UPPER_PIC_W, h - 20, name="사진")
                s.text(x0 + 40 + UPPER_PIC_W, y0, w - 70 - UPPER_PIC_W, h, b["name"], size=40, bold=True, color=INK, name="명칭")
            else:
                s.round_rect(x0, y0, w, h, fill="#FFFFFF", line="#7F7F7F", line_w=4, radius=h * 0.45, text=b["name"], size=40,
                             bold=True, color=INK, name="상위 시스템")
        s.end_group("상위 시스템 묶음", tag="box:upper")
    for n in geo["notes"]:
        c = new_hex if n["color"] == "new" else old_hex
        s.rect(n["x"], n["y"], n["w"], n["h"], fill="#FFFFFF", line=c, line_w=4, dash=True, text=NL.join(n["lines"]), size=24,
               color=INK, wrap=True, name="도면에 없는 그룹", tag=f"box:{n['id']}")
    for lb in geo["labels"]:
        if lb.get("boxed"):
            x0, y0, x1, y1 = link_pill(lb, _tw(lb["text"], 28))
            s.round_rect(x0, y0, x1 - x0, y1 - y0, fill=link_fill(lb["text"]), radius=(y1 - y0) / 2, text=lb["text"], size=28,
                         bold=True, color=INK, name="통신 표시")
        else:
            s.text(lb["x"], lb["y"], _tw(lb["text"], 24) + 4, 32, lb["text"], size=24, bold=True, color=lb["color"], align="l",
                   anchor="t", name="선 이름")
    return s


# ---------- 내보내기 ----------
def export_pptx(project_dir: str | Path, out_path: str | Path, color: str | None = None,
                drawing_ids: list[str] | None = None, keys: list[str] | None = None) -> dict:
    """고객사 폴더의 도면을 PPT 한 파일로 내보낸다: 도면마다 설치 위치도 한 장, 범례 한 장, 수집 구성이 있으면 도면마다
    2.7.1 데이터 집계 포인트 한 장과 HW 구성도 한 장.

    다시 올려 반영할 수 있게(docs/ppt_roundtrip.md) 도형에 표시를 붙이고, 내보낸 위치를 고객사 폴더 ppt_exports/<내보내기 id>.json 에
    남긴다. drawing_ids: 내보낼 도면(없으면 모두). keys: 내보낼 그림 키("layout:<도면 id>", "collect:<도면 id>", "hw")만
    (2026-11-27 사용자 요청: 화면의 PPT 다운로드는 지금 보는 그림 하나만. 설치 위치도에는 범례 한 장을 붙인다). 없으면 모두.
    돌려주는 값: {"file": 경로, "slides": [슬라이드 이름], "export_id"}.
    내보낼 것이 없으면 ValueError.
    """
    from collect_diagram import groups_elsewhere, has_zones
    from collect_diagram import load_offsets as collect_offsets
    from collection import load_collection
    from hw_diagram import load_offsets as hw_offsets
    from workspace import layouts

    pdir = Path(project_dir)
    prj = Project.load(pdir / "project.json")
    project_colors(prj, color)                        # 잘못된 색(형식 오류, 신규·기존 같은 색)은 여기서 ValueError
    deck, names = Deck(), []
    eid = export_id()
    record = {"export_id": eid, "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "slides": {}}

    def remember(s: Slide, key: str, extra: dict) -> None:
        record["slides"][key] = {"title": s.title, "k": s.k, "ox": s.ox, "oy": s.oy, "info": s.info, "tags": s.tags, **extra}

    def tagged(key: str):
        deck.tag_prefix = f"bpa:{eid}:{key}"

    col = load_collection(pdir)
    all_layouts = layouts(pdir)
    want = (lambda key: True) if keys is None else (lambda key: key in keys)   # noqa: E731
    for meta, lay in all_layouts:
        if drawing_ids is not None and meta["id"] not in drawing_ids or not want(f"layout:{meta['id']}"):
            continue
        if not lay.get("drawing") or not (pdir / lay["drawing"]).exists():
            continue
        key = f"layout:{meta['id']}"
        tagged(key)
        s = add_layout_slide(deck, prj, lay, pdir, f"설치 위치도 {meta['name']}", color)
        remember(s, key, {"items": [[it.get("eq"), it.get("kind")] for it in lay.get("items", [])]})
        names.append(f"설치 위치도: {meta['name']}")
    deck.tag_prefix = ""
    if legend_items(prj) and (keys is None or any(k.startswith("layout:") for k in keys)):
        add_legend_slide(deck, prj, color)
        names.append("범례")
    if col.get("groups") or has_zones(pdir):        # 집계 원만 만든 고객사도 집계 슬라이드를 낸다(2026-11-26)
        for meta, lay in all_layouts:
            if drawing_ids is not None and meta["id"] not in drawing_ids or not want(f"collect:{meta['id']}"):
                continue
            if not lay.get("drawing") or not (pdir / lay["drawing"]).exists():
                continue
            key = f"collect:{meta['id']}"
            tagged(key)
            others = [ly for m, ly in all_layouts if m["id"] != meta["id"]]
            s = add_collect_slide(deck, prj, col, lay, pdir, meta["id"], f"데이터 집계 포인트 {meta['name']}",
                                  groups_elsewhere(prj, col, lay, others), color)
            remember(s, key, {"offsets": collect_offsets(pdir, meta["id"])})
            names.append(f"데이터 집계 포인트: {meta['name']}")
        if col.get("groups") and want("hw"):
            tagged("hw")
            s = add_hw_slide(deck, prj, col, color)
            remember(s, "hw", {"offsets": hw_offsets(pdir)})
            names.append("HW 구성도")
        deck.tag_prefix = ""
    if not deck.slides:
        raise ValueError("내보낼 도면이 없습니다. 도면을 올리거나 설비를 등록하십시오.")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    deck.save(out)
    save_export_record(pdir, record)
    return {"file": str(out), "slides": names, "export_id": eid}


EXPORTS_DIR = "ppt_exports"          # 내보낸 PPT 의 도형 위치 기록(다시 올릴 때 비교, docs/ppt_roundtrip.md 3장)
EXPORTS_KEEP = 30


def export_id() -> str:
    return "e" + datetime.now().strftime("%Y%m%d%H%M%S%f")[:17]


def save_export_record(pdir: Path, record: dict) -> None:
    import json
    from equipment import atomic_write
    folder = Path(pdir) / EXPORTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write(folder / f"{record['export_id']}.json", json.dumps(record, ensure_ascii=False))
    for old in sorted(folder.glob("e*.json"))[:-EXPORTS_KEEP]:       # 오래된 기록은 지운다(그 PPT 는 다시 읽지 못한다고 알린다)
        old.unlink(missing_ok=True)


def load_export_record(pdir: Path, eid: str) -> dict | None:
    import json
    import re
    if not re.fullmatch(r"e\d{17}", eid or ""):
        return None
    p = Path(pdir) / EXPORTS_DIR / f"{eid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
