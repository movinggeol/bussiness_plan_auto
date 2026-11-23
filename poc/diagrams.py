"""수집 구성(collection.json)으로 그리는 그림.

- 2.7.1 데이터 집계 포인트(render_collect): 양식 초안에서만 그린다(2026-11-23 결정). 작성된 사업계획서의 2.7.1 그림은
  바꾸지 않는다(2026-11-18 결정). 설계 docs/collect_point_plan.md.
- 2.1 HW 구성도(render_hw → hw_diagram.py): 라인 묶음 양식. 수집 그룹마다 한 열(집계 장치 → PLC → 대상 설비), 열 아래 입력 장치,
  사무실 기기는 오른쪽. 작성법 규칙: 데이터 수집장치가 위, 그 아래 PLC. 같은 기계 여러 대는 "x8" 표기. 사무실 기기는 오른쪽.
  수집 데이터 글자는 2.7.3 표와 같은 자료(collection.json 의 data)에서 나온다.
색: 신규·기존 장비 색(equipment.project_colors). 빨간색은 쓰지 않는다. 설계는 docs/collection.md 를 본다.
"""
from __future__ import annotations

import io

from PIL import Image, ImageDraw, ImageFont

from collection import display_name, kind_of, resolve
from equipment import Project, project_colors
from hwpx_doc import norm

FONT_B = "C:/Windows/Fonts/malgunbd.ttf"
FONT_R = "C:/Windows/Fonts/malgun.ttf"
INK, SUB, FRAME = "#1F1F1F", "#595959", "#404040"
OFFICE_LINE = "#1F4E79"          # 사무실 기기 연결선(짙은 남색)
HW_TAG = "bpa:hw"


def _font(path: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(1, int(round(size))))


def _center_text(d: ImageDraw.ImageDraw, box, text: str, font, fill: str) -> None:
    x0, y0, x1, y1 = box
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    d.text((x0 + (x1 - x0 - (r - l)) / 2 - l, y0 + (y1 - y0 - (b - t)) / 2 - t), text, font=font, fill=fill)


