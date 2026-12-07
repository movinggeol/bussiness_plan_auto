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
import threading

from PIL import Image, ImageDraw, ImageFont

from collection import _inside_rel, display_name, kind_of, resolve
from equipment import Project, project_colors
from hwpx_doc import PRINT_DPI, UPLOAD_DPI, norm

FONT_B = "C:/Windows/Fonts/malgunbd.ttf"
FONT_R = "C:/Windows/Fonts/malgun.ttf"
INK, SUB, FRAME = "#1F1F1F", "#595959", "#404040"
OFFICE_LINE = "#1F4E79"          # 사무실 기기 연결선(짙은 남색)
HW_TAG = "bpa:hw"


_FONTS = threading.local()        # 스레드별 글꼴 캐시 {(경로, 크기): 글꼴}


def _font(path: str, size: float) -> ImageFont.FreeTypeFont:
    """글꼴 객체. (경로, 크기)마다 스레드별로 한 번만 연다(2026-12-02 전사 점검: 배치 계산 시간의 약 30%가 글꼴 열기였다).
    한 글꼴 객체를 여러 스레드가 함께 쓰지 않게 스레드마다 둔다(화면 요청과 문서 반영이 따로 돈다)."""
    n = max(1, int(round(size)))
    cache = _FONTS.__dict__.setdefault("fonts", {})
    f = cache.get((path, n))
    if f is None:
        if len(cache) >= 256:                  # 크기가 많이 바뀌어도 한없이 늘지 않게
            cache.clear()
        f = cache[(path, n)] = ImageFont.truetype(path, n)
    return f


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
    r = _fit_rect(pic.size, box)
    if r is None:
        return False
    x, y, w, h = r
    im.alpha_composite(pic.resize((w, h), Image.LANCZOS), (x, y))
    return True


def _fit_rect(size: tuple, box) -> tuple | None:
    """크기 size(너비, 높이)인 그림을 box 안에 비율을 지켜 가운데 넣은 자리 (x, y, 너비, 높이). 넣을 수 없으면 None(_paste_fit 과 같은 계산)."""
    x0, y0, x1, y1 = (int(v) for v in box)
    k = min((x1 - x0) / size[0], (y1 - y0) / size[1])
    if k <= 0:
        return None
    w, h = max(1, int(size[0] * k)), max(1, int(size[1] * k))
    return x0 + (x1 - x0 - w) // 2, y0 + (y1 - y0 - h) // 2, w, h


def fit_box(path, box) -> list | None:
    """box 안에 _paste_fit 으로 넣으면 그림이 실제로 차지하는 자리 [x0, y0, x1, y1]. 그림이 없거나 열지 못하면 None.
    지시선이 사진 칸의 빈 곳이 아니라 보이는 그림에 닿게 쓴다(2026-12-03 사용자 점검)."""
    if path is None:
        return None
    try:
        with Image.open(path) as src:                  # 머리만 읽어 크기를 안다
            size = src.size
    except OSError:
        return None
    r = _fit_rect(size, box)
    return None if r is None else [r[0], r[1], r[0] + r[2], r[1] + r[3]]


def picture_of(prj: Project, col: dict, ref: str):
    """그림 경로: 마스터 설비는 마스터의 그림, 자유 글자(침지조 등)는 collection.json 의 pictures. 없으면 None."""
    from pathlib import Path

    e = resolve(prj, ref)
    if e is not None:
        return prj.image_path(e)
    rel = (col.get("pictures") or {}).get(ref)
    if not rel:
        return None
    # 고객사 폴더 안의 상대 경로만(2026-12-02 전사 점검: 절대 경로·'..' 경로를 그대로 돌려줘 PC 의 다른 파일이 그림으로 읽혔다)
    if not _inside_rel(rel):
        return None
    p = Path(rel)
    return p if prj.base_dir is None else prj.base_dir / p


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
def qty_text(n_new: int, n_existing: int) -> str:
    """그림 속 설비 수량 표기(2026-11-30 팀장님 시연 회의 조치, 사용자 결정: 앞의 x 없이). 신규는 숫자 그대로, 기존은 괄호로 옆에 붙인다.
    신규 4·기존 2 → "4(2)", 기존만 2 → "(2)", 신규만 4 → "4". 모두 합쳐 1대 이하이면 붙이지 않는다(이전 " x2" 와 같은 조건).
    HW 구성도·PPT 내보내기가 같은 표기를 쓴다."""
    if n_new + n_existing <= 1:
        return ""
    return (str(n_new) if n_new else "") + (f"({n_existing})" if n_existing else "")


