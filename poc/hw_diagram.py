"""2.1 HW 구성도(라인 묶음 양식): 자동 배치와 상자별 위치 조정.

기준 양식(사용자 첨부 예시, 2026-11-18): 위에 상위 시스템 사슬(MES → VPN 라우터 → Edge PC), 그 아래 집계 버스(OPC-UA 등),
라인 묶음 머리 띠("두부라인_제조실" 등), 수집 그룹마다 한 열(데이터 수집장치 → PLC → 대상 설비)을 둥근 틀로 감싸고,
열 아래에 입력 장치(POP, 바코드 프린터·스캐너)를 TCP-IP 선으로 잇는다. 오른쪽 열은 사무실 기기(관제 모니터, PC, Mobile).

- 자동 배치(layout_hw): 수집 구성(collection.json)으로 상자 위치를 계산한다. 상자마다 고정 식별자가 있다.
- 위치 조정(hw_layout.json): 사용자가 화면에서 옮긴 상자만 {식별자: {"dx", "dy"}} (자동 배치에서 옮긴 거리)로 남긴다.
  열 틀(frame:<그룹>)을 옮기면 그 열의 상자(집계 장치, PLC, 대상, 입력 장치)가 함께 옮겨진다. 선은 상자 위치에서 다시 잇는다.
  구조가 바뀌어 없어진 식별자의 기록은 쓰지 않는다(unused_offsets 로 알린다).
- 그리기(draw_hw): 화면 미리 보기와 문서에 넣는 그림이 같은 함수로 그린다. 좌표 단위는 너비 2400 의 그림 픽셀이다.
- 2026-11-24 Figma "HW구성도_양식" 반영: 집계 장치·PLC 묶음 상자(wraps), 공정 열의 사슬을 가로로 나란히, 입력 장치를 틀 안으로,
  사진 든 상위 시스템 둥근 상자, 사무실 기기 상자 없음. 설계는 docs/collection.md 4장.
색: 신규·기존 장비 색(빨간색 금지, 예시의 빨간 점선 대신 신규 장비 색). 설계는 docs/hw_diagram_legend_plan.md 5장.
"""
from __future__ import annotations

import json
import re
import math
from pathlib import Path

from PIL import Image, ImageDraw

from collection import OFFICE_SIDES, display_name, kind_of, manual_box, office_base, resolve
from equipment import Project, project_colors

W = 2400                      # 좌표 단위의 그림 너비
HW_LAYOUT_FILE = "hw_layout.json"
INK, SUB, FRAME = "#1F1F1F", "#595959", "#404040"
NOTE_LINE, NOTE_SUB, NOTE_FILL = "#3E8E41", "#2E75B6", "#FFF200"   # 상위 시스템 옆 상자 테두리·둘째 줄 글자, 메모 바탕(Figma 풀잎라인 v5.0)
NET = "#1F4E79"               # 사무실·입력 장치 선(TCP-IP, 짙은 남색)
FLOW = "#8C8C8C"              # 공정 순서 화살표(2026-12-02, 장비 색·통신 선과 겹치지 않는 회색)
MIN_COL_W = 420               # 열이 이보다 좁아지면 다음 줄로 나눈다(담꽃 v3.1 2.1 처럼 4열씩)
UPPER_PIC_W = 170             # 사진이 있는 상위 시스템 상자의 사진 칸 너비
WRAP_PAD = 12                 # 집계 장치·PLC 묶음 상자와 안쪽 상자 사이 여백
# 공간(공정 틀)의 모양(2026-11-26 사용자 요청: Figma HW구성도_양식·풀잎라인·담꽃의 2.1 대로). 원본 PPT(HW구성도_양식.pptx 3쪽)의 값:
# 틀은 왼쪽 위·오른쪽 아래만 둥근 사각형(round2DiagRect, 반지름 짧은 변의 1/6)에 그림자, 공정명은 틀 바로 위의 분홍 띠(FFA5A5 90%, 24pt 굵게).
# 공정을 넣지 않은 공간은 띠가 없다(풀잎라인 v5.0). 집계 선은 공간 틀 안 위쪽을 지난다
PROCESS_FILL = "#FFAEAE"      # 공정명 띠(분홍. 장비 색이 아니므로 빨간색 금지 규칙과 별개)
BAND_H = 72                   # 공정명 띠 높이
FRAME_OVER = 34               # 공간 틀 위 변이 집계 선보다 위에 있는 거리(선이 틀 안을 지난다)
SHADOW = "#C9C9C9"            # 공간 틀 그림자
LINK_W = 2                    # 집계 장치·PLC·대상 설비 사이의 가는 점선(양식 1pt)
LINK_ROOM = 64                # 공정명 띠 위의 빈 높이: 집계 선 표기 띠(높이 44)가 상위 시스템과 공정명 띠 사이에 들어간다


BELOW_GAP = 90                # 틀 아래에 둔 기기의 위 여백. TCP-IP 선이 기기 위 50 에 지나므로 틀 테두리와 겹치지 않게 그보다 넉넉히
EMPTY_FRAME_H = 160           # 안에 든 것이 없는 공정 공간 틀의 높이
EMPTY_SPACE_H = 360           # 처음부터 든 것이 없는 공정 공간(틀만 그리는 빈 그룹의 공정)의 높이: 연결 기기 하나와 그 위 선이 들어간다(2026-12-04)
FRAME_IN = 20                 # 공정 공간 틀에 끌어 넣은 상자를 틀 위쪽에서 띄우는 거리
WIDE_SIDE, WIDE_MID, WIDE_TEXT = 0.28, 0.34, 0.34   # 넓은 입력 장치의 왼쪽 제목·가운데 사진과 이름·오른쪽 데이터 목록 너비 비율


def frame_radius(w: float, h: float) -> float:
    """공간 틀의 둥근 모서리 반지름(양식 round2DiagRect 의 짧은 변 1/6, 넓은 틀에서 너무 커지지 않게 80 까지)."""
    return min(80.0, min(w, h) / 6)


def corner_radius(fb: dict, rects: list) -> float:
    """틀의 둥근 모서리 반지름: 양식 값(frame_radius)에서, 안에 든 상자 rects [(x0, y0, x1, y1)] 의 모서리가 둥근 모서리(왼쪽 위·
    오른쪽 아래) 밖으로 나가지 않을 만큼 줄인다(2026-11-30 사용자 요청: 대상 설비 상자의 아래 모서리가 틀 밖으로 삐져나왔다).
    모서리에서 (px, py) 떨어진 점은 반지름 r 이 px + py + sqrt(2·px·py) 이하일 때 둥근 모서리 안에 있다."""
    r = frame_radius(fb["w"], fb["h"])
    for x0, y0, x1, y1 in rects:
        for px, py in ((x0 - fb["x"], y0 - fb["y"]), (fb["x"] + fb["w"] - x1, fb["y"] + fb["h"] - y1)):
            if 0 <= px < r and 0 <= py < r:
                r = min(r, px + py + math.sqrt(2 * px * py))
    return r


# 위치 조정은 열 기준마다 따로 둔다(2026-11-27 사용자 요청: 열 기준은 공정별과 그룹별을 독립적으로 지정하고 그림도 독립적으로 띄운다).
# hw_layout.json: {"group": {식별자: {dx, dy}}, "process": {...}}. 예전 형식 {"boxes": {...}} 은 지금 구성(collection.json)의 열 기준 것으로 읽는다.
# columns 를 주지 않으면 업체 폴더의 collection.json 의 열 기준을 쓴다(저장 전 구성을 그리는 미리 보기는 그 구성의 columns 를 준다)
OFFSET_MODES = ("group", "process")


def offset_mode(pdir, columns=None) -> str:
    if columns is None and pdir:
        try:
            columns = json.loads((Path(pdir) / "collection.json").read_text(encoding="utf-8")).get("columns")
        except (OSError, ValueError, AttributeError):
            columns = None
    return "process" if columns == "process" else "group"


def _offset_file(pdir) -> dict:
    p = Path(pdir) / HW_LAYOUT_FILE if pdir else None
    if p is None or not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def load_offsets(pdir, columns=None) -> dict:
    data, mode = _offset_file(pdir), offset_mode(pdir, columns)
    if mode in data:
        raw = data.get(mode) or {}
    else:                                              # 예전 형식: 지금 구성의 열 기준에서 만든 위치 조정
        raw = (data.get("boxes") or {}) if mode == offset_mode(pdir) else {}
    return {k: v for k, v in raw.items() if isinstance(v, dict) and all(isinstance(v.get(a), (int, float)) for a in ("dx", "dy"))}


def pin_legacy_offsets(pdir) -> None:
    """예전 형식(boxes)을 지금 구성의 열 기준 칸으로 옮겨 적는다. 열 기준을 바꿔 저장하기 전에 부른다(옮기지 않으면 예전 위치 조정이
    새 열 기준의 것으로 읽힌다)."""
    data = _offset_file(pdir)
    if "boxes" in data:
        save_offsets(pdir, load_offsets(pdir), offset_mode(pdir))


def save_offsets(pdir, offsets: dict, columns=None) -> None:
    from equipment import atomic_write
    clean = {k: {"dx": round(v["dx"]), "dy": round(v["dy"])} for k, v in offsets.items() if round(v["dx"]) or round(v["dy"])}
    data, mode = _offset_file(pdir), offset_mode(pdir, columns)
    legacy = data.pop("boxes", None)
    if legacy is not None and offset_mode(pdir) not in data:
        data[offset_mode(pdir)] = legacy               # 예전 형식은 지금 구성의 열 기준 것
    data[mode] = clean
    out = {m: data[m] for m in OFFSET_MODES if m in data}
    atomic_write(Path(pdir) / HW_LAYOUT_FILE, json.dumps(out, ensure_ascii=False, indent=2))


def remap_offsets(offsets: dict, old: dict, new: dict) -> dict:
    """구성을 고친 뒤(collection.apply_edit) 순번으로 가리키는 위치 조정을 새 순번으로 옮긴다: 상위 시스템(upper:i),
    사무실 기기(office:i), 대상 설비(group:<id>/target:j). 빠진 것(뺀 수집 그룹의 틀·상자 포함)의 위치 조정은 버린다. 나머지는 그대로다."""
    def mapping(a: list, b: list) -> dict[int, int]:
        out, used = {}, set()
        for i, x in enumerate(a):
            j = next((k for k, y in enumerate(b) if y == x and k not in used), None)
            if j is not None:
                out[i] = j
                used.add(j)
        return out
    up = mapping(old.get("upper") or [], new.get("upper") or [])
    of = mapping(old.get("office") or [], new.get("office") or [])
    tg = {g["id"]: mapping(g["targets"], next((n["targets"] for n in new.get("groups", []) if n["id"] == g["id"]), []))
          for g in old.get("groups", [])}

    def zmapping(a: list, b: list) -> dict[int, int]:   # 구역 요소: 같은 것끼리, 수가 같으면 글을 고친 요소는 같은 순번으로
        out = mapping(a, b)
        if len(a) == len(b):
            used = set(out.values())
            out.update({i: i for i in range(len(a)) if i not in out and i not in used})
        return out
    zo = {z["id"]: z.get("items") or [] for z in old.get("zones") or []}
    zn = {z["id"]: z.get("items") or [] for z in new.get("zones") or []}
    zmap = {zid: zmapping(zo[zid], zn[zid]) for zid in zo if zid in zn}
    note_gone = {n["id"] for n in old.get("notes") or []} - {n["id"] for n in new.get("notes") or []}
    # 뺀 수집 그룹(2026-12-03 사용자 지적: 그룹을 지우고 새로 만들면 같은 식별자를 받은 새 그룹에 옛 자리가 붙어 그림이 겹쳤다)
    group_gone = {g["id"] for g in old.get("groups") or []} - {g["id"] for g in new.get("groups") or []}
    res = {}
    for key, v in offsets.items():
        base, sep, part = key.partition("#")
        pre = "size:" if base.startswith("size:") and not base.startswith("size:zone:") else ""   # 설비 상자 크기도 순번을 따라간다(2026-12-01)
        base = base[len(pre):]
        if base.startswith("note:") and base[5:] in note_gone:   # 지운 메모(같은 번호의 새 메모에 옛 자리·크기가 붙지 않게, 2026-12-02 점검)
            continue
        gm = re.fullmatch(r"(?:frame|manual):([^/#]+)|group:([^/]+)/.*", base)
        if gm and (gm.group(1) or gm.group(2)) in group_gone:
            continue
        m = re.fullmatch(r"(upper|office):(\d+)", base)
        t = re.fullmatch(r"group:([^/]+)/target:(\d+)", base)
        z = re.fullmatch(r"(size:|wire:)?zone:(z\d+)(/item:(\d+))?", base)
        if z and z.group(2) in zo and z.group(2) not in zn:   # 뺀 구역(같은 번호의 새 구역에 옛 자리가 붙지 않게, 2026-11-30 검토)
            continue
        if z and z.group(4) is not None and z.group(2) in zmap:
            j = zmap[z.group(2)].get(int(z.group(4)))
            if j is None:
                continue
            base = f"{z.group(1) or ''}zone:{z.group(2)}/item:{j}"
        elif m:
            j = (up if m.group(1) == "upper" else of).get(int(m.group(2)))
            if j is None:
                continue
            base = f"{m.group(1)}:{j}"
        elif t:
            j = tg.get(t.group(1), {}).get(int(t.group(2)))
            if j is None:
                continue
            base = f"group:{t.group(1)}/target:{j}"
        res[pre + base + sep + part] = v
    return res


def carry_offsets(prj: Project, old: dict, new: dict, offsets: dict, mode: str | None = None) -> dict:
    """구성을 고친 뒤의 위치 조정: 순번을 새 순번으로 옮기고(remap_offsets), 다른 틀(열·공정 공간)로 옮겨 간 상자의 위치 조정은 버린다.

    버리는 까닭(2026-11-30, HW 구성도를 조작해 본 결과): 위치 조정은 옛 자리에서 잰 거리라, 공정을 바꾸거나 공간을 더해 그룹이 다른 공간으로
    가거나 연결 기기를 틀에 붙이면 그 거리만큼 엉뚱한 곳(틀 밖)에 놓였다. 틀이 바뀐 상자와 그 개별 요소(사진·명칭·설명)만 버린다."""
    moved = remap_offsets(offsets, old, new)
    if not moved:
        return moved

    def frames(col: dict) -> dict:
        return {b["id"]: b.get("frame") for b in layout_hw(prj, col, 1.0, None, False, mode)["boxes"]}
    before = remap_offsets(frames(old), old, new)      # 옛 구성의 틀(새 순번으로)
    after = frames(new)
    gone = {k for k, f in before.items() if k in after and after[k] != f}
    return {k: v for k, v in moved.items() if k.partition("#")[0] not in gone}


def keep_frame_places(prj: Project, old: dict, new: dict, old_offsets: dict, new_offsets: dict, mode: str | None = None) -> dict:
    """한 틀로 묶기·풀기(라인 묶음)로 열 순서가 바뀌어도 그룹 틀을 그림의 제자리에 남긴다(2026-11-30: 틀을 옮겨 둔 그림에서 묶으면 열 순서가
    바뀌어 옮긴 거리가 다른 자리에서 더해져 틀이 겹쳤다). 그룹 틀의 위치 조정을 새 기본 자리에서 옛 자리까지의 거리로 다시 잰다.
    묶인 틀도 제자리에 두므로 묶음 틀은 그 틀들이 있던 자리를 감싼다."""
    before = {b["id"]: b for b in layout_hw(prj, old, 1.0, old_offsets, False, mode)["boxes"]}
    # 그룹 틀의 위치 조정만 빼고 잰다. 다른 묶음 틀의 위치 조정은 남긴다(그 안쪽 틀은 그만큼 함께 옮겨지므로 빼면 한 번 더 더해진다, 2026-11-30 검토)
    bare = {k: v for k, v in new_offsets.items() if not k.startswith("frame:")}
    after = {b["id"]: b for b in layout_hw(prj, new, 1.0, bare, False, mode)["boxes"]}
    # 그림 맞춤(_fit_bounds)이 그림 전체를 밀 수 있어 두 그림에 다 있는 기준 상자(첫 상위 시스템, 없으면 범례)와의 상대 자리로 잰다
    anchor = next((k for k in ("upper:0", "legend") if k in before and k in after), None)
    sx, sy = (before[anchor]["x"] - after[anchor]["x"], before[anchor]["y"] - after[anchor]["y"]) if anchor else (0.0, 0.0)
    out = dict(new_offsets)
    for nb in after.values():
        ob = before.get(nb["id"])
        if ob is None or not nb["id"].startswith("frame:"):
            continue
        dx, dy = round(ob["x"] - nb["x"] - sx), round(ob["y"] - nb["y"] - sy)
        if dx or dy:
            out[nb["id"]] = {"dx": dx, "dy": dy}
        else:
            out.pop(nb["id"], None)
    return out


def _any(prj: Project, ref: str):
    """상위 시스템·입력 장치는 N/W 항목(VPN 라우터 등)도 마스터에서 찾는다."""
    from hwpx_doc import norm
    e = resolve(prj, ref)
    if e is not None:
        return e
    return next((x for x in prj.equipment if x.id == ref or norm(x.name) == norm(ref)), None)


def _pic(prj: Project, col: dict, ref: str):
    from diagrams import picture_of
    e = _any(prj, ref)
    if e is not None:
        return prj.image_path(e)
    return picture_of(prj, col, ref)


def _kind(prj: Project, ref: str) -> str:
    e = _any(prj, ref)
    return "new" if e is not None and e.new_total else ("existing" if e is not None else kind_of(prj, ref))


def _tint(hex_color: str, k: float = 0.78) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(int(v + (255 - v) * k) for v in (r, g, b))


def link_key(b: dict) -> str | None:
    """상자를 공정 안 요소 잇기의 열쇠로(요소의 뜻으로 가리킨다, collection.inner_key_ok·docs/hw_inner_links.md 3장). 이을 수 없는 상자는 None"""
    i, k = b["id"], b["kind"]
    if re.fullmatch(r"group:[^/]+/(collector|plc)", i) or re.fullmatch(r"manual:[^/#]+", i):
        return i
    m = re.fullmatch(r"(group:[^/]+)/(target|input):\d+", i)
    if m and b.get("ref"):
        return f"{m.group(1)}/{m.group(2)}:{b['ref']}"
    if re.fullmatch(r"office:\d+", i) and b.get("ref"):   # 같은 기기를 여러 번 놓으면 놓은 것마다 열쇠가 따로다(okey, 2026-12-04)
        return f"office:{b.get('okey') or b['ref']}"
    m = re.fullmatch(r"(zone:[^/]+)/item:\d+", i)
    if m and k == "zdev" and b.get("ref"):
        return f"{m.group(1)}/eq:{b['ref']}"
    # 메모·상위 시스템·그룹 틀(2026-12-02, docs/hw_notes.md): 메모의 지시선과 그림의 그룹이 가리킨다
    if re.fullmatch(r"note:n\d{1,4}", i) or re.fullmatch(r"frame:[^/#:]+", i):
        return i
    if re.fullmatch(r"upper:\d+", i) and b.get("ref"):
        return f"upper:{b['ref']}"
    return None


def canvas_keys(boxes: list[dict]) -> dict[str, str]:
    """상자 id → 좌표 방식('수정2', docs/hw_canvas_plan.md 4.3)의 열쇠. 요소의 뜻으로 가리키는 열쇠(link_key)를 쓰고, 그런 열쇠가 없는 상자
    (공정 공간·라인 틀·범례처럼 이름으로 된 id)는 상자 id 를 쓴다. 같은 열쇠가 둘이면 둘째부터는 상자 id 다."""
    out, seen = {}, set()
    for b in boxes:
        k = link_key(b) or b["id"]
        if k in seen:
            k = b["id"]
        seen.add(k)
        out[b["id"]] = k
    return out


PIN_SKIP = ("slot", "phead")    # 좌표를 따로 두지 않는 상자: 구성 모드의 빈 자리, 공정명 띠(틀과 하나라 틀을 따라 다시 둔다)
FRAME_MIN = 60.0                # 좌표 방식에서 틀·구역의 가장 작은 너비·높이
PIN_MIN = (20.0, 16.0)          # 그 밖의 상자의 가장 작은 너비·높이(저장한 크기를 그대로 쓰되 0 이 되지 않게)


def apply_pins(boxes: list[dict], pins: dict) -> dict:
    """좌표 방식: pins["boxes"] {열쇠: {"x", "y"[, "w", "h"][, "parts": {조각: [dx, dy]}]}} 의 자리·크기로 상자를 둔다(자동 배치가 끝난 상자를 고친다).
    좌표가 없는 상자(새로 넣은 요소)는 가장 가까운 좌표 있는 조상 틀이 자동 자리에서 옮겨진 만큼 함께 옮긴다(틀 안의 자동 자리).
    크기도 저장한 값을 쓴다(자동 크기는 열 너비 같은 구성에 따라 달라져, 좌표만 두면 구성을 고칠 때 상자 모양이 바뀐다).
    이미지·명칭 조각은 새 상자에 맞춰 다시 둔 뒤 조각의 옮긴 거리를 더한다.
    돌려주는 값: 선 손잡이·통신 표기의 옮긴 거리(pins["wires"]). 상자에 딸린 손잡이는 열쇠("wire:@<열쇠>")를 지금 상자 id 로 바꾼다."""
    spots = pins.get("boxes") or {}
    keys = canvas_keys(boxes)
    by_id = {b["id"]: b for b in boxes}
    base = {b["id"]: (b["x"], b["y"]) for b in boxes}

    def carried(b: dict) -> tuple[float, float]:
        fid, depth = b.get("frame"), 0
        while fid in by_id and depth < 6:
            p = spots.get(keys[fid])
            if p:
                return p["x"] - base[fid][0], p["y"] - base[fid][1]
            fid, depth = by_id[fid].get("frame"), depth + 1
        return 0.0, 0.0
    for b in boxes:
        if b["kind"] in PIN_SKIP:
            continue
        p = spots.get(keys[b["id"]])
        if p and p.get("z"):                          # 앞뒤 순서(2026-12-03 사용자 요청): 클수록 위에 그린다(z_order). 틀은 늘 맨 아래
            b["z"] = p["z"]
        if p:
            b["x"], b["y"] = float(p["x"]), float(p["y"])
            if "w" in p and "h" in p and b["kind"] != "legend":   # 범례는 크기를 바꾸지 않는 상자다. 가로·세로 방향에 맞춘 자동 크기를 쓴다(2026-12-07)
                lo = (FRAME_MIN, FRAME_MIN) if b["kind"] in ("frame", "zone") else b["nat"] if b.get("outline") else PIN_MIN
                if b["kind"] == "unote":               # 메모는 글이 넘치지 않게 글 크기보다 작게 두지 않는다(2026-12-03 사용자 점검: 글을 고쳐도
                    lo = (b["w"], b["h"])              # 처음 '메모' 크기에 머물러 글이 넘쳤다). b 는 아직 글에 맞춘 자동 크기다
                b["w"], b["h"] = max(lo[0], float(p["w"])), max(lo[1], float(p["h"]))
        else:
            dx, dy = carried(b)
            b["x"] += dx
            b["y"] += dy
        if b["kind"] in PART_KINDS:
            b["parts"] = part_boxes(b)
            for key, d in tie_parts((p or {}).get("parts") or {}).items():
                if key in b["parts"]:
                    r = b["parts"][key]
                    b["parts"][key] = [r[0] + d[0], r[1] + d[1], r[2] + d[0], r[3] + d[1]]
    ids = {k: i for i, k in keys.items()}
    out = {}
    for k, v in (pins.get("wires") or {}).items():
        m = re.fullmatch(r"wire:@(.+?)(:[hv])?", k)
        if m:
            if m.group(1) not in ids:
                continue
            k = f"wire:{ids[m.group(1)]}{m.group(2) or ''}"
        out[k] = v
    return out


HW_CANVAS_FILE = "hw_canvas.json"   # 좌표 방식('수정2')의 배치. 그림(group | process)마다 {"on", "boxes", "wires"}(hw_canvas.py)


def active_pins(pdir, mode: str) -> dict | None:
    """그 그림이 좌표 방식 배치를 쓰는 중이면 그 배치({"boxes", "wires"}), 아니면 None. 파일이 없거나 읽지 못하면 None(옛 방식으로 그린다)."""
    p = Path(pdir) / HW_CANVAS_FILE if pdir else None
    if p is None or not p.exists():
        return None
    try:
        fig = (json.loads(p.read_text(encoding="utf-8")) or {}).get(mode)
    except (ValueError, OSError):
        return None
    return fig if isinstance(fig, dict) and fig.get("on") and isinstance(fig.get("boxes"), dict) else None