def _dashed_line(d, p0, p1, fill, width: int, dash: int) -> None:
    (x0, y0), (x1, y1) = p0, p1
    length = max(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5, 1)
    n = int(length // dash)
    for i in range(0, n + 1, 2):
        a, b = i * dash / length, min((i + 1) * dash / length, 1)
        d.line([(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)], fill=fill, width=width)


def _polyline(d, pts, fill, width: int, dashed: bool, dash: int) -> None:
    for p0, p1 in zip(pts, pts[1:]):
        if dashed:
            _dashed_line(d, p0, p1, fill, width, dash)
        else:
            d.line([p0, p1], fill=fill, width=width)


def _dashed_rect(d, box, fill, width: int, dash: int) -> None:
    x0, y0, x1, y1 = box
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        _dashed_line(d, a, b, fill, width, dash)


def _paste_fit(im: Image.Image, path, box) -> bool:
    """box 안에 그림을 비율을 지켜 가운데 넣는다. 그림이 없거나 열지 못하면 False."""
    if path is None:
        return False
    try:
        with Image.open(path) as src:
            pic = src.convert("RGBA")
    except OSError:
        return False
    x0, y0, x1, y1 = (int(v) for v in box)
    k = min((x1 - x0) / pic.width, (y1 - y0) / pic.height)
    if k <= 0:
        return False
    pic = pic.resize((max(1, int(pic.width * k)), max(1, int(pic.height * k))), Image.LANCZOS)
    im.alpha_composite(pic, (x0 + (x1 - x0 - pic.width) // 2, y0 + (y1 - y0 - pic.height) // 2))
    return True


def picture_of(prj: Project, col: dict, ref: str):
    """그림 경로: 마스터 설비는 마스터의 그림, 자유 글자(침지조 등)는 collection.json 의 pictures. 없으면 None."""
    from pathlib import Path

    e = resolve(prj, ref)
    if e is not None:
        return prj.image_path(e)
    rel = (col.get("pictures") or {}).get(ref)
    if not rel:
        return None
    p = Path(rel)
    return p if p.is_absolute() or prj.base_dir is None else prj.base_dir / p


def _wrap(d, text: str, font, width: float) -> list[str]:
    """글자를 width 안에 들어가게 줄을 나눈다(띄어쓰기 단위, 넘치면 글자 단위)."""
    lines, cur = [], ""
    for word in text.split(" "):
        cand = f"{cur} {word}".strip()
        if d.textlength(cand, font=font) <= width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = word
        while d.textlength(cur, font=font) > width and len(cur) > 1:      # 한 단어가 너비보다 길 때
            k = len(cur)
            while k > 1 and d.textlength(cur[:k], font=font) > width:
                k -= 1
            lines.append(cur[:k])
            cur = cur[k:]
    if cur:
        lines.append(cur)
    return lines


# ---------- 2.1 HW 구성도 ----------
def _qty_suffix(e) -> str:
    n = e.new_total + e.existing_total if e is not None else 0
    return f" x{n}" if n > 1 else ""


def render_hw(prj: Project, col: dict, color: str | None = None, width: int = 2400, stretch: float = 1.0,
              offsets: dict | None = None) -> Image.Image:
    """2.1 HW 구성도를 그린다(흰 바탕 RGB, 라인 묶음 양식, hw_diagram.py). 높이는 내용에 맞춘다.

    stretch: 세로 간격의 배율(1 이상). 문서의 세로로 긴 그림 틀을 채울 때 쓴다(render_hw_fit).
    offsets: 상자 위치 조정(hw_layout.json). 없으면 업체 폴더의 파일을 쓴다.
    """
    from hw_diagram import render
    return render(prj, col, color, width, stretch, offsets)


STRETCH_MAX = 3.0


def render_hw_fit(prj: Project, col: dict, ratio: float | None, color: str | None = None) -> Image.Image:
    """그림 틀의 세로/가로 비율(ratio)에 가깝게 HW 구성도를 그린다.

    틀이 내용보다 세로로 길면 세로 간격과 대상 설비 상자를 늘려(stretch, 최대 STRETCH_MAX 배) 위아래 빈 공간을 줄인다.
    높이는 stretch 에 거의 비례해 늘므로, 1배와 2배로 그려 본 높이 차이로 필요한 배율을 정한다.
    """
    base = render_hw(prj, col, color)
    if not ratio or base.height / base.width >= ratio:
        return base
    grow = render_hw(prj, col, color, stretch=2.0).height - base.height
    if grow <= 0:
        return base
    stretch = min(STRETCH_MAX, 1 + (ratio * base.width - base.height) / grow)
    return render_hw(prj, col, color, stretch=stretch)


# ---------- 문서의 그림 교체 ----------
def _replace_picture(doc, tag: str, heading: str, make, note: str, slot: int = 0, hit=None) -> str:
    """표시(tag)가 있는 그림, 없으면 heading 절의 자동 생성 표시가 없는 첫 그림을 바꾼다. 기존 그림의 픽셀 크기(비율)를 유지한다.

    make(size): 기존 그림의 (너비, 높이)를 받아 새 그림을 돌려준다(틀 비율에 맞춰 그릴 수 있게).
    slot: 도면이 여러 개일 때 몇 번째 도면의 그림인지(0부터, HwpxDoc.slot_picture).
    """
    from hwpx_doc import set_picture_tag
    from layout import fit_into

    hit = hit or doc.slot_picture(tag, heading, slot)
    if hit is None:
        raise ValueError(f"'{heading}' 다음의 그림을 찾지 못했습니다" if slot == 0 else f"'{heading}' 절에 {slot + 1}번째 도면을 넣을 그림이 없습니다")
    pic, ref, href, tag, how = hit
    with Image.open(io.BytesIO(doc.data[href])) as old:
        size, fmt = old.size, (old.format or "PNG")
    buf = io.BytesIO()
    fit_into(make(size), size).save(buf, format=fmt)
    doc.replace_bin(href, buf.getvalue())
    set_picture_tag(pic, tag, note)
    return f"{ref} {href} {size[0]}x{size[1]}, 찾은 방법: {how}"


def apply_hw(doc, prj: Project, col: dict, color: str | None = None, heading: str = "HW 구성도", hit=None) -> str:
    """문서의 2.1 HW 구성도 그림을 수집 구성으로 다시 그려 바꾼다(그림 틀 비율에 맞춰 세로 간격을 늘린다).

    hit: 미리 정한 자리(문서 반영 계획에서 정한 그림). 없으면 여기서 찾는다.
    """
    return _replace_picture(doc, HW_TAG, heading, lambda size: render_hw_fit(prj, col, size[1] / size[0], color),
                            "수집 구성(collection.json)으로 자동 생성한 HW 구성도입니다. 이 줄을 지우지 마십시오.", hit=hit)



# ---------- 2.7.1 데이터 집계 포인트(양식 초안에서만, 2026-11-23 결정, docs/collect_point_plan.md 방안 A) ----------
COLLECT_TAG = "bpa:collect"
COLLECT_LINE = "#1F4E79"         # 상위 시스템 줄과 모음선(짙은 남색, 빨간색 금지)


def collect_points(prj: Project, col: dict, layout: dict) -> tuple[list[tuple], list[dict]]:
    """수집 그룹마다 도면 위 자리: ([(그룹, 수집 장치 위치, [대상 설비 위치]), …], [배치에 없는 그룹]). 위치는 도면 좌표.

    같은 수집 장치가 여러 대 놓였으면 그룹의 대상 설비 위치에 가장 가까운 것(같은 신규·기존 구분을 먼저)을 고른다.
    수집 장치를 배치하지 않은 그룹은 위치가 없는 그룹으로 돌려준다(그림 위쪽 띠에 모아 그린다)."""
    from layout import point_of
    items = layout.get("items", [])
    placed, unplaced = [], []
    for g in col["groups"]:
        c = resolve(prj, g["collector"])
        cands = [it for it in items if c is not None and it["eq"] == c.id]
        ids = {e.id for e in (resolve(prj, t) for t in g["targets"]) if e is not None}
        targets = [point_of(it) for it in items if it["eq"] in ids]
        if not cands:
            unplaced.append(g)
            continue
        same = [it for it in cands if it.get("kind") == g["kind"]] or cands
        if targets:
            mx, my = sum(x for x, _ in targets) / len(targets), sum(y for _, y in targets) / len(targets)
            best = min(same, key=lambda it: (point_of(it)[0] - mx) ** 2 + (point_of(it)[1] - my) ** 2)
        else:
            best = same[0]
        placed.append((g, point_of(best), targets))
    return placed, unplaced


def render_collect(prj: Project, col: dict, layout: dict, project_dir, color: str | None = None) -> Image.Image:
    """데이터 집계 포인트 그림: 설치 위치도(layout.render_layout) 위쪽에 상위 시스템 줄을 붙이고, 수집 그룹마다 수집 장치와
    대상 설비의 배치 위치를 점선 상자로 묶어 '집계 n'으로 표시한 뒤 상위 시스템까지 선을 잇는다. 신규·기존 색은 그룹의 구분을 따른다."""
    from pathlib import Path

    from layout import canvas_bounds, render_layout
    new_hex, old_hex = project_colors(prj, color)
    s = 3                                                   # render_layout 의 기본 배율
    base = render_layout(prj, layout, project_dir, scale=s, color=color)
    with Image.open(Path(project_dir) / layout["drawing"]) as src:
        size = src.size
    bx0, by0, _, _ = canvas_bounds(prj, layout, size, color)
    k = base.width / 2400                                   # 글자·선 굵기 단위(그림 너비 2400 기준)
    placed, unplaced = collect_points(prj, col, layout)
    f_box, f_tag, f_small = _font(FONT_B, 40 * k), _font(FONT_B, 30 * k), _font(FONT_R, 26 * k)
    box_w, box_h, gap = 300 * k, 90 * k, 70 * k
    rows = 1 + (1 if unplaced else 0)
    band = int((60 + 150 * rows + 60) * k)
    im = Image.new("RGB", (base.width, band + base.height), "white")
    im.paste(base, (0, band))
    d = ImageDraw.Draw(im)
    bus_y = band - 30 * k

    # 상위 시스템 줄(왼쪽 -> 오른쪽), 마지막 상자에서 모음선으로 내려온다
    uppers = col.get("upper") or []
    total = len(uppers) * box_w + max(len(uppers) - 1, 0) * gap
    x, y = (base.width - total) / 2, 40 * k
    boxes = []
    for name in uppers:
        b = (x, y, x + box_w, y + box_h)
        d.rounded_rectangle(b, radius=16 * k, fill="#FFFFFF", outline=FRAME, width=max(2, int(4 * k)))
        _center_text(d, b, name, f_box, INK)
        boxes.append(b)
        x += box_w + gap
    for a, b in zip(boxes, boxes[1:]):
        d.line([(a[2], (a[1] + a[3]) / 2), (b[0], (b[1] + b[3]) / 2)], fill=COLLECT_LINE, width=max(2, int(4 * k)))
    drop_x = (boxes[-1][0] + boxes[-1][2]) / 2 if boxes else base.width / 2
    top_y = boxes[-1][3] if boxes else 40 * k

    def at(px: float, py: float) -> tuple[float, float]:
        return (px - bx0) * s, (py - by0) * s + band

    drops = []
    points: dict[tuple, list] = {}                          # 같은 수집 장치 위치를 쓰는 그룹은 집계 포인트 하나로 묶는다
    for n, (g, cpt, tpts) in enumerate(placed, start=1):
        points.setdefault(cpt, []).append((n, g, tpts))
    r = 30 * k
    for cpt, groups in points.items():
        cx, cy = at(*cpt)
        for n, g, tpts in groups:                           # 대상 설비 -> 수집 장치: 그룹 색의 가는 점선
            hexc = new_hex if g["kind"] == "new" else old_hex
            for p in tpts:
                _polyline(d, [at(*p), (cx, cy)], hexc, max(2, int(3 * k)), True, max(4, int(10 * k)))
        hexc = new_hex if any(g["kind"] == "new" for _, g, _ in groups) else old_hex
        d.line([(cx, cy - r), (cx, bus_y)], fill=COLLECT_LINE, width=max(2, int(3 * k)))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=hexc, width=max(3, int(6 * k)))
        stds = sorted({g["standard"] for _, g, _ in groups if g.get("standard")})
        tag = "집계 " + "·".join(str(n) for n, _, _ in groups) + (f" · {', '.join(stds)}" if stds else "")
        l, t, rr, bb = d.textbbox((0, 0), tag, font=f_tag)
        tb = (cx + r * 0.7, cy - r - (bb - t) - 18 * k, cx + r * 0.7 + (rr - l) + 20 * k, cy - r)
        d.rectangle(tb, fill=hexc)
        _center_text(d, tb, tag, f_tag, "#FFFFFF")
        drops.append(cx)
    # 배치에 없는 그룹: 띠 아래쪽 줄에 글자 상자로 모은다
    x = 40 * k
    for n, g in enumerate(unplaced, start=len(placed) + 1):
        hexc = new_hex if g["kind"] == "new" else old_hex
        text = f"집계 {n}: {display_name(prj, g['collector'])}"
        targets = ", ".join(display_name(prj, t) for t in g["targets"])
        if targets:
            text += f" ← {targets}"
        l, t, r, b = d.textbbox((0, 0), text, font=f_small)
        bb = (x, top_y + 50 * k, x + (r - l) + 30 * k, top_y + 50 * k + (b - t) + 26 * k)
        _dashed_rect(d, bb, hexc, max(2, int(4 * k)), max(4, int(12 * k)))
        _center_text(d, bb, text, f_small, INK)
        cx = (bb[0] + bb[2]) / 2
        _polyline(d, [(cx, bb[3]), (cx, bus_y)], hexc, max(2, int(4 * k)), True, max(4, int(12 * k)))
        drops.append(cx)
        x = bb[2] + 30 * k
    if drops:                                               # 모음선: 각 묶음에서 올라온 선을 상위 시스템으로 모은다
        lo, hi = min(drops + [drop_x]), max(drops + [drop_x])
        d.line([(lo, bus_y), (hi, bus_y)], fill=COLLECT_LINE, width=max(2, int(4 * k)))
        d.line([(drop_x, top_y), (drop_x, bus_y)], fill=COLLECT_LINE, width=max(2, int(4 * k)))
        if col.get("upper_link"):
            l, t, r, b = d.textbbox((0, 0), col["upper_link"], font=f_tag)
            lb = (drop_x + 14 * k, top_y + 8 * k, drop_x + 14 * k + (r - l) + 20 * k, top_y + 8 * k + (b - t) + 14 * k)
            d.rectangle(lb, fill="#FFFFFF", outline=COLLECT_LINE, width=max(1, int(3 * k)))
            _center_text(d, lb, col["upper_link"], f_tag, COLLECT_LINE)
    return im


def apply_collect(doc, prj: Project, col: dict, layout: dict, project_dir, color: str | None = None,
                  heading: str | None = None, hit=None) -> str:
    """양식 초안의 데이터 집계 포인트 그림을 그려 바꾼다(작성된 사업계획서에는 쓰지 않는다). 기존 그림 틀 비율을 지킨다."""
    from form_config import heading as form_heading
    return _replace_picture(doc, COLLECT_TAG, heading or form_heading(doc, "collect"),
                            lambda size: render_collect(prj, col, layout, project_dir, color),
                            "배치와 수집 구성으로 자동 생성한 데이터 집계 포인트입니다(양식 초안). 이 줄을 지우지 마십시오.", hit=hit)
