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


def _in_poly(p, poly) -> bool:
    """점이 다각형 [[x, y], ...] 안에 있는가(반직선 교차 수)."""
    x, y, hit = p[0], p[1], False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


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

    def test_room_shape_follows_l_shaped_and_diagonal_walls(self):
        """회귀(2026-12-02 사용자 지시: 방은 사각형이 아니다. 대각선 벽·다각형이 있다): 설비 정보 창의 경계를 방 영역의 경계 상자로
        그려 ㄱ자 방이 안쪽의 다른 방까지 덮었다. room_shape 는 벽을 따라 돈 다각형이다."""
        from room_find import room_shape
        im = Image.new("RGB", (600, 400), "white")
        d = ImageDraw.Draw(im)
        d.rectangle((20, 20, 280, 380), outline="black", width=3)        # ㄱ자 방: 오른쪽 위에 작은 방이 들어 있다
        d.rectangle((180, 20, 280, 120), outline="black", width=3)
        d.polygon([(300, 20), (580, 20), (580, 380), (300, 120)], outline="black", width=3)   # 왼쪽 아래 벽이 대각선
        sh = room_shape(im, [60, 200, 120, 220])
        self.assertTrue(_in_poly((100, 60), sh) and _in_poly((250, 300), sh), sh)    # ㄱ자의 두 팔
        self.assertFalse(_in_poly((230, 70), sh), sh)                                # 안쪽의 작은 방은 빼다
        self.assertLess(len(sh), 12)                                                 # 꼭짓점을 줄인다
        tri = room_shape(im, [470, 60, 530, 80])
        self.assertTrue(_in_poly((500, 300), tri), tri)
        self.assertFalse(_in_poly((330, 300), tri), tri)                             # 대각선 벽 밖

    def test_outline_from_claude_cuts_leak_and_covers_open_room(self):
        """Claude 가 준 방 경계(outline): 벽 틈(문)으로 채우기가 옆 방까지 새면 경계로 자르고, 벽이 없어 채우지 못하면 경계 안을
        방으로 본다(2026-12-02 사용자 지시). 경계가 없으면 이전과 같다."""
        from room_find import room_region, room_shape
        im = Image.new("RGB", (1000, 800), "white")                       # 두 방이 그림의 일부(열린 방 기준 LEAK_FRAC 밖)
        d = ImageDraw.Draw(im)
        d.rectangle((20, 20, 580, 380), outline="black", width=3)         # 두 방이 벽(x=200) 하나를 같이 쓰고, 그 벽에 문(틈)이 있다
        d.line([(200, 20), (200, 150)], fill="black", width=3)
        d.line([(200, 230), (200, 380)], fill="black", width=3)
        label = [80, 40, 140, 60]
        outline = [[20, 20], [200, 20], [200, 380], [20, 380]]
        leak, _, _ = room_region(im, label)
        self.assertGreater(leak[2], 500)                                 # 경계가 없으면 옆 방까지 샌다
        cut, mask, _ = room_region(im, label, outline)
        self.assertIsNotNone(mask)
        self.assertTrue(cut[2] < 220 and cut[0] <= 25, cut)
        self.assertFalse(_in_poly((400, 200), room_shape(im, label, outline)))
        open_im = Image.new("RGB", (600, 400), "white")                  # 벽이 없으면 경계 안이 방(이름 둘레 사각형이 아니다)
        box, mask, _ = room_region(open_im, LABEL_A, outline)
        self.assertIsNotNone(mask)
        self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(box, (20, 20, 200, 380))), box)
        self.assertEqual(room_shape(open_im, LABEL_A, outline), outline)

    def test_leaking_fill_is_done_once_per_drawing(self):
        """회귀(2026-12-03 도면읽기 테스트): 스캔 도면은 벽선이 끊겨 채우기가 도면 전체로 샌다. 방마다 시작점 다섯 곳을 모두 다시
        채워 방 하나에 20~30초, 장소 18곳의 경계에 몇 분이 걸려 화면에 구역이 나오지 않았다. 같은 덩어리는 한 번만 채우고 결과는 같다."""
        import room_find
        from PIL import ImageDraw as D
        room_find.__dict__.get("_FILLS", {}).clear()
        open_im = Image.new("RGB", (600, 400), "white")                  # 벽이 없다: 어느 시작점도 바깥으로 샌다
        outline = [[20, 20], [200, 20], [200, 380], [20, 380]]
        with mock.patch.object(D, "floodfill", wraps=D.floodfill) as fill:
            first = room_find.room_shape(open_im, LABEL_A, outline)
            second = room_find.room_shape(open_im, LABEL_B, [[300, 20], [580, 20], [580, 380], [300, 380]])
            again = room_find.room_shape(open_im.copy(), LABEL_A, outline)     # 같은 그림을 다시 연 것(서버는 요청마다 연다)
        self.assertEqual(fill.call_count, 1)
        self.assertEqual(first, outline)
        self.assertEqual(again, first)
        self.assertEqual(second, [[300, 20], [580, 20], [580, 380], [300, 380]])

    def test_plan_placements_only_one_equipment(self):
        """설비 정보에서 설치 위치 수량을 정하고 저장하면 그 설비만 놓는다(2026-11-30 사용자 요청): only 로 고른 설비의 남은 수량만,
        이미 놓인 표시는 옮기지 않는다(moves 없음)."""
        from room_find import match_rooms, plan_placements
        lay = {"drawing": "drawing.png", "items": [{"eq": "col", "kind": "new", "x": 350, "y": 200}]}
        found = rooms()
        with Image.open(self.dir / "drawing.png") as im:
            r = plan_placements(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, only={"tab"})
        self.assertEqual([(p["eq"], p["location"]) for p in r["placements"]], [("tab", "포장실")])
        self.assertFalse(r.get("moves"))

    def test_preview_points_shows_placed_and_planned(self):
        """설비 정보 창의 도면(2026-12-03 사용자 요청): 설치 위치별 수량을 나누면 그 창에서도 자동 배치해 어디 있는지 보인다.
        이미 놓인 표시는 제자리, 방에 모자란 수는 방 안의 새 자리(놓을 예정)로 돌려주고, 배치는 고치지 않는다."""
        import copy
        from room_find import match_rooms, preview_points
        lay = {"drawing": "drawing.png", "items": [{"eq": "col", "kind": "new", "x": 350, "y": 200},      # 포장실(방 B)에 하나
                                                   {"eq": "tab", "kind": "new", "x": 360, "y": 300}]}
        before = copy.deepcopy(lay)
        found = rooms()
        qty = {"new": {"세척실": 2, "포장실": 1, "-": 1}, "existing": {"사무실": 1}}    # 창에 넣은 값(저장 전)
        with Image.open(self.dir / "drawing.png") as im:
            r = preview_points(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, "col", qty)
        self.assertEqual(lay, before)                                           # 배치는 그대로
        got = sorted((p["kind"], p["location"], p["placed"]) for p in r["points"])
        # 세척실 2개는 새 자리, 포장실 1개는 놓인 표시, 사무실(장소 못 찾음)과 미정은 놓지 않는다. 다른 설비(tab)는 보이지 않는다
        self.assertEqual(got, [("new", "세척실", False), ("new", "세척실", False), ("new", "포장실", True)])
        plan = [(p["x"], p["y"]) for p in r["points"] if not p["placed"]]
        self.assertTrue(all(inside(q, ROOM_A) and not inside(q, LABEL_A) for q in plan), plan)
        self.assertNotEqual(plan[0], plan[1])
        self.assertIn((350, 200), [(p["x"], p["y"]) for p in r["points"] if p["placed"]])
        with Image.open(self.dir / "drawing.png") as im:                        # 새 설비(식별자 없음): 놓인 표시 없이 자리만
            r = preview_points(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, None, {"new": {"포장실": 2}})
        self.assertEqual([(p["location"], p["placed"]) for p in r["points"]], [("포장실", False)] * 2)
        self.assertTrue(all(inside((p["x"], p["y"]), ROOM_B) for p in r["points"]))
        with Image.open(self.dir / "drawing.png") as im:                        # 장소를 읽지 않은 도면: 놓인 표시만
            r = preview_points(self.prj, lay, [], {}, im, 20, "col", qty)
        self.assertEqual([(p["x"], p["y"], p["placed"], p["location"]) for p in r["points"]], [(350, 200, True, None)])

    def test_preview_points_drops_markers_of_reduced_location(self):
        """회귀(2026-12-03 사용자 점검): 식품 물성 측정기를 전처리실 2대로 늘려 저장한 뒤 0으로 줄여 저장해도 도면에 2대가 남았다.
        방 안에 그 위치의 수량보다 많이 놓인 표시는 excess 로 돌려주고(저장하면 지운다), 미정 수량만큼과 방 밖의 표시는 남긴다."""
        from room_find import match_rooms, preview_points
        lay = {"drawing": "drawing.png", "items": [{"eq": "col", "kind": "new", "x": 100, "y": 200},    # 0, 1: 세척실(방 A)
                                                   {"eq": "col", "kind": "new", "x": 200, "y": 300},
                                                   {"eq": "col", "kind": "new", "x": 590, "y": 395},    # 2: 어느 방에도 없음
                                                   {"eq": "col", "kind": "new", "x": 400, "y": 200}]}   # 3: 포장실(방 B)
        found = rooms()
        with Image.open(self.dir / "drawing.png") as im:
            r = preview_points(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, "col", {"new": {"세척실": 0, "포장실": 1}})
        self.assertEqual(r["excess"], [0, 1])
        self.assertEqual(sorted((p["x"], p["y"], p["location"]) for p in r["points"]), [(400, 200, "포장실"), (590, 395, None)])
        with Image.open(self.dir / "drawing.png") as im:                        # 미정 1대는 남긴다(손으로 놓았을 수 있다)
            r = preview_points(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, "col", {"new": {"포장실": 1, "-": 1}})
        self.assertEqual(r["excess"], [1])
        with Image.open(self.dir / "drawing.png") as im:                        # 세척실 1대로 줄이면 하나만 지우고, 포장실은 하나 더 놓는다
            r = preview_points(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, "col", {"new": {"세척실": 1, "포장실": 2}})
        self.assertEqual(r["excess"], [1])
        lay["items"].append({"eq": "col", "kind": "new", "x": 12, "y": 200})       # 4: 방 A 벽 바로 밖(붐빌 때 겹쳐 둔 자리)
        with Image.open(self.dir / "drawing.png") as im:
            r2 = preview_points(self.prj, lay, found, match_rooms(self.prj.columns, found), im, 20, "col", {"new": {"세척실": 1, "포장실": 2}})
        self.assertEqual(r2["excess"], [1, 4])                                  # 표시 크기 안이면 그 방의 표시로 센다
        lay["items"].pop()
        plan = [p for p in r["points"] if not p["placed"]]
        self.assertEqual([p["location"] for p in plan], ["포장실"])
        self.assertTrue(inside((plan[0]["x"], plan[0]["y"]), ROOM_B))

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
                   cli_output({"rooms": [{"text": "세척실", "box": [10, 10, 50, 30], "match": "세척실",
                                          "outline": [[5, 5], [60, 5], [60, 40], [5, 40], [5, 5]]},
                                         {"text": "포장실", "box": [70, 10, 90, 30], "match": "", "outline": [[1, 1], [2, 2]]},
                                         {"text": "", "box": [1, 1, 2, 2], "match": ""}]})])
        steps = []
        with mock.patch.dict(os.environ, {"CLAUDE_CLI": sys.executable, "ANTHROPIC_API_KEY": "sk-ant-시험값"}):
            got = call_rooms(big, ["세척실"], popen=run, progress=steps.append)
        self.assertEqual(sizes, [(SEND_MAX, 1000)])                       # 줄여서 보낸다
        # 원래 크기로 되돌린다(빈 이름은 버림). 방 경계도 되돌리고 닫는 점은 하나로, 점이 모자란 경계는 버린다(2026-12-02)
        self.assertEqual(got, [{"text": "세척실", "box": [20, 20, 100, 60], "match": "세척실", "outline": [[10, 10], [120, 10], [120, 80], [10, 80]]},
                               {"text": "포장실", "box": [140, 20, 180, 60], "match": ""}])
        cmd = run.cmd
        self.assertEqual(cmd[cmd.index("--tools") + 1], "Read")
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), SCHEMA)
        self.assertIn("--no-session-persistence", cmd)
        self.assertNotIn("ANTHROPIC_API_KEY", run.kw["env"])            # API 키가 넘어가면 API 로 과금된다
        self.assertIn("세척실", run.input)
        self.assertIn("대각선", run.input)                               # 방이 사각형이 아닐 수 있다고 알린다(2026-12-02 사용자 지시)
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

    def test_replace_spreads_stacked_same_equipment(self):
        """같은 설비가 같은 자리에 완전히 겹쳐 놓여 있고 수량보다 많으면(2026-11-30 사용자 요청: 12대가 놓였는데 8대처럼 보였다)
        다시 놓을 때 남는 표시도 옆으로 비켜 완전히 겹친 표시가 없다."""
        from layout import CARD, DOT_R
        from room_find import plan_placements
        prj = Project("시험", "사업", ["입고"], [Equipment("a", "설비 가", unit_price=1, qty_new={"세척실": 2})], locations=["세척실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": [{"eq": "a", "kind": "new", "x": 300, "y": 300} for _ in range(4)]}
        r = plan_placements(prj, lay, rooms(), {"세척실": 0}, self.im, 46, replace=True)
        final = {i: (it["x"], it["y"]) for i, it in enumerate(lay["items"])}
        for m in r["moves"]:
            final[m["index"]] = (m["x"], m["y"])
        pts = list(final.values()) + [(p["x"], p["y"]) for p in r["placements"]]
        self.assertEqual(len(pts), 4)
        d = DOT_R * 46 / CARD                                                # 반지름 이상 떨어져 있다(완전히 겹치지 않는다)
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                self.assertGreaterEqual((pts[i][0] - pts[j][0]) ** 2 + (pts[i][1] - pts[j][1]) ** 2, d * d, (pts[i], pts[j]))
        self.assertTrue(any("겹친 것은 옆으로" in n for n in r["notes"]))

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

    def _dot_r(self, card=46):
        from layout import CARD, DOT_R
        return DOT_R * card / CARD

    def test_dots_avoid_drawing_elements(self):
        """색 설명 상자 같은 도면 요소 밑에 번호를 놓지 않는다(2026-11-27 2027 양식 시험: 색 설명 상자가 도면 왼쪽 위에 겹쳐 있어
        외포장실 번호가 그 밑에 놓였다)."""
        from room_find import element_rects, plan_placements
        prj = Project("시험", "사업", ["입고"], [Equipment("a", "설비 가", unit_price=1, qty_new={"세척실": 6})], locations=["세척실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": [], "elements": [{"type": "key", "x": 22, "y": 22, "size": 11}]}
        rect = element_rects(prj, lay, self.im.width)[0]
        self.assertGreater(rect[2] - rect[0], 50)
        lay_far = {**lay, "elements": [{"type": "key", "x": 900, "y": 900, "size": 11}]}       # 요소가 방 밖이면 그 자리를 쓴다
        free = plan_placements(prj, lay_far, rooms(), {"세척실": 0}, self.im, 46, replace=True)["placements"]
        hit = lambda p: rect[0] - self._dot_r() < p["x"] < rect[2] + self._dot_r() and rect[1] - self._dot_r() < p["y"] < rect[3] + self._dot_r()
        self.assertTrue(any(hit(p) for p in free), "시험 전제: 요소가 없으면 그 자리에 놓는다")
        r = plan_placements(prj, lay, rooms(), {"세척실": 0}, self.im, 46, replace=True)
        self.assertEqual(len(r["placements"]), 6)
        self.assertFalse([p for p in r["placements"] if hit(p)])

    def test_dots_do_not_cover_other_text_in_room(self):
        """방 안의 다른 글자(장소 이름이 아닌 "금속검출" 등)를 덮지 않는다. 전에는 표시 가운데와 둘레 네 점만 보아 점 사이의 글자를
        덮었다(2026-11-27)."""
        from room_find import plan_placements
        im = self.im.copy()
        d = ImageDraw.Draw(im)
        note = [70, 66, 230, 76]                                           # 장소 이름 바로 아래의 작은 글자(가는 획, 넓은 획 사이)
        for x in range(note[0], note[2], 10):
            d.rectangle([x, note[1], x + 1, note[3]], fill="black")
        prj = Project("시험", "사업", ["입고"], [Equipment("a", "설비 가", unit_price=1, qty_new={"세척실": 4})], locations=["세척실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": [], "elements": []}
        r = plan_placements(prj, lay, rooms(), {"세척실": 0}, im, 46, replace=True)
        rad = self._dot_r()
        for p in r["placements"]:
            self.assertFalse(note[0] - rad < p["x"] < note[2] + rad and note[1] - rad < p["y"] < note[3] + rad, p)

    def test_small_room_keeps_dots_inside_and_reports_crowding(self):
        """좁은 방에 다 놓을 자리가 없으면 방 밖으로 밀어내지 않고 방 안에 겹쳐 두며 알린다(2026-11-27: 검품실 번호가 방 밖에 놓였고,
        사무실 번호가 겹쳐도 알림이 없었다)."""
        from room_find import plan_placements
        im = Image.new("RGB", (400, 300), "white")
        d = ImageDraw.Draw(im)
        small = (100, 100, 190, 160)
        d.rectangle(small, outline="black", width=3)
        label = [125, 122, 165, 138]
        for x in range(label[0] + 2, label[2] - 2, 10):
            d.rectangle([x, label[1] + 2, x + 6, label[3] - 2], fill="black")
        prj = Project("시험", "사업", ["입고"], [Equipment("a", "설비 가", unit_price=1, qty_new={"검품실": 6})], locations=["검품실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": [], "elements": []}
        r = plan_placements(prj, lay, [{"text": "검품실", "box": label, "match": ""}], {"검품실": 0}, im, 46, replace=True)
        self.assertEqual(len(r["placements"]), 6)
        for p in r["placements"]:
            self.assertTrue(inside((p["x"], p["y"]), small), p)
        self.assertTrue(any("검품실" in n and "겹쳐 놓았습니다" in n for n in r["notes"]), r["notes"])

    def test_room_overflow_is_not_placed_outside(self):
        """방에 다 들어가지 않는 수는 이름 둘레로 줄지어 밀어내지 않고 놓지 않으며 알린다(2026-12-04 기능 점검: 수량 200을 자동 배치하자
        201개 중 138개가 도면 밖에 놓였다). 남은 수량만 놓기와 다시 놓기 모두 같다."""
        from room_find import plan_placements
        im = Image.new("RGB", (400, 300), "white")
        d = ImageDraw.Draw(im)
        small = (100, 100, 190, 160)
        d.rectangle(small, outline="black", width=3)
        label = [125, 122, 165, 138]
        for x in range(label[0] + 2, label[2] - 2, 10):
            d.rectangle([x, label[1] + 2, x + 6, label[3] - 2], fill="black")
        prj = Project("시험", "사업", ["입고"], [Equipment("a", "설비 가", unit_price=1, qty_new={"검품실": 200})], locations=["검품실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": [], "elements": []}
        for replace in (False, True):
            r = plan_placements(prj, lay, [{"text": "검품실", "box": label, "match": ""}], {"검품실": 0}, im, 46, replace=replace)
            self.assertLess(len(r["placements"]), 200)
            for p in r["placements"]:
                self.assertTrue(inside((p["x"], p["y"]), small), p)
            self.assertTrue(any("검품실" in n and "놓지 않았습니다" in n for n in r["notes"]), r["notes"])

    def test_walls_clear_sees_small_text_between_points(self):
        """카드 정돈이 위치점을 옮길 자리의 판정: 다섯 점 사이의 작은 글자도 덮지 않는다(2026-11-27 2027 양식 시험: 카드 방식에서
        위치점이 "교반", "검품실" 글자 위로 옮겨졌다)."""
        from card_arrange import Walls
        im = Image.new("RGB", (300, 200), "white")
        d = ImageDraw.Draw(im)
        for x in (104, 114):                                             # 점 (110, 100) 과 둘레 r=10 의 네 점은 비켜 가는 가는 획
            d.rectangle([x, 95, x + 1, 105], fill="black")
        wl = Walls(im)
        self.assertFalse(wl.clear(110, 100, 10))
        self.assertTrue(wl.clear(200, 100, 10))

    def test_card_tidy_keeps_points_off_drawing_elements(self):
        """카드 방식 자동 배치의 정돈도 도면 요소(색 설명 상자)를 피한다(2026-11-27: 위치점이 색 설명 상자 위로 옮겨졌다)."""
        import card_arrange
        from room_find import element_rects, plan_placements
        prj = Project("시험", "사업", ["입고"], [Equipment(f"e{i}", f"설비 {i}", unit_price=1, qty_new={"세척실": 1}) for i in range(8)],
                      locations=["세척실"])
        lay = {"drawing": "drawing.png", "style": "card", "items": [], "elements": [{"type": "key", "x": 24, "y": 64, "size": 11}]}
        rect = element_rects(prj, lay, self.im.width)[0]
        seen, real = {}, card_arrange.arrange

        def spy(image, points, card, avoid=(), **kw):
            seen["avoid"] = [list(b) for b in avoid]
            return real(image, points, card, avoid, **kw)
        with mock.patch.object(card_arrange, "arrange", spy):
            r = plan_placements(prj, lay, rooms(), {"세척실": 0}, self.im, 46, replace=True)
        self.assertIn(rect, seen["avoid"])                                # 정돈이 위치점을 옮길 때 피할 자리에 들어간다
        self.assertIn(LABEL_A, seen["avoid"])
        for p in r["placements"]:
            self.assertFalse(rect[0] - 4 < p["x"] < rect[2] + 4 and rect[1] - 4 < p["y"] < rect[3] + 4, (p, rect))


    CROWD = [(60, 100), (90, 100), (120, 100), (150, 100), (180, 100), (210, 100), (240, 100), (60, 140), (90, 140)]

    @staticmethod
    def _route(g):
        return [(g["cx"], g["cy"]), *map(tuple, g["bends"]), (g["x"], g["y"])]

    def test_leader_avoids_room_label_without_more_bends(self):
        """지시선은 장소 이름 글자를 가로지르지 않는 길을 고른다. 꺾는 점 수는 늘리지 않는다(2026-11-27 사용자 요청)."""
        from card_arrange import _seg_box, arrange
        before = arrange(self.im, self.CROWD, 30, [LABEL_A, LABEL_B])[6]           # (240, 100): 두 번 꺾는 길
        self.assertEqual(len(before["bends"]), 2)
        y = before["bends"][0][1]
        label = [245, y - 5, 265, y + 5]                                           # 그 길의 가로 토막 위에 이름 글자
        after = arrange(self.im, self.CROWD, 30, [LABEL_A, LABEL_B, label])[6]
        route = self._route(after)
        self.assertEqual(len(after["bends"]), 2, route)
        self.assertFalse(any(_seg_box(a, b, label) for a, b in zip(route, route[1:])), route)

    def test_straight_leader_keeps_crossing_label(self):
        """곧은 지시선이 이름 글자를 지나면, 피하려면 꺾어야 하므로 그대로 둔다(2026-11-27 사용자 요청)."""
        from card_arrange import arrange
        label = [140, 40, 160, 60]                                                 # (150, 100) 의 곧은 지시선 위
        got = arrange(self.im, self.CROWD, 30, [LABEL_A, LABEL_B, label])[3]
        self.assertEqual(got["bends"], [], self._route(got))

    def test_photo_card_checks_whole_square(self):
        """사진 방식의 사진 카드는 네모이므로 네모 전체가 빈 바탕이어야 한다. 원 기준(내접 네모)만 보면 카드 모서리가 장소 이름에 걸쳤다(2026-11-27)."""
        from room_find import _clear
        mask = Image.new("L", (200, 200), 255)
        mask.putpixel((118, 118), 0)                                     # (100, 100) 둘레 반지름 20 의 모서리 쪽 글자 한 점
        self.assertTrue(_clear(mask, 1.0, 100, 100, 20))                 # 원 표시: 모서리는 덮지 않는다
        self.assertFalse(_clear(mask, 1.0, 100, 100, 20, square=True))   # 네모 표시: 모서리도 본다

    def test_room_fit_shrinks_marker_so_crowded_room_fits(self):
        """방 크기에 맞춘 표시 지름(room_fit): 작은 방에 수량이 많으면 지름을 줄여 겹침·글자 덮기 없이 들어가게 한다(2026-11-27 사용자 요청)."""
        from layout import card_size
        from room_find import plan_placements, room_fit
        im = Image.new("RGB", (900, 600), "white")
        d = ImageDraw.Draw(im)
        small = (100, 100, 220, 190)
        d.rectangle(small, outline="black", width=3)
        label = [140, 135, 180, 152]
        for x in range(label[0] + 2, label[2] - 2, 10):
            d.rectangle([x, label[1] + 2, x + 6, label[3] - 2], fill="black")
        prj = Project("시험", "사업", ["입고"], [Equipment("a", "설비 가", unit_price=1, qty_new={"검품실": 10})], locations=["검품실"])
        lay = {"drawing": "drawing.png", "style": "dot", "items": [], "elements": []}
        rooms_ = [{"text": "검품실", "box": label, "match": ""}]
        before = plan_placements(prj, lay, rooms_, {"검품실": 0}, im, card_size(lay, im.width), replace=True)
        self.assertTrue(any("겹쳐 놓았습니다" in n for n in before["notes"]), before["notes"])   # 기본 크기로는 모자란다
        fit = room_fit(prj, lay, rooms_, {"검품실": 0}, im)
        self.assertIsNotNone(fit)
        sized = {**lay, "fit": fit}
        self.assertLess(card_size(sized, im.width), card_size(lay, im.width))
        r = plan_placements(prj, sized, rooms_, {"검품실": 0}, im, card_size(sized, im.width), replace=True)
        self.assertFalse([n for n in r["notes"] if "겹쳐" in n], r["notes"])
        self.assertTrue(all(inside((p["x"], p["y"]), small) for p in r["placements"]))
        self.assertIsNone(room_fit(prj, lay, rooms_, {"검품실": None}, im))          # 맞춘 방이 없으면 정하지 않는다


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
        self.assertTrue(r["fit"] and r["card"])                             # 방 크기에 맞춘 지름과 그 자동 크기(2026-11-27)
        from layout import card_size
        self.assertEqual(r["card"], card_size({"fit": r["fit"]}, 600))
        self.assertEqual(r["moves"], [])                                    # 놓인 것이 없으면 옮길 것도 없다
        r = app.rooms_place({"세척실": None, "포장실": 1})                    # 사람이 맞춤을 고친 경우
        self.assertEqual(r["placements"], [])
        self.assertTrue(any("'세척실'" in n for n in r["notes"]))

    def test_preview_route_does_not_change_layout(self):
        """POST /api/rooms/preview 의 App 쪽: 고른 도면에서 창에 넣은 수량대로 자리를 돌려주고 layout.json 은 고치지 않는다."""
        from layout_server import App
        from room_find import ROOMS_FILE, drawing_key
        entry = {"size": [600, 400], "rooms": rooms(), "names": ["세척실", "포장실"], "at": "2026-12-03 00:00:00"}
        (self.dir / ROOMS_FILE).write_text(json.dumps({drawing_key(self.dir / "drawing.png"): entry}, ensure_ascii=False), encoding="utf-8")
        before = (self.dir / "layout.json").read_bytes()
        app = App(self.dir)
        r = app.rooms_preview(None, "col", {"new": {"세척실": 1, "포장실": 2}, "existing": {"포장실": "x"}})
        self.assertTrue(r["ok"] and r["r"] > 0)
        self.assertEqual(sorted(p["location"] for p in r["points"]), ["세척실", "포장실", "포장실"])
        self.assertEqual((self.dir / "layout.json").read_bytes(), before)
        self.assertEqual(app.rooms_preview("없는 도면", "col", {})["points"], [])
        mine = [{"eq": "col", "kind": "new", "x": 100, "y": 200}, {"eq": "col", "kind": "new", "x": 120, "y": 300}]   # 화면의 배치(저장 전)
        r = app.rooms_preview(None, "col", {"new": {"세척실": 1}}, mine)
        self.assertEqual((r["removed"], len(r["points"])), (1, 1))

    def test_place_keep_does_not_move_placed_marks(self):
        """자세히 창 '자동 배치'(keep): 놓인 표시는 옮기지 않고 남은 수량만 놓으며 표시 크기도 그대로다(2026-12-04 기능 점검: 확인 없이 손으로
        놓은 표시 20개를 모두 옮겼다). keep 이 아니면 전처럼 놓인 표시도 방 안으로 옮긴다."""
        from layout_server import App
        from room_find import ROOMS_FILE, drawing_key
        entry = {"size": [600, 400], "rooms": rooms(), "names": ["세척실", "포장실"], "at": "2026-12-03 00:00:00"}
        (self.dir / ROOMS_FILE).write_text(json.dumps({drawing_key(self.dir / "drawing.png"): entry}, ensure_ascii=False), encoding="utf-8")
        items = [{"eq": "col", "kind": "new", "x": 30, "y": 30}]                        # 손으로 방 밖에 놓은 표시(수량은 세척실 2)
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": items}), encoding="utf-8")
        r = App(self.dir).rooms_place(None, keep=True)
        self.assertEqual((r["moves"], r["keep"], "fit" in r), ([], True, False))
        self.assertEqual([p["location"] for p in r["placements"]], ["세척실"])   # 전체 2대 중 이미 놓인 1대를 빼고 놓는다
        self.assertTrue(App(self.dir).rooms_place(None)["moves"])                     # 다시 배치는 놓인 표시를 옮긴다

    def test_place_only_adds_and_removes_by_location(self):
        """설비 정보에서 저장할 때(rooms_place only): 위치별 수량에 맞춰 모자란 수는 놓고 넘치는 표시는 지울 목록(removes)으로 준다
        (2026-12-03 사용자 요청: 줄여 저장해도 도면에 남았다). 늘릴 때 다른 위치에서 옮긴 수량도 놓는다(전에는 전체 수량을 다 놓았다고 보아
        놓지 않았다). layout.json 은 화면이 고쳐 저장하므로 여기서는 그대로다."""
        from layout_server import App
        from room_find import ROOMS_FILE, drawing_key
        entry = {"size": [600, 400], "rooms": rooms(), "names": ["세척실", "포장실"], "at": "2026-12-03 00:00:00"}
        (self.dir / ROOMS_FILE).write_text(json.dumps({drawing_key(self.dir / "drawing.png"): entry}, ensure_ascii=False), encoding="utf-8")
        items = [{"eq": "col", "kind": "new", "x": 100, "y": 200}, {"eq": "col", "kind": "new", "x": 400, "y": 200},
                 {"eq": "col", "kind": "new", "x": 450, "y": 300}]                 # 세척실 1, 포장실 2(수량은 세척실 2)
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": items}), encoding="utf-8")
        before = (self.dir / "layout.json").read_bytes()
        r = App(self.dir).rooms_place(None, ["col"])
        self.assertEqual(sorted(d["index"] for d in r["removes"]), [1, 2])
        self.assertEqual(r["removes"][0]["eq"], "col")
        self.assertEqual([p["location"] for p in r["placements"]], ["세척실"])          # 세척실은 하나 모자라 놓는다
        self.assertTrue(inside((r["placements"][0]["x"], r["placements"][0]["y"]), ROOM_A))
        self.assertEqual((self.dir / "layout.json").read_bytes(), before)

    def test_auto_find_after_upload(self):
        """2026-12-02 사용자 결정: 도면을 올리면 화면이 장소 읽기를 auto 로 부른다. 읽지 않은 도면이면 읽고, 이미 읽은 도면이면
        다시 읽지 않는다. 실제 Claude 를 쓸 때(rooms_runner 없음) 로그인되어 있지 않으면 묻지 않고 넘어간다(오류로 남기지 않는다)."""
        import time
        from unittest import mock
        from layout_server import App, Studio
        app = App(self.dir)
        calls = []
        app.rooms_runner = lambda path, names, progress=None: calls.append(Path(path).name) or rooms()
        r = app.rooms_find(auto=True)
        self.assertEqual((r["ok"], r["started"]), (True, True))
        for _ in range(100):
            if app.rooms_status()["state"] != "running":
                break
            time.sleep(0.05)
        self.assertEqual((app.rooms_status()["state"], len(app.rooms_status()["found"]["rooms"]), calls), ("done", 2, ["drawing.png"]))
        self.assertEqual(app.rooms_find(auto=True), {"ok": True, "started": False})       # 이미 읽은 도면은 다시 읽지 않는다
        self.assertEqual(calls, ["drawing.png"])
        self.assertTrue(app.rooms_find()["ok"])                                           # '다시 읽기'(누를 때)는 그대로 읽는다
        for _ in range(100):
            if app.rooms_status()["state"] != "running":
                break
            time.sleep(0.05)
        self.assertEqual(len(calls), 2)
        # 실제 Claude 쓸 차례: 로그인되어 있지 않으면 읽지 않고 상태를 처음으로 돌린다(Claude 를 부르지 않는다)
        with Image.open(self.dir / "drawing.png") as im:                                 # 다른 그림(읽지 않은 도면)
            im2 = im.convert("RGB")
        ImageDraw.Draw(im2).rectangle([5, 5, 20, 20], fill="black")
        im2.save(self.dir / "drawing.png")
        bare = App(self.dir)
        with mock.patch("plan_review.auth_status", return_value={"ok": True, "backend": "cli", "logged_in": False}),                 mock.patch("room_find.call_rooms", side_effect=AssertionError("Claude 를 불렀습니다")):
            self.assertEqual(bare.rooms_find(auto=True)["started"], True)
            for _ in range(100):
                if bare.rooms_status()["state"] != "running":
                    break
                time.sleep(0.05)
        st = bare.rooms_status()
        self.assertEqual((st["state"], st["error"], st["found"]), ("idle", "", None))
        (self.dir / "drawing.png").unlink()                                              # 도면이 없으면 auto 는 넘어간다(누를 때는 알린다)
        self.assertEqual(bare.rooms_find(auto=True), {"ok": True, "started": False})
        self.assertFalse(bare.rooms_find()["ok"])
        # 화면 점검은 작업 폴더(Studio)에 끼운 함수를 업체마다 쓴다(실제 Claude 를 부르지 않는다)
        ws = self.dir / "ws"
        (ws / "c1").mkdir(parents=True)
        (ws / "c1" / "project.json").write_bytes((self.dir / "project.json").read_bytes())
        st_ = Studio(ws, "c1")
        st_.rooms_runner = app.rooms_runner
        self.assertIs(st_.app().rooms_runner, app.rooms_runner)

    def test_old_spots_are_not_used_and_regions_follow_room_shape(self):
        """2026-12-02 사용자 지시: 설비 표 창에서 도면을 눌러 위치를 넣는 기능(고른 자리, spots)을 없앤다. rooms.json 에 남은 자리는
        장소로 쓰지 않는다(화면에서 고칠 수 없는 값이 배치에 쓰이지 않게). 설비 정보 창의 경계는 방 모양(outlines)이다."""
        from layout_server import App
        from room_find import ROOMS_FILE, drawing_key
        key = drawing_key(self.dir / "drawing.png")
        (self.dir / ROOMS_FILE).write_text(json.dumps({key: {"size": [600, 400], "rooms": [], "spots": {"세척실": [150, 200]}}},
                                                      ensure_ascii=False), encoding="utf-8")
        app = App(self.dir)
        self.assertIsNone(app.rooms_status()["found"])
        self.assertFalse(app.rooms_place(None)["ok"])
        self.assertEqual(app.rooms_regions()["outlines"], {})
        self.assertFalse(hasattr(app, "rooms_spot"))
        entry = {"size": [600, 400], "rooms": rooms(), "names": ["세척실", "포장실"], "at": "2026-12-02 00:00:00", "spots": {"포장실": [150, 200]}}
        (self.dir / ROOMS_FILE).write_text(json.dumps({key: entry}, ensure_ascii=False), encoding="utf-8")
        st = app.rooms_status()
        self.assertEqual((len(st["found"]["rooms"]), st["mapping"], "spots" in st["found"]), (2, {"세척실": 0, "포장실": 1}, False))
        r = app.rooms_regions()
        self.assertEqual(set(r["outlines"]), {"세척실", "포장실"})
        sh = r["outlines"]["포장실"]                                    # 고른 자리(방 A)가 아니라 읽은 장소(방 B)의 모양
        self.assertTrue(all(ROOM_B[0] - 3 <= x <= ROOM_B[2] + 3 and ROOM_B[1] - 3 <= y <= ROOM_B[3] + 3 for x, y in sh), sh)
        self.assertEqual(r["regions"]["포장실"], [min(x for x, _ in sh), min(y for _, y in sh), max(x for x, _ in sh), max(y for _, y in sh)])


class TestRegionsFollowLocationNames(unittest.TestCase):
    def test_renamed_location_is_matched_again(self):
        """회귀(2026-12-02 점검): 설비 정보 창의 설치 위치 경계를 도면·장소만으로 기억해, 설치 위치 이름을 바꾸거나 더해도 서버를 다시
        켜기 전까지 옛 이름의 경계를 그렸다(새 이름은 '찾지 못한 위치', 지운 이름의 경계는 남음)."""
        from layout_server import App
        from room_find import ROOMS_FILE, drawing_key
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            drawing(pdir / "drawing.png")
            prj = Project("시험", "사업", ["세척", "포장"], [Equipment("a", "설비", qty_new={"세척실": 1})])
            prj.locations = ["세척실", "포장실"]
            prj.save(pdir / "project.json")
            (pdir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "items": []}), encoding="utf-8")
            entry = {"size": [600, 400], "rooms": rooms(), "names": prj.locations, "at": "2026-12-02 00:00:00"}
            (pdir / ROOMS_FILE).write_text(json.dumps({drawing_key(pdir / "drawing.png"): entry}, ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            self.assertEqual(set(app.rooms_regions()["regions"]), {"세척실", "포장실"})
            prj.locations = ["세척실", "포장 창고"]
            prj.save(pdir / "project.json")
            self.assertEqual(set(app.rooms_regions()["regions"]), {"세척실"})


if __name__ == "__main__":
    unittest.main()