def _qty_suffix(e) -> str:
    """설비 이름 뒤의 수량(" 4(2)"). 기준정보의 신규·기존 합계로 적는다."""
    t = qty_text(e.new_total, e.existing_total) if e is not None else ""
    return " " + t if t else ""


def render_hw(prj: Project, col: dict, color: str | None = None, width: int = 2400, stretch: float = 1.0,
              offsets: dict | None = None, layout_w: float | None = None) -> Image.Image:
    """2.1 HW 구성도를 그린다(흰 바탕 RGB, 라인 묶음 양식, hw_diagram.py). 높이는 내용에 맞춘다.

    stretch: 세로 간격의 배율(1 이상). 문서의 세로로 긴 그림 틀을 채울 때 쓴다(render_hw_fit).
    offsets: 상자 위치 조정(hw_layout.json). 없으면 업체 폴더의 파일을 쓴다.
    """
    from hw_diagram import render
    return render(prj, col, color, width, stretch, offsets, layout_w=layout_w)


STRETCH_MAX = 3.0
NATURAL_W = 2400              # HW 구성도·표준연계가 쓰는 좌표 단위의 본문 너비(hw_diagram.W)
NARROW_BOOST = 1.3            # 본문보다 좁게 그린 그림(표준연계 한 열)을 문서에서 키우는 배율(양식 예시 56mm, 그대로면 62mm)


def trim_white(im: Image.Image, pad: int = 24) -> Image.Image:
    """그림 둘레의 흰 여백을 잘라 낸다(내용 둘레에 pad 만큼 남긴다). 내용이 없으면 그대로."""
    from PIL import ImageChops
    rgb = im.convert("RGB")
    box = ImageChops.difference(rgb, Image.new("RGB", rgb.size, "white")).getbbox()
    if not box:
        return rgb
    x0, y0, x1, y1 = box
    return rgb.crop((max(0, x0 - pad), max(0, y0 - pad), min(rgb.width, x1 + pad), min(rgb.height, y1 + pad)))


def fit_scale(size: tuple[int, int], ratio: float) -> float:
    """그림(size)을 너비 1·높이 ratio 의 문서 칸에 넣을 때의 배율(클수록 글자가 크게 보인다)."""
    return min(1 / size[0], ratio / size[1])


FIT_ROWS = range(1, 7)        # 문서 칸 비율에 맞출 때 그려 보는 한 줄 칸 수