def saved_layout(prj: Project, col: dict, mode: str | None = None, slots: bool = False) -> dict:
    """저장한 배치로 계산한 그림(layout_hw): 좌표 방식 배치를 쓰는 그림이면 그 좌표로, 아니면 위치 조정(hw_layout.json)으로.
    작업판 그림, 문서에 넣는 그림, PPT 가 이 함수로 같은 배치를 쓴다."""
    mode = figure_mode(col, mode)
    pins = None if slots else active_pins(prj.base_dir, mode)
    if pins is not None:
        return layout_hw(prj, col, 1.0, None, False, mode, pins=pins)
    return layout_hw(prj, col, 1.0, load_offsets(prj.base_dir, mode), slots, mode)


def z_order(boxes: list[dict]) -> list[dict]:
    """그리는 순서: 앞뒤 순서 값(z, '수정2' 의 맨 앞으로·뒤로)이 작은 것부터. 같으면 배치 순서 그대로(정렬은 안정적). 그림·화면·PPT 가 같이 쓴다."""
    return sorted(boxes, key=lambda b: b.get("z", 0))


def draw_stack(boxes: list[dict], lines: list[dict]) -> list[tuple[str, dict]]:
    """상자와 지시선을 함께 앞뒤 판정한 그리는 순서 [("box" | "line", 값)](2026-12-03 사용자 요청). 앞뒤 값(z)이 있는 선(좌표 방식의
    지시선, layout_hw)만 넣는다. 그런 선은 z 로 상자 사이에 끼고, z 가 같으면 두 끝 상자 중 나중에 그리는 것 바로 뒤(두 끝 위)에 둔다.
    z 가 없는 선은 넣지 않는다(지금처럼 상자 아래에 따로 그린다). 그림·PPT 가 같이 쓴다."""
    idx = {b["id"]: i for i, b in enumerate(boxes)}
    items = [((b.get("z", 0), i, 0), "box", b) for i, b in enumerate(boxes)]
    for ln in lines:
        if "z" in ln:
            i = max((idx.get(e, -1) for e in ln.get("ends") or ()), default=-1)
            items.append(((ln["z"], i, 1), "line", ln))
    return [(k, v) for _, k, v in sorted(items, key=lambda t: t[0])]


def pic_seen(prj: Project, col: dict, b: dict) -> list | None:
    """상자에 실제로 그린 그림의 자리(사진 칸 안에 비율을 지켜 가운데, paint 와 같은 그림). 사진 칸이나 그림이 없으면 None."""
    from diagrams import fit_box
    slot = (b.get("parts") or {}).get("pic")
    if not slot:
        return None
    k = b["kind"]
    path = (b.get("pic") if k in ("device", "zdev") else _pic(prj, col, "PLC") if k == "plc"
            else _pic(prj, col, b["ref"]) if k in ("collector", "target", "input", "office") and b.get("ref") else None)
    return fit_box(path, slot)


def note_runs(text: str, spans: list[dict]) -> list[tuple]:
    """메모 한 줄을 색·굵게가 같은 조각으로 나눈다: [(글, 색 또는 None, 굵게)]. 범위가 겹치면 뒤의 것이 이긴다(docs/hw_notes.md 2장)."""
    if not text:
        return [(text, None, False)]
    col_, bold = [None] * len(text), [False] * len(text)
    for s in spans:
        for i in range(max(0, s["s"]), min(len(text), s["e"])):
            if s.get("c"):
                col_[i] = s["c"]
            if s.get("b"):
                bold[i] = True
    out, start = [], 0
    for i in range(1, len(text) + 1):
        if i == len(text) or (col_[i], bold[i]) != (col_[start], bold[start]):
            out.append((text[start:i], col_[start], bold[start]))
            start = i
    return out


def note_line_width(probe, text: str, spans: list[dict], font) -> float:
    """굵은 조각은 굵은 글꼴로 재어 메모 한 줄의 너비를 낸다."""
    from diagrams import FONT_B, _font
    fb = _font(FONT_B, font.size)
    return sum(probe.textlength(t, font=fb if bo else font) for t, _, bo in note_runs(text, spans))


def link_path(a: dict, b: dict, seen: dict | None = None) -> list:
    """두 상자를 잇는 선(공정 안 요소 잇기). 위아래로 떨어져 있으면 위 상자의 아래 가운데에서 아래 상자의 위 가운데로 꺾고, 같은 높이면
    마주 보는 옆면 가운데끼리. 이미지가 있는 상자는 이미지에 닿는다(통신 선과 같다). 처음 점이 a 쪽이다.
    seen: 상자 id → 실제로 그린 그림 자리(pic_seen). 주면 사진 칸 대신 그 자리에 닿는다(2026-12-03 사용자 점검: 상자를 넓히면 사진 칸이
    상자 너비만큼 커져 선이 그림 없는 칸 끝에서 멈췄다)"""
    def rect(x: dict) -> tuple:
        p = (seen or {}).get(x["id"]) or (x.get("parts") or {}).get("pic")
        return tuple(p) if p else (x["x"], x["y"], x["x"] + x["w"], x["y"] + x["h"])
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = rect(a), rect(b)
    acx, bcx, acy, bcy = (ax0 + ax1) / 2, (bx0 + bx1) / 2, (ay0 + ay1) / 2, (by0 + by1) / 2
    if by0 >= ay1:
        return _orth((acx, ay1), (bcx, by0))
    if ay0 >= by1:
        return _orth((acx, ay0), (bcx, by1))
    ex, sx = (ax1, bx0) if bx0 >= ax1 else (ax0, bx1)
    if abs(acy - bcy) < 0.5:
        return [(ex, acy), (sx, bcy)]
    m = (ex + sx) / 2
    return [(ex, acy), (m, acy), (m, bcy), (sx, bcy)]


def _orth(a, b) -> list:
    """a 에서 b 까지 세로-가로-세로로 꺾는 점들(같은 세로줄이면 곧은 선)."""
    (x0, y0), (x1, y1) = a, b
    if abs(x0 - x1) < 0.5:
        return [a, b]
    m = (y0 + y1) / 2
    return [a, (x0, m), (x1, m), b]


PAIR_GAP = 40.0                 # 같은 두 요소를 잇는 선 둘 사이 거리의 절반(나란히 긋는다, 2026-12-07)
THICK_W = 4                     # 굵은 선(상위 시스템 사이 선·통신 선과 같은 굵기). 가는 선은 LINK_W


def shift_path(pts: list, s: float) -> list:
    """꺾은선을 진행 방향의 오른쪽으로 s 만큼 나란히 옮긴 점들(음수면 왼쪽). 꺾이는 점은 앞뒤 마디가 옮겨진 만큼 함께 옮겨 직각을 지킨다."""
    pts = [p for i, p in enumerate(pts) if i == 0 or math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]) > 1e-6]
    if len(pts) < 2:
        return pts

    def normal(p, q) -> tuple:
        n = math.hypot(q[0] - p[0], q[1] - p[1])
        return (-(q[1] - p[1]) / n, (q[0] - p[0]) / n)
    out = []
    for i, p in enumerate(pts):
        ns = ([normal(pts[i - 1], p)] if i else []) + ([normal(p, pts[i + 1])] if i < len(pts) - 1 else [])
        if len(ns) == 2 and abs(ns[0][0] * ns[1][0] + ns[0][1] * ns[1][1]) > 0.99:   # 곧게 이어지는 마디
            ns = ns[:1]
        out.append((p[0] + s * sum(v[0] for v in ns), p[1] + s * sum(v[1] for v in ns)))
    return out


def pair_paths(pts: list, gap: float) -> tuple[list, list]:
    """같은 두 요소를 잇는 선 둘의 길(2026-12-07 사용자 지시: 풀잎라인 v5.0 2.1 의 AI Server 와 MES 사이처럼 나란히). pts 는 하나일 때의 길이고
    둘 다 pts 와 같은 방향이다. 첫째가 왼쪽(처음 마디가 가로면 위쪽)이다."""
    (x0, y0), (x1, y1) = pts[0], pts[1]
    left = gap if (y1 > y0 if abs(y1 - y0) >= abs(x1 - x0) else x1 < x0) else -gap
    return shift_path(pts, left), shift_path(pts, -left)


def line_look(st: dict, thick: bool, trunk: str) -> dict:
    """선 모양 값(collection._line_look: line·w·color)을 그리는 값으로. 정하지 않은 값은 넣지 않는다(기본은 부르는 쪽이 둔다).
    thick: 기본이 굵은 선인가(상위 시스템 사이 선). trunk: 집계 선 색(color 가 "trunk" 일 때)."""
    out = {}
    if st.get("line") == "solid":
        out["dash"] = False
    if st.get("w"):
        out["w"] = THICK_W if st["w"] == "thick" else LINK_W
    if st.get("color"):
        out["color"] = trunk if st["color"] == "trunk" else st["color"].upper()
    return out


NOTE_PIC = (40.0, 110.0, 14.0)  # 메모 이미지 칸의 가장 작은·큰 한 변과 글 사이 간격(2026-12-07)


def note_pic_rects(b: dict) -> tuple[list, tuple] | None:
    """이미지가 있는 메모(pic_w: 이미지 칸의 한 변, text_w: 글 너비)에서 이미지 칸 [x0, y0, x1, y1]과 글을 가운데 맞출 가로 범위 (x0, x1).
    이미지와 글을 한 덩어리로 상자 가운데에 두고 이미지는 글 왼쪽이다(Figma 풀잎라인 v5.0 2.1 의 'GPU 서버' 상자). 이미지가 없으면 None.
    그림(paint)과 PPT 가 같은 자리를 쓴다."""
    if not b.get("pic") or not b.get("pic_w"):
        return None
    side, gap = b["pic_w"], NOTE_PIC[2]
    x = b["x"] + max(8.0, (b["w"] - (side + gap + b.get("text_w", 0))) / 2)
    cy = b["y"] + b["h"] / 2
    return [x, cy - side / 2, x + side, cy + side / 2], (x + side + gap, max(x + side + gap + 1, b["x"] + b["w"] - (x - b["x"])))


LEGEND_ITEMS = ("신규도입장비", "기존 장비")


def legend_size(probe, vertical: bool) -> tuple[float, float]:
    """그림 안 범례 상자의 크기. 가로 한 줄(기본)은 양식 그대로, 세로(2026-12-07, 풀잎라인 v5.0 2.1)는 항목을 위아래로 쌓는다."""
    from diagrams import FONT_B, _font
    if not vertical:
        return 470, 64
    w = max(probe.textlength(": " + t, font=_font(FONT_B, 24)) for t in LEGEND_ITEMS)
    return float(math.ceil(18 + 60 + w + 18)), 20.0 + 24 * len(LEGEND_ITEMS) + 16 * (len(LEGEND_ITEMS) - 1) + 20


def legend_rows(b: dict) -> list[tuple]:
    """세로 범례의 항목마다 (색 표시 칸 [x0, y0, x1, y1], 글 자리 (x, y)). 그림(paint)과 PPT 가 같이 쓴다."""
    return [([b["x"] + 18, b["y"] + 20 + 40 * i, b["x"] + 68, b["y"] + 44 + 40 * i], (b["x"] + 78, b["y"] + 18 + 40 * i))
            for i in range(len(LEGEND_ITEMS))]


def upper_boxes(prj: Project, col: dict, cx: float, y: float, gap: float = 50.0) -> list[dict]:
    """상위 시스템 상자(collection.json 의 upper, 위에서 아래로 쌓는다). 가운데 x 가 cx, 첫 상자의 위가 y.

    사진이 있는 망 장비(기준정보 N/W 항목, VPN 라우터 등)는 상자 없이 이름과 사진(device), 사진이 있는 나머지(로고를 올린 MES,
    Edge PC 등)는 둥근 상자 안에 사진과 이름(upper, pic), 사진이 없으면 이름만 든 둥근 상자(upper). 데이터 집계 포인트도 쓴다."""
    from diagrams import _font, FONT_B

    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f_box = _font(FONT_B, 40)
    out = []
    for i, u in enumerate(col.get("upper") or []):
        pic = _pic(prj, col, u)
        e = _any(prj, u)
        name = display_name(prj, u) if e is None else e.name
        if pic is not None and e is not None and e.cost_type == "NW":   # 망 장비(VPN 라우터 등): 이름과 사진만(상자 없음)
            w, h = 240, 150
            b = {"id": f"upper:{i}", "kind": "device", "x": cx - w / 2, "y": y, "w": w, "h": h, "name": name, "pic": pic, "color": None}
        elif pic is not None:                          # 사진·로고가 있는 상위 시스템(MES, Edge PC): 둥근 상자 왼쪽에 사진, 오른쪽에 이름
            w = max(probe.textlength(name, font=f_box) + UPPER_PIC_W + 120, 400)
            b = {"id": f"upper:{i}", "kind": "upper", "x": cx - w / 2, "y": y, "w": w, "h": 110, "name": name, "pic": pic}
        else:
            w = max(probe.textlength(name, font=f_box) + 140, 320)
            b = {"id": f"upper:{i}", "kind": "upper", "x": cx - w / 2, "y": y, "w": w, "h": 90, "name": name}
        b["ref"] = u                                   # 상위 시스템 원래 값(열쇠 upper:<이름>, 2026-12-02 docs/hw_notes.md)
        out.append(b)
        y += b["h"] + gap
    return out


def office_source(uppers: list[dict]) -> dict | None:
    """사무실 기기 선(TCP-IP)이 나가는 상위 시스템: 사진이 있는 첫 장치, 없으면 두 번째(없으면 첫) 상위 시스템."""
    return next((b for b in uppers if b["kind"] == "device"), uppers[1] if len(uppers) > 1 else (uppers[0] if uppers else None))


def _column_process(prj: Project, g: dict) -> str:
    """공정별 열에서 그룹이 들어갈 공정: 공정 목록에 있는 공정, 없거나 비었으면 "" (끝의 '기타' 열)."""
    return g["process"] if g["process"] in prj.processes else ""


# 사진·명칭·설명을 개별 요소로 두는 상자. 상위 시스템(upper, 망 장비 device)은 두 번 누르면 이름·사진 창을 열므로 넣지 않는다
PART_KINDS = ("collector", "target", "input", "office", "plc", "zdev")
# 크기를 바꿀 수 있는 상자(위치 조정 "size:<상자>"): 틀·구역과 설비·기기·구역 요소(2026-12-01 사용자 요청: 태블릿 PC 같은 설비도 틀 크기 조정)
SIZE_KINDS = ("frame", "zone", "target", "input", "office", "zdev", "ztext", "zlist", "unote",   # unote: 메모(2026-12-01)
              "upper", "device", "collector", "plc")   # 상위 시스템·망 장비·집계 장치·PLC(2026-12-03 사용자 점검: VPN 라우터 이름이 가렸다)
NOTE_EDGE = "#404040"           # 모양을 정한 메모의 외곽선 색(점선·실선, 2026-12-01)
NOTE_KEYS = ("fill", "border", "edge", "ink", "size")
NOTE_RADIUS = 18                                       # 둥근 메모(옆 상자)의 모서리 반지름


def _center_runs(d, box, segs: list[tuple], font, ink: str) -> None:
    """색·굵게가 다른 조각들을 한 줄로 가운데에 쓴다(메모 글 일부의 색, 2026-12-02). 색이 없는 조각은 ink."""
    from diagrams import FONT_B, _font
    fb = _font(FONT_B, font.size)
    x0, y0, x1, y1 = box
    widths = [d.textlength(t, font=fb if bo else font) for t, _, bo in segs]
    full = "".join(t for t, _, _ in segs)
    l, t_, r, b_ = d.textbbox((0, 0), full or " ", font=font)
    x = x0 + (x1 - x0 - sum(widths)) / 2 - l
    y = y0 + (y1 - y0 - (b_ - t_)) / 2 - t_
    for (t, c, bo), w_ in zip(segs, widths):
        d.text((x, y), t, font=fb if bo else font, fill=c or ink)
        x += w_


def _dashed_round_rect(d, box, fill: str, width: int, dash: int, r: float = 18) -> None:
    """둥근 모서리 점선 사각형: 곧은 변은 점선, 모서리는 원호(메모 외곽선 점선 + 둥근 모서리)."""
    from diagrams import _dashed_line
    x0, y0, x1, y1 = box
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    for p, q in (((x0 + r, y0), (x1 - r, y0)), ((x0 + r, y1), (x1 - r, y1)), ((x0, y0 + r), (x0, y1 - r)), ((x1, y0 + r), (x1, y1 - r))):
        _dashed_line(d, p, q, fill, width, dash)
    for (cx, cy, a0) in ((x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90)):
        d.arc([cx - r, cy - r, cx + r, cy + r], a0, a0 + 90, fill=fill, width=width)   # 메모 모양 값(배경·외곽선·외곽선 색·글자 색·글자 크기, collection._note_shape)
BOX_SIZE_MIN = (100.0, 80.0)  # 설비·기기 상자를 줄일 때의 가장 작은 너비·높이
OFFICE_BOX_W = 260            # 연결 기기 상자(오른쪽 열, 외곽선을 둔 기기)의 너비


def size_min(kind: str) -> tuple[float, float]:
    """크기를 줄일 때의 가장 작은 너비·높이(두 방식이 같이 쓴다)."""
    return (FRAME_MIN, FRAME_MIN) if kind in ("frame", "zone") else BOX_SIZE_MIN
# 배치할 자리(틀 안·틀 아래)를 정하는 기기: 연결 기기, 사람 입력 그룹, 입력 장치
PLACED_RE = re.compile(r"office:\d+|manual:[^/#]+|group:[^/#]+/input:\d+")
PART_LABELS = {"pic": "이미지", "name": "명칭", "text": "설명"}
NAME_LH = 34                  # 대상 설비·입력 장치 이름을 여러 줄로 적을 때의 줄 간격
NAME_PAD = 12                 # 이름과 상자 테두리 사이(양쪽 합)
NAME_ROWS_MAX = 3             # 대상 설비 상자는 높이가 고정이라 이름 줄 수만큼 사진 칸을 줄인다(이 줄 수까지)
_NAME_FONT: list = []


def name_lines(text: str, width: float) -> list[str]:
    """상자 이름(굵은 28)을 상자 너비 안에 들어가게 나눈 줄. 그림(paint)과 PPT(diagram_ppt.add_hw_slide)가 같은 줄을 쓴다.

    2026-11-25: 좁은 상자(대상 설비가 여럿인 그룹, 입력 장치가 나란한 공정 열)에서 한 줄로 적은 이름이 옆 상자의 이름과 겹쳤다.
    양식(Figma HW구성도_양식의 "바코드 / 스캐너")처럼 상자 너비에서 줄을 나눈다."""
    from diagrams import FONT_B, _font, _wrap
    if not _NAME_FONT:
        _NAME_FONT.extend([ImageDraw.Draw(Image.new("RGB", (1, 1))), _font(FONT_B, 28)])
    return _wrap(_NAME_FONT[0], text, _NAME_FONT[1], max(40.0, width - NAME_PAD)) or [text]


def target_label(prj: Project, ref: str) -> str:
    """대상 설비 상자의 이름: 설비명 + 수량(" x2")."""
    from diagrams import _qty_suffix
    e = _any(prj, ref)
    return (e.name if e else ref) + _qty_suffix(e)


def input_label(prj: Project, b: dict, boxes: list[dict] | None = None) -> str:
    """입력 장치 상자의 이름: 설비명 + 수량(" x2") + 제목("(작업자)").
    boxes 가 없으면(배치 계산 중이라 수량 표시 여부를 아직 모른다) 수량이 붙는 것으로 본다(가장 긴 이름으로 자리를 잡는다)."""
    from diagrams import _qty_suffix
    e = _any(prj, b["ref"])
    if boxes is not None:
        qty = qty_mark(prj, b, boxes)
    else:
        qty = _qty_suffix(e) if e is not None and hasattr(e, "new_total") else ""
    title = b.get("title")
    return (e.name if e else b["ref"]) + qty + (f" ({title})" if title else "")


def part_boxes(b: dict) -> dict[str, list[float]]:
    """상자 안 개별 요소의 자리 {"pic"|"name"|"text": [x0, y0, x1, y1]} (상자 자리 기준, 요소의 위치 조정 전).
    그림(paint), PPT(diagram_ppt.add_hw_slide), 화면 손잡이(geometry_for_screen)가 같은 자리를 쓴다. 설명은 데이터 항목이 있을 때만."""
    x0, y0, x1, y1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    k, lines = b["kind"], b.get("lines") or []
    if k == "collector":
        pw = (x1 - x0) * 0.36
        ly = y0 + 54 + max(0, (y1 - y0 - 66 - len(lines) * 30) / 2)
        out = {"name": [x0, y0 + 6, x1, y0 + 46], "pic": [x0 + 12, y0 + 54, x0 + 12 + pw, y1 - 12]}
        if lines:
            out["text"] = [x0 + pw + 20, ly, x1 - 10, ly + len(lines) * 30]
        return out
    if k == "target":                                                 # 이름이 여러 줄이면 그만큼 사진 칸이 줄어든다
        extra = (min(b.get("name_rows", 1), NAME_ROWS_MAX) - 1) * NAME_LH
        return {"name": [x0, y0 + 6, x1, y0 + 46 + extra], "pic": [x0 + 12, y0 + 52 + extra, x1 - 12, y1 - 12]}
    if k in ("office", "zdev") or (k == "input" and b.get("outline")):   # 구역의 기기도 연결 기기처럼 사진과 이름(2026-11-30)
        if b.get("outline") and b.get("nat"):                         # 외곽선을 둔 기기: 이미지·명칭은 자동 크기 그대로(외곽선만 크기가 바뀐다).
            x1, y1 = x0 + b["nat"][0], y0 + b["nat"][1]              # 틀에 붙인 기기(input)도 같다(2026-12-07)
        return {"pic": [x0 + 20, y0 + 8, x1 - 20, y1 - 46], "name": [x0, y1 - 44, x1, y1 - 6]}
    if k == "input" and b.get("wide"):                                # 넓은 입력 장치: 가운데 사진·이름, 오른쪽 데이터 목록(가로 배치)
        w = x1 - x0
        mx0, mx1 = x0 + w * WIDE_SIDE + 16, x0 + w * (WIDE_SIDE + WIDE_MID) - 16
        extra = (b.get("name_rows", 1) - 1) * NAME_LH
        ph = max(60, min(150, (y1 - y0) - 90 - extra))
        py = y0 + max(16, ((y1 - y0) - ph - 50 - extra) / 2)
        out = {"pic": [mx0, py, mx1, py + ph], "name": [mx0 - 8, py + ph + 6, mx1 + 8, py + ph + 46 + extra]}
        if lines:
            tx0 = x1 - w * WIDE_TEXT
            ly = y0 + ((y1 - y0) - len(lines) * 30) / 2
            out["text"] = [tx0 + 14, ly, x1 - 26, ly + len(lines) * 30]
        return out
    if k == "input":                                                  # 이름이 여러 줄이면 상자가 그만큼 높다(layout_hw)
        extra = (b.get("name_rows", 1) - 1) * NAME_LH
        ph = max(40, min(140, (y1 - y0) - 66 - extra - len(lines) * 30))      # 그림 칸: 이름·데이터 줄을 뺀 높이
        ny = y0 + 14 + ph
        if not lines and ny + 36 + extra > y1 - 4:
            # 낮은 상자(이미지 없는 연결 기기를 틀에 붙인 것 등, 높이 70): 명칭이 상자 아래 테두리에 걸치지 않게 상자 안으로 올린다(2026-12-07)
            ny = max(y0 + 2, y1 - 40 - extra)
        out = {"pic": [x0 + 14, y0 + 10, x1 - 14, y0 + 10 + ph], "name": [x0, ny, x1, ny + 36 + extra]}
        if lines:
            out["text"] = [x0 + 6, y0 + 56 + ph + extra, x1 - 6, y0 + 56 + ph + extra + len(lines) * 30]
        return out
    if k == "device":
        return {"name": [x0, y0, x1, y0 + 40], "pic": [x0 + 10, y0 + 44, x1 - 10, y1 - 6]}
    if k == "plc":
        return {"name": [x0 + 4, (y0 + y1) / 2 - 18, x0 + 76, (y0 + y1) / 2 + 18], "pic": [x0 + 80, y0 + 6, x1 - 6, y1 - 6]}
    return {}


TIED_PARTS = ("pic", "name")      # 이미지와 명칭은 늘 붙어 있다(2026-12-03 사용자 결정: 설비를 넣을 때 둘이 떨어지면 안 된다). 설명(text)은 따로


