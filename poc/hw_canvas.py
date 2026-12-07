"""HW 구성도 '수정2': 좌표 방식 배치(2026-12-02 사용자 결정, docs/hw_canvas_plan.md).

기존 '수정'은 자리를 "자동 배치 + 옮긴 거리"(hw_layout.json)로 두어, 구성이 바뀌거나 상자 하나를 옮기면 다른 상자까지 움직였다.
'수정2'는 상자마다 좌표와 크기를 hw_canvas.json 에 저장하고, 도구는 사람이 시킬 때만 상자를 옮긴다. 기존 '수정'과 hw_layout.json 은 그대로 둔다.

    {"group": {"on": true, "boxes": {"frame:g1": {"x": 120, "y": 620, "w": 640, "h": 900},
                                      "office:tablet_pc": {"x": 1010, "y": 1650, "parts": {"pic": [0, -12]}}},
               "wires": {"wire:obus:0": {"dx": 0, "dy": 14}, "wire:@office:tablet_pc:h": {"dx": 0, "dy": -8}}},
     "process": {...}}

- 그림(group | process)마다 따로 둔다. on: 그 그림이 이 배치를 쓰는 중인지(작업판·문서·PPT 가 따른다, hw_diagram.saved_layout).
- boxes: 열쇠(요소의 뜻, hw_diagram.canvas_keys) → 왼쪽 위 좌표(그림 맞춤 전 좌표)와 크기. 자동 크기는 열 너비 같은 구성에 따라 달라지므로
  크기도 늘 둔다. 글이 바뀐 상자(데이터 항목을 더한 집계 장치, 글을 고친 메모 등)만 구성을 고칠 때 그만큼 늘리거나 줄인다(after_edit).
  parts: 이미지·명칭 조각을 상자 안의 기본 자리에서 옮긴 거리.
  hb: 틀 안에 놓인 메모·붙이지 않은 연결 기기가 틀에 실려 옮겨진 거리(2026-12-07). '원래 위치로'의 기본 자리를 그만큼 옮겨 본다.
- wires: 선 손잡이·통신 표기를 기본 자리에서 옮긴 거리. 상자에 딸린 손잡이는 "wire:@<열쇠>[:h|:v]"로 적는다.
- 좌표가 없는 상자(새 요소)는 든 틀을 따라간 자동 자리에 그리고, fill 이 그 자리를 좌표로 굳힌다(형제와 겹치면 아래 빈 자리, 틀이 좁으면 한 번 늘린다).
"""
from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path

from equipment import Project
from hw_diagram import (FRAME_MIN, HW_CANVAS_FILE, OFFSET_MODES, PIN_MIN, PIN_SKIP, SIZE_KINDS, TIED_PARTS, canvas_keys, size_min,
                        figure_mode, layout_hw, load_offsets, tie_parts)

LIMIT = 40000.0                  # 좌표·거리 값의 한계(잘못된 값이 그림을 끝없이 넓히지 않게)
PAD_X, PAD_BOTTOM, GAP = 14.0, 24.0, 16.0


class CanvasError(ValueError):
    pass