def render_hw_fit(prj: Project, col: dict, ratio: float | None, color: str | None = None) -> Image.Image:
    """문서의 그림 칸(세로/가로 비율 ratio)에 맞춰 HW 구성도를 그린다(사업계획서에 넣는 그림, columns).

    2026-11-30 시연 회의 조치(그림이 가로로 길어지면 문서 칸에서 줄어 글자가 안 보인다): 문서 칸의 비율을 기준으로 배치와 크기를 잡는다.
    - 그 그림의 한 줄 칸 수를 정하지 않았고 위치 조정도 없으면, 칸 수를 1~6 으로 그려 보고 문서 칸 안에서 가장 크게 보이는 배치를 고른다.
    - 그림 둘레의 흰 여백(그림 너비 2400 기준으로 남는 양옆 등)은 잘라 낸다(trim_white). 내용이 칸에 꽉 차게 넣어진다.
    - 칸이 내용보다 세로로 길면 세로 간격과 대상 설비 상자를 늘려(stretch, 최대 STRETCH_MAX 배) 위아래 빈 공간을 줄인다.
      높이는 stretch 에 거의 비례해 늘므로, 1배와 2배로 그려 본 높이 차이로 필요한 배율을 정한다.
    HW 구성도에서 상자를 옮겼으면(hw_layout.json) 칸 수를 바꾸거나 늘리지 않고 작업판과 같은 배치를 그린다(여백만 자른다). 옮긴 거리는
    작업판 배치에서 잰 값이라, 다른 배치에 더하면 모양이 달라진다(2026-11-25 풀잎라인: TCP-IP 선이 아래 줄 청소기 틀을 가로질렀다).
    도면에서 둔 메모(notes 의 그 그림 pos)가 있어도 같다: 메모 자리는 작업판 배치의 좌표라 다른 배치에서는 메모만 제자리에 남았다(2026-12-02 점검).
    남는 칸은 흰색으로 채운다(layout.fit_into).
    """
    from hw_diagram import active_pins, figure_mode, load_offsets
    mode = figure_mode(col)
    moved = bool(load_offsets(prj.base_dir, mode)) or any((n.get("pos") or {}).get(mode) for n in col.get("notes") or [])
    moved = moved or active_pins(prj.base_dir, mode) is not None   # 좌표 방식('수정2') 배치를 쓰는 그림은 그 배치 그대로(render 가 좌표로 그린다)
    key = "process_per_row" if mode == "process" else "per_row"
    lw = None
    base0 = trim_white(render_hw(prj, col, color))
    if ratio and abs(base0.height / base0.width - ratio) <= ratio * 0.01:
        # 지금 배치가 이미 칸 비율과 같다(이 도구가 그려 넣은 그림의 칸). 다시 고르면 같은 내용도 다른 그림이 되어 "다시 그린 그림"으로
        # 기록된다(2026-11-30: 양식 초안 뒤 첫 반영에서 칸 수를 다시 골랐다)
        return base0
    if ratio and not moved and not col.get(key):
        # 칸 수마다 그 칸 수에 맞는 너비로 그린다(열 너비 640, 연결 기기 열 포함). 너비 2400 에 적은 칸을 그리면 양옆이 비어 글자가 작아진다
        office = bool(col.get("office"))
        tries = []
        for k in FIT_ROWS:
            w_k = max(1400.0, min(2400.0, 2 * 50 + k * 640 + (k - 1) * 24 + (260 + 130 if office else 0)))
            c = dict(col, **{key: k})
            tries.append((c, w_k, trim_white(render_hw(prj, c, color, layout_w=w_k))))
        col, lw, base = max(tries, key=lambda t: fit_scale(t[2].size, ratio))
    else:
        base = base0
    if not ratio or base.height / base.width >= ratio or moved:
        return base
    if ratio * base.width - base.height < 3:
        # 틀이 한두 화소만 더 길다: 양식 초안에서 그린 그림을 쪽 크기로 줄이며 생긴 반올림이다. 늘려 그리면 내용이 같은 그림도
        # 화소가 달라져, 초안 뒤 처음 하는 반영에서 "다시 그린 그림"으로 기록됐다(2026-11-25)
        return base
    grow = trim_white(render_hw(prj, col, color, stretch=2.0, layout_w=lw)).height - base.height
    if grow <= 0:
        return base
    stretch = min(STRETCH_MAX, 1 + (ratio * base.width - base.height) / grow)
    return trim_white(render_hw(prj, col, color, stretch=stretch, layout_w=lw))


# ---------- 문서의 그림 교체 ----------
def _replace_picture(doc, tag: str, heading: str, make, note: str, slot: int = 0, hit=None, grow: bool = False,
                     natural_w: int | None = None, keep_px: bool = False) -> str:
    """표시(tag)가 있는 그림, 없으면 heading 절의 자동 생성 표시가 없는 첫 그림을 바꾼다. 기존 그림의 픽셀 크기(비율)를 유지한다.

    make(size): 기존 그림의 (너비, 높이)를 받아 새 그림을 돌려준다(틀 비율에 맞춰 그릴 수 있게).
    slot: 도면이 여러 개일 때 몇 번째 도면의 그림인지(0부터, HwpxDoc.slot_picture).
    keep_px: 올린 그림(2026-12-04 사용자 요청: 화질). 기존 그림의 화소 크기로 줄이지 않고 틀 비율만 맞추며(layout.fit_keep),
      JPEG 자리는 높은 품질로 저장한다(layout.encode_picture). 양식 초안(grow)에서도 줄이지 않고(layout.keep_size), 해상도 정보를
      UPLOAD_DPI 로 적어 한글 PDF 에서도 화소가 줄지 않게 한다(2026-12-07 사용자 요청: 올린 그림의 화질 유지).
    """
    from hwpx_doc import set_picture_tag
    from layout import encode_picture, fit_into, fit_keep, keep_size, shrink_for_page

    hit = hit or doc.slot_picture(tag, heading, slot)
    if hit is None:
        raise ValueError(f"'{heading}' 다음의 그림을 찾지 못했습니다" if slot == 0 else f"'{heading}' 절에 {slot + 1}번째 도면을 넣을 그림이 없습니다")
    pic, ref, href, tag, how = hit
    with Image.open(io.BytesIO(doc.data[href])) as old:
        size, fmt = old.size, (old.format or "PNG")
    buf = io.BytesIO()
    # grow(양식 초안): 틀 비율에 맞추지 않고 그린 그대로 넣은 뒤 틀을 본문 너비로 키운다(HwpxDoc.grow_picture)
    if grow:
        new = (keep_size if keep_px else shrink_for_page)(make(None))
    else:
        new = (fit_keep if keep_px else fit_into)(make(size), size)
    if keep_px:
        doc.replace_bin(href, encode_picture(new, fmt), dpi=UPLOAD_DPI)
    else:
        new.save(buf, format=fmt)
        doc.replace_bin(href, buf.getvalue())
    set_picture_tag(pic, tag, note)
    # natural_w: 본문 너비에 해당하는 그림 화소 너비. 그보다 좁게 그린 그림(표준연계 한 열 880)은 그 비율의 NARROW_BOOST 배까지만 키운다
    ratio = min(1.0, NARROW_BOOST * new.width / natural_w) if natural_w else 1.0
    if grow and doc.grow_picture(pic, new.size, width_ratio=ratio) is not None:
        size = new.size
    return f"{ref} {href} {size[0]}x{size[1]}, 찾은 방법: {how}"