def tie_parts(d: dict) -> dict:
    """조각마다 옮긴 거리 {조각: 값} 에서 이미지와 명칭을 같은 값으로 맞춘다. 이미지 값이 있으면 그것을, 없으면 명칭 값을 둘 다에 쓴다
    (예전에 하나만 옮겨 저장한 자리, PPT 에서 하나만 옮긴 것도 붙여 그린다)."""
    v = d.get("pic", d.get("name"))
    return d if v is None else {**d, "pic": v, "name": v}


def tie_offsets(offsets: dict) -> dict:
    """위치 조정 {"<상자>#pic"|"<상자>#name": 거리, ...} 에서 상자마다 이미지와 명칭의 거리를 tie_parts 로 맞춘다."""
    out = dict(offsets)
    for k in offsets:
        bid, sep, key = k.rpartition("#")
        if sep and key in TIED_PARTS:
            v = tie_parts({n: offsets[f"{bid}#{n}"] for n in TIED_PARTS if f"{bid}#{n}" in offsets})
            out.update({f"{bid}#{n}": v[n] for n in TIED_PARTS})
    return out


def straight_snap(geo: dict, ids, tol: float) -> dict:
    """끄는 상자(ids, 그 틀과 라인 틀에 든 상자 포함)에 한쪽 끝이 닿은 선을 곧게 하는 옮김(2026-11-30 사용자 요청: 누른 채 멈추면 지시선대로
    맞추되 꺾인 선 없이 곧은 선이 되게). {"x": {"d", "at"} | None, "y": ...}: d 는 더 옮길 거리, at 은 맞출 좌표. tol 이내에서 가장 가까운 것.
    - 꺾인 선(세 점 이상): 상자에 닿는 마지막 마디가 세로면 x 를, 가로면 y 를 선의 다른 끝에 맞춘다(대상 설비 아래 기기, 상위 시스템 사이 등).
    - 두 점 선: 다른 끝에서 꺾여 이어지는 선(그 끝이 끝점인 선)의 다음 점에 맞춘다(TCP-IP 세로선 → 짧은 가로선 → 기기 위로 내려오는 선이면
      기기를 세로선 아래로 맞춰 한 줄이 된다). 다른 끝도 함께 움직이는 선(틀 안의 선)은 뺀다."""
    ids = set(ids)
    fr = {b["id"]: b.get("frame") for b in geo["boxes"]}
    moved = [b for b in geo["boxes"] + geo.get("handles", [])
             if b["id"] in ids or b.get("frame") in ids or fr.get(b.get("frame")) in ids]

    def on(p) -> bool:
        return any(b["x"] - 2 <= p[0] <= b["x"] + b["w"] + 2 and b["y"] - 2 <= p[1] <= b["y"] + b["h"] + 2 for b in moved)

    def same(p, q) -> bool:
        return abs(p[0] - q[0]) < 0.5 and abs(p[1] - q[1]) < 0.5
    others = [b for b in geo["boxes"] if b not in moved and b["kind"] in ("office", "zdev", "zone", "input", "manual", "target")]   # 선이 내려가는 기기

    def on_other(p) -> bool:
        return any(b["x"] - 2 <= p[0] <= b["x"] + b["w"] + 2 and b["y"] - 2 <= p[1] <= b["y"] + b["h"] + 2 for b in others)

    def feeds_other(p, skip) -> bool:                  # p 에서 다른 상자로 가는 선이 시작한다(이웃 기기의 선 시작점)
        return any(l3 not in skip and len(l3["pts"]) >= 2 and any(same(l3["pts"][i], p) and on_other(l3["pts"][-1 - i]) for i in (0, -1))
                   for l3 in geo["lines"])
    best: dict = {"x": None, "y": None}

    def offer(axis: str, d: float, at: float) -> None:
        if 0.5 <= abs(d) <= tol and (best[axis] is None or abs(d) < abs(best[axis]["d"])):
            best[axis] = {"d": round(d, 1), "at": round(at, 1)}
    lines = geo["lines"]
    for ln in lines:
        P = ln["pts"]
        if len(P) < 2:
            continue
        for bi in (len(P) - 1, 0):
            B, A, prev = P[bi], P[-1 if bi == 0 else 0], P[bi - 1] if bi else P[1]
            if not on(B) or on(A):
                continue
            vert, hori = abs(prev[0] - B[0]) < 0.5, abs(prev[1] - B[1]) < 0.5
            if len(P) >= 3:
                if vert:
                    offer("x", A[0] - B[0], A[0])
                if hori:
                    offer("y", A[1] - B[1], A[1])
                continue
            for l2 in lines:
                Q = l2["pts"]
                if l2 is ln or len(Q) < 2:
                    continue
                for qi in (0, len(Q) - 1):
                    if not same(Q[qi], A):
                        continue
                    nxt = Q[1] if qi == 0 else Q[-2]
                    # 이웃 기기로 내려가는 선이 시작하는 점이면 맞추지 않는다(2026-12-02 코드 정리: 줄의 TCP-IP 가로선 끝 기기를 끌면 옆 기기
                    # 바로 위·아래로 맞춰져 겹쳤다). 세로선에서 꺾여 오는 선(세로선 끝)은 그대로 맞춘다
                    if on(nxt) or feeds_other(nxt, (ln, l2)):
                        continue
                    if vert and abs(nxt[1] - A[1]) < 0.5:
                        offer("x", nxt[0] - B[0], nxt[0])
                    if hori and abs(nxt[0] - A[0]) < 0.5:
                        offer("y", nxt[1] - B[1], nxt[1])
    return best


def figure_mode(col: dict, mode: str | None = None) -> str:
    """그릴 그림: mode(group | process)를 주면 그것, 아니면 사업계획서에 넣는 그림(columns). 2026-11-30 두 그림 분리."""
    if mode in ("group", "process"):
        return mode
    return "process" if col.get("columns") == "process" else "group"


