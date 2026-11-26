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
        r = app.rooms_place({"세척실": None, "포장실": 1})                    # 사람이 맞춤을 고친 경우
        self.assertEqual(r["placements"], [])
        self.assertTrue(any("'세척실'" in n for n in r["notes"]))


if __name__ == "__main__":
    unittest.main()
