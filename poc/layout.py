"""설치 위치도: 도면 위 설비 배치 자료(layout.json)와 그림 생성.

layout.json (프로젝트 폴더에 둔다. 좌표는 도면 그림의 픽셀 단위)
{
  "drawing": "drawing.png",
  "zones": [{"process": "침지", "x": 455, "y": 228, "w": 90, "h": 125}],          (이전 판) 공정 구역. 기능은 없앴고 보존만 한다
  "items": [{"eq": "data_collector", "kind": "new", "x": 600, "y": 80,            설치 위치(번호 점의 가운데, 위치점)
             "cx": 600, "cy": -40,                                                 카드 위치(선택, 카드 방식). 없으면 설치 위치에 카드를 둔다
             "bends": [[600, 20], [640, 20]],                                      꺾이는 점(선택). 없으면 자동으로 꺾는다(auto_bends)
             "area": "g2"}],                                                       데이터 집계 포인트에서 직접 고른 집계 영역(선택): 수집 그룹 id, "-" 는 넣지 않음
                                                                                   (collect_diagram.assign). 없으면 거리 기준 자동
  "style": "dot",                                                                  표시 방식(선택): dot(숫자원만, 기본) | card(숫자+그림 카드, 위치점) | photo(설치 자리에 숫자+그림 카드, 지시선 없음)
  "leader": "dash",                                                                지시선 모양(선택, 카드 방식): dash(점선, 기본) | solid(직선)
  "card": 46,                                                                      표시 크기(선택). 카드 한 변·번호 점 크기의 기준. 없으면 자동 크기(auto_card)
  "fit": 22.5,                                                                     방 크기에 맞춘 표시 지름(선택, 도면 화소). 자동 배치가 정한다. 자동 크기는 이보다 크지 않다
  "margin": {"top": 60, "right": 0, "bottom": 90, "left": 0},                     (이전 판) 도면 둘레의 여백. 화면에서 바꾸지 않고, 있으면 그림 영역에 넣는다
  "elements": [{"type": "text", "x": 10, "y": -50, "size": 22, "text": "장비 설치 위치도"},     꾸밈 요소(선택): 글자
               {"type": "key", "x": 600, "y": -45, "size": 11},                                 색 설명 상자
               {"type": "list", "x": 10, "y": 545, "size": 11, "w": 800}]                       설치 장비 목록
}
- 좌표의 원점은 도면 그림의 왼쪽 위다. 여백에 놓인 것은 좌표가 음수이거나 도면 크기보다 크다.
- 설비·카드·요소는 도면 밖(화면의 기본 여백)에도 놓을 수 있다. 그림 영역은 도면(과 이전 판 여백)에서 시작해 놓인 것이 모두
  들어가도록 넓힌다(canvas_bounds).
- elements 가 없으면 색 설명 상자 하나를 왼쪽 위에 둔 것으로 본다(default_elements).
- 데이터 집계(2.7.1) 보기는 없앴다(2026-11-18). 이전 자료의 items[].group, system 요소, 요소의 only 는 읽을 때 지운다
  (only 가 collect 인 요소는 그 보기 전용이었으므로 요소째 지운다, upgrade_layout).
- 공정별 수량은 설비 마스터(설비 정보 창)가 정한다. 여기서는 놓은 수만 세어(counts) 마스터 합계와 비교한다(check_layout).
- 표시 방식: dot 은 설치 위치에 숫자원만 찍는다. card 는 "카드 포함" 설비(cx, cy 가 있음)를 숫자와 설비 그림이 든 카드로
  cx, cy 에 두고, 설치 위치(위치점, 색 사각형)까지 가로·세로로만 꺾이는 점선으로 잇는다(route_of). "카드 미포함" 설비(cx 없음)는
  카드 방식에서도 숫자원만 찍는다(has_card).
- 이전 판(2026-11-17까지)의 ax, ay(위치점)는 읽을 때 x, y 로 옮기고 그때의 x, y(카드 위치)는 cx, cy 로 옮긴다(upgrade_layout).
- 번호는 범례 순서(legend_items)와 같다. 색: 마스터의 신규·기존 장비 색(equipment.project_colors). 빨간색은 쓰지 않는다.
- 화면과 동작 규칙의 설계는 docs/layout_tool.md 를 본다.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from equipment import Project, atomic_write, project_colors
from legend import FONT_B, _center_text, _ink_on, legend_items

LAYOUT_TAG = "bpa:layout"
CARD = 46            # 설비 카드 한 변의 기본값(도면 픽셀). 다른 크기는 이 값에 대한 비율로 그린다
CARD_MIN, CARD_MAX = 20, 400
CARD_BASE_WIDTH = 825   # 기본 카드 크기가 알맞게 보이는 도면 너비
DOT_R = 13           # 번호 점의 반지름(카드 46 기준)
KINDS = ("new", "existing")
STYLES = ("dot", "card", "photo")           # 표시 방식: 숫자원만 | 숫자+그림 카드와 위치점(지시선) | 설치 자리에 숫자+그림 카드(2026-11-24)
DEFAULT_STYLE = "dot"
LEADERS = ("dash", "solid")                 # 지시선 모양: 점선 | 직선(2026-11-20 사용자 요청)
DEFAULT_LEADER = "dash"
BENDS_MAX = 20
FONT_R = "C:/Windows/Fonts/malgun.ttf"
ELEMENT_TYPES = ("text", "key", "list")     # 꾸밈 요소: 글자(제목 등), 색 설명 상자, 설치 장비 목록
ELEMENT_SCALE = 3                           # 요소를 그리는 배율. 화면에 보여 주는 요소 그림과 최종 그림이 같은 배율을 쓴다
KEY_LABELS = ("신규도입장비", "기존 장비")   # 범례 그림(legend.py)과 같은 문구
LIST_TITLE = "설치 장비 목록"
MARGIN_KEYS = ("top", "right", "bottom", "left")
MARGIN_MAX, ELEMENTS_MAX = 5000, 30
SIZE_MIN, SIZE_MAX = 6, 300


def margins(layout: dict) -> tuple[int, int, int, int]:
    """도면 둘레의 여백 (위, 오른쪽, 아래, 왼쪽). 도면 픽셀 단위."""
    m = layout.get("margin") or {}
    return tuple(int(m.get(k) or 0) for k in MARGIN_KEYS)


def default_elements(card: int) -> list[dict]:
    """꾸밈 요소를 정하지 않았을 때의 값: 색 설명 상자를 도면 왼쪽 위에 둔다."""
    u = card / CARD
    return [{"type": "key", "x": round(6 * u), "y": round(6 * u), "size": round(11 * u)}]


def elements_of(layout: dict, drawing_width: int | None = None) -> list[dict]:
    els = layout.get("elements")
    return els if els is not None else default_elements(card_size(layout, drawing_width))


def card_size(layout: dict, drawing_width: int | None = None) -> int:
    """설비 카드 한 변(도면 픽셀). layout 에 card 가 없으면 자동 크기(auto_card)."""
    c = layout.get("card")
    if isinstance(c, (int, float)) and CARD_MIN <= c <= CARD_MAX:
        return int(round(c))
    return auto_card(layout, drawing_width)


def base_card(drawing_width: int | None = None) -> int:
    """도면 너비에 비례한 표시 크기(작은 도면은 기본값 46)."""
    if drawing_width:
        return max(CARD, min(CARD_MAX, round(drawing_width * CARD / CARD_BASE_WIDTH)))
    return CARD


def marker_size(style: str, card: float) -> float:
    """설치 자리에 그리는 표시의 지름: 번호+사진(photo)은 카드 한 변, 번호 표시·카드 방식은 번호 원 지름(방 안 간격의 기준, room_find.point_gap)."""
    return float(card) if style == "photo" else 2 * DOT_R * float(card) / CARD


def auto_card(layout: dict, drawing_width: int | None = None) -> int:
    """화면의 '자동' 크기(2026-11-27 사용자 요청: 방 크기에 맞춘다). 도면 너비에 비례한 크기에서 시작해, 자동 배치가 방 크기에 맞춰
    정한 표시 지름(fit)이 있으면 지금 표시 방식으로 그 지름이 되는 크기보다 크지 않게 한다(CARD_MIN 아래로는 줄이지 않는다)."""
    base = base_card(drawing_width)
    fit = layout.get("fit")
    if not (isinstance(fit, (int, float)) and fit > 0):
        return base
    per = marker_size(style_of(layout), CARD) / CARD          # 카드 크기 1 당 표시 지름
    return int(round(max(CARD_MIN, min(base, fit / per))))


def point_of(item: dict) -> tuple[float, float]:
    """설비의 설치 위치(번호 점의 가운데, 카드 방식의 위치점)."""
    return item["x"], item["y"]


def style_of(layout: dict) -> str:
    return layout.get("style") if layout.get("style") in STYLES else DEFAULT_STYLE


def leader_of(layout: dict) -> str:
    """지시선 모양: dash(점선, 기본) | solid(직선)."""
    return layout.get("leader") if layout.get("leader") in LEADERS else DEFAULT_LEADER


def has_card(layout: dict, item: dict) -> bool:
    """카드를 그리는 설비인지: 카드 방식이고 카드 포함(cx 있음). 아니면 숫자원만 그린다."""
    return style_of(layout) == "card" and item.get("cx") is not None


def shows_card(layout: dict, item: dict) -> bool:
    """카드(숫자+그림)를 그리는지: 번호+사진(photo)은 모든 설비, 번호+사진(지시선)(card)은 카드 포함 설비."""
    return style_of(layout) == "photo" or has_card(layout, item)


def card_at(layout: dict, item: dict) -> tuple[float, float]:
    """카드를 그리는 자리: photo 는 설치 위치 그 자리(지시선 없음), card 는 카드 위치(card_center)."""
    return point_of(item) if style_of(layout) == "photo" else card_center(item)


def card_center(item: dict) -> tuple[float, float]:
    """카드의 가운데. 카드를 포함하지 않았으면(cx 없음) 설치 위치."""
    return (item["cx"], item["cy"]) if item.get("cx") is not None else (item["x"], item["y"])


def auto_bends(item: dict) -> list[list[float]]:
    """카드에서 위치점까지 자동으로 꺾는 점: 세로로 내려가 가운데 높이에서 가로로 간 뒤 다시 세로로 간다.

    카드와 위치점이 같은 세로줄에 있으면 꺾지 않는다. 화면(ui/src/legacy/01_state.js 의 autoBends)과 같은 규칙이다.
    """
    (cx, cy), (x, y) = card_center(item), point_of(item)
    if cx == x:
        return []
    m = round((cy + y) / 2)
    return [[cx, m], [x, m]]


def route_of(item: dict) -> list[list[float]]:
    """카드 가운데 -> 꺾이는 점들 -> 위치점. 꺾이는 점을 정했으면(bends) 그것을, 아니면 auto_bends 를 쓴다."""
    bends = item.get("bends")
    return [list(card_center(item)), *[list(b) for b in (bends if bends is not None else auto_bends(item))], list(point_of(item))]


def upgrade_layout(layout: dict) -> dict:
    """이전 판의 배치 자료를 지금 형식으로 바꾼다(drop_anchors). 모르는 표시 방식 값은 지운다.

    데이터 집계 보기의 흔적(items[].group, system 요소, only 가 collect 인 요소, 요소의 only)도 지운다.
    """
    drop_anchors(layout)
    drop_collect_view(layout)
    if "style" in layout and layout["style"] not in STYLES:
        layout.pop("style")
    if "leader" in layout and layout["leader"] not in LEADERS:
        layout.pop("leader")
    return layout


def drop_collect_view(layout: dict) -> None:
    """없앤 데이터 집계(2.7.1) 보기의 흔적을 지운다: items[].group, system 요소, only 가 collect 인 요소, 요소의 only."""
    for it in layout.get("items", []):
        if isinstance(it, dict):
            it.pop("group", None)
    if isinstance(layout.get("elements"), list):
        layout["elements"] = [e for e in layout["elements"]
                              if not (isinstance(e, dict) and (e.get("type") == "system" or e.get("only") == "collect"))]
        for e in layout["elements"]:
            if isinstance(e, dict):
                e.pop("only", None)


def drop_anchors(layout: dict) -> int:
    """이전 판의 위치점(ax, ay)을 지금 형식으로 옮긴다. 옮긴 설비 수를 돌려준다.

    이전 판은 x, y 가 카드 위치, ax, ay 가 위치점(설치 위치)이었다. 지금은 x, y 가 설치 위치이고 카드 위치는 cx, cy 다.
    그래서 x, y -> cx, cy, ax, ay -> x, y 로 옮긴다. 설치 위치와 카드 자리가 모두 그대로 남는다.
    """
    moved = 0
    for it in layout.get("items", []):
        ax, ay = it.pop("ax", None), it.pop("ay", None)
        if isinstance(ax, (int, float)) and isinstance(ay, (int, float)):
            if it.get("cx") is None:
                it["cx"], it["cy"] = it["x"], it["y"]
            it["x"], it["y"] = ax, ay
            moved += 1
    return moved


def content_boxes(prj: Project, layout: dict, drawing_width: int | None, color: str | None = None) -> list[tuple]:
    """그림에 들어가는 것들의 상자 [(x0, y0, x1, y1)] (도면 좌표). 화면(ui/src/legacy/01_state.js 의 contentBoxes)과 같은 규칙이다.

    숫자원 방식은 숫자원, 카드 방식은 카드(왼쪽 위 숫자원 포함)와 떼어 둔 카드의 선·위치점, 꾸밈 요소.
    """
    card = card_size(layout, drawing_width)
    u = card / CARD
    ids = {e.id for e in legend_items(prj)}
    items = [it for it in layout.get("items", []) if it.get("eq") in ids]
    out: list[tuple] = []
    r, h = (DOT_R + 1) * u, card / 2
    for it in items:
        if not shows_card(layout, it):
            x, y = point_of(it)
            out.append((x - r, y - r, x + r, y + r))
            continue
        cx, cy = card_at(layout, it)
        out.append((cx - h - 2 * u, cy - h - 2 * u, cx + h, cy + h))           # 왼쪽 위 숫자원이 카드 밖으로 2u 나온다
        if style_of(layout) == "card":                                            # 지시선과 위치점(photo 는 없다)
            out += [(x - 7 * u, y - 7 * u, x + 7 * u, y + 7 * u) for x, y in route_of(it)]
    for el, box in zip(elements_of(layout, drawing_width), element_boxes(prj, layout, drawing_width, color)):
        out.append((el["x"], el["y"], el["x"] + box["w"], el["y"] + box["h"]))
    return out


def canvas_bounds(prj: Project, layout: dict, size: tuple[int, int], color: str | None = None) -> list[int]:
    """그림 영역 [x0, y0, x1, y1] (도면 좌표). 도면과 여백이 기본이고, 그 밖으로 나간 것이 있으면 그쪽을 넓힌다.

    넓힐 때는 나간 것의 끝에서 표시 크기의 8/46 만큼 더 둔다. 화면(canvasBounds)과 같은 규칙이라 화면의 흰 영역이 곧 그림이다.
    """
    w, h = size
    top, right, bottom, left = margins(layout)
    base = [-left, -top, w + right, h + bottom]
    pad = 8 * card_size(layout, w) / CARD
    x0, y0, x1, y1 = base
    for a, b, c, d in content_boxes(prj, layout, w, color):
        if a < base[0]:
            x0 = min(x0, a - pad)
        if b < base[1]:
            y0 = min(y0, b - pad)
        if c > base[2]:
            x1 = max(x1, c + pad)
        if d > base[3]:
            y1 = max(y1, d + pad)
    return [math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)]


def load_layout(project_dir: str | Path, file: str = "layout.json") -> dict:
    """도면 하나의 배치를 읽는다. file: 업체 폴더 기준 배치 파일(첫 도면은 layout.json, 그 밖에는 layouts/<id>.json)."""
    p = Path(project_dir) / file
    if p.exists():
        # 이전 자료의 위치점·표시 방식은 지금 형식으로 바꾼다(다음 저장 때 파일에서도 빠진다)
        return upgrade_layout(json.loads(p.read_text(encoding="utf-8")))
    return {"drawing": "drawing.png" if file == "layout.json" else "", "zones": [], "items": []}


def save_layout(project_dir: str | Path, layout: dict, file: str = "layout.json") -> None:
    path = Path(project_dir) / file
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(layout, ensure_ascii=False, indent=2))


def validate_layout(layout: dict, prj: Project) -> list[str]:
    """형식 오류 목록(없으면 빈 목록). 화면에서 받은 자료를 저장하기 전에 확인한다."""
    errs = []
    ids = {e.id for e in legend_items(prj)}
    for i, z in enumerate(layout.get("zones", [])):     # 이전 판의 공정 구역: 쓰지 않고 보존만 하므로 공정 이름은 확인하지 않는다
        if not all(isinstance(z.get(k), (int, float)) for k in ("x", "y", "w", "h")) or z["w"] <= 0 or z["h"] <= 0:
            errs.append(f"구역 {i + 1}: 좌표가 올바르지 않습니다")
    for i, it in enumerate(layout.get("items", [])):
        if it.get("eq") not in ids:
            errs.append(f"설비 {i + 1}: 기준정보에 없거나 범례에서 제외한 설비입니다({it.get('eq')})")
        if it.get("kind") not in KINDS:
            errs.append(f"설비 {i + 1}: 구분은 new 또는 existing 이어야 합니다")
        if not all(isinstance(it.get(k), (int, float)) for k in ("x", "y")):
            errs.append(f"설비 {i + 1}: 좌표가 올바르지 않습니다")
        if (it.get("cx") is None) != (it.get("cy") is None) or any(
                it.get(k) is not None and not isinstance(it[k], (int, float)) for k in ("cx", "cy")):
            errs.append(f"설비 {i + 1}: 카드 위치가 올바르지 않습니다")
        if it.get("nocard") not in (None, True):
            errs.append(f"설비 {i + 1}: 카드 미포함 표시(nocard)가 올바르지 않습니다")
        # hidden_card: "사진 숨김" 때 기억한 카드 자리 {dx, dy, bends?}(설치 지점에 대한 상대 위치, 2026-11-26). "사진 표시"가 되살린다
        hc = it.get("hidden_card")
        if hc is not None and not (isinstance(hc, dict) and all(isinstance(hc.get(k), (int, float)) for k in ("dx", "dy")) and (
                hc.get("bends") is None or (isinstance(hc["bends"], list) and len(hc["bends"]) <= BENDS_MAX and all(
                    isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in hc["bends"])))):
            errs.append(f"설비 {i + 1}: 숨긴 이미지 자리(hidden_card)가 올바르지 않습니다")
        if it.get("area") is not None and not (isinstance(it["area"], str) and 0 < len(it["area"]) <= 40):
            errs.append(f"설비 {i + 1}: 집계 영역(area)이 올바르지 않습니다")
        b = it.get("bends")
        if b is not None and not (isinstance(b, list) and len(b) <= BENDS_MAX and all(
                isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in b)):
            errs.append(f"설비 {i + 1}: 꺾이는 점이 올바르지 않습니다({BENDS_MAX}개까지)")
    if layout.get("style") is not None and layout["style"] not in STYLES:
        errs.append("표시 방식은 dot 또는 card 이어야 합니다")
    if layout.get("leader") is not None and layout["leader"] not in LEADERS:
        errs.append("지시선 모양은 dash 또는 solid 이어야 합니다")
    c = layout.get("card")
    if c is not None and not (isinstance(c, (int, float)) and CARD_MIN <= c <= CARD_MAX):
        errs.append(f"카드 크기는 {CARD_MIN} 이상 {CARD_MAX} 이하여야 합니다")
    f = layout.get("fit")
    if f is not None and not (isinstance(f, (int, float)) and 0 < f <= CARD_MAX):
        errs.append(f"방 크기에 맞춘 표시 지름은 0 보다 크고 {CARD_MAX} 이하여야 합니다")
    m = layout.get("margin")
    if m is not None and not (isinstance(m, dict) and all(isinstance(m.get(k, 0), (int, float)) and 0 <= m.get(k, 0) <= MARGIN_MAX
                                                          for k in MARGIN_KEYS)):
        errs.append(f"여백은 0 이상 {MARGIN_MAX} 이하여야 합니다")
    els = layout.get("elements")
    if els is not None:
        if not isinstance(els, list) or len(els) > ELEMENTS_MAX:
            errs.append(f"요소는 {ELEMENTS_MAX}개까지 둘 수 있습니다")
            return errs
        for i, e in enumerate(els):
            if not isinstance(e, dict) or e.get("type") not in ELEMENT_TYPES:
                errs.append(f"요소 {i + 1}: 종류는 text, key, list 중 하나여야 합니다")
                continue
            if not all(isinstance(e.get(k), (int, float)) for k in ("x", "y")):
                errs.append(f"요소 {i + 1}: 좌표가 올바르지 않습니다")
            if not (isinstance(e.get("size"), (int, float)) and SIZE_MIN <= e["size"] <= SIZE_MAX):
                errs.append(f"요소 {i + 1}: 글자 크기는 {SIZE_MIN} 이상 {SIZE_MAX} 이하여야 합니다")
            if not isinstance(e.get("text", ""), str) or len(e.get("text", "")) > 200:
                errs.append(f"요소 {i + 1}: 글자는 200자 이내여야 합니다")
            if e["type"] == "list" and not (isinstance(e.get("w"), (int, float)) and 50 <= e["w"] <= 20000):
                errs.append(f"요소 {i + 1}: 목록의 너비가 올바르지 않습니다")
    return errs


def counts(layout: dict | list[dict]) -> dict[str, dict[str, int]]:
    """배치에 놓인 수: {설비 id: {"new": 수, "existing": 수}}. 도면이 여러 개면 배치 목록을 받아 합친다."""
    out: dict[str, dict[str, int]] = {}
    for lay in layout if isinstance(layout, list) else [layout]:
        for it in lay.get("items", []):
            c = out.setdefault(it["eq"], {"new": 0, "existing": 0})
            c[it["kind"]] = c.get(it["kind"], 0) + 1
    return out


def check_layout(prj: Project, layout: dict | list[dict]) -> list[str]:
    """배치에 놓인 수와 마스터 수량(신규·기존 합계)의 차이를 알린다. 도면이 여러 개면 배치 목록을 받아 합쳐 비교한다.

    공정은 배치로 정하지 않는다(공정 구역 기능은 없앴다, 2026-11-18). 공정별 수량은 설비 정보 창에서 정한다.
    """
    out = []
    got = counts(layout)
    for e in legend_items(prj):                      # 범례에 넣는 설비만 도면에 놓는다
        have = got.get(e.id, {"new": 0, "existing": 0})
        for kind, label, want in (("new", "신규", e.new_total), ("existing", "기존", e.existing_total)):
            n = have.get(kind, 0)
            if n != want:
                # 기준(설비 표)을 앞에 둔다(2026-12-02 알림 점검: '배치 0대 / 기준정보 1대'는 읽기 어려웠다).
                # 뒤에 붙이던 할 일("n대를 더 배치하십시오")은 뺐다(2026-12-04 사용자 지시: 알림이 길다)
                out.append(f"{e.name}({label}): 설비 표는 {want}대인데 설치 위치도에는 {n}대입니다")
    return out


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _dashed_line(d: ImageDraw.ImageDraw, p0, p1, fill, width: int, dash: int) -> None:
    (x0, y0), (x1, y1) = p0, p1
    length = max(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5, 1)
    n = int(length // dash)
    for i in range(0, n + 1, 2):
        a, b = i * dash / length, min((i + 1) * dash / length, 1)
        d.line([(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)],
               fill=fill, width=width)


def _dashed_axis_line(d: ImageDraw.ImageDraw, p0, p1, fill, width: int, dash: int) -> None:
    """가로·세로 토막의 점선. 무늬(dash 만큼 긋고 dash 만큼 띄움)를 토막의 시작이 아니라 그림 좌표에 맞춘다.

    그래서 같은 줄 위에 겹친 토막(병합한 지시선)은 한 줄과 똑같이 그려진다. 화면(ui/src/legacy/04_drawing.js 의 drawLeader)과 같은 규칙이다.
    비스듬한 토막(이전 자료)은 전처럼 시작점부터 그린다.
    """
    (x0, y0), (x1, y1) = (int(round(v)) for v in p0), (int(round(v)) for v in p1)
    if x0 != x1 and y0 != y1:
        _dashed_line(d, p0, p1, fill, width, dash)
        return
    horiz = y0 == y1
    lo, hi = sorted((x0, x1) if horiz else (y0, y1))
    period = 2 * dash
    for s in range(lo - lo % period, hi + 1, period):
        a, b = max(s, lo), min(s + dash, hi)
        if b > a:
            d.line([(a, y0), (b, y0)] if horiz else [(x0, a), (x0, b)], fill=fill, width=width)


def _dashed_rect(d, box, fill, width, dash):
    x0, y0, x1, y1 = box
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        _dashed_line(d, a, b, fill, width, dash)


def _overlay(im: Image.Image, pic: Image.Image, x: int, y: int) -> None:
    """pic 을 im 의 (x, y) 에 겹쳐 그린다. 그림 밖으로 나가는 부분은 잘라 낸다."""
    x0, y0 = max(0, -x), max(0, -y)
    x1, y1 = min(pic.width, im.width - x), min(pic.height, im.height - y)
    if x1 > x0 and y1 > y0:
        im.alpha_composite(pic.crop((x0, y0, x1, y1)), (x + x0, y + y0))


def draw_element(prj: Project, el: dict, new_hex: str, old_hex: str, scale: int = ELEMENT_SCALE,
                 style: str = DEFAULT_STYLE) -> Image.Image:
    """꾸밈 요소 하나를 투명 바탕의 그림으로 그린다. 그림 크기 / scale 이 도면 위에서의 크기다.

    화면은 이 그림을 그대로 보여 주고, 최종 그림(render_layout)도 이 그림을 겹쳐 그린다. 그래서 화면과 그림이 같다.
    - text: 굵은 글자 한 줄(제목 등)
    - key : 색 설명 상자. 신규·기존 색의 표시(숫자원 방식은 점, 카드 방식은 점선 상자)와 문구
    - list: 설치 장비 목록. 범례 번호와 설비 명칭을 너비 w 안에서 줄을 바꿔 늘어놓는다
    """
    size = float(el.get("size") or 12) * scale
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    kind = el.get("type")
    if kind == "text":
        f = ImageFont.truetype(FONT_B, max(1, int(size)))
        text = el.get("text") or " "
        pad, line = int(size * 0.2), int(size * 1.4)
        im = Image.new("RGBA", (int(probe.textlength(text, font=f)) + 2 * pad, line + 2 * pad), (0, 0, 0, 0))
        _center_text(ImageDraw.Draw(im), (0, 0, im.width, im.height), text, f, "#1F1F1F")
        return im
    if kind == "key":
        f = ImageFont.truetype(FONT_B, max(1, int(size)))
        mark, gap, pad, between = int(size * 1.1), int(size * 0.45), int(size * 0.7), int(size * 1.1)
        mark_w = mark if style == "dot" else int(mark * 1.6)
        labels = list(zip(KEY_LABELS, (new_hex, old_hex)))
        widths = [int(probe.textlength(t, font=f)) for t, _ in labels]
        w = 2 * pad + sum(mark_w + gap + wl for wl in widths) + between * (len(labels) - 1)
        h = int(size * 2.2)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        line = max(1, int(size * 0.09))
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=int(size * 0.35), fill="#FFFFFF", outline="#7F7F7F", width=line)
        x, y0 = pad, (h - mark) // 2
        for (text, col), wl in zip(labels, widths):
            if style == "dot":
                d.ellipse([x, y0, x + mark, y0 + mark], fill=col)
            else:
                _dashed_rect(d, [x, y0, x + mark_w, y0 + mark], col, max(1, int(size * 0.16)), max(2, int(size * 0.3)))
            _center_text(d, (x + mark_w + gap, 0, x + mark_w + gap + wl, h), text, f, "#000000")
            x += mark_w + gap + wl + between
        return im
    if kind == "list":
        f_title = ImageFont.truetype(FONT_B, max(1, int(size * 1.15)))
        f_name = ImageFont.truetype(FONT_R, max(1, int(size)))
        f_no = ImageFont.truetype(FONT_B, max(1, int(size * 0.85)))
        width = max(1, int(float(el.get("w") or 600) * scale))
        title = el.get("text", LIST_TITLE)
        r, row_h, gap, between = size * 0.75, int(size * 2.3), int(size * 0.5), int(size * 1.6)
        y = int(size * 2.2) if title else 0
        x, placed = 0, []
        for n, e in enumerate(legend_items(prj), start=1):       # 번호와 색은 범례와 같다
            entry_w = int(2 * r) + gap + int(probe.textlength(e.name, font=f_name))
            if x and x + entry_w > width:
                x, y = 0, y + row_h
            placed.append((x, y, n, e))
            x += entry_w + between
        im = Image.new("RGBA", (width, y + row_h if placed else max(y, 1)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if title:
            d.text((0, int(size * 0.2)), title, font=f_title, fill="#1F1F1F")
        for x, y, n, e in placed:
            col = new_hex if e.new_total else old_hex
            cy = y + row_h / 2
            d.ellipse([x, cy - r, x + 2 * r, cy + r], fill=col)
            _center_text(d, (x, cy - r, x + 2 * r, cy + r), str(n), f_no, _ink_on(col))
            _center_text(d, (x + 2 * r + gap, y, x + 2 * r + gap + probe.textlength(e.name, font=f_name), y + row_h), e.name, f_name, "#1F1F1F")
        return im
    raise ValueError(f"모르는 요소 종류입니다: {kind}")


def element_boxes(prj: Project, layout: dict, drawing_width: int | None = None, color: str | None = None) -> list[dict]:
    """요소마다 도면 위에서의 크기와 식별 값: [{"w", "h", "sig"}].

    sig 는 그림 모양을 정하는 값(종류·글자·크기·너비·색·설비 목록)의 요약이다. 위치만 바뀌면
    sig 는 그대로다. 화면은 sig 가 같은 그림을 다시 받지 않는다.
    """
    new_hex, old_hex = project_colors(prj, color)
    style = style_of(layout)
    names = [(e.name, bool(e.new_total)) for e in legend_items(prj)]
    out = []
    for el in elements_of(layout, drawing_width):
        im = draw_element(prj, el, new_hex, old_hex, ELEMENT_SCALE, style)
        shape = {k: v for k, v in el.items() if k not in ("x", "y")}
        extra = names if el.get("type") == "list" else None
        key = json.dumps([shape, style if el.get("type") == "key" else "", new_hex, old_hex, extra], ensure_ascii=False, sort_keys=True)
        out.append({"w": round(im.width / ELEMENT_SCALE, 2), "h": round(im.height / ELEMENT_SCALE, 2),
                    "sig": hashlib.md5(key.encode("utf-8")).hexdigest()[:16]})
    return out


def render_layout(prj: Project, layout: dict, project_dir: str | Path, out_path: str | Path | None = None,
                  scale: int = 3, color: str | None = None, show_zones: bool = False, underlay=None,
                  draw_items: bool = True) -> Image.Image:
    """설치 위치도 그림을 만든다.

    scale 배로 키워 인쇄 품질을 확보한다(도면 좌표 x scale). 그림 영역은 canvas_bounds(도면과 여백, 그 밖에 놓인 것까지)다.
    그리는 순서: 흰 바탕, 도면, (구역), (underlay), 꾸밈 요소, 설비.
    배치 화면에 보이는 것과 같은 모양이 나온다(선택 표시는 화면에만 있다. 구역은 show_zones 일 때만 그린다).
    underlay(그림, at): 도면 위·설비 아래에 더 그릴 것(데이터 집계 영역, collect_diagram.py). at 은 도면 좌표 -> 그림 좌표.
    draw_items 가 거짓이면 설비 표시는 그리지 않는다(그림 영역은 그대로). 화면의 데이터 집계 포인트 탭은 설비를 화면에서 그려
    끄는 동안 바로 움직이게 한다(2026-11-24 사용자 요청).
    """
    new_hex, old_hex = project_colors(prj, color)
    with Image.open(Path(project_dir) / layout["drawing"]) as src:
        base = src.convert("RGB")
    s = scale
    bx0, by0, bx1, by1 = canvas_bounds(prj, layout, base.size, color)
    im = Image.new("RGBA", ((bx1 - bx0) * s, (by1 - by0) * s), (255, 255, 255, 255))
    im.paste(base.resize((base.width * s, base.height * s), Image.LANCZOS), (-bx0 * s, -by0 * s))
    d = ImageDraw.Draw(im)
    by_id = {e.id: e for e in legend_items(prj)}
    number = {e_id: i for i, e_id in enumerate(by_id, start=1)}

    def at(x: float, y: float) -> tuple[int, int]:      # 도면 좌표 -> 그림 좌표(그림 영역의 왼쪽 위가 원점)
        return int(round((x - bx0) * s)), int(round((y - by0) * s))

    card = card_size(layout, base.width)
    style = style_of(layout)
    u = s * card / CARD                              # 카드 크기에 맞춘 단위(기본 카드 46 을 기준으로 한 1픽셀)

    def px(v: float) -> int:
        return max(1, int(round(v * u)))

    if show_zones:
        f = ImageFont.truetype(FONT_B, px(11))
        for z in layout.get("zones", []):
            box = [*at(z["x"], z["y"]), *at(z["x"] + z["w"], z["y"] + z["h"])]
            _dashed_rect(d, box, "#7F7F7F", px(1), px(6))
            d.text((box[0] + px(3), box[1] + px(2)), z["process"], font=f, fill="#404040")
    if underlay is not None:
        underlay(im, at)
        d = ImageDraw.Draw(im)
    for el in elements_of(layout, base.width):       # 꾸밈 요소: 제목, 색 설명 상자, 설치 장비 목록
        _overlay(im, draw_element(prj, el, new_hex, old_hex, s, style), *at(el["x"], el["y"]))
    items = [(it, by_id[it["eq"]], new_hex if it["kind"] == "new" else old_hex) for it in layout.get("items", [])
             if it["eq"] in by_id and draw_items]
    dots = [t for t in items if not shows_card(layout, t[0])]
    cards = [t for t in items if shows_card(layout, t[0])]
    for it, e, col in dots:                          # 숫자원: 설치 위치에 번호만 찍는다(설비 그림은 범례에서 본다)
        (cx, cy), r = at(*point_of(it)), px(DOT_R)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col, outline="#FFFFFF", width=px(1.5))
        _center_text(d, (cx - r, cy - r, cx + r, cy + r), str(number.get(e.id, "?")),
                     ImageFont.truetype(FONT_B, int(r * 1.15)), _ink_on(col))
    if cards:                                        # 카드 포함: 꺾인 점선과 위치점을 먼저 그리고 카드를 그 위에 그린다
        solid = leader_of(layout) == "solid"
        for it, e, col in (cards if style == "card" else []):     # 번호+사진(photo)은 지시선·위치점 없이 카드만
            pts = [at(*p) for p in route_of(it)]
            if solid:                                # 직선: 꺾이는 곳이 끊기지 않게 한 번에 그린다
                d.line(pts, fill=col, width=px(2), joint="curve")
            else:
                for a, b in zip(pts, pts[1:]):       # 같은 줄 위에 겹친 지시선(병합)은 한 줄로 그려진다
                    _dashed_axis_line(d, a, b, col, px(2), px(5))
            ax, ay = pts[-1]
            d.rectangle([ax - px(6), ay - px(6), ax + px(6), ay + px(6)], fill=col, outline="#FFFFFF", width=px(1))
        half = px(CARD) // 2
        for it, e, col in cards:
            cx, cy = at(*card_at(layout, it))
            box = [cx - half, cy - half, cx + half, cy + half]
            d.rectangle(box, fill="#FFFFFF")
            _dashed_rect(d, box, col, px(2), px(4))
            if e.image:
                try:
                    with Image.open(prj.image_path(e)) as pic_src:
                        pic = pic_src.convert("RGBA")
                    m = px(CARD - 12)
                    k = min(m / pic.width, m / pic.height)
                    pic = pic.resize((max(1, int(pic.width * k)), max(1, int(pic.height * k))), Image.LANCZOS)
                    _overlay(im, pic, cx - pic.width // 2 + px(3), cy - pic.height // 2 + px(3))
                except OSError:
                    pass
            r = px(9)
            bx, by = box[0] + r - px(2), box[1] + r - px(2)
            d.ellipse([bx - r, by - r, bx + r, by + r], fill=col, outline="#FFFFFF", width=px(1))
            _center_text(d, (bx - r, by - r, bx + r, by + r), str(number.get(e.id, "?")),
                         ImageFont.truetype(FONT_B, int(r * 1.15)), _ink_on(col))
    out = im.convert("RGB")
    if out_path:
        out.save(out_path)
    return out


GROW_MAX = (2000, 2800)        # 양식 초안에서 그린 그대로 넣는 그림의 화소 상한(가로, 세로). A4 본문 너비에 300dpi 안팎


def shrink_for_page(im: Image.Image) -> Image.Image:
    """양식 초안에 그린 그대로 넣는 그림을 쪽에 맞는 화소 크기로 줄인다(비율 유지, 흰 바탕 RGB).
    도면 원본이 크면(광스틸 4,509화소) 그린 그림이 13,527x17,178 화소가 되어 문서가 커지고, 다시 반영할 때 그림을 열지 못해
    멈췄다(PIL DecompressionBombError, 2026-11-24)."""
    im = im.convert("RGB")
    if im.width > GROW_MAX[0] or im.height > GROW_MAX[1]:
        im.thumbnail(GROW_MAX, Image.LANCZOS)
    return im


UPLOAD_MAX = 4000              # 올린 그림을 문서에 넣을 때 긴 변 화소 상한(그보다 크면 줄인다)


def keep_size(im: Image.Image) -> Image.Image:
    """올린 그림을 화소 그대로(흰 바탕 RGB) 둔다. 긴 변이 UPLOAD_MAX 를 넘을 때만 줄인다(문서가 너무 커지지 않게).
    양식 초안(틀을 그림에 맞춰 키우는 경우)에도 쓴다: 전에는 도구 그림과 같이 shrink_for_page(GROW_MAX 2000화소)로 줄여
    3200화소 그림이 2000화소로 들어갔다(2026-12-07 사용자 요청: 올린 그림의 화질 유지)."""
    im = im.convert("RGB")
    if max(im.size) > UPLOAD_MAX:
        im.thumbnail((UPLOAD_MAX, UPLOAD_MAX), Image.LANCZOS)
    return im


def fit_keep(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    """올린 그림을 기존 그림 틀 비율(size)에 맞추되 화소는 줄이지 않는다(2026-12-04 사용자 요청: 올린 그림의 화질).
    전에는 기존 그림의 화소 크기(양식 그림은 수백 화소인 것도 있다)로 줄여 넣어 글자가 뭉개졌다. 남는 곳은 흰색으로 채운다.
    긴 변이 UPLOAD_MAX 를 넘으면 그만큼만 줄인다(keep_size)."""
    im = keep_size(im)
    k = max(im.width / size[0], im.height / size[1])
    return fit_into(im, (max(1, round(size[0] * k)), max(1, round(size[1] * k))))


def encode_picture(im: Image.Image, fmt: str) -> bytes:
    """문서의 그림 파일 형식(fmt)으로 저장한 바이트. JPEG 는 높은 품질(95, 색 줄임 없음)로 저장한다(기본 75 는 글자 둘레가 번졌다)."""
    buf = io.BytesIO()
    if fmt.upper() in ("JPEG", "JPG"):
        im.convert("RGB").save(buf, format="JPEG", quality=95, subsampling=0)
    else:
        im.save(buf, format=fmt)
    return buf.getvalue()


def fit_into(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    """그림을 size 안에 비율을 지켜 넣고 남는 곳은 흰색으로 채운다(문서의 기존 그림 틀 비율 유지).

    틀이 그림과 같은 비율이면(양식 초안에서 그린 그림의 틀) 초안과 같은 방법(shrink_for_page 의 thumbnail)으로 줄인다. 전에는
    줄이는 방법이 달라, 내용이 같은 그림도 화소가 조금씩 달랐다. 그래서 초안 뒤 처음 하는 반영에서 설치 위치도와 데이터 집계 포인트
    그림이 "다시 그린 그림"으로 변경 목록과 대비표에 나왔다(2026-11-25 2027 양식 시험)."""
    if im.size == tuple(size):
        return im.convert("RGB")
    k = min(size[0] / im.width, size[1] / im.height)
    same_ratio = (abs(im.height * size[0] / im.width - size[1]) < 1 or abs(im.width * size[1] / im.height - size[0]) < 1)
    if k < 1 and same_ratio:
        # 같은 비율(틀의 한 변을 맞췄을 때 다른 변의 차이가 한 화소 안쪽): thumbnail 이 속에서 하는 것과 같은 줄이기로 틀 크기에 바로 맞춘다
        return im.convert("RGB").resize(tuple(size), Image.LANCZOS, reducing_gap=2.0)
    small = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    canvas = Image.new("RGB", size, "white")
    canvas.paste(small, ((size[0] - small.width) // 2, (size[1] - small.height) // 2))
    return canvas


def apply_layout(doc, prj: Project, layout: dict, project_dir: str | Path, color: str | None = None,
                 heading: str | None = None, slot: int = 0, hit=None, grow: bool = False, drawing_id: str | None = None) -> str:
    """문서의 설치 위치도 그림을 배치 자료로 다시 그려 교체하고 표시를 남긴다.

    slot: 몇 번째 도면인지(0부터). 도면마다 그림 하나씩 쓴다(HwpxDoc.slot_picture): 표시(bpa:layout, 두 번째부터 bpa:layout#2 …)
    -> heading 절의 자동 생성 표시가 없는 첫 그림. 자리가 없으면 ValueError. 기존 그림 틀의 가로세로 비율을 유지한다.
    hit: 미리 정한 자리(slot_picture 의 값, 문서 반영 계획 sync_plan.picture_slots). 없으면 여기서 찾는다.
    drawing_id: 그 도면 id. 그림 메뉴에서 올린 그림(figure_upload, 2026-12-04)이 있으면 그리지 않고 그 그림을 넣는다.
    """
    from diagrams import UPLOAD_NOTE, uploaded
    from form_config import heading as form_heading
    from hwpx_doc import UPLOAD_DPI, set_picture_tag

    heading = heading or form_heading(doc, "layout")      # 기본: 양식 설정의 2.3 제목
    hit = hit or doc.slot_picture(LAYOUT_TAG, heading, slot)
    if hit is None:
        raise ValueError("설치 위치도 그림을 찾지 못했습니다" if slot == 0 else f"'{heading}' 절에 {slot + 1}번째 도면을 넣을 그림이 없습니다")
    pic, ref, href, tag, how = hit
    with Image.open(io.BytesIO(doc.data[href])) as old:
        size, fmt = old.size, (old.format or "PNG")
    # grow(양식 초안): 양식의 예시 그림 틀에 맞추지 않고 그린 그대로 넣은 뒤 틀을 본문 너비로 키운다(HwpxDoc.grow_picture)
    up = uploaded(f"layout:{drawing_id}", project_dir) if drawing_id else None
    drawn = up[0] if up else render_layout(prj, layout, project_dir, color=color)
    # 올린 그림은 화소를 줄이지 않고 틀 비율만 맞춘다(fit_keep, 2026-12-04 사용자 요청: 화질). 양식 초안도 줄이지 않는다(keep_size, 2026-12-07)
    if grow:
        new = keep_size(drawn) if up else shrink_for_page(drawn)
    else:
        new = fit_keep(drawn, size) if up else fit_into(drawn, size)
    if up:
        doc.replace_bin(href, encode_picture(new, fmt), dpi=UPLOAD_DPI)       # PDF 에서도 화소를 줄이지 않게(2026-12-07)
    else:
        buf = io.BytesIO()
        new.save(buf, format=fmt)
        doc.replace_bin(href, buf.getvalue())
    set_picture_tag(pic, tag, UPLOAD_NOTE if up else "배치 자료로 자동 생성한 설치 위치도입니다. 이 줄을 지우지 마십시오.")
    if grow and doc.grow_picture(pic, new.size) is not None:
        size = new.size
    return f"{ref} {href} {size[0]}x{size[1]}, 찾은 방법: {how}" + (f", {up[1]}" if up else "")
