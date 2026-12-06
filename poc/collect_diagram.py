"""데이터 집계 포인트 그림(제조AI특화 2.7.1, 전북·정부일반형 2.5): 설치 위치도 위에 집계 영역, 상위 시스템, 통신 방식을 얹는다.

배치 화면 도면 작업판의 "데이터 집계 포인트" 탭과 문서(양식 초안)에 넣는 그림이 같은 함수로 그려진다.
설계는 docs/collect_point_plan.md(2차: 도면 작업판의 탭, 2026-11-23)를 본다.

- 설비 위치는 그 도면의 설치 위치도 배치(layout.json, layouts/<id>.json)를 그대로 쓴다. 이 그림에서는 설비를 옮기지 않는다.
  제목 요소(text)는 설치 위치도의 것이므로 이 그림에는 넣지 않는다.
- 자동 배치(layout_collect)
  - 집계 영역: 수집 그룹마다 도면에 놓인 수집 장치 1대와 대상 설비·입력 장치의 표시를 감싸는 타원. 표시가 맞닿거나 겹치는 영역은
    하나로 합친다. 사무실 기기(collection.json 의 office)가 도면에 놓였으면 그것도 영역이 된다.
  - 상위 시스템(upper): 그림 위쪽 띠에 HW 구성도와 같은 모양으로 세로로 쌓는다(hw_diagram.upper_boxes).
  - 선: 유선 수집 그룹이 든 영역은 마지막 상위 시스템(집계 서버)까지 집계 선(upper_link 표기, 예: OPC-UA),
    사람 입력 그룹·사무실 기기가 든 영역은 사무실 선 상위 시스템(hw_diagram.office_source)까지 사무실 선(office_link 표기, 예: TCP-IP).
    무선 수집 그룹이 든 영역에는 '무선'을 적는다.
  - 수집 장치를 어느 도면에도 놓지 않은 그룹은 띠 아래쪽 줄에 글자 상자(note)로 모은다. 다른 도면에 놓인 그룹(skip)은 그리지 않는다.
- 위치 조정(collect_layout.json, 고객사 폴더): {"drawings": {도면 id: {"boxes": {식별자: {"dx", "dy"}}}}}.
  자동 배치에서 옮긴 거리(그림 너비 2400 기준)만 남긴다. 식별자: upper(상위 시스템 묶음), area:<키>(집계 영역), note:<그룹>.
  영역의 키는 든 그룹·사무실 기기로 정해지므로, 설비를 옮겨 영역이 합쳐지거나 나뉘면 그 영역의 옮긴 거리는 쓰지 않는다(unused).
- 색: 신규·기존 장비 색(영역에 신규가 하나라도 있으면 신규 색). 빨간색은 쓰지 않는다.
- 집계 영역 직접 고르기(2026-11-26): 배치의 items[].area(그룹 id, "-" 는 넣지 않음)가 있으면 거리보다 먼저 따른다(assign).
- 경계 밖으로 옮긴 영역·상위 시스템·글자 상자·선·표기는 잘리지 않게 그림을 그만큼 넓힌다(네 방향, _geo).
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw

from collection import display_name, office_base, resolve
from equipment import Project, atomic_write, project_colors
from hw_diagram import NET, SUB, W, _tint, office_source, paint, upper_boxes

COLLECT_LAYOUT_FILE = "collect_layout.json"
M = 40                    # 그림 가장자리 여백(너비 2400 기준)
AREA_GROW = 1.32          # 표시 상자를 감싸는 타원: 상자 반너비·반높이에 곱하는 값(1.41 이면 꼭짓점이 타원 위)
AREA_PAD = 0.3            # 타원 둘레 여유(표시 크기 대비)
MERGE_GAP = 0.25          # 두 영역의 표시 상자 사이가 이보다 가까우면(표시 크기 대비) 하나로 합친다
AREA_NONE = "-"           # 설치 위치도 배치 items[].area 의 값: 어느 집계 영역에도 넣지 않는다(assign)


# ---------- 위치 조정 파일 ----------
def _read(pdir) -> dict:
    p = Path(pdir) / COLLECT_LAYOUT_FILE if pdir else None
    if p is None or not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def load_offsets(pdir, drawing_id: str | None) -> dict:
    """도면 하나의 위치 조정 {식별자: {"dx", "dy"}}. 없으면 빈 값."""
    boxes = (((_read(pdir).get("drawings") or {}).get(drawing_id or "") or {}).get("boxes")) or {}
    return {k: v for k, v in boxes.items()
            if isinstance(v, dict) and all(isinstance(v.get(a), (int, float)) for a in ("dx", "dy"))}


def _write_drawing(pdir, drawing_id: str, key: str, value) -> None:
    """도면 하나의 값(boxes 또는 zones)만 바꾼다. 비었으면(None, 빈 boxes) 그 값을 지우고, 다른 값과 다른 도면은 그대로 둔다."""
    data = _read(pdir)
    drawings = data.get("drawings") if isinstance(data.get("drawings"), dict) else {}
    entry = drawings.get(drawing_id) if isinstance(drawings.get(drawing_id), dict) else {}
    if value is None or (key == "boxes" and not value):
        entry.pop(key, None)
    else:
        entry[key] = value
    if entry:
        drawings[drawing_id] = entry
    else:
        drawings.pop(drawing_id, None)
    atomic_write(Path(pdir) / COLLECT_LAYOUT_FILE, json.dumps({"drawings": drawings}, ensure_ascii=False, indent=2))


def save_offsets(pdir, drawing_id: str, offsets: dict) -> None:
    """도면 하나의 위치 조정을 통째로 바꾼다(0 인 값은 남기지 않는다). 집계 원(zones)과 다른 도면의 값은 그대로 둔다."""
    clean = {k: {"dx": round(v["dx"]), "dy": round(v["dy"])} for k, v in offsets.items() if round(v["dx"]) or round(v["dy"])}
    _write_drawing(pdir, drawing_id, "boxes", clean)


# ---------- 집계 원(직접 만든 집계 영역, 2026-11-26 사용자 요청) ----------
# 도면에서 설비를 눌러 고르고 "원 만들기"로 그 설비를 모두 감싸는 원을 만든 뒤 연결할 상위 시스템을 고른다. 크기는 끌어 바꾼다.
# 신규·기존과 유선·무선은 고르지 않는다(색은 든 설비의 구분으로 정한다). 수집 그룹(collection.json)과 따로 두며 2.1 에는 쓰지 않는다.
# - 원 목록: collect_layout.json 의 drawings[도면 id].zones = [{"id": "z1", "to": "Edge PC", "rx"?: 250, "ry"?: 180}]
#   to: 연결할 상위 시스템(collection.json 의 upper 이름, "" 이면 잇지 않음). rx·ry: 사람이 정한 반지름(그림 너비 2400 기준, 없으면 자동).
#   모양(2026-11-27 사용자 요청, 없으면 지금처럼): color(#RRGGBB, 사용자가 고른 빨간색도 받음(2026-12-02 사용자 결정), 없으면 든 설비의 신규·기존 색), alpha(채우기 불투명도 0.05~1,
#   없으면 AREA_ALPHA), line(외곽선 "solid" 실선 | "dash" 점선 | "none" 없음, 없으면 실선).
# - 든 설비: 설치 위치도 배치 items[].area = "@z1". 설비를 지우거나 옮겨도 표시를 따라간다.
# - zones 가 있으면(빈 목록 포함) 그 도면은 이 원만 그린다(수집 그룹에서 거리로 고르는 자동 영역, 도면에 없는 그룹 글자는 그리지 않는다).
#   처음 원을 만들 때 화면이 지금의 자동 영역을 원 목록으로 옮겨 그림이 그대로 이어지게 한다(geometry_for_screen 의 auto_zones).
ZONE_MARK = "@"
ZONES_FILE = object()               # render·geometry_for_screen: 원 목록을 collect_layout.json 에서 읽는다(기본)
ZONE_ID = re.compile(r"^z\d{1,4}$")
ZONES_MAX = 60
ZONE_R = (20, 6000)                 # 사람이 정한 반지름의 범위(그림 너비 2400 기준)
AREA_ALPHA = 0.47                   # 집계 영역 채우기의 기본 불투명도(흐린 색 위에 이만큼)
ZONE_LINES = ("solid", "dash", "none")


def load_zones(pdir, drawing_id: str | None) -> list[dict] | None:
    """도면 하나의 집계 원 목록. 만든 적이 없으면 None(수집 그룹의 자동 영역을 그린다)."""
    entry = ((_read(pdir).get("drawings") or {}).get(drawing_id or "") or {})
    zones = entry.get("zones") if isinstance(entry, dict) else None
    if not isinstance(zones, list):
        return None
    try:
        return check_zones(zones)
    except ValueError:
        return None


def check_zones(zones) -> list[dict]:
    """집계 원 목록을 검사해 깨끗한 값으로 돌려준다. 틀리면 ValueError(화면에 보일 문장)."""
    if not isinstance(zones, list) or len(zones) > ZONES_MAX:
        raise ValueError(f"집계 포인트 목록이 올바르지 않습니다(최대 {ZONES_MAX}개).")
    out, seen = [], set()
    for z in zones:
        if not isinstance(z, dict) or not isinstance(z.get("id"), str) or not ZONE_ID.match(z["id"]) or z["id"] in seen:
            raise ValueError("집계 포인트의 식별자가 올바르지 않습니다.")
        to = z.get("to", "")
        if not isinstance(to, str) or len(to) > 60:
            raise ValueError("집계 포인트의 연결 대상이 올바르지 않습니다.")
        seen.add(z["id"])
        c = {"id": z["id"], "to": to}
        for k in ("rx", "ry"):
            v = z.get(k)
            if v is None:
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not ZONE_R[0] <= v <= ZONE_R[1]:
                raise ValueError("집계 포인트의 크기가 올바르지 않습니다.")
            c[k] = round(v)
        if z.get("color") is not None:
            if not isinstance(z["color"], str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", z["color"]):
                raise ValueError("집계 포인트의 색이 올바르지 않습니다.")
            c["color"] = z["color"].upper()
        if z.get("alpha") is not None:
            v = z["alpha"]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.05 <= v <= 1:
                raise ValueError("집계 포인트의 투명도가 올바르지 않습니다.")
            c["alpha"] = round(v, 2)
        if z.get("line") is not None:
            if z["line"] not in ZONE_LINES:
                raise ValueError("집계 포인트의 외곽선이 올바르지 않습니다.")
            c["line"] = z["line"]
        out.append(c)
    return out


def save_zones(pdir, drawing_id: str, zones: list[dict] | None) -> None:
    """도면 하나의 집계 원 목록을 통째로 바꾼다. None 이면 지워 수집 그룹의 자동 영역으로 돌아간다."""
    _write_drawing(pdir, drawing_id, "zones", None if zones is None else check_zones(zones))


def zone_count(prj: Project, pdir, drawing_id: str, layout: dict) -> int:
    """그 도면에 그려지는 집계 원의 수(든 설비가 범례에 있는 원). 원을 만든 적이 없으면 0."""
    from legend import legend_items
    zones = load_zones(pdir, drawing_id)
    if not zones:
        return 0
    visible = {e.id for e in legend_items(prj)}
    marks = {it.get("area") for it in layout.get("items", []) if it.get("eq") in visible}
    return sum(ZONE_MARK + z["id"] in marks for z in zones)


def has_zones(pdir) -> bool:
    """어느 도면이든 집계 원을 하나라도 만들었는가(문서 반영 항목에 데이터 집계 포인트를 넣는다)."""
    drawings = _read(pdir).get("drawings") or {}
    return any(isinstance(e, dict) and isinstance(e.get("zones"), list) and e["zones"] for e in drawings.values())


# ---------- 그룹과 도면 위 설비 표시 ----------
def view_layout(layout: dict, drawing_width: int | None = None) -> dict:
    """이 그림에 쓰는 배치: 설치 위치도 배치에서 제목(text) 요소를 뺀다."""
    from layout import elements_of
    return {**layout, "elements": [e for e in elements_of(layout, drawing_width) if e.get("type") != "text"]}


def assign(prj: Project, col: dict, layout: dict) -> tuple[dict, list, dict]:
    """수집 그룹마다 이 도면에서 쓰는 설비 표시(layout["items"]의 번호).

    돌려주는 값: ({그룹 id: {"collector": i, "targets": [i…], "inputs": [i…]}}, [수집 장치를 놓지 않은 그룹],
                 {사무실 기기 설비 id: [i…]}).
    - 수집 장치: 같은 설비가 여러 개 놓였으면 그룹의 대상 설비 위치에 가장 가까운 것. 아직 쓰지 않은 것, 같은 신규·기존 구분을 먼저 고른다.
    - 대상 설비·입력 장치: 마스터 설비이고 놓였으면 수집 장치에 가장 가까운 표시(아직 쓰지 않은 것 먼저). 자유 글자는 도면에 없다.
    - 사무실 기기: 그룹이 쓰지 않은 그 설비의 표시 전부.
    범례에 없는 설비(그림에 그려지지 않는 표시)는 쓰지 않는다.
    - 직접 고른 영역(items[].area, 2026-11-26 사용자 요청: 화면에서 간단히): 그룹 id 면 그 표시는 그 그룹만 쓴다. 수집 장치 설비면
      그 그룹의 수집 장치로 먼저 고르고, 그 밖의 설비면 대상 설비(입력 장치 설비면 입력 장치)로 넣는다. AREA_NONE 이면 어느 영역에도
      넣지 않는다. 없는 그룹을 가리키면 고르지 않은 것으로 본다(거리 기준 자동)."""
    from layout import point_of
    from legend import legend_items

    visible = {e.id for e in legend_items(prj)}
    items = layout.get("items", [])
    gids = {g["id"] for g in col.get("groups", [])}
    pinned = {i: it["area"] for i, it in enumerate(items) if it.get("area") in gids or it.get("area") == AREA_NONE}
    used: set[int] = {i for i, a in pinned.items() if a == AREA_NONE}

    def pick(eq_id: str, near=None, kind: str | None = None, gid: str | None = None):
        cands = [i for i, it in enumerate(items) if it.get("eq") == eq_id and eq_id in visible and pinned.get(i, gid) == gid]
        mine = [i for i in cands if i in pinned and i not in used]      # 이 그룹으로 고른 표시를 먼저 쓴다
        pool = mine or [i for i in cands if i not in used] or cands
        if kind and not mine:
            pool = [i for i in pool if items[i].get("kind") == kind] or pool
        if not pool:
            return None
        if near is not None:
            pool = sorted(pool, key=lambda i: (point_of(items[i])[0] - near[0]) ** 2 + (point_of(items[i])[1] - near[1]) ** 2)
        return pool[0]

    members, unplaced = {}, []
    for g in col.get("groups", []):
        if not g.get("collector"):                    # 빈 그룹(2026-12-03 사용자 결정)은 2.7.1 집계 포인트에 나오지 않는다
            continue
        c = resolve(prj, g["collector"])
        ci = None
        if c is not None and c.id in visible:
            t_ids = [e.id for e in (resolve(prj, t) for t in g["targets"]) if e is not None]
            pts = [point_of(it) for it in items if it.get("eq") in t_ids and it.get("eq") in visible]
            near = (sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)) if pts else None
            ci = pick(c.id, near, g["kind"], g["id"])
        if ci is None:
            unplaced.append(g)
            continue
        used.add(ci)
        cpt = point_of(items[ci])
        got = {"collector": ci, "targets": [], "inputs": []}
        input_refs = [x["ref"] for x in g.get("inputs", [])]
        for key, refs in (("targets", g["targets"]), ("inputs", input_refs)):
            for ref in refs:
                e = resolve(prj, ref)
                i = pick(e.id, cpt, None, g["id"]) if e is not None else None
                if i is not None and i not in got[key] and i != ci:
                    got[key].append(i)
                    used.add(i)
        input_ids = {e.id for e in (resolve(prj, r) for r in input_refs) if e is not None}
        for i, a in pinned.items():                     # 이 그룹으로 고른 나머지 표시(같은 설비 여러 대 등)도 영역에 넣는다
            if a == g["id"] and i not in used and items[i].get("eq") in visible:
                got["inputs" if items[i].get("eq") in input_ids else "targets"].append(i)
                used.add(i)
        members[g["id"]] = got
    office: dict[str, list[int]] = {}
    for ref in col.get("office", []):
        e = resolve(prj, office_base(ref))             # 같은 기기를 여러 번 놓아도 설비는 하나다(2026-12-04)
        if e is None or e.id not in visible:
            continue
        idx = [i for i, it in enumerate(items) if it.get("eq") == e.id and i not in used]
        if idx:
            office.setdefault(e.id, []).extend(i for i in idx if i not in office.get(e.id, []))
            used.update(idx)
    return members, unplaced, office


def collect_points(prj: Project, col: dict, layout: dict) -> tuple[list[tuple], list[dict]]:
    """수집 그룹마다 도면 위 자리: ([(그룹, 수집 장치 위치, [대상 설비 위치]), …], [수집 장치를 놓지 않은 그룹]). 위치는 도면 좌표."""
    from layout import point_of
    members, unplaced, _ = assign(prj, col, layout)
    items = layout.get("items", [])
    placed = [(g, point_of(items[members[g["id"]]["collector"]]), [point_of(items[i]) for i in members[g["id"]]["targets"]])
              for g in col.get("groups", []) if g["id"] in members]
    return placed, unplaced


def placed_group_ids(prj: Project, col: dict, layout: dict) -> set[str]:
    """이 도면에 수집 장치가 놓인 그룹."""
    return set(assign(prj, col, layout)[0])


def groups_elsewhere(prj: Project, col: dict, layout: dict, others: list[dict]) -> set[str]:
    """이 도면에는 수집 장치가 없고 다른 도면(others)에 놓인 그룹. 그 그룹은 이 도면의 그림에 넣지 않는다."""
    here = placed_group_ids(prj, col, layout)
    there: set[str] = set()
    for ly in others:
        there |= placed_group_ids(prj, col, ly)
    return there - here


def _item_box(layout: dict, it: dict, card: float) -> tuple:
    """설비가 설치된 곳의 상자(도면 좌표): 번호 점, 카드 방식이면 설치 지점(색 사각형).

    카드 자리는 보기 좋게 옮겨 둔 것이어서 실제 위치가 아니다. 그래서 카드 방식에서도 설치 지점을 감싼다."""
    from layout import CARD, DOT_R, has_card, point_of, style_of
    u = card / CARD
    x, y = point_of(it)
    if style_of(layout) == "photo":                  # 번호+사진: 설치 자리의 카드를 감싼다(지시선 없음)
        return (x - card / 2, y - card / 2, x + card / 2, y + card / 2)
    r = (8 if has_card(layout, it) else DOT_R + 1) * u
    return (x - r, y - r, x + r, y + r)


def build_areas(prj: Project, col: dict, layout: dict, members: dict, office: dict, card: float) -> list[dict]:
    """집계 영역(도면 좌표): [{"key", "groups", "office", "box", "kind", "bus", "net", "wireless"}]. 맞닿는 영역은 합친다."""
    items = layout.get("items", [])
    by_id = {g["id"]: g for g in col.get("groups", [])}
    units = []
    for gid, m in members.items():
        idx = [m["collector"], *m["targets"], *m["inputs"]]
        units.append({"groups": [gid], "office": [], "idx": idx})
    for eq_id, idx in office.items():
        for i in idx:
            units.append({"groups": [], "office": [eq_id], "idx": [i]})
    for u in units:
        bs = [_item_box(layout, items[i], card) for i in u["idx"]]
        u["box"] = (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))
    gap = MERGE_GAP * card
    merged = True
    while merged:                                          # 맞닿는 영역을 더 합칠 것이 없을 때까지 합친다
        merged = False
        for a in range(len(units)):
            for b in range(a + 1, len(units)):
                p, q = units[a]["box"], units[b]["box"]
                if p[0] - gap <= q[2] and q[0] - gap <= p[2] and p[1] - gap <= q[3] and q[1] - gap <= p[3]:
                    units[a] = {"groups": units[a]["groups"] + units[b]["groups"], "office": units[a]["office"] + units[b]["office"],
                                "idx": units[a]["idx"] + units[b]["idx"],
                                "box": (min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3]))}
                    del units[b]
                    merged = True
                    break
            if merged:
                break
    areas = []
    for u in units:
        gs = [by_id[g] for g in u["groups"]]
        offs = sorted(set(u["office"]))
        new = any(g["kind"] == "new" for g in gs) or any((resolve(prj, e).new_total if resolve(prj, e) else 0) for e in offs)
        areas.append({"key": "area:" + "+".join(sorted(u["groups"]) + [f"o.{e}" for e in offs]), "groups": sorted(u["groups"]),
                      "office": offs, "box": u["box"], "kind": "new" if new else "existing", "idx": sorted(set(u["idx"])),
                      "bus": any(not g["manual"] for g in gs), "net": any(g["manual"] for g in gs) or bool(offs),
                      "wireless": any(not g["manual"] and g["link"] == "무선" for g in gs)})
    return areas


def zone_areas(prj: Project, layout: dict, zones: list[dict], card: float) -> list[dict]:
    """집계 원(도면 좌표): 원마다 든 설비 표시(items[].area == "@<id>")의 설치 지점을 감싼다. 든 설비가 없는 원은 그리지 않는다.
    색은 든 설비에 신규가 하나라도 있으면 신규다. 맞닿아도 합치지 않는다(사람이 정한 묶음)."""
    from legend import legend_items
    visible = {e.id for e in legend_items(prj)}
    items = layout.get("items", [])
    names = {e.id: e.name for e in prj.equipment}
    areas = []
    for n, z in enumerate(zones, 1):
        idx = [i for i, it in enumerate(items) if it.get("area") == ZONE_MARK + z["id"] and it.get("eq") in visible]
        if not idx:
            continue
        bs = [_item_box(layout, items[i], card) for i in idx]
        eqs = list(dict.fromkeys(names.get(items[i]["eq"], items[i]["eq"]) for i in idx))
        areas.append({"key": f"area:{ZONE_MARK}{z['id']}", "zone": z["id"], "to": z.get("to", ""), "groups": [], "office": [],
                      "idx": idx, "box": (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)),
                      "kind": "new" if any(items[i].get("kind") == "new" for i in idx) else "existing",
                      "size": (z.get("rx"), z.get("ry")),
                      "style": {k: z[k] for k in ("color", "alpha", "line") if k in z},
                      "label": f"집계 포인트 {n}: " + ", ".join(eqs) + (f" → {z['to']}" if z.get("to") else "")})
    return areas


def _upper_index(col: dict, name: str) -> int | None:
    """연결 대상 이름의 상위 시스템 순번(띄어쓰기 무시). 없으면 None."""
    key = re.sub(r"\s+", "", name or "")
    for i, u in enumerate(col.get("upper") or []):
        if re.sub(r"\s+", "", u) == key:
            return i
    return None


def auto_zones(prj: Project, col: dict, areas: list[dict]) -> list[dict]:
    """지금 그리는 자동 영역(build_areas, 수집 그룹에서 거리로 고른 것)을 집계 원 목록으로 옮긴 값: [{"id", "to", "items": [표시 번호], "key"}].
    처음 원을 만들 때 화면이 이 값으로 시작해 그림이 그대로 이어진다. 연결은 집계 선 영역이면 마지막 상위 시스템,
    사무실 선만 있는 영역이면 사무실 선이 나가는 상위 시스템(office_source)이다."""
    names = list(col.get("upper") or [])
    src_name = ""
    if names:                                          # office_source 와 같은 기준(사진이 있는 망 장비, 없으면 두 번째)
        k = next((i for i, u in enumerate(names) if _any_nw(prj, col, u)), 1 if len(names) > 1 else 0)
        src_name = names[k]
    out = []
    for n, a in enumerate(areas, 1):
        to = (names[-1] if a["bus"] else src_name) if names else ""
        out.append({"id": f"z{n}", "to": to or "", "items": a["idx"], "key": a["key"]})   # key: 화면이 누른 영역을 이 원으로 안다
    return out


def _any_nw(prj: Project, col: dict, ref: str) -> bool:
    """office_source 와 같은 기준: 사진이 있는 망 장비(기준정보 N/W 항목)인가."""
    from hw_diagram import _any, _pic
    e = _any(prj, ref)
    return e is not None and e.cost_type == "NW" and _pic(prj, col, ref) is not None


def area_label(prj: Project, col: dict, area: dict) -> str:
    """화면에 보이는 영역 이름: '집계 영역: 데이터 수집장치(콩 자동 투입기), 관제모니터'."""
    by_id = {g["id"]: g for g in col.get("groups", [])}
    parts = []
    for gid in area["groups"]:
        g = by_id[gid]
        targets = ", ".join(display_name(prj, t) for t in g["targets"])
        parts.append(display_name(prj, g["collector"]) + (f"({targets})" if targets else ""))
    parts += [display_name(prj, e) for e in area["office"]]
    return "집계 영역: " + ", ".join(parts)


# ---------- 자동 배치와 위치 조정 ----------
def layout_collect(prj: Project, col: dict, layout: dict, project_dir, offsets: dict | None = None,
                   color: str | None = None, skip=(), zones: list[dict] | None = None) -> dict:
    """상자와 선의 좌표(너비 W 단위). skip: 그리지 않을 그룹(다른 도면에 놓인 그룹, groups_elsewhere).
    zones: 그 도면의 집계 원 목록(load_zones). 있으면 원만 그리고 원마다 고른 상위 시스템으로 선을 잇는다(_zone_lines).

    돌려주는 값: {"w", "h", "band": 위쪽 띠 높이, "f": 도면 좌표 -> 그림 좌표 배율, "bounds": 그림 영역(도면 좌표), "view": 그리는 배치,
                 "areas": [영역(그림 좌표의 cx, cy, rx, ry 포함)], "uppers", "notes", "handles": [옮길 수 있는 상자],
                 "lines", "labels", "unused": [쓰지 않은 위치 기록], "unplaced": [그룹], "skipped": [그룹 id]}"""
    from diagrams import FONT_R, _font, _wrap
    from layout import canvas_bounds, card_size

    with Image.open(Path(project_dir) / layout["drawing"]) as src:
        size = src.size
    lay = view_layout(layout, size[0])
    bx0, by0, bx1, by1 = canvas_bounds(prj, lay, size, color)
    f = W / max(1, bx1 - bx0)
    base_h = max(1, round((by1 - by0) * f))
    card = card_size(lay, size[0])
    direct = zones is not None
    if direct:                                         # 집계 원: 사람이 고른 설비와 연결만 쓴다
        unplaced, skipped, auto = [], [], None
        # 상위 시스템 목록에 없는 연결(이름을 바꾸거나 뺀 경우)은 잇지 않은 것으로 본다(2026-12-04 사용자 요청: 마지막 상위 시스템으로
        # 이어 그리면 화면의 '목록에 없음'과 그림이 달랐다)
        known = lambda to: to if to and _upper_index(col, to) is not None else ""   # noqa: E731
        areas = zone_areas(prj, lay, [{**z, "to": known(z.get("to"))} for z in zones], card)
    else:
        members, unplaced, office = assign(prj, col, lay)
        skipped = [g["id"] for g in unplaced if g["id"] in set(skip)]
        unplaced = [g for g in unplaced if g["id"] not in set(skip)]
        areas = build_areas(prj, col, lay, members, office, card)
        auto = auto_zones(prj, col, areas)

    # 위쪽 띠: 상위 시스템 묶음, 집계 선, (도면에 놓지 않은 그룹 줄)
    uppers = upper_boxes(prj, col, W / 2, M + 10)
    stack_bottom = (uppers[-1]["y"] + uppers[-1]["h"]) if uppers else M
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f_data = _font(FONT_R, 24)
    notes, x, y = [], M, stack_bottom + 130
    row_h = 0.0
    for g in unplaced:
        targets = ", ".join(display_name(prj, t) for t in g["targets"])
        text = display_name(prj, g["collector"]) + (f" ← {targets}" if targets else "")
        lines = _wrap(probe, text, f_data, 480)
        w = max(probe.textlength(t, font=f_data) for t in lines) + 40
        h = len(lines) * 30 + 30
        if x + w > W - M and x > M:
            x, y = M, y + row_h + 24
            row_h = 0.0
        notes.append({"id": f"note:{g['id']}", "kind": "note", "x": x, "y": y, "w": w, "h": h, "lines": lines,
                      "color": g["kind"], "manual": g["manual"], "wireless": g["link"] == "무선" and not g["manual"]})
        x += w + 30
        row_h = max(row_h, h)
    band = round((y + row_h + 50) if notes else (stack_bottom + 110))

    def at(px: float, py: float) -> tuple[float, float]:
        return (px - bx0) * f, (py - by0) * f + band

    pad = AREA_PAD * card
    for a in areas:
        x0, y0, x1, y1 = a["box"]
        a["cx"], a["cy"] = at((x0 + x1) / 2, (y0 + y1) / 2)
        a["rx"] = ((x1 - x0) / 2 * AREA_GROW + pad) * f
        a["ry"] = ((y1 - y0) / 2 * AREA_GROW + pad) * f
        if direct:                                     # 사람이 정한 크기(끌어 바꾼 반지름)
            srx, sry = a["size"]
            a["rx"], a["ry"] = srx or a["rx"], sry or a["ry"]
        else:
            a["label"] = area_label(prj, col, a)

    # 위치 조정
    offsets = offsets or {}
    if uppers:
        ux0, uy0 = min(b["x"] for b in uppers), min(b["y"] for b in uppers)
        ux1, uy1 = max(b["x"] + b["w"] for b in uppers), max(b["y"] + b["h"] for b in uppers)
        upper_handle = {"id": "upper", "kind": "uppers", "x": ux0, "y": uy0, "w": ux1 - ux0, "h": uy1 - uy0, "label": "상위 시스템"}
        o = offsets.get("upper")
        if o:
            for b in uppers + [upper_handle]:
                b["x"] += o["dx"]
                b["y"] += o["dy"]
    else:
        upper_handle = None
    for a in areas:
        o = offsets.get(a["key"])
        if o:
            a["cx"] += o["dx"]
            a["cy"] += o["dy"]
    for n in notes:
        o = offsets.get(n["id"])
        if o:
            n["x"] += o["dx"]
            n["y"] += o["dy"]
    handles = ([upper_handle] if upper_handle else []) + \
        [{"id": a["key"], "kind": "area", "x": a["cx"] - a["rx"], "y": a["cy"] - a["ry"], "w": 2 * a["rx"], "h": 2 * a["ry"],
          "label": a["label"]} for a in areas] + \
        [{"id": n["id"], "kind": "note", "x": n["x"], "y": n["y"], "w": n["w"], "h": n["h"],
          "label": "도면에 없는 그룹: " + " ".join(n["lines"])} for n in notes]
    known = {h["id"] for h in handles}
    unused = [k for k in offsets if k not in known]

    # 선: 상위 시스템 사슬, 집계 선(upper_link), 사무실 선(office_link)
    new_hex, old_hex = project_colors(prj, color)
    kc = lambda k: new_hex if k == "new" else old_hex          # noqa: E731
    lines: list[dict] = []
    labels: list[dict] = []

    def bc(b, side):
        return (b["x"] + b["w"] / 2, b["y"] if side == "top" else b["y"] + b["h"])

    for a, b in zip(uppers, uppers[1:]):
        lines.append({"pts": [bc(a, "bottom"), bc(b, "top")], "color": SUB, "dash": False})
    if not uppers:
        return {**_geo(W, band + base_h, band, f, [bx0, by0, bx1, by1], lay, areas, uppers, notes, handles, lines, labels, unused,
                       unplaced, skipped), "direct": direct, "auto_zones": auto}
    ex, ey = bc(uppers[-1], "bottom")
    bus_y = ey + 60
    net_y = bus_y + 36

    def attach(t, line_y, dx=0.0):
        """선이 닿는 곳: 영역은 선 쪽(위·아래)의 타원 끝, 글자 상자는 위쪽 가운데."""
        if t["kind"] == "area":
            x = t["cx"] + dx * t["rx"]
            k = math.sqrt(max(0.0, 1 - dx * dx))
            return (x, t["cy"] - t["ry"] * k) if t["cy"] > line_y else (x, t["cy"] + t["ry"] * k)
        return (t["x"] + t["w"] / 2 + dx * t["w"] / 2, t["y"])

    if direct:
        wires = _zone_lines(col, areas, uppers, bus_y, net_y, attach, kc, lines, labels, offsets)
        handles += wires                               # 선의 꺾이는 자리(끌어 옮긴다)
        unused = [k for k in unused if k not in {w["id"] for w in wires}]
        return {**_geo(W, band + base_h, band, f, [bx0, by0, bx1, by1], lay, areas, uppers, notes, handles, lines, labels, unused,
                       unplaced, skipped), "direct": direct, "auto_zones": auto}

    # 선이 닿는 대상: tone 은 신규·기존 색 구분
    targets = [{"kind": "area", "tone": a["kind"], "cx": a["cx"], "cy": a["cy"], "rx": a["rx"], "ry": a["ry"],
                "bus": a["bus"], "net": a["net"], "wireless": a["wireless"]} for a in areas] + \
              [{"kind": "note", "tone": n["color"], "x": n["x"], "y": n["y"], "w": n["w"], "h": n["h"],
                "bus": not n["manual"], "net": n["manual"], "wireless": n["wireless"]} for n in notes]
    bus = [t for t in targets if t["bus"]]
    net = [t for t in targets if t["net"]]
    if bus:
        trunk = kc("new" if any(t["tone"] == "new" for t in bus) else "existing")
        pts = []
        for t in bus:
            p = attach(t, bus_y, -0.3 if t["net"] else 0.0)
            pts.append(p)
            c = kc(t["tone"])
            lines.append({"pts": [(p[0], bus_y), p], "color": c, "dash": True, "dot": (p[0], bus_y)})
            if t["wireless"]:
                labels.append({"x": p[0] + 12, "y": bus_y + 10, "text": "무선", "color": c})
        xs = [p[0] for p in pts] + [ex]
        lines.append({"pts": [(ex, ey), (ex, bus_y)], "color": trunk, "dash": True, "arrow": "start"})   # 상위 시스템으로 들어가는 화살촉
        lines.append({"pts": [(min(xs), bus_y), (max(xs), bus_y)], "color": trunk, "dash": True})
        if col.get("upper_link"):
            labels.append({"id": "link:upper", "x": ex + 18, "y": bus_y, "text": col["upper_link"], "color": NET, "boxed": True,
                           "align": "left"})
    if net:
        src = office_source(uppers)
        sx, sy = src["x"] + src["w"], src["y"] + src["h"] / 2
        pts = [attach(t, net_y, 0.3 if t["bus"] else 0.0) for t in net]
        xr = max([p[0] for p in pts] + [sx + 120])
        lines.append({"pts": [(sx, sy), (xr, sy), (xr, net_y)], "color": NET, "dash": True})
        lines.append({"pts": [(min(p[0] for p in pts), net_y), (xr, net_y)], "color": NET, "dash": True})
        for p in pts:
            lines.append({"pts": [(p[0], net_y), p], "color": NET, "dash": True, "dot": (p[0], net_y)})
        if col.get("office_link"):
            labels.append({"id": "link:office", "x": (sx + xr) / 2, "y": sy, "text": col["office_link"], "color": NET, "boxed": True})
    return {**_geo(W, band + base_h, band, f, [bx0, by0, bx1, by1], lay, areas, uppers, notes, handles, lines, labels, unused,
                   unplaced, skipped), "direct": direct, "auto_zones": auto}


def _zone_lines(col: dict, areas: list[dict], uppers: list[dict], bus_y: float, net_y: float, attach, kc, lines: list, labels: list,
                offsets: dict | None = None) -> list[dict]:
    """집계 원의 선: 원마다 고른 상위 시스템으로 잇는다(Figma 데이터 집계포인트 양식처럼 원에서 점선으로 올라가 선에 닿는다).
    - 마지막 상위 시스템(집계 서버)으로 잇는 원: 그 아래 집계 선(upper_link 표기, 상위 시스템 쪽 화살촉, 원의 신규·기존 색)
    - 그 밖의 상위 시스템으로 잇는 원: 그 상자 오른쪽에서 나와 내려오는 선(office_link 표기, 사무실 선 색). 대상마다 높이를 달리한다.
      내려오는 자리는 원 중 가장 오른쪽 것의 닿는 자리다(2026-11-30 사용자 요청: 원 하나면 꺾임 없이 곧게 내려온다).
      원이 상자보다 왼쪽에만 있으면 상자 오른쪽으로 조금 나가서 내려온다. 위 상자의 선일수록 바깥으로 나가 깊이 내려온다
      (아래 상자의 선과 통신 표기를 가로지르지 않는다)
    - 연결 대상이 "" 이거나 상위 시스템 목록에 없는 이름이면 잇지 않는다(2026-12-04, 이전에는 마지막 상위 시스템으로 봤다).
    - 꺾이는 자리 옮기기(2026-11-30 사용자 요청: 설치 위치도 지시선처럼): 위치 조정 offsets 의 "wire:bus"(집계 선 높이, dy),
      "wire:u<순번>:x"(내려오는 세로 선의 가로 자리, dx), "wire:u<순번>:y"(원으로 갈라지는 가로 선의 높이, dy). 손잡이 목록을 돌려준다"""
    offsets = offsets or {}
    off = lambda k, a: (offsets.get(k) or {}).get(a, 0)        # noqa: E731
    handles: list[dict] = []
    last = len(uppers) - 1
    by_t: dict[int, list[dict]] = {}
    for a in areas:
        if not a.get("to"):
            continue
        t = _upper_index(col, a["to"])
        if t is None:
            continue
        by_t.setdefault(min(t, last), []).append(a)
    ex, ey = uppers[last]["x"] + uppers[last]["w"] / 2, uppers[last]["y"] + uppers[last]["h"]
    targets = [{"kind": "area", "tone": a["kind"], "cx": a["cx"], "cy": a["cy"], "rx": a["rx"], "ry": a["ry"]} for a in by_t.get(last, [])]
    if targets:
        bus_y += off("wire:bus", "dy")
        trunk = kc("new" if any(t["tone"] == "new" for t in targets) else "existing")
        pts = []
        for t, a in zip(targets, by_t.get(last, [])):
            p = attach(t, bus_y)
            pts.append(p)
            lines.append({"pts": [(p[0], bus_y), p], "color": kc(t["tone"]), "dash": True, "dot": (p[0], bus_y)})
            a["path"] = [p, (p[0], bus_y), (ex, bus_y), (ex, ey)]     # 고른 원의 집계 선 강조(화면, 2026-11-30)
        xs = [p[0] for p in pts] + [ex]
        lines.append({"pts": [(ex, ey), (ex, bus_y)], "color": trunk, "dash": True, "arrow": "start"})
        lines.append({"pts": [(min(xs), bus_y), (max(xs), bus_y)], "color": trunk, "dash": True})
        if col.get("upper_link"):
            labels.append({"id": "link:upper", "x": ex + 18, "y": bus_y, "text": col["upper_link"], "color": NET, "boxed": True,
                           "align": "left"})
        x0, x1 = min(xs), max(xs)
        if x1 - x0 < 60:
            x0, x1 = (x0 + x1) / 2 - 30, (x0 + x1) / 2 + 30
        handles.append({"id": "wire:bus", "kind": "wire", "axis": "y", "x": x0, "y": bus_y - 10, "w": x1 - x0, "h": 20,
                        "label": "집계 선: 위아래로 끌어 높이를 바꿉니다"})
    side = sorted(i for i in by_t if i != last)     # 위 상자부터
    # 겹치지 않게(2026-11-30): 위 상자의 선일수록 바깥(오른쪽)으로 나가 깊이 내려온다. 아래 상자의 가로 토막과 통신 표기를
    # 위 상자의 세로 선이 가로지르지 않는다. 위 상자가 원으로 곧게 내려오면 아래 상자의 선은 그 앞에서 내려온다
    plan: dict[int, dict] = {}
    for j, t in enumerate(reversed(side)):
        src = uppers[t]
        sx, sy = src["x"] + src["w"], src["y"] + src["h"] / 2
        level = net_y + 40 * j + off(f"wire:u{t}:y", "dy")
        tg = [{"kind": "area", "cx": a["cx"], "cy": a["cy"], "rx": a["rx"], "ry": a["ry"]} for a in by_t[t]]
        pts = [attach(x, level) for x in tg]
        right = max(p[0] for p in pts)
        plan[t] = {"sx": sx, "sy": sy, "level": level, "pts": pts, "straight": right if right >= sx + 40 else None}
    outer = -float("inf")
    for i, t in enumerate(reversed(side)):
        q = plan[t]
        xr = q["straight"]
        if xr is None:
            xr = max(q["sx"] + 120, outer + 40)
            cap = min((plan[u]["straight"] for u in side[:len(side) - 1 - i] if plan[u]["straight"] is not None), default=None)
            if cap is not None and q["sx"] + 60 <= cap - 40 < xr:
                xr = cap - 40
        q["xr"] = xr + off(f"wire:u{t}:x", "dx")
        outer = max(outer, q["xr"])
    for k, t in enumerate(side):
        q = plan[t]
        sx, sy, level, pts, xr = q["sx"], q["sy"], q["level"], q["pts"], q["xr"]
        lines.append({"pts": [(sx, sy), (xr, sy), (xr, level)], "color": NET, "dash": True})
        lo, hi = min([p[0] for p in pts] + [xr]), max([p[0] for p in pts] + [xr])
        if hi - lo > 0.5:
            lines.append({"pts": [(lo, level), (hi, level)], "color": NET, "dash": True})
        for p, a in zip(pts, by_t[t]):
            lines.append({"pts": [(p[0], level), p], "color": NET, "dash": True, "dot": (p[0], level)})
            a["path"] = [p, (p[0], level), (xr, level), (xr, sy), (sx, sy)]     # 고른 원의 집계 선 강조(화면, 2026-11-30)
        if col.get("office_link"):
            lb = {"x": (sx + xr) / 2, "y": sy, "text": col["office_link"], "color": NET, "boxed": True}
            if k == 0:
                lb["id"] = "link:office"
            labels.append(lb)
        name = col["upper"][t] if t < len(col.get("upper") or []) else ""
        handles.append({"id": f"wire:u{t}:x", "kind": "wire", "axis": "x", "x": xr - 10, "y": min(sy, level), "w": 20,
                        "h": max(20, abs(level - sy)), "label": f"{name} 선: 좌우로 끌어 내려오는 자리를 바꿉니다"})
        if hi - lo < 60:
            lo, hi = (lo + hi) / 2 - 30, (lo + hi) / 2 + 30
        handles.append({"id": f"wire:u{t}:y", "kind": "wire", "axis": "y", "x": lo, "y": level - 10, "w": hi - lo, "h": 20,
                        "label": f"{name} 선: 위아래로 끌어 갈라지는 높이를 바꿉니다"})
    return handles


def _geo(w, h, band, f, bounds, view, areas, uppers, notes, handles, lines, labels, unused, unplaced, skipped) -> dict:
    """그림 값을 묶는다. 옮긴 집계 영역·상위 시스템·글자 상자·선·표기가 기본 그림(너비 W, 위쪽 띠 + 도면) 밖으로 나가면
    그 너머까지 그림을 넓힌다(2026-11-26 사용자 요청: 경계 밖으로 옮긴 부분이 그려지지 않고 투명하게 잘렸다. 네 방향 모두).
    왼쪽·위로 나가면 모든 좌표를 그만큼 밀고, 도면 그림(설치 위치도)은 (ox, band) 에 둔다. 나가지 않았으면 지금까지와 같다."""
    from diagrams import FONT_B, _font
    from hw_diagram import link_pill
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    rects = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in uppers + notes]
    rects += [(a["cx"] - a["rx"], a["cy"] - a["ry"], a["cx"] + a["rx"], a["cy"] + a["ry"]) for a in areas]
    for ln in lines:
        xs, ys = [p[0] for p in ln["pts"]], [p[1] for p in ln["pts"]]
        rects.append((min(xs) - 10, min(ys) - 10, max(xs) + 10, max(ys) + 10))
    for lb in labels:
        if lb.get("boxed"):
            rects.append(tuple(link_pill(lb, probe.textlength(lb["text"], font=_font(FONT_B, 28)))))
        else:
            rects.append((lb["x"], lb["y"] - 15, lb["x"] + probe.textlength(lb["text"], font=_font(FONT_B, 24)), lb["y"] + 30))
    base_h = h - band
    pad = 20
    x0 = min([0.0] + [r[0] for r in rects])
    y0 = min([0.0] + [r[1] for r in rects])
    x1 = max([float(w)] + [r[2] for r in rects])
    y1 = max([float(h)] + [r[3] for r in rects])
    ox = math.ceil(pad - x0) if x0 < 0 else 0          # 정수로 민다(도면 그림을 붙이는 자리)
    oy = math.ceil(pad - y0) if y0 < 0 else 0
    w2 = round(ox + (x1 + pad if x1 > w else w))
    h2 = round(oy + (y1 + pad if y1 > h else h))
    if ox or oy:
        for b in uppers + notes + handles:
            b["x"] += ox
            b["y"] += oy
        for a in areas:
            a["cx"] += ox
            a["cy"] += oy
            if a.get("path"):
                a["path"] = [(p[0] + ox, p[1] + oy) for p in a["path"]]
        for ln in lines:
            ln["pts"] = [(p[0] + ox, p[1] + oy) for p in ln["pts"]]
            if ln.get("dot"):
                ln["dot"] = (ln["dot"][0] + ox, ln["dot"][1] + oy)
        for lb in labels:
            lb["x"] += ox
            lb["y"] += oy
    return {"w": w2, "h": int(h2), "band": band + oy, "ox": ox, "base_h": base_h, "f": f, "bounds": bounds, "view": view,
            "areas": areas, "uppers": uppers, "notes": notes, "handles": handles, "lines": lines, "labels": labels,
            "unused": unused, "unplaced": unplaced, "skipped": skipped}


# ---------- 그리기 ----------
def draw_collect(prj: Project, col: dict, geo: dict, project_dir, color: str | None = None, draw_items: bool = True) -> Image.Image:
    """layout_collect 의 좌표로 그린다(흰 바탕 RGB, 너비 W). 집계 영역은 도면 위·설비 표시 아래에 반투명으로 깐다."""
    from layout import render_layout

    new_hex, old_hex = project_colors(prj, color)
    bx0, _, bx1, _ = geo["bounds"]
    s = max(1, math.ceil(W / max(1, bx1 - bx0)))           # 설치 위치도를 W 이상으로 그린 뒤 W 로 줄인다(글자·선이 흐려지지 않게)
    k = s / geo["f"]                                       # 그림 좌표(W 기준) -> 설치 위치도를 그리는 좌표
    band, ox = geo["band"], geo.get("ox", 0)

    def ellipses(d, k: float, x0: float, y0: float) -> None:
        for a in geo["areas"]:
            c, alpha, kind = area_style(a, new_hex, old_hex)
            cx, cy, rx, ry = (a["cx"] - x0) * k, (a["cy"] - y0) * k, a["rx"] * k, a["ry"] * k
            fill = tuple(int(_tint(c, 0.6)[i:i + 2], 16) for i in (1, 3, 5)) + (round(255 * alpha),)
            line = tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (210,)
            w = max(2, round(3 * k))
            d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=fill, outline=line if kind == "solid" else None, width=w)
            if kind == "dash":
                _dashed_ellipse(d, cx, cy, rx, ry, line, w, 14 * k, 9 * k)

    def under(im: Image.Image, at) -> None:
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ellipses(ImageDraw.Draw(layer), k, ox, band)
        im.alpha_composite(layer)

    base = render_layout(prj, geo["view"], project_dir, scale=s, color=color, underlay=under, draw_items=draw_items)
    base = base.resize((W, geo.get("base_h", geo["h"] - band)), Image.LANCZOS)
    im = Image.new("RGBA", (geo["w"], geo["h"]), (255, 255, 255, 255))
    # 도면 그림 밖으로 나간 집계 영역: 그림 전체에 먼저 깔고 도면 그림을 덮는다(도면 안쪽은 설비 표시 아래에 그린 영역이 그대로 보인다)
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ellipses(ImageDraw.Draw(layer), 1.0, 0, 0)
    im.alpha_composite(layer)
    im.paste(base, (round(ox), band))
    paint(im, prj, col, {"boxes": geo["uppers"] + geo["notes"], "lines": geo["lines"], "labels": geo["labels"]}, color)
    return im.convert("RGB")


def area_style(area: dict, new_hex: str, old_hex: str) -> tuple[str, float, str]:
    """집계 영역의 (색, 채우기 불투명도, 외곽선 종류). 집계 원에 정한 모양이 있으면 그것, 없으면 신규·기존 색·기본 불투명도·실선."""
    st = area.get("style") or {}
    return (st.get("color") or (new_hex if area["kind"] == "new" else old_hex), st.get("alpha", AREA_ALPHA), st.get("line", "solid"))


def _dashed_ellipse(d, cx: float, cy: float, rx: float, ry: float, color, width: int, dash: float, gap: float) -> None:
    """점선 타원(PIL 에는 점선이 없어 둘레를 따라 토막을 그린다). dash·gap 은 둘레 길이 기준."""
    n = max(48, int(2 * math.pi * max(rx, ry) / 3))
    pts = [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    run, on, seg = 0.0, True, [pts[0]]
    for p, q in zip(pts, pts[1:]):
        run += math.hypot(q[0] - p[0], q[1] - p[1])
        if on:
            seg.append(q)
        if run >= (dash if on else gap):
            if on and len(seg) > 1:
                d.line(seg, fill=color, width=width)
            on, run, seg = not on, 0.0, [q]
    if on and len(seg) > 1:
        d.line(seg, fill=color, width=width)


def render(prj: Project, col: dict, layout: dict, project_dir, color: str | None = None, offsets: dict | None = None,
           drawing_id: str | None = None, skip=(), draw_items: bool = True, zones=ZONES_FILE) -> Image.Image:
    """데이터 집계 포인트 그림. offsets 가 없으면 고객사 폴더의 collect_layout.json 에서 drawing_id 도면의 값을 쓴다.
    draw_items 가 거짓이면 설비 표시를 빼고 그린다(화면 작업판: 설비는 화면이 그린다)."""
    if offsets is None:
        offsets = load_offsets(project_dir, drawing_id)
    if zones is ZONES_FILE:                         # 저장하지 않은 원(수정 창의 미리 보기)이면 그 값을 쓴다
        zones = load_zones(project_dir, drawing_id) if drawing_id else None
    return draw_collect(prj, col, layout_collect(prj, col, layout, project_dir, offsets, color, skip, zones), project_dir, color,
                        draw_items)


def geometry_for_screen(prj: Project, col: dict, layout: dict, project_dir, drawing_id: str | None, skip=(),
                        zones=ZONES_FILE) -> dict:
    """화면의 데이터 집계 포인트 작업판에 줄 값: 그림 크기, 옮길 수 있는 상자(상위 시스템 묶음, 집계 영역, 도면에 없는 그룹),
    누르면 고치는 통신 표기 띠(kind "link", 옮기지 않는다), 설비 표시마다 든 그룹(item_group: {표시 번호: 그룹 id 또는 "office"})."""
    from collection import group_label
    from diagrams import FONT_B, _font
    from hw_diagram import link_pill
    offsets = load_offsets(project_dir, drawing_id)
    if zones is ZONES_FILE:
        zones = load_zones(project_dir, drawing_id)
    geo = layout_collect(prj, col, layout, project_dir, offsets, None, skip, zones)
    boxes = [{"id": h["id"], "kind": h["kind"], "x": round(h["x"], 1), "y": round(h["y"], 1), "w": round(h["w"], 1),
              "h": round(h["h"], 1), "label": h["label"], "offset": offsets.get(h["id"]),
              "sig": f'{h["label"]}|{round(h["w"])}x{round(h["h"])}', **({"axis": h["axis"]} if h.get("axis") else {})}
             for h in geo["handles"]]   # axis: 선의 꺾이는 자리는 한 방향으로만 끈다   # 바뀐 상자 찾기(데이터 수집 구성 창)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for lb in geo["labels"]:                       # 통신 표기 띠: 그림과 같은 자리(link_pill)
        if lb.get("id"):
            x0, y0, x1, y1 = link_pill(lb, probe.textlength(lb["text"], font=_font(FONT_B, 28)))
            boxes.append({"id": lb["id"], "kind": "link", "x": round(x0, 1), "y": round(y0, 1), "w": round(x1 - x0, 1),
                          "h": round(y1 - y0, 1), "label": ("집계 선 표기 " if lb["id"] == "link:upper" else "사무실 선 표기 ") + lb["text"]})
    if geo["direct"]:                              # 집계 원: 표시마다 든 원("@z1")
        item_group = {str(i): ZONE_MARK + a["zone"] for a in geo["areas"] for i in a["idx"]}
    else:
        members, _, office = assign(prj, col, geo["view"])
        item_group = {str(i): gid for gid, m in members.items() for i in [m["collector"], *m["targets"], *m["inputs"]]}
        item_group.update({str(i): "office" for idx in office.values() for i in idx})
    by_id = {g["id"]: g for g in col.get("groups", [])}
    # map: 설치 위치도 좌표(도면 픽셀) -> 이 그림 좌표. 그림 x = (x - x0) * f, y = (y - y0) * f + band.
    # 그림을 왼쪽으로 넓혔으면(_geo 의 ox) 도면 그림이 그만큼 오른쪽에 있으므로 x0 를 줄여 맞춘다
    # 화면이 설비 표시(설치 지점, 카드, 지시선) 손잡이를 겹쳐 이 탭에서도 설치 위치도 배치를 고친다(2026-11-24 사용자 요청)
    bx0, by0 = geo["bounds"][0], geo["bounds"][1]
    return {"w": geo["w"], "h": geo["h"], "map": {"x0": bx0 - geo["ox"] / geo["f"], "y0": by0, "f": geo["f"], "band": geo["band"]},
            "boxes": boxes, "unused": geo["unused"], "areas": len(geo["areas"]), "item_group": item_group,
            # 집계 원(2026-11-26): 원 목록(없으면 None), 처음 원을 만들 때 옮겨 쓸 자동 영역, 연결할 수 있는 상위 시스템
            "zones": zones, "auto_zones": geo["auto_zones"], "uppers": list(col.get("upper") or []),
            # 원마다 상위 시스템까지의 집계 선(2026-11-30 사용자 요청: 원을 고르면 그 원이 집계되는 선까지 강조한다)
            "zone_paths": {a["zone"]: [[round(x, 1), round(y, 1)] for x, y in a["path"]] for a in geo["areas"] if a.get("zone") and a.get("path")},
            "unplaced": [group_label(prj, g) for g in geo["unplaced"]],
            "skipped": [group_label(prj, by_id[gid]) for gid in geo["skipped"] if gid in by_id]}