def _file(pdir) -> dict:
    p = Path(pdir) / HW_CANVAS_FILE
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _num(v, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > LIMIT:
        raise CanvasError(f"{what} 값이 올바르지 않습니다")
    return round(float(v), 3)


def clean_fig(raw) -> dict:
    """화면·파일에서 온 배치를 확인해 정리한다. 틀린 값이면 CanvasError."""
    if not isinstance(raw, dict) or not isinstance(raw.get("boxes"), dict):
        raise CanvasError("배치 값이 올바르지 않습니다")
    boxes = {}
    for k, p in raw["boxes"].items():
        if not isinstance(k, str) or not isinstance(p, dict):
            raise CanvasError("배치 값이 올바르지 않습니다")
        pin = {"x": _num(p.get("x"), "자리"), "y": _num(p.get("y"), "자리")}
        if "w" in p or "h" in p:
            pin["w"], pin["h"] = max(1.0, _num(p.get("w"), "크기")), max(1.0, _num(p.get("h"), "크기"))
        parts = {}
        for name, d in (p.get("parts") or {}).items() if isinstance(p.get("parts"), dict) else ():
            if name in ("pic", "name", "text") and isinstance(d, (list, tuple)) and len(d) == 2:
                parts[name] = [_num(d[0], "조각 자리"), _num(d[1], "조각 자리")]
        if parts:
            pin["parts"] = parts
        if p.get("z"):                                # 앞뒤 순서(정수, 클수록 위. 0 은 적지 않는다)
            pin["z"] = int(_num(p["z"], "앞뒤 순서"))
        hb = p.get("hb")                              # 틀에 실려 옮겨진 거리(틀 안에 놓인 메모·연결 기기의 기본 자리를 그만큼 옮겨 본다, move)
        if isinstance(hb, (list, tuple)) and len(hb) == 2:
            hb = [_num(hb[0], "기본 자리"), _num(hb[1], "기본 자리")]
            if hb[0] or hb[1]:
                pin["hb"] = hb
        boxes[k] = pin
    wires = {}
    for k, v in (raw.get("wires") or {}).items() if isinstance(raw.get("wires"), dict) else ():
        if isinstance(k, str) and isinstance(v, dict):
            d = {"dx": _num(v.get("dx", 0), "선 자리"), "dy": _num(v.get("dy", 0), "선 자리")}
            if d["dx"] or d["dy"]:
                wires[k] = d
    line_z = {}                                       # 지시선의 앞뒤 순서(열쇠 "<처음>><끝>", 2026-12-03 사용자 요청: 상자와 함께 판정)
    for k, v in (raw.get("line_z") or {}).items() if isinstance(raw.get("line_z"), dict) else ():
        if isinstance(k, str) and ">" in k:
            line_z[k] = int(_num(v, "앞뒤 순서"))
    return {"on": bool(raw.get("on")), "boxes": boxes, "wires": wires, **({"line_z": line_z} if line_z else {})}


def load_fig(pdir, mode: str) -> dict | None:
    """그 그림의 좌표 배치(쓰는 중이 아니어도). 없거나 읽지 못하면 None."""
    raw = _file(pdir).get(mode)
    try:
        return clean_fig(raw) if raw is not None else None
    except CanvasError:
        return None


def save_fig(pdir, mode: str, fig: dict | None) -> None:
    """그 그림의 좌표 배치를 저장한다(None 이면 지운다). 다른 그림의 것은 그대로 둔다."""
    from equipment import atomic_write
    data = {m: v for m, v in _file(pdir).items() if m in OFFSET_MODES}
    if fig is None:
        data.pop(mode, None)
    else:
        data[mode] = clean_fig(fig)
    p = Path(pdir) / HW_CANVAS_FILE
    if data:
        atomic_write(p, json.dumps({m: data[m] for m in OFFSET_MODES if m in data}, ensure_ascii=False, indent=1))
    elif p.exists():
        p.unlink()


def layout(prj: Project, col: dict, mode: str, fig: dict) -> dict:
    """좌표 배치로 계산한 그림(hw_diagram.layout_hw 의 좌표 방식)."""
    return layout_hw(prj, col, 1.0, None, False, figure_mode(col, mode), pins=fig)


def screen(prj: Project, col: dict, mode: str, fig: dict, geo: dict | None = None) -> dict:
    """화면에 줄 상자 자리(hw_diagram.geometry_for_screen 과 같은 모양). 상자의 offset 은 없고 선 손잡이·표기만 옮긴 거리를 가진다.
    geo: 이미 계산한 layout(같은 배치를 두 번 계산하지 않게).
    상자에는 ckey(좌표 열쇠)와, 기본 자리가 아니면 home(기본 자리까지의 거리, home_moves)을 붙인다. 통신 표기·선 손잡이에는 wkey(저장 열쇠)를 붙인다.
    틀 안에 놓인 메모·붙이지 않은 연결 기기에는 within(그 틀의 id, within_map)을 붙인다."""
    from hw_diagram import geometry_for_screen
    geo = geo or layout(prj, col, mode, fig)
    out = geometry_for_screen(prj, col, False, mode, geo.get("wires") or {}, geo=geo)
    out["fixed"] = True                              # 좌표 방식 배치의 상자 자리라는 표시(화면이 옮긴 거리 대신 더 옮긴 양을 보낸다)
    keys = canvas_keys(geo["boxes"])
    away = home_moves(prj, col, mode, fig, geo)
    inside = within_map(geo["boxes"], col, figure_mode(col, mode))
    for b in out["boxes"]:                            # ckey: 그 상자의 좌표 열쇠(화면이 고른 상자만 최근 저장본으로 돌릴 때 쓴다)
        if b["id"] in keys:
            b["ckey"] = keys[b["id"]]
            if b["id"] in inside:                     # within: 이 상자가 놓인 틀(틀을 옮기면 화면도 함께 옮겨 보인다, 2026-12-07)
                b["within"] = inside[b["id"]]
            if b["id"] in away:                       # home: 기본 자리까지의 거리. 기본 자리에 있으면 없다('원래 위치로', 2026-12-04 사용자 요청)
                b["home"] = [round(away[b["id"]][0], 1), round(away[b["id"]][1], 1)]
        elif b["kind"] in ("link", "wire"):           # wkey: 통신 표기·선 손잡이의 저장 열쇠(fig["wires"]). 옮긴 거리는 offset 에 있다
            b["wkey"] = _wire_key(b["id"], keys)
    return out


def _wire_key(wid: str, keys: dict) -> str:
    """선 손잡이 id(상자 id 기준) → 저장하는 열쇠. 상자에 딸린 손잡이("wire:<상자 id>[:h|:v]")는 상자의 열쇠로 바꾼다."""
    m = re.fullmatch(r"wire:(.+?)(:[hv])?", wid)
    if m and m.group(1) in keys:
        return f"wire:@{keys[m.group(1)]}{m.group(2) or ''}"
    return wid


def _pin_of(b: dict, shift) -> dict:
    return {"x": round(b["x"] - shift[0], 3), "y": round(b["y"] - shift[1], 3), "w": round(b["w"], 3), "h": round(b["h"], 3)}


def freeze(prj: Project, col: dict, mode: str, offsets: dict | None = None) -> dict:
    """지금 그림(기존 방식: 자동 배치 + 위치 조정)을 보이는 모양 그대로 좌표로 굳힌다(docs/hw_canvas_plan.md 4.9).
    선 손잡이와 통신 표기는 굳힌 뒤의 자리가 지금과 같아지게 옮긴 거리를 맞춘다(기본 자리가 두 방식에서 다를 수 있다)."""
    mode = figure_mode(col, mode)
    offsets = load_offsets(prj.base_dir, mode) if offsets is None else offsets
    old = layout_hw(prj, col, 1.0, offsets, False, mode)
    keys = canvas_keys(old["boxes"])
    boxes = {}
    for b in old["boxes"]:
        if b["kind"] in PIN_SKIP:
            continue
        pin = _pin_of(b, old.get("shift", [0.0, 0.0]))
        parts = {k: [offsets[f"{b['id']}#{k}"]["dx"], offsets[f"{b['id']}#{k}"]["dy"]] for k in (b.get("parts") or {}) if f"{b['id']}#{k}" in offsets}
        if parts:
            pin["parts"] = parts
        boxes[keys[b["id"]]] = pin
    wires = {_wire_key(k, keys): {"dx": v["dx"], "dy": v["dy"]} for k, v in offsets.items() if k.startswith(("wire:", "link:"))}
    fig = {"on": False, "boxes": boxes, "wires": wires}
    new = layout(prj, col, mode, fig)

    def spots(geo: dict) -> dict:                     # 손잡이·표기의 그림 맞춤 전 자리(손잡이는 움직이는 방향의 값만)
        sx, sy = geo.get("shift", [0.0, 0.0])
        out = {h["id"]: ((0.0, h["y"] - sy) if h["axis"] == "y" else (h["x"] - sx, 0.0)) for h in geo.get("handles", [])}
        out.update({lb["id"]: (lb["x"] - sx, lb["y"] - sy) for lb in geo["labels"] if lb.get("id")})
        return out
    a, b_ = spots(old), spots(new)
    for wid in a.keys() & b_.keys():
        dx, dy = a[wid][0] - b_[wid][0], a[wid][1] - b_[wid][1]
        if abs(dx) > 1e-6 or abs(dy) > 1e-6:
            k = _wire_key(wid, keys)
            w = wires.get(k) or {"dx": 0.0, "dy": 0.0}
            wires[k] = {"dx": round(w["dx"] + dx, 3), "dy": round(w["dy"] + dy, 3)}
    return clean_fig(fig)


def _hit(a, b, tol: float = 2.0) -> bool:
    return a[0] < b[2] - tol and b[0] < a[2] - tol and a[1] < b[3] - tol and b[1] < a[3] - tol


def fill(prj: Project, col: dict, mode: str, fig: dict) -> dict:
    """좌표 없는 상자(새 요소)의 첫 자리를 정해 저장하고, 없어진 요소의 좌표를 버린다(docs/hw_canvas_plan.md 4.7).
    새 요소는 든 틀을 따라간 자동 자리에 두되, 좌표 있는 형제와 겹치면 그 아래 빈 자리로 내린다. 틀(좌표 있는 조상)이 새 요소를 담지 못하면
    오른쪽·아래로 한 번 늘린다('틀 아래'에 둔 기기는 틀을 늘리지 않는다). 이미 좌표가 있는 요소는 움직이지 않는다."""
    mode = figure_mode(col, mode)
    fig = copy.deepcopy(fig)
    spots = fig["boxes"]
    for _ in range(8):                                # 새 틀 → 그 안의 요소 순서로(부모가 굳은 뒤 자식을 굳힌다)
        geo = layout(prj, col, mode, fig)
        sx, sy = geo.get("shift", [0.0, 0.0])
        keys = canvas_keys(geo["boxes"])
        by_id = {b["id"]: b for b in geo["boxes"]}
        pinned = lambda b: keys[b["id"]] in spots      # noqa: E731
        roots = [b for b in geo["boxes"] if b["kind"] not in PIN_SKIP and not pinned(b)
                 and (b.get("frame") not in by_id or pinned(by_id[b["frame"]]) or by_id[b["frame"]]["kind"] in PIN_SKIP)]
        if not roots:
            break
        auto = None
        # 공정명 띠는 틀 위에 붙어 있다(좌표를 따로 두지 않는다). 새 틀을 형제 아래로 내릴 때 띠 높이만큼 더 띄운다(2026-12-04 사용자 요청으로
        # 빈 공정 틀을 자주 만든다: 새 틀의 띠가 위 틀의 아래쪽을 덮었다)
        band = {h["frame"]: h["h"] for h in geo["boxes"] if h["kind"] == "phead" and h.get("frame")}
        inside = within_map(geo["boxes"], col, mode)  # 틀 안에 놓인 붙이지 않은 연결 기기도 새 요소가 피할 형제로 본다(2026-12-07)
        for b in roots:
            x, y = b["x"] - sx, b["y"] - sy
            bw, bh = b.get("onat") or (b["w"], b["h"])   # 틀에 바로 더한 연결 기기는 오른쪽 열에 둘 때의 크기로(끌어 넣은 것과 같게, 2026-12-07)
            x += (b["w"] - bw) / 2
            fp0 = spots.get(keys.get(b.get("frame"), "")) if b.get("onat") else None
            if fp0 and fp0.get("w", 0) >= bw + 2 * PAD_X:
                # 자동 자리는 자동 배치의 틀 너비로 잡은 칸이라, 사람이 좁힌 틀에서는 오른쪽으로 나가 틀을 넓혔다(옆 틀과 겹친다).
                # 틀 안에 들어가는 기기는 틀의 가로 범위 안에 두고, 겹치면 아래 빈 자리로 내린다
                x = max(fp0["x"] + PAD_X, min(x, fp0["x"] + fp0["w"] - PAD_X - bw))
            kids = [s for s in geo["boxes"] if s.get("frame") == b["id"] and pinned(s) and s["kind"] not in PIN_SKIP]
            if b["kind"] in ("frame", "zone") and kids:
                # 좌표 있는 상자를 품는 새 틀(한 틀로 묶기의 묶음 틀 등): 자동 배치에서의 둘레 간격을 지켜 그 상자들을 감싼다
                if auto is None:
                    auto = {a_["id"]: a_ for a_ in layout(prj, col, mode, {"boxes": {}, "wires": {}})["boxes"]}
                ab, ak = auto.get(b["id"]), [auto[s["id"]] for s in kids if s["id"] in auto]
                if ab is not None and ak:
                    gl, gt = min(k["x"] for k in ak) - ab["x"], min(k["y"] for k in ak) - ab["y"]
                    gr = ab["x"] + ab["w"] - max(k["x"] + k["w"] for k in ak)
                    gb = ab["y"] + ab["h"] - max(k["y"] + k["h"] for k in ak)
                    x0, y0 = min(s["x"] for s in kids) - sx - gl, min(s["y"] for s in kids) - sy - gt
                    x1, y1 = max(s["x"] + s["w"] for s in kids) - sx + gr, max(s["y"] + s["h"] for s in kids) - sy + gb
                    spots[keys[b["id"]]] = {"x": round(x0, 3), "y": round(y0, 3), "w": round(x1 - x0, 3), "h": round(y1 - y0, 3)}
                    continue
            # 형제의 자리는 저장한 좌표로 잰다. 이번에 먼저 둔 새 요소·늘린 틀은 그림(geo)에 아직 옛 자리로 있다(2026-12-03 사용자 지적:
            # 그룹을 여럿 더해 저장하면 새 틀끼리 겹쳤다)
            def rect_of(s: dict) -> tuple:
                p, up = spots.get(keys[s["id"]]) or {}, band.get(s["id"], 0.0)
                if all(k in p for k in ("x", "y", "w", "h")):
                    return (p["x"], p["y"] - up, p["x"] + p["w"], p["y"] + p["h"])
                return (s["x"] - sx, s["y"] - sy - up, s["x"] - sx + s["w"], s["y"] - sy + s["h"])
            sibs = [rect_of(s) for s in geo["boxes"]
                    if s is not b and (s.get("frame") == b.get("frame") or (b.get("frame") and inside.get(s["id"]) == b["frame"]))
                    and s["kind"] not in PIN_SKIP + ("unote", "legend") and pinned(s) and not s.get("inner")]
            if b["kind"] != "unote":                  # 메모는 누른 자리에 둔다(겹쳐도 된다)
                up = band.get(b["id"], 0.0)
                for _n in range(40):
                    hit = [s for s in sibs if _hit((x, y - up, x + bw, y + bh), s)]
                    if not hit:
                        break
                    y = max(s[3] for s in hit) + GAP + up
            spots[keys[b["id"]]] = {"x": round(x, 3), "y": round(y, 3), "w": round(bw, 3), "h": round(bh, 3)}
            if b.get("outside") or b["kind"] == "unote":
                continue
            rect, f = (x, y, x + bw, y + bh), by_id.get(b.get("frame"))
            while f is not None:                       # 틀이 좁으면 한 번 늘린다(안쪽 틀 → 라인 틀)
                fp = spots.get(keys[f["id"]])
                if fp and "w" in fp:
                    fp["w"] = round(max(fp["w"], rect[2] + PAD_X - fp["x"]), 3)
                    fp["h"] = round(max(fp["h"], rect[3] + PAD_BOTTOM - fp["y"]), 3)
                    rect = (fp["x"], fp["y"], fp["x"] + fp["w"], fp["y"] + fp["h"])
                f = by_id.get(f.get("frame"))
    live = set(canvas_keys(layout(prj, col, mode, fig)["boxes"]).values())
    fig["boxes"] = {k: v for k, v in spots.items() if k in live}
    fig["wires"] = {k: v for k, v in (fig.get("wires") or {}).items() if not k.startswith("wire:@") or re.sub(r":[hv]$", "", k[6:]) in live
                    or k[6:] in live}
    links = {f"{il['from']}>{il['to']}" for il in col.get("inner_links") or []}   # 없어진 지시선의 앞뒤 순서는 버린다
    fig["line_z"] = {k: v for k, v in (fig.get("line_z") or {}).items() if k in links}
    return clean_fig(fig)


def after_edit(prj: Project, old: dict, new: dict, mode: str, fig: dict) -> dict:
    """구성을 고친 뒤(old → new) 좌표 배치를 맞춘다. 같은 자리(상자 id)에서 열쇠만 바뀐 요소(이름을 바꾼 상위 시스템 등)는 좌표를 새 열쇠로 옮기고,
    새 요소는 첫 자리를 정하고, 없어진 요소의 좌표는 버린다(fill)."""
    mode = figure_mode(new, mode)
    fig = copy.deepcopy(fig)
    try:
        was = canvas_keys(layout(prj, old, figure_mode(old, mode), fig)["boxes"])
    except Exception:                                  # 옛 구성을 지금은 그릴 수 없으면(설비가 지워진 뒤 등) 옮길 것 없이 채우기만 한다
        was = {}
    now = canvas_keys(layout(prj, new, mode, fig)["boxes"])
    live = set(now.values())
    # 글이 바뀐 상자(데이터 항목을 더한 집계 장치·입력 장치, 글을 고친 메모·글 상자, 이름을 바꾼 상위 시스템)는 자동 크기가 달라진 만큼 크기를 고친다.
    # 높이는 늘 고치고, 너비는 글 길이로 정해지는 상자만 고친다. 글이 그대로인 상자는 자동 크기가 달라져도(열 너비 등) 그대로 둔다
    try:
        a0 = {b["id"]: b for b in layout_hw(prj, old, 1.0, None, False, figure_mode(old, mode))["boxes"]} if was else {}
    except Exception:
        a0 = {}
    a1 = {b["id"]: b for b in layout_hw(prj, new, 1.0, None, False, mode)["boxes"]}
    sig = lambda b: (tuple(b.get("lines") or ()), b.get("name"), b.get("count"))   # noqa: E731
    by_old_key = {k: a0[i] for i, k in was.items() if i in a0}
    for bid, nk in now.items():
        ob, nb = by_old_key.get(nk) or (a0.get(bid) if was.get(bid) not in live else None), a1.get(bid)
        pin = fig["boxes"].get(nk) or fig["boxes"].get(was.get(bid, ""))
        if ob is None or nb is None or pin is None or ob["kind"] != nb["kind"] or sig(ob) == sig(nb):
            continue
        pin["h"] = round(max(PIN_MIN[1], pin["h"] + nb["h"] - ob["h"]), 3)
        if nb["kind"] in ("unote", "ztext", "zlist", "upper", "device"):
            pin["w"] = round(max(PIN_MIN[0], pin["w"] + nb["w"] - ob["w"]), 3)
    for bid, nk in now.items():
        ok = was.get(bid)
        if ok and ok != nk and nk not in fig["boxes"] and ok in fig["boxes"] and ok not in live:
            fig["boxes"][nk] = fig["boxes"].pop(ok)
            for suffix in ("", ":h", ":v"):
                if f"wire:@{ok}{suffix}" in fig["wires"]:
                    fig["wires"][f"wire:@{nk}{suffix}"] = fig["wires"].pop(f"wire:@{ok}{suffix}")
    fig = fill(prj, new, mode, fig)
    return reorder_frames(prj, old, new, mode, fig)


def reorder_frames(prj: Project, old: dict, new: dict, mode: str, fig: dict) -> dict:
    """수집 그룹별 그림에서 열(그룹 틀) 순서만 바뀌었으면 틀을 새 순서의 자리로 옮긴다(안의 상자는 틀을 따라간다). 2026-12-03 사용자 점검:
    좌표 방식은 틀의 좌표를 저장하므로 순서를 바꿔도 그림이 그대로라, 틀을 키보드로 645씩 옮겼다.
    한 줄에 놓인 틀은 왼쪽부터 새 순서로 다시 놓고 틀 사이 간격은 그대로 둔다. 여러 줄이면 옛 순서의 자리(왼쪽 위)를 새 순서에 차례로 준다."""
    from collection import _column_order
    a, b = _column_order(old), _column_order(new)
    if figure_mode(new, mode) != "group" or a == b or sorted(a) != sorted(b):
        return fig
    geo = layout(prj, new, mode, fig)
    by_id = {x["id"]: x for x in geo["boxes"]}
    frames = {gid: by_id.get(f"frame:{gid}") for gid in a}
    if any(f is None for f in frames.values()):
        return fig
    old_seq = [frames[gid] for gid in a]
    if max(f["y"] for f in old_seq) - min(f["y"] for f in old_seq) < 2:    # 한 줄
        xs = sorted(old_seq, key=lambda f: f["x"])
        gaps = [n["x"] - (p["x"] + p["w"]) for p, n in zip(xs, xs[1:])]
        x, spots = xs[0]["x"], {}
        for i, gid in enumerate(b):
            spots[gid] = (x, frames[gid]["y"])
            x += frames[gid]["w"] + (gaps[i] if i < len(gaps) else 0)
    else:
        spots = {gid: (f["x"], f["y"]) for gid, f in zip(b, old_seq)}
    moves = {f"frame:{gid}": {"dx": round(spots[gid][0] - frames[gid]["x"], 3), "dy": round(spots[gid][1] - frames[gid]["y"], 3)}
             for gid in b if spots[gid] != (frames[gid]["x"], frames[gid]["y"])}
    return move(prj, new, mode, fig, {"move": moves}) if moves else fig


def _delta(v, what: str) -> tuple[float, float]:
    if not isinstance(v, dict):
        raise CanvasError(f"{what} 값이 올바르지 않습니다")
    return _num(v.get("dx", 0), what), _num(v.get("dy", 0), what)


LOOSE_KINDS = ("unote", "office")   # 틀에 딸리지 않는 상자: 도면에서 추가한 메모, 붙이지 않은 연결 기기


def within_map(boxes: list[dict], col: dict, mode: str) -> dict[str, str]:
    """틀에 딸리지 않는 상자(도면 메모, 붙이지 않은 연결 기기) id → 그 상자가 놓인 틀의 id(2026-12-07 사용자 목표: 장소 이름·데이터 항목을
    메모로 적어 공정 틀 안에 배치한다. 틀을 옮기면 틀 안에 보이는 것이 함께 움직여야 한다. Figma 의 프레임과 같다).
    가운데가 틀 사각형 안에 있으면 그 틀(겹치면 가장 작은 틀)에 놓인 것으로 본다. 그룹(obj_groups)으로 묶은 것 가운데 어느 틀에도 놓이지 않은
    메모·연결 기기는 그룹의 나머지가 모두 한 틀에 있으면(틀에 붙인 기기 포함) 그 틀을 따른다. boxes: 옮기기 직전의 배치(layout)."""
    by_id = {b["id"]: b for b in boxes}
    frames = [b for b in boxes if b["kind"] == "frame"]
    loose = [b for b in boxes if b["kind"] in LOOSE_KINDS and b.get("frame") not in by_id]
    out = {}
    for b in loose:
        cx, cy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
        hits = [f for f in frames if f["x"] <= cx <= f["x"] + f["w"] and f["y"] <= cy <= f["y"] + f["h"]]
        if hits:
            out[b["id"]] = min(hits, key=lambda f: f["w"] * f["h"])["id"]
    ids = {k: i for i, k in canvas_keys(boxes).items()}
    free = {b["id"] for b in loose} - set(out)
    for g in col.get("obj_groups") or []:
        mem = [ids[k] for k in g.get("keys") or [] if k in ids] if g.get("fig") == mode else []
        if not free.intersection(mem):
            continue
        homes = {out.get(i) or (by_id[i].get("frame") if (by_id.get(by_id[i].get("frame")) or {}).get("kind") == "frame" else None) for i in mem}
        homes.discard(None)
        if len(homes) == 1:
            out.update({i: next(iter(homes)) for i in mem if i in free})
    return out


def move(prj: Project, col: dict, mode: str, fig: dict, data: dict) -> dict:
    """화면에서 옮긴 것을 좌표에 더한다. data: {"move": {상자 id: {dx, dy}}, "size": {상자 id: {dx, dy}}, "part": {"<상자 id>#<조각>": {dx, dy}},
    "wire": {손잡이·표기 id: {dx, dy}}}. 모두 지금 그림에서 더 옮긴 거리다(좌표가 아니다. 그림 맞춤이 민 거리와 관계없다).
    틀을 옮기면 그 안의 상자(든 틀을 따라가는 상자)도 함께 옮긴다. 함께 고른 안쪽 상자는 제 거리만큼만 옮긴다(두 번 옮기지 않는다).
    틀 안에 놓인 메모·붙이지 않은 연결 기기(within_map)도 틀과 함께 옮기고, 실려 간 거리를 hb 에 더해 둔다(home_moves 가 기본 자리를 그만큼
    옮겨 본다). 크기만 바꾸는 틀은 화면이 안의 것에 거리 0 을 함께 보내므로 옮기지 않는다."""
    mode = figure_mode(col, mode)
    fig = fill(prj, col, mode, fig)                   # 좌표 없는 상자가 남아 있지 않게
    geo = layout(prj, col, mode, fig)
    shift = geo.get("shift", [0.0, 0.0])
    keys = canvas_keys(geo["boxes"])
    by_id = {b["id"]: b for b in geo["boxes"]}
    spots, wires = fig["boxes"], fig["wires"]
    moves = {k: _delta(v, "옮긴 거리") for k, v in (data.get("move") or {}).items() if k in by_id}
    inside = within_map(geo["boxes"], col, mode) if any(by_id[k]["kind"] == "frame" for k in moves) else {}
    for b in geo["boxes"]:
        if b["kind"] in PIN_SKIP:
            continue
        d, fid, depth = moves.get(b["id"]), b.get("frame"), 0
        rode = d is None and fid not in by_id and b["id"] in inside   # 틀에 딸리지 않았지만 틀 안에 놓인 것
        if rode:
            fid = inside[b["id"]]
        while d is None and fid in by_id and depth < 6:   # 가장 가까운 옮긴 조상 틀
            d, fid, depth = moves.get(fid), by_id[fid].get("frame"), depth + 1
        if d and (d[0] or d[1]):
            pin = spots.setdefault(keys[b["id"]], _pin_of(b, shift))
            pin["x"], pin["y"] = round(pin["x"] + d[0], 3), round(pin["y"] + d[1], 3)
            if rode:
                hb = pin.get("hb") or [0.0, 0.0]
                pin["hb"] = [round(hb[0] + d[0], 3), round(hb[1] + d[1], 3)]
    for bid, v in (data.get("size") or {}).items():
        b = by_id.get(bid)
        if b is None or b["kind"] not in SIZE_KINDS:
            continue
        dx, dy = _delta(v, "크기")
        lo = size_min(b["kind"])
        pin = spots.setdefault(keys[bid], _pin_of(b, shift))
        pin["w"], pin["h"] = round(max(lo[0], b["w"] + dx), 3), round(max(lo[1], b["h"] + dy), 3)
    tied = set()                                       # 이미지·명칭은 하나만 옮겨도 둘 다 옮긴다(둘 다 보내면 한 번만, hw_diagram.tie_parts)
    for pid, v in (data.get("part") or {}).items():
        bid, _, name = pid.partition("#")
        b = by_id.get(bid)
        if b is None or name not in (b.get("parts") or {}):
            continue
        if name in TIED_PARTS:
            if bid in tied:
                continue
            tied.add(bid)
        dx, dy = _delta(v, "조각 자리")
        pin = spots.setdefault(keys[bid], _pin_of(b, shift))
        now = tie_parts(pin.get("parts") or {})
        for n in (TIED_PARTS if name in TIED_PARTS else (name,)):
            if n in b["parts"]:
                cur = now.get(n) or [0.0, 0.0]
                pin.setdefault("parts", {})[n] = [round(cur[0] + dx, 3), round(cur[1] + dy, 3)]
    known = {h["id"] for h in geo.get("handles", [])} | {lb["id"] for lb in geo["labels"] if lb.get("id")}
    for wid, v in (data.get("wire") or {}).items():
        if wid not in known:
            continue
        dx, dy = _delta(v, "선 자리")
        k = _wire_key(wid, keys)
        cur = wires.get(k) or {"dx": 0.0, "dy": 0.0}
        wires[k] = {"dx": round(cur["dx"] + dx, 3), "dy": round(cur["dy"] + dy, 3)}
    return clean_fig(fig)


HOME_TOL = 0.5                   # 기본 자리와 같다고 보는 차이(저장하는 좌표는 소수 셋째 자리까지, 화면에는 첫째 자리까지 준다)


def home_moves(prj: Project, col: dict, mode: str, fig: dict, geo: dict | None = None) -> dict[str, tuple[float, float]]:
    """상자 id → 기본 자리까지의 거리 (dx, dy). 기본 자리에 있는 상자는 넣지 않는다('원래 위치로', 2026-12-04 사용자 요청: 모든 요소에).
    기본 자리는 자동 배치(위치 조정이 없는 초안 배치, auto_place 의 그림 전체와 같다)의 자리다. 틀·구역 안의 상자는 든 틀이 자동 자리에서 옮겨진
    만큼 함께 옮긴 자리(틀 안의 자동 자리)다. 틀을 옮겨 둔 것만으로 안의 상자가 기본 자리를 벗어난 것이 되지 않는다. 틀의 크기를 왼쪽·위로 바꾼
    때에도 그렇게 보도록 틀의 오른쪽·아래 변이 옮겨진 만큼 옮긴 자리도 기본 자리로 친다(돌릴 때는 틀의 왼쪽 위를 기준으로 한다).
    틀 안에 놓인 메모·붙이지 않은 연결 기기는 틀에 딸린 상자가 아니지만, 틀에 실려 옮겨진 거리(좌표의 hb, move)만큼 옮긴 자리를 기본 자리로 친다
    (2026-12-07: 틀을 옮기면 함께 옮겨지므로, 그것만으로 '원래 위치로'가 생기지 않게).
    이미지·명칭 조각을 옮겨 둔 상자는 거리가 0 이어도 넣는다. geo: 이미 계산한 layout(같은 배치를 두 번 계산하지 않게)."""
    mode = figure_mode(col, mode)
    geo = geo or layout(prj, col, mode, fig)
    base = layout_hw(prj, col, 1.0, {}, False, mode)
    (sx, sy), (ax, ay) = geo.get("shift", [0.0, 0.0]), base.get("shift", [0.0, 0.0])
    auto = {b["id"]: b for b in base["boxes"]}
    by_id = {b["id"]: b for b in geo["boxes"]}
    keys = canvas_keys(geo["boxes"])
    out = {}
    for b in geo["boxes"]:
        a = auto.get(b["id"])
        if b["kind"] in PIN_SKIP or a is None:
            continue
        need = [(a["x"] - ax) - (b["x"] - sx), (a["y"] - ay) - (b["y"] - sy)]   # 그림 맞춤이 민 거리를 뺀 좌표로 잰다
        fid, depth = b.get("frame"), 0
        while fid in by_id and fid not in auto and depth < 6:
            fid, depth = by_id[fid].get("frame"), depth + 1
        if fid in by_id and fid in auto:
            f, fa = by_id[fid], auto[fid]
            lead = ((f["x"] - sx) - (fa["x"] - ax), (f["y"] - sy) - (fa["y"] - ay))   # 틀의 왼쪽 위가 옮겨진 거리
            tail = (lead[0] + f["w"] - fa["w"], lead[1] + f["h"] - fa["h"])           # 틀의 오른쪽 아래가 옮겨진 거리
            for n in (0, 1):
                need[n] = 0.0 if abs(need[n] + tail[n]) <= HOME_TOL else need[n] + lead[n]
        pin = (fig.get("boxes") or {}).get(keys[b["id"]]) or {}
        if pin.get("hb") and b.get("frame") not in by_id:   # 틀에 실려 옮겨진 메모·붙이지 않은 연결 기기: 기본 자리도 그만큼 옮겨 본다(move)
            need = [need[0] + pin["hb"][0], need[1] + pin["hb"][1]]
        need = [0.0 if abs(v) <= HOME_TOL else v for v in need]
        parts = pin.get("parts") or {}
        if need[0] or need[1] or any(d[0] or d[1] for d in parts.values()):
            out[b["id"]] = (need[0], need[1])
    return out


def home(prj: Project, col: dict, mode: str, fig: dict, ids) -> dict:
    """원래 위치로(2026-12-04 사용자 요청: 모든 요소에): ids 의 상자를 기본 자리(home_moves)로 옮기고 이미지·명칭 조각의 옮긴 거리를 지운다.
    위치만 돌린다(크기는 그대로다). 틀·구역을 돌리면 안의 상자는 틀과 함께 옮긴다(틀 안에서의 자리와 크기는 그대로). 통신 표기와 선 손잡이
    ("link:…", "wire:…")는 옮긴 거리를 지워 선 위 기본 자리로 돌린다. 고르지 않은 상자는 움직이지 않는다."""
    mode = figure_mode(col, mode)
    fig = fill(prj, col, mode, fig)
    geo = layout(prj, col, mode, fig)
    keys = canvas_keys(geo["boxes"])
    by_id = {b["id"]: b for b in geo["boxes"]}
    ids = list(dict.fromkeys(i.split("#")[0] for i in ids or [] if isinstance(i, str)))
    lines = {h["id"] for h in geo.get("handles", [])} | {lb["id"] for lb in geo["labels"] if lb.get("id")}
    for wid in ids:
        if wid in lines:
            fig["wires"].pop(_wire_key(wid, keys), None)
    pick = [i for i in ids if i in by_id and by_id[i]["kind"] not in PIN_SKIP]

    inside = within_map(geo["boxes"], col, mode)     # 틀 안에 놓인 메모·연결 기기: 틀과 함께 돌린다(2026-12-07)

    def above(bid: str) -> list[str]:                 # 든 틀(가까운 것부터). 틀에 딸리지 않은 것은 놓인 틀부터
        out, fid = [], by_id[bid].get("frame")
        if fid not in by_id:
            fid = inside.get(bid)
        while fid in by_id and len(out) < 6:
            out.append(fid)
            fid = by_id[fid].get("frame")
        return out
    away, total, rode = home_moves(prj, col, mode, fig, geo), {}, {}
    for bid in sorted(pick, key=lambda i: len(above(i))):   # 바깥 틀부터: 함께 고른 안쪽 상자는 틀이 옮겨진 뒤의 틀 안 기본 자리로 간다
        own = away.get(bid, (0.0, 0.0))
        up = next((total[f] for f in above(bid) if f in total), (0.0, 0.0))
        total[bid] = (own[0] + up[0], own[1] + up[1])
        if bid in inside and (up[0] or up[1]):        # 함께 고른 틀에 실려 간 거리(move 는 따로 고른 상자의 hb 를 고치지 않는다)
            rode[bid] = up
    fig = move(prj, col, mode, fig, {"move": {i: {"dx": round(d[0], 3), "dy": round(d[1], 3)} for i, d in total.items()}})
    for bid in pick:
        pin = fig["boxes"].get(keys[bid]) or {}
        pin.pop("parts", None)
        if bid in rode:
            hb = pin.get("hb") or [0.0, 0.0]
            pin["hb"] = [round(hb[0] + rode[bid][0], 3), round(hb[1] + rode[bid][1], 3)]
    return clean_fig(fig)


def auto_place(prj: Project, col: dict, mode: str, fig: dict, ids=None) -> dict:
    """자동 정렬(docs/hw_canvas_plan.md 4.7, 사람이 누를 때만): ids 가 없으면 그림 전체를 초안 배치(자동 배치)로 다시 놓는다.
    ids 를 주면 그 상자만이다: 틀·구역이면 안의 상자를 그 틀 안의 자동 자리로 다시 놓고 틀 크기를 자동 크기로, 그 밖의 상자는 든 틀 안의 자동 자리로.
    고르지 않은 상자는 움직이지 않는다. 선 손잡이·표기는 전체일 때만 기본 자리로 돌린다."""
    mode = figure_mode(col, mode)
    if not ids:
        return {**freeze(prj, col, mode, {}), "on": bool(fig.get("on"))}
    fig = fill(prj, col, mode, fig)
    geo = layout(prj, col, mode, fig)
    keys = canvas_keys(geo["boxes"])
    by_id = {b["id"]: b for b in geo["boxes"]}
    frames = []
    for bid in ids:
        b = by_id.get(bid)
        if b is None or b["kind"] in PIN_SKIP:
            continue
        if b["kind"] in ("frame", "zone"):
            frames.append(bid)
            pin = fig["boxes"][keys[bid]]
            fig["boxes"][keys[bid]] = {"x": pin["x"], "y": pin["y"]}      # 자리는 그대로, 크기는 자동 크기로
            for c in geo["boxes"]:                    # 안의 상자(안쪽 틀 안의 것까지)
                fid, depth = c.get("frame"), 0
                while fid in by_id and depth < 6:
                    if fid == bid:
                        fig["boxes"].pop(keys[c["id"]], None)
                        break
                    fid, depth = by_id[fid].get("frame"), depth + 1
        else:
            fig["boxes"].pop(keys[bid], None)
    fig = fill(prj, col, mode, fig)
    geo = layout(prj, col, mode, fig)
    for b in geo["boxes"]:                            # 크기를 비워 둔 틀은 지금 크기(자동 크기)로 굳힌다
        if b["id"] in frames:
            pin = fig["boxes"][canvas_keys(geo["boxes"])[b["id"]]]
            pin["w"], pin["h"] = round(b["w"], 3), round(b["h"], 3)
    return clean_fig(fig)


def fit_frame(prj: Project, col: dict, mode: str, fig: dict, bid: str) -> dict:
    """내용에 맞춤: 틀·구역의 크기를 안에 든 상자('틀 아래'에 둔 기기와 메모는 빼고)에 맞춘다. 안의 상자는 움직이지 않는다.
    왼쪽·위로 나간 상자가 있으면 틀의 왼쪽·위도 그만큼 넓힌다. 안에 든 것이 없으면 그대로 둔다."""
    mode = figure_mode(col, mode)
    fig = fill(prj, col, mode, fig)
    geo = layout(prj, col, mode, fig)
    sx, sy = geo.get("shift", [0.0, 0.0])
    keys = canvas_keys(geo["boxes"])
    by_id = {b["id"]: b for b in geo["boxes"]}
    f = by_id.get(bid)
    if f is None or f["kind"] not in ("frame", "zone"):
        raise CanvasError("틀을 선택하십시오")

    def inside(b: dict) -> bool:
        fid, depth = b.get("frame"), 0
        while fid in by_id and depth < 6:
            if fid == bid:
                return True
            fid, depth = by_id[fid].get("frame"), depth + 1
        return False
    inner = [b for b in geo["boxes"] if inside(b) and b["kind"] not in PIN_SKIP + ("unote",) and not b.get("outside") and not b.get("inner")]
    if not inner:
        return fig
    x0, y0 = min(b["x"] for b in inner) - sx - PAD_X, min(b["y"] for b in inner) - sy - PAD_X
    x1, y1 = max(b["x"] + b["w"] for b in inner) - sx + PAD_X, max(b["y"] + b["h"] for b in inner) - sy + PAD_BOTTOM
    pin = fig["boxes"][keys[bid]]
    x0, y0 = min(x0, pin["x"]), min(y0, pin["y"])        # 위·왼쪽은 넓히기만(공정명 띠·제목 자리를 지킨다)
    pin.update(x=round(x0, 3), y=round(y0, 3), w=round(max(FRAME_MIN, x1 - x0), 3), h=round(max(FRAME_MIN, y1 - y0), 3))
    return clean_fig(fig)


def order(prj: Project, col: dict, mode: str, fig: dict, ids, how: str) -> dict:
    """앞뒤 순서(2026-12-03 사용자 요청: 도형·이미지·상자 중 어느 것이 위이고 아래인지 정한다). how: front(맨 앞으로) | back(맨 뒤로) |
    forward(앞으로, 겹친 것 중 바로 위의 것보다 하나 위) | backward(뒤로, 겹친 것 중 바로 아래 것보다 하나 아래).
    값은 상자의 z(정수, 기본 0, 클수록 위에 그린다, hw_diagram.z_order). 틀은 순서와 관계없이 늘 상자 아래에 그린다.
    지시선(ids 의 "ilink:<번호>")도 상자와 함께 판정한다(같은 날 사용자 요청). 선의 값은 line_z["<처음>><끝>"], 정하지 않았으면 두 끝 상자 중 큰 z."""
    if how not in ("front", "back", "forward", "backward"):
        raise CanvasError("알 수 없는 순서입니다")
    mode = figure_mode(col, mode)
    fig = fill(prj, col, mode, fig)
    geo = layout(prj, col, mode, fig)
    keys = canvas_keys(geo["boxes"])
    links = col.get("inner_links") or []
    items = {}                                         # id → [사각형, z, 저장 열쇠(상자 열쇠 | 선 열쇠)]
    for b in geo["boxes"]:
        if b["kind"] not in PIN_SKIP:
            items[b["id"]] = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]), int((fig["boxes"].get(keys[b["id"]]) or {}).get("z", 0)),
                              ("box", keys[b["id"]])]
    for ln in geo["lines"]:
        if "z" in ln and ln.get("ilink") is not None and ln["ilink"] < len(links):
            xs, ys = [p[0] for p in ln["pts"]], [p[1] for p in ln["pts"]]
            il = links[ln["ilink"]]
            items[f"ilink:{ln['ilink']}"] = [(min(xs) - 4, min(ys) - 4, max(xs) + 4, max(ys) + 4), int(ln["z"]),
                                             ("line", f"{il['from']}>{il['to']}")]
    pick = [i for i in dict.fromkeys(i.split("#")[0] for i in ids if isinstance(i, str)) if i in items]
    if not pick:
        raise CanvasError("상자나 지시선을 선택하십시오")
    others = [i for i in items if i not in pick]

    def over(a, b):
        (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = items[a][0], items[b][0]
        return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1
    for i in pick:
        z = items[i][1]
        if how == "front":
            z = max([items[o][1] for o in others] + [z - 1]) + 1
        elif how == "back":
            z = min([items[o][1] for o in others] + [z + 1]) - 1
        else:
            near = [items[o][1] for o in others if over(o, i) and (items[o][1] >= z if how == "forward" else items[o][1] <= z)]
            z = (min(near) + 1 if near else z + 1) if how == "forward" else (max(near) - 1 if near else z - 1)
        items[i][1] = z
        what, key = items[i][2]
        if what == "line":                             # 선은 정한 값을 그대로 둔다(0 이어도 두 끝 상자를 따르지 않게)
            fig.setdefault("line_z", {})[key] = z
            continue
        pin = fig["boxes"].setdefault(key, {})
        if z:
            pin["z"] = z
        else:
            pin.pop("z", None)
    return clean_fig(fig)


def drop_ops(mode: str, boxes: list[dict], bid: str, dx: float, dy: float) -> tuple[list[dict], dict, str]:
    """상자를 끌어 놓았을 때 소속을 바꿀 구성 작업(docs/hw_canvas_plan.md 4.4). '수정2'에서는 **놓은 자리가 소속을 정한다**
    (2026-12-03 사용자 결정: 연결 설정 창의 '붙일 곳'·'배치할 자리'를 빼고 놓은 자리로 정한다. 전에는 7장 결정 2로 다른 틀 안에 놓을 때만 바꿨다).
    - 가운데가 다른 틀 안: 공정별 그림의 공정 공간이면 그 그룹의 공정(연결 기기는 그 공정에 붙임), 그룹별 그림의 그룹 틀이면 연결 기기·사람 입력
      그룹을 그 그룹에 붙인다(틀 안).
    - 가운데가 어느 틀에도 들지 않음: 붙여 둔 연결 기기·사람 입력 그룹(그룹별 그림)을 뗀다. 수집 그룹(집계 장치 등)의 공정은 그대로다.
    연결 기기의 붙일 곳은 이 그림의 것만 바꾼다(작업의 fig, collection.apply_edit 의 set_office_at: 다른 그림의 붙일 곳은 그대로, 2026-12-07).
    돌려주는 값: (작업 목록, 함께 옮길 상자 {id: (dx, dy)}, 알림 글)."""
    here = "process" if mode == "process" else "group"
    box = next((b for b in boxes if b["id"] == bid), None)
    if box is None:
        return [], {}, ""
    cx, cy = box["x"] + box["w"] / 2 + dx, box["y"] + box["h"] / 2 + dy
    frames = [b for b in boxes if b["kind"] == "frame"]
    hits = [f for f in frames if f["x"] <= cx <= f["x"] + f["w"] and f["y"] <= cy <= f["y"] + f["h"]]
    hit = min(hits, key=lambda f: f["w"] * f["h"]) if hits else None
    gm = re.fullmatch(r"group:([^/]+)/(collector|plc|target:\d+|input:(\d+))", bid)
    mm = re.fullmatch(r"manual:(.+)", bid)
    om = re.fullmatch(r"office:(\d+)", bid)
    ops, msg, together = [], "", {bid: (dx, dy)}
    if hit is None:                                  # 모든 틀 밖: 붙여 둔 기기를 뗀다
        attached = str(box.get("frame") or "").startswith(("frame:", "pframe:"))
        if om and attached:
            ops.append({"op": "set_office_at", "index": int(om.group(1)), "fig": here})
        elif mm and attached and mode != "process":
            ops.append({"op": "set_host", "id": mm.group(1), "host": ""})
        return ops, together, "붙일 곳을 해제했습니다" if ops else msg
    if hit["id"] == box.get("frame"):
        return ops, together, msg
    if mode == "process" and hit["id"].startswith("pframe:"):
        p = hit["id"][len("pframe:"):]
        if om:
            ops.append({"op": "set_office_at", "index": int(om.group(1)), "space": p, "fig": here})
        elif mm or (gm and not gm.group(3)):
            gid = (mm or gm).group(1)
            ops.append({"op": "set_process", "id": gid, "process": p})
            together = {b["id"]: (dx, dy) for b in boxes if b["id"] == bid or b["id"].startswith(f"group:{gid}/")}   # 그 그룹의 상자를 함께
        msg = f"'{p}' 공정으로 옮겼습니다" if ops else ""
    elif mode != "process" and hit["id"].startswith("frame:"):
        host = hit["id"][len("frame:"):]
        if om:
            ops.append({"op": "set_office_at", "index": int(om.group(1)), "host": host, "fig": here})
        elif mm:
            ops.append({"op": "set_host", "id": mm.group(1), "host": host})
        msg = "끌어 놓은 그룹에 붙였습니다" if ops else ""
    return ops, together, msg


def copy_keys(old: dict, new: dict, keys: list[str]) -> list[tuple[str, str]]:
    """복제(collection.apply_edit 의 copy_objs)가 만든 것의 열쇠 [(원래 열쇠, 새 열쇠)]. 새 연결 기기는 office 끝에, 새 메모는 notes 끝에
    keys 의 순서대로 붙는다."""
    offs = [k for k in keys if k.startswith("office:")]
    nts = [k for k in keys if k.startswith("note:")]
    new_off = (new.get("office") or [])[len(old.get("office") or []):]
    new_nts = (new.get("notes") or [])[len(old.get("notes") or []):]
    return list(zip(offs, ["office:" + k for k in new_off])) + list(zip(nts, ["note:" + n["id"] for n in new_nts]))


def copy_pins(fig: dict, pairs: list[tuple[str, str]], dx: float, dy: float) -> dict:
    """복제한 것의 좌표를 원래 것에서 (dx, dy) 옮긴 자리·같은 크기로 둔다(이미지·명칭 조각의 자리, 앞뒤 순서도 같다)."""
    fig = copy.deepcopy(fig)
    for ok, nk in pairs:
        src = fig["boxes"].get(ok)
        if src:
            pin = copy.deepcopy(src)             # 틀에 실려 옮겨진 거리(hb)도 그대로(기본 자리가 원래 것과 같은 관계로 남는다)
            pin["x"], pin["y"] = round(pin["x"] + dx, 3), round(pin["y"] + dy, 3)
            fig["boxes"][nk] = pin
    return clean_fig(fig)


def ensure(prj: Project, col: dict, mode: str) -> tuple[dict, bool]:
    """그 그림의 좌표 배치를 돌려준다. 없으면 지금 그림을 굳혀 만들고(아직 쓰는 중은 아니다), 있으면 새 요소·없어진 요소를 맞춘다.
    돌려주는 값: (배치, 파일과 달라졌는지)."""
    mode = figure_mode(col, mode)
    cur = load_fig(prj.base_dir, mode)
    if cur is None:
        return freeze(prj, col, mode), True
    fig = fill(prj, col, mode, cur)
    return fig, fig != cur


def sync_after_edit(pdir, prj: Project, old: dict, new: dict) -> None:
    """구성(collection.json)을 고쳐 저장한 뒤 부른다: 좌표 배치가 있는 그림마다 after_edit 로 맞춰 저장한다. 어느 창에서 고쳤든 같다."""
    for mode in OFFSET_MODES:
        cur = load_fig(pdir, mode)
        if cur is None:
            continue
        fig = after_edit(prj, old, new, mode, cur)
        if fig != cur:
            save_fig(pdir, mode, fig)
