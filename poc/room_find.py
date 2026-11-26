"""도면에서 장소(방) 이름과 자리를 찾고, 설비 표의 설치 위치별 수량을 그 방 안에 놓을 자리를 정한다.
2026-11-25 사용자 결정, 설계 docs/location_table.md 4.2·4.3.

- 장소 찾기(call_rooms): 도면 그림과 설치 위치 이름을 Claude 에 보내 장소 이름·사각형·맞는 설치 위치를 받는다. 설비 찾기와 같은
  구독 CLI(claude -p)를 쓰고, 사용자가 화면에서 "도면 읽기"를 누를 때만 부른다(CLAUDE.md 자료 취급 예외 2026-11-25). 시험은
  runner·popen 을 바꿔 끼워 실제 Claude 를 부르지 않는다. 그림은 긴 변 SEND_MAX 화소 이하로 줄여 보내고, 받은 좌표를 원래 크기로
  되돌린다(모델이 보는 그림과 좌표의 기준을 맞춘다).
- 결과는 고객사 폴더 rooms.json 에 도면 그림 내용(SHA1)별로 남겨, 같은 그림은 다시 묻지 않는다(그림을 바꾸면 다시 읽는다).
- 이름 맞추기(match_rooms): Claude 가 적은 match, 없으면 띄어쓰기를 무시하고 같은 이름, 그다음 한쪽이 다른 쪽을 품는 이름.
- 방 영역(room_region): 이름 사각형 바로 바깥의 밝은 점에서 시작해 선으로 둘러싸인 밝은 영역을 채우기로 찾는다(줄인 그림에서).
  영역이 그림의 LEAK_FRAC 보다 크거나 그림 가장자리 세 곳 이상에 닿으면(바깥으로 샘) 열린 방으로 보고 이름 둘레의 사각형을 쓴다.
- 자동 배치(plan_placements): 설치 위치마다 (설비, 신규·기존)의 남은 수량을 그 방 안 격자(이름에 가까운 자리부터)에 놓을 자리를
  돌려준다. 그 방 안에 이미 놓인 표시는 빼고, 설비 전체 수량(놓은 수 포함)을 넘지 않는다. 화면이 받은 자리를 배치에 더한다.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from equipment import Project, atomic_write
from hwpx_doc import norm

ROOMS_FILE = "rooms.json"         # 고객사 폴더: {"<도면 그림 SHA1>": {"size", "rooms", "names", "at"}}
KEEP = 20                         # rooms.json 에 남기는 도면 수
SEND_MAX = 1568                   # Claude 에 보내는 그림의 긴 변(화소). 이보다 크면 줄인다
WORK_MAX = 1000                   # 방 영역을 찾을 때 줄이는 크기(채우기 시간)
LEAK_FRAC = 0.6                   # 채운 영역이 그림의 이 비율보다 크거나 그림 가장자리 세 곳 이상에 닿으면 벽이 열린 방으로 본다
LIGHT = 170                       # 이보다 밝은 화소를 방 안(바탕)으로 본다
NO_PROCESS = "-"

SCHEMA = {"type": "object", "required": ["rooms"], "properties": {"rooms": {"type": "array", "items": {
    "type": "object", "required": ["text", "box", "match"], "properties": {
        "text": {"type": "string"}, "match": {"type": "string"},
        "box": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}}}}}}


class RoomError(Exception):
    """장소 찾기·자동 배치를 할 수 없다(화면에 보일 문장)."""


# ---------- 1. 장소 찾기(Claude) ----------
def drawing_key(path: str | Path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def load_cache(pdir: str | Path) -> dict:
    p = Path(pdir) / ROOMS_FILE
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def cached_rooms(pdir: str | Path, drawing: str | Path) -> dict | None:
    """이 도면 그림(내용이 같은 그림)에서 찾아 둔 장소. 없으면 None."""
    return load_cache(pdir).get(drawing_key(drawing))


def _prompt(names: list[str], size: tuple[int, int]) -> str:
    listed = "\n".join(f"- {n}" for n in names) or "- (없음)"
    return (f"현재 폴더의 drawing.png 는 공장 평면도입니다(가로 {size[0]}, 세로 {size[1]} 화소). Read 도구로 그림을 읽으십시오.\n"
            "그림에 적힌 장소(방·실·구역) 이름을 모두 찾아, 장소마다 다음을 적으십시오.\n"
            "- text: 그림에 적힌 이름 글자 그대로(줄이 나뉘어 있으면 이어서)\n"
            f"- box: 그 이름 글자를 둘러싼 사각형 [왼쪽, 위, 오른쪽, 아래]. 위 그림의 화소 단위이고 왼쪽 위가 0,0 입니다\n"
            "- match: 아래 설치 위치 목록에서 같은 장소를 가리키는 이름 하나(띄어쓰기·'실' 같은 붙임말 차이는 같은 장소로 봅니다). "
            "없으면 빈 글자\n"
            "범례·제목·치수·설비 이름은 장소가 아닙니다. 설치 위치 목록:\n" + listed)


def call_rooms(image_path: str | Path, names: list[str], model: str | None = None, popen=None,
               progress=None) -> list[dict]:
    """Claude Code CLI 로 도면의 장소를 찾는다. [{"text", "box": [x0, y0, x1, y1](원래 그림 화소), "match"}]를 돌려준다.
    그림은 저장소 밖 임시 폴더에 줄여 두고 그 폴더만 읽게 한다. popen: subprocess.Popen 과 같은 함수(시험에서 바꿔 끼운다)."""
    from plan_review import ReviewError, _cli_error, cli_env, find_cli, model_name, run_cli
    say = progress or (lambda text: None)
    with Image.open(image_path) as im:
        W, H = im.size
        rgba = im.convert("RGBA")
    flat = Image.new("RGB", (W, H), "white")
    flat.paste(rgba, mask=rgba.split()[3])
    k = min(1.0, SEND_MAX / max(W, H))
    small = flat.resize((max(1, round(W * k)), max(1, round(H * k))), Image.LANCZOS) if k < 1 else flat
    model = model or model_name()
    cmd = [find_cli(), "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--tools", "Read",
           "--allowedTools", "Read", "--no-session-persistence", "--json-schema", json.dumps(SCHEMA)]

    def on_event(ev: dict) -> None:
        for c in ((ev.get("message") or {}).get("content") or []) if ev.get("type") == "assistant" else []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                say("Claude Code가 도면을 읽는 중" if c.get("name") == "Read" else "Claude Code가 장소를 정리하는 중")

    with tempfile.TemporaryDirectory(prefix="bpa_rooms_") as tmp:
        small.save(Path(tmp) / "drawing.png")
        say("Claude Code를 시작하는 중")
        try:
            out, err = run_cli(cmd, _prompt(names, small.size), tmp, cli_env(), on_event, popen)
        except ReviewError as e:
            raise RoomError(str(e)) from None
    if not isinstance(out, dict):
        raise RoomError(f"Claude Code 실행이 실패했습니다({model}). {_cli_error(err)} {err}".strip())
    if out.get("is_error") or out.get("subtype") != "success":
        msg = str(out.get("result") or out.get("subtype") or "")[:300]
        raise RoomError(f"Claude Code 가 답하지 못했습니다({model}). {_cli_error(msg)} {msg}".strip())
    result = out.get("structured_output")
    if result is None:
        try:
            result = json.loads(out.get("result") or "")
        except ValueError:
            raise RoomError("Claude Code 의 답을 읽지 못했습니다(JSON 형식 아님).") from None
    if not isinstance(result, dict) or not isinstance(result.get("rooms"), list):
        raise RoomError("Claude Code 의 답에 장소 목록이 없습니다.")
    return clean_rooms(result["rooms"], (W, H), k)


def clean_rooms(raw: list, size: tuple[int, int], k: float = 1.0) -> list[dict]:
    """받은 장소 목록을 확인한다: 글자가 없거나 사각형이 틀린 것은 버리고, 좌표를 원래 크기(1/k)로 되돌려 그림 안으로 자른다."""
    W, H = size
    out = []
    for r in raw:
        if not isinstance(r, dict):
            continue
        text = " ".join(str(r.get("text") or "").split())
        box = r.get("box")
        if not text or not isinstance(box, list) or len(box) != 4:
            continue
        try:
            x0, y0, x1, y1 = (float(v) / k for v in box)
        except (TypeError, ValueError):
            continue
        x0, x1 = sorted((max(0.0, min(W, x0)), max(0.0, min(W, x1))))
        y0, y1 = sorted((max(0.0, min(H, y0)), max(0.0, min(H, y1))))
        if x1 - x0 < 1 or y1 - y0 < 1:
            continue
        out.append({"text": text, "box": [round(x0), round(y0), round(x1), round(y1)], "match": str(r.get("match") or "").strip()})
    return out


def find_rooms(pdir: str | Path, drawing: str | Path, names: list[str], runner=None, progress=None) -> dict:
    """도면의 장소를 찾아 rooms.json 에 남기고 그 항목({"size", "rooms", "names", "at"})을 돌려준다.
    runner(그림 경로, 이름들, progress=)는 call_rooms 와 같은 함수(시험에서 바꿔 끼운다)."""
    with Image.open(drawing) as im:
        size = im.size
    rooms = (runner or call_rooms)(drawing, names, progress=progress)
    entry = {"size": list(size), "rooms": rooms, "names": list(names), "at": f"{datetime.now():%Y-%m-%d %H:%M:%S}"}
    cache = load_cache(pdir)
    cache.pop(drawing_key(drawing), None)
    cache[drawing_key(drawing)] = entry
    keep = dict(list(cache.items())[-KEEP:])
    atomic_write(Path(pdir) / ROOMS_FILE, json.dumps(keep, ensure_ascii=False, indent=1))
    return entry


# ---------- 2. 이름 맞추기 ----------
def match_rooms(names: list[str], rooms: list[dict]) -> dict[str, int]:
    """설치 위치 이름 -> rooms 의 번호. 한 장소는 한 위치에만 쓴다."""
    out: dict[str, int] = {}
    used: set[int] = set()
    for i, r in enumerate(rooms):                 # Claude 가 적은 match
        m = r.get("match")
        if m in names and m not in out and i not in used:
            out[m] = i
            used.add(i)
    for n in names:
        if n in out:
            continue
        k = norm(n)
        same = [i for i, r in enumerate(rooms) if i not in used and norm(r["text"]) == k]
        part = [i for i, r in enumerate(rooms) if i not in used and len(norm(r["text"])) >= 2 and k
                and (k in norm(r["text"]) or norm(r["text"]) in k)]
        hit = (same or part or [None])[0]
        if hit is not None:
            out[n] = hit
            used.add(hit)
    return out


# ---------- 3. 방 영역과 놓을 자리 ----------
def room_region(image: Image.Image, box) -> tuple[list[int], Image.Image | None, float]:
    """장소 이름 사각형 box(원래 좌표)가 있는 방의 경계 상자(원래 좌표)와 방 영역 마스크(줄인 그림, 방 안 255), 줄인 배율.
    방을 찾지 못하면(벽이 열려 영역이 너무 크거나 시작점이 없음) 이름 둘레의 사각형과 None."""
    W, H = image.size
    k = min(1.0, WORK_MAX / max(W, H))
    sw, sh = max(1, round(W * k)), max(1, round(H * k))
    rgba = image.convert("RGBA")
    flat = Image.new("RGB", (W, H), "white")
    flat.paste(rgba, mask=rgba.split()[3])
    bw = flat.convert("L").resize((sw, sh)).point(lambda v: 255 if v > LIGHT else 0)
    x0, y0, x1, y1 = (v * k for v in box)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    seeds = [(cx, y1 + 3), (cx, y0 - 3), (x0 - 3, cy), (x1 + 3, cy), (cx, cy)]
    fallback = _around_label(box, (W, H))
    for sx, sy in seeds:
        p = (int(round(sx)), int(round(sy)))
        if not (0 <= p[0] < sw and 0 <= p[1] < sh) or bw.getpixel(p) != 255:
            continue
        work = bw.copy()
        ImageDraw.floodfill(work, p, 128, thresh=0)
        mask = work.point(lambda v: 255 if v == 128 else 0)
        area = mask.histogram()[255]
        bb = mask.getbbox()
        edges = sum((bb[0] <= 0, bb[1] <= 0, bb[2] >= sw, bb[3] >= sh)) if bb else 0   # 바깥(도면 둘레 여백)으로 샜다
        if area > LEAK_FRAC * sw * sh or area < 4 or edges >= 3:
            continue
        return [round(bb[0] / k), round(bb[1] / k), round(bb[2] / k), round(bb[3] / k)], mask, k
    return fallback, None, k


def _around_label(box, size) -> list[int]:
    """방을 찾지 못했을 때 놓을 곳: 이름 사각형을 이름 높이의 3배만큼 넓힌 사각형(그림 안)."""
    x0, y0, x1, y1 = box
    pad = max(20, 3 * (y1 - y0))
    return [max(0, round(x0 - pad)), max(0, round(y0 - pad)), min(size[0], round(x1 + pad)), min(size[1], round(y1 + pad))]


def room_points(image: Image.Image, box, count: int, step: float) -> tuple[list[tuple[int, int]], bool]:
    """방 안에 표시를 놓을 자리 count 개(원래 좌표)와 방을 찾았는지. 격자 간격 step(표시 크기의 1.4배 정도),
    벽과 장소 이름을 피하고 이름에 가까운 자리부터 고른다. 자리가 모자라면 같은 자리를 조금씩 비켜 겹쳐 둔다."""
    if count <= 0:
        return [], True
    room, mask, k = room_region(image, box)
    lx, ly = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    lab = [box[0] - step / 2, box[1] - step / 2, box[2] + step / 2, box[3] + step / 2]
    margin = step * 0.5
    cand = []
    y = room[1] + margin
    while y <= room[3] - margin:
        x = room[0] + margin
        while x <= room[2] - margin:
            inside_label = lab[0] <= x <= lab[2] and lab[1] <= y <= lab[3]
            if not inside_label and _clear(mask, k, x, y, margin * 0.8):
                cand.append((x, y))
            x += step
        y += step
    cand.sort(key=lambda p: (p[0] - lx) ** 2 + (p[1] - ly) ** 2)
    pts = [(round(x), round(y)) for x, y in cand[:count]]
    base = pts[-1] if pts else (round(lx), round(min(room[3], box[3] + step)))
    for j in range(count - len(pts)):                     # 자리가 모자라면 마지막 자리 옆으로 비켜 겹쳐 둔다
        pts.append((round(base[0] + (j + 1) * step * 0.35), round(base[1] + (j + 1) * step * 0.35)))
    return pts, mask is not None


def _clear(mask, k: float, x: float, y: float, r: float) -> bool:
    """(x, y)와 그 둘레 네 점이 방 안인지(마스크가 없으면 참). 좌표는 원래 크기."""
    if mask is None:
        return True
    w, h = mask.size
    for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r)):
        px, py = int((x + dx) * k), int((y + dy) * k)
        if not (0 <= px < w and 0 <= py < h) or mask.getpixel((px, py)) != 255:
            return False
    return True


def plan_placements(prj: Project, layout: dict, rooms: list[dict], mapping: dict[str, int | None], image: Image.Image,
                    card: float, others: list[dict] | None = None) -> dict:
    """설치 위치별 남은 수량을 놓을 자리. {"placements": [{"eq", "kind", "x", "y", "location"}], "notes": [문장],
    "counts": {위치: 놓을 수}}. mapping: 설치 위치 -> rooms 번호(None 이면 놓지 않는다). card: 표시 크기(도면 화소).
    others: 다른 도면에 놓인 표시(수량은 모든 도면을 합쳐 센다)."""
    from legend import legend_items
    placeable = {e.id for e in legend_items(prj) if e.cost_type == "HW"}
    items = layout.get("items") or []
    placed = Counter((it.get("eq"), it.get("kind")) for it in [*items, *(others or [])])
    total = {}
    for e in prj.hw_items:
        total[(e.id, "new")], total[(e.id, "existing")] = e.new_total, e.existing_total
    step = max(12.0, 1.4 * float(card))
    out, notes, counts = [], [], {}
    for loc in prj.columns:
        want = [(e, kind, (e.qty_new if kind == "new" else e.qty_existing).get(loc, 0))
                for e in prj.hw_items if e.id in placeable for kind in ("new", "existing")]
        want = [(e, kind, n) for e, kind, n in want if n > 0]
        if not want:
            continue
        i = mapping.get(loc)
        if i is None or not (0 <= i < len(rooms)):
            notes.append(f"도면에서 '{loc}'을(를) 찾지 못해 그 위치의 설비를 놓지 않았습니다")
            continue
        box = rooms[i]["box"]
        room, _, _ = room_region(image, box)
        need = []
        for e, kind, n in want:
            inside = sum(1 for it in items if it.get("eq") == e.id and it.get("kind") == kind
                         and room[0] <= it.get("x", -1) <= room[2] and room[1] <= it.get("y", -1) <= room[3])
            left = min(n - inside, total[(e.id, kind)] - placed[(e.id, kind)])
            if left > 0:
                need += [(e, kind)] * left
                placed[(e.id, kind)] += left
        if not need:
            continue
        pts, found = room_points(image, box, len(need), step)
        if not found:
            notes.append(f"'{loc}'의 방 경계를 찾지 못해 장소 이름 둘레에 놓았습니다")
        for (e, kind), (x, y) in zip(need, pts):
            out.append({"eq": e.id, "kind": kind, "x": x, "y": y, "location": loc})
        counts[loc] = len(need)
    none = [e.name for e in prj.hw_items if e.id in placeable and (e.qty_new.get(NO_PROCESS) or e.qty_existing.get(NO_PROCESS))]
    if none:
        notes.append("위치를 정하지 않은 수량은 놓지 않았습니다: " + ", ".join(none))
    return {"placements": out, "notes": notes, "counts": counts}