def layout_hw(prj: Project, col: dict, stretch: float = 1.0, offsets: dict | None = None, slots: bool = False,
              mode: str | None = None, width: float | None = None, pins: dict | None = None) -> dict:
    """상자와 선의 좌표(너비 W 단위). {"w", "h", "boxes": [상자], "lines": [선], "labels": [글자], "unused": [쓰지 않은 위치 기록]}

    slots: 작업판의 "구성" 모드(2026-11-25, docs/diagram_editor_design.md). 양식의 빈 자리(+ 집계 장치, + 대상 설비, + PLC,
    + 입력 장치, + 사무실 기기, + 상위 시스템)만큼 공간을 비워 두고 그 자리를 kind "slot" 상자로 돌려준다(그림에는 그리지 않는다).
    공정별 열이면 공정 목록의 모든 공정을 열로 보이고, 열마다 "+ 집계 장치"·"+ 입력 장치" 자리를 둔다.

    상자: {"id", "kind", "x", "y", "w", "h", "move": 옮길 수 있는지, "frame": 함께 옮겨지는 틀, …그릴 값}.
    선: {"pts", "color", "dash": bool, "dot": 끝점 원, "arrow": "start"|"end"(그 끝에 화살촉, 데이터 집계 포인트가 쓴다)}.
    열 기준(collection.json 의 columns): group(기본, 수집 그룹마다 한 열, 사람 입력 그룹은 맨 아래 줄) |
    process(공정마다 한 열: 공정명 띠, 그 공정의 집계 장치 사슬과 입력 장치를 한 틀에 넣는다, 담꽃 v3.1 2.1).
    공정명 아래의 설치 장소 상자(loc)는 그리지 않는다(2026-12-04 사용자 요청: 설치 위치를 없애고 메모로 적는다).
    열이 많아 MIN_COL_W 보다 좁아지면 여러 줄로 나눈다. 줄마다 위쪽에 집계 선이 지나고 왼쪽 여백의 세로선으로 잇는다.
    """
    from diagrams import _font, _wrap, FONT_B, FONT_R

    s = stretch
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f_data = _font(FONT_R, 24)
    M = 50
    groups = col.get("groups") or []
    by_process = figure_mode(col, mode) == "process"    # 그룹별 그림 | 공정별 그림(2026-11-30 서로 독립된 그림)
    gmap_all = {g["id"]: g for g in groups}
    # 집계 장치가 없는 사람 입력 그룹은 빈 그룹과 같이 틀만 그린다(2026-12-04 사용자 요청, collection.manual_box)
    auto = [g for g in groups if not manual_box(g)]
    manual = [g for g in groups if manual_box(g)]
    office = col.get("office") or []                   # 놓은 것마다의 열쇠(같은 기기를 여러 번 놓으면 "tablet_pc~2", 2026-12-04)
    obase = [office_base(k) for k in office]           # 그 기기(설비·이름·이미지·신규/기존 색은 이것으로 찾는다)
    office_at = col.get("office_at") or {}             # 연결 기기를 붙일 곳(2026-11-30)
    oside = col.get("office_side") or {}               # 연결 기기 선이 붙는 쪽 {기기: top|bottom|left|right}(2026-11-30)
    W = width or globals()["W"]                       # 그림 너비(문서 칸에 맞춰 좁게 그릴 때 render_hw_fit 이 준다, 2026-11-30). 기본 2400
    boxes: list[dict] = []

    def add(**b) -> dict:
        b.setdefault("move", True)
        boxes.append(b)
        return b

    def slot(sid: str, label: str, x: float, y: float, w: float, h: float, accept: str, **extra) -> dict:
        """구성 모드의 빈 자리. accept: 받는 것(eq: 설비 목록의 설비, upper: 상위 시스템 이름)"""
        return add(id=sid, kind="slot", x=x, y=y, w=w, h=h, label=label, accept=accept, move=False, **extra)

    # 열: {"key": 틀 식별자, "title": 공정명(공정별) 또는 None, "auto": [자동 그룹], "manual": [사람 입력 그룹]}
    spans = []                                         # (라인 이름, 첫 열, 끝 열): 수집 그룹별일 때만
    if by_process:
        # 공정별 그림의 공간은 수집 그룹이 쓰는 공정(고객사 공정 목록 순서, 2026-12-01 사용자 결정: 공정 공간을 따로 고르지 않는다).
        # '공정 없음' 공간은 두지 않는다. 공정을 정하지 않은 그룹은 이 그림에 나오지 않는다(collection.hidden_in_process_figure 로 알린다)
        from collection import space_list
        names = space_list(col, prj)
        cols = [{"key": f"pframe:{p}", "title": p,
                 "auto": [g for g in auto if g.get("process") == p],
                 "manual": [g for g in manual if g.get("process") == p]} for p in names]
        loose = []                                     # 공간은 그룹이 쓰는 공정이다(2026-12-01 사용자 결정, collection.space_list). "+ 공정" 자리는 없다
    else:                                              # 열 순서: 라인 묶음의 그룹 순서, 그다음 라인에 들지 않은 그룹
        ids = [g["id"] for g in auto]
        order: list[str] = []
        for ln in col.get("lines") or []:
            members = [gid for gid in ln.get("groups", []) if gid in ids and gid not in order]
            if members:
                spans.append((ln["name"], len(order), len(order) + len(members) - 1, ln))
                order += members
        order += [gid for gid in ids if gid not in order]
        by_id = {g["id"]: g for g in auto}
        cols = [{"key": f"frame:{gid}", "title": None, "auto": [by_id[gid]], "manual": []} for gid in order]
        if slots:                                      # 구성 모드: 끝에 "+ 집계 장치" 열
            cols.append({"key": "slot:newcol", "title": None, "auto": [], "manual": [], "slot": True})
        loose = [m for m in manual if m.get("host") not in ids]   # 붙일 수집 그룹이 있는 사람 입력 그룹은 그 열에(2026-11-30)

    # 연결 기기를 붙일 곳(2026-11-30 사용자 요청: 연결 기기를 각 그룹 또는 공정 아래에 넣는다). 그룹별 그림은 붙인 수집 그룹의 틀,
    # 공정별 그림은 정한 공정(없으면 붙인 그룹의 공정)의 공간. 그 틀·공간이 이 그림에 없으면 지금처럼 오른쪽 열
    keys = {c["key"] for c in cols}

    def office_home(ref: str) -> str | None:
        at = office_at.get(ref) or {}
        if by_process:
            # loose: 공정별 그림에서는 붙이지 않는다(그룹별 그림의 host 만 남긴 것, 2026-12-07 collection.set_office_at 의 fig)
            p = at.get("space") or (None if at.get("loose") else (gmap_all.get(at.get("host")) or {}).get("process"))
            return f"pframe:{p}" if p and f"pframe:{p}" in keys else None
        return f"frame:{at['host']}" if at.get("host") and f"frame:{at['host']}" in keys else None
    # 이 그림의 구역에 넣은 기기는 구역에만 그린다(2026-12-01: 연결 기기이기도 한 태블릿 PC 가 구역과 틀 아래에 두 번 그려졌다).
    # 식별자 office:i 의 순번은 그대로 두어 다른 연결 기기의 위치 조정이 밀리지 않는다
    fig_now = "process" if by_process else "group"
    zoned = {it.get("ref") for z in col.get("zones") or [] if z.get("fig", fig_now) == fig_now
             for it in z.get("items") or [] if it.get("t") == "eq"}
    # 같은 기기를 여러 번 놓았으면 구역이 맡는 것은 그 가운데 첫째 하나다(나머지는 놓은 대로 그린다, 2026-12-04)
    zfirst = {obase.index(r) for r in zoned if r in obase}
    homes = ["zone" if i in zfirst else office_home(ref) for i, ref in enumerate(office)]
    free_office = [i for i, hm in enumerate(homes) if hm is None]

    def office_item(i: int) -> dict:
        """틀에 붙인 연결 기기를 입력 장치 상자로(식별자는 office:i 그대로라 위치 조정·빼기가 이어진다)."""
        ref, at = obase[i], office_at.get(office[i]) or {}
        return {"id": f"office:{i}", "group": at.get("host"), "ref": ref, "data": [], "color": _kind(prj, ref),
                "host": at.get("host"), "under": at.get("under"), "below": at.get("place") == "below"}

    def placed_office(fr: str) -> list[dict]:
        return [office_item(i) for i, hm in enumerate(homes) if hm == fr]
    # 구역에 기기가 있으면 연결 기기가 없어도 TCP-IP 세로선을 둔다(2026-11-30 검토: 세로선이 없어 구역의 기기에 선이 없었다)
    zdev_any = any(it.get("t") == "eq" for z in col.get("zones") or [] if z.get("fig", fig_now) == fig_now for it in z.get("items") or [])
    net = bool(office) or zdev_any
    ow = OFFICE_BOX_W if free_office or slots else 0
    fx0, fx1 = M, W - M - (ow + 130 if net or slots else 0)   # 연결 기기(또는 구역 기기)가 있으면 TCP-IP 세로선 자리를 둔다
    gap = 24
    per_row = max(1, int((fx1 - fx0 + gap) // (MIN_COL_W + gap)))
    pr = col.get("process_per_row" if by_process else "per_row")   # 그림마다 정한 한 줄의 칸 수(없으면 위의 자동값)
    if pr:
        per_row = max(1, min(12, int(pr)))

    def chains(c: dict) -> list[dict]:
        """공정 열의 집계 장치 사슬(칸을 하나씩 차지한다). 집계 장치도 대상 설비도 없는 그룹(틀만 그리는 빈 그룹)은 그릴 것이 없어 뺀다
        (2026-12-04 사용자 요청: 빈 틀에 연결 기기를 끌어 놓는다. 전에는 빈 사슬 자리만큼 칸과 높이를 차지했다)."""
        return [g for g in c["auto"] if slots or g["collector"] or g["targets"]]

    def units(c: dict) -> int:
        """열이 차지하는 칸 수: 공정 열은 집계 장치 사슬마다 한 칸(가로로 나란히, Figma HW구성도_양식), 나머지는 한 칸."""
        return max(1, len(chains(c))) if by_process else 1

    rows: list[list[dict]] = []                        # 한 줄의 칸 수가 per_row 를 넘지 않게 나눈다(한 열이 더 넓으면 그 열만 한 줄)
    for c in cols:
        if rows and rows[-1] and sum(units(x) for x in rows[-1]) + units(c) <= per_row:
            rows[-1].append(c)
        else:
            rows.append([c])
    rows = rows or [[]]
    n = max(1, max(sum(units(c) for c in row) for row in rows))
    cw = min(640, (fx1 - fx0 - (n - 1) * gap) / n)              # 열이 적으면 너무 넓어지지 않게 하고 가운데로 모은다
    left_end = fx0

    def row_x0(k: int) -> float:
        k = max(1, k)
        return left_end + (fx1 - left_end - (k * cw + (k - 1) * gap)) / 2

    def col_xs(row: list[dict]) -> list[float]:
        """줄 안 열들의 왼쪽 x(칸 수만큼 넓다)."""
        x, out = row_x0(sum(units(c) for c in row)), []
        for c in row:
            out.append(x)
            x += units(c) * (cw + gap)
        return out

    fx0 = row_x0(sum(units(c) for c in rows[0]))

    # 색 설명(오른쪽 위)
    lg_v = col.get("process_legend_dir" if by_process else "legend_dir") == "vertical"   # 세로 범례(2026-12-07). 왼쪽 위 자리는 가로일 때와 같다
    lg_w, lg_h = legend_size(probe, lg_v)
    add(id="legend", kind="legend", x=W - M - 470, y=M - 10, w=lg_w, h=lg_h, **({"dir": "vertical"} if lg_v else {}))
    # 상위 시스템 사슬
    cx = (fx0 + fx1) / 2
    uppers = [add(**b) for b in upper_boxes(prj, col, cx, M + 40, 50 * s)]
    if slots and uppers:                               # 맨 위에 넣는 상위 시스템: 첫 상자 왼쪽
        u0 = uppers[0]
        slot("slot:upper", "+ 상위 시스템", u0["x"] - 60 - 300, u0["y"], 300, u0["h"], "upper")
    # 상위 시스템 옆 상자·메모(2026-11-30, Figma (주)풀잎라인_v5.0 2.1: AI Server 왼쪽 'GPU 서버' 상자, 오른쪽 노란 메모). 그 상위 시스템과
    # 같은 높이 옆에 두고 점선으로 잇는다. 식별자 unote:<순번>(위치 조정·개별 고치기)
    f_n1, f_n2 = _font(FONT_B, 32), _font(FONT_R, 26)
    for i, nt in enumerate(col.get("upper_notes") or []):
        if nt.get("upper") not in (col.get("upper") or []):
            continue
        ub = uppers[(col.get("upper") or []).index(nt["upper"])]
        memo = nt.get("style") == "memo"
        fonts = [f_n2 if memo else (f_n1 if j == 0 else f_n2) for j in range(len(nt["lines"]))]
        if nt.get("size"):                             # 글자 크기를 정한 메모(2026-12-01): 모든 줄을 그 크기로
            fonts = [_font(FONT_R, nt["size"])] * len(nt["lines"])
        nw = max(probe.textlength(t, font=f) for t, f in zip(nt["lines"], fonts)) + 56
        nh = (nt["size"] + 6) * len(fonts) + 28 if nt.get("size") else sum(40 if (f is f_n1) else 32 for f in fonts) + 28
        nx = ub["x"] - 70 - nw if nt.get("side") != "right" else ub["x"] + ub["w"] + 70
        add(id=f"unote:{i}", kind="unote", x=nx, y=ub["y"] + ub["h"] / 2 - nh / 2, w=nw, h=nh, lines=nt["lines"], style=nt.get("style"),
            upper=ub["id"], name=nt["lines"][0], **{k: nt[k] for k in NOTE_KEYS if k in nt})
    top = (uppers[-1]["y"] + uppers[-1]["h"]) if uppers else M
    bus_y = top + 70 * s

    show_band = col.get("process_band") is not False   # 공정명 띠(2026-11-30: Figma (주)풀잎라인_v5.0 2.1 처럼 띠 없이 틀만 둘 수 있다)

    def titled(row: list[dict]) -> bool:
        return by_process and show_band and any(c.get("title") for c in row)
    if by_process:                                     # 공간 틀(과 공정명 띠) 위에 집계 선 표기가 들어갈 자리를 둔다
        bus_y = max(bus_y, top + FRAME_OVER + (LINK_ROOM + BAND_H if titled(rows[0]) else 90))

    inner = cw - 28
    lh = 30
    plc_h = 110
    tgt_h = 230 * max(1.0, s)

    def wrap(items, width):
        out = []
        for d in items:
            out += _wrap(probe, d, f_data, width)
        return out

    def name_rows(it: dict, width: float) -> int:
        """입력 장치 이름이 상자 너비(width)에서 차지하는 줄 수(한 줄을 넘으면 상자를 그만큼 높인다)."""
        return len(name_lines(input_label(prj, it), width))

    def place_inputs(items: list[dict], x0: float, y: float, frame: str, row: int, width: float | None = None) -> float:
        """입력 장치: 데이터 목록이 있는 첫 장치를 넓게, 나머지는 오른쪽에 쌓는다. 맨 아래 y 를 돌려준다.

        width: 놓을 너비(여러 칸 공정 열은 틀 안 너비). 첫 장치 하나뿐이면 한 칸 너비로 가운데에 둔다."""
        bw = width or inner
        items = sorted(items, key=lambda it: not it["data"])
        first, rest = items[0], items[1:]
        if not rest and first["data"] and bw >= 1.6 * inner:
            # 넓은 칸에 데이터 목록이 있는 기기 하나(사람 입력 태블릿 등): 칸 너비를 다 쓰고 왼쪽 제목(작업자), 가운데 사진·이름, 오른쪽 데이터
            # 목록으로 가로로 놓는다(2026-11-30, Figma (주)풀잎라인_v5.0 2.1 HW 구성도 21쪽). 전에는 한 칸 너비에 세로로 길게 쌓였다
            ww = bw
            lines = wrap(first["data"], ww * WIDE_TEXT - 40)
            nr = len(name_lines(input_label(prj, {**first, "title": None}), ww * WIDE_MID))
            h0 = max(260.0, len(lines) * lh + 60, 200 + nr * NAME_LH)
            add(id=first["id"], kind="input", x=x0 + 14, y=y, w=ww, h=h0, group=first["group"], ref=first["ref"], color=first["color"],
                lines=lines, title=first.get("title"), frame=frame, row=row, name_rows=nr, wide=True)
            return y + h0
        wide = min(bw * 0.56, inner) if rest else inner
        xl = x0 + 14 + ((bw - wide) / 2 if not rest else 0)
        lines = wrap(first["data"], wide - 20)
        nr = name_rows(first, wide)
        h0 = 150 + 40 + len(lines) * lh + 20 + (nr - 1) * NAME_LH
        add(id=first["id"], kind="input", x=xl, y=y, w=wide, h=h0, group=first["group"], ref=first["ref"],
            color=first["color"], lines=lines, title=first.get("title"), frame=frame, row=row, name_rows=nr)
        yy = y
        for it in rest:
            w2 = min(bw - wide - 12, inner)
            ls = wrap(it["data"], w2 - 20)
            nr = name_rows(it, w2)
            h = ((150 + 40 + len(ls) * lh + 20) if ls else 170) + (nr - 1) * NAME_LH
            add(id=it["id"], kind="input", x=xl + wide + 12, y=yy, w=w2, h=h, group=it["group"], ref=it["ref"],
                color=it["color"], lines=ls, title=it.get("title"), frame=frame, row=row, name_rows=nr)
            yy += h + 12
        return max(y + h0, yy)

    def group_inputs(g: dict) -> list[dict]:
        """그룹의 입력 장치. host·under: 붙인 대상 설비(그 그룹의 targets 값, 1:N), below: 틀 아래에 둔다(2026-11-30)."""
        return [{"id": f"group:{g['id']}/input:{j}", "group": g["id"], "ref": x["ref"], "data": x.get("data") or [],
                 "color": _kind(prj, x["ref"]), "host": g["id"], "under": x.get("under"), "below": x.get("place") == "below"}
                for j, x in enumerate(g.get("inputs") or [])]

    def manual_item(m: dict) -> dict:
        """사람 입력 그룹(태블릿 등)을 입력 장치 상자로. host·under: 붙인 수집 그룹과 그 대상 설비, below: 틀 아래(2026-11-30)."""
        rest = [display_name(prj, t) for t in m["targets"] if _pic(prj, col, t) is None] if by_process else \
            [display_name(prj, t) for t in m["targets"]]
        return {"id": f"manual:{m['id']}", "group": m["id"], "ref": m["collector"], "data": m["data"], "color": m["kind"],
                "title": ", ".join(rest), "host": m.get("host") or None, "under": m.get("under") or None,
                "below": m.get("place") == "below"}

    def target_boxes(gids) -> dict:
        """(그룹, 대상 설비 값) → 그 대상 설비 상자."""
        out = {}
        for bx in boxes:
            mt = re.fullmatch(r"group:([^/]+)/target:(\d+)", bx["id"])
            if mt and mt.group(1) in gids:
                tl = gmap_all[mt.group(1)]["targets"]
                if int(mt.group(2)) < len(tl):
                    out[(mt.group(1), tl[int(mt.group(2))])] = bx
        return out

    def place_set(items: list[dict], tb: dict, x0: float, y: float, fr: str, row, width: float | None = None,
                  outside: bool = False) -> float:
        """TCP-IP 쪽 기기(입력 장치·사람 입력 그룹)를 놓는다. 대상 설비에 붙인 것(under, 1:N, 2026-11-30 시연 회의 조치: 포장기 하나에
        태블릿·스캐너·프린터, 청소기 바로 아래 태블릿)은 그 설비 상자와 같은 가로 범위에 나란히, 나머지는 그 아래 줄(lowered)에 둔다.
        outside: 틀 아래에 둔 것(틀이 감싸지 않는다). 맨 아래 y 를 돌려준다."""
        att: dict = {}
        free = []
        for it in items:
            k = (it.get("host"), it.get("under"))
            if it.get("under") and k in tb:
                att.setdefault(k, []).append(it)
            else:
                free.append(it)
        low = y
        for k, its in att.items():
            tbx, n = tb[k], len(its)
            w = max(150.0, (tbx["w"] - (n - 1) * 8) / n)
            per = max(1, int((tbx["w"] + 8) // (w + 8)))
            xx, yy, rowh = tbx["x"], y, 0.0
            for i, it in enumerate(its):
                if i and i % per == 0:
                    xx, yy, rowh = tbx["x"], yy + rowh + 12, 0.0
                ls = wrap(it["data"], w - 20)
                nr = name_rows(it, w)
                h = ((150 + 40 + len(ls) * lh + 20) if ls else 170) + (nr - 1) * NAME_LH
                add(id=it["id"], kind="input", x=xx, y=yy, w=w, h=h, group=it["group"], ref=it["ref"], color=it["color"], lines=ls,
                    title=it.get("title"), frame=fr, row=row, name_rows=nr, under=k[1], outside=outside)
                xx += w + 8
                rowh = max(rowh, h)
            low = max(low, yy + rowh)
        if free:
            iy = low + 12 if low > y else y
            n0 = len(boxes)
            low = max(low, place_inputs(free, x0, iy, fr, row, width))
            for bx in boxes[n0:]:
                if iy > y:
                    bx["lowered"] = True
                if outside:
                    bx["outside"] = True
        return low

    def add_collector(g: dict, x: float, y: float, h: float, lines: list[str], fr: str, r: int) -> None:
        """집계 장치 상자. PLC 가 있으면 둘을 감싸는 묶음 상자(wraps) 안에 들도록 WRAP_PAD 만큼 안쪽에 둔다."""
        p = WRAP_PAD if g["plc"] else 0
        add(id=f"group:{g['id']}/collector", kind="collector", x=x + 14 + p, y=y + p, w=inner - 2 * p, h=h, group=g["id"],
            ref=g["collector"], color=g["kind"], lines=lines, frame=fr, row=r, wrapped=bool(g["plc"]))

    # 구역(2026-11-30 사용자 결정: 구성 탭에서 구역을 만들고 그 안에 요소를 더한다. Figma 담꽃 V3.1 2.1 의 작업자 · 태블릿 PC · 데이터 목록 칸).
    # 구역 상자(zone:<id>, 넣은 틀이 frame)와 요소(zone:<id>/item:<k>: zdev 기기, ztext 글 상자, zlist 목록, 구역이 frame)
    zones = [z for z in col.get("zones") or [] if z.get("fig", "process" if by_process else "group") == ("process" if by_process else "group")]
    zone_done: set[str] = set()
    ZPAD = 20

    def zone_items(z: dict) -> list[tuple]:
        out = []
        for it in z.get("items") or []:
            if it["t"] == "eq":
                pic, e = _pic(prj, col, it["ref"]), _any(prj, it["ref"])
                out.append(("zdev", 260.0, 200.0 if pic is not None else 80.0,
                            {"ref": it["ref"], "pic": pic, "name": e.name if e else it["ref"], "color": _kind(prj, it["ref"]) if e else None}))
            else:
                ls = it["lines"]
                tw = max(probe.textlength(t, font=f_data) for t in ls) + 60
                w = max(260.0, min(520.0, tw))
                h = max(150.0 if it["t"] == "text" else 0.0, len(ls) * lh + 40)
                out.append(("ztext" if it["t"] == "text" else "zlist", w, h, {"lines": ls}))
        return out

    def place_zone(z: dict, x: float, w: float | None, y: float, host: str | None) -> float:
        """구역 하나를 (x, y) 에 둔다. w 가 있으면 그 너비(넣은 틀 너비), 없으면 요소에 맞춘다. 요소는 가로로 고르게 벌린다. 아래 y 를 돌려준다."""
        its = zone_items(z)
        nat = sum(i[1] for i in its) + max(0, len(its) - 1) * 40 + 2 * ZPAD
        w = w or max(nat, 400.0)
        # 넣은 틀이 좁으면 요소를 여러 줄로(2026-11-30 검토: 구역이 틀보다 넓어 옆 틀과 겹쳤다). 줄마다 가로로 고르게 벌린다
        rows_: list[list] = [[]]
        for it in its:
            used = sum(i[1] for i in rows_[-1]) + len(rows_[-1]) * 40
            if rows_[-1] and used + it[1] > w - 2 * ZPAD:
                rows_.append([])
            rows_[-1].append(it)
        heights = [max([i[2] for i in rw] + [100.0 if not its else 0.0]) for rw in rows_]
        h = sum(heights) + (len(rows_) - 1) * 30 + 2 * ZPAD
        color = next((i[3]["color"] for i in its if i[0] == "zdev" and i[3]["color"]), "new")
        zid = f"zone:{z['id']}"
        add(id=zid, kind="zone", x=x, y=y, w=w, h=h, color=color, name="구역", **({"frame": host} if host else {}))
        k, ry = 0, y + ZPAD
        for rw, rh in zip(rows_, heights):
            iw_sum = sum(i[1] for i in rw)
            gapw = (w - 2 * ZPAD - iw_sum) / (len(rw) - 1) if len(rw) > 1 else 0
            cx = x + ZPAD if len(rw) > 1 else x + (w - (rw[0][1] if rw else 0)) / 2
            for kind_, iw, ih, extra in rw:
                add(id=f"{zid}/item:{k}", kind=kind_, x=cx, y=ry + (rh - ih) / 2, w=iw, h=ih, frame=zid, **extra)
                cx += iw + gapw
                k += 1
            ry += rh + 30
        zone_done.add(z["id"])
        return y + h

    row_buses: list[float] = []                       # 줄마다 집계 선의 높이
    row_spans: list[tuple[int, int]] = []             # 줄마다 그 줄에서 더한 상자(boxes 의 범위). 줄 사이로 잇는 선이 틀을 피할 때 쓴다
    y_bus = bus_y
    in_bottom = bus_y
    first_col = 0
    for r, row in enumerate(rows):
        n_row0 = len(boxes)
        x_start = row_x0(len(row))
        xs_row = col_xs(row)
        frame_top = y_bus + 40
        if r:
            first_col += len(rows[r - 1])
        segs = [(name, max(a, first_col), min(b_, first_col + len(row) - 1), a, ln) for name, a, b_, ln in spans
                if a <= first_col + len(row) - 1 and b_ >= first_col]
        if any(ln.get("band", True) for *_, ln in segs):   # 라인 이름 띠(라인 묶음에서 띠를 끄면 그리지 않는다, 2026-11-30)
            line_y = y_bus + 36
            for name, a, b_, a0, ln in segs:
                if not ln.get("band", True):
                    continue
                x0 = x_start + (a - first_col) * (cw + gap)
                add(id=f"line:{name}" if a == a0 else f"line:{name}#{r + 1}", kind="line", x=x0, y=line_y,
                    w=(b_ - a + 1) * cw + (b_ - a) * gap, h=52, name=name)
            frame_top = line_y + 52 + 16
        row_buses.append(y_bus)
        if not by_process:
            # 열: 집계 장치 → PLC → 대상 설비(줄 안에서 높이를 맞춘다), 그 아래 TCP-IP 선과 입력 장치(틀 안, Figma HW구성도_양식)
            col_h = 210.0 if slots else 0.0
            data_lines = {}
            for c in row:
                if not c["auto"]:                       # 구성 모드의 "+ 집계 장치" 열
                    continue
                g = c["auto"][0]
                data_lines[g["id"]] = wrap(g["data"], inner * 0.58 - 16)
                col_h = max(col_h, len(data_lines[g["id"]]) * lh + 70, 210)
            any_plc = any(c["auto"][0]["plc"] for c in row if c["auto"]) or (slots and any(c["auto"] for c in row))
            y_coll = frame_top + 20
            y_plc = y_coll + col_h + 70 * s + (WRAP_PAD if any_plc else 0)
            y_tgt = (y_plc + plc_h + 70 * s) if any_plc else (y_coll + col_h + 70 * s)
            frame_bottom = (y_tgt + tgt_h + 24) if row else frame_top + 60
            inputs_y = y_tgt + tgt_h + 100 * s
            frames, in_low, pend_below = [], None, []
            for k, c in enumerate(row):
                if not c["auto"]:
                    slot("slot:newcol", "+ 집계 장치", xs_row[k], y_coll, cw, col_h, "eq")
                    continue
                g = c["auto"][0]
                gid, fr = g["id"], c["key"]
                x0 = xs_row[k]
                frames.append(add(id=fr, kind="frame", x=x0, y=frame_top, w=cw, h=0, group=gid, col=first_col + k))
                if g["collector"]:                      # 빈 그룹(2026-12-03 사용자 결정)은 집계 장치 없이 틀만(자리는 비워 둔다)
                    add_collector(g, x0, y_coll, col_h, data_lines[gid], fr, r)
                pw = min(inner * 0.8, 300)
                if g["plc"]:
                    add(id=f"group:{gid}/plc", kind="plc", x=x0 + cw / 2 - pw / 2, y=y_plc, w=pw, h=plc_h, group=gid, frame=fr)
                elif slots:
                    slot(f"slot:plc:{gid}", "+ PLC", x0 + cw / 2 - pw / 2, y_plc, pw, plc_h, "none", group=gid, frame=fr)
                tg = g["targets"]
                nt = len(tg) + (1 if slots else 0)
                if nt:
                    tw = (inner - (nt - 1) * 12) / nt
                    for j, t in enumerate(tg):
                        add(id=f"group:{gid}/target:{j}", kind="target", x=x0 + 14 + j * (tw + 12), y=y_tgt, w=tw, h=tgt_h,
                            group=gid, ref=t, color=_kind(prj, t), frame=fr)
                    if slots:
                        slot(f"slot:target:{gid}", "+ 대상 설비", x0 + 14 + len(tg) * (tw + 12), y_tgt, tw, tgt_h, "eq", group=gid, frame=fr)
                # TCP-IP 쪽 기기: 그룹의 입력 장치와 이 그룹에 붙인 사람 입력 그룹(2026-11-30). 틀 안 / 틀 아래(below)
                items = group_inputs(g) + [manual_item(m) for m in manual if m.get("host") == gid] + placed_office(fr)
                tb = target_boxes({gid})
                inside = [it for it in items if not it["below"]]
                if inside:
                    in_low = max(in_low or 0, place_set(inside, tb, x0, inputs_y, fr, r))
                pend_below.append(([it for it in items if it["below"]], tb, x0, fr))
            if in_low is not None:                      # 입력 장치가 있는 줄은 틀이 입력 장치까지 내려온다(줄 안에서 높이를 맞춘다)
                frame_bottom = in_low + 24
            for b in frames:
                b["h"] = frame_bottom - frame_top
            # 라인 묶음의 '한 틀에 묶기'(box, 2026-11-30 사용자 요청: Figma 주식회사담꽃_V3.1 2.1 처럼 여러 그룹을 한 틀 안에): 그 라인 그룹들을
            # 감싸는 틀 하나(lframe:<라인>, 줄을 넘으면 #줄)를 두고, 그룹 틀은 그리지 않는 안쪽 틀(inner)로 남겨 그룹째 옮길 수 있게 한다
            lrow: list[str] = []                       # 이 줄의 라인 틀
            for name, a, b_, a0, ln in segs:
                mem = [f for f in frames if a <= f["col"] <= b_]
                if not ln.get("box") or not mem:
                    continue
                lid = f"lframe:{name}" if a == a0 else f"lframe:{name}#{r + 1}"
                lrow.append(lid)
                x0 = min(f["x"] for f in mem)
                lf = add(id=lid, kind="frame", x=x0, y=frame_top, w=max(f["x"] + f["w"] for f in mem) - x0, h=frame_bottom - frame_top,
                         line=name)
                boxes.remove(lf)                       # 안쪽 틀보다 앞에(화면에서 안쪽 틀을 누를 수 있게)
                boxes.insert(boxes.index(mem[0]), lf)
                for f in mem:
                    f["frame"], f["inner"] = lid, True
            # 구역(2026-11-30): 이 줄의 그룹 틀에 넣은 구역은 그 틀 안 아래쪽(줄의 틀 높이를 함께 늘린다), 라인 틀에 넣은 구역은 안쪽 그룹 틀
            # 아래(라인 틀만 늘어난다, Figma 담꽃 V3.1 2.1: 큰 틀 안 세 그룹 아래의 작업자·태블릿 PC·데이터 목록 칸)
            here = {f["id"]: f for f in frames}
            ys = {}
            for z in zones:
                f = here.get(z.get("host"))
                if f is not None:
                    ys[f["id"]] = place_zone(z, f["x"] + 14, f["w"] - 28, ys.get(f["id"], frame_bottom + 30), f["id"]) + 40   # 위 선 자리(34)
            if ys:
                frame_bottom = max(ys.values()) - 16
                for b in frames:
                    b["h"] = frame_bottom - frame_top
            low_of = {}                                # 틀 아래에 둔 기기의 기준(라인 틀 아래 구역이 있으면 그 아래)
            for lid in lrow:
                lf = next(b for b in boxes if b["id"] == lid)
                # 안쪽 그룹 틀을 옮겨 둔 자리(위치 조정)까지 넣어 묶음 틀 너비에 맞춘다(2026-11-30 점검: 옮긴 그림에서 구역이 묶음 틀보다 좁았다)
                rs = [(f["x"] + (offsets or {}).get(f["id"], {}).get("dx", 0), f["x"] + f["w"] + (offsets or {}).get(f["id"], {}).get("dx", 0),
                       f["y"] + f["h"] + (offsets or {}).get(f["id"], {}).get("dy", 0)) for f in frames if f.get("frame") == lid]
                zx0, zx1 = min(q[0] for q in rs), max(q[1] for q in rs)
                zy = max([frame_bottom] + [q[2] for q in rs]) + 40   # 구역 위 TCP-IP 선이 위 설비와 떨어지게
                zs_l = [z for z in zones if z.get("host") == lid]
                for z in zs_l:
                    zy = place_zone(z, zx0 + 14, zx1 - zx0 - 28, zy, lid) + 40
                lf["h"] = (zy - 16 if zs_l else max([frame_bottom] + [q[2] for q in rs])) - lf["y"]
                for f in frames:
                    if f.get("frame") == lid:
                        low_of[f["id"]] = lf["y"] + lf["h"]
            row_bottom = in_bottom = max([frame_bottom] + list(low_of.values()))
            for its, tb, x0, fr in pend_below:          # 틀 아래에 둔 기기(틀은 감싸지 않는다)
                if its:
                    base = low_of.get(fr, frame_bottom)
                    row_bottom = in_bottom = max(row_bottom, place_set(its, tb, x0, base + BELOW_GAP * s, fr, (r, "b"), None, True))
        else:
            # 공정 열: 공정명 띠, 집계 장치 사슬(여럿이면 칸을 늘려 가로로 나란히)과 사람 입력 그룹 설비 사진,
            # 입력 장치(줄 안에서 높이를 맞춘다). 설치 장소 상자(loc)는 2026-12-04 사용자 요청으로 그리지 않는다
            frame_top = y_bus - FRAME_OVER                # 집계 선이 공간 틀 안 위쪽을 지난다(양식)
            body_y = y_bus + 56
            chain_y0 = body_y
            frames, bottoms, pending = [], [], []
            for k, c in enumerate(row):
                fr = c["key"]
                x0 = xs_row[k]
                if c.get("slot"):                       # 구성: "+ 공정" 자리(고객사 공정 목록에서 고른다)
                    slot("slot:space", "+ 공정", x0, frame_top, cw, 120, "space")
                    continue
                fw = units(c) * cw + (units(c) - 1) * gap
                fi = fw - 28                            # 틀 안 너비
                frames.append(add(id=fr, kind="frame", x=x0, y=frame_top, w=fw, h=0,
                                  name=f"{c['title']} 공정 영역" if c["title"] else "공정 없는 영역", process=c["title"] or ""))
                if c["title"] and show_band:            # 공정명 띠: 틀 바로 위, 틀 너비의 86%(양식)
                    bw = fw * 0.86
                    add(id=f"{fr}/head", kind="phead", x=x0 + (fw - bw) / 2, y=frame_top - BAND_H, w=bw, h=BAND_H,
                        name=c["title"], frame=fr)
                low = chain_y0
                for j, g in enumerate(chains(c)):       # 사슬마다 한 칸
                    gid, ux, y = g["id"], x0 + j * (cw + gap), chain_y0
                    lines = wrap(g["data"], inner * 0.58 - 16)
                    ch = max(len(lines) * lh + 70, 210)
                    if g["collector"]:                  # 빈 그룹은 집계 장치 없이(2026-12-03)
                        add_collector(g, ux, y, ch, lines, fr, r)
                    y += ch + 70 * s
                    if g["plc"] or slots:
                        y += WRAP_PAD
                        pw = min(inner * 0.8, 300)
                        if g["plc"]:
                            add(id=f"group:{gid}/plc", kind="plc", x=ux + cw / 2 - pw / 2, y=y, w=pw, h=plc_h, group=gid, frame=fr)
                        else:
                            slot(f"slot:plc:{gid}", "+ PLC", ux + cw / 2 - pw / 2, y, pw, plc_h, "none", group=gid, frame=fr)
                        y += plc_h + 70 * s
                    tg = g["targets"]
                    nt = len(tg) + (1 if slots else 0)
                    if nt:
                        tw = (inner - (nt - 1) * 12) / nt
                        for jj, t in enumerate(tg):
                            add(id=f"group:{gid}/target:{jj}", kind="target", x=ux + 14 + jj * (tw + 12), y=y, w=tw, h=tgt_h,
                                group=gid, ref=t, color=_kind(prj, t), frame=fr)
                        if slots:
                            slot(f"slot:target:{gid}", "+ 대상 설비", ux + 14 + len(tg) * (tw + 12), y, tw, tgt_h, "eq", group=gid, frame=fr)
                        y += tgt_h + 40 * s
                    low = max(low, y)
                if slots:                               # 이 공정에 넣는 집계 장치와 입력 장치
                    p = c["title"] or ""
                    half = (fi - 12) / 2
                    slot(f"slot:newcol:{p}", "+ 집계 장치", x0 + 14, low, half, 90, "eq", process=p, frame=fr)
                    slot(f"slot:input:{p}", "+ 입력 장치", x0 + 14 + half + 12, low, half, 90, "eq", process=p, frame=fr)
                    low += 90 + 40 * s
                y = low
                ins = []
                for g in c["manual"]:                   # 사람 입력 그룹: 사진이 있는 대상 설비(금속 검출기 등)는 사진 상자로, 나머지는 입력 장치 제목
                    pics = [t for t in g["targets"] if _pic(prj, col, t) is not None]
                    if pics:
                        tw = min(inner, (fi - (len(pics) - 1) * 12) / len(pics))
                        for j, t in enumerate(pics):
                            add(id=f"group:{g['id']}/target:{g['targets'].index(t)}", kind="target", x=x0 + 14 + j * (tw + 12),
                                y=y, w=tw, h=tgt_h, group=g["id"], ref=t, color=_kind(prj, t), frame=fr)
                        y += tgt_h + 40 * s
                    ins.append(manual_item(g))          # 사진이 없는 대상 설비는 입력 장치 제목으로(manual_item)
                    ins += group_inputs(g)              # 사람 입력 그룹의 다른 입력 장치(바코드 프린터·스캐너 등)도 그 공정 열에 둔다
                for g in c["auto"]:
                    ins += group_inputs(g)
                ins += placed_office(fr)                # 이 공간에 붙인 연결 기기(2026-11-30)
                bottoms.append(y)
                pending.append((ins, x0, fr, fi, {g["id"] for g in chains(c)}))
            # 기기 줄은 사슬 아래 70(전에는 40): 줄의 TCP-IP 선(기기 위 50)이 아래칸 기기가 없는 틀의 아래 테두리와 겹치지 않게(2026-11-30)
            inputs_y = max(bottoms + [chain_y0]) + 70 * s
            # 집계 장치 사슬이 없는 공간(사람 입력 그룹·입력 장치·연결 기기만): 틀을 내려 위쪽 내용(사진)이 줄의 TCP-IP 선 바로 위에
            # 오고, 기기는 그 아래칸에 둔다(2026-11-30 사용자 요청, Figma 주식회사담꽃_V3.1 2.1 HW 구성도 29쪽: 입고·가열·금속검출·출하 공간은
            # 사슬이 있는 충진·내포장 공간보다 낮게 시작한다). 전에는 모든 틀이 줄 위쪽에서 시작해 사슬이 없는 공간은 기기 위가 크게 비었다
            line_y = inputs_y - 50 * s                     # 이 줄의 TCP-IP 선 높이(아래 선 그리기와 같다)
            for k, (pend, fb) in enumerate(zip(pending, frames)):
                if pend[4]:                                # 사슬이 있는 공간은 줄 위쪽에 맞춘다(집계 선이 틀 안 위쪽을 지난다)
                    continue
                fr = pend[2]
                mine = [b for b in boxes if b.get("frame") == fr and b["kind"] != "phead"]
                if mine:
                    d = max(0.0, (line_y - 30) - max(b["y"] + b["h"] for b in mine))
                    top = min(b["y"] for b in mine) + d - 24
                else:                                      # 위쪽 내용이 없으면 TCP-IP 선이 틀 위쪽 테두리와 겹치지 않게 70 띄운다
                    d, top = 0.0, line_y - 70
                for b in mine:
                    b["y"] += d
                bottoms[k] += d
                dt = max(0.0, top - fb["y"])
                fb["y"] += dt
                for b in boxes:
                    if b.get("frame") == fr and b["kind"] == "phead":
                        b["y"] += dt
            # 공정 틀마다 안에 든 것만큼의 높이(2026-11-27 사용자 요청: 같은 줄에서 가장 긴 틀에 맞추면 침지·포장 패널이 과하게 길었다).
            # 입력 장치는 지금처럼 줄 안에서 같은 높이에서 시작한다
            raw, below_pend = [], []
            for k, (ins, x0, fr, fi, gids) in enumerate(pending):
                tb = target_boxes(gids)                 # 이 공간 수집 그룹들의 대상 설비(붙인 기기를 그 바로 아래에)
                inside = [it for it in ins if not it["below"]]
                below_pend.append(([it for it in ins if it["below"]], tb, x0, fr, fi))
                raw.append(place_set(inside, tb, x0, inputs_y, fr, r, fi) if inside else bottoms[k])

            def fitted(fb: dict, default: float) -> float:
                """틀 안에 남는 상자의 맨 아래(위치 조정으로 틀 밖에 옮긴 상자는 뺀다. 다음 줄도 그만큼 올라온다)."""
                ys = []
                for b in boxes:
                    if b.get("frame") != fb["id"] or b["kind"] == "phead" or b.get("outside"):   # 틀 아래에 둔 기기는 빼고 잰다
                        continue
                    o = (offsets or {}).get(b["id"]) or {}
                    cx, y = b["x"] + b["w"] / 2 + o.get("dx", 0), b["y"] + o.get("dy", 0)
                    if fb["x"] <= cx <= fb["x"] + fb["w"] and y >= fb["y"]:
                        ys.append(y + b["h"])
                return max(ys) if ys else default
            own = [fitted(fb, bot) for fb, bot in zip(frames, raw)]
            frame_bottom = max(own + [chain_y0]) + 24
            for b, bot in zip(frames, own):
                b["h"] = max(max(bot, chain_y0) + 24 - b["y"], EMPTY_FRAME_H)   # 사슬이 없는 공간은 틀이 내려와 있다
                if not any(x.get("frame") == b["id"] and x["kind"] != "phead" for x in boxes):
                    b["h"] = EMPTY_SPACE_H              # 틀만 있는 공간: 기기 줄 높이에서 시작해 연결 기기 하나가 들어간다(2026-12-04)
                    frame_bottom = max(frame_bottom, b["y"] + b["h"])   # 다음 줄이 이 틀과 겹치지 않게
            row_bottom = in_bottom = frame_bottom
            for (its, tb, x0, fr, fi), fb in zip(below_pend, frames):   # 틀 아래에 둔 기기(그 틀 바로 밑, 틀은 감싸지 않는다)
                if its:
                    row_bottom = in_bottom = max(row_bottom, place_set(its, tb, x0, fb["y"] + fb["h"] + BELOW_GAP * s, fr, (r, "b"), fi, True))
        row_spans.append((n_row0, len(boxes)))
        y_bus = row_bottom + 110 * s
        if r + 1 < len(rows) and titled(rows[r + 1]):   # 다음 줄의 공정명 띠 자리
            y_bus += BAND_H + FRAME_OVER
    # 사람 입력 그룹(수집 그룹별 열에서는 열에 속하지 않는다): 맨 아래 줄
    my = in_bottom + 60 * s if loose or (slots and not by_process) else in_bottom
    mx = fx0
    for g in loose:
        lines = wrap(g["data"], 360)
        title = ", ".join(display_name(prj, t) for t in g["targets"])
        nr = name_rows({"ref": g["collector"], "title": title}, 380)
        h = 150 + 40 + len(lines) * lh + 20 + (nr - 1) * NAME_LH
        add(id=f"manual:{g['id']}", kind="input", x=mx, y=my, w=380, h=h, group=g["id"], ref=g["collector"],
            color=g["kind"], lines=lines, title=title, name_rows=nr)
        mx += 400
    if slots and not by_process:                       # 사람이 입력하는 장치(태블릿 등): 맨 아래 줄
        slot("slot:input", "+ 입력 장치", mx, my, 380, 150, "eq")
    # 넣은 틀이 이 그림에 없거나 넣을 틀을 정하지 않은 구역(공정별 그림은 모두): 그림 아래
    free_z = [z for z in zones if z["id"] not in zone_done]
    if free_z:
        zy = max((b["y"] + b["h"] for b in boxes if b["kind"] not in ("legend", "slot")), default=M) + 100
        for z in free_z:
            zy = place_zone(z, fx0, None, zy, None) + 40
    # 사무실 기기(오른쪽 열)
    link_box = office_source(uppers)
    oy = (link_box["y"] + link_box["h"] / 2 + 90) if link_box else M
    for i in free_office:                               # 붙일 곳을 정하지 않은 연결 기기만(붙인 기기는 그 틀 안)
        ref = obase[i]
        pic = _pic(prj, col, ref)
        h = 170 if pic is not None else 70
        e = _any(prj, ref)
        add(id=f"office:{i}", kind="office", x=W - M - ow, y=oy, w=ow, h=h, ref=ref, pic=pic,
            name=(e.name if e else ref), color=(_kind(prj, ref) if e else None))
        oy += h + 34
    if slots:
        slot("slot:office", "+ 연결 기기", W - M - ow, oy, ow, 90, "eq")     # 이전 "+ 사무실 기기"(2026-11-27: 사무실이라는 보장이 없다)
    gcount = {g["id"]: g for g in col.get("groups", [])}
    for b in boxes:                                    # 대상 설비 이름: 상자 너비에서 줄을 나눈다(좁은 상자는 여러 줄, part_boxes)
        if b["kind"] == "target":
            g = gcount.get(b.get("group"))
            n = item_count(g, "t", b["ref"]) if g is not None else 1      # 그룹에 넣은 수량(기본 1대, 2026-11-26)
            e = _any(prj, b["ref"])
            b["name_rows"] = len(name_lines((e.name if e else b["ref"]) + count_mark(n, b.get("color")), b["w"]))

    # 연결 기기 메모(2026-12-01 사용자 요청: 틀 아래에 둔 태블릿 PC 같은 기기에 메모를 붙인다). 그 기기 상자 오른쪽 같은 높이에 노란 메모를 두고
    # 가는 점선으로 잇는다. 기기를 옮기면 함께 옮겨지고(frame 을 기기로), 메모만 따로 더 옮길 수 있다. 식별자 onote:<순번>
    obox = {b["id"]: b for b in boxes if re.fullmatch(r"office:\d+", b["id"])}
    for i, nt in enumerate(col.get("office_notes") or []):
        anc = obox.get(f"office:{office.index(nt['office'])}") if nt.get("office") in office else None
        if not anc:
            continue
        fs_ = nt.get("size") or 26                      # 글자 크기(2026-12-01, 기본 26)
        f_o = _font(FONT_R, fs_) if nt.get("size") else f_n2
        nw = max(probe.textlength(t, font=f_o) for t in nt["lines"]) + 56
        nh = (fs_ + 6) * len(nt["lines"]) + 28
        add(id=f"onote:{i}", kind="unote", x=anc["x"] + anc["w"] + 40, y=anc["y"] + anc["h"] / 2 - nh / 2, w=nw, h=nh,
            lines=nt["lines"], style="memo", anchor=anc["id"], frame=anc["id"], name=nt["lines"][0],
            **{k: nt[k] for k in NOTE_KEYS if k in nt})
    # 도면에서 추가한 메모(2026-12-02 사용자 지시, docs/hw_notes.md): 그 그림의 자리(pos, 그림 맞춤 전 좌표)에 둔다. 설비에 붙지 않고
    # 가리키는 곳은 지시선(inner_links)으로 잇는다. 크기는 옛 메모와 같은 규칙(style memo: 보통 글자, box: 첫 줄 굵고 크게)
    fig_ = "process" if by_process else "group"
    for nt in col.get("notes") or []:
        p_ = (nt.get("pos") or {}).get(fig_)
        if not p_:
            continue
        memo_ = nt.get("style") != "box"
        fonts_ = [f_n2 if memo_ else (f_n1 if j == 0 else f_n2) for j in range(len(nt["lines"]))]
        if nt.get("size"):
            fonts_ = [_font(FONT_R, nt["size"])] * len(nt["lines"])
        sp_ = nt.get("spans") or []
        nw = max(note_line_width(probe, t, [s for s in sp_ if s["l"] == j], f) for j, (t, f) in enumerate(zip(nt["lines"], fonts_))) + 56
        nh = (nt["size"] + 6) * len(fonts_) + 28 if nt.get("size") else sum(40 if (f is f_n1) else 32 for f in fonts_) + 28
        # 메모의 이미지(2026-12-07 사용자 지시, 풀잎라인 v5.0 2.1 의 'GPU 서버' 상자의 로고): pictures 의 "note:<id>". 글 왼쪽에 글 높이만큼 둔다
        pic_ = _pic(prj, col, f"note:{nt['id']}")
        extra_ = {}
        if pic_ is not None:
            side_ = max(NOTE_PIC[0], min(NOTE_PIC[1], nh - 28))
            extra_ = {"pic": pic_, "pic_w": side_, "text_w": nw - 56}
            nw, nh = nw + side_ + NOTE_PIC[2], max(nh, side_ + 28)
        add(id=f"note:{nt['id']}", kind="unote", x=p_[0], y=p_[1], w=nw, h=nh, lines=nt["lines"], style="box" if not memo_ else "memo",
            name=nt["lines"][0], spans=sp_, **({"round": nt["round"]} if "round" in nt else {}), **{k: nt[k] for k in NOTE_KEYS if k in nt}, **extra_)
    # 위치 조정: 틀을 옮기면 그 틀의 상자(frame)가 함께 옮겨진다. 상자 안의 사진·명칭·설명은 개별 요소로, 상자를 따라가고
    # 저마다 더 옮길 수 있다(식별자 "<상자>#pic|name|text", 2026-11-24 사용자 요청)
    offsets = tie_offsets(offsets or {})
    # 좌표 방식('수정2', 2026-12-02 사용자 결정, docs/hw_canvas_plan.md): pins 를 주면 상자의 자리·크기를 저장한 좌표로 두고, 옮긴 뒤 자리를 다시
    # 고치는 자동 규칙(가운데 맞춤, 틀 늘리기·감싸기·내리기)을 쓰지 않는다. 선은 그 자리에서 지금과 같은 방법으로 긋는다
    fixed = pins is not None
    synced = bool(slots and offsets)
    if synced:
        # 구성 탭(빈 자리 있는 그림)도 위치 탭과 같은 자리에 그린다(2026-11-30 사용자 요청: 위치 탭에서 틀 순서를 바꿔 놓았더니 구성 탭에서는
        # 틀이 겹쳤다). 위치 조정은 빈 자리 없는 그림 기준의 거리라 빈 자리 있는 그림에 그대로 더하면 어긋난다. 틀과 틀 밖 상자는 빈 자리 없는
        # 그림에서의 자리로 옮기고, 틀 안 상자는 틀과 함께 옮긴다(제 위치 조정은 그대로). 빈 자리는 아래에서 옮긴 상자 옆으로 다시 둔다
        real = {b["id"]: b for b in layout_hw(prj, col, stretch, offsets, False, mode, width)["boxes"]}
        offsets = {**offsets, **{b["id"]: {"dx": real[b["id"]]["x"] - b["x"], "dy": real[b["id"]]["y"] - b["y"]}
                                 for b in boxes if b["id"] in real and not b.get("frame") and b["kind"] != "slot"}}
    # 연결 기기의 수량은 적은 값만 붙인다(2026-12-01 사용자 요청: 데이터 수집장치·청소기처럼 여러 대인 기기에 기준정보 총 수량을 띄우지 말고
    # 몇 대인지 적게 한다). 적지 않았으면 1(표기 없음). qty_mark 가 count 를 쓴다
    ocnt = col.get("office_counts") or {}
    for b in boxes:
        om_ = re.fullmatch(r"office:(\d+)", b["id"])
        if om_ and int(om_.group(1)) < len(office):
            b["count"] = ocnt.get(office[int(om_.group(1))], 1)
            b["okey"] = office[int(om_.group(1))]      # 놓은 것의 열쇠(기기별 값·좌표 배치·지시선이 이것으로 가리킨다, 2026-12-04)
    # 외곽선을 둔 연결 기기(2026-12-04 사용자 지시: 크기를 바꾸면 외곽선만 커지고 줄고, 안의 이미지·명칭은 크기를 바꾸지 않는다).
    # 자동 크기(nat)를 남겨 두고 part_boxes 가 이미지·명칭을 그 크기로 상자 왼쪽 위에 둔다. 상자는 그보다 작게 줄지 않는다
    # 틀에 붙인 기기(입력 장치 상자로 놓인다, office_item)도 외곽선을 정했으면 붙이지 않은 기기와 같은 크기·모양으로 그린다(2026-12-07 사용자 목표:
    # 태블릿에 외곽선을 두고 안에 메모를 넣어 틀 안에 배치한다. 전에는 붙이는 순간 외곽선 설정이 듣지 않고, 크기를 늘이면 이미지가 커졌다).
    # 붙이기 전에 외곽선을 정했든 붙인 뒤에 정했든 그림이 같다. 자동 자리에서는 입력 장치 자리의 가로 가운데에 둔다
    osty = col.get("office_style") or {}
    for b in boxes:
        if b["kind"] == "input" and b.get("okey"):
            # onat: 연결 기기로서의 자동 크기(오른쪽 열에 둘 때의 크기). 좌표 배치는 틀에 바로 더한 기기의 첫 크기를 이것으로 둔다
            # (hw_canvas.fill: 오른쪽 열에서 끌어 넣은 기기와 같은 크기가 되게)
            b["onat"] = (float(OFFICE_BOX_W), 170.0 if _pic(prj, col, b["ref"]) is not None else 70.0)
        st_ = osty.get(b.get("okey"))
        # "none"(2026-12-07 사용자 결정): 틀에 붙인 기기의 기본 점선 상자를 그리지 않고 붙이지 않은 기기처럼 이미지와 명칭만 둔다.
        # 붙이지 않은 기기는 원래 외곽선이 없으므로 정하지 않은 것과 같다
        if b["kind"] not in ("office", "input") or not st_ or (st_["border"] == "none" and b["kind"] != "input"):
            continue
        if b["kind"] == "input":
            nw, nh = b["onat"]
            b["x"] += (b["w"] - nw) / 2
            b["w"], b["h"] = nw, nh
            b.pop("wide", None)
        b["outline"], b["nat"] = True, (b["w"], b["h"])
    known = {b["id"] for b in boxes}
    parent_of = {b["id"]: b["frame"] for b in boxes if b.get("frame")}   # 상자 → 든 틀(안쪽 그룹 틀 → 라인 틀, 구역 요소 → 구역 → 틀)
    row_top = lambda a, b_: min((x["y"] for x in boxes[a:b_] if x["kind"] in ("frame", "phead", "line", "zone") and not x.get("inner")),   # noqa: E731
                                default=None)
    if fixed:
        row_top0 = [row_top(a, b_) for a, b_ in row_spans]   # 줄마다 자동 자리의 맨 위(집계 선이 틀을 따라가게, 아래 '선')
        offsets = apply_pins(boxes, pins)              # 돌려받는 것: 선 손잡이·통신 표기의 옮긴 거리(상자 id 기준)
        known |= {f"{b['id']}#{k}" for b in boxes for k in (b.get("parts") or {})}
    rules = [] if fixed else boxes                     # 아래 자동 규칙을 적용할 상자(좌표 방식이면 없다)
    for b in rules:
        dx = dy = 0.0
        own = offsets.get(b["id"])
        if own:
            dx, dy = own["dx"], own["dy"]
        fid, depth = b.get("frame"), 0
        while fid and depth < 4:                       # 든 틀과 그 틀을 감싼 틀(라인 틀 등)이 옮겨지면 함께
            fr = offsets.get(fid)
            if fr:
                dx, dy = dx + fr["dx"], dy + fr["dy"]
            fid, depth = parent_of.get(fid), depth + 1
        b["x"] += dx
        b["y"] += dy
        sz = offsets.get("size:" + b["id"]) if b["kind"] not in ("frame", "zone") else None
        if sz and b["kind"] in SIZE_KINDS:            # 설비·기기 상자 크기: 오른쪽·아래로 늘이거나 줄인다(사진·이름은 새 크기에 맞춰 가운데)
            lo = (b["w"], b["h"]) if b["kind"] == "unote" else b["nat"] if b.get("outline") else size_min(b["kind"])   # 메모는 글 크기보다 작게 두지 않는다(2026-12-03, apply_pins 와 같다)
            b["w"] = max(lo[0], b["w"] + sz["dx"])
            b["h"] = max(lo[1], b["h"] + sz["dy"])
        if b["kind"] in PART_KINDS:
            b["parts"] = part_boxes(b)
            for key, r in b["parts"].items():
                pid = f"{b['id']}#{key}"
                known.add(pid)
                o = offsets.get(pid)
                if o:
                    b["parts"][key] = [r[0] + o["dx"], r[1] + o["dy"], r[2] + o["dx"], r[3] + o["dy"]]
    # 붙일 곳을 정한 연결 기기는 이미지의 가로 가운데를 붙인 틀(그룹 틀·공정 공간)의 가로 가운데에 맞춘다(2026-12-02 사용자 요청: 상자 크기를
    # 늘이면 이미지가 상자 가운데를 따라 틀 가운데에서 벗어났다). 한 틀에 여럿이면 처음과 끝 이미지의 가운데를 맞춘다. 대상 설비 아래(under)에
    # 붙인 것은 그대로 둔다.
    # 사람이 옮긴 상자도 맞춘 자리를 기준으로 옮긴 만큼 더한다(2026-12-02 사용자 지적, 코드 정리: 전에는 옮긴 상자를 맞춤에서 빼서, 처음 끄는 순간
    # 기준이 맞추기 전 자리로 바뀌어 놓으면 튀고, 같은 틀의 다른 기기가 다시 가운데로 움직였다). 가운데는 사람이 옮긴 양(상자·이미지 조각)을 뺀 자리로 잰다
    by_id = {b["id"]: b for b in boxes}
    sets: dict = {}
    for b in rules:
        om_ = re.fullmatch(r"office:(\d+)", b["id"])
        if not om_ or b.get("under") or "pic" not in (b.get("parts") or {}) or homes[int(om_.group(1))] in (None, "zone"):
            continue
        sets.setdefault((b.get("frame"), bool(b.get("outside"))), []).append(b)

    def base_cx(bx: dict) -> float:                   # 사람이 옮기기 전 이미지 가운데(든 틀이 옮겨진 것은 틀과 함께라 그대로 둔다)
        r = bx["parts"]["pic"]
        moved_ = sum((offsets.get(k) or {}).get("dx") or 0 for k in (bx["id"], bx["id"] + "#pic"))
        return (r[0] + r[2]) / 2 - moved_
    for (fid, _), bs in sets.items():
        fb = by_id.get(fid)
        if fb is None:
            continue
        cs = [base_cx(bx) for bx in bs]
        d = fb["x"] + fb["w"] / 2 - (min(cs) + max(cs)) / 2
        for bx in bs:
            bx["x"] += d
            bx["parts"] = {k: [r[0] + d, r[1], r[2] + d, r[3]] for k, r in bx["parts"].items()}
    # 공정별 공간 틀은 위치 조정 뒤 안에 든 상자에 맞춘다(2026-11-27 사용자 요청: 그룹을 틀 밖으로 옮겨도 그 자리만큼 틀이 길었다).
    # 가운데가 틀의 가로 범위 밖이거나 틀 위로 나간 상자는 빼고 잰다
    for fb in rules:
        if fb["kind"] != "frame" or not fb["id"].startswith("pframe:"):
            continue
        # 틀 안으로 본다: 가운데가 틀의 가로 범위 안이고 틀 위쪽보다 아래(2026-11-30: 전에는 상자 위쪽이 틀 위쪽보다 아래여야 해서, 키 큰
        # 상자를 작은 틀에 끌어 놓으면 틀이 늘지 않고 상자가 틀과 공정명 띠를 덮었다). 위로 나간 TCP-IP 쪽 기기(태블릿·입력 장치·연결 기기)는
        # 틀 안 위쪽으로 내린다. 집계 장치 사슬은 내리지 않는다(PPT 에서 틀만 옮긴 경우 안 상자는 PPT 자리 그대로 남아야 한다)
        inside = [b for b in boxes if b.get("frame") == fb["id"] and b["kind"] != "phead" and not b.get("outside")
                  and fb["x"] <= b["x"] + b["w"] / 2 <= fb["x"] + fb["w"] and b["y"] + b["h"] / 2 >= fb["y"]]
        for b in inside:
            d = fb["y"] + FRAME_IN - b["y"]
            if d > 0 and b["kind"] == "input":
                b["y"] += d
                for key, r in (b.get("parts") or {}).items():
                    b["parts"][key] = [r[0], r[1] + d, r[2], r[3] + d]
        if inside:
            fb["h"] = max(b["y"] + b["h"] for b in inside) + 24 - fb["y"]
        elif any(b.get("frame") == fb["id"] and b["kind"] != "phead" for b in boxes):
            fb["h"] = EMPTY_FRAME_H                    # 안에 든 것을 모두 밖으로 옮긴 공간: 빈 틀만 낮게(2026-11-30: 처음 높이 그대로 길게 남았다)
        # 처음부터 든 것이 없는 공간(틀만 그리는 빈 그룹의 공정)은 처음 높이(EMPTY_SPACE_H)를 둔다. 낮추면 연결 기기 상자보다 낮아
        # 끌어 놓을 자리가 없었다(2026-12-04 사용자 요청: 빈 틀에 연결 기기를 끌어 놓는다)
    # 그룹별 그림의 그룹 틀은 안에 든 상자를 틀 아래 너머로 옮기면 그만큼 아래로 늘어난다(2026-11-30 사용자 요청: 기기를 틀 안에 넣으면
    # 틀 아래가 넓어지고, 다시 빼면 좁아진다). 줄 안에서 맞춘 처음 높이보다 줄지는 않는다. 틀 아래에 둔 기기(outside)는 감싸지 않는다
    for fb in rules:
        if fb["kind"] != "frame" or not fb["id"].startswith("frame:"):
            continue
        inside = [b for b in boxes if b.get("frame") == fb["id"] and b["kind"] != "slot" and not b.get("outside")
                  and fb["x"] <= b["x"] + b["w"] / 2 <= fb["x"] + fb["w"] and b["y"] + b["h"] / 2 >= fb["y"]]
        if inside:
            fb["h"] = max(fb["h"], max(b["y"] + b["h"] for b in inside) + 24 - fb["y"])
    # 배치할 자리를 '틀 안'으로 정한 기기(연결 기기·사람 입력 그룹·입력 장치)는 어디로 옮겨도 그 틀이 감싼다(2026-12-01 사용자 지시: '틀 안'이면
    # 멀리 둬도 틀이 그만큼 커지고, '틀 아래'면 가까워도 틀이 넓어지지 않는다). 위·아래·왼쪽·오른쪽 모두. '틀 아래'(outside)는 감싸지 않는다.
    # 그룹별 그림의 그룹 틀만이다. 공정별 그림의 공간 틀은 공정으로 자리가 정해지고 밖으로 옮긴 상자는 빼고 잰다(2026-11-27 사용자 요청, 위)
    get_ = {b["id"]: b for b in boxes}
    for fb in rules:
        if fb["kind"] != "frame" or not fb["id"].startswith("frame:"):
            continue
        for b in boxes:
            dev = get_.get(b.get("anchor")) if b["kind"] == "unote" else None   # '틀 안' 기기의 메모도 틀 안에서 자유롭게(2026-12-01)
            if dev is not None:
                if dev.get("frame") != fb["id"] or dev.get("outside"):
                    continue
            elif b.get("frame") != fb["id"] or b.get("outside") or not PLACED_RE.fullmatch(b["id"]):
                continue
            x0, y0 = min(fb["x"], b["x"] - 14), min(fb["y"], b["y"] - 14)
            x1, y1 = max(fb["x"] + fb["w"], b["x"] + b["w"] + 14), max(fb["y"] + fb["h"], b["y"] + b["h"] + 24)
            fb.update(x=x0, y=y0, w=x1 - x0, h=y1 - y0)

    def resize(fb: dict) -> None:
        """구역 크기(2026-11-30 사용자 결정: 구성 탭에서 틀을 늘리거나 줄인다). 위치 조정 "size:<틀>" 의 dx·dy 만큼 너비·높이를 바꾸되
        안에 든 것(라인 틀은 안쪽 틀)보다 작아지지 않는다."""
        # 구역은 크기를 정하지 않았어도 안의 요소(크기를 늘린 요소 포함, 2026-12-01)를 감싼다
        sz = offsets.get("size:" + fb["id"]) or ({"dx": 0, "dy": 0} if fb["kind"] == "zone" else None)
        if not sz:
            return
        inner = [b for b in boxes if b is not fb and fb["id"] in (b.get("frame"), parent_of.get(b.get("frame")))
                 and b["kind"] not in ("phead", "slot", "unote") and not b.get("outside")]   # 기기 메모는 틀 밖에 둘 수 있다
        pad = 0 if fb["kind"] == "zone" else 14
        fb["w"] = max(fb["w"] + sz["dx"], max((b["x"] + b["w"] + pad - fb["x"] for b in inner), default=60))
        fb["h"] = max(fb["h"] + sz["dy"], max((b["y"] + b["h"] + pad + 10 - fb["y"] for b in inner), default=60))
    # 묶음 틀 안 구역은 안쪽 그룹 틀이 (옮기거나 늘어나) 내려오면 그 아래로 함께 내린다(구역을 따로 옮겼으면 그대로)
    for zb in [b for b in rules if b["kind"] == "zone" and str(b.get("frame", "")).startswith("lframe:") and not offsets.get(b["id"])]:
        mem = [f for f in boxes if f["kind"] == "frame" and f.get("frame") == zb["frame"]]
        need = max((f["y"] + f["h"] for f in mem), default=zb["y"]) + 40 - zb["y"]
        if need > 0:
            for b in boxes:
                if b is zb or b.get("frame") == zb["id"]:
                    b["y"] += need
                    if b.get("parts"):
                        b["parts"] = {k: [q[0], q[1] + need, q[2], q[3] + need] for k, q in b["parts"].items()}
    for fb in rules:                                   # 구역 크기를 먼저(넣은 틀이 그 구역을 감싸게)
        if fb["kind"] == "zone":
            resize(fb)
    for fb in rules:                                   # 그룹 틀은 안에 넣은 구역이 크기로 늘어나면 그만큼 늘어난다
        if fb["kind"] == "frame" and fb["id"].startswith("frame:"):
            zs = [z for z in boxes if z["kind"] == "zone" and z.get("frame") == fb["id"]]
            if zs:
                fb["h"] = max(fb["h"], max(z["y"] + z["h"] for z in zs) + 24 - fb["y"])
    for fb in rules:
        if fb["kind"] == "frame" and not fb["id"].startswith("lframe:"):
            resize(fb)
    for fb in rules:                                   # 라인 틀은 안쪽 그룹 틀(옮기거나 늘어난 뒤)을 모두 감싼다
        mem = [f for f in boxes if f["kind"] == "frame" and f.get("frame") == fb["id"]] if fb["id"].startswith("lframe:") else []
        if mem:                                        # 라인 틀 안 구역은 둘레 14·아래 24 를 두고 감싼다
            zs = [z for z in boxes if z["kind"] == "zone" and z.get("frame") == fb["id"]]
            rs = [(f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]) for f in mem] + \
                 [(z["x"] - 14, z["y"], z["x"] + z["w"] + 14, z["y"] + z["h"] + 24) for z in zs]
            x0, y0 = min(q[0] for q in rs), min(q[1] for q in rs)
            fb.update(x=x0, y=y0, w=max(q[2] for q in rs) - x0, h=max(q[3] for q in rs) - y0)
            resize(fb)
    # 공정명 띠와 본문 틀은 하나다(2026-12-01 사용자 요청: 띠만 따로 끌려 틀에서 떨어졌다). 띠는 제 위치 조정을 쓰지 않고, 틀을 옮기거나
    # 크기를 바꾼 뒤 틀 바로 위 가운데(틀 너비의 86%)에 다시 둔다
    fr_of = {b["id"]: b for b in boxes if b["kind"] == "frame"}
    for hb in boxes:
        f_ = fr_of.get(hb.get("frame")) if hb["kind"] == "phead" else None
        if f_:
            hb["w"] = f_["w"] * 0.86
            hb.update(x=f_["x"] + (f_["w"] - hb["w"]) / 2, y=f_["y"] - BAND_H)
    known -= {b["id"] for b in boxes if b["kind"] == "phead"}   # 띠의 옛 위치 조정은 쓰지 않는 값(저장 때 지운다)
    known |= {"size:" + b["id"] for b in boxes if b["kind"] in SIZE_KINDS}   # 틀·구역·설비 상자의 크기도 쓰는 위치 조정이다
    unused = [k for k in offsets if k not in known]
    if synced:                                         # 위치 탭 자리로 옮긴 상자에 맞춰 빈 자리를 다시 둔다(겹치지 않게)
        frames_ = [b for b in boxes if b["kind"] == "frame"]
        offs_ = [b for b in boxes if b["kind"] == "office"]
        low = max((b["y"] + b["h"] for b in boxes if b["kind"] not in ("slot", "legend")), default=0) + 60
        tail = [b for b in boxes if b["id"] == "slot:input"]   # 맨 아래 줄 빈 자리(옮긴 상자 아래)
        for sb in boxes:
            if sb["id"] in ("slot:newcol", "slot:space"):   # 그 줄 틀의 오른쪽 끝 다음. 연결 기기 열까지 닿으면 맨 아래 줄
                row_f = [f for f in frames_ if f["y"] < sb["y"] + sb["h"] and sb["y"] < f["y"] + f["h"]]
                right = max((f["x"] + f["w"] for f in row_f), default=None)
                if right is not None and right + gap + sb["w"] <= fx1:
                    sb["x"] = right + gap
                elif row_f:
                    tail.append(sb)
            elif sb["id"] == "slot:upper" and uppers:       # 첫 상위 시스템 왼쪽
                sb["x"], sb["y"] = uppers[0]["x"] - 60 - sb["w"], uppers[0]["y"]
            elif sb["id"] == "slot:office" and offs_:       # 맨 아래 연결 기기 아래
                last = max(offs_, key=lambda b: b["y"] + b["h"])
                sb["x"], sb["y"] = last["x"] + last["w"] / 2 - sb["w"] / 2, last["y"] + last["h"] + 34
        tx = fx0
        for sb in tail:
            sb["x"], sb["y"] = tx, max(sb["y"], low)
            tx += sb["w"] + gap

    # 선
    new_hex, old_hex = project_colors(prj)
    kc = lambda k: new_hex if k == "new" else old_hex          # noqa: E731
    lines_out: list[dict] = []
    labels: list[dict] = []
    get = {b["id"]: b for b in boxes}

    def pic_of(b):              # 선이 사진에 닿는 상자(틀에 붙인 연결 기기·사람 입력 그룹)의 사진 자리. 없으면 None
        if not re.fullmatch(r"office:\d+|manual:[^/#]+", b["id"]) or not b.get("ref") or _pic(prj, col, b["ref"]) is None:
            return None                         # 사진이 없으면 사진 자리가 비므로 지금처럼 상자에 닿는다
        return (b.get("parts") or {}).get("pic")

    def bc(b, side):            # 상자 위·아래 가운데
        return (b["x"] + b["w"] / 2, b["y"] if side == "top" else b["y"] + b["h"])

    for b in boxes:                                    # 상위 시스템 옆 상자·메모: 가까운 옆면끼리 점선(메모는 가는 회색)
        anc = b.get("upper") or b.get("anchor")          # 상위 시스템 메모, 또는 연결 기기 메모(2026-12-01)
        if b["kind"] != "unote" or anc not in get or "fill" in b or "border" in b:   # 모양을 정한 메모(틀 안 상자)는 잇지 않는다(2026-12-01)
            continue
        u = get[anc]
        ny, uy = b["y"] + b["h"] / 2, u["y"] + u["h"] / 2
        a, c_ = ((b["x"] + b["w"], ny), (u["x"], uy)) if b["x"] + b["w"] / 2 < u["x"] + u["w"] / 2 else ((b["x"], ny), (u["x"] + u["w"], uy))
        mx = (a[0] + c_[0]) / 2
        lines_out.append({"pts": [a, (mx, a[1]), (mx, c_[1]), c_] if abs(ny - uy) > 1 else [a, c_],
                          "color": SUB if b.get("style") == "memo" else INK, "dash": True, "w": LINK_W})
    # 상위 시스템 사이: 점선과 위쪽 끝점(양식). 선마다 모양을 정하거나 숨길 수 있다(2026-12-07 사용자 지시, collection 의 upper_lines:
    # 풀잎라인 v5.0 2.1 은 MES 와 Edge PC 사이가 집계 선 색이고, AI Server 와 MES 사이는 기본 선 대신 화살표 둘이다). 정하지 않으면 지금까지와 같다
    ulook = {x["to"]: x for x in col.get("upper_lines") or [] if x.get("fig", "process") == fig_now}
    for n, (a, b) in enumerate(zip(uppers, uppers[1:]), start=1):
        st = ulook.get(b.get("ref")) or {}
        if st.get("hide"):
            continue
        ln_ = {"pts": _orth(bc(a, "bottom"), bc(b, "top")), "color": INK, "dash": True, "dot": bc(a, "bottom"), "uline": n,
               **line_look(st, True, "trunk")}             # "trunk" 는 집계 선 색을 정한 뒤 아래에서 바꾼다
        if st.get("arrow"):
            ln_["arrow"] = st["arrow"]
            if st["arrow"] != "end":                    # 위 끝에 화살촉이 있으면 끝점 원은 그리지 않는다
                del ln_["dot"]
        lines_out.append(ln_)
    # 집계 선: 줄마다 집계 장치 사슬마다 내려간다(공정 열의 사슬은 칸마다 나란히 있다)
    chains = [g for c in cols for g in c["auto"]]
    # 집계 선이 내려가는 곳(2026-12-03 사용자 결정): 상위 시스템 선을 켠 그룹(collection.upper_on)의 집계 장치, 빈 그룹이면 첫 대상 설비,
    # 그것도 없으면 그룹별 그림의 그룹 틀. 끈 그룹에는 내려가지 않는다
    from collection import upper_on

    def head_of(g: dict, fr: str) -> dict | None:
        return (get.get(f"group:{g['id']}/collector") or get.get(f"group:{g['id']}/target:0")
                or (None if by_process else get.get(fr)))
    heads = [[(g, h) for c in row for g in c["auto"] if upper_on(g) and (h := head_of(g, c["key"])) is not None] for row in rows]
    linked = [g for row in heads for g, _ in row]
    # 집계 선 색(신규·기존 장비 색). 선 모양에서 '집계 선 색'을 고른 선이 함께 쓴다(2026-12-07)
    trunk_hex = new_hex if not chains or any(g["kind"] == "new" for g in (linked or chains)) else old_hex
    for ln_ in lines_out:
        if ln_["color"] == "trunk":
            ln_["color"] = trunk_hex
    wraps: list[dict] = []
    # 선 옮기기(2026-11-30 사용자 요청: 위치 탭에서 선 자리도 옮긴다). 줄마다 집계 선 높이(wire:obus:<줄>), 다음 줄로 내려가는 왼쪽 세로선
    # (wire:trunk), 줄마다 TCP-IP 선 높이(wire:tcp:<순번>), 오른쪽 TCP-IP 세로선(wire:net). 위치 조정의 dy·dx 로 옮기고 손잡이를 돌려준다
    handles: list[dict] = []

    def woff(key: str, axis: str) -> float:
        return float((offsets.get(key) or {}).get("dy" if axis == "y" else "dx", 0))

    def hhandle(key: str, x0: float, x1: float, y: float, label: str) -> None:
        if x1 - x0 < 60:
            x0, x1 = (x0 + x1) / 2 - 30, (x0 + x1) / 2 + 30
        handles.append({"id": key, "kind": "wire", "axis": "y", "x": x0, "y": y - 10, "w": x1 - x0, "h": 20, "label": label})

    def vhandle(key: str, x: float, y0: float, y1: float, label: str) -> None:
        if y1 - y0 < 60:
            y0, y1 = (y0 + y1) / 2 - 30, (y0 + y1) / 2 + 30
        handles.append({"id": key, "kind": "wire", "axis": "x", "x": x - 10, "y": y0, "w": 20, "h": y1 - y0, "label": label})
    row_buses = [y + woff(f"wire:obus:{r}", "y") for r, y in enumerate(row_buses)]
    if fixed and len(row_spans) == len(row_buses):     # 좌표 방식: 줄의 집계 선은 그 줄의 틀이 옮겨진 만큼 따라간다(기본 자리, 손잡이로 더 옮긴다)
        for r, (a, b_) in enumerate(row_spans):
            now_ = row_top(a, b_)
            if now_ is not None and row_top0[r] is not None:
                row_buses[r] += now_ - row_top0[r]
    if row_buses:
        bus_y = row_buses[0]
    if chains:
        trunk = new_hex if any(g["kind"] == "new" for g in (linked or chains)) else old_hex
        xc = fx0 - 12 + woff("wire:trunk", "x")         # 다음 줄로 내려가는 세로선(왼쪽 여백)
        later = [r for r in range(1, len(rows)) if heads[r]]
        # 줄 사이로 잇기(2026-12-02 사용자 요청, Figma 주식회사담꽃_V3.1 2.1): 다음 줄로 가는 선이 왼쪽 여백 대신 윗줄 틀 사이의 빈 곳으로
        # 내려와, 아랫줄은 틀 위(줄 사이 틈)를 지나며 그 줄의 집계 장치로 내려간다. 틈이 없으면 왼쪽 여백
        if col.get("process_row_link" if by_process else "row_link") == "gap" and later and len(row_spans) == len(rows):
            def tops(k: int) -> list[dict]:
                a, b_ = row_spans[k]
                return [x for x in boxes[a:b_] if x["kind"] in ("frame", "phead", "line", "zone") and not x.get("inner")]
            for r in later:
                above = [x["y"] + x["h"] for x in boxes[row_spans[r - 1][0]:row_spans[r - 1][1]] if x["kind"] != "slot"]
                here = [x["y"] for x in tops(r)]
                if above and here:
                    row_buses[r] = (max(above) + min(here)) / 2 + woff(f"wire:obus:{r}", "y")
            fr0 = sorted((x for x in tops(0) if x["kind"] == "frame"), key=lambda x: x["x"])
            cands = [(a["x"] + a["w"] + b_["x"]) / 2 for a, b_ in zip(fr0, fr0[1:]) if b_["x"] - (a["x"] + a["w"]) >= 16]
            if fr0:
                cands.append(fr0[-1]["x"] + fr0[-1]["w"] + 24)
            free = [cx for cx in cands if all(not (x["x"] - 6 <= cx <= x["x"] + x["w"] + 6)
                                               for k in range(later[-1]) for x in tops(k) if k > 0)]
            want = bc(uppers[-1], "bottom")[0] if uppers else sum(h["x"] + h["w"] / 2 for _, h in heads[0]) / max(1, len(heads[0]))
            if free:
                xc = min(free, key=lambda cx: abs(cx - want)) + woff("wire:trunk", "x")
        ex = None
        for r in range(len(rows)):
            if not linked:                              # 상위 시스템 선을 잇는 그룹이 없으면 집계 선을 긋지 않는다
                break
            if r and r not in later:
                continue
            xs = [h["x"] + h["w"] / 2 for _, h in heads[r]]
            if r == 0 and uppers:
                ex, ey = bc(uppers[-1], "bottom")
                lines_out.append({"pts": [(ex, ey), (ex, bus_y)], "color": trunk, "dash": True, "dot": (ex, ey)})
                xs.append(ex)
            if (r == 0 and later) or r:
                xs.append(xc)
            if xs:
                lines_out.append({"pts": [(min(xs), row_buses[r]), (max(xs), row_buses[r])], "color": trunk, "dash": True})
                hhandle(f"wire:obus:{r}", min(xs), max(xs), row_buses[r], f"{r + 1}줄 집계 선: 위아래로 끌어 높이를 바꿉니다")
        if later:
            lines_out.append({"pts": [(xc, bus_y), (xc, row_buses[later[-1]])], "color": trunk, "dash": True})
            vhandle("wire:trunk", xc, bus_y, row_buses[later[-1]], "다음 줄로 내려가는 집계 선: 좌우로 끌어 옮깁니다")
        if col.get("upper_link") and ex is not None:   # 공정별 공간이면 틀 위(상위 시스템과 틀 사이), 아니면 집계 선 위
            # 공정명 띠가 있으면 띠 위(상위 시스템과 띠 사이)에 둔다(2026-11-27 사용자 요청: 침지 공정명과 표기가 겹쳤다)
            ly = bus_y - FRAME_OVER - BAND_H - 2 if titled(rows[0]) else bus_y - (FRAME_OVER + 6 if by_process else 0)
            labels.append({"id": "link:upper", "x": ex + 18, "y": ly, "text": col["upper_link"],
                           "color": NET, "boxed": True, "align": "left"})
        for r in range(len(rows)):
            for g, h in heads[r]:
                hx, hy = bc(h, "top")
                hy0 = hy - WRAP_PAD if h.get("wrapped") else hy     # 묶음 상자가 있으면 그 위쪽에 닿는다
                lines_out.append({"pts": _orth((hx, row_buses[r]), (hx, hy0)), "color": kc(g["kind"]), "dash": True,
                                  "dot": (hx, row_buses[r])})
                # 무선은 글자로 적지 않는다(2026-11-24 사용자 요청). 연결 방식은 데이터 수집 구성에 남는다
        for g in chains:
            gid = g["id"]
            prev = get.get(f"group:{gid}/collector")
            if prev is None:                             # 빈 그룹: 집계 장치에서 내려가는 선이 없다
                continue
            plc = get.get(f"group:{gid}/plc")
            if plc is not None:                          # 집계 장치 → PLC: 가는 점선, 가운데에 짧은 가지와 통신 방식(양식 "├ RS485")
                a, b = bc(prev, "bottom"), bc(plc, "top")
                lines_out.append({"pts": _orth(a, b), "color": INK, "dash": True, "w": LINK_W})
                if g.get("port"):
                    my = (a[1] + b[1]) / 2
                    lines_out.append({"pts": [(a[0], my), (a[0] + 22, my)], "color": INK, "dash": False, "w": LINK_W})
                    labels.append({"x": a[0] + 30, "y": my - 15, "text": g["port"], "color": SUB})
                # 집계 장치와 PLC(아래 통신 표기까지)를 감싸는 묶음 상자: 신규·기존 색 점선(Figma HW구성도_양식)
                tail = 44 if g.get("port_down") else WRAP_PAD
                wx0, wx1 = min(prev["x"], plc["x"]) - WRAP_PAD, max(prev["x"] + prev["w"], plc["x"] + plc["w"]) + WRAP_PAD
                wraps.append({"id": f"group:{gid}/unit", "x": wx0, "y": prev["y"] - WRAP_PAD, "w": wx1 - wx0,
                              "h": plc["y"] + plc["h"] + tail - prev["y"] + WRAP_PAD, "color": g["kind"]})
                prev = plc
            tgs = [get[k] for k in get if k.startswith(f"group:{gid}/target:")]
            for j, t in enumerate(tgs):
                a, b = bc(prev, "bottom"), bc(t, "top")
                lines_out.append({"pts": _orth(a, b), "color": INK, "dash": True, "w": LINK_W})
                if j == 0 and plc is not None and g.get("port_down"):          # PLC 바로 아래(묶음 상자 안): 가지와 통신 방식
                    lines_out.append({"pts": [(a[0], a[1] + 22), (a[0] + 22, a[1] + 22)], "color": INK, "dash": False, "w": LINK_W})
                    labels.append({"x": a[0] + 30, "y": a[1] + 7, "text": g["port_down"], "color": SUB})
    # 공정 순서 선(2026-12-02 사용자 요청, Figma 주식회사담꽃_V3.1 2.1): 공정별 그림에서 기준정보 공정 목록 순서대로 이웃한 공정을 화살표로
    # 잇는다(process_flow). 같은 줄은 공정명 띠 사이(띠가 없으면 틀 위쪽 띠 자리), 줄이 바뀌면 앞 공정 틀 아래에서 내려와 다음 공정 띠 바로
    # 위에서 꺾어 들어간다. 꺾이는 높이는 wire:flow:<뒤 공정> 으로 위아래로 옮긴다
    if by_process and col.get("process_flow"):
        order = {p: i for i, p in enumerate(prj.processes)}
        pfs = sorted((b for b in boxes if b["kind"] == "frame" and b["id"].startswith("pframe:") and b.get("process")),
                     key=lambda b: order.get(b["process"], len(order)))
        head_of = {b["frame"]: b for b in boxes if b["kind"] == "phead"}

        def band(b: dict) -> dict:
            return head_of.get(b["id"]) or {"x": b["x"] + b["w"] * 0.07, "y": b["y"] + 8, "w": b["w"] * 0.86, "h": 40}
        for a, b in zip(pfs, pfs[1:]):
            ra, rb = band(a), band(b)
            if abs(a["y"] - b["y"]) < a["h"] / 2 and ra["x"] + ra["w"] + 20 < rb["x"]:
                y = rb["y"] + rb["h"] / 2
                pts = [(ra["x"] + ra["w"] + 8, y), (rb["x"] - 8, y)]
            else:
                # 다음 공정 띠의 왼쪽 1/4 로 들어간다(가운데는 집계 선이 내려오는 자리라 겹친다)
                ax, ay, bx = a["x"] + a["w"] / 2, a["y"] + a["h"], rb["x"] + rb["w"] / 4
                gy = max(ay + 30, rb["y"] - 46) + woff(f"wire:flow:{b['process']}", "y")
                pts = [(ax, ay), (ax, gy), (bx, gy), (bx, rb["y"] - 4)]
                hhandle(f"wire:flow:{b['process']}", min(ax, bx), max(ax, bx), gy, "공정 순서 선: 위아래로 끌어 높이를 바꿉니다")
            lines_out.append({"pts": pts, "color": FLOW, "dash": False, "arrow": "end"})
    # 공정 안 요소 잇기(2026-12-02 사용자 결정, docs/hw_inner_links.md): 사람이 고른 두 상자를 가는 점선으로 잇는다(화살촉은 고르면).
    # 상자마다 열쇠(key)를 두어 화면이 고른 상자를 열쇠로 보낸다. 이 그림에 없는 요소의 선은 긋지 않는다
    by_key: dict = {}
    for b in boxes:
        k_ = link_key(b)
        if k_:
            b["key"] = k_
            by_key.setdefault(k_, b)
    # 좌표 방식이면 선도 상자와 함께 앞뒤를 판정한다(2026-12-03 사용자 요청, draw_stack): 선의 z 는 정한 값(pins["line_z"], 열쇠 "<처음>><끝>"),
    # 없으면 두 끝 상자 중 큰 z
    line_z = (pins or {}).get("line_z") or {}
    # 같은 두 요소를 잇는 선이 둘이면 나란히 긋는다(2026-12-07 사용자 지시). 첫째 선의 길을 좌우로 나눠 쓰고, 방향이 반대인 선은 뒤집는다
    pair_of: dict = {}
    for n, il in enumerate(col.get("inner_links") or []):
        if il.get("fig", "process") == fig_now and il["from"] in by_key and il["to"] in by_key:
            pair_of.setdefault(frozenset((il["from"], il["to"])), []).append(n)
    side_path: dict = {}
    for n, il in enumerate(col.get("inner_links") or []):
        a_, b_ = by_key.get(il["from"]), by_key.get(il["to"])
        if il.get("fig", "process") == fig_now and a_ is not None and b_ is not None:
            seen = {x["id"]: r for x in (a_, b_) if (r := pic_seen(prj, col, x))}
            pts_ = link_path(a_, b_, seen)
            twins = pair_of[frozenset((il["from"], il["to"]))]
            if len(twins) > 1:
                if twins[0] == n:                       # 닿는 변의 길이를 넘지 않게 간격을 줄인다(좁은 이미지에 닿는 선)
                    ends = [(seen.get(x["id"]) or (x["x"], x["y"], x["x"] + x["w"], x["y"] + x["h"])) for x in (a_, b_)]
                    vert = abs(pts_[1][1] - pts_[0][1]) >= abs(pts_[1][0] - pts_[0][0])
                    room = min((r[2] - r[0]) if vert else (r[3] - r[1]) for r in ends)
                    one, two = pair_paths(pts_, min(PAIR_GAP, room / 4))
                    side_path[n] = one
                    for m_ in twins[1:]:
                        same = (col["inner_links"][m_]["from"], col["inner_links"][m_]["to"]) == (il["from"], il["to"])
                        side_path[m_] = two if same else two[::-1]
                pts_ = side_path.get(n, pts_)
            ln_ = {"pts": pts_, "color": INK, "dash": True, "w": LINK_W,
                   "arrow": ("both" if il["arrow"] == "both" else "end") if il.get("arrow") else None, "ilink": n,
                   **line_look(il, False, trunk_hex)}
            if fixed:
                ln_["z"] = line_z.get(f"{il['from']}>{il['to']}", max(a_.get("z", 0), b_.get("z", 0)))
                ln_["ends"] = [a_["id"], b_["id"]]
            lines_out.append(ln_)
    # 입력 장치·사무실 기기: TCP-IP 선(줄마다 입력 장치 위를 지나 오른쪽 사무실 선에 잇는다)
    inputs = [b for b in boxes if b["kind"] == "input"]
    loose_in = [b for b in inputs if b.get("row") is None]
    offs = [b for b in boxes if b["kind"] == "office"]
    bus_x = (W - M - ow - 60 + woff("wire:net", "x")) if net else None   # 연결 기기를 모두 틀에 붙여도 TCP-IP 세로선은 남겨 상위 시스템에 잇는다
    right = [bus_x] if bus_x is not None else []
    lx = fx0 - 25                                       # 열에 속하지 않는 입력 장치는 왼쪽 여백으로 돌아 잇는다
    tcp_ys = []
    # 줄마다(틀 안 입력 장치 줄, 그 아래 "틀 아래" 기기 줄 (줄, "b")) 따로 TCP-IP 선을 긋는다(2026-11-30 틀 아래 두기)
    rkey = lambda k: (k, 0) if isinstance(k, int) else (k[0], 1)   # noqa: E731
    keys = sorted({b["row"] for b in inputs if b.get("row") is not None}, key=rkey)
    row_in = [[b for b in inputs if b.get("row") == k] for k in keys]
    last = len(keys) - 1 if keys else None
    for r, rin in enumerate(row_in):
        if not rin:
            continue
        tops = [bc(b, "top") for b in rin]
        ty = min(t[1] for t in tops) - 50 * s + woff(f"wire:tcp:{r}", "y")
        # 틀에 붙인 연결 기기·사람 입력 그룹은 선이 상자 테두리가 아니라 사진에 닿는다(2026-12-01 사용자 요청: 상자를 늘이면 선이
        # 빈 테두리에서 끝났다. 사진을 상자 안에서 옮기면 선도 따라간다). 선 높이(ty)는 상자 위 기준 그대로
        pics = {b["id"]: pic_of(b) for b in rin}
        tops = [((pics[b["id"]][0] + pics[b["id"]][2]) / 2, t[1]) if pics[b["id"]] else t for b, t in zip(rin, tops)]
        left = [lx] if loose_in and r == last else []
        # 대상 설비에 붙인 입력 장치 아래 줄로 내려간 입력 장치(lowered)는 위의 붙인 장치를 가로지르지 않게 왼쪽 옆으로 내려가 잇는다(2026-11-30)
        side = {b["id"]: b["x"] - 8 for b in rin if b.get("lowered")}
        # 같은 줄의 다른 기기 아래에 쌓인 기기(넓은 POP 오른쪽에 위아래로 둔 프린터·스캐너)도 위 기기를 뚫지 않게 옆으로 내려가 잇는다
        # (2026-12-03 사용자 점검: 아래 기기의 선이 위 기기 뒤로 가려 연결점이 보이지 않았다)
        for b, t in zip(rin, tops):
            if b["id"] not in side and ty < b["y"] and any(
                    o is not b and o["x"] <= t[0] <= o["x"] + o["w"] and ty < o["y"] + o["h"] and o["y"] + o["h"] <= b["y"] for o in rin):
                side[b["id"]] = b["x"] - 8
        # 틀에 붙인 연결 기기의 선이 붙는 쪽(office_side, 2026-11-30 사용자 요청). 위(기본)는 지금처럼 위 가운데로 내려온다
        wire = {}
        for b in rin:
            om = re.fullmatch(r"office:(\d+)", b["id"])
            sd = oside.get(office[int(om.group(1))]) if om and int(om.group(1)) < len(office) else None
            if sd in ("left", "right", "bottom"):
                x0_, y0_, x1_, y1_ = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
                pic = (b.get("parts") or {}).get("pic")
                cy_ = (pic[1] + pic[3]) / 2 if pic else (y0_ + y1_) / 2
                ex0, ex1, ey1 = (pic[0], pic[2], pic[3]) if pics.get(b["id"]) else (x0_, x1_, y1_)   # 선이 닿는 곳(사진 또는 상자)
                # 꺾인 마디도 옮긴다(2026-11-30 사용자 요청: 줄의 TCP-IP 선은 옮겨지는데 기기 쪽 마디는 옮길 수 없었다). wire:<상자>:v 세로 마디(좌우),
                # wire:<상자>:h 가로 마디(위아래)
                hk = f"wire:{b['id']}"
                # 이웃 기기와 틈이 좁으면 세로 마디를 틈 가운데로(2026-11-30 검토: 30 밖에 두면 옆 기기를 세로로 지나갔다)
                nb_ = [o for o in rin if o is not b and not (o["y"] > y1_ or o["y"] + o["h"] < y0_)]
                gaps = [o["x"] - x1_ for o in nb_ if o["x"] >= x1_ - 0.5] if sd == "right" else                     [x0_ - (o["x"] + o["w"]) for o in nb_ if o["x"] + o["w"] <= x0_ + 0.5]
                g_ = min([30.0] + [max(2.0, gp / 2) for gp in gaps])
                ax = (x1_ + g_ if sd == "right" else x0_ - g_) + woff(hk + ":v", "x")
                by = y1_ + 30 + woff(hk + ":h", "y")
                wire[b["id"]] = ([(ax, ty), (ax, cy_), (ex1 if sd == "right" else ex0, cy_)] if sd != "bottom"
                                 else [(ax, ty), (ax, by), ((ex0 + ex1) / 2, by), ((ex0 + ex1) / 2, ey1)])
                vy = [p[1] for p in wire[b["id"]][:2]]
                vhandle(hk + ":v", ax, min(vy), max(vy), "기기 선: 좌우로 끌어 옮깁니다")
                if sd == "bottom":
                    hhandle(hk + ":h", min(ax, (x0_ + x1_) / 2), max(ax, (x0_ + x1_) / 2), by, "기기 선: 위아래로 끌어 옮깁니다")
        xs = [wire[b["id"]][0][0] if b["id"] in wire else side.get(b["id"], t[0]) for b, t in zip(rin, tops)] + left + right
        lines_out.append({"pts": [(min(xs), ty), (max(xs), ty)], "color": NET, "dash": True})
        hhandle(f"wire:tcp:{r}", min(xs), max(xs), ty, "TCP-IP 선: 위아래로 끌어 높이를 바꿉니다")
        for b, t in zip(rin, tops):
            if b["id"] in wire:
                lines_out.append({"pts": wire[b["id"]], "color": NET, "dash": True, "dot": wire[b["id"]][0]})
            elif b["id"] in side:
                sx, my = side[b["id"]], b["y"] + min(60.0, b["h"] / 2)
                lines_out.append({"pts": [(sx, ty), (sx, my), (b["x"], my)], "color": NET, "dash": True, "dot": (sx, ty)})
            else:
                # 줄의 TCP-IP 선을 기기 아래로 옮겼으면 기기 아래 가운데에 잇는다(2026-11-30: 위 가운데로 가며 기기를 아래에서 위로 뚫었다)
                end = (t[0], b["y"] + b["h"]) if ty >= b["y"] + b["h"] else t
                pc = pics[b["id"]]
                if pc:                                  # 사진에 닿는다(위에서 오면 사진 위, 아래에서 오면 사진 아래)
                    end = (t[0], pc[3]) if ty >= b["y"] + b["h"] else (t[0], pc[1])
                lines_out.append({"pts": _orth((t[0], ty), end), "color": NET, "dash": True, "dot": (t[0], ty)})
        tcp_ys.append(ty)
    if loose_in and tcp_ys:
        for b in loose_in:
            cy = b["y"] + min(b["h"] / 2, 120)
            lines_out.append({"pts": [(lx, tcp_ys[-1]), (lx, cy), (b["x"], cy)], "color": NET, "dash": True, "dot": (b["x"], cy)})
    elif loose_in:
        tops = [bc(b, "top") for b in loose_in]
        ty = min(t[1] for t in tops) - 50 * s
        xs = [t[0] for t in tops] + [lx] + right
        lines_out.append({"pts": [(min(xs), ty), (max(xs), ty)], "color": NET, "dash": True})
        for t in tops:
            lines_out.append({"pts": _orth((t[0], ty), t), "color": NET, "dash": True, "dot": (t[0], ty)})
        tcp_ys.append(ty)
    # 구역의 기기(2026-11-30): 구역 위로 TCP-IP 선을 그어 오른쪽 세로선에 잇고 기기 위 가운데로 내려간다(Figma 담꽃 V3.1 2.1 의 태블릿 PC)
    if bus_x is not None:
        for zb in [b for b in boxes if b["kind"] == "zone"]:
            devs = [d_ for d_ in boxes if d_["kind"] == "zdev" and d_.get("frame") == zb["id"]]
            if not devs:
                continue
            key = f"wire:{zb['id']}"
            ty = zb["y"] - 34 + woff(key, "y")
            xs = [d_["x"] + d_["w"] / 2 for d_ in devs] + [bus_x]
            lines_out.append({"pts": [(min(xs), ty), (max(xs), ty)], "color": NET, "dash": True})
            hhandle(key, min(xs), max(xs), ty, "구역 TCP-IP 선: 위아래로 끌어 옮깁니다")
            for d_ in devs:
                cx_ = d_["x"] + d_["w"] / 2
                end = (cx_, d_["y"] + d_["h"]) if ty >= d_["y"] + d_["h"] else (cx_, d_["y"])
                lines_out.append({"pts": [(cx_, ty), end], "color": NET, "dash": True, "dot": (cx_, ty)})
            tcp_ys.append(ty)

    def office_wire(b: dict, side: str | None) -> tuple[list, float]:
        """오른쪽 열 연결 기기의 선: TCP-IP 세로선에서 기기의 고른 쪽(side) 가운데까지, 세로선에 닿는 높이. 고르지 않으면 세로선을 향한 쪽
        (2026-11-30 사용자 요청: 세로선 왼쪽으로 옮긴 기기는 선이 기기를 뚫고 반대쪽 끝까지 갔다. 위·아래·왼쪽·오른쪽을 고른다)"""
        x0, y0, x1, y1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
        cx, cy, g = (x0 + x1) / 2, (y0 + y1) / 2, 30
        if side not in OFFICE_SIDES:
            side = "left" if cx >= bus_x else "right"
        hk = f"wire:{b['id']}"                         # 꺾인 마디 옮기기(2026-11-30): :h 가로 마디(위아래), :v 세로 마디(좌우)
        hy = (y1 + g if side == "bottom" else y0 - g) + woff(hk + ":h", "y")
        vx = (x1 + g if side == "right" else x0 - g) + woff(hk + ":v", "x")
        if side == "left":
            pts = [(bus_x, cy), (x0, cy)] if bus_x <= x0 else [(bus_x, hy), (vx, hy), (vx, cy), (x0, cy)]
        elif side == "right":
            pts = [(bus_x, cy), (x1, cy)] if bus_x >= x1 else [(bus_x, hy), (vx, hy), (vx, cy), (x1, cy)]
        elif side == "top":
            pts = [(bus_x, hy), (cx, hy), (cx, y0)]
        else:
            pts = [(bus_x, hy), (cx, hy), (cx, y1)]
        pts = [p for k, p in enumerate(pts) if k == 0 or p != pts[k - 1]]
        if len(pts) >= 3:
            hhandle(hk + ":h", min(pts[0][0], pts[1][0]), max(pts[0][0], pts[1][0]), hy, "기기 선: 위아래로 끌어 옮깁니다")
        if len(pts) == 4:
            vhandle(hk + ":v", vx, min(hy, cy), max(hy, cy), "기기 선: 좌우로 끌어 옮깁니다")
        return pts, pts[0][1]

    if offs or (net and tcp_ys):
        src = link_box
        ly = (src["y"] + src["h"] / 2) if src else (offs[0]["y"] if offs else tcp_ys[0])
        if src is not None:
            lines_out.append({"pts": [(src["x"] + src["w"], ly), (bus_x, ly)], "color": NET, "dash": True})
            if col.get("office_link"):
                labels.append({"id": "link:office", "x": (src["x"] + src["w"] + bus_x) / 2, "y": ly, "text": col["office_link"],
                               "color": NET, "boxed": True})
        wires = [office_wire(b, oside.get(b.get("okey"))) for b in offs]
        ends = [ly] + [jy for _, jy in wires] + tcp_ys
        lines_out.append({"pts": [(bus_x, min(ends)), (bus_x, max(ends))], "color": NET, "dash": True})
        vhandle("wire:net", bus_x, min(ends), max(ends), "TCP-IP 세로선: 좌우로 끌어 옮깁니다")
        for pts, _ in wires:
            lines_out.append({"pts": pts, "color": NET, "dash": True, "dot": pts[0]})
    # 통신 표기 띠(집계 선·사무실 선)도 끌어 옮긴다(식별자 link:upper, link:office, 2026-11-24 사용자 요청). 선은 그대로 둔다
    for lb in labels:
        o = offsets.get(lb.get("id")) if lb.get("id") else None
        if o:
            lb["x"] += o["dx"]
            lb["y"] += o["dy"]
    known |= {lb["id"] for lb in labels if lb.get("id")}
    unused = [k for k in offsets if k not in known]
    # 그룹에 넣은 대상 설비의 수량(그룹의 counts, 기본 1대, 2026-11-26 사용자 요청: 넣으면 기준정보 전체 수량이 붙었다).
    # 집계 장치·입력 장치·사무실 기기는 지금처럼 상자 하나로 나오면 기준정보 수량을 붙인다(2026-11-24 사용자 요청, qty_mark)
    gmap = {g["id"]: g for g in col.get("groups", [])}
    for b in boxes:
        g = gmap.get(b.get("group"))
        if g is None or not b.get("ref"):
            continue
        # 집계 장치·사람 입력 그룹의 상자(c)와 입력 장치(i)도 상자마다 적은 대수(기본 1대, 표기 없음). 2026-12-03 사용자 결정: 상자 하나로만
        # 나올 때 기준정보 전체 수량을 붙이던 규칙은 그룹을 더하면 숫자가 사라져 오락가락했다(docs/group_form_plan.md 4장 결정 1)
        c_box = b["kind"] == "collector" or b["id"].startswith("manual:")
        role = "t" if b["kind"] == "target" else "c" if c_box else "i" if re.fullmatch(r"group:[^/]+/input:\d+", b["id"]) else None
        if role:
            b["count"] = item_count(g, role, b["ref"])
    known |= {hd["id"] for hd in handles}
    unused = [k for k in offsets if k not in known]
    for fb in boxes:                                   # 틀의 둥근 모서리가 안에 든 상자·묶음 상자를 자르지 않게(corner_radius)
        if fb["kind"] == "frame":
            within = lambda x, y, w, h_: fb["x"] <= x + w / 2 <= fb["x"] + fb["w"] and fb["y"] <= y + h_ / 2 <= fb["y"] + fb["h"]   # noqa: E731
            rects = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in boxes
                     if fb["id"] in (b.get("frame"), parent_of.get(b.get("frame"))) and b["kind"] not in ("phead", "slot", "frame")
                     and not b.get("outside") and within(b["x"], b["y"], b["w"], b["h"])]
            rects += [(w_["x"], w_["y"], w_["x"] + w_["w"], w_["y"] + w_["h"]) for w_ in wraps if within(w_["x"], w_["y"], w_["w"], w_["h"])]
            fb["r"] = math.floor(corner_radius(fb, rects) * 10) / 10     # 내려서 자른다(올리면 꼭짓점이 원호 밖으로 조금 나간다)
    lg_ = next((b for b in boxes if b["id"] == "legend"), None)   # 그림 맞춤이 민 거리(메모 자리를 그림 맞춤 전 좌표로 되돌릴 때 쓴다)
    lg0 = (lg_["x"], lg_["y"]) if lg_ else (0.0, 0.0)
    width, h = _fit_bounds(boxes, lines_out, labels, wraps, probe, M, W, handles)
    shift = [round(lg_["x"] - lg0[0], 1), round(lg_["y"] - lg0[1], 1)] if lg_ else [0.0, 0.0]
    return {"w": width, "h": h, "shift": shift, "boxes": boxes, "lines": lines_out, "labels": labels, "wraps": wraps, "unused": unused,
            "handles": handles, **({"wires": offsets} if fixed else {})}   # wires: 좌표 방식의 선 손잡이·표기 옮긴 거리(화면이 쓴다)


def _fit_bounds(boxes: list, lines: list, labels: list, wraps: list, probe, margin: float, base_w: float = W,
                handles: list | None = None) -> tuple[float, float]:
    """그림 영역(너비, 높이)을 정한다. 옮긴 상자·개별 요소·선·표기가 기본 영역(너비 W, 왼쪽·위 0) 밖으로 나가면 그 너머까지
    넓힌다(2026-11-24 사용자 요청: 왼쪽 밖으로 나간 선이 그림에서 잘려 보이지 않았다). 왼쪽·위로 나가면 모든 좌표를 그만큼 밀어
    그림 안에 넣는다. 나가지 않았으면 지금까지와 같다(너비 W, 높이는 맨 아래 상자 + 여백)."""
    from diagrams import FONT_B, _font
    rects = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in boxes]
    rects += [tuple(r) for b in boxes for r in (b.get("parts") or {}).values()]
    rects += [(wb["x"], wb["y"], wb["x"] + wb["w"], wb["y"] + wb["h"]) for wb in wraps]
    for ln in lines:
        xs, ys = [p[0] for p in ln["pts"]], [p[1] for p in ln["pts"]]
        rects.append((min(xs) - 10, min(ys) - 10, max(xs) + 10, max(ys) + 10))
    for lb in labels:
        if lb.get("boxed"):
            rects.append(tuple(link_pill(lb, probe.textlength(lb["text"], font=_font(FONT_B, 28)))))
        else:
            rects.append((lb["x"], lb["y"], lb["x"] + probe.textlength(lb["text"], font=_font(FONT_B, 24)), lb["y"] + 30))
    pad = 20
    x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
    dx = pad - x0 if x0 < 0 else 0
    dy = pad - y0 if y0 < 0 else 0
    if dx or dy:
        for b in boxes:
            b["x"] += dx
            b["y"] += dy
            if b.get("parts"):
                b["parts"] = {k: [r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy] for k, r in b["parts"].items()}
        for wb in list(wraps) + list(handles or []):    # 선 손잡이도 함께 민다
            wb["x"] += dx
            wb["y"] += dy
        for ln in lines:
            ln["pts"] = [(p[0] + dx, p[1] + dy) for p in ln["pts"]]
            if ln.get("dot"):
                ln["dot"] = (ln["dot"][0] + dx, ln["dot"][1] + dy)
        for lb in labels:
            lb["x"] += dx
            lb["y"] += dy
    right = max(r[2] for r in rects) + dx
    width = max(base_w, right + pad) if right > base_w else base_w
    bottom = max([b["y"] + b["h"] for b in boxes] + [r[3] + dy for r in rects if r[3] + dy > 0] + [margin])
    box_bottom = max([b["y"] + b["h"] for b in boxes] + [lb["y"] for lb in labels] + [margin])
    h = box_bottom + margin if bottom <= box_bottom + margin else bottom + pad
    return width, h


def arrow_head(pts: list, end: str, size: float = 26.0) -> list[tuple]:
    """선의 한쪽 끝(start: 첫 점, end: 끝 점)에 그릴 화살촉 삼각형의 세 점. 끝점이 뾰족한 쪽이다."""
    (tx, ty), (fx, fy) = (pts[0], pts[1]) if end == "start" else (pts[-1], pts[-2])
    n = math.hypot(tx - fx, ty - fy) or 1.0
    ux, uy = (tx - fx) / n, (ty - fy) / n
    bx, by = tx - ux * size, ty - uy * size
    return [(tx, ty), (bx - uy * size * 0.5, by + ux * size * 0.5), (bx + uy * size * 0.5, by - ux * size * 0.5)]


def draw_hw(prj: Project, col: dict, geo: dict, color: str | None = None) -> Image.Image:
    """layout_hw 의 좌표로 그린다(흰 바탕 RGB, 너비 W). 바깥 테두리는 두르지 않는다(양식 원본에 없다)."""
    im = Image.new("RGBA", (int(geo.get("w", W)), int(geo["h"])), (255, 255, 255, 255))   # 요소가 밖으로 나가면 W 보다 넓다(_fit_bounds)
    paint(im, prj, col, geo, color)
    return im.convert("RGB")


def paint(im: Image.Image, prj: Project, col: dict, geo: dict, color: str | None = None) -> None:
    """geo 의 상자·선·글자를 im(RGBA) 위에 그린다. HW 구성도와 데이터 집계 포인트(collect_diagram.py)가 함께 쓴다."""
    from diagrams import FONT_B, FONT_R, _center_text, _dashed_line, _dashed_rect, _font, _paste_fit, _polyline, _qty_suffix

    new_hex, old_hex = project_colors(prj, color)
    kc = lambda k: new_hex if k == "new" else old_hex          # noqa: E731
    d = ImageDraw.Draw(im)
    f_box, f_name, f_data, f_small = _font(FONT_B, 40), _font(FONT_B, 28), _font(FONT_R, 24), _font(FONT_B, 24)
    lw, dash = 4, 12
    # 틀과 머리 띠를 먼저, 선을 그 위에, 상자를 맨 위에 그린다. 같은 층 안에서는 앞뒤 순서(z_order)대로.
    # 좌표 방식의 지시선(앞뒤 값 z 가 있는 선)은 상자 층에서 상자와 함께 앞뒤 순서대로 그린다(draw_stack)
    for b in z_order(geo["boxes"]):
        box = [b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]]
        if b["kind"] == "frame" and b.get("inner"):            # 라인 틀 안의 그룹 틀은 그리지 않는다(화면에서 그룹째 옮기는 손잡이)
            continue
        if b["kind"] == "frame":                                # 공간 틀: 왼쪽 위·오른쪽 아래만 둥글고 그림자(양식 round2DiagRect)
            rad = b.get("r", frame_radius(b["w"], b["h"]))     # 안에 든 상자에 맞춘 반지름(layout_hw, corner_radius)
            corners = (True, False, True, False)
            d.rounded_rectangle([box[0] + 8, box[1] + 8, box[2] + 8, box[3] + 8], radius=rad, fill=SHADOW, corners=corners)
            d.rounded_rectangle(box, radius=rad, fill="#FFFFFF", outline=FRAME, width=lw, corners=corners)
        elif b["kind"] == "line":
            d.rectangle(box, fill=_tint(new_hex))
            _center_text(d, box, b["name"], f_box, INK)
    def draw_line(ln):
        _polyline(d, ln["pts"], ln["color"], ln.get("w", lw), ln["dash"], 9 if ln.get("w", lw) >= lw else 6)
        if ln.get("dot"):
            x, y = ln["dot"]
            d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=ln["color"])
        for end in (("start", "end") if ln.get("arrow") == "both" else (ln["arrow"],) if ln.get("arrow") else ()):   # 양쪽 화살촉(2026-12-07)
            d.polygon(arrow_head(ln["pts"], end), fill=ln["color"])
    for ln in geo["lines"]:
        if "z" not in ln:                                       # 앞뒤 값이 있는 선(좌표 방식의 지시선)은 상자와 함께 아래에서 그린다
            draw_line(ln)
    for wb in geo.get("wraps") or []:                           # 집계 장치·PLC 묶음 상자(속은 비워 선이 보이게)
        _dashed_rect(d, [wb["x"], wb["y"], wb["x"] + wb["w"], wb["y"] + wb["h"]], kc(wb["color"]), lw, dash)
    for what, b in draw_stack(geo["boxes"], geo["lines"]):     # 상자와 지시선을 함께 앞뒤 순서대로(2026-12-03 사용자 요청)
        if what == "line":
            draw_line(b)
            continue
        x0, y0, x1, y1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
        k = b["kind"]
        pt = b.get("parts") or part_boxes(b)                    # 사진·명칭·설명의 자리(개별 요소, 옮긴 거리 반영)

        def text_lines(rect, lines, font=f_data):
            ly = rect[1]
            for t in lines:
                _center_text(d, (rect[0], ly, rect[2], ly + 30), t, font, INK)
                ly += 30

        def name_block(rect, text):
            """대상 설비·입력 장치의 이름: 상자 너비를 넘으면 여러 줄로 적는다(한 줄이면 이전과 같은 자리)."""
            lines = name_lines(text, rect[2] - rect[0]) if "name_rows" in b else [text]
            top = rect[1] + ((rect[3] - rect[1]) - (40 + (len(lines) - 1) * NAME_LH)) / 2
            for i, t in enumerate(lines):
                _center_text(d, (rect[0], top + i * NAME_LH, rect[2], top + i * NAME_LH + 40), t, f_name, INK)
        if k == "legend":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF", outline=INK, width=3)      # 양식: 검은 실선 테두리
            x = x0 + 18
            if b.get("dir") == "vertical":                      # 세로 범례(2026-12-07): 항목을 위아래로 쌓는다
                for (mark, at), label, c in zip(legend_rows(b), LEGEND_ITEMS, (new_hex, old_hex)):
                    _dashed_rect(d, mark, c, 3, 7)
                    d.text(at, ": " + label, font=f_small, fill=INK)
                continue
            for label, c in zip(LEGEND_ITEMS, (new_hex, old_hex)):
                _dashed_rect(d, [x, y0 + 20, x + 50, y1 - 20], c, 3, 7)
                d.text((x + 60, y0 + 18), ": " + label, font=f_small, fill=INK)
                x += 60 + d.textlength(": " + label, font=f_small) + 30
        elif k == "upper":
            d.rounded_rectangle([x0, y0, x1, y1], radius=int(b["h"] * 0.45), fill="#FFFFFF", outline="#7F7F7F", width=lw)
            if b.get("pic") is not None:                        # 왼쪽 사진(로고), 오른쪽 이름
                _paste_fit(im, b["pic"], [x0 + 40, y0 + 10, x0 + 40 + UPPER_PIC_W, y1 - 10])
                _center_text(d, (x0 + 40 + UPPER_PIC_W, y0, x1 - 30, y1), b["name"], f_box, INK)
            else:
                _center_text(d, (x0, y0, x1, y1), b["name"], f_box, INK)
        elif k == "device":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            _center_text(d, pt["name"], b["name"], f_name, INK)
            _paste_fit(im, b["pic"], pt["pic"])
        elif k == "collector":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            if b.get("wrapped"):                                # 묶음 상자 안: 회색 점선(색은 묶음 상자가 나타낸다)
                _dashed_rect(d, [x0, y0, x1, y1], FRAME, 3, 8)
            else:
                _dashed_rect(d, [x0, y0, x1, y1], kc(b["color"]), lw, dash)
            _center_text(d, pt["name"], display_name(prj, b["ref"]) + qty_mark(prj, b, geo["boxes"]), f_name, INK)
            _paste_fit(im, _pic(prj, col, b["ref"]), pt["pic"])
            if "text" in pt:
                text_lines(pt["text"], b["lines"])
        elif k == "plc":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            pic = _pic(prj, col, "PLC")
            if pic is not None:
                d.text((pt["name"][0], pt["name"][1]), "PLC", font=f_name, fill=INK)
                _paste_fit(im, pic, pt["pic"])
            else:
                d.rectangle([x0, y0, x1, y1], fill="#F2F2F2", outline=FRAME, width=lw)
                _center_text(d, (x0, y0, x1, y1), "PLC", f_box, INK)
        elif k == "zone":                                       # 구역(2026-11-30): 장비 색 점선 테두리(속은 비워 들어오는 선이 보이게)
            _dashed_rect(d, [x0, y0, x1, y1], kc(b["color"]), lw, dash)
        elif k in ("ztext", "zlist"):                           # 구역의 글 상자(회색 점선)·데이터 목록(검은 점선), 글은 가운데
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            _dashed_rect(d, [x0, y0, x1, y1], "#8C8C8C" if k == "ztext" else INK, 2, 8)
            ty0 = y0 + (y1 - y0 - len(b["lines"]) * 30) / 2
            text_lines([x0 + 10, ty0, x1 - 10, ty0 + len(b["lines"]) * 30], b["lines"])
        elif k == "zdev":                                       # 구역의 기기: 연결 기기처럼 사진과 이름
            if b.get("pic") is not None:
                _paste_fit(im, b["pic"], pt["pic"])
                _center_text(d, pt["name"], b["name"], f_name, INK)
            else:
                _center_text(d, (x0, y0, x1, y1), b["name"], f_name, INK)
        elif k in ("target", "input", "office"):
            # 외곽선을 정한 연결 기기는 틀에 붙여도(input) 붙이지 않은 기기와 같이 그린다(2026-12-07, layout_hw 의 outline)
            office_like = k == "office" or (k == "input" and b.get("outline") and b.get("okey"))
            if not office_like:                                 # 사무실 기기는 상자 없이 사진과 이름(Figma HW구성도_양식)
                d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
                _dashed_rect(d, [x0, y0, x1, y1], kc(b["color"]), lw, dash)
            e = _any(prj, b["ref"])
            name = (e.name if e else b["ref"]) + qty_mark(prj, b, geo["boxes"])
            pic = _pic(prj, col, b["ref"])
            if k == "target":
                name_block(pt["name"], name)
                if pic is not None:
                    _paste_fit(im, pic, pt["pic"])
            elif office_like:
                st = (col.get("office_style") or {}).get(b.get("okey"))   # 상자 외곽선(2026-12-04 사용자 요청: 관제 모니터처럼 이미지 바깥에)
                if st and st["border"] != "none":
                    ec = st.get("edge") or kc(b["color"])
                    if st["border"] == "solid":
                        d.rectangle([x0, y0, x1, y1], outline=ec, width=lw)
                    else:
                        _dashed_rect(d, [x0, y0, x1, y1], ec, lw, dash)
                if pic is not None:
                    _paste_fit(im, pic, pt["pic"])
                    _center_text(d, pt["name"], name, f_name, INK)
                else:
                    _center_text(d, (x0, y0, x1, y1), name, f_name, INK)
            elif b.get("wide"):                                 # 넓은 입력 장치: 왼쪽 제목 칸, 가운데 사진·이름, 오른쪽 데이터 목록 칸(점선)
                w = x1 - x0
                if b.get("title"):
                    tb = [x0 + 16, y0 + 16, x0 + w * WIDE_SIDE, y1 - 16]
                    _dashed_rect(d, tb, "#8C8C8C", 2, 8)
                    _center_text(d, tb, b["title"], f_data, INK)
                if pic is not None:
                    _paste_fit(im, pic, pt["pic"])
                name_block(pt["name"], input_label(prj, {**b, "title": None}, geo["boxes"]))
                if "text" in pt:
                    _dashed_rect(d, [x1 - w * WIDE_TEXT, y0 + 16, x1 - 16, y1 - 16], INK, 2, 8)
                    text_lines(pt["text"], b["lines"])
            else:
                if pic is not None:
                    _paste_fit(im, pic, pt["pic"])
                name_block(pt["name"], input_label(prj, b, geo["boxes"]))
                if "text" in pt:
                    text_lines(pt["text"], b["lines"])
        elif k == "unote":                                      # 상위 시스템 옆 상자(초록 둥근 테두리, 첫 줄 굵게)·메모(노란 바탕)
            memo = b.get("style") == "memo"
            # 둥근 모서리(2026-12-02 사용자 지시): round 가 true 일 때만 둥글게, 정하지 않으면 각지게(같은 날 사용자 지시로 기본을 각지게)
            rnd = b.get("round") is True
            def rect_(fill=None, outline=None, width=0):
                if rnd:
                    d.rounded_rectangle([x0, y0, x1, y1], radius=NOTE_RADIUS, fill=fill, outline=outline, width=width)
                else:
                    d.rectangle([x0, y0, x1, y1], fill=fill, outline=outline, width=width)
            if "fill" in b or "border" in b:                    # 모양을 정한 메모(2026-12-01 사용자 요청): 배경색 유무, 외곽선 점선·실선
                fill_ = b.get("fill") or (NOTE_FILL if memo else "#FFFFFF")
                if fill_ != "none":
                    rect_(fill=fill_)
                edge = b.get("border") or ("none" if memo else "solid")
                ec = b.get("edge") or NOTE_EDGE                 # 외곽선 색(같은 날 사용자 요청)
                if edge == "solid":
                    rect_(outline=ec, width=3)
                elif edge == "dashed":
                    (_dashed_round_rect if rnd else _dashed_rect)(d, [x0, y0, x1, y1], ec, 3, 10)
            elif memo:
                rect_(fill=NOTE_FILL)
            else:
                rect_(fill="#FFFFFF", outline=NOTE_LINE, width=4)
            fb, fr_ = _font(FONT_B, 32), _font(FONT_R, 26)
            tot = sum(40 if (j == 0 and not memo) else 32 for j in range(len(b["lines"])))
            ly = y0 + max(14, (y1 - y0 - tot) / 2)             # 글은 가운데(크기를 늘린 메모, 2026-12-01)
            shaped = "fill" in b or "border" in b               # 모양을 정한 메모는 보통 글자(Figma 풀잎라인 '작업자'·데이터 목록)
            tx0, tx1 = x0 + 8, x1 - 8                           # 글을 가운데 맞출 가로 범위
            pr_ = note_pic_rects(b)                             # 이미지가 있으면 글 왼쪽에 두고 글은 그 오른쪽에(2026-12-07)
            if pr_:
                _paste_fit(im, b["pic"], pr_[0])
                tx0, tx1 = pr_[1]
            fsz = b.get("size")                                 # 글자 크기·색(2026-12-01 사용자 요청)
            if fsz:
                tot = (fsz + 6) * len(b["lines"])
                ly = y0 + max(14, (y1 - y0 - tot) / 2)
            for j, t in enumerate(b["lines"]):
                f, lh_ = (fb, 40) if (j == 0 and not memo) else (fr_ if (not memo or shaped) else _font(FONT_B, 26), 32)
                if fsz:
                    f, lh_ = _font(FONT_B if (memo and not shaped) else FONT_R, fsz), fsz + 6
                ink_ = b.get("ink") or (INK if (j == 0 or memo) else NOTE_SUB)
                segs = note_runs(t, [s for s in b.get("spans") or [] if s["l"] == j])   # 글 일부의 색·굵게(2026-12-02)
                if len(segs) > 1 or segs[0][1] or segs[0][2]:
                    _center_runs(d, (tx0, ly, tx1, ly + lh_), segs, f, ink_)
                else:
                    _center_text(d, (tx0, ly, tx1, ly + lh_), t, f, ink_)
                ly += lh_
        elif k == "phead":                                      # 공정명 띠: 틀 바로 위의 분홍 띠(양식, 선이 지나가도 글자가 보이게 상자 차례에 그린다)
            d.rectangle([x0, y0, x1, y1], fill=PROCESS_FILL)
            _center_text(d, (x0, y0, x1, y1), b["name"], _font(FONT_B, 46), INK)
        elif k == "note":                                       # 데이터 집계 포인트: 도면에 놓지 않은 수집 그룹
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            _dashed_rect(d, [x0, y0, x1, y1], kc(b["color"]), lw, dash)
            ly = y0 + (y1 - y0 - len(b["lines"]) * 30) / 2
            for t in b["lines"]:
                _center_text(d, (x0 + 8, ly, x1 - 8, ly + 30), t, f_data, INK)
                ly += 30
    f_link = _font(FONT_B, 28)
    for lb in geo["labels"]:
        tw = d.textlength(lb["text"], font=f_small)
        if lb.get("boxed"):                                     # 통신 표기: 선 바로 위의 둥근 띠(2026-11-24 사용자 첨부 예시)
            bx = link_pill(lb, d.textlength(lb["text"], font=f_link))
            d.rounded_rectangle(bx, radius=(bx[3] - bx[1]) / 2, fill=link_fill(lb["text"]))
            _center_text(d, bx, lb["text"], f_link, INK)
        else:
            d.text((lb["x"], lb["y"]), lb["text"], font=f_small, fill=lb["color"])


