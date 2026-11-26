"""설치 위치도 카드 정돈: 카드를 도면 바깥의 가까운 변에 한 줄로 놓고, 지시선이 벽을 덜 지나게 꺾는다(2026-11-26 사용자 요청).

사용자가 손으로 정리한 풀잎라인 설치 위치도가 기준이다(docs/location_table.md 4.6).
- 카드: 설치 지점마다 도면의 네 변(위·오른쪽·아래·왼쪽) 가운데, 지점에서 그 변 밖까지 곧게 나갈 때 지나는 벽이 적고 가까운 변을 고른다.
  변마다 카드를 한 줄(위·아래는 같은 높이, 왼쪽·오른쪽은 같은 가로 위치)에 두고, 지점의 순서대로 겹치지 않게 벌린다.
- 지점: 카드와 같은 세로줄(위·아래 변)이나 가로줄(왼쪽·오른쪽 변)로 옮길 수 있으면(같은 방 안에서 벽을 지나지 않고, 다른 지점과
  겹치지 않으면) 옮겨 지시선을 곧게 만든다.
- 지시선: 곧게 닿지 않으면 한 번 꺾어 가는 길(카드에서 나와 꺾는 높이 m, 다시 지점으로) 가운데 벽을 가장 적게 지나는 m 을 고른다.
  같으면 지점 가까이(지점이 있는 방 안)에서 꺾어 도면 바깥 여백에 가로선이 몰리지 않게 한다. 다른 지시선과 같은 줄에 겹치는 길은 피한다.
벽: 도면 그림의 어두운 화소(LIGHT 보다 어두움) 가운데 가로나 세로로 길게 이어진 것(WALL_RUN 이상). 장소 이름 글자는 획이 짧아
벽으로 세지 않는다(세면 글자 획마다 벽을 지나는 것으로 보아 엉뚱한 변을 골랐다). 지점을 옮길 때는 글자 위에도 놓지 않는다.
"""
from __future__ import annotations

from PIL import Image

LIGHT = 170
WORK_MAX = 1000
WALL_RUN = 0.04          # 벽으로 보는 어두운 줄의 최소 길이(도면 긴 변에 대한 비율)
SIDES = ("top", "right", "bottom", "left")


class Walls:
    """도면 그림의 벽 판정(줄인 흑백 그림으로 센다)."""

    def __init__(self, image: Image.Image):
        W, H = image.size
        self.k = min(1.0, WORK_MAX / max(W, H))
        rgba = image.convert("RGBA")
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, mask=rgba.split()[3])
        g = flat.convert("L")
        if self.k < 1:
            g = g.resize((max(1, round(W * self.k)), max(1, round(H * self.k))), Image.BILINEAR)
        self.dark = g.point(lambda v: 255 if v < LIGHT else 0)
        self.px = self.dark.load()
        self.w, self.h = self.dark.size
        self.wall = self._walls(max(6, int(max(self.w, self.h) * WALL_RUN)))
        bb = self.dark.getbbox() or (0, 0, self.w, self.h)
        self.box = [bb[0] / self.k, bb[1] / self.k, bb[2] / self.k, bb[3] / self.k]   # 도면 내용의 범위(원래 좌표)

    def _walls(self, run: int) -> list[bytearray]:
        """가로·세로로 run 화소 이상 이어진 어두운 화소(벽)의 표(행마다 bytearray)."""
        w, h, px = self.w, self.h, self.px
        wall = [bytearray(w) for _ in range(h)]
        for y in range(h):
            x = 0
            while x < w:
                if px[x, y] == 255:
                    s = x
                    while x < w and px[x, y] == 255:
                        x += 1
                    if x - s >= run:
                        wall[y][s:x] = bytes([1]) * (x - s)
                else:
                    x += 1
        for x in range(w):
            y = 0
            while y < h:
                if px[x, y] == 255:
                    s = y
                    while y < h and px[x, y] == 255:
                        y += 1
                    if y - s >= run:
                        for yy in range(s, y):
                            wall[yy][x] = 1
                else:
                    y += 1
        return wall

    def is_wall(self, x: float, y: float) -> bool:
        px, py = int(x * self.k), int(y * self.k)
        return 0 <= px < self.w and 0 <= py < self.h and self.wall[py][px] == 1

    def is_dark(self, x: float, y: float) -> bool:
        px, py = int(x * self.k), int(y * self.k)
        return 0 <= px < self.w and 0 <= py < self.h and self.px[px, py] == 255

    def crossings(self, p0, p1) -> int:
        """곧은 선분이 지나는 벽(길게 이어진 어두운 줄) 수."""
        (x0, y0), (x1, y1) = p0, p1
        n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) * self.k))
        count, inside = 0, False
        for i in range(n + 1):
            t = i / n
            d = self.is_wall(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            if d and not inside:
                count += 1
            inside = d
        return count

    def clear(self, x: float, y: float, r: float) -> bool:
        return not any(self.is_dark(x + dx, y + dy) for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r)))


