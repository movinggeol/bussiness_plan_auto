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
  Claude 가 방 경계(outline, 꼭짓점)를 주면 그 안의 시작점을 먼저 쓰고, 채운 영역이 경계보다 크게 새면 경계로 자르며, 채우지 못하면
  경계 안을 방으로 본다(2026-12-02 사용자 지시: 방은 사각형이 아니라 대각선 벽·다각형일 수 있다).
- 방 모양(room_shape): 방 영역의 바깥 둘레를 다각형 꼭짓점으로 돌려준다. 설비 정보 창이 방 모양 그대로 경계를 그린다(경계 상자로
  그려 ㄱ자 방이 옆 방까지 덮었다, 같은 날).
- 자동 배치(plan_placements): 설치 위치마다 (설비, 신규·기존)의 남은 수량을 그 방 안 격자(이름에 가까운 자리부터)에 놓을 자리를
  돌려준다. 그 방 안에 이미 놓인 표시는 빼고, 설비 전체 수량(놓은 수 포함)을 넘지 않는다. 화면이 받은 자리를 배치에 더한다.
"""
from __future__ import annotations

import hashlib
import json
import math
import tempfile
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from equipment import Project, atomic_write
from hwpx_doc import norm

PROMPT_FILE = Path(__file__).with_name("room_prompt.md")   # Claude 에 보내는 요청문(코드와 따로 고친다)
ROOMS_FILE = "rooms.json"         # 고객사 폴더: {"<도면 그림 SHA1>": {"size", "rooms", "names", "at"}}. 예전의 "spots"(도면에서 고른 자리)는 쓰지 않는다
KEEP = 20                         # rooms.json 에 남기는 도면 수
SEND_MAX = 1568                   # Claude 에 보내는 그림의 긴 변(화소). 이보다 크면 줄인다
WORK_MAX = 1000                   # 방 영역을 찾을 때 줄이는 크기(채우기 시간)
LEAK_FRAC = 0.6                   # 채운 영역이 그림의 이 비율보다 크거나 그림 가장자리 세 곳 이상에 닿으면 벽이 열린 방으로 본다
LIGHT = 170                       # 이보다 밝은 화소를 방 안(바탕)으로 본다
NO_PROCESS = "-"

SCHEMA = {"type": "object", "required": ["rooms"], "properties": {"rooms": {"type": "array", "items": {
    "type": "object", "required": ["text", "box", "match", "outline"], "properties": {
        "text": {"type": "string"}, "match": {"type": "string"},
        "box": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
        # 방 경계의 꼭짓점 [[x, y], ...](방은 사각형이 아닐 수 있다, 2026-12-02 사용자 지시)
        "outline": {"type": "array", "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}}}}}}}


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
    """요청문. 글은 PROMPT_FILE(room_prompt.md)에 있고 코드와 따로 고친다."""
    from plan_review import fill_prompt, prompt_parts
    part = prompt_parts(PROMPT_FILE)
    listed = "\n".join(fill_prompt(part["name"], name=n) for n in names) or part["empty"]
    return fill_prompt(part["prompt"], width=size[0], height=size[1], names=listed)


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
        raise RoomError(f"Claude Code가 답하지 못했습니다({model}). {_cli_error(msg)} {msg}".strip())
    result = out.get("structured_output")
    if result is None:
        try:
            result = json.loads(out.get("result") or "")
        except ValueError:
            raise RoomError("Claude Code의 답을 읽지 못했습니다(JSON 형식 아님).") from None
    if not isinstance(result, dict) or not isinstance(result.get("rooms"), list):
        raise RoomError("Claude Code의 답에 장소 목록이 없습니다.")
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
        room = {"text": text, "box": [round(x0), round(y0), round(x1), round(y1)], "match": str(r.get("match") or "").strip()}
        poly = clean_outline(r.get("outline"), size, k)
        if poly:
            room["outline"] = poly
        out.append(room)
    return out


def clean_outline(raw, size: tuple[int, int], k: float = 1.0) -> list[list[int]] | None:
    """받은 방 경계 [[x, y], ...]를 원래 크기(1/k)로 되돌려 그림 안으로 자른다. 꼭짓점이 셋보다 적거나 넓이가 거의 없으면 None."""
    W, H = size
    pts = []
    for p in raw if isinstance(raw, list) else []:
        try:
            x, y = (float(v) / k for v in p)
        except (TypeError, ValueError):
            return None
        q = [round(max(0.0, min(W, x))), round(max(0.0, min(H, y)))]
        if not pts or q != pts[-1]:
            pts.append(q)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
    return pts if len(pts) >= 3 and area >= 16 else None


def find_rooms(pdir: str | Path, drawing: str | Path, names: list[str], runner=None, progress=None) -> dict:
    """도면의 장소를 찾아 rooms.json 에 남기고 그 항목({"size", "rooms", "names", "at"})을 돌려준다.
    runner(그림 경로, 이름들, progress=)는 call_rooms 와 같은 함수(시험에서 바꿔 끼운다)."""
    with Image.open(drawing) as im:
        size = im.size
    rooms = (runner or call_rooms)(drawing, names, progress=progress)
    entry = {"size": list(size), "rooms": rooms, "names": list(names), "at": f"{datetime.now():%Y-%m-%d %H:%M:%S}"}
    cache = load_cache(pdir)
    cache.pop(drawing_key(drawing), None)          # 맨 뒤(가장 최근)로 옮긴다
    cache[drawing_key(drawing)] = entry
    _save_cache(pdir, cache)
    return entry


def _save_cache(pdir: str | Path, cache: dict) -> None:
    keep = dict(list(cache.items())[-KEEP:])
    atomic_write(Path(pdir) / ROOMS_FILE, json.dumps(keep, ensure_ascii=False, indent=1))


# ---------- 1-1. 도면에서 고른 자리(2026-11-27 시연 회의: 글자를 읽지 않고 도면을 눌러 위치를 정한다) ----------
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
def room_region(image: Image.Image, box, outline=None) -> tuple[list[int], Image.Image | None, float]:
    """장소 이름 사각형 box(원래 좌표)가 있는 방의 경계 상자(원래 좌표)와 방 영역 마스크(줄인 그림, 방 안 255), 줄인 배율.
    방을 찾지 못하면(벽이 열려 영역이 너무 크거나 시작점이 없음) 이름 둘레의 사각형과 None.
    outline: Claude 가 준 방 경계 꼭짓점(원래 좌표, clean_outline). 있으면 그 안의 시작점부터 채우고, 벽 틈으로 새면 경계로 자르며,
    채우지 못하면 경계 안의 밝은 곳을 방으로 본다(2026-12-02 사용자 지시: 방은 대각선 벽·다각형일 수 있다)."""
    room, mask, k, _ = _room_mask(image, box, outline)
    return room, mask, k


def _room_mask(image: Image.Image, box, outline=None):
    """room_region 과 같고, 영역을 얻은 방법("fill": 채우기, "outline": 받은 경계 안, None: 이름 둘레 사각형)을 더 돌려준다."""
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
    poly = _outline_mask(outline, k, (sw, sh)) if outline else None
    parea = poly.histogram()[255] if poly is not None else 0
    if not parea:
        poly = None
    else:                                          # 경계 안의 시작점부터(이름이 벽에 붙어 있으면 옆 방에서 시작했다)
        seeds.sort(key=lambda q: not (0 <= q[0] < sw and 0 <= q[1] < sh and poly.getpixel((int(q[0]), int(q[1]))) == 255))
    for sx, sy in seeds:
        p = (int(round(sx)), int(round(sy)))
        if not (0 <= p[0] < sw and 0 <= p[1] < sh) or bw.getpixel(p) != 255:
            continue
        mask, area, bb = _fill(bw, p)
        edges = sum((bb[0] <= 0, bb[1] <= 0, bb[2] >= sw, bb[3] >= sh)) if bb else 0   # 바깥(도면 둘레 여백)으로 샜다
        leaked = area > LEAK_FRAC * sw * sh or edges >= 3
        if leaked or area < 4:                         # 바깥으로 샜다(벽이 열린 방): 다음 시작점, 끝내 없으면 받은 경계 안(아래)
            continue
        if poly is not None:
            if area > 2 * parea:                       # 벽 틈(문, 끊긴 선)으로 옆 방까지 샜다: 받은 경계(조금 넓혀)로 자른다
                from PIL import ImageChops
                mask = ImageChops.darker(mask, _grow(poly, outline, k))
                area, bb = mask.histogram()[255], mask.getbbox()
            if area < max(4, 0.2 * parea):             # 경계에 비해 너무 작다(글자 속의 빈 곳 등)
                continue
        return [round(bb[0] / k), round(bb[1] / k), round(bb[2] / k), round(bb[3] / k)], mask, k, "fill"
    if poly is not None:                           # 채우지 못했다(벽이 열린 방): 받은 경계 안의 밝은 곳을 방으로 본다
        from PIL import ImageChops
        mask = ImageChops.darker(poly, bw)
        bb = mask.getbbox()
        if bb:
            return [round(bb[0] / k), round(bb[1] / k), round(bb[2] / k), round(bb[3] / k)], mask, k, "outline"
    return fallback, None, k, None


_FILLS: dict[str, list] = {}       # 흑백 그림(SHA1) -> 채운 덩어리 [(마스크, 넓이, 경계 상자)]. _fill 이 쓴다
FILL_KEEP = 4                      # 기억해 두는 그림 수
_FILL_LOCK = threading.Lock()      # 서버는 요청마다 스레드가 다르다(같은 덩어리를 두 번 채우지 않게 채우는 동안도 잡는다)


def _fill(bw: Image.Image, p: tuple[int, int]) -> tuple[Image.Image, int, tuple | None]:
    """흑백 그림 bw(밝은 곳 255)에서 점 p 가 있는 밝은 덩어리: (마스크(255), 넓이, 경계 상자). 마스크는 읽기만 한다.
    같은 그림의 같은 덩어리는 다시 채우지 않는다(2026-12-03 도면읽기 테스트: 스캔 도면은 벽선이 끊겨 방마다 시작점 다섯 곳이 모두
    도면 전체로 새었고, 그 채우기를 방마다 다시 해 방 하나에 20~30초, 장소 18곳의 경계에 몇 분이 걸려 화면에 구역이 나오지 않았다).
    결과는 다시 채운 것과 같다(같은 덩어리 안의 어느 점에서 채워도 같은 영역이다)."""
    key = hashlib.sha1(bw.tobytes()).hexdigest() + f"{bw.size}"
    with _FILL_LOCK:
        return _fill_locked(key, bw, p)


def _fill_locked(key: str, bw: Image.Image, p: tuple[int, int]) -> tuple[Image.Image, int, tuple | None]:
    comps = _FILLS.pop(key, [])
    _FILLS[key] = comps                            # 맨 뒤(가장 최근)로
    while len(_FILLS) > FILL_KEEP:
        _FILLS.pop(next(iter(_FILLS)))
    for c in comps:
        if c[0].getpixel(p) == 255:
            return c
    work = bw.copy()
    ImageDraw.floodfill(work, p, 128, thresh=0)
    mask = work.point(lambda v: 255 if v == 128 else 0)
    c = (mask, mask.histogram()[255], mask.getbbox())
    comps.append(c)
    return c


def _outline_mask(outline, k: float, size: tuple[int, int]) -> Image.Image:
    """받은 방 경계(원래 좌표)를 줄인 그림 크기의 마스크(안 255)로."""
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([(x * k, y * k) for x, y in outline], fill=255)
    return m


def _grow(poly: Image.Image, outline, k: float) -> Image.Image:
    """받은 경계를 조금 넓힌 마스크: 모델이 적은 꼭짓점은 벽과 몇 화소 어긋날 수 있어, 채운 영역을 자를 때 벽 안쪽을 깎지 않게 한다."""
    m = poly.copy()
    w = 2 * max(2, round(0.01 * max(poly.size))) + 1
    pts = [(x * k, y * k) for x, y in outline]
    ImageDraw.Draw(m).line(pts + pts[:1], fill=255, width=w, joint="curve")
    return m


def room_shape(image: Image.Image, box, outline=None) -> list[list[int]]:
    """방 모양: 방 영역의 바깥 둘레 꼭짓점(원래 좌표). 설비 정보 창이 이 다각형으로 설치 위치 경계를 그린다(2026-12-02 사용자 지시:
    방은 사각형이 아니다. 경계 상자로 그려 ㄱ자 방이 안쪽의 다른 방까지 덮었다). 채우기로 찾은 방은 둘레를 따라가 꼭짓점을 줄이고,
    받은 경계만 있으면 그 경계, 둘 다 없으면 이름 둘레 사각형이다."""
    room, mask, k, how = _room_mask(image, box, outline)
    if how == "fill":
        pts = _simplify(_trace(mask), 1.0)
        if len(pts) >= 3:
            return [[round(x / k), round(y / k)] for x, y in pts]
    if outline:
        return [list(p) for p in outline]
    x0, y0, x1, y1 = room
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


_DIRS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))   # 동·남동·남·남서·서·북서·북·북동(화면에서 시계 방향)


def _trace(mask: Image.Image) -> list[tuple[float, float]]:
    """마스크(255)에서 가장 위·왼쪽 점이 있는 덩어리의 바깥 둘레 화소 가운데를 시계 방향으로(무어 이웃 따라가기). 안의 구멍(글자)은 보지 않는다."""
    bb = mask.getbbox()
    if not bb:
        return []
    px, (w, h) = mask.load(), mask.size
    y0 = bb[1]
    x0 = next(x for x in range(bb[0], bb[2]) if px[x, y0] == 255)

    def on(x: int, y: int) -> bool:
        return 0 <= x < w and 0 <= y < h and px[x, y] == 255

    start, first = (x0, y0), 4                     # 왼쪽(서)은 비어 있다: 거기서 들어온 것으로 본다
    cur, back, out = start, first, [(x0 + 0.5, y0 + 0.5)]
    for _ in range(4 * mask.histogram()[255] + 8):
        for i in range(1, 9):
            d = (back + i) % 8
            nx, ny = cur[0] + _DIRS[d][0], cur[1] + _DIRS[d][1]
            if on(nx, ny):
                break
        else:
            return out                             # 외딴 한 점
        bx, by = cur[0] + _DIRS[(d + 7) % 8][0], cur[1] + _DIRS[(d + 7) % 8][1]   # 직전에 본 빈 칸이 새 점의 되돌아갈 곳
        cur, back = (nx, ny), _DIRS.index((bx - nx, by - ny))
        if cur == start and back == first:
            break
        out.append((nx + 0.5, ny + 0.5))
    return out


def _simplify(pts: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    """닫힌 다각형의 꼭짓점을 줄인다(더글러스-포이커, 허용 거리 eps). 시작점과 가장 먼 점으로 둘로 나눠 각각 줄인다."""
    if len(pts) < 4:
        return pts
    far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    return _dp(pts[:far + 1], eps)[:-1] + _dp(pts[far:] + pts[:1], eps)[:-1]


def _dp(pts: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    todo = [(0, len(pts) - 1)]
    while todo:
        i, j = todo.pop()
        if j <= i + 1:
            continue
        (ax, ay), (bx, by) = pts[i], pts[j]
        dx, dy = bx - ax, by - ay
        n = math.hypot(dx, dy)
        best, at = -1.0, -1
        for m in range(i + 1, j):
            qx, qy = pts[m]
            dist = abs(dy * (qx - ax) - dx * (qy - ay)) / n if n else math.hypot(qx - ax, qy - ay)
            if dist > best:
                best, at = dist, m
        if best > eps:
            keep[at] = True
            todo += [(i, at), (at, j)]
    return [q for q, kq in zip(pts, keep) if kq]


def _around_label(box, size) -> list[int]:
    """방을 찾지 못했을 때 놓을 곳: 이름 사각형을 이름 높이의 3배만큼 넓힌 사각형(그림 안)."""
    x0, y0, x1, y1 = box
    pad = max(20, 3 * (y1 - y0))
    return [max(0, round(x0 - pad)), max(0, round(y0 - pad)), min(size[0], round(x1 + pad)), min(size[1], round(y1 + pad))]


def room_points(image: Image.Image, box, count: int, step: float, min_gap: float | None = None,
                taken: list | None = None, avoid=(), report: dict | None = None, strict: bool = False,
                square: bool = False, outline=None, spill: bool = True) -> tuple[list[tuple[int, int]], bool]:
    """방 안에 표시를 놓을 자리 count 개(원래 좌표)와 방을 찾았는지. 격자 간격 step 에서 시작해 자리가 모자라면 간격을 줄이되
    min_gap(표시 지름, 없으면 step 의 0.8배)보다는 줄이지 않는다. 벽과 장소 이름을 피하고, 장소 이름에서 벽을 지나지 않고 보이는
    자리만 쓰며, 이름에 가까운 자리부터 고른다. taken: 이미 쓴 자리(다른 설치 위치가 같은 방을 쓸 때 등). 고른 자리를 더한다.
    표시끼리 겹치지 않게 한다(2026-11-26 사용자 요청: 번호 표시가 많이 겹쳤다). 그래도 모자라면 방 안의 빈 곳을 더 잘게 찾고,
    끝내 모자란 수만큼만 이름 둘레에 겹쳐 둔다.
    표시가 덮는 곳 전체가 방 안의 빈 바탕이어야 한다(벽, 방 안의 다른 글자 "금속검출"·"교반" 등을 덮지 않는다). avoid: 피할 사각형
    [x0, y0, x1, y1](도면 위 색 설명 상자 등 도면 요소). 2026-11-27 2027 양식 시험에서 번호가 색 설명 상자 밑과 도면 글자 위에 놓였다.
    report 를 주면 끝내 겹쳐 둔 수를 report["crowded"]에, 글자를 덮지 않고는 놓지 못한 수를 report["short"]에 넣는다(부르는 쪽이 알린다).
    strict: 글자를 덮거나 겹치는 단계로 넘어가지 않는다(방 크기에 맞는 표시 크기를 찾을 때, room_fit).
    square: 표시가 네모(사진 방식의 사진 카드)다. 빈 자리 판정에서 원 대신 네모 전체를 본다(2026-11-27: 카드 모서리가 장소 이름에 걸쳤다).
    outline: Claude 가 준 방 경계(room_region 참고).
    spill: 방 안에 끝내 놓지 못한 수를 장소 이름 둘레에 비켜 둔다. False 면 그 수는 놓지 않고(돌려주는 자리가 count 보다 적다)
    report["dropped"] 에 넣는다(2026-12-04 기능 점검: 수량 200을 자동 배치하자 201개 중 138개가 대각선으로 도면 밖까지 나가 도면 범위가
    4배로 늘었다). 방 경계를 찾지 못한 경우는 이름 둘레가 유일한 자리이므로 spill 과 관계없이 둔다."""
    if count <= 0:
        return [], True
    room, mask, k = room_region(image, box, outline)
    lx, ly = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    from card_arrange import walls_of
    wl = walls_of(image)
    gap = float(min_gap or step * 0.8)
    taken = taken if taken is not None else []
    rects = [[float(v) for v in r] for r in avoid or ()]

    def free(x, y) -> bool:
        return all((x - a) ** 2 + (y - b) ** 2 >= gap * gap for a, b in taken)

    def off_rects(x, y, r) -> bool:
        return not any(r0 - r < x < r2 + r and r1 - r < y < r3 + r for r0, r1, r2, r3 in rects)

    def grid(s: float, edge: float, use_label: bool = True, loose: bool = False) -> list:
        """loose: 벽만 피한다(방 안의 글자는 덮어도 된다). 방이 너무 작을 때 방 밖으로 밀어내지 않으려고 마지막에 쓴다."""
        lab = [box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge] if use_label else [0, 0, -1, -1]
        out, y = [], room[1] + edge
        while y <= room[3] - edge:
            x = room[0] + edge
            while x <= room[2] - edge:
                inside_label = lab[0] <= x <= lab[2] and lab[1] <= y <= lab[3]
                spot = (not any(wl.is_wall(x + dx * edge, y + dy * edge) for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1),
                                                                                    (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)))
                        if loose else _clear(mask, k, x, y, edge * 0.8, square))
                # 장소 이름에서 벽을 지나지 않고 보이는 자리만(채우기가 벽 틈으로 바깥까지 번져도 방 밖에 놓지 않는다,
                # 2026-11-26 풀잎라인 사무실 지점이 방 아래쪽 바깥에 놓였다)
                if (not inside_label and off_rects(x, y, gap / 2) and spot
                        and wl.crossings((x, y), (lx, ly)) == 0):
                    out.append((x, y))
                x += s
            y += s
        return out

    pts: list[tuple[int, int]] = []
    scales = [s for s in (step, step * 0.75, step * 0.55, gap) if s >= gap] or [gap]
    for s in scales:                                       # 자리가 모자라면 간격을 줄여 다시 찾는다(작은 방)
        cand = grid(s, max(gap * 0.5, s * 0.5))
        cand.sort(key=lambda p: (p[0] - lx) ** 2 + (p[1] - ly) ** 2)
        picked = []
        for x, y in cand:
            if len(picked) == count:
                break
            if free(x, y) and all((x - a) ** 2 + (y - b) ** 2 >= gap * gap for a, b in picked):
                picked.append((x, y))
        if len(picked) == count or s == scales[-1]:
            pts = [(round(x), round(y)) for x, y in picked]
            break
    # 자리가 모자라면 표시끼리 겹치기 전에 차례로 넓힌다: 더 잘게(간격의 1/4 격자) 찾기, 장소 이름 글자 위도 쓰기,
    # 표시가 맞닿을 만큼(지름)까지 간격 줄이기. 원료 검수실(작은 방)에 4대를 놓을 때 번호 원이 겹쳤다(2026-11-26)
    # 그다음 방 안의 글자 위(벽만 피함)를 쓰고, 그래도 모자라면 표시끼리 겹치더라도 방 안에 둔다(2026-11-27: 좁은 검품실에서
    # 방 밖으로 밀려났다). 겹친 수는 report 로 알린다
    crowded, strict_n = None, None
    for g, use_label, loose in ((gap, True, False), (gap, False, False), (gap / 1.15, False, False), (gap / 1.15, False, True),
                                (gap / 1.8, False, True), (gap / 3, False, True)):
        if loose and strict_n is None:
            strict_n = len(pts)                            # 글자를 덮지 않고 놓은 수
        if len(pts) >= count or (strict and loose):
            break
        if g < gap / 1.15 and crowded is None:
            crowded = count - len(pts)
        for x, y in sorted(grid(g / 4, gap * 0.45 if loose else g * 0.5, use_label, loose),      # 벽은 표시 반지름만큼 늘 피한다
                           key=lambda p: (p[0] - lx) ** 2 + (p[1] - ly) ** 2):
            if len(pts) == count:
                break
            if all((x - a) ** 2 + (y - b) ** 2 >= g * g for a, b in [*taken, *pts]):
                pts.append((round(x), round(y)))
    if crowded is None:
        crowded = count - len(pts)
    if report is not None:
        report["short"] = count - (len(pts) if strict_n is None else strict_n)
    if not spill and mask is not None:
        if report is not None:
            report["dropped"] = count - len(pts)
            report["crowded"] = max(0, crowded - (count - len(pts)))
        taken.extend(pts)
        return pts, True
    base = pts[-1] if pts else (round(lx), round(min(room[3], box[3] + step)))
    for j in range(count - len(pts)):                      # 방이 너무 작다: 남은 수만큼 이름 둘레에 비켜 둔다(알림은 부르는 쪽)
        # 이미 쓴 자리(taken, 다른 위치·앞서 놓은 표시)와 완전히 겹치지 않게 반지름만큼은 띄운다(2026-11-30 사용자 요청:
        # 같은 자리에 같은 설비가 완전히 겹쳐 놓였다. 전에는 이름 둘레의 같은 자리를 다시 써서 다른 위치의 표시와 겹칠 수 있었다)
        pts.append(free_near((base[0] + (j + 1) * gap * 0.5, base[1] + (j + 1) * gap * 0.5), [*taken, *pts], gap * 0.5))
    if report is not None:
        report["crowded"] = crowded
    taken.extend(pts)
    return pts, mask is not None


def free_near(base, others, gap: float) -> tuple[int, int]:
    """base 가까이에서 others 의 어느 점과도 gap 보다 가깝지 않은 자리(base 부터 둘레를 넓혀 가며 찾는다). 표시가 완전히 겹치지 않게 한다."""
    bx, by = float(base[0]), float(base[1])
    ok = lambda x, y: all((x - a) ** 2 + (y - b) ** 2 >= gap * gap for a, b in others)   # noqa: E731
    if ok(bx, by):
        return round(bx), round(by)
    for ring in range(1, 60):
        n = 8 * ring
        for j in range(n):
            ang = 2 * math.pi * j / n
            x, y = bx + ring * gap * math.cos(ang), by + ring * gap * math.sin(ang)
            if ok(x, y):
                return round(x), round(y)
    return round(bx + gap), round(by)


def _clear(mask, k: float, x: float, y: float, r: float, square: bool = False) -> bool:
    """(x, y)를 가운데로 한 반지름 r 의 표시가 방 안 빈 바탕만 덮는지(마스크가 없으면 참). 좌표는 원래 크기.
    둘레 네 점과, 원에 내접하는 정사각형 안의 모든 화소를 본다. 전에는 다섯 점만 보아 점 사이의 글자(방 안의 "금속검출" 등)를
    덮었다(2026-11-27). 마스크는 채우기로 찾은 방 영역이라 벽·글자 획·글자 속 빈칸이 0 이다."""
    if mask is None:
        return True
    w, h = mask.size
    for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r)):
        px, py = int((x + dx) * k), int((y + dy) * k)
        if not (0 <= px < w and 0 <= py < h) or mask.getpixel((px, py)) != 255:
            return False
    s = r if square else r * 0.7                         # 네모 표시는 네모 전체, 원 표시는 원에 내접하는 네모
    x0, y0, x1, y1 = int((x - s) * k), int((y - s) * k), int((x + s) * k) + 1, int((y + s) * k) + 1
    if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
        return False
    return mask.crop((x0, y0, x1, y1)).getextrema()[0] == 255


def element_rects(prj: Project, layout: dict, drawing_width: int) -> list[list[float]]:
    """도면 위 꾸밈 요소(색 설명 상자, 제목, 설치 장비 목록)가 차지하는 사각형 [x0, y0, x1, y1]. 자동 배치가 그 밑에 표시를 놓지 않게
    피한다(2026-11-27: 색 설명 상자가 도면 왼쪽 위에 겹쳐 있어 외포장실 번호가 그 밑에 놓였다)."""
    from layout import element_boxes, elements_of
    try:
        return [[el["x"], el["y"], el["x"] + b["w"], el["y"] + b["h"]]
                for el, b in zip(elements_of(layout, drawing_width), element_boxes(prj, layout, drawing_width))]
    except (KeyError, TypeError, ValueError):
        return []


def _crowded_note(loc: str, n: int) -> str:
    return (f"'{loc}'은(는) 표시를 다 놓을 자리가 모자라 {n}개를 겹쳐 놓았습니다. 끌어서 옮기거나 '표시' 메뉴에서 크기를 줄이십시오")


def _dropped_note(loc: str, n: int) -> str:
    return (f"'{loc}'에는 자리가 없어 {n}대를 놓지 않았습니다. 표시 크기를 줄이거나 직접 끌어서 놓으십시오")


def plan_placements(prj: Project, layout: dict, rooms: list[dict], mapping: dict[str, int | None], image: Image.Image,
                    card: float, others: list[dict] | None = None, replace: bool = False, only: set | None = None) -> dict:
    """설치 위치별 남은 수량을 놓을 자리. {"placements": [{"eq", "kind", "x", "y", "location"}], "moves": [], "notes": [문장],
    "counts": {위치: 놓을 수}}. mapping: 설치 위치 -> rooms 번호(None 이면 놓지 않는다). card: 표시 크기(도면 화소).
    others: 다른 도면에 놓인 표시(수량은 모든 도면을 합쳐 센다).
    replace: 이미 놓인 표시도 설치 위치의 방 안으로 다시 놓는다(replace_placements, 2026-11-26 사용자 요청).
    only: 이 설비 식별자들만 놓는다(설비 정보에서 설치 위치 수량을 정하고 저장할 때, 2026-11-30 사용자 요청). replace 와 함께 쓰지 않는다."""
    if replace:
        return replace_placements(prj, layout, rooms, mapping, image, card, others)
    from layout import style_of
    from legend import legend_items
    placeable = {e.id for e in legend_items(prj) if e.cost_type == "HW"}
    items = layout.get("items") or []
    placed = Counter((it.get("eq"), it.get("kind")) for it in [*items, *(others or [])])
    total = {}
    for e in prj.hw_items:
        total[(e.id, "new")], total[(e.id, "existing")] = e.new_total, e.existing_total
    step = max(12.0, 1.4 * float(card))
    gap = point_gap(layout, card)
    taken = [(it["x"], it["y"]) for it in items if isinstance(it.get("x"), (int, float)) and isinstance(it.get("y"), (int, float))]
    avoid = element_rects(prj, layout, image.size[0])
    out, notes, counts = [], [], {}
    for loc in prj.columns:
        want = [(e, kind, (e.qty_new if kind == "new" else e.qty_existing).get(loc, 0))
                for e in prj.hw_items if e.id in placeable and (only is None or e.id in only) for kind in ("new", "existing")]
        want = [(e, kind, n) for e, kind, n in want if n > 0]
        if not want:
            continue
        i = mapping.get(loc)
        if i is None or not (0 <= i < len(rooms)):
            notes.append(f"도면에서 '{loc}'을(를) 찾지 못해 그 위치의 설비를 놓지 않았습니다")
            continue
        box, outline = rooms[i]["box"], rooms[i].get("outline")
        room, _, _ = room_region(image, box, outline)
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
        rep: dict = {}
        pts, found = room_points(image, box, len(need), step, gap, taken, avoid, rep, square=style_of(layout) == "photo", outline=outline,
                                 spill=False)
        if not found:
            notes.append(f"'{loc}'의 방 경계를 찾지 못해 장소 이름 둘레에 놓았습니다")
        if rep.get("crowded"):
            notes.append(_crowded_note(loc, rep["crowded"]))
        if rep.get("dropped"):
            notes.append(_dropped_note(loc, rep["dropped"]))
        for (e, kind), (x, y) in zip(need, pts):
            out.append({"eq": e.id, "kind": kind, "x": x, "y": y, "location": loc})
        counts[loc] = min(len(need), len(pts))
    none = [e.name for e in prj.hw_items if e.id in placeable and (e.qty_new.get(NO_PROCESS) or e.qty_existing.get(NO_PROCESS))]
    if none:
        notes.append("위치를 정하지 않은 수량은 놓지 않았습니다: " + ", ".join(none))
    return {"placements": out, "moves": [], "notes": notes, "counts": counts}



def _in_shape(x: float, y: float, poly) -> bool:
    """점이 다각형 [[x, y], ...] 안에 있는가(반직선 교차 수)."""
    hit = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def _shape_gap(x: float, y: float, poly) -> float:
    """점에서 다각형 둘레까지의 가장 짧은 거리."""
    best = math.inf
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return best


def preview_points(prj: Project, layout: dict, rooms: list[dict], mapping: dict[str, int | None], image: Image.Image,
                   card: float, eq_id: str | None, qty: dict, shapes: dict | None = None) -> dict:
    """설비 하나의 위치별 수량대로 이 도면에 있을 자리(2026-12-03 사용자 요청: 설치 위치별로 수량을 나누면 설비 정보 창의 도면에서도
    자동 배치해 어디 있는지 보이게 하고, 늘리거나 줄여 저장하면 도면에도 그대로 반영한다). 배치는 고치지 않고 계산만 한다.
    qty: {"new": {설치 위치: 수}, "existing": {...}}("-" 는 미정). eq_id: 설비 식별자(새 설비면 None).
    shapes: {설치 위치: 방 모양 다각형}(없으면 room_shape 로 구한다. 서버는 rooms_regions 의 것을 넘긴다).
    - 이 도면에 놓인 이 설비의 표시를 방 모양 안에 든 위치에 수량만큼 짝짓는다(설치 위치 순서). 짝지은 표시는 그대로 둔다(placed=True).
    - 방 안에 있는데 짝이 없는 표시는 넘치는 표시다(그 위치의 수량을 줄였다). '미정' 수량만큼은 남기고(사용자가 손으로 놓은 것일 수 있다)
      나머지는 excess(배치의 번호)로 돌려준다. 어느 방에도 들지 않은 표시는 그대로 둔다(location None).
    - 위치마다 짝지은 수가 수량보다 적으면 모자란 수만큼 자리를 정한다(placed=False). 자리는 plan_placements 와 같은 방식(room_points,
      같은 간격, 남는 표시·도면 요소를 피함)이다. 장소를 찾지 못한 위치는 놓지 않고 알린다.
    값: {"points": [{"kind", "x", "y", "location", "placed"}], "excess": [배치 번호], "notes": [문장]}."""
    from layout import style_of
    items = layout.get("items") or []
    num = lambda it: isinstance(it.get("x"), (int, float)) and isinstance(it.get("y"), (int, float))
    mine = [i for i, it in enumerate(items) if eq_id and it.get("eq") == eq_id and num(it)]
    want = {loc: [(kind, int((qty.get(kind) or {}).get(loc) or 0)) for kind in ("new", "existing")] for loc in prj.columns}
    found = {loc: mapping[loc] for loc in prj.columns if mapping.get(loc) is not None and 0 <= mapping[loc] < len(rooms)}
    if shapes is None:
        shapes = {loc: room_shape(image, rooms[i]["box"], rooms[i].get("outline")) for loc, i in found.items()} if mine else {}
    def rooms_of(x: float, y: float) -> list[str]:
        """표시가 든 위치들. 방 모양 밖이면 표시 크기(card) 안의 가장 가까운 방 하나(붐비는 방에서 장소 이름 둘레에 겹쳐 둔 표시가
        방 모양을 조금 벗어난다, 2026-12-03 화면 점검)."""
        ok = [loc for loc in found if len(shapes.get(loc) or []) >= 3]
        hit = [loc for loc in ok if _in_shape(x, y, shapes[loc])]
        if hit or not ok:
            return hit
        d, loc = min((_shape_gap(x, y, shapes[loc]), loc) for loc in ok)
        return [loc] if d <= float(card) else []
    where = {i: rooms_of(items[i]["x"], items[i]["y"]) for i in mine}
    loc_of: dict[int, str] = {}
    for loc in prj.columns:                          # 수량만큼 그 방에 든 표시와 짝짓는다
        for kind, n in want[loc]:
            for i in [i for i in mine if i not in loc_of and items[i].get("kind") == kind and loc in where[i]][:max(n, 0)]:
                loc_of[i] = loc
    spare = {kind: int((qty.get(kind) or {}).get(NO_PROCESS) or 0) for kind in ("new", "existing")}
    excess = []
    for i in mine:
        if i in loc_of or not where[i]:
            continue
        kind = items[i].get("kind")
        if spare.get(kind, 0) > 0:                   # 미정 수량만큼은 남긴다
            spare[kind] -= 1
        else:
            excess.append(i)
    gone = set(excess)
    out = [{"kind": items[i].get("kind"), "x": items[i]["x"], "y": items[i]["y"], "location": loc_of.get(i), "placed": True}
           for i in mine if i not in gone]
    step = max(12.0, 1.4 * float(card))
    gap = point_gap(layout, card)
    taken = [(it["x"], it["y"]) for i, it in enumerate(items) if num(it) and i not in gone]
    avoid = element_rects(prj, layout, image.size[0]) if found else []
    notes = []
    for loc in prj.columns:
        have = {kind: sum(1 for i, v in loc_of.items() if v == loc and items[i].get("kind") == kind) for kind in ("new", "existing")}
        need = [kind for kind, n in want[loc] for _ in range(max(0, n - have[kind]))]
        if not need:
            continue
        if loc not in found:
            notes.append(f"도면에서 '{loc}'을(를) 찾지 못해 그 위치의 설비를 놓지 않았습니다")
            continue
        box, outline = rooms[found[loc]]["box"], rooms[found[loc]].get("outline")
        rep: dict = {}
        pts, ok = room_points(image, box, len(need), step, gap, taken, avoid, rep, square=style_of(layout) == "photo", outline=outline,
                              spill=False)
        if not ok:
            notes.append(f"'{loc}'의 방 경계를 찾지 못해 장소 이름 둘레에 놓았습니다")
        if rep.get("crowded"):
            notes.append(_crowded_note(loc, rep["crowded"]))
        if rep.get("dropped"):
            notes.append(_dropped_note(loc, rep["dropped"]))
        out += [{"kind": kind, "x": x, "y": y, "location": loc, "placed": False} for kind, (x, y) in zip(need, pts)]
    return {"points": out, "excess": excess, "notes": notes}


def replace_placements(prj: Project, layout: dict, rooms: list[dict], mapping: dict[str, int | None], image: Image.Image,
                       card: float, others: list[dict] | None = None) -> dict:
    """설비 표의 설치 위치대로 이 도면의 표시를 다시 놓는다(2026-11-26 사용자 요청: 이미 다 놓였어도 "새로 놓을 수량이 없습니다"로
    끝내지 말고 다시 배치한다).

    - 설치 위치마다 그 위치의 수량만큼 자리(방 안, 장소 이름 가까이)를 정한다.
    - 이 도면에 이미 놓인 같은 설비·신규/기존 표시를 그 자리로 옮긴다(가까운 자리부터 짝지어 덜 움직인다). 카드 방식의 카드는
      제자리에 두고 설치 지점만 옮기며, 꺾이는 점은 지운다(지시선은 자동 경로).
    - 자리가 표시보다 많으면 새 표시를 놓고, 표시가 더 많으면 남는 표시는 그대로 두고 알린다.
    값: {"moves": [{"index", "x", "y", "location"}], "placements": [새 표시], "notes", "counts": {위치: 옮기거나 놓은 수}}."""
    from layout import style_of
    from legend import legend_items
    placeable = {e.id for e in legend_items(prj) if e.cost_type == "HW"}
    items = layout.get("items") or []
    step = point_step(layout, card)
    # 다른 설치 위치가 같은 방을 쓰면 이미 정한 자리를 피한다. 다시 놓지 않는 표시(설치 위치를 정하지 않은 설비 등)는 제자리에
    # 남으므로 그 자리도 피한다(2026-11-27: 풀잎라인 관제모니터 자리에 태블릿 PC 번호가 겹쳐 놓였다)
    moving = {(e.id, kind) for e in prj.hw_items if e.id in placeable for kind in ("new", "existing")
              if any((e.qty_new if kind == "new" else e.qty_existing).get(loc, 0) > 0 for loc in prj.columns)}
    taken: list = [(it["x"], it["y"]) for it in items if (it.get("eq"), it.get("kind")) not in moving and "x" in it and "y" in it]
    avoid = element_rects(prj, layout, image.size[0])
    slots: dict[tuple[str, str], list[tuple[float, float, str]]] = {}
    notes, counts = [], {}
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
        need = [(e, kind) for e, kind, n in want for _ in range(n)]
        rep: dict = {}
        pts, found = room_points(image, rooms[i]["box"], len(need), step, point_gap(layout, card), taken, avoid, rep,
                                 square=style_of(layout) == "photo", outline=rooms[i].get("outline"), spill=False)
        if not found:
            notes.append(f"'{loc}'의 방 경계를 찾지 못해 장소 이름 둘레에 놓았습니다")
        if rep.get("crowded"):
            notes.append(_crowded_note(loc, rep["crowded"]))
        if rep.get("dropped"):
            notes.append(_dropped_note(loc, rep["dropped"]))
        for (e, kind), (x, y) in zip(need, pts):
            slots.setdefault((e.id, kind), []).append((x, y, loc))
        counts[loc] = min(len(need), len(pts))
    moves, out, extra = [], [], []
    for key, free in slots.items():
        mine = [i for i, it in enumerate(items) if (it.get("eq"), it.get("kind")) == key]
        pairs = sorted(((x - items[i].get("x", 0)) ** 2 + (y - items[i].get("y", 0)) ** 2, i, k)
                       for i in mine for k, (x, y, _) in enumerate(free))
        used_i, used_k = set(), set()
        for _, i, k in pairs:                       # 가까운 짝부터(덜 움직인다)
            if i in used_i or k in used_k:
                continue
            used_i.add(i)
            used_k.add(k)
            x, y, loc = free[k]
            moves.append({"index": i, "x": x, "y": y, "location": loc})
        for k, (x, y, loc) in enumerate(free):
            if k not in used_k:
                out.append({"eq": key[0], "kind": key[1], "x": x, "y": y, "location": loc})
        left = [i for i in mine if i not in used_i]
        if left:
            name = next((e.name for e in prj.hw_items if e.id == key[0]), key[0])
            extra.append(f"{name}({'신규' if key[1] == 'new' else '기존'}) {len(left)}개")
    # 수량보다 많이 놓여 그대로 두는 표시가 다른 표시와 같은 자리(완전히 겹침)면 비켜 둔다(2026-11-30 사용자 요청: 같은 설비가 같은 자리에
    # 완전히 겹쳐 남았다. 화면에는 한 대로 보였다). 옮긴 자리·새 자리·그대로 둔 자리를 모두 피한다
    moved = {m["index"] for m in moves}
    final = [(m["x"], m["y"]) for m in moves] + [(p["x"], p["y"]) for p in out]
    final += [(it["x"], it["y"]) for i, it in enumerate(items) if i not in moved and "x" in it and "y" in it]
    gap = point_gap(layout, card)
    for i, it in enumerate(items):
        if i in moved or (it.get("eq"), it.get("kind")) not in slots or "x" not in it or "y" not in it:
            continue
        rest = list(final)
        rest.remove((it["x"], it["y"]))
        if any((it["x"] - a) ** 2 + (it["y"] - b) ** 2 < (gap * 0.5) ** 2 for a, b in rest):
            x, y = free_near((it["x"], it["y"]), rest, gap * 0.5)
            moves.append({"index": i, "x": x, "y": y, "location": ""})
            moved.add(i)
            final.remove((it["x"], it["y"]))
            final.append((x, y))
    if extra:
        notes.append("설치 위치의 수량보다 많이 놓인 표시는 그대로 두었습니다(같은 자리에 겹친 것은 옆으로 비켰습니다): " + ", ".join(extra))
    elsewhere = sorted({it.get("eq") for it in (others or []) if (it.get("eq"), it.get("kind")) in slots})
    if elsewhere:
        names = [e.name for e in prj.hw_items if e.id in elsewhere]
        notes.append("다른 도면에도 놓인 설비입니다. 두 도면을 합친 수량을 확인하십시오: " + ", ".join(names))
    none = [e.name for e in prj.hw_items if e.id in placeable and (e.qty_new.get(NO_PROCESS) or e.qty_existing.get(NO_PROCESS))]
    if none:
        notes.append("위치를 정하지 않은 수량은 놓지 않았습니다: " + ", ".join(none))
    moves.sort(key=lambda m: m["index"])
    r = {"placements": out, "moves": moves, "notes": notes, "counts": counts}
    from layout import style_of
    if style_of(layout) == "card" and (moves or out):
        # 지점을 옮길 때 장소 이름 글자와 도면 요소(색 설명 상자 등, 2026-11-27: 카드 방식에서 지점이 그 위로 옮겨졌다)는 피한다
        r["labels"] = [x["box"] for x in rooms if isinstance(x.get("box"), list)] + avoid
        tidy_cards(prj, layout, image, card, r)
        r.pop("labels", None)
    return r


def point_step(layout: dict, card: float) -> float:
    """방 안에 지점을 놓는 간격. 번호+사진(photo)은 카드가 지점에 그려지므로 카드보다 넓게, 번호 표시(dot)와 카드 방식(card)은
    지점에 작은 표시만 그려지므로(카드는 도면 밖으로 정돈한다) 그 표시 크기에 맞춘다. 전에는 늘 카드 크기로 띄워 작은 방(풀잎라인
    사무실·외포장실)에 자리가 모자라 방 밖이나 한 점 둘레에 겹쳐 놓였다(2026-11-26)."""
    from layout import CARD, DOT_R, style_of
    if style_of(layout) == "photo":
        return max(12.0, 1.4 * float(card))
    return max(8.0, 2.6 * DOT_R * float(card) / CARD)


def point_gap(layout: dict, card: float) -> float:
    """방 안 표시끼리 떨어질 최소 거리(가운데 사이): 표시가 겹치지 않는 거리에 조금 여유를 둔다. 번호 표시와 카드 방식은 번호 원 지름,
    번호+사진은 카드 한 변. 카드 방식도 번호 원 지름을 쓴다(2026-11-27 사용자 요청: 카드 방식으로 배치한 뒤 번호 표시로 바꾸면
    위치점 간격(작은 점 크기)이 좁아 번호가 겹쳤다)."""
    from layout import CARD, DOT_R, style_of
    u = float(card) / CARD
    size = float(card) if style_of(layout) == "photo" else 2 * DOT_R * u
    return max(6.0, size * 1.15)


def room_fit(prj: Project, layout: dict, rooms: list[dict], mapping: dict[str, int | None], image: Image.Image) -> float | None:
    """설치 위치별 수량이 맞춘 방 안에 서로 겹치지 않고 글자도 덮지 않게 들어가는 가장 큰 표시 지름(도면 화소, layout.marker_size 기준).
    2026-11-27 사용자 요청: 방 크기에 맞춰 표시 크기를 정하고, 사용자가 크기를 바꿔도 '자동'이 이 크기로 돌아오게 한다(layout.auto_card).
    도면 너비에 비례한 기본 크기의 표시가 모든 방에 들어가면 그 지름을, 아니면 방마다 이분 탐색으로 들어가는 지름을 찾아 가장 작은 값을
    돌려준다. 같은 방을 쓰는 설치 위치는 수량을 합친다. 놓을 방이 하나도 없으면 None."""
    from layout import CARD_MIN, base_card, marker_size, style_of
    from legend import legend_items
    placeable = {e.id for e in legend_items(prj) if e.cost_type == "HW"}
    need: dict[int, int] = {}
    for loc in prj.columns:
        i = mapping.get(loc)
        if i is None or not (0 <= i < len(rooms)):
            continue
        n = sum((e.qty_new.get(loc, 0) + e.qty_existing.get(loc, 0)) for e in prj.hw_items if e.id in placeable)
        if n > 0:
            need[i] = need.get(i, 0) + n
    if not need:
        return None
    style = style_of(layout)
    avoid = element_rects(prj, layout, image.size[0])
    best = marker_size(style, base_card(image.size[0]))
    floor = marker_size(style, CARD_MIN) * 0.5             # 이보다 작게 찾지 않는다(크기는 CARD_MIN 에서 멈춘다)

    def fits(rm: dict, n: int, m: float) -> bool:
        rep: dict = {}
        room_points(image, rm["box"], n, 1.35 * m, m * 1.15, [], avoid, rep, strict=True, square=style == "photo", outline=rm.get("outline"))
        return rep.get("short", n) == 0

    for i, n in sorted(need.items(), key=lambda kv: -kv[1]):
        rm = rooms[i]
        if fits(rm, n, best):
            continue
        lo, hi = floor, best
        if not fits(rm, n, lo):
            best = lo
            continue
        for _ in range(6):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fits(rm, n, mid) else (lo, mid)
        best = lo
    return round(best, 1)


def tidy_cards(prj: Project, layout: dict, image: Image.Image, card: float, r: dict) -> None:
    """카드 방식이면 다시 놓은 뒤의 모든 표시(옮긴 것, 그대로 둔 것, 새것)의 카드를 정돈한다(card_arrange.arrange, 2026-11-26 사용자
    요청: 카드가 지점과 멀고 줄이 맞지 않으며 지시선이 벽을 많이 지났다). r 의 moves 를 모든 기존 표시로 넓히고 카드 가운데·꺾는 점을
    붙인다. 카드와 겹치는 도면 요소(설치 장비 목록 등)는 카드 줄 밖으로 비킨다(r["elements"])."""
    from card_arrange import arrange
    from layout import element_boxes, elements_of
    items = [dict(it) for it in layout.get("items") or []]
    for m in r["moves"]:
        items[m["index"]].update(x=m["x"], y=m["y"])
    every = items + [dict(p) for p in r["placements"]]
    keep = [i for i, it in enumerate(every) if not it.get("nocard")]
    fixed = [(it["x"], it["y"]) for i, it in enumerate(every) if i not in keep]      # 사진을 숨긴 표시: 옮기지 않고 피한다
    done = arrange(image, [(every[i]["x"], every[i]["y"]) for i in keep], card, r.get("labels") or (),
                   spacing=point_gap(layout, card), others=fixed)
    for i, d in zip(keep, done):
        every[i].update(d)
    n = len(items)
    r["moves"] = [{"index": i, **{k: every[i][k] for k in ("x", "y")},
                   **({k: every[i][k] for k in ("cx", "cy", "bends")} if i in keep else {})} for i in range(n)]
    for j, p in enumerate(r["placements"]):
        if n + j in keep:
            p.update({k: every[n + j][k] for k in ("cx", "cy", "bends")})
    width = image.size[0]
    els = [dict(e) for e in elements_of(layout, width)]
    sizes = element_boxes(prj, layout, width)
    boxes = [(it["cx"] - card / 2, it["cy"] - card / 2, it["cx"] + card / 2, it["cy"] + card / 2) for it in every if "cx" in it]
    if not boxes:
        return
    mid = image.size[1] / 2
    moved = False
    for el, sz in zip(els, sizes):
        x0, y0 = el["x"], el["y"]
        hit = [b for b in boxes if b[0] < x0 + sz["w"] and x0 < b[2] and b[1] < y0 + sz["h"] and y0 < b[3]]
        if not hit:
            continue
        gap = card * 0.4
        if y0 + sz["h"] / 2 >= mid:                       # 도면 아래쪽 요소: 카드 줄 아래로
            el["y"] = round(max(b[3] for b in boxes if b[3] > y0 - card) + gap)
        else:                                             # 위쪽 요소: 카드 줄 위로
            el["y"] = round(min(b[1] for b in boxes if b[1] < y0 + sz["h"] + card) - gap - sz["h"])
        moved = True
    if moved:
        r["elements"] = els