def item_count(g: dict, role: str, ref: str) -> int:
    """그룹에 넣은 상자의 수량(role "t" 대상 설비, "c" 집계 장치·사람 입력 상자, "i" 입력 장치). 정하지 않았으면 1대(collection 의 counts)."""
    return int((g.get("counts") or {}).get(f"{role}:{ref}", 1))


def count_mark(n: int, kind: str | None) -> str:
    """그룹에 넣은 대상 설비 n대의 표기(" 4" 신규, " (4)" 기존, 1대 이하는 없음). diagrams.qty_text 와 같은 형식이다."""
    from diagrams import qty_text
    t = qty_text(n, 0) if kind == "new" else qty_text(0, n)
    return " " + t if t else ""


def qty_mark(prj: Project, b: dict, boxes: list[dict]) -> str:
    """상자 이름 뒤의 수량(" 4" 신규, " (4)" 기존, 2026-11-30 표기). 상자마다 적은 대수(count, 기본 1대는 표기 없음)만 붙인다:
    대상 설비(2026-11-26), 연결 기기(2026-12-01), 집계 장치·입력 장치(2026-12-03 사용자 결정). 전에는 집계 장치·입력 장치가 그림에 상자
    하나로만 나올 때 기준정보 전체 수량을 붙였으나, 그룹을 더하면 숫자가 사라져 오락가락했다. 수량을 적을 수 없는 상자는 붙이지 않는다."""
    if "count" in b:                                   # 그 상자의 구분(신규·기존)으로 적는다(신규 4, 기존 (4))
        return count_mark(b["count"], b.get("color"))
    return ""