HW_NOTE = "수집 구성(collection.json)으로 자동 생성한 HW 구성도입니다. 이 줄을 지우지 마십시오."
SPLIT_LONG = 1.6        # 자리가 하나인데 그림(세로/가로)이 틀 비율의 이만큼보다 길고
SPLIT_MIN_RATIO = 1.3   # 세로가 가로의 이만큼보다 길면 둘로 잘라 둘째 장을 새로 넣는다
SPLIT_PAGE = 0.85       # 새로 넣는 둘째 장의 높이 상한(본문 높이에 대한 비율)


def cut_rows(im: Image.Image, weights: list[float]) -> list[int]:
    """그림을 weights 비율의 높이로 나눌 가로 자리(위에서부터 화소). 목표 자리의 위아래 1/5 안에서 그린 것이 가장 적은 줄을 고른다
    (상자 한가운데를 가르지 않고 상자 사이 빈 곳이나 연결선만 지나는 줄). 같으면 목표에 가까운 줄."""
    gray = im.convert("L")
    w, h = gray.size
    px = gray.load()
    step = max(1, w // 600)                                    # 넓은 그림은 몇 화소씩 건너 센다
    ink = [sum(1 for x in range(0, w, step) if px[x, y] < 235) for y in range(h)]
    band = max(1, h // 200)                                    # 줄 하나가 아니라 위아래 몇 줄을 함께 본다(가로선 바로 위를 피함)
    total, acc, out = sum(weights), 0.0, []
    for wt in weights[:-1]:
        acc += wt
        target = int(h * acc / total)
        span = max(1, int(h * wt / total / 5))
        lo, hi = max(band + 1, target - span), min(h - band - 1, target + span)
        best = min(range(lo, hi + 1) if lo <= hi else [target],
                   key=lambda y: (sum(ink[max(0, y - band):y + band + 1]), abs(y - target)))
        out.append(best)
    return out


def split_picture(im: Image.Image, weights: list[float]) -> list[Image.Image]:
    """그림을 weights 비율의 높이로 잘라(cut_rows) 위에서부터 차례로 돌려준다. 조각마다 위아래 흰 여백은 잘라 낸다(너비는 그대로)."""
    from PIL import ImageChops
    rgb = im.convert("RGB")
    ys = [0, *cut_rows(rgb, weights), rgb.height]
    parts = []
    for y0, y1 in zip(ys, ys[1:]):
        part = rgb.crop((0, y0, rgb.width, y1))
        box = ImageChops.difference(part, Image.new("RGB", part.size, "white")).getbbox()
        if box:
            part = part.crop((0, max(0, box[1] - 24), part.width, min(part.height, box[3] + 24)))
        parts.append(part)
    return parts


def apply_hw(doc, prj: Project, col: dict, color: str | None = None, heading: str = "HW 구성도", hit=None,
             grow: bool = False, exclude: set | None = None) -> str:
    """문서의 2.1 HW 구성도 그림을 수집 구성으로 다시 그려 바꾼다(그림 틀 비율에 맞춰 세로 간격을 늘린다).

    hit: 미리 정한 자리(문서 반영 계획에서 정한 그림). 없으면 여기서 찾는다.
    그림 메뉴에서 올린 그림이 있으면 그리지 않고 그 그림을 넣는다(figure_upload, 2026-12-04).
    여러 장(2026-12-04 사용자 요청, 담꽃 v3.1): 문서가 HW 구성도를 여러 그림으로 나눠 두었으면(HwpxDoc.continued_pictures) 새 그림을
    그 틀들의 비율대로 잘라(split_picture) 차례로 넣는다. 자리가 하나인데 그림이 틀보다 아주 길면(SPLIT_LONG) 가운데에서 둘로 잘라
    첫 장은 그 자리에, 둘째 장은 바로 뒤 문단에 새 그림(표시 bpa:hw#2)으로 넣는다. exclude: 다른 항목의 자리로 정한 그림 파일.
    """
    up = uploaded("hw", prj.base_dir)
    note = UPLOAD_NOTE if up else HW_NOTE
    tail = f", {up[1]}" if up else ""
    if grow:                                     # 양식 초안: 그린 그대로 넣고 틀을 키운다(나누지 않는다)
        make = (lambda size: up[0]) if up else (lambda size: render_hw_fit(prj, col, None, color))
        return _replace_picture(doc, HW_TAG, heading, make, note, hit=hit, grow=True, keep_px=bool(up)) + tail
    hit = hit or doc.slot_picture(HW_TAG, heading, 0)
    if hit is None:
        raise ValueError(f"'{heading}' 다음의 그림을 찾지 못했습니다")
    slots = [hit, *doc.continued_pictures(HW_TAG, heading, hit[0], exclude)]
    sizes = []
    for s in slots:
        with Image.open(io.BytesIO(doc.data[s[2]])) as old:
            sizes.append((old.size, old.format or "PNG"))
    ratios = [sz[1] / sz[0] for sz, _ in sizes]
    im = up[0] if up else render_hw_fit(prj, col, sum(ratios), color)
    if len(slots) == 1:
        rc = im.height / im.width
        if not (rc > ratios[0] * SPLIT_LONG and rc > SPLIT_MIN_RATIO):
            return _replace_picture(doc, HW_TAG, heading, lambda size: im, note, hit=hit, keep_px=bool(up)) + tail
        top, bottom = split_picture(im, [1, 1])
        msg = _replace_picture(doc, HW_TAG, heading, lambda size: top, note, hit=hit, keep_px=bool(up))
        doc.add_picture_after(hit[0], _png(bottom), _frame_for(doc, hit[0], bottom), f"{HW_TAG}#2", note,
                              dpi=UPLOAD_DPI if up else PRINT_DPI)
        return msg + ", 그림이 길어 두 장으로 나눠 둘째 장을 바로 뒤에 넣음" + tail
    from hwpx_doc import set_picture_tag
    from layout import encode_picture, fit_into, fit_keep
    parts = split_picture(im, ratios)
    for (pic, ref, href, tag, how), part, (size, fmt) in zip(slots, parts, sizes):
        new = (fit_keep if up else fit_into)(part, size)
        if up:
            doc.replace_bin(href, encode_picture(new, fmt), dpi=UPLOAD_DPI)
        else:
            doc.replace_bin(href, _encode(new, fmt))
        set_picture_tag(pic, tag, note)
    first = slots[0]
    return f"{first[1]} {first[2]} {sizes[0][0][0]}x{sizes[0][0][1]}, 찾은 방법: {first[4]}, {len(slots)}장으로 나눠 넣음" + tail


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _encode(im: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format=fmt)
    return buf.getvalue()


def _frame_for(doc, pic, part: Image.Image) -> tuple[int, int]:
    """둘째 장 틀 크기(HWPUNIT): 첫 장 틀과 같은 너비, 세로는 그림 비율. 본문 높이의 SPLIT_PAGE 배를 넘으면 그만큼 줄인다."""
    from hwpx_doc import NS
    w = int(pic.find("hp:curSz", NS).get("width"))
    h = int(w * part.height / part.width)
    body = doc.body_size(pic)
    if body and h > body[1] * SPLIT_PAGE:
        w, h = int(w * body[1] * SPLIT_PAGE / h), int(body[1] * SPLIT_PAGE)
    return w, h


UPLOAD_NOTE = "그림 메뉴에서 올린 그림입니다(자동 그림으로 되돌리면 다시 그립니다). 이 줄을 지우지 마십시오."


def uploaded(key: str, pdir) -> tuple | None:
    """그림 메뉴에서 올린 그림(figure_upload)과 알림에 붙일 말. 없으면 None."""
    import figure_upload
    im = figure_upload.image(pdir, key) if pdir is not None else None
    return (im, figure_upload.doc_note(pdir, key)) if im is not None else None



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
    up = uploaded(f"collect:{drawing_id}", project_dir) if drawing_id else None    # 그림 메뉴에서 올린 그림(2026-12-04)
    if up:
        return _replace_picture(doc, COLLECT_TAG, heading or form_heading(doc, "collect"), lambda size: up[0], UPLOAD_NOTE,
                                hit=hit, grow=grow, keep_px=True) + f", {up[1]}"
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
