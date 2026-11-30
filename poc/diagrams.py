"""수집 구성(collection.json)으로 그리는 그림.

- 데이터 집계 포인트(render_collect -> collect_diagram.py): 배치 화면 도면 작업판의 탭에서 위치를 조정하고, 문서에는 양식 초안에서만
  넣는다(2026-11-23 결정). 작성된 사업계획서의 2.7.1 그림은 바꾸지 않는다(2026-11-18 결정). 설계 docs/collect_point_plan.md.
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
NATURAL_W = 2400              # HW 구성도·표준연계가 쓰는 좌표 단위의 본문 너비(hw_diagram.W)
NARROW_BOOST = 1.3            # 본문보다 좁게 그린 그림(표준연계 한 열)을 문서에서 키우는 배율(양식 예시 56mm, 그대로면 62mm)


def render_hw_fit(prj: Project, col: dict, ratio: float | None, color: str | None = None) -> Image.Image:
    """그림 틀의 세로/가로 비율(ratio)에 가깝게 HW 구성도를 그린다.

    틀이 내용보다 세로로 길면 세로 간격과 대상 설비 상자를 늘려(stretch, 최대 STRETCH_MAX 배) 위아래 빈 공간을 줄인다.
    높이는 stretch 에 거의 비례해 늘므로, 1배와 2배로 그려 본 높이 차이로 필요한 배율을 정한다.
    HW 구성도 작업판에서 상자를 옮겼으면(hw_layout.json) 늘리지 않고 작업판과 같은 그림을 그린다. 옮긴 거리는 늘리지 않은
    배치에서 잰 값이라, 늘린 배치에 더하면 작업판과 모양이 달라진다(2026-11-25 풀잎라인: TCP-IP 선이 아래 줄 청소기 틀을
    가로질렀다. 사용자가 작업한 HW 구성도가 반영되지 않은 것처럼 보였다). 남는 틀은 흰색으로 채운다(layout.fit_into).
    """
    from hw_diagram import load_offsets
    base = render_hw(prj, col, color)
    if not ratio or base.height / base.width >= ratio or load_offsets(prj.base_dir, col.get("columns") or "group"):
        return base
    if ratio * base.width - base.height < 3:
        # 틀이 한두 화소만 더 길다: 양식 초안에서 그린 그림을 쪽 크기로 줄이며 생긴 반올림이다. 늘려 그리면 내용이 같은 그림도
        # 화소가 달라져, 초안 뒤 처음 하는 반영에서 "다시 그린 그림"으로 기록됐다(2026-11-25)
        return base
    grow = render_hw(prj, col, color, stretch=2.0).height - base.height
    if grow <= 0:
        return base
    stretch = min(STRETCH_MAX, 1 + (ratio * base.width - base.height) / grow)
    return render_hw(prj, col, color, stretch=stretch)


# ---------- 문서의 그림 교체 ----------
def _replace_picture(doc, tag: str, heading: str, make, note: str, slot: int = 0, hit=None, grow: bool = False,
                     natural_w: int | None = None) -> str:
    """표시(tag)가 있는 그림, 없으면 heading 절의 자동 생성 표시가 없는 첫 그림을 바꾼다. 기존 그림의 픽셀 크기(비율)를 유지한다.

    make(size): 기존 그림의 (너비, 높이)를 받아 새 그림을 돌려준다(틀 비율에 맞춰 그릴 수 있게).
    slot: 도면이 여러 개일 때 몇 번째 도면의 그림인지(0부터, HwpxDoc.slot_picture).
    """
    from hwpx_doc import set_picture_tag
    from layout import fit_into, shrink_for_page

    hit = hit or doc.slot_picture(tag, heading, slot)
    if hit is None:
        raise ValueError(f"'{heading}' 다음의 그림을 찾지 못했습니다" if slot == 0 else f"'{heading}' 절에 {slot + 1}번째 도면을 넣을 그림이 없습니다")
    pic, ref, href, tag, how = hit
    with Image.open(io.BytesIO(doc.data[href])) as old:
        size, fmt = old.size, (old.format or "PNG")
    buf = io.BytesIO()
    # grow(양식 초안): 틀 비율에 맞추지 않고 그린 그대로 넣은 뒤 틀을 본문 너비로 키운다(HwpxDoc.grow_picture)
    new = shrink_for_page(make(None)) if grow else fit_into(make(size), size)
    new.save(buf, format=fmt)
    doc.replace_bin(href, buf.getvalue())
    set_picture_tag(pic, tag, note)
    # natural_w: 본문 너비에 해당하는 그림 화소 너비. 그보다 좁게 그린 그림(표준연계 한 열 880)은 그 비율의 NARROW_BOOST 배까지만 키운다
    ratio = min(1.0, NARROW_BOOST * new.width / natural_w) if natural_w else 1.0
    if grow and doc.grow_picture(pic, new.size, width_ratio=ratio) is not None:
        size = new.size
    return f"{ref} {href} {size[0]}x{size[1]}, 찾은 방법: {how}"


def apply_hw(doc, prj: Project, col: dict, color: str | None = None, heading: str = "HW 구성도", hit=None,
             grow: bool = False) -> str:
    """문서의 2.1 HW 구성도 그림을 수집 구성으로 다시 그려 바꾼다(그림 틀 비율에 맞춰 세로 간격을 늘린다).

    hit: 미리 정한 자리(문서 반영 계획에서 정한 그림). 없으면 여기서 찾는다.
    """
    return _replace_picture(doc, HW_TAG, heading,
                            lambda size: render_hw_fit(prj, col, size[1] / size[0] if size else None, color),
                            "수집 구성(collection.json)으로 자동 생성한 HW 구성도입니다. 이 줄을 지우지 마십시오.", hit=hit, grow=grow)



# ---------- 데이터 집계 포인트(2.7.1, 전북 등 2.5): collect_diagram.py ----------
COLLECT_TAG = "bpa:collect"


def collect_points(prj: Project, col: dict, layout: dict) -> tuple[list[tuple], list[dict]]:
    """수집 그룹마다 도면 위 자리(collect_diagram.collect_points). 이전 이름을 그대로 쓰는 곳을 위해 둔다."""
    from collect_diagram import collect_points as points
    return points(prj, col, layout)


def render_collect(prj: Project, col: dict, layout: dict, project_dir, color: str | None = None, offsets: dict | None = None,
                   drawing_id: str | None = None, skip=()) -> Image.Image:
    """데이터 집계 포인트 그림(collect_diagram.render). offsets 가 없으면 collect_layout.json 의 drawing_id 도면 값을 쓴다."""
    from collect_diagram import render
    return render(prj, col, layout, project_dir, color, offsets, drawing_id, skip)


def apply_collect(doc, prj: Project, col: dict, layout: dict, project_dir, color: str | None = None,
                  heading: str | None = None, hit=None, drawing_id: str | None = None, skip=(), grow: bool = False) -> str:
    """데이터 집계 포인트 그림을 그려 바꾼다. grow(양식 초안)면 그린 그대로 넣고 틀을 키우고, 아니면 기존 그림 틀 비율을 지킨다.
    작성된 사업계획서에도 쓴다(2026-11-25 사용자 요청, 전에는 양식 초안에서만 그렸다).
    drawing_id: 그 도면에서 화면으로 옮긴 위치(collect_layout.json)를 쓴다. skip: 다른 도면에 놓인 그룹(그리지 않는다)."""
    from form_config import heading as form_heading
    return _replace_picture(doc, COLLECT_TAG, heading or form_heading(doc, "collect"),
                            lambda size: render_collect(prj, col, layout, project_dir, color, None, drawing_id, skip),
                            "배치와 수집 구성으로 자동 생성한 데이터 집계 포인트입니다. 이 줄을 지우지 마십시오.", hit=hit,
                            grow=grow)


# ---------- 2.8 표준연계: standard_diagram.py ----------
STANDARD_TAG = "bpa:standard"


def render_standard(prj: Project, col: dict, color: str | None = None):
    """2.8 표준연계 그림(standard_diagram.render). OPC-UA 표준연계 그룹이 없으면 None."""
    from standard_diagram import render
    return render(prj, col, color)


def apply_standard(doc, prj: Project, col: dict, color: str | None = None, heading: str | None = None, hit=None,
                   grow: bool = False) -> str:
    """2.8 표준연계 그림을 그려 바꾼다. grow(양식 초안)면 그린 그대로 넣고 틀을 키우고, 아니면 기존 그림 틀 비율을 지킨다.
    작성된 사업계획서에도 쓴다(2026-11-25 사용자 요청, 데이터 집계 포인트와 같은 기준)."""
    from form_config import heading as form_heading
    return _replace_picture(doc, STANDARD_TAG, heading or form_heading(doc, "standard"),
                            lambda size: render_standard(prj, col, color),
                            "수집 구성으로 자동 생성한 표준연계 그림입니다. 이 줄을 지우지 마십시오.", hit=hit, grow=grow,
                            natural_w=NATURAL_W)