def _spread(want: list[float], gap: float, lo: float, hi: float) -> list[float]:
    """1차원 자리 벌리기: 순서를 지키며 서로 gap 이상 떨어지게, 원하는 자리에서 덜 움직이게(앞뒤로 두 번 민다)."""
    pos = list(want)
    for i in range(1, len(pos)):
        pos[i] = max(pos[i], pos[i - 1] + gap)
    if pos and pos[-1] > hi:
        pos[-1] = hi
        for i in range(len(pos) - 2, -1, -1):
            pos[i] = min(pos[i], pos[i + 1] - gap)
    if pos and pos[0] < lo:
        pos[0] = lo
        for i in range(1, len(pos)):
            pos[i] = max(pos[i], pos[i - 1] + gap)
    return pos


def walls_of(image: Image.Image) -> Walls:
    """같은 그림의 벽 판정은 한 번만 만든다(장소마다 부르므로)."""
    key = (id(image), image.size)
    if _CACHE.get("key") != key:
        _CACHE.update(key=key, walls=Walls(image))
    return _CACHE["walls"]


_CACHE: dict = {}


def _intersect(a, b) -> bool:
    """가로·세로 선분 두 개가 끝점이 아닌 곳에서 엇갈리는가(지시선끼리 엇갈림)."""
    (ax0, ay0), (ax1, ay1) = a
    (bx0, by0), (bx1, by1) = b
    a_h, b_h = abs(ay0 - ay1) < 0.5, abs(by0 - by1) < 0.5
    if a_h == b_h:
        return False
    h, v = (a, b) if a_h else (b, a)
    (hx0, hy), (hx1, _) = h
    (vx, vy0), (_, vy1) = v
    lo, hi = sorted((hx0, hx1))
    vlo, vhi = sorted((vy0, vy1))
    return lo + 0.5 < vx < hi - 0.5 and vlo + 0.5 < hy < vhi - 0.5


