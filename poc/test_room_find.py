"""도면에서 장소 찾기와 설치 위치별 자동 배치 테스트(room_find.py, 2026-11-25 docs/location_table.md).
실제 Claude 는 부르지 않는다(CLAUDE.md 자료 취급: 장소 찾기는 사용자가 화면에서 누를 때만 보낸다).

실행: python -m unittest test_room_find   (poc 폴더에서)
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

from equipment import Equipment, Project
from test_review import FakePopen, cli_output, tool_event

ROOM_A, ROOM_B = (20, 20, 280, 380), (300, 20, 580, 380)          # 벽(선)으로 둘러싼 두 방
LABEL_A, LABEL_B = [120, 40, 180, 60], [400, 40, 480, 60]          # 장소 이름 글자 자리


def drawing(path: Path) -> None:
    """두 방과 이름 글자(검은 덩어리)가 있는 600x400 평면도."""
    im = Image.new("RGB", (600, 400), "white")
    d = ImageDraw.Draw(im)
    for r in (ROOM_A, ROOM_B):
        d.rectangle(r, outline="black", width=3)
    for b in (LABEL_A, LABEL_B):
        for x in range(b[0] + 2, b[2] - 2, 12):
            d.rectangle([x, b[1] + 3, x + 7, b[3] - 3], fill="black")
    im.save(path)


def rooms() -> list[dict]:
    return [{"text": "세척실", "box": LABEL_A, "match": ""}, {"text": "포장 실", "box": LABEL_B, "match": ""}]


def inside(p, r) -> bool:
    return r[0] < p[0] < r[2] and r[1] < p[1] < r[3]


class TestRoomFind(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        drawing(self.dir / "drawing.png")
        self.prj = Project("시험", "사업", ["입고"], [
            Equipment("col", "데이터 수집장치", unit_price=1000, qty_new={"세척실": 2, "포장실": 1}, qty_existing={"사무실": 1}),
            Equipment("tab", "태블릿 PC", unit_price=500, qty_new={"포장실": 1}),
            Equipment("pc", "PC", qty_existing={"-": 1})], locations=["세척실", "포장실", "사무실"])
        self.prj.base_dir = self.dir

    def tearDown(self):
        self._tmp.cleanup()

    def test_match_by_claude_then_spacing_then_containing(self):
        from room_find import match_rooms
        found = rooms() + [{"text": "1층 사무실(본관)", "box": [1, 1, 5, 5], "match": ""}]
        self.assertEqual(match_rooms(["세척실", "포장실", "사무실"], found), {"세척실": 0, "포장실": 1, "사무실": 2})
        found[2]["match"] = "세척실"                                   # Claude 가 맞춘 것이 먼저다
        self.assertEqual(match_rooms(["세척실", "포장실"], found)["세척실"], 2)
        self.assertEqual(match_rooms(["창고"], found), {})

    def test_room_region_follows_walls_and_open_room_falls_back(self):
        from room_find import room_region
        with Image.open(self.dir / "drawing.png") as im:
            box, mask, _ = room_region(im, LABEL_A)
            self.assertIsNotNone(mask)
            self.assertTrue(all(abs(a - b) <= 6 for a, b in zip(box, ROOM_A)), box)
            open_im = Image.new("RGB", (600, 400), "white")              # 벽이 없으면 이름 둘레의 사각형
            box, mask, _ = room_region(open_im, LABEL_A)
            self.assertIsNone(mask)
            self.assertTrue(box[0] < LABEL_A[0] and box[2] > LABEL_A[2] and box[3] - box[1] < 400)

    def test_plan_placements_counts_rooms_and_totals(self):
        from room_find import match_rooms, plan_placements
        lay = {"drawing": "drawing.png", "items": [{"eq": "col", "kind": "new", "x": 350, "y": 200}]}   # 포장실에 이미 하나
        found = rooms()
        with Image.open(self.dir / "drawing.png") as im:
            r = plan_placements(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20)
        got = [(p["eq"], p["kind"], p["location"]) for p in r["placements"]]
        # 데이터 수집장치 신규: 세척실 2개를 놓고, 포장실은 이미 놓인 것이 있어 놓지 않는다(전체 3대를 넘지 않는다)
        self.assertEqual(sorted(got), [("col", "new", "세척실"), ("col", "new", "세척실"), ("tab", "new", "포장실")])
        for p in r["placements"]:
            room, label = (ROOM_A, LABEL_A) if p["location"] == "세척실" else (ROOM_B, LABEL_B)
            self.assertTrue(inside((p["x"], p["y"]), room) and not inside((p["x"], p["y"]), label), p)
        pts = [(p["x"], p["y"]) for p in r["placements"] if p["location"] == "세척실"]
        self.assertNotEqual(pts[0], pts[1])
        self.assertEqual(r["counts"], {"세척실": 2, "포장실": 1})
        self.assertIn("도면에서 '사무실'을(를) 찾지 못해 그 위치의 설비를 놓지 않았습니다", r["notes"])
        self.assertTrue(any("위치를 정하지 않은 수량" in n and "PC" in n for n in r["notes"]))
        others = [{"eq": "tab", "kind": "new", "x": 1, "y": 1}]               # 다른 도면에 놓인 것도 센다
        with Image.open(self.dir / "drawing.png") as im:
            r2 = plan_placements(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, others)
        self.assertNotIn("tab", [p["eq"] for p in r2["placements"]])

    def test_replace_moves_placed_items_into_rooms(self):
        """이미 다 놓였어도 다시 배치한다(2026-11-26 사용자 요청: 전에는 "새로 놓을 수량이 없습니다"로 끝났다).
        놓인 표시는 설치 위치의 방 안으로 옮기고, 모자라면 새로 놓고, 수량보다 많은 표시는 그대로 두고 알린다."""
        from room_find import match_rooms, plan_placements
        lay = {"drawing": "drawing.png", "items": [
            {"eq": "col", "kind": "new", "x": 590, "y": 390}, {"eq": "col", "kind": "new", "x": 5, "y": 5},
            {"eq": "col", "kind": "new", "x": 300, "y": 395}, {"eq": "tab", "kind": "new", "x": 10, "y": 395},
            {"eq": "tab", "kind": "new", "x": 12, "y": 395}]}                  # 모두 방 밖, 태블릿은 수량(1)보다 하나 많다
        found = rooms()
        with Image.open(self.dir / "drawing.png") as im:
            old = plan_placements(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20)
            r = plan_placements(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, replace=True)
        self.assertEqual(old["placements"], [])                                # 전에는 놓을 것이 없었다
        idx = [m["index"] for m in r["moves"]]
        self.assertEqual((idx[:3], len(idx)), ([0, 1, 2], 4))                    # 수집장치 3개와 태블릿 1개(자리에 더 가까운 것)를 옮긴다
        for m in r["moves"]:
            room = ROOM_A if m["location"] == "세척실" else ROOM_B
            self.assertTrue(inside((m["x"], m["y"]), room), m)
        self.assertEqual(sorted(m["location"] for m in r["moves"]), ["세척실", "세척실", "포장실", "포장실"])
        self.assertEqual(r["placements"], [])
        self.assertTrue(any("수량보다 많이 놓인" in n and "태블릿 PC" in n for n in r["notes"]))
        lay["items"] = lay["items"][:1]                                          # 하나만 놓였으면 나머지는 새로 놓는다
        with Image.open(self.dir / "drawing.png") as im:
            r = plan_placements(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, replace=True)
        self.assertEqual((len(r["moves"]), len(r["placements"])), (1, 3))

    def test_find_rooms_saves_cache_per_drawing(self):
        from room_find import cached_rooms, find_rooms
        calls = []

        def runner(path, names, progress=None):
            calls.append(names)
            return rooms()
        self.assertIsNone(cached_rooms(self.dir, self.dir / "drawing.png"))
        entry = find_rooms(self.dir, self.dir / "drawing.png", self.prj.columns, runner=runner)
        self.assertEqual((entry["size"], entry["rooms"][0]["text"], calls), ([600, 400], "세척실", [["세척실", "포장실", "사무실"]]))
        self.assertEqual(cached_rooms(self.dir, self.dir / "drawing.png")["rooms"], rooms())
        Image.new("RGB", (600, 400), "white").save(self.dir / "drawing.png")    # 그림이 바뀌면 찾아 둔 것이 없다
        self.assertIsNone(cached_rooms(self.dir, self.dir / "drawing.png"))

    def test_cli_sends_reduced_drawing_and_scales_boxes_back(self):
        from room_find import SCHEMA, SEND_MAX, call_rooms
        big = self.dir / "big.png"
        Image.new("RGBA", (3136, 2000), (255, 255, 255, 0)).save(big)       # 긴 변이 SEND_MAX 의 두 배
        sizes = []

        class Run(FakePopen):
            def __call__(self, cmd, **kw):
                with Image.open(Path(kw["cwd"]) / "drawing.png") as im:
                    sizes.append(im.size)
                return super().__call__(cmd, **kw)
        run = Run([tool_event("Read", file_path="C:/임시/drawing.png"),
                   cli_output({"rooms": [{"text": "세척실", "box": [10, 10, 50, 30], "match": "세척실"},
                                         {"text": "", "box": [1, 1, 2, 2], "match": ""}]})])
        steps = []
        with mock.patch.dict(os.environ, {"CLAUDE_CLI": sys.executable, "ANTHROPIC_API_KEY": "sk-ant-시험값"}):
            got = call_rooms(big, ["세척실"], popen=run, progress=steps.append)
        self.assertEqual(sizes, [(SEND_MAX, 1000)])                       # 줄여서 보낸다
        self.assertEqual(got, [{"text": "세척실", "box": [20, 20, 100, 60], "match": "세척실"}])   # 원래 크기로 되돌린다(빈 이름은 버림)
        cmd = run.cmd
        self.assertEqual(cmd[cmd.index("--tools") + 1], "Read")
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), SCHEMA)
        self.assertIn("--no-session-persistence", cmd)
        self.assertNotIn("ANTHROPIC_API_KEY", run.kw["env"])            # API 키가 넘어가면 API 로 과금된다
        self.assertIn("세척실", run.input)
        self.assertIn("Claude Code가 도면을 읽는 중", steps)

    def test_cli_failure_is_reported(self):
        from room_find import RoomError, call_rooms
        with mock.patch.dict(os.environ, {"CLAUDE_CLI": sys.executable}):
            with self.assertRaises(RoomError) as cm:
                call_rooms(self.dir / "drawing.png", ["세척실"], popen=FakePopen([cli_output({"rooms": []}, is_error=True,
                                                                                            result="Please log in")]))
        self.assertIn("로그인", str(cm.exception))


class TestCardArrange(unittest.TestCase):
    """카드 정돈(card_arrange.py, 2026-11-26 사용자 요청: 카드가 지점과 멀고, 줄이 맞지 않고, 지시선이 벽을 많이 지났다).
    사용자가 손으로 정리한 풀잎라인 설치 위치도처럼 카드는 도면 밖 변마다 한 줄, 지시선은 곧게 또는 벽을 덜 지나게."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        drawing(self.dir / "drawing.png")
        self.im = Image.open(self.dir / "drawing.png")

    def tearDown(self):
        self.im.close()
        self._tmp.cleanup()

    def test_cards_outside_aligned_and_not_overlapping(self):
        from card_arrange import Walls, arrange
        pts = [(60, 60), (100, 70), (240, 300), (320, 80), (560, 200), (450, 350)]
        got = arrange(self.im, pts, 30)
        x0, y0, x1, y1 = Walls(self.im).box
        for g in got:                                                    # 카드는 도면 내용 밖에
            self.assertTrue(g["cx"] + 15 <= x0 or g["cx"] - 15 >= x1 or g["cy"] + 15 <= y0 or g["cy"] - 15 >= y1, g)
        for a in got:                                                    # 카드끼리 겹치지 않는다
            for b in got:
                if a is not b:
                    self.assertTrue(abs(a["cx"] - b["cx"]) >= 30 or abs(a["cy"] - b["cy"]) >= 30, (a, b))
        tops = {g["cy"] for g in got if g["cy"] < y0}
        self.assertLessEqual(len(tops), 1)                               # 위 변의 카드는 한 줄
        for g, p in zip(got, pts):                                       # 지점은 같은 방 안에 남는다
            room = ROOM_A if p[0] < 290 else ROOM_B
            self.assertTrue(inside((g["x"], g["y"]), room), (g, p))

    def test_straight_when_possible_and_route_avoids_walls(self):
        from card_arrange import Walls, arrange
        wl = Walls(self.im)
        got = arrange(self.im, [(150, 200)], 30)[0]                      # 방 하나에 지점 하나: 곧은 지시선
        self.assertEqual(got["bends"], [])
        self.assertTrue(got["cx"] == got["x"] or got["cy"] == got["y"])
        route = [(got["cx"], got["cy"]), *map(tuple, got["bends"]), (got["x"], got["y"])]
        self.assertEqual(sum(wl.crossings(a, b) for a, b in zip(route, route[1:])), 1)     # 바깥 벽 하나만 지난다

    def test_leaders_never_diagonal(self):
        """지시선은 가로·세로 토막만(2026-11-27 사용자 요청: 카드와 지점이 가까워 꺾을 자리가 없으면 비스듬한 곧은 선을 남겼다).
        두 지점이 같은 세로줄에 있어 둘째 카드가 옆으로 비키고, 둘째 지점은 카드 줄로 옮길 수 없으며(장소 이름 자리), 카드 바로 아래에 있다."""
        from card_arrange import arrange
        got = arrange(self.im, [(100, -3), (101, 1)], 30, [[110, -300, 300, 20]])
        self.assertNotEqual(got[1]["cx"], got[1]["x"])                   # 곧게 닿지 않는 경우다
        for g in got:
            route = [(g["cx"], g["cy"]), *map(tuple, g["bends"]), (g["x"], g["y"])]
            for a, b in zip(route, route[1:]):
                self.assertTrue(a[0] == b[0] or a[1] == b[1], route)

    def test_random_points_keep_rules(self):
        """여러 지점을 정돈해도 지시선은 직각, 카드끼리(다른 변의 카드가 모서리에서 만나는 경우 포함)와 지점끼리(spacing) 겹치지 않는다."""
        import random
        from card_arrange import arrange
        for seed in range(15):
            rnd = random.Random(seed)
            pts = [(rnd.uniform(25, 275), rnd.uniform(65, 375)) for _ in range(4)] + [(rnd.uniform(305, 575), rnd.uniform(65, 375)) for _ in range(4)]
            got = arrange(self.im, pts, 30, [LABEL_A, LABEL_B], spacing=20)
            for g in got:
                route = [(g["cx"], g["cy"]), *map(tuple, g["bends"]), (g["x"], g["y"])]
                self.assertTrue(all(a[0] == b[0] or a[1] == b[1] for a, b in zip(route, route[1:])), (seed, route))
            for i in range(len(got)):
                for j in range(i):
                    a, b = got[i], got[j]
                    self.assertTrue(abs(a["cx"] - b["cx"]) >= 30 or abs(a["cy"] - b["cy"]) >= 30, (seed, a, b))
                    moved = (a["x"], a["y"]) != tuple(map(round, pts[i])) or (b["x"], b["y"]) != tuple(map(round, pts[j]))
                    if moved:                                            # 옮긴 지점은 다른 지점과 spacing 이상 떨어진다
                        self.assertGreaterEqual((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2, 19.5 ** 2, (seed, a, b))

    def test_label_text_is_not_a_wall(self):
        from card_arrange import Walls
        wl = Walls(self.im)
        self.assertEqual(wl.crossings((150, 30), (150, 70)), 0)          # 장소 이름 글자(LABEL_A)를 지나도 벽이 아니다
        self.assertEqual(wl.crossings((150, 200), (150, 0)), 1)          # 바깥 벽

    def test_dots_do_not_overlap_even_when_locations_share_a_room(self):
        """번호 표시는 서로 겹치지 않는다(2026-11-26 사용자 요청: 작은 방과 같은 방을 쓰는 설치 위치에서 번호 원이 많이 겹쳤다).
        두 설치 위치를 같은 방에 맞추고, 방이 작아도 표시 지름보다 가깝게 놓지 않는다."""
        from layout import CARD, DOT_R
        from room_find import plan_placements, point_gap
        prj = Project("시험", "사업", ["입고"], [
            Equipment("a", "설비 가", unit_price=1, qty_new={"세척실": 3}, qty_existing={"검수실": 2}),
            Equipment("b", "설비 나", unit_price=1, qty_new={"세척실": 2, "검수실": 2})], locations=["세척실", "검수실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": []}
        r = plan_placements(prj, lay, rooms(), {"세척실": 0, "검수실": 0}, self.im, 46, replace=True)
        pts = [(p["x"], p["y"]) for p in r["placements"]]
        self.assertEqual(len(pts), 9)
        d = 2 * DOT_R * 46 / CARD                                                 # 번호 원 지름
        for i in range(len(pts)):
            for j in range(i):
                self.assertGreaterEqual((pts[i][0] - pts[j][0]) ** 2 + (pts[i][1] - pts[j][1]) ** 2, d * d, (pts[i], pts[j]))
            self.assertTrue(inside(pts[i], ROOM_A), pts[i])
        self.assertGreater(point_gap(lay, 46), d)
        # 카드 방식도 번호 원 지름만큼 띄운다(2026-11-27 사용자 요청: 카드 방식으로 놓은 뒤 번호 표시로 바꾸면 번호가 겹쳤다)
        self.assertGreater(point_gap({"style": "card"}, 46), d)

    def test_replace_avoids_items_left_in_place(self):
        """다시 놓지 않는 표시(설치 위치를 정하지 않은 설비)의 자리를 피한다(2026-11-27: 풀잎라인 관제모니터 자리에 태블릿 PC 번호가
        겹쳐 놓였다)."""
        from layout import CARD, DOT_R
        from room_find import plan_placements
        prj = Project("시험", "사업", ["입고"], [Equipment("a", "설비 가", unit_price=1, qty_new={"세척실": 1}),
                                             Equipment("b", "설비 나", unit_price=1, qty_new={"-": 1})], locations=["세척실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": []}
        first = plan_placements(prj, lay, rooms(), {"세척실": 0}, self.im, 46, replace=True)["placements"][0]
        lay["items"] = [{"eq": "b", "kind": "new", "x": first["x"], "y": first["y"]}]       # 그 자리에 미정 설비가 있다
        r = plan_placements(prj, lay, rooms(), {"세척실": 0}, self.im, 46, replace=True)
        p = r["placements"][0]
        d = 2 * DOT_R * 46 / CARD
        self.assertGreaterEqual((p["x"] - first["x"]) ** 2 + (p["y"] - first["y"]) ** 2, d * d, (p, first))


    def test_replace_tidies_cards_and_moves_overlapping_list(self):
        from room_find import match_rooms, plan_placements
        prj = Project("시험", "사업", ["입고"], [Equipment("col", "데이터 수집장치", unit_price=1000, qty_new={"세척실": 2, "포장실": 1})],
                      locations=["세척실", "포장실"])
        lay = {"drawing": "drawing.png", "style": "card", "items": [{"eq": "col", "kind": "new", "x": 590, "y": 395, "cx": 700, "cy": 700}],
               "elements": [{"type": "list", "x": 0, "y": 405, "size": 12, "w": 600}]}
        found = rooms()
        r = plan_placements(prj, lay, found, match_rooms(prj.columns, found), self.im, 30, replace=True)
        every = [*r["moves"], *r["placements"]]
        self.assertEqual(len(every), 3)
        self.assertTrue(all("cx" in m and "bends" in m for m in every))
        self.assertNotEqual((every[0]["cx"], every[0]["cy"]), (700, 700))      # 카드도 정돈한다(전에는 제자리)
        if any(m["cy"] > 400 for m in every):                                    # 아래 변 카드와 겹친 설치 장비 목록은 비킨다
            self.assertIn("elements", r)
            self.assertGreater(r["elements"][0]["y"], max(m["cy"] for m in every))


class TestServer(unittest.TestCase):
    """화면 주소: 상태(GET /api/rooms), 읽기(POST /api/rooms/find, 따로 실행), 놓을 자리(POST /api/rooms/place)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        drawing(self.dir / "drawing.png")
        Project("시험", "사업", ["입고"], [Equipment("col", "데이터 수집장치", unit_price=1000, qty_new={"세척실": 2})],
                locations=["세척실", "포장실"]).save(self.dir / "project.json")
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": []}), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_find_status_and_place(self):
        import time
        from layout_server import App
        app = App(self.dir)
        st = app.rooms_status()
        self.assertEqual((st["state"], st["found"], st["names"], st["has_drawing"]), ("idle", None, ["세척실", "포장실"], True))
        self.assertFalse(app.rooms_place(None)["ok"])                       # 읽기 전에는 놓을 수 없다
        app.rooms_runner = lambda path, names, progress=None: rooms()
        self.assertTrue(app.rooms_find()["ok"])
        for _ in range(100):
            if app.rooms_status()["state"] != "running":
                break
            time.sleep(0.05)
        st = app.rooms_status()
        self.assertEqual((st["state"], st["mapping"]), ("done", {"세척실": 0, "포장실": 1}))
        r = app.rooms_place(None)
        self.assertEqual([p["location"] for p in r["placements"]], ["세척실", "세척실"])
        self.assertEqual(r["moves"], [])                                    # 놓인 것이 없으면 옮길 것도 없다
        r = app.rooms_place({"세척실": None, "포장실": 1})                    # 사람이 맞춤을 고친 경우
        self.assertEqual(r["placements"], [])
        self.assertTrue(any("'세척실'" in n for n in r["notes"]))


if __name__ == "__main__":
    unittest.main()