LINK_FILLS = (("OPC", "#F4B6C2"), ("TCP", "#9DC3E6"))     # 통신 표기 띠의 색(분홍·하늘색, 사용자 첨부 예시). 그 밖의 표기는 옅은 보라
LINK_FILL_OTHER = "#D9D2E9"


def link_fill(text: str) -> str:
    key = text.upper().replace(" ", "")
    return next((c for k, c in LINK_FILLS if k in key), LINK_FILL_OTHER)


def link_pill(lb: dict, text_w: float) -> list[float]:
    """통신 표기 띠의 자리 [x0, y0, x1, y1]. (x, y)는 선 위의 점이고 띠는 그 바로 위에 놓인다(선을 가리지 않는다).
    align 이 left 면 x 에서 오른쪽으로, 아니면 x 를 가운데로 둔다. 그림(paint)과 PPT 가 같은 자리를 쓴다."""
    w, h = text_w + 40, 44
    x0 = lb["x"] if lb.get("align") == "left" else lb["x"] - w / 2
    return [x0, lb["y"] - 8 - h, x0 + w, lb["y"] - 8]


def render(prj: Project, col: dict, color: str | None = None, width: int = W, stretch: float = 1.0,
           offsets: dict | None = None, slots: bool = False, mode: str | None = None, layout_w: float | None = None) -> Image.Image:
    """HW 구성도 그림. offsets 가 없으면 업체 폴더(prj.base_dir)의 hw_layout.json 을 쓴다. width 로 크기를 바꾼다.
    slots: 작업판 "구성" 모드의 그림(빈 자리만큼 비워 둔다. 자리 표시는 화면이 겹쳐 그린다).
    mode: group(그룹별 그림) | process(공정별 그림). 없으면 사업계획서에 넣는 그림(columns)."""
    mode = figure_mode(col, mode)
    pins = active_pins(prj.base_dir, mode) if offsets is None and not slots else None   # 좌표 방식('수정2')을 쓰는 그림은 그 좌표 그대로
    if offsets is None:
        offsets = load_offsets(prj.base_dir, mode)     # 그 그림의 위치 조정(그림마다 따로)
    geo = layout_hw(prj, col, 1.0, None, False, mode, pins=pins) if pins is not None else \
        layout_hw(prj, col, stretch, offsets, slots, mode, layout_w)   # layout_w: 그림 너비(문서 칸 맞춤)
    im = draw_hw(prj, col, geo, color)
    if width != W:                                   # 요소의 크기 비율(width / W)을 지킨다. 넓어진 그림은 그만큼 넓게 나온다
        im = im.resize((max(1, round(im.width * width / W)), max(1, round(im.height * width / W))), Image.LANCZOS)
    return im