def arrange(image: Image.Image, points: list[tuple[float, float]], card: float, avoid=()) -> list[dict]:
    """설치 지점마다 {"x", "y"(옮겼을 수 있음), "cx", "cy"(카드 가운데), "bends"(꺾는 점, 곧으면 [])}.
    avoid: 지점을 옮길 때 피할 사각형(장소 이름 글자 자리 등, 원래 좌표 [x0, y0, x1, y1])."""
    if not points:
        return []
    wl = walls_of(image)
    x0, y0, x1, y1 = wl.box
    out_gap = card * 0.9                                   # 도면 끝과 카드 사이
    gap = card * 1.35                                      # 같은 변의 카드 사이(가운데 사이 거리)
    pts = [list(map(float, p)) for p in points]

    def edge_point(p, side):
        x, y = p
        return {"top": (x, y0 - 1), "bottom": (x, y1 + 1), "left": (x0 - 1, y), "right": (x1 + 1, y)}[side]

    def dist(p, side):
        x, y = p
        return {"top": y - y0, "bottom": y1 - y, "left": x - x0, "right": x1 - x}[side]

    base = {i: {s: wl.crossings(p, edge_point(p, s)) * card * 2.5 + dist(p, s) for s in SIDES} for i, p in enumerate(pts)}
    side_of: dict[int, str] = {}
    # 벽을 적게 지나고 가까운 변. 한 변에 카드가 몰리면(그 자리 둘레에 이미 카드가 있으면) 다음으로 좋은 변을 쓴다.
    # 고르기 쉬운 지점(가장 좋은 변과 다음 변의 차이가 큰 것)부터 정한다
    order = sorted(base, key=lambda i: -(sorted(base[i].values())[1] - min(base[i].values())))
    for i in order:
        p = pts[i]

        def crowd(s):
            horiz = s in ("top", "bottom")
            c = p[0] if horiz else p[1]
            return sum(1 for j, sj in side_of.items() if sj == s and abs((pts[j][0] if horiz else pts[j][1]) - c) < gap * 1.5)
        side_of[i] = min(SIDES, key=lambda s: base[i][s] + crowd(s) * card * 1.2)
    res: list = [None] * len(pts)
    for s in SIDES:
        idx = [i for i in range(len(pts)) if side_of[i] == s]
        if not idx:
            continue
        horiz = s in ("top", "bottom")
        idx.sort(key=lambda i: pts[i][0] if horiz else pts[i][1])
        want = [pts[i][0] if horiz else pts[i][1] for i in idx]
        lo, hi = ((x0 - card, x1 + card) if horiz else (y0 - card, y1 + card))
        pos = _spread(want, gap, lo, hi)
        line = {"top": y0 - out_gap - card / 2, "bottom": y1 + out_gap + card / 2,
                "left": x0 - out_gap - card / 2, "right": x1 + out_gap + card / 2}[s]
        for i, v in zip(idx, pos):
            res[i] = {"side": s, "cx": round(v) if horiz else round(line), "cy": round(line) if horiz else round(v)}
    # 지점을 카드 줄에 맞춘다: 카드의 세로줄(위·아래 변)이나 가로줄(왼쪽·오른쪽 변) 위로, 같은 방 안에서(벽을 지나지 않고)
    # 장소 이름 글자와 다른 지점을 피해, 가장 덜 움직이는 자리로 옮긴다. 옮길 수 없으면 그대로 두고 지시선을 꺾는다
    near = card * 0.6
    half = card * 0.3
    for i, p in enumerate(pts):
        r = res[i]
        horiz = r["side"] in ("top", "bottom")
        best = None
        for d in sorted({0.0, *[k * card * 0.25 * sg for k in range(1, 9) for sg in (1, -1)]}, key=abs):
            tx, ty = (r["cx"], p[1] + d) if horiz else (p[0] + d, r["cy"])
            if (tx, ty) == tuple(p):
                best = (tx, ty)
                break
            on_label = any(b[0] - half < tx < b[2] + half and b[1] - half < ty < b[3] + half for b in avoid)
            if on_label or not wl.clear(tx, ty, card * 0.22) or wl.crossings(p, (tx, ty))                     or any(j != i and (pts[j][0] - tx) ** 2 + (pts[j][1] - ty) ** 2 < near ** 2 for j in range(len(pts))):
                continue
            best = (tx, ty)
            break
        if best is not None:
            p[0], p[1] = best
    # 지시선: 곧지 않으면 한 번 꺾는 자리 m 을 고른다. 벽을 적게, 다른 지시선과 엇갈리지 않게, 같은 줄에 겹치지 않게,
    # 같으면 지점 가까이(지점이 있는 방 안)에서 꺾는다. 곧은 지시선부터 정하고, 꺾는 것은 가로 길이가 짧은 것부터 정한다
    segs_done: list[tuple[tuple[float, float], tuple[float, float]]] = []
    runs: list[tuple[bool, float, float, float]] = []      # (가로선인가, 줄 좌표, 시작, 끝)

    def straight(i):
        r, (x, y) = res[i], pts[i]
        return abs(r["cx"] - x) < 0.5 if r["side"] in ("top", "bottom") else abs(r["cy"] - y) < 0.5

    for i in range(len(pts)):
        if straight(i):
            res[i]["bends"] = []
            segs_done.append(((res[i]["cx"], res[i]["cy"]), tuple(pts[i])))
    rest = sorted((i for i in range(len(pts)) if not straight(i)),
                  key=lambda i: abs(res[i]["cx"] - pts[i][0]) + abs(res[i]["cy"] - pts[i][1]))
    for i in rest:
        r = res[i]
        x, y = pts[i]
        cx, cy = r["cx"], r["cy"]
        horiz = r["side"] in ("top", "bottom")
        start = (cy + (card / 2 if r["side"] == "top" else -card / 2)) if horiz else (cx + (card / 2 if r["side"] == "left" else -card / 2))
        end = y if horiz else x
        step = max(4.0, card / 6)
        cands, m = [], start
        sign = 1 if end > start else -1
        while (end - m) * sign > card * 0.3:
            m += step * sign
            cands.append(m)
        best, best_cost, best_segs = None, None, None
        for k, m in enumerate(cands):
            if horiz:
                segs = [((cx, cy), (cx, m)), ((cx, m), (x, m)), ((x, m), (x, y))]
                lo_, hi_ = sorted((cx, x))
                clash = sum(1 for h, c, a, b in runs if h and abs(c - m) < card * 0.25 and a < hi_ and lo_ < b)
            else:
                segs = [((cx, cy), (m, cy)), ((m, cy), (m, y)), ((m, y), (x, y))]
                lo_, hi_ = sorted((cy, y))
                clash = sum(1 for h, c, a, b in runs if not h and abs(c - m) < card * 0.25 and a < hi_ and lo_ < b)
            cross = sum(1 for a in segs for b in segs_done if _intersect(a, b))
            walls = sum(wl.crossings(a, b) for a, b in segs[1:]) + wl.crossings(((cx, start) if horiz else (start, cy)), segs[0][1])
            cost = walls * 1000 + cross * 400 + clash * 300 + (len(cands) - k)
            if best_cost is None or cost < best_cost:
                best, best_cost, best_segs = m, cost, segs
        if best is None:
            r["bends"] = []
            segs_done.append(((cx, cy), (x, y)))
            continue
        segs_done.extend(best_segs)
        if horiz:
            r["bends"] = [[round(cx), round(best)], [round(x), round(best)]]
            runs.append((True, best, *sorted((cx, x))))
        else:
            r["bends"] = [[round(best), round(cy)], [round(best), round(y)]]
            runs.append((False, best, *sorted((cy, y))))
    for i, r in enumerate(res):
        r["x"], r["y"] = round(pts[i][0]), round(pts[i][1])
    return [{"x": r["x"], "y": r["y"], "cx": r["cx"], "cy": r["cy"], "bends": r["bends"]} for r in res]