def box_sig(b: dict) -> str:
    """상자 내용의 요약값(자리는 빼고 크기·이름·데이터 등 그리는 값). 데이터 수집 구성 창이 저장 전 미리 보기에서 바뀌는 상자를
    찾을 때 쓴다(2026-11-26 사용자 요청: 바뀌는 부분 강조). 다른 상자 때문에 자리만 밀린 상자는 같은 값이다."""
    import hashlib
    keep = {k: v for k, v in b.items() if k not in ("x", "y", "parts", "frame")}
    keep["w"], keep["h"] = round(b["w"]), round(b["h"])
    return hashlib.md5(json.dumps(keep, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:10]


def inner_visible(fb: dict, geo: dict) -> list[float] | None:
    """그리지 않는 안쪽 그룹 틀(inner)의 보이는 범위 [x, y, w, h](2026-12-04 사용자 지시: 투명한 틀의 여백 때문에 다른 것과 맞추지 못했다).
    그 틀에 든 상자(구역 안 요소 포함)와 그 그룹의 집계 장치·PLC 묶음 상자(wraps)를 감싼다. 든 것이 없으면 None."""
    by_id = {b["id"]: b for b in geo["boxes"]}

    def inside(b: dict) -> bool:
        fid, n = b.get("frame"), 0
        while fid and n < 6:
            if fid == fb["id"]:
                return True
            fid, n = (by_id.get(fid) or {}).get("frame"), n + 1
        return False
    gid = fb["id"][len("frame:"):]
    rs = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in geo["boxes"] if b["kind"] != "slot" and inside(b)]
    rs += [(w["x"], w["y"], w["x"] + w["w"], w["y"] + w["h"]) for w in geo.get("wraps") or [] if w["id"].startswith(f"group:{gid}/")]
    if not rs:
        return None
    x0, y0 = min(r[0] for r in rs), min(r[1] for r in rs)
    return [round(x0, 1), round(y0, 1), round(max(r[2] for r in rs) - x0, 1), round(max(r[3] for r in rs) - y0, 1)]


def wire_snaps(hd: dict, lines: list[dict]) -> list[float]:
    """선 손잡이를 끌 때 맞출 자리(2026-12-03 사용자 요청: 다음 줄로 내려가는 선을 좌우로 옮길 때 그 아래로 이어지는 지시선과 곧게 맞도록,
    PPT 처럼 끄는 동안 붙는다). 손잡이가 옮기는 선 마디의 두 끝 높이(세로 손잡이) 또는 두 끝 가로 자리(가로 손잡이)에서 이어지는 같은 방향
    마디들의 자리(세로면 x, 가로면 y). 손잡이 자신의 마디는 뺀다."""
    vert = hd["axis"] == "x"
    own = hd["x"] + hd["w"] / 2 if vert else hd["y"] + hd["h"] / 2
    lo, hi = (hd["y"], hd["y"] + hd["h"]) if vert else (hd["x"], hd["x"] + hd["w"])
    segs = []                                         # (손잡이 방향의 자리, 마디 시작, 마디 끝)
    for ln in lines:
        for p, q in zip(ln["pts"], ln["pts"][1:]):
            a, b = (0, 1) if vert else (1, 0)
            if abs(p[a] - q[a]) < 0.5 and abs(p[b] - q[b]) > 0.5:
                segs.append((p[a], min(p[b], q[b]), max(p[b], q[b])))
    mine = [s for s in segs if abs(s[0] - own) < 0.5 and s[1] < hi and s[2] > lo]
    if not mine:
        return []
    ends = (min(s[1] for s in mine), max(s[2] for s in mine))
    return sorted({round(s[0], 1) for s in segs if abs(s[0] - own) >= 0.5 and any(abs(e - v) < 1 for e in ends for v in s[1:])})


def geometry_for_screen(prj: Project, col: dict, slots: bool = False, mode: str | None = None, offsets: dict | None = None,
                        geo: dict | None = None) -> dict:
    """화면의 HW 구성도 작업판에 줄 값: 그림 크기와 옮길 수 있는 상자의 자리·이름. slots 이면 구성 모드의 빈 자리도 준다.
    mode: 그릴 그림(group | process, 없으면 사업계획서에 넣는 그림). offsets: 없으면 저장한 위치 조정.
    geo: 같은 값으로 이미 계산한 배치(layout_hw). 주면 다시 계산하지 않는다(미리 보기 그림과 상자를 함께 줄 때, 2026-12-02 전사 점검 4단계)."""
    mode = figure_mode(col, mode)
    if offsets is None:
        offsets = load_offsets(prj.base_dir, mode)
    if geo is None:
        geo = layout_hw(prj, col, 1.0, offsets, slots, mode)
    names = {"legend": "범례", "frame": "그룹 영역", "line": "라인명", "plc": "PLC", "phead": "공정명",
             "zone": "구역", "ztext": "글 상자", "zlist": "데이터 목록"}
    out = []
    for b in z_order(geo["boxes"]):                    # 앞뒤 순서대로(나중 것이 화면에서도 위에 있어 먼저 눌린다)
        label = b.get("name") or names.get(b["kind"]) or display_name(prj, b.get("ref", "")) or b["id"]
        if b["kind"] == "collector":
            label = display_name(prj, b["ref"]) + "(집계)"
        if b["kind"] == "slot":                        # 구성 모드의 빈 자리: 받는 것과 속한 그룹·공정
            out.append({"id": b["id"], "kind": "slot", "x": round(b["x"], 1), "y": round(b["y"], 1), "w": round(b["w"], 1),
                        "h": round(b["h"], 1), "label": b["label"], "accept": b["accept"], "group": b.get("group"),
                        "process": b.get("process")})
            continue
        # frame: 이 상자를 함께 옮기는 틀. 화면은 틀과 함께 고른 상자를 따로 더 옮기지 않는다(두 번 옮겨져 겉과 속이 갈라진다)
        out.append({"id": b["id"], "kind": b["kind"], "x": round(b["x"], 1), "y": round(b["y"], 1), "w": round(b["w"], 1),
                    "h": round(b["h"], 1), "label": label, "offset": offsets.get(b["id"]), "frame": b.get("frame"), "sig": box_sig(b)})
        if b.get("key"):                               # 공정 안 요소 잇기의 열쇠(2026-12-02). 화면이 두 상자를 이을 때 보낸다
            out[-1]["key"] = b["key"]
        if b["kind"] in SIZE_KINDS and offsets.get("size:" + b["id"]):   # 틀·구역·설비 상자 크기(위치 조정 "size:<상자>")
            out[-1]["size"] = offsets["size:" + b["id"]]
        if b.get("inner"):                             # 라인 틀 안의 그룹 틀(그림에는 그리지 않는다)
            out[-1]["inner"] = True
            vis = inner_visible(b, geo)
            if vis:                                    # 보이는 범위(2026-12-04 사용자 지시: 그리지 않는 틀의 여백으로 고르거나 맞추지 않는다)
                out[-1]["vis"] = vis
        if b.get("outline"):                           # 외곽선을 둔 연결 기기(화면이 왼쪽·위로 늘일 때 이미지를 제자리에 둔다)
            out[-1]["outline"] = True
        if b.get("outside"):                           # 틀 아래에 둔 기기(화면이 끌어 놓기로 틀 안·아래를 바꿀지 미리 본다)
            out[-1]["outside"] = True
        if "process" in b:                             # 공정별 공간 틀: 그 공간의 공정("" 이면 공정 없음). 화면의 "공정:" 단추가 쓴다
            out[-1]["process"] = b["process"]
        for key, (x0, y0, x1, y1) in (b.get("parts") or {}).items():    # 개별 요소(사진·명칭·설명): 상자 다음에 두어 위에 겹친다
            pid = f"{b['id']}#{key}"
            out.append({"id": pid, "kind": "part", "parent": b["id"], "x": round(x0, 1), "y": round(y0, 1), "w": round(x1 - x0, 1),
                        "h": round(y1 - y0, 1), "label": f"{label} {PART_LABELS[key]}", "offset": offsets.get(pid)})
    from diagrams import FONT_B, _font
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for lb in geo["labels"]:                       # 통신 표기 띠: 그림과 같은 자리(link_pill)
        if not lb.get("id"):
            continue
        x0, y0, x1, y1 = link_pill(lb, probe.textlength(lb["text"], font=_font(FONT_B, 28)))
        out.append({"id": lb["id"], "kind": "link", "x": round(x0, 1), "y": round(y0, 1), "w": round(x1 - x0, 1), "h": round(y1 - y0, 1),
                    "label": ("집계 선 표기 " if lb["id"] == "link:upper" else "연결 기기 선 표기 ") + lb["text"], "offset": offsets.get(lb["id"])})
    for ln in geo["lines"]:                        # 공정 안 요소 잇기의 선(2026-12-02). 누르면 형태·방향·삭제
        if ln.get("uline") is not None:            # 상위 시스템 사이 기본 선(2026-12-07): 누르면 형태·숨기기. 순번은 선이 닿는 아래 상위 시스템
            out.append({"id": f"uline:{ln['uline']}", "kind": "ilink", "x": round(ln["pts"][0][0] - 16, 1),
                        "y": round((ln["pts"][0][1] + ln["pts"][-1][1]) / 2 - 16, 1), "w": 32, "h": 32,
                        "pts": [[round(x, 1), round(y, 1)] for x, y in ln["pts"]], "label": "상위 시스템 선: 누르면 형태·숨기기"})
            continue
        if ln.get("ilink") is None:
            continue
        # 화면은 선(pts) 어디를 눌러도 고른다(2026-12-03 사용자 지시: 가운데의 파란 사각형 손잡이를 없앤다). 상자 자리(가장 긴 마디 가운데)는
        # 도구줄을 띄울 자리로만 쓴다
        segs = list(zip(ln["pts"], ln["pts"][1:]))
        (x0, y0), (x1, y1) = max(segs, key=lambda q: abs(q[1][0] - q[0][0]) + abs(q[1][1] - q[0][1]))
        out.append({"id": f"ilink:{ln['ilink']}", "kind": "ilink", "x": round((x0 + x1) / 2 - 16, 1), "y": round((y0 + y1) / 2 - 16, 1),
                    "w": 32, "h": 32, "pts": [[round(x, 1), round(y, 1)] for x, y in ln["pts"]], "label": "지시선: 누르면 형태·방향·삭제"})
    for hd in geo.get("handles", []):              # 선 손잡이(2026-11-30): 한 방향으로만 끈다
        out.append({"id": hd["id"], "kind": "wire", "axis": hd["axis"], "x": round(hd["x"], 1), "y": round(hd["y"], 1),
                    "w": round(hd["w"], 1), "h": round(hd["h"], 1), "label": hd["label"], "offset": offsets.get(hd["id"]),
                    "snap": wire_snaps(hd, geo["lines"])})
    hidden = []
    if mode == "process":                          # 공정별 그림에 나오지 않는 그룹(공정이 공간에 없다)
        from collection import hidden_in_process_figure
        hidden = [g["id"] for g in hidden_in_process_figure(col, prj)]
    return {"w": geo["w"], "h": round(geo["h"]), "boxes": out, "unused": geo["unused"], "mode": mode, "hidden": hidden,
            "shift": geo.get("shift", [0.0, 0.0])}   # 그림 맞춤이 민 거리: 화면 좌표 - shift = 메모 자리(pos)
