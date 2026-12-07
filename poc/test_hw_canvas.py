"""HW 구성도 '수정2'(좌표 방식 배치, hw_canvas.py, docs/hw_canvas_plan.md).

실행: python -m unittest test_hw_canvas   (poc 폴더에서)
"""
import json
import tempfile
import unittest
from pathlib import Path

from PIL import ImageChops

import hw_canvas
from collection import apply_edit, normalize
from hw_canvas import (CanvasError, after_edit, clean_fig, ensure, fill, freeze, home, home_moves, layout, load_fig, move, save_fig, screen,
                       sync_after_edit)
from hw_diagram import canvas_keys, draw_hw, layout_hw, render, save_offsets, saved_layout
from test_hw_diagram import _box, _collection, _project


def _col(**office_at) -> dict:
    """그룹 둘(침지·포장), 연결 기기 셋. office_at 로 붙일 곳을 정한다(test_hw_diagram.TestOfficeAt 과 같은 구성)."""
    return normalize({"upper": ["MES"], "office": ["mon", "PC - 생산량", "feeder"], "office_at": office_at, "groups": [
        {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["침지기", "feeder"], "data": ["가동"]},
        {"id": "g2", "collector": "col", "kind": "new", "process": "포장", "targets": ["포장기"], "data": ["수온"]}]})


def _spots(geo: dict) -> dict:
    """상자 id → (x, y, w, h), 그림 맞춤이 민 거리를 뺀 값."""
    sx, sy = geo.get("shift", [0.0, 0.0])
    return {b["id"]: (round(b["x"] - sx, 2), round(b["y"] - sy, 2), round(b["w"], 2), round(b["h"], 2)) for b in geo["boxes"]}


class TestFreeze(unittest.TestCase):
    def _same_picture(self, prj, col, mode, offsets):
        old = layout_hw(prj, col, 1.0, offsets, False, mode)
        fig = freeze(prj, col, mode, offsets)
        new = layout(prj, col, mode, fig)
        self.assertEqual(_spots(old), _spots(new))
        a, b = draw_hw(prj, col, old), draw_hw(prj, col, new)
        self.assertEqual(a.size, b.size)
        self.assertIsNone(ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox())   # 화소까지 같다
        return fig

    def test_frozen_figure_is_the_same_picture(self):
        """굳힌 그림은 지금 그림(자동 배치 + 위치 조정)과 화소까지 같다: 옮긴 상자·틀, 크기, 이미지 조각, 선 손잡이, 통신 표기, 메모, 붙인 기기."""
        prj = _project()
        base = {**_collection(), "notes": [{"id": "n1", "pos": {"group": [200, 150], "process": [220, 150]}, "lines": ["메모", "둘째 줄"]}]}
        cases = [
            (normalize(base), "group", {}),
            (normalize(base), "group", {"frame:g1": {"dx": -60, "dy": 140}, "group:g1/target:0": {"dx": 30, "dy": 20}, "office:0": {"dx": -500, "dy": 300},
                                        "size:office:0": {"dx": 80, "dy": 30}, "office:0#pic": {"dx": 12, "dy": -8}, "upper:1": {"dx": 40, "dy": 0},
                                        "wire:obus:0": {"dx": 0, "dy": 22}, "wire:net": {"dx": -35, "dy": 0}, "link:upper": {"dx": 25, "dy": -10},
                                        "legend": {"dx": -700, "dy": 60}, "note:n1": {"dx": 90, "dy": 15}, "size:frame:g2": {"dx": 120, "dy": 200}}),
            (normalize({**base, "columns": "process"}), "process", {"pframe:침지": {"dx": 80, "dy": 120}, "wire:net": {"dx": 20, "dy": 0}}),
            (_col(mon={"host": "g1", "place": "below"}, **{"PC - 생산량": {"host": "g2"}}), "group",
             {"office:0": {"dx": 200, "dy": 60}, "wire:office:0:h": {"dx": 0, "dy": -14}, "frame:g2": {"dx": 0, "dy": 260}}),
            (_col(mon={"space": "포장", "place": "below"}), "process", {"office:0": {"dx": -80, "dy": 40}}),
        ]
        for col, mode, offsets in cases:
            with self.subTest(mode=mode, offsets=sorted(offsets)):
                fig = self._same_picture(prj, col, mode, offsets)
                self.assertFalse(fig["on"])                               # 굳히기만 해서는 쓰는 중이 아니다
                self.assertEqual(fill(prj, col, mode, fig), fig)          # 모든 상자에 좌표가 있다(더 채울 것이 없다)

    def test_keys_are_meanings_not_indexes(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        for k in ("upper:MES", "office:mon", "group:g1/collector", "group:g1/target:feeder", "frame:g1", "legend"):
            self.assertIn(k, fig["boxes"])
        self.assertFalse(any(k.startswith(("upper:0", "office:0")) for k in fig["boxes"]))
        self.assertTrue(all({"x", "y", "w", "h"} <= set(p) for p in fig["boxes"].values()))   # 자리와 크기를 모두 둔다


class TestNothingElseMoves(unittest.TestCase):
    """좌표 방식의 핵심: 도구는 사람이 시킬 때만 상자를 옮긴다(docs/hw_canvas_plan.md 4.1)."""

    def test_moving_one_box_moves_only_that_box(self):
        prj, col = _project(), _col(mon={"host": "g1", "place": "below"}, **{"PC - 생산량": {"host": "g1", "place": "below"}})
        fig = freeze(prj, col, "group", {})
        before = _spots(layout(prj, col, "group", fig))
        fig2 = move(prj, col, "group", fig, {"move": {"office:0": {"dx": 400, "dy": 900}}})
        after = _spots(layout(prj, col, "group", fig2))
        changed = {k for k in before if before[k] != after[k]}
        self.assertEqual(changed, {"office:0"})                              # 같은 틀의 다른 기기도, 틀의 크기도 그대로다
        self.assertEqual(after["office:0"][:2], (before["office:0"][0] + 400, before["office:0"][1] + 900))
        # 기존 방식에서는 같은 일을 하면 다른 상자가 움직인다(틀이 옮긴 상자만큼 늘어난다)
        old0 = _spots(layout_hw(prj, col, 1.0, {}, False, "group"))
        old1 = _spots(layout_hw(prj, col, 1.0, {"group:g1/target:0": {"dx": 0, "dy": 600}}, False, "group"))
        self.assertNotEqual(old0["frame:g1"], old1["frame:g1"])
        fig3 = move(prj, col, "group", fig, {"move": {"group:g1/target:0": {"dx": 0, "dy": 600}}})
        self.assertEqual(_spots(layout(prj, col, "group", fig3))["frame:g1"], before["frame:g1"])

    def test_detaching_a_device_does_not_reflow_the_figure(self):
        """기존 방식은 붙이지 않은 연결 기기가 처음 생기면 열 영역이 줄어 모든 틀이 다시 놓인다. 좌표 방식은 그 기기만 첫 자리를 얻는다."""
        prj = _project()
        col = _col(mon={"host": "g1"}, **{"PC - 생산량": {"host": "g1"}}, feeder={"host": "g2"})
        free = _col(**{"PC - 생산량": {"host": "g1"}}, feeder={"host": "g2"})
        a, b = _spots(layout_hw(prj, col, 1.0, {}, False, "group")), _spots(layout_hw(prj, free, 1.0, {}, False, "group"))
        self.assertNotEqual(a["frame:g2"], b["frame:g2"])                    # 기존 방식: 다른 틀이 움직인다
        fig = freeze(prj, col, "group", {})
        fig2 = after_edit(prj, col, free, "group", fig)
        c = _spots(layout(prj, free, "group", fig2))
        keep = [k for k in a if k != "office:0" and not k.startswith("office:0")]
        self.assertEqual({k: c[k] for k in keep}, {k: a[k] for k in keep})

    def test_frame_carries_children_and_selected_child_moves_once(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        before = _spots(layout(prj, col, "group", fig))
        fig2 = move(prj, col, "group", fig, {"move": {"frame:g1": {"dx": 50, "dy": 70}, "group:g1/collector": {"dx": 50, "dy": 70}}})
        after = _spots(layout(prj, col, "group", fig2))
        inside = [k for k in before if k == "frame:g1" or k.startswith("group:g1/")]
        self.assertTrue(inside)
        for k in inside:                                                     # 틀과 안의 상자 모두 한 번만 옮겨진다
            self.assertEqual(after[k][:2], (before[k][0] + 50, before[k][1] + 70), k)
        self.assertEqual(after["frame:g2"], before["frame:g2"])

    def test_grow_frame_to_the_left_and_up_keeps_children(self):
        """틀의 왼쪽·위 점으로 늘이기(2026-12-03 사용자 점검: 위·왼쪽으로는 크기를 바꿀 수 없었다). 화면은 틀을 옮기고 같은 만큼 키우며,
        안에 든 상자는 거리 0 으로 함께 보내 제자리에 둔다."""
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        before = _spots(layout(prj, col, "group", fig))
        kids = {k: {"dx": 0, "dy": 0} for k in before if k.startswith("group:g1/")}
        fig2 = move(prj, col, "group", fig, {"move": {"frame:g1": {"dx": -80, "dy": -40}, **kids}, "size": {"frame:g1": {"dx": 80, "dy": 40}}})
        after = _spots(layout(prj, col, "group", fig2))
        x, y, w, h = before["frame:g1"]
        self.assertEqual(after["frame:g1"], (x - 80, y - 40, w + 80, h + 40))
        for k in kids:
            self.assertEqual(after[k], before[k], k)

    def test_upper_system_and_collector_can_be_resized(self):
        """상위 시스템·망 장비·집계 장치·PLC 도 크기를 바꾼다(2026-12-03 사용자 점검: VPN 라우터 이름이 이미지에 가렸다). 두 방식 모두."""
        prj, col = _project(), _collection()
        geo = layout_hw(prj, col, 1.0, {}, False, "group")
        ids = [b["id"] for b in geo["boxes"] if b["kind"] in ("upper", "device", "collector", "plc")]
        self.assertTrue({"upper", "collector", "plc"} <= {_box(geo, i)["kind"] for i in ids})
        sized = layout_hw(prj, col, 1.0, {"size:" + i: {"dx": 40, "dy": 30} for i in ids}, False, "group")
        fig = move(prj, col, "group", freeze(prj, col, "group", {}), {"size": {i: {"dx": 40, "dy": 30} for i in ids}})
        pinned = layout(prj, col, "group", fig)
        for i in ids:
            for g in (sized, pinned):
                self.assertEqual((_box(g, i)["w"], _box(g, i)["h"]), (_box(geo, i)["w"] + 40, _box(geo, i)["h"] + 30), i)

    def test_old_location_keys_are_dropped_and_nothing_else_moves(self):
        """설치 위치를 없앤 뒤(2026-12-04 사용자 요청: 그림의 메모로 적는다) 옛 좌표 파일을 읽는다. 설치 장소 상자의 좌표(loc:<공정>|<장소>),
        그 상자에 딸린 선 손잡이, 그 상자를 가리키던 지시선의 앞뒤 순서는 조용히 버리고, 다른 상자는 저장한 자리·크기 그대로다.
        OLD 는 없애기 전의 코드로 굳힌 공정별 그림이다(test_hw_diagram._process_collection: 침지 공정에 '침지실'·'세척실' 상자,
        사슬은 그 아래 124 에서 시작)."""
        old = {"on": True, "boxes": {
            "legend": {"x": 1880.0, "y": 40.0, "w": 470.0, "h": 64.0}, "upper:MES": {"x": 845.0, "y": 90.0, "w": 320.0, "h": 90.0},
            "pframe:침지": {"x": 50.0, "y": 316.0, "w": 1265.333, "h": 1320.0},
            "loc:침지|침지실": {"x": 64.0, "y": 406.0, "w": 1267.333, "h": 50.0}, "loc:침지|세척실": {"x": 64.0, "y": 460.0, "w": 1237.333, "h": 44.0},
            "group:g1/collector": {"x": 76.0, "y": 542.0, "w": 568.667, "h": 210.0}, "group:g1/plc": {"x": 210.333, "y": 822.0, "w": 300.0, "h": 110.0},
            "group:g1/target:feeder": {"x": 64.0, "y": 1002.0, "w": 592.667, "h": 230.0},
            "group:g2/collector": {"x": 715.667, "y": 541.0, "w": 592.667, "h": 210.0},
            "group:g2/target:침지기": {"x": 708.667, "y": 810.0, "w": 592.667, "h": 230.0},
            "pframe:포장": {"x": 1339.333, "y": 1222.0, "w": 620.667, "h": 384.0}, "manual:g3": {"x": 64.0, "y": 1342.0, "w": 592.667, "h": 270.0},
            "group:g3/input:바코드 스캐너": {"x": 668.667, "y": 1342.0, "w": 592.667, "h": 170.0},
            "manual:g4": {"x": 1353.333, "y": 1342.0, "w": 592.667, "h": 240.0}, "office:mon": {"x": 2090.0, "y": 225.0, "w": 260.0, "h": 70.0}},
            "wires": {"wire:@loc:침지|침지실": {"dx": 0, "dy": 5}, "wire:@group:g1/plc:h": {"dx": 0, "dy": 9}},
            "line_z": {"group:g1/plc>loc:침지|세척실": 2}}
        from test_hw_diagram import _process_collection
        prj = _project()
        col = normalize({**_process_collection(),                                    # 옛 파일: 설치 위치 값, 장소 상자를 가리키는 지시선·그룹
                         "groups": [{**g, "location": loc} for g, loc in zip(_process_collection()["groups"], ("침지실", "침지실, 세척실", "", ""))],
                         "inner_links": [{"fig": "process", "from": "group:g1/plc", "to": "loc:침지|세척실", "arrow": True}],
                         "obj_groups": [{"fig": "process", "keys": ["loc:침지|침지실", "group:g2/collector", "manual:g3"]}]})
        self.assertTrue(all("location" not in g for g in col["groups"]))
        self.assertNotIn("inner_links", col)
        self.assertEqual(col["obj_groups"], [{"fig": "process", "keys": ["group:g2/collector", "manual:g3"]}])
        kept = {k: (p["x"], p["y"], p["w"], p["h"]) for k, p in old["boxes"].items() if not k.startswith("loc:")}
        with tempfile.TemporaryDirectory() as tmp:
            prj.base_dir = Path(tmp)
            (Path(tmp) / "hw_canvas.json").write_text(json.dumps({"process": old}, ensure_ascii=False), encoding="utf-8")
            geo = saved_layout(prj, col, "process")                                  # 작업판·문서·PPT 가 쓰는 배치(파일을 읽는다)
            self.assertEqual([b["id"] for b in geo["boxes"] if b["kind"] == "loc"], [])
            keys, spots = canvas_keys(geo["boxes"]), _spots(geo)
            got = {keys[i]: spots[i] for i in spots if _box(geo, i)["kind"] not in ("phead",)}
            self.assertEqual(got, {k: tuple(round(v, 2) for v in p) for k, p in kept.items()})   # 남은 상자는 모두 제자리, 새로 생긴 상자도 없다
            draw_hw(prj, col, geo)                                                   # 문서용 그림을 오류 없이 그린다
            fig = fill(prj, col, "process", load_fig(tmp, "process"))                # 다음 저장: 없어진 요소의 좌표를 버린다
            self.assertEqual({k: (p["x"], p["y"], p["w"], p["h"]) for k, p in fig["boxes"].items()}, kept)
            self.assertEqual(fig["wires"], {"wire:@group:g1/plc:h": {"dx": 0.0, "dy": 9.0}})
            self.assertNotIn("line_z", fig)
            self.assertEqual(_spots(layout(prj, col, "process", fig)), spots)

    def test_new_group_frames_do_not_overlap(self):
        """그룹을 여럿 더하면 새 틀은 먼저 둔 새 틀과도 겹치지 않게 둔다(2026-12-03 사용자 지적: 저장하면 그림이 겹쳐 깨졌다)."""
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        new = json.loads(json.dumps(col))
        new["groups"] += [{**col["groups"][0], "id": f"gn{n}"} for n in range(3)]
        new = normalize(new)
        geo = layout(prj, new, "group", after_edit(prj, col, new, "group", fig))
        fr = [b for b in geo["boxes"] if b["id"].startswith("frame:")]
        hit = [(a["id"], b["id"]) for i, a in enumerate(fr) for b in fr[i + 1:]
               if a["x"] < b["x"] + b["w"] - 1 and b["x"] < a["x"] + a["w"] - 1 and a["y"] < b["y"] + b["h"] - 1 and b["y"] < a["y"] + a["h"] - 1]
        self.assertEqual(hit, [])

    def test_picture_and_name_move_together(self):
        """'수정2': 이미지나 명칭 하나만 옮겨도 둘 다 같은 거리로 옮긴다. 둘 다 보내면(화면은 늘 둘 다 보낸다) 한 번만 옮긴다.
        저장된 자리가 둘이 다르면(예전 값) 이미지 값으로 붙여 그린다(2026-12-03 사용자 결정)."""
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        geo = layout(prj, col, "group", fig)
        p0, n0 = (_box(geo, "office:0")["parts"][k] for k in ("pic", "name"))
        fig = move(prj, col, "group", fig, {"part": {"office:0#name": {"dx": 10, "dy": 4}}})
        fig = move(prj, col, "group", fig, {"part": {"office:0#pic": {"dx": 5, "dy": 1}, "office:0#name": {"dx": 5, "dy": 1}}})
        self.assertEqual(fig["boxes"]["office:mon"]["parts"], {"pic": [15.0, 5.0], "name": [15.0, 5.0]})
        p1, n1 = (_box(layout(prj, col, "group", fig), "office:0")["parts"][k] for k in ("pic", "name"))
        for a, b in ((p0, p1), (n0, n1)):
            self.assertEqual([round(b[i] - a[i], 3) for i in range(4)], [15.0, 5.0, 15.0, 5.0])
        fig["boxes"]["office:mon"]["parts"] = {"pic": [2.0, 0.0], "name": [40.0, 30.0]}
        n2 = _box(layout(prj, col, "group", fig), "office:0")["parts"]["name"]
        self.assertEqual([round(n2[i] - n0[i], 3) for i in range(2)], [2.0, 0.0])

    def test_size_part_and_wire_deltas(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        geo = layout(prj, col, "group", fig)
        w0 = _box(geo, "office:0")["w"]
        pic0 = _box(geo, "office:0")["parts"]["pic"]
        bus0 = next(h for h in geo["handles"] if h["id"] == "wire:obus:0")["y"]
        fig = move(prj, col, "group", fig, {"size": {"office:0": {"dx": 60, "dy": 0}, "frame:g1": {"dx": -5000, "dy": 40}},
                                            "part": {"office:0#pic": {"dx": 7, "dy": -3}}, "wire": {"wire:obus:0": {"dx": 0, "dy": 18}}})
        fig = move(prj, col, "group", fig, {"part": {"office:0#pic": {"dx": 1, "dy": 1}}, "wire": {"wire:obus:0": {"dx": 0, "dy": 2}, "wire:없는것": {"dx": 1, "dy": 1}}})
        geo = layout(prj, col, "group", fig)
        self.assertEqual(_box(geo, "office:0")["w"], w0 + 60)
        self.assertEqual(_box(geo, "frame:g1")["w"], 60.0)                    # 틀은 60 까지 줄어든다(안에 든 것과 관계없이 사람이 정한다)
        self.assertEqual(fig["boxes"]["office:mon"]["parts"]["pic"], [8.0, -2.0])
        pic = _box(geo, "office:0")["parts"]["pic"]
        self.assertAlmostEqual(pic[1] - pic0[1], -2.0, places=3)
        self.assertAlmostEqual(next(h for h in geo["handles"] if h["id"] == "wire:obus:0")["y"] - bus0, 20, places=3)
        self.assertNotIn("wire:없는것", fig["wires"])
        with self.assertRaises(CanvasError):
            move(prj, col, "group", fig, {"move": {"office:0": {"dx": float("nan"), "dy": 0}}})
        with self.assertRaises(CanvasError):
            move(prj, col, "group", fig, {"move": {"office:0": {"dx": 1e9, "dy": 0}}})


class TestHome(unittest.TestCase):
    """원래 위치로(2026-12-04 사용자 요청: 모든 요소에). 기본 자리(자동 배치 자리)가 아닌 요소를 알려 주고(home_moves, screen 의 home),
    고른 요소만 기본 자리로 돌린다(home). 위치만 돌리고 크기는 그대로 둔다."""

    def test_only_moved_boxes_are_marked_and_only_the_picked_box_returns(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        self.assertEqual(home_moves(prj, col, "group", fig), {})             # 자동 배치 그대로면 돌릴 것이 없다(단추를 두지 않는다)
        self.assertFalse([b["id"] for b in screen(prj, col, "group", fig)["boxes"] if "home" in b])
        before = _spots(layout(prj, col, "group", fig))
        fig2 = move(prj, col, "group", fig, {"move": {"office:0": {"dx": 400, "dy": 900}, "legend": {"dx": -300, "dy": 50}},
                                             "size": {"office:0": {"dx": 60, "dy": 20}}})
        self.assertEqual(home_moves(prj, col, "group", fig2), {"office:0": (-400.0, -900.0), "legend": (300.0, -50.0)})
        marks = {b["id"]: b["home"] for b in screen(prj, col, "group", fig2)["boxes"] if "home" in b}
        self.assertEqual(marks, {"office:0": [-400.0, -900.0], "legend": [300.0, -50.0]})   # 화면에 주는 표시(기본 자리까지의 거리)
        fig3 = home(prj, col, "group", fig2, ["office:0"])
        after = _spots(layout(prj, col, "group", fig3))
        self.assertEqual(after["office:0"][:2], before["office:0"][:2])       # 기본 자리로
        self.assertEqual(after["office:0"][2:], (before["office:0"][2] + 60, before["office:0"][3] + 20))   # 크기는 그대로(크기 원래대로가 맡는다)
        self.assertEqual(after["legend"][:2], (before["legend"][0] - 300, before["legend"][1] + 50))        # 고르지 않은 상자는 그대로
        self.assertEqual({k for k in before if before[k][:2] != after[k][:2]}, {"legend"})
        self.assertEqual(home_moves(prj, col, "group", fig3), {"legend": (300.0, -50.0)})
        self.assertEqual(home(prj, col, "group", fig3, ["없는 상자", 3, "office:0"]), fig3)   # 모르는 것·이미 기본 자리인 것은 그대로

    def test_frame_returns_with_its_boxes_keeping_inner_spots(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        before = _spots(layout(prj, col, "group", fig))
        kids = [k for k in before if k.startswith("group:g1/")]
        fig2 = move(prj, col, "group", fig, {"move": {"frame:g1": {"dx": 50, "dy": 70}}})
        # 틀을 옮겨 두기만 했으면 안의 상자는 기본 자리(틀 안의 자동 자리)에 있는 것으로 본다
        self.assertEqual(home_moves(prj, col, "group", fig2), {"frame:g1": (-50.0, -70.0)})
        fig2 = move(prj, col, "group", fig2, {"move": {"group:g1/target:0": {"dx": 10, "dy": 20}}, "size": {"frame:g1": {"dx": 30, "dy": 40}}})
        self.assertEqual(home_moves(prj, col, "group", fig2), {"frame:g1": (-50.0, -70.0), "group:g1/target:0": (-10.0, -20.0)})
        fig3 = home(prj, col, "group", fig2, ["frame:g1"])                    # 틀만 돌린다: 안의 상자는 틀과 함께
        after = _spots(layout(prj, col, "group", fig3))
        x, y, w, h = before["frame:g1"]
        self.assertEqual(after["frame:g1"], (x, y, w + 30, h + 40))           # 크기는 그대로
        for k in kids:
            want = (before[k][0] + 10, before[k][1] + 20) if k == "group:g1/target:0" else before[k][:2]   # 틀 안에서 옮겨 둔 자리는 그대로
            self.assertEqual(after[k][:2], want, k)
        self.assertEqual(after["frame:g2"], before["frame:g2"])
        self.assertEqual(home_moves(prj, col, "group", fig3), {"group:g1/target:0": (-10.0, -20.0)})
        # 틀과 안의 상자를 함께 돌리면 안의 상자는 한 번만 옮겨져 틀 안의 기본 자리에 놓인다
        both = _spots(layout(prj, col, "group", home(prj, col, "group", fig2, ["group:g1/target:0", "frame:g1"])))
        self.assertEqual({k: both[k][:2] for k in kids + ["frame:g1"]}, {k: before[k][:2] for k in kids + ["frame:g1"]})
        # 안의 상자만 돌리면 옮겨 둔 틀 안의 기본 자리로 간다(틀은 그대로)
        one = _spots(layout(prj, col, "group", home(prj, col, "group", fig2, ["group:g1/target:0"])))
        self.assertEqual(one["group:g1/target:0"][:2], (before["group:g1/target:0"][0] + 50, before["group:g1/target:0"][1] + 70))
        self.assertEqual(one["frame:g1"][:2], (x + 50, y + 70))

    def test_frame_grown_to_the_left_does_not_mark_its_boxes(self):
        """틀의 왼쪽·위 점으로 크기를 바꾸면 틀의 자리만 달라지고 안의 상자는 제자리다. 그 상자에 '원래 위치로'가 생기지 않는다."""
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        kids = {b["id"]: {"dx": 0, "dy": 0} for b in layout(prj, col, "group", fig)["boxes"] if b["id"].startswith("group:g1/")}
        fig2 = move(prj, col, "group", fig, {"move": {"frame:g1": {"dx": -80, "dy": -40}, **kids}, "size": {"frame:g1": {"dx": 80, "dy": 40}}})
        self.assertEqual(set(home_moves(prj, col, "group", fig2)), {"frame:g1"})

    def test_link_label_and_wire_handles_return_to_the_line(self):
        prj = _project()
        col = normalize({**_col(mon={"host": "g1", "place": "below"}), "office_side": {"mon": "bottom"}})   # 기기 쪽 꺾인 마디에도 손잡이가 있다
        fig = freeze(prj, col, "group", {})
        self.assertEqual(fig["wires"], {})
        spot = lambda g: ({lb["id"]: (round(lb["x"], 2), round(lb["y"], 2)) for lb in g["labels"] if lb.get("id")},   # noqa: E731
                          {h["id"]: (round(h["x"], 2), round(h["y"], 2)) for h in g["handles"]})
        base = spot(layout(prj, col, "group", fig))
        fig2 = move(prj, col, "group", fig, {"wire": {"link:upper": {"dx": -600, "dy": 40}, "wire:obus:0": {"dx": 0, "dy": 22},
                                                       "wire:office:0:h": {"dx": 0, "dy": -14}}})
        self.assertEqual(set(fig2["wires"]), {"link:upper", "wire:obus:0", "wire:@office:mon:h"})
        boxes = {b["id"]: b for b in screen(prj, col, "group", fig2)["boxes"]}
        self.assertEqual(boxes["link:upper"]["wkey"], "link:upper")           # 화면이 저장본과 견줄 열쇠, 옮긴 거리는 offset
        self.assertEqual(boxes["wire:office:0:h"]["wkey"], "wire:@office:mon:h")
        self.assertEqual(boxes["link:upper"]["offset"], {"dx": -600.0, "dy": 40.0})
        self.assertIsNone(boxes["link:office"]["offset"])
        self.assertNotIn("wkey", boxes["office:0"])
        fig3 = home(prj, col, "group", fig2, ["link:upper"])                  # 통신 표기만 선 위 기본 자리로
        self.assertEqual(set(fig3["wires"]), {"wire:obus:0", "wire:@office:mon:h"})
        x, y = base[0]["link:upper"]
        self.assertEqual(spot(layout(prj, col, "group", fig3))[0]["link:upper"], (x, y + 22))   # 옮겨 둔 집계 선 위(선은 그대로다)
        fig4 = home(prj, col, "group", fig3, ["wire:office:0:h", "wire:obus:0"])   # 선 손잡이(상자에 딸린 것은 상자 열쇠로 저장한다)
        self.assertEqual(fig4["wires"], {})
        self.assertEqual(spot(layout(prj, col, "group", fig4)), base)
        self.assertEqual(fig4["boxes"], fig["boxes"])                        # 상자는 움직이지 않는다

    def test_moved_picture_piece_returns_with_its_box(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        fig2 = move(prj, col, "group", fig, {"part": {"office:0#pic": {"dx": 7, "dy": -3}}})
        self.assertEqual(home_moves(prj, col, "group", fig2), {"office:0": (0.0, 0.0)})   # 상자는 제자리여도 조각을 옮겼으면 돌릴 것이 있다
        self.assertEqual(home(prj, col, "group", fig2, ["office:0#pic"]), fig)             # 조각을 골라 보내도 그 상자를 돌린다

    def test_process_space_returns_with_its_groups(self):
        prj, col = _project(), _col(mon={"space": "포장", "place": "below"})
        fig = freeze(prj, col, "process", {})
        before = _spots(layout(prj, col, "process", fig))
        fig2 = move(prj, col, "process", fig, {"move": {"pframe:포장": {"dx": -120, "dy": 300}}})
        moved = {k for k, v in _spots(layout(prj, col, "process", fig2)).items() if v != before[k]}
        self.assertTrue({"pframe:포장", "pframe:포장/head", "office:0"} <= moved)   # 공정명 띠와 안의 기기가 틀과 함께 옮겨졌다
        self.assertEqual(set(home_moves(prj, col, "process", fig2)), {"pframe:포장"})
        self.assertEqual(_spots(layout(prj, col, "process", home(prj, col, "process", fig2, ["pframe:포장"]))), before)


class TestStructureChanges(unittest.TestCase):
    def test_new_target_gets_a_free_spot_and_frame_grows_once(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        before = _spots(layout(prj, col, "group", fig))
        new = apply_edit(col, prj, {"op": "add_target", "id": "g1", "ref": "mon"})
        fig2 = after_edit(prj, col, new, "group", fig)
        geo = layout(prj, new, "group", fig2)
        after = _spots(geo)
        nb = next(b for b in geo["boxes"] if b["kind"] == "target" and b.get("ref") == "mon" and b["id"].startswith("group:g1/"))
        self.assertIn("group:g1/target:mon", fig2["boxes"])
        for k, v in before.items():                                          # 있던 상자는 제자리(틀은 크기만 늘 수 있다)
            if k == "frame:g1" or k.startswith("lframe:"):
                self.assertEqual(after[k][:2], v[:2], k)
                self.assertGreaterEqual(after[k][2], v[2])
                self.assertGreaterEqual(after[k][3], v[3])
            else:
                self.assertEqual(after[k], v, k)
        fr = _box(geo, "frame:g1")
        self.assertLessEqual(nb["x"] + nb["w"], fr["x"] + fr["w"] + 0.01)      # 새 대상 설비는 틀 안에 들어 있고
        self.assertLessEqual(nb["y"] + nb["h"], fr["y"] + fr["h"] + 0.01)
        sibs = [b for b in geo["boxes"] if b.get("frame") == "frame:g1" and b is not nb and b["kind"] not in ("phead", "slot")]
        hit = [s["id"] for s in sibs if nb["x"] < s["x"] + s["w"] - 2 and s["x"] < nb["x"] + nb["w"] - 2
               and nb["y"] < s["y"] + s["h"] - 2 and s["y"] < nb["y"] + nb["h"] - 2]
        self.assertEqual(hit, [])                                            # 다른 상자와 겹치지 않는다
        self.assertEqual(fill(prj, new, "group", fig2), fig2)                # 다시 채워도 그대로(한 번만 늘린다)

    def test_only_boxes_whose_text_changed_are_resized(self):
        """데이터 항목을 더한 집계 장치만 그만큼 높아진다. 같은 줄의 다른 집계 장치는 자동 높이가 함께 늘어도(줄 맞춤) 그대로 둔다."""
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        extra = ["전력량", "온도", "압력", "유량", "진동", "소음", "속도", "수위"]
        more = normalize({**col, "groups": [{**g, "data": g["data"] + extra} if g["id"] == "g1" else g for g in col["groups"]]})
        auto0, auto1 = (layout_hw(prj, c, 1.0, {}, False, "group") for c in (col, more))
        grow = _box(auto1, "group:g1/collector")["h"] - _box(auto0, "group:g1/collector")["h"]
        self.assertGreater(grow, 0)
        self.assertGreater(_box(auto1, "group:g2/collector")["h"], _box(auto0, "group:g2/collector")["h"])   # 자동 배치는 같은 줄을 함께 늘린다
        fig2 = after_edit(prj, col, more, "group", fig)
        self.assertAlmostEqual(fig2["boxes"]["group:g1/collector"]["h"], fig["boxes"]["group:g1/collector"]["h"] + grow, places=2)
        rest = {k: v for k, v in fig2["boxes"].items() if k != "group:g1/collector"}
        self.assertEqual(rest, {k: v for k, v in fig["boxes"].items() if k != "group:g1/collector"})
        noted = normalize({**col, "notes": [{"id": "n1", "pos": {"group": [100, 100]}, "lines": ["짧은 글"]}]})
        figN = freeze(prj, noted, "group", {})
        longer = normalize({**noted, "notes": [{**noted["notes"][0], "lines": ["훨씬 더 긴 글을 적은 메모입니다", "둘째 줄"]}]})
        figN2 = after_edit(prj, noted, longer, "group", figN)
        self.assertGreater(figN2["boxes"]["note:n1"]["w"], figN["boxes"]["note:n1"]["w"])   # 메모는 글에 맞춰 너비·높이 모두
        self.assertGreater(figN2["boxes"]["note:n1"]["h"], figN["boxes"]["note:n1"]["h"])
        self.assertEqual((figN2["boxes"]["note:n1"]["x"], figN2["boxes"]["note:n1"]["y"]), (figN["boxes"]["note:n1"]["x"], figN["boxes"]["note:n1"]["y"]))

    def test_merged_line_frame_encloses_pinned_group_frames(self):
        """한 틀로 묶으면 새 묶음 틀이 좌표가 있는 그룹 틀(옮겨 둔 자리 그대로)을 감싼다. 그룹 틀은 움직이지 않는다."""
        prj = _project()
        col = normalize({**_collection(), "lines": []})
        fig = move(prj, col, "group", freeze(prj, col, "group", {}), {"move": {"frame:g2": {"dx": 150, "dy": 220}}})
        before = _spots(layout(prj, col, "group", fig))
        merged = apply_edit(col, prj, {"op": "merge_groups", "ids": ["g1", "g2"]})
        fig2 = after_edit(prj, col, merged, "group", fig)
        geo = layout(prj, merged, "group", fig2)
        after = _spots(geo)
        lf = next(b for b in geo["boxes"] if b["id"].startswith("lframe:"))
        for g in ("frame:g1", "frame:g2"):
            self.assertEqual(after[g][:2], before[g][:2], g)
            fb = _box(geo, g)
            self.assertTrue(lf["x"] <= fb["x"] and fb["x"] + fb["w"] <= lf["x"] + lf["w"] and lf["y"] <= fb["y"] and fb["y"] + fb["h"] <= lf["y"] + lf["h"], g)

    def test_column_order_change_moves_frames(self):
        """그룹 순서를 바꾸면(move_group) 저장한 틀 자리도 새 순서로 바뀐다(2026-12-03 사용자 점검: 좌표 방식이라 순서를 바꿔도 그림이
        그대로였다). 틀 안 상자는 틀을 따라가고, 틀 사이 간격은 그대로다."""
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        before = _spots(layout(prj, col, "group", fig))
        new = normalize(apply_edit(col, prj, {"op": "move_group", "id": "g2", "before": "g1"}))
        after = _spots(layout(prj, new, "group", after_edit(prj, col, new, "group", fig)))
        f1, f2 = before["frame:g1"], before["frame:g2"]
        gap = f2[0] - (f1[0] + f1[2])
        self.assertEqual(after["frame:g2"][:2], (f1[0], f2[1]))
        self.assertAlmostEqual(after["frame:g1"][0], f1[0] + f2[2] + gap, places=2)
        dx = after["frame:g1"][0] - f1[0]
        self.assertAlmostEqual(after["group:g1/collector"][0], before["group:g1/collector"][0] + dx, places=2)
        same = after_edit(prj, col, col, "group", fig)                         # 순서가 그대로면 옮기지 않는다
        self.assertEqual(_spots(layout(prj, col, "group", same))["frame:g1"], f1)

    def test_removed_and_renamed_elements(self):
        prj, col = _project(), _collection()
        fig = move(prj, col, "group", freeze(prj, col, "group", {}), {"move": {"upper:1": {"dx": 300, "dy": 0}}})
        spot = fig["boxes"]["upper:VPN 라우터"]
        gone = apply_edit(col, prj, {"op": "remove_office", "index": 0})
        fig2 = after_edit(prj, col, gone, "group", fig)
        self.assertNotIn("office:mon", fig2["boxes"])                         # 뺀 기기의 좌표는 버린다
        self.assertIn("office:PC - 생산량", fig2["boxes"])                    # 순번이 당겨져도 다른 기기의 좌표는 그대로
        self.assertEqual(fig2["boxes"]["office:PC - 생산량"], fig["boxes"]["office:PC - 생산량"])
        renamed = normalize({**col, "upper": ["MES", "방화벽", "Edge PC"]})   # 이름만 바꾼 상위 시스템: 같은 자리의 좌표를 새 열쇠로 옮긴다
        fig3 = after_edit(prj, col, renamed, "group", fig)
        self.assertNotIn("upper:VPN 라우터", fig3["boxes"])
        self.assertEqual((fig3["boxes"]["upper:방화벽"]["x"], fig3["boxes"]["upper:방화벽"]["y"]), (spot["x"], spot["y"]))

    def test_new_group_frame_does_not_overlap_pinned_frames(self):
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        before = _spots(layout(prj, col, "group", fig))
        new = normalize({**col, "groups": col["groups"] + [{"id": "g3", "collector": "col", "kind": "new", "targets": ["mon"], "data": ["전력"]}]})
        fig2 = after_edit(prj, col, new, "group", fig)
        geo = layout(prj, new, "group", fig2)
        after = _spots(geo)
        self.assertEqual({k: after[k] for k in before if not k.startswith("lframe:")}, {k: v for k, v in before.items() if not k.startswith("lframe:")})
        f3 = _box(geo, "frame:g3")
        for other in ("frame:g1", "frame:g2"):
            o = _box(geo, other)
            self.assertFalse(f3["x"] < o["x"] + o["w"] - 2 and o["x"] < f3["x"] + f3["w"] - 2 and f3["y"] < o["y"] + o["h"] - 2 and o["y"] < f3["y"] + f3["h"] - 2)
        inner = [b for b in geo["boxes"] if b["id"].startswith("group:g3/")]
        self.assertTrue(inner)
        for b in inner:                                                      # 새 틀 안의 상자는 틀과 함께 간다
            self.assertTrue(f3["x"] - 1 <= b["x"] and b["x"] + b["w"] <= f3["x"] + f3["w"] + 1, b["id"])


class TestFileAndSavedLayout(unittest.TestCase):
    def test_save_load_and_figures_are_separate(self):
        prj, col = _project(), _collection()
        with tempfile.TemporaryDirectory() as tmp:
            prj.base_dir = Path(tmp)
            self.assertIsNone(load_fig(tmp, "group"))
            fig, changed = ensure(prj, col, "group")
            self.assertTrue(changed)
            save_fig(tmp, "group", fig)
            save_fig(tmp, "process", {**freeze(prj, col, "process", {}), "on": True})
            self.assertEqual(load_fig(tmp, "group"), fig)
            self.assertEqual(ensure(prj, col, "group"), (fig, False))
            self.assertTrue(load_fig(tmp, "process")["on"])
            save_fig(tmp, "group", None)                                      # 한 그림만 지운다
            self.assertIsNone(load_fig(tmp, "group"))
            self.assertIsNotNone(load_fig(tmp, "process"))
            save_fig(tmp, "process", None)
            self.assertFalse((Path(tmp) / "hw_canvas.json").exists())
            (Path(tmp) / "hw_canvas.json").write_text("{깨진 파일", encoding="utf-8")
            self.assertIsNone(load_fig(tmp, "group"))                         # 읽지 못하면 없는 것으로(기존 방식으로 그린다)

    def test_saved_layout_follows_the_canvas_only_when_on(self):
        prj, col = _project(), _collection()
        with tempfile.TemporaryDirectory() as tmp:
            prj.base_dir = Path(tmp)
            save_offsets(tmp, {"office:0": {"dx": -300, "dy": 200}}, "group")
            old = _spots(saved_layout(prj, col, "group"))
            fig = move(prj, col, "group", freeze(prj, col, "group"), {"move": {"office:0": {"dx": 0, "dy": 500}}})
            save_fig(tmp, "group", fig)
            self.assertEqual(_spots(saved_layout(prj, col, "group")), old)    # 아직 쓰는 중이 아니다: 기존 방식 그림
            save_fig(tmp, "group", {**fig, "on": True})
            new = _spots(saved_layout(prj, col, "group"))
            self.assertEqual(new["office:0"][:2], (old["office:0"][0], old["office:0"][1] + 500))
            a = render(prj, col, mode="group")                                # 작업판·문서 그림도 같은 배치
            b = draw_hw(prj, col, layout(prj, col, "group", fig))
            self.assertIsNone(ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox())
            self.assertEqual(_spots(saved_layout(prj, col, "process")), _spots(layout_hw(prj, col, 1.0, {}, False, "process")))   # 다른 그림은 그대로
            sc = screen(prj, col, "group", fig)
            self.assertTrue(sc["fixed"])
            self.assertTrue(all(b.get("offset") is None for b in sc["boxes"] if b["kind"] not in ("wire", "link")))

    def test_sync_after_edit_updates_saved_canvas(self):
        prj, col = _project(), _collection()
        with tempfile.TemporaryDirectory() as tmp:
            prj.base_dir = Path(tmp)
            sync_after_edit(tmp, prj, col, col)                               # 좌표 배치가 없으면 만들지 않는다
            self.assertFalse((Path(tmp) / "hw_canvas.json").exists())
            save_fig(tmp, "group", {**freeze(prj, col, "group", {}), "on": True})
            new = apply_edit(col, prj, {"op": "add_target", "id": "g2", "ref": "mon"})
            sync_after_edit(tmp, prj, col, new)
            fig = load_fig(tmp, "group")
            self.assertIn("group:g2/target:mon", fig["boxes"])
            self.assertTrue(fig["on"])

    def test_dialog_preview_uses_the_canvas_in_edit2(self):
        """'수정2' 창의 미리 보기(_canvas)는 작업판과 같은 좌표 배치로 그린다(2026-12-04 사용자 지적: 틀을 옮겨 둔 뒤 그룹 '수정'을 누르면
        미리 보기가 옮기기 전 위치 조정 그림으로 돌아갔다). 고친 구성의 새 상자는 after_edit 처럼 채우고, 파일은 바꾸지 않는다.
        '수정' 창(_canvas 없음)은 지금처럼 위치 조정 그림이다."""
        import io
        from PIL import Image
        from layout_server import App
        prj, col = _project(), _collection()
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj.save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            prj.base_dir = pdir
            fig = move(prj, col, "group", freeze(prj, col, "group"), {"move": {"frame:g1": {"dx": 0, "dy": 400}}})
            save_fig(tmp, "group", {**fig, "on": True})
            files = {p.name: p.read_bytes() for p in pdir.iterdir()}
            app = App(pdir)
            want = {b["id"]: (b["x"], b["y"]) for b in screen(prj, col, "group", fig)["boxes"]}
            draft = json.loads(json.dumps(col))
            draft["groups"][1]["data"] = ["수온", "가동 시간"]                # 그룹 칸에서 고치는 중(저장 전)
            draft["groups"][1]["targets"].append("mon")
            for req in ({**draft, "_figure": "group", "_canvas": 1}, {**col, "_figure": "group", "_canvas": 1}):
                pack = app.hw_preview_pack(dict(req))
                got = {b["id"]: (b["x"], b["y"]) for b in pack["boxes"]}
                self.assertEqual(got["frame:g1"], want["frame:g1"])          # 옮겨 둔 틀이 제자리에 있다
                geo = app.preview_geometry("hw", dict(req))                  # 반영 전 상자(바뀌는 곳 견주기)도 같은 배치
                self.assertEqual({b["id"]: (b["x"], b["y"]) for b in geo["boxes"]}["frame:g1"], want["frame:g1"])
                with Image.open(io.BytesIO(app.hw_preview(dict(req)))) as im:
                    self.assertEqual(im.width, 1600)
            n = lambda req: sum(b["id"].startswith("group:g2/target:") for b in app.hw_preview_pack(req)["boxes"])   # noqa: E731
            self.assertEqual(n({**draft, "_figure": "group", "_canvas": 1}), n({**col, "_figure": "group", "_canvas": 1}) + 1)   # 더한 대상 설비
            old = {b["id"]: (b["x"], b["y"]) for b in app.hw_preview_pack({**col, "_figure": "group"})["boxes"]}
            self.assertNotEqual(old["frame:g1"], want["frame:g1"])          # '수정' 창은 위치 조정 그림(좌표 배치를 쓰지 않는다)
            self.assertEqual({p.name: p.read_bytes() for p in pdir.iterdir()}, files)   # 파일은 그대로

    def test_clean_fig_rejects_bad_values(self):
        for bad in (None, {}, {"boxes": []}, {"boxes": {"a": 1}}, {"boxes": {"a": {"x": "1", "y": 0}}}, {"boxes": {"a": {"x": True, "y": 0}}},
                    {"boxes": {"a": {"x": 0, "y": 0, "w": 10}}}, {"boxes": {"a": {"x": 0, "y": 1e12}}}):
            with self.subTest(bad=bad):
                with self.assertRaises(CanvasError):
                    clean_fig(bad)
        ok = clean_fig({"boxes": {"a": {"x": 1, "y": 2, "w": 30, "h": 40, "parts": {"pic": [1, 2], "모름": [0, 0]}, "extra": 1}},
                        "wires": {"wire:net": {"dx": 0, "dy": 0}, "wire:trunk": {"dx": 3}}})
        self.assertEqual(ok, {"on": False, "boxes": {"a": {"x": 1.0, "y": 2.0, "w": 30.0, "h": 40.0, "parts": {"pic": [1.0, 2.0]}}},
                              "wires": {"wire:trunk": {"dx": 3.0, "dy": 0.0}}})

    def test_canvas_keys_fall_back_to_ids_for_duplicates(self):
        boxes = [{"id": "upper:0", "kind": "upper", "ref": "MES"}, {"id": "upper:1", "kind": "upper", "ref": "MES"}, {"id": "legend", "kind": "legend"}]
        self.assertEqual(canvas_keys(boxes), {"upper:0": "upper:MES", "upper:1": "upper:1", "legend": "legend"})
        self.assertTrue(hasattr(hw_canvas, "sync_after_edit"))


class TestLeaderLines(unittest.TestCase):
    """지시선(메모의 inner_links 선, 2026-12-03 사용자 점검): 넓힌 상자에서도 보이는 그림에 닿고, 상자와 함께 앞뒤를 판정한다."""

    def _setup(self, tmp):
        from PIL import Image
        from hw_diagram import link_key
        Image.new("RGB", (100, 100), "#3366AA").save(Path(tmp) / "dip.png")    # 정사각 그림: 넓은 칸에서는 가운데에 좁게 그려진다
        prj = _project()
        prj.base_dir = Path(tmp)
        col = normalize({**_collection(), "pictures": {"침지기": "dip.png"},
                         "notes": [{"id": "n1", "pos": {"group": [200, 150]}, "lines": ["메모"]}]})
        fig = freeze(prj, col, "group", {})
        geo = layout(prj, col, "group", fig)
        tb = next(b for b in geo["boxes"] if b["id"] == "group:g2/target:0")
        col = normalize({**col, "inner_links": [{"fig": "group", "from": "note:n1", "to": link_key(tb)}]})
        keys = canvas_keys(geo["boxes"])
        sx, sy = geo["shift"]
        tp = fig["boxes"][keys[tb["id"]]]
        tp["w"] = 900.0                                                       # 상자를 넓힌다(사진 칸도 넓어진다)
        nb = next(b for b in geo["boxes"] if b["id"] == "note:n1")
        fig["boxes"][keys["note:n1"]].update(x=tp["x"] - 400, y=tp["y"] + tp["h"] / 2 - nb["h"] / 2)   # 메모는 왼쪽 같은 높이
        return prj, col, fig

    def test_leader_ends_at_visible_picture_of_widened_box(self):
        from hw_diagram import pic_seen
        with tempfile.TemporaryDirectory() as tmp:
            prj, col, fig = self._setup(tmp)
            geo = layout(prj, col, "group", fig)
            tb = next(b for b in geo["boxes"] if b["id"] == "group:g2/target:0")
            ln = next(x for x in geo["lines"] if x.get("ilink") == 0)
            slot, seen = tb["parts"]["pic"], pic_seen(prj, col, tb)
            self.assertGreater(seen[0], slot[0] + 100)                        # 그림은 넓은 칸 가운데에 좁게
            self.assertEqual(ln["pts"][-1][0], seen[0])                       # 선은 칸 끝이 아니라 보이는 그림의 왼쪽에 닿는다

    def test_leader_line_is_ordered_with_boxes(self):
        from hw_diagram import draw_stack
        with tempfile.TemporaryDirectory() as tmp:
            prj, col, fig = self._setup(tmp)
            geo = layout(prj, col, "group", fig)
            stack = [("line" if k == "line" else v["id"]) for k, v in draw_stack(geo["boxes"], geo["lines"])]
            ends = next(x for x in geo["lines"] if x.get("ilink") == 0)["ends"]
            self.assertGreater(stack.index("line"), max(stack.index(e) for e in ends))   # 기본: 두 끝 상자 위
            ln = next(x for x in geo["lines"] if x.get("ilink") == 0)
            y, x1 = ln["pts"][-1][1], ln["pts"][-1][0]
            tb = next(b for b in geo["boxes"] if b["id"] == "group:g2/target:0")

            def ink(f):                                                       # 상자 안, 그림 왼쪽 선 자리의 어두운 화소 수(흰 바탕 상자가 덮는 자리)
                im = draw_hw(prj, col, layout(prj, col, "group", f)).convert("RGB")
                return sum(1 for x in range(int(tb["x"]) + 20, int(x1) - 10) for dy in (-1, 0, 1)
                           if sum(im.getpixel((x, int(y) + dy))) < 200)
            self.assertGreater(ink(fig), 50)                                  # 선이 상자 위에 보인다
            back = hw_canvas.order(prj, col, "group", fig, ["ilink:0"], "back")
            self.assertEqual(list(back["line_z"].values()), [min(back["line_z"].values())])
            self.assertEqual(clean_fig(back), back)                            # 선의 순서도 저장된다
            g = layout(prj, col, "group", back)
            self.assertEqual([k for k, _ in draw_stack(g["boxes"], g["lines"])][0], "line")   # 맨 뒤로: 상자보다 먼저 그린다
            self.assertEqual(ink(back), 0)                                     # 흰 상자가 선을 덮는다
            with self.assertRaises(CanvasError):
                hw_canvas.order(prj, col, "group", fig, ["ilink:9"], "front")


class TestServerApi(unittest.TestCase):
    """화면이 쓰는 경로(layout_server.App.hw_canvas): 열기, 옮기기, 통째로 바꾸기, 쓰기, 예상 경로. 구성을 고치면 좌표 배치도 맞춘다."""

    def _app(self, tmp):
        import json
        from layout_server import App
        pdir = Path(tmp)
        _project().save(pdir / "project.json")
        (pdir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
        save_offsets(pdir, {"office:0": {"dx": -200, "dy": 120}}, "group")
        return App(pdir)

    def test_open_move_use_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self._app(tmp)
            box = lambda r, i: next(b for b in r["boxes"] if b["id"] == i)   # noqa: E731
            old = app.hw_geometry(False, "group")
            r = app.hw_canvas({"figure": "group", "do": "open"})
            self.assertTrue(r["ok"] and r["canvas"]["boxes"] and r["on"] is False and r["canvas"] is not None, r.get("errors"))
            self.assertEqual({(b["id"], b["x"], b["y"], b["w"], b["h"]) for b in r["boxes"]}, {(b["id"], b["x"], b["y"], b["w"], b["h"]) for b in old["boxes"]})
            self.assertIsNone(box(r, "office:0")["offset"])                   # 좌표 방식의 상자에는 옮긴 거리가 없다
            snap = r["canvas"]
            m = app.hw_canvas({"figure": "group", "do": "move", "move": {"office:0": {"dx": 30, "dy": -40}}})
            self.assertEqual((box(m, "office:0")["x"], box(m, "office:0")["y"]), (box(r, "office:0")["x"] + 30, box(r, "office:0")["y"] - 40))
            self.assertNotIn("fixed", app.hw_geometry(False, "group"))        # 아직 쓰는 중이 아니다: 작업판은 기존 방식 그림
            self.assertEqual(box(app.hw_geometry(False, "group"), "office:0")["x"], box(old, "office:0")["x"])
            u = app.hw_canvas({"figure": "group", "do": "use", "on": True})
            self.assertTrue(u["on"])
            g = app.hw_geometry(False, "group")
            self.assertTrue(g["fixed"])
            self.assertEqual(box(g, "office:0")["x"], box(m, "office:0")["x"])
            self.assertEqual(app.hw_png(False, "group"), app.hw_png(False, "group", canvas=True))   # 작업판 그림도 이 배치
            self.assertNotIn("fixed", app.hw_geometry(False, "process"))      # 다른 그림은 그대로
            # 구성을 고치면(어느 창에서든) 좌표 배치도 맞춘다: 새 대상 설비의 좌표가 생기고 있던 상자는 그대로
            e = app.edit_collection({"op": "add_target", "id": "g2", "ref": "mon"})
            self.assertTrue(e["ok"], e)
            fig = load_fig(tmp, "group")
            self.assertIn("group:g2/target:mon", fig["boxes"])
            self.assertEqual(fig["boxes"]["office:mon"], u["canvas"]["boxes"]["office:mon"])
            # 통째로 바꾸기(실행 취소·닫을 때 되돌리기): 모르는 열쇠는 버리고 빠진 상자는 첫 자리를 채운다
            s = app.hw_canvas({"figure": "group", "do": "set", "canvas": {**snap, "boxes": {**snap["boxes"], "없는 상자": {"x": 0, "y": 0, "w": 10, "h": 10}}}})
            self.assertTrue(s["ok"])
            self.assertNotIn("없는 상자", s["canvas"]["boxes"])
            self.assertIn("group:g2/target:mon", s["canvas"]["boxes"])
            self.assertEqual(s["canvas"]["boxes"]["office:mon"], snap["boxes"]["office:mon"])
            bad = app.hw_canvas({"figure": "group", "do": "move", "move": {"office:0": {"dx": "x", "dy": 0}}})
            self.assertFalse(bad["ok"])
            self.assertFalse(app.hw_canvas({"figure": "group", "do": "모름"})["ok"])
            # 기존 '수정' 창(legacy): 수정2 배치를 켠 그림이어도 위치 조정 그림을 보고, 그 창에서 저장하면 기존 방식으로 돌아간다(배치는 남는다)
            app.hw_canvas({"figure": "group", "do": "use", "on": True})
            self.assertTrue(app.hw_geometry(False, "group")["fixed"])
            self.assertNotIn("fixed", app.hw_geometry(False, "group", legacy=True))
            self.assertIs(app.hw_geometry(False, "group", legacy=True)["canvas_on"], True)   # 기존 창이 끌 그림을 안다
            self.assertIs(app.hw_geometry(False, "process", legacy=True)["canvas_on"], False)
            self.assertEqual(app.hw_png(False, "group", legacy=True), app.hw_png(False, "group", canvas=False, legacy=True))
            self.assertNotEqual(app.hw_png(False, "group", legacy=True), app.hw_png(False, "group"))
            app.save_hw_layout({"boxes": {"office:0": {"dx": -200, "dy": 120}}, "figure": "group"})   # 기존 창의 끌기: 배치는 그대로 켜져 있다
            self.assertTrue(load_fig(tmp, "group")["on"])
            app.hw_canvas({"figure": "group", "do": "use", "on": False})                              # 기존 창의 '저장'이 끈다
            self.assertFalse(load_fig(tmp, "group")["on"])
            self.assertNotIn("fixed", app.hw_geometry(False, "group"))
            r = app.hw_canvas({"figure": "process", "do": "use", "on": False})                       # 배치가 없는 그림은 만들지 않는다
            self.assertTrue(r["ok"] and r["canvas"] is None)
            self.assertIsNone(load_fig(tmp, "process"))
            gone = app.hw_canvas({"figure": "group", "do": "set", "canvas": None})
            self.assertTrue(gone["ok"] and gone["canvas"] is None)
            self.assertIsNone(load_fig(tmp, "group"))
            self.assertNotIn("fixed", app.hw_geometry(False, "group"))

    def test_drop_changes_membership_only_inside_another_frame(self):
        """끌어 놓기(docs/hw_canvas_plan.md 4.4, 2026-12-03 사용자 결정): 놓은 자리가 소속을 정한다. 다른 틀 안이면 붙이고, 모든 틀 밖이면 뗀다."""
        import json
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_col(mon={"host": "g1", "place": "below"}), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            box = lambda r, i: next(b for b in r["boxes"] if b["id"] == i)   # noqa: E731
            r = app.hw_canvas({"figure": "group", "do": "open"})
            mon, g2 = box(r, "office:0"), box(r, "frame:g2")
            far = app.hw_canvas({"figure": "group", "do": "drop", "id": "office:0", "dx": 0, "dy": 900})   # 모든 틀 밖: 붙일 곳을 뗀다(12-03 사용자 결정)
            self.assertTrue(far["ok"] and far["changed"] is True, far)
            # 이 그림(그룹별)에서만 뗀다(2026-12-07): 공정별 그림에서 붙어 있던 곳(붙인 그룹 g1 의 공정)은 space 로 남는다
            self.assertEqual(app.collection().get("office_at"), {"mon": {"space": "침지", "place": "below"}})
            self.assertIsNone(box(far, "office:0")["frame"])
            self.assertEqual(box(far, "office:0")["y"], mon["y"] + 900)                      # 놓은 자리 그대로(떼어도 오른쪽 열로 가지 않는다)
            mon = box(far, "office:0")
            dx, dy = g2["x"] + g2["w"] / 2 - (mon["x"] + mon["w"] / 2), g2["y"] + g2["h"] / 2 - (mon["y"] + mon["h"] / 2)
            into = app.hw_canvas({"figure": "group", "do": "drop", "id": "office:0", "dx": dx, "dy": dy})    # 다른 그룹 틀 안: 붙일 곳이 바뀐다
            self.assertTrue(into["ok"] and into["changed"], into)
            self.assertEqual(app.collection()["office_at"]["mon"]["host"], "g2")
            got = box(into, "office:0")
            self.assertAlmostEqual(got["x"] + got["w"] / 2, g2["x"] + g2["w"] / 2, places=0)   # 놓은 자리에 그대로
            self.assertAlmostEqual(got["y"] + got["h"] / 2, g2["y"] + g2["h"] / 2, places=0)
            self.assertEqual((box(into, "frame:g2")["x"], box(into, "frame:g2")["w"], box(into, "frame:g2")["h"]), (g2["x"], g2["w"], g2["h"]))   # 틀은 그대로

    def test_two_office_devices_dropped_into_an_empty_process_frame(self):
        """집계 장치가 없는 사람 입력 그룹의 빈 공정 틀에 서로 다른 연결 기기 둘을 끌어 놓는다(2026-12-04 사용자 요청: 태블릿 PC 와 바코드 스캐너를
        한 틀에 나란히). 둘 다 그 공정에 붙고 놓은 자리에 머문다. 둘째를 놓아도 첫째와 틀은 움직이지 않는다. 다시 열어도 같다."""
        import json
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            col = normalize({"upper": ["MES"], "columns": "process", "office": ["mon", "pop", "PC - 생산량"], "groups": [
                {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동"]},
                {"id": "g2", "collector": "", "manual": True, "process": "포장"}]})
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            box = lambda r, i: next(b for b in r["boxes"] if b["id"] == i)   # noqa: E731
            spot = lambda r, i: (box(r, i)["x"], box(r, i)["y"], box(r, i)["w"], box(r, i)["h"])   # noqa: E731
            r = app.hw_canvas({"figure": "process", "do": "open"})
            self.assertTrue(r["ok"], r.get("errors"))
            f0 = spot(r, "pframe:포장")
            self.assertNotIn("manual:g2", {b["id"] for b in r["boxes"]})          # 틀만 있다
            want = {}
            for oid, fx in (("office:0", 0.27), ("office:1", 0.73)):
                r = app.hw_canvas({"figure": "process", "do": "open"})
                b, f = box(r, oid), box(r, "pframe:포장")
                cx, cy = f["x"] + f["w"] * fx, f["y"] + f["h"] * 0.6
                d = app.hw_canvas({"figure": "process", "do": "drop", "id": oid, "dx": cx - (b["x"] + b["w"] / 2), "dy": cy - (b["y"] + b["h"] / 2)})
                self.assertTrue(d["ok"] and d["changed"], d)
                want[oid] = (cx - b["w"] / 2, cy - b["h"] / 2)
                for k, (x, y) in want.items():                                   # 놓은 자리 그대로(먼저 놓은 것도 움직이지 않는다)
                    self.assertAlmostEqual(box(d, k)["x"], x, places=1)
                    self.assertAlmostEqual(box(d, k)["y"], y, places=1)
                    self.assertEqual(box(d, k)["frame"], "pframe:포장")
                self.assertEqual(spot(d, "pframe:포장"), f0)                      # 틀은 그대로
            self.assertEqual(app.collection()["office_at"], {"mon": {"space": "포장"}, "pop": {"space": "포장"}})
            # 선: 두 상자 모두 TCP-IP 가로선 하나에서 내려온 가지(점)가 닿는다
            geo = layout(app.project(), app.collection(), "process", load_fig(tmp, "process"))
            tops = []
            for oid in want:
                b = _box(geo, oid)
                hit = [ln for ln in geo["lines"] if ln.get("dot") and abs(ln["pts"][-1][0] - (b["x"] + b["w"] / 2)) < 1
                       and b["y"] - 1 <= ln["pts"][-1][1] <= b["y"] + b["h"]]
                self.assertEqual(len(hit), 1, oid)
                tops.append(hit[0]["dot"][1])
            self.assertEqual(tops[0], tops[1])                                    # 같은 높이의 가로선에서 갈라진다
            again = app.hw_canvas({"figure": "process", "do": "open"})            # 다시 열어도 같다
            for k, (x, y) in want.items():
                self.assertAlmostEqual(box(again, k)["x"], x, places=1)
                self.assertEqual(box(again, k)["frame"], "pframe:포장")
            # 그룹별 그림: 빈 그룹 틀에도 놓을 수 있다(그 그룹에 붙는다)
            r = app.hw_canvas({"figure": "group", "do": "open"})
            b, f = box(r, "office:2"), box(r, "frame:g2")
            d = app.hw_canvas({"figure": "group", "do": "drop", "id": "office:2", "dx": f["x"] + f["w"] / 2 - (b["x"] + b["w"] / 2),
                               "dy": f["y"] + f["h"] / 2 - (b["y"] + b["h"] / 2)})
            self.assertTrue(d["ok"] and d["changed"], d)
            # 공정별 그림에서는 붙이지 않은 그대로 둔다(loose, 2026-12-07). 공정별 그림에서 붙인 두 기기의 값도 그대로다
            self.assertEqual(app.collection()["office_at"], {"mon": {"space": "포장"}, "pop": {"space": "포장"}, "PC - 생산량": {"host": "g2", "loose": True}})
            self.assertEqual(box(d, "office:2")["frame"], "frame:g2")

    def test_new_process_frame_keeps_its_band_clear_of_the_frame_above(self):
        """새 공정 틀을 좌표 있는 틀 아래로 내릴 때 공정명 띠 높이만큼 더 띄운다(2026-12-04: 빈 공정 틀을 더하면 띠가 위 틀의 아래쪽을 덮었다)."""
        prj = _project()
        old = normalize({"upper": ["MES"], "columns": "process", "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "포장", "targets": ["feeder"], "data": ["가동"]}]})
        fig = freeze(prj, old, "process", {})
        new = normalize({**old, "groups": old["groups"] + [{"id": "g2", "collector": "", "manual": True, "process": "침지"}]})
        geo = layout(prj, new, "process", after_edit(prj, old, new, "process", fig))
        up, head = _box(geo, "pframe:포장"), _box(geo, "pframe:침지/head")
        self.assertEqual(_spots(geo)["pframe:포장"], _spots(layout(prj, old, "process", fig))["pframe:포장"])   # 있던 틀은 그대로
        overlap = head["x"] < up["x"] + up["w"] and up["x"] < head["x"] + head["w"] and head["y"] < up["y"] + up["h"] and up["y"] < head["y"] + head["h"]
        self.assertFalse(overlap, (head, up))

    def test_auto_place_and_fit_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self._app(tmp)
            box = lambda r, i: next(b for b in r["boxes"] if b["id"] == i)   # noqa: E731
            r = app.hw_canvas({"figure": "group", "do": "open"})
            f0, t0, g2 = box(r, "frame:g1"), box(r, "group:g1/target:0"), box(r, "frame:g2")
            m = app.hw_canvas({"figure": "group", "do": "move", "move": {"group:g1/target:0": {"dx": 40, "dy": 700}, "frame:g2": {"dx": 0, "dy": 90}}})
            self.assertEqual((box(m, "frame:g1")["w"], box(m, "frame:g1")["h"]), (f0["w"], f0["h"]))   # 틀은 따라 늘지 않는다
            fit = app.hw_canvas({"figure": "group", "do": "fit", "id": "frame:g1"})                     # 내용에 맞춤: 누를 때만 늘린다
            ff, tt = box(fit, "frame:g1"), box(fit, "group:g1/target:0")
            self.assertGreaterEqual(ff["y"] + ff["h"], tt["y"] + tt["h"])
            self.assertEqual((tt["x"], tt["y"]), (t0["x"] + 40, t0["y"] + 700))                         # 안의 상자는 움직이지 않는다
            self.assertFalse(app.hw_canvas({"figure": "group", "do": "fit", "id": "office:0"})["ok"])
            auto = app.hw_canvas({"figure": "group", "do": "auto", "ids": ["frame:g1"]})                # 고른 틀만 자동 자리로
            self.assertEqual((box(auto, "group:g1/target:0")["x"], box(auto, "group:g1/target:0")["y"]), (t0["x"], t0["y"]))
            self.assertEqual((box(auto, "frame:g1")["w"], box(auto, "frame:g1")["h"]), (f0["w"], f0["h"]))
            self.assertEqual(box(auto, "frame:g2")["y"], g2["y"] + 90)                                   # 고르지 않은 틀은 그대로
            whole = app.hw_canvas({"figure": "group", "do": "auto"})                                    # 전체: 초안 배치로
            self.assertEqual(box(whole, "frame:g2")["y"], g2["y"])                                       # 옮겼던 틀이 초안 자리로
            self.assertEqual(box(whole, "group:g1/target:0")["y"], t0["y"])
            self.assertEqual(whole["on"], auto["on"])

    def test_home_returns_saved_elements_to_auto_spots(self):
        """원래 위치로(2026-12-04 사용자 요청): 예전에 옮겨 저장한 상자·통신 표기도 기본 자리로 돌릴 수 있다(do: home). 화면은 상자의 home 으로
        단추를 둘지 정한다."""
        with tempfile.TemporaryDirectory() as tmp:
            app = self._app(tmp)                                              # 연결 기기 하나를 옮겨 둔 그림(위치 조정 → 좌표로 굳힌다)
            box = lambda r, i: next(b for b in r["boxes"] if b["id"] == i)   # noqa: E731
            r = app.hw_canvas({"figure": "group", "do": "open"})
            self.assertEqual({b["id"]: b["home"] for b in r["boxes"] if "home" in b}, {"office:0": [200.0, -120.0]})
            m = app.hw_canvas({"figure": "group", "do": "move", "wire": {"link:office": {"dx": -500, "dy": 60}}, "size": {"office:0": {"dx": 40, "dy": 0}}})
            self.assertEqual(box(m, "link:office")["offset"], {"dx": -500.0, "dy": 60.0})
            h = app.hw_canvas({"figure": "group", "do": "home", "ids": ["office:0", "link:office"]})
            self.assertTrue(h["ok"], h.get("errors"))
            self.assertEqual((box(h, "office:0")["x"], box(h, "office:0")["y"]), (box(r, "office:0")["x"] + 200, box(r, "office:0")["y"] - 120))
            self.assertEqual(box(h, "office:0")["w"], box(r, "office:0")["w"] + 40)                     # 크기는 그대로
            self.assertIsNone(box(h, "link:office")["offset"])
            self.assertEqual((box(h, "link:office")["x"], box(h, "link:office")["y"]), (box(r, "link:office")["x"], box(r, "link:office")["y"]))
            self.assertFalse([b["id"] for b in h["boxes"] if "home" in b])
            self.assertEqual(load_fig(tmp, "group"), h["canvas"])                                       # 저장되었다
            for b in r["boxes"]:                                              # 다른 상자는 그대로
                if b["id"].split("#")[0] not in ("office:0", "link:office") and b["kind"] not in ("wire", "ilink"):
                    self.assertEqual((box(h, b["id"])["x"], box(h, b["id"])["y"]), (b["x"], b["y"]), b["id"])

    def test_z_order_front_back(self):
        """앞뒤 순서(2026-12-03 사용자 요청): 맨 앞으로·뒤로·앞으로·뒤로. 그림·화면·PPT 가 z 가 작은 것부터 그린다(틀은 늘 아래)."""
        from hw_diagram import geometry_for_screen, z_order
        prj, col = _project(), _collection()
        fig = freeze(prj, col, "group", {})
        geo = layout(prj, col, "group", fig)
        ids = [b["id"] for b in geo["boxes"] if b["kind"] in ("target", "office")][:2]
        a, b = ids
        f1 = hw_canvas.order(prj, col, "group", fig, [a], "front")
        order_ = [x["id"] for x in z_order(layout(prj, col, "group", f1)["boxes"])]
        self.assertEqual(order_[-1], a)                                     # 맨 앞으로: 가장 나중에 그린다
        f2 = hw_canvas.order(prj, col, "group", f1, [a], "back")
        self.assertEqual([x["id"] for x in z_order(layout(prj, col, "group", f2)["boxes"])][0], a)
        f3 = hw_canvas.order(prj, col, "group", f2, [a], "front")
        f3 = hw_canvas.order(prj, col, "group", f3, [b], "front")
        last = [x["id"] for x in z_order(layout(prj, col, "group", f3)["boxes"])][-2:]
        self.assertEqual(last, [a, b])
        scr = [x["id"] for x in geometry_for_screen(prj, col, False, "group", {}, geo=layout(prj, col, "group", f3))["boxes"] if x["kind"] != "part"]
        self.assertLess(scr.index(a), scr.index(b))                          # 화면도 같은 순서(나중 것이 위)
        self.assertEqual(clean_fig(f3), f3)                                  # z 는 저장된다
        with self.assertRaises(CanvasError):
            hw_canvas.order(prj, col, "group", fig, [a], "모름")
        im1, im2 = draw_hw(prj, col, layout(prj, col, "group", f2)), draw_hw(prj, col, layout(prj, col, "group", f3))
        self.assertEqual(im1.size, im2.size)

    def test_route_preview_and_versions(self):
        from diagram_versions import list_versions, restore_version, save_version
        with tempfile.TemporaryDirectory() as tmp:
            app = self._app(tmp)
            app.hw_canvas({"figure": "group", "do": "open"})
            before = (Path(tmp) / "hw_canvas.json").read_text(encoding="utf-8")
            first = load_fig(tmp, "group")
            r = app.hw_canvas({"figure": "group", "do": "route", "move": {"office:0": {"dx": 0, "dy": 300}}, "ids": ["office:0"]})
            self.assertTrue(r["ok"] and r["lines"], r)                        # 옮긴 기기에 이어지는 선이 새 자리로 온다
            self.assertEqual((Path(tmp) / "hw_canvas.json").read_text(encoding="utf-8"), before)   # 파일은 바꾸지 않는다
            self.assertEqual(app.hw_canvas({"figure": "group", "do": "route", "move": {}, "ids": ["office:0"]})["lines"], [])
            st = app.hw_canvas({"figure": "group", "do": "route", "move": {"office:0": {"dx": 0, "dy": 300}}, "ids": ["office:0"], "tol": 400})
            self.assertIn("straight", st)                                       # 멈춘 자리: 이어진 선을 곧게 하는 옮김(12-03)
            self.assertTrue(st["straight"]["x"] or st["straight"]["y"])
            # 그림 버전: 좌표 배치도 함께 저장하고 되돌린다. 배치가 없던 버전으로 돌리면 배치도 없앤다
            v0 = save_version(tmp, "hw", "수동", "배치 있음")
            app.hw_canvas({"figure": "group", "do": "move", "move": {"office:0": {"dx": 77, "dy": 0}}})
            moved = load_fig(tmp, "group")
            restore_version(tmp, "hw", v0["v"] if isinstance(v0, dict) else v0)
            self.assertNotEqual(load_fig(tmp, "group"), moved)
            self.assertEqual(load_fig(tmp, "group"), first)             # 저장한 버전의 배치로 돌아온다
            self.assertTrue(list_versions(tmp, "hw"))


class TestOfficeInstances(unittest.TestCase):
    """같은 연결 기기를 여러 번 놓으면 좌표도 놓은 것마다 따로다(2026-12-04 사용자 요청). 열쇠는 "office:pop", "office:pop~2"."""

    def _col(self):
        return normalize({**_col(), "office": ["pop", "pop~2", "PC - 생산량"]})

    def test_each_instance_has_its_own_pin(self):
        prj, col = _project(), self._col()
        fig = freeze(prj, col, "group", {})
        self.assertIn("office:pop", fig["boxes"])
        self.assertIn("office:pop~2", fig["boxes"])
        self.assertFalse(any(k.startswith("office:1") for k in fig["boxes"]))       # 열쇠가 겹쳐 상자 id 로 물러나지 않는다
        before = _spots(layout(prj, col, "group", fig))
        fig2 = move(prj, col, "group", fig, {"move": {"office:1": {"dx": -700, "dy": 400}}})
        after = _spots(layout(prj, col, "group", fig2))
        self.assertEqual({k for k in before if before[k] != after[k]}, {"office:1"})   # 둘째 것만 옮겨진다
        self.assertEqual(fig2["boxes"]["office:pop"], fig["boxes"]["office:pop"])
        # 첫째 것을 빼면 둘째 것이 office:0 이 되지만 좌표는 제 열쇠의 것 그대로다(첫째 것의 자리로 가지 않는다)
        gone = apply_edit(col, prj, {"op": "remove_office", "index": 0})
        self.assertEqual(gone["office"], ["pop~2", "PC - 생산량"])
        fig3 = after_edit(prj, col, gone, "group", fig2)
        self.assertNotIn("office:pop", fig3["boxes"])
        self.assertEqual(fig3["boxes"]["office:pop~2"], fig2["boxes"]["office:pop~2"])
        self.assertEqual(_spots(layout(prj, gone, "group", fig3))["office:0"][:2], after["office:1"][:2])
        # 다시 하나 더 놓으면 새 열쇠(pop)의 좌표를 새로 받는다
        again = apply_edit(gone, prj, {"op": "add_office", "ref": "pop"})
        self.assertEqual(again["office"], ["pop~2", "PC - 생산량", "pop"])
        fig4 = after_edit(prj, gone, again, "group", fig3)
        self.assertIn("office:pop", fig4["boxes"])
        self.assertEqual(fig4["boxes"]["office:pop~2"], fig2["boxes"]["office:pop~2"])

    def test_drop_into_a_frame_attaches_only_that_instance(self):
        prj, col = _project(), self._col()
        fig = freeze(prj, col, "group", {})
        geo = layout(prj, col, "group", fig)
        b, f = _box(geo, "office:1"), _box(geo, "frame:g1")
        dx, dy = f["x"] + f["w"] / 2 - (b["x"] + b["w"] / 2), f["y"] + f["h"] - 40 - (b["y"] + b["h"] / 2)
        ops, _, _ = hw_canvas.drop_ops("group", geo["boxes"], "office:1", dx, dy)
        new = col
        for op in ops:
            new = apply_edit(new, prj, op)
        # 그룹별 그림에서 끌어 놓은 것은 그 그림의 붙일 곳만 바꾼다(2026-12-07): 공정별 그림에서는 붙이지 않은 그대로(loose)
        self.assertEqual(new["office_at"], {"pop~2": {"host": "g1", "loose": True}})


class TestFrameCarriesWhatIsInside(unittest.TestCase):
    """틀 안에 보이는 것은 틀과 함께 움직인다(2026-12-07 사용자 목표: 장소 이름·데이터 항목을 메모로 적어 공정 틀 안에 배치한다. Figma 의 프레임과
    같게). 전에는 틀에 딸린 상자(frame)만 따라가고 도면 메모와 붙이지 않은 연결 기기는 틀 안에 놓여 있어도 제자리에 남았다."""

    def _setup(self, mode="process"):
        prj = _project()
        col = normalize({"upper": ["MES"], "columns": "process", "office": ["mon", "pop", "PC - 생산량"], "office_at": {"mon": {"space": "포장"}},
                         "groups": [{"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동"]},
                                    {"id": "g2", "collector": "", "manual": True, "process": "포장"}]})
        fig = freeze(prj, col, mode, {})
        f = _box(layout(prj, col, mode, fig), "pframe:포장" if mode == "process" else "frame:g2")
        sx, sy = layout(prj, col, mode, fig)["shift"]
        fx, fy = f["x"] - sx, f["y"] - sy
        # 메모 둘(틀 안 n1, 틀 밖 n2)과 붙이지 않은 연결 기기 하나(pop)를 틀 안에 놓는다
        col = normalize({**col, "notes": [{"id": "n1", "pos": {mode: [fx + 20, fy + 20]}, "lines": ["포장실"], "style": "memo"},
                                          {"id": "n2", "pos": {mode: [fx, fy + 6000]}, "lines": ["밖"], "style": "memo"}]})   # 어느 틀에도 들지 않는 자리
        fig = fill(prj, col, mode, fig)
        b = _box(layout(prj, col, mode, fig), "office:1")
        fig = move(prj, col, mode, fig, {"move": {"office:1": {"dx": fx + 60 - (b["x"] - sx), "dy": fy + 120 - (b["y"] - sy)}}})
        return prj, col, fig, f["id"]

    def _moved(self, prj, col, mode, a, b):
        x, y = _spots(layout(prj, col, mode, a)), _spots(layout(prj, col, mode, b))
        # 공정명 띠(틀과 하나라 틀을 따라 다시 놓인다)와 이미지·명칭 조각은 뺀다
        return {k: (round(y[k][0] - x[k][0], 1), round(y[k][1] - x[k][1], 1)) for k in x if x[k][:2] != y[k][:2] and "#" not in k and not k.endswith("/head")}

    def test_note_and_loose_device_inside_the_frame_move_with_it(self):
        for mode in ("process", "group"):
            with self.subTest(mode):
                prj, col, fig, fr = self._setup(mode)
                self.assertEqual(hw_canvas.within_map(layout(prj, col, mode, fig)["boxes"], col, mode), {"note:n1": fr, "office:1": fr})
                out = move(prj, col, mode, fig, {"move": {fr: {"dx": 100, "dy": -40}}})
                got = self._moved(prj, col, mode, fig, out)
                want = {fr: (100.0, -40.0), "note:n1": (100.0, -40.0), "office:1": (100.0, -40.0)}
                if mode == "process":
                    want.update({"office:0": (100.0, -40.0)})                                # 틀에 붙인 기기(전부터 따라갔다)
                self.assertEqual(got, want)                                                      # 틀 밖 메모(n2)와 다른 것은 그대로
                # 화면에 주는 상자에 놓인 틀(within)이 실린다(끄는 동안 함께 옮겨 보인다)
                scr = {b["id"]: b for b in screen(prj, col, mode, out)["boxes"]}
                self.assertEqual((scr["note:n1"].get("within"), scr["office:1"].get("within"), scr["note:n2"].get("within")), (fr, fr, None))

    def test_ridden_distance_is_not_a_move_of_its_own(self):
        """틀에 실려 옮겨진 것만으로 메모에 '원래 위치로'가 생기지 않는다(home 없음). 틀을 '원래 위치로' 돌리면 함께 돌아온다."""
        prj, col, fig, fr = self._setup()
        before = home_moves(prj, col, "process", fig)
        self.assertNotIn("note:n1", before)                                                      # 처음 둔 자리
        out = move(prj, col, "process", fig, {"move": {fr: {"dx": 100, "dy": -40}}})
        self.assertEqual(out["boxes"]["note:n1"]["hb"], [100.0, -40.0])
        away = home_moves(prj, col, "process", out)
        self.assertNotIn("note:n1", away)
        self.assertEqual(away[fr], (-100.0, 40.0))
        self.assertEqual(away["office:1"], before["office:1"])                                   # 틀 안에서의 기본 자리까지의 거리는 그대로다
        back = home(prj, col, "process", out, [fr])
        self.assertEqual(self._moved(prj, col, "process", fig, back), {})                         # 틀과 안의 것이 모두 처음 자리로
        self.assertNotIn("hb", back["boxes"]["note:n1"])
        # 틀과 메모를 함께 골라 돌려도 메모는 한 번만 옮겨진다
        both = home(prj, col, "process", out, [fr, "note:n1"])
        self.assertEqual(self._moved(prj, col, "process", fig, both), {})

    def test_selected_inner_note_moves_once_and_resize_moves_nothing(self):
        prj, col, fig, fr = self._setup()
        out = move(prj, col, "process", fig, {"move": {fr: {"dx": 50, "dy": 0}, "note:n1": {"dx": 50, "dy": 0}}})
        self.assertEqual(self._moved(prj, col, "process", fig, out)["note:n1"], (50.0, 0.0))     # 함께 고른 것은 두 번 옮기지 않는다
        self.assertNotIn("hb", out["boxes"]["note:n1"])                                          # 제 거리로 옮긴 것이라 실려 간 거리가 아니다
        grown = move(prj, col, "process", fig, {"size": {fr: {"dx": 80, "dy": 60}}})
        self.assertEqual(self._moved(prj, col, "process", fig, grown), {})                        # 크기만 바꾸면 안의 것은 그대로
        # 왼쪽·위로 늘이기(화면은 틀을 옮기고 안의 것에 거리 0 을 함께 보낸다, hwFrameSizeEnd): 안의 것은 제자리
        left = move(prj, col, "process", fig, {"move": {fr: {"dx": -60, "dy": 0}, "note:n1": {"dx": 0, "dy": 0}, "office:1": {"dx": 0, "dy": 0},
                                                        "office:0": {"dx": 0, "dy": 0}}, "size": {fr: {"dx": 60, "dy": 0}}})
        self.assertEqual(set(self._moved(prj, col, "process", fig, left)), {fr})

    def test_group_member_outside_follows_the_rest_of_its_group(self):
        """그룹으로 묶은 것 가운데 틀 밖으로 삐져나온 메모는 그룹의 나머지가 든 틀을 따른다."""
        prj, col, fig, fr = self._setup()
        col = normalize({**col, "obj_groups": [{"fig": "process", "keys": ["office:mon", "note:n2"]}]})   # mon 은 틀에 붙인 기기, n2 는 틀 밖
        out = move(prj, col, "process", fig, {"move": {fr: {"dx": 30, "dy": 30}}})
        self.assertEqual(self._moved(prj, col, "process", fig, out)["note:n2"], (30.0, 30.0))

    def test_device_added_into_a_frame_avoids_what_is_placed_there(self):
        """공정 틀에 바로 더한 연결 기기(add_office 의 space): 연결 기기 크기로, 틀 안에 놓인 다른 기기와 겹치지 않는 자리에 둔다."""
        prj, col, fig, fr = self._setup()
        new = apply_edit(col, prj, {"op": "add_office", "ref": "pop", "space": "포장"})
        out = after_edit(prj, col, new, "process", fig)
        geo = layout(prj, new, "process", out)
        nb, f = _box(geo, "office:3"), _box(geo, fr)
        self.assertEqual((nb["frame"], nb["w"]), (fr, _box(geo, "office:1")["w"]))               # 오른쪽 열에서 끌어 넣은 것과 같은 너비
        for other in ("office:0", "office:1"):
            o = _box(geo, other)
            self.assertFalse(nb["x"] < o["x"] + o["w"] - 2 and o["x"] < nb["x"] + nb["w"] - 2 and nb["y"] < o["y"] + o["h"] - 2 and o["y"] < nb["y"] + nb["h"] - 2,
                             (other, nb, o))
        self.assertTrue(f["x"] <= nb["x"] and nb["x"] + nb["w"] <= f["x"] + f["w"] and nb["y"] + nb["h"] <= f["y"] + f["h"])   # 틀이 감싼다(좁으면 한 번 늘린다)
        self.assertEqual(self._moved(prj, new, "process", fig, out).keys() - {"office:3"}, set())   # 다른 상자는 움직이지 않는다
        # 사람이 좁힌 틀(자동 배치의 칸보다 좁다)에 더해도 틀의 가로 범위 안에 두고 틀을 넓히지 않는다(넓히면 옆 틀과 겹친다)
        f0 = _box(layout(prj, col, "process", fig), fr)
        slim = move(prj, col, "process", fig, {"size": {fr: {"dx": 300 - f0["w"], "dy": 400}}})
        geo = layout(prj, new, "process", after_edit(prj, col, new, "process", slim))
        nb, f = _box(geo, "office:3"), _box(geo, fr)
        self.assertEqual(f["w"], 300)
        self.assertTrue(f["x"] <= nb["x"] and nb["x"] + nb["w"] <= f["x"] + f["w"], (nb, f))


class TestGroupDropAndCopy(unittest.TestCase):
    """서버 경로(layout_server.App.hw_canvas): 그룹째 끌어 놓기와 복제(2026-12-07)."""

    def _app(self, tmp):
        from layout_server import App
        pdir = Path(tmp)
        _project().save(pdir / "project.json")
        col = normalize({"upper": ["MES"], "columns": "process", "office": ["mon", "pop"], "office_style": {"pop": {"border": "dashed"}},
                         "notes": [{"id": "n1", "pos": {"process": [1500, 300]}, "lines": ["작업자", "품명"], "style": "memo", "fill": "none"}],
                         "obj_groups": [{"fig": "process", "keys": ["office:pop", "note:n1"]}],
                         "groups": [{"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동"]},
                                    {"id": "g2", "collector": "", "manual": True, "process": "포장"}]})
        (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
        return App(pdir)

    def test_dragging_a_group_into_a_frame_attaches_its_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self._app(tmp)
            box = lambda r, i: next(b for b in r["boxes"] if b["id"] == i)   # noqa: E731
            r = app.hw_canvas({"figure": "process", "do": "open"})
            dev, note, f = box(r, "office:1"), box(r, "note:n1"), box(r, "pframe:포장")
            self.assertTrue(dev["outline"] and dev.get("frame") is None)
            dx, dy = f["x"] + f["w"] / 2 - (dev["x"] + dev["w"] / 2), f["y"] + f["h"] / 2 - (dev["y"] + dev["h"] / 2)
            mv = {"office:1": {"dx": dx, "dy": dy}, "note:n1": {"dx": dx, "dy": dy}}
            d = app.hw_canvas({"figure": "process", "do": "drop", "ids": ["office:1"], "dx": dx, "dy": dy, "move": mv})
            self.assertTrue(d["ok"] and d["changed"], d)
            self.assertEqual(app.collection()["office_at"], {"pop": {"space": "포장"}})           # 그룹의 기기가 놓인 틀에 붙는다
            got, gn = box(d, "office:1"), box(d, "note:n1")
            self.assertEqual((got["frame"], got["outline"], got["w"], got["h"]), ("pframe:포장", True, dev["w"], dev["h"]))   # 외곽선·크기 그대로
            self.assertEqual((round(got["x"] - dev["x"], 1), round(got["y"] - dev["y"], 1)), (round(dx, 1), round(dy, 1)))    # 놓은 자리 그대로
            self.assertEqual((round(gn["x"] - note["x"], 1), round(gn["y"] - note["y"], 1)), (round(dx, 1), round(dy, 1)))    # 메모도 같은 거리
            self.assertEqual(box(d, "pframe:포장")["x"], f["x"])
            # 틀 밖으로 그룹째 끌면 이 그림에서 뗀다
            out = app.hw_canvas({"figure": "process", "do": "drop", "ids": ["office:1"], "dx": 0, "dy": -2000,
                                 "move": {"office:1": {"dx": 0, "dy": -2000}, "note:n1": {"dx": 0, "dy": -2000}}})
            self.assertTrue(out["ok"] and out["changed"], out)
            self.assertNotIn("office_at", app.collection())
            self.assertIsNone(box(out, "office:1").get("frame"))

    def test_copy_makes_the_same_box_next_to_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self._app(tmp)
            box = lambda r, i: next(b for b in r["boxes"] if b["id"] == i)   # noqa: E731
            r = app.hw_canvas({"figure": "process", "do": "open"})
            app.hw_canvas({"figure": "process", "do": "move", "size": {"office:1": {"dx": 0, "dy": 150}}})   # 늘인 외곽선도 그대로 복제된다
            r = app.hw_canvas({"figure": "process", "do": "open"})
            dev, note = box(r, "office:1"), box(r, "note:n1")
            c = app.hw_canvas({"figure": "process", "do": "copy", "keys": ["office:pop", "note:n1"], "dx": 40, "dy": 40})
            self.assertTrue(c["ok"], c)
            self.assertEqual(sorted(c["made"]), ["note:n2", "office:2"])
            col = app.collection()
            self.assertEqual((col["office"], col["office_style"]), (["mon", "pop", "pop~2"], {"pop": {"border": "dashed"}, "pop~2": {"border": "dashed"}}))
            self.assertIn({"fig": "process", "keys": ["office:pop~2", "note:n2"]}, col["obj_groups"])
            nd, nn = box(c, "office:2"), box(c, "note:n2")
            self.assertEqual((nd["x"] - dev["x"], nd["y"] - dev["y"], nd["w"], nd["h"], nd["outline"]), (40, 40, dev["w"], dev["h"], True))
            self.assertEqual((nn["x"] - note["x"], nn["y"] - note["y"], nn["w"], nn["h"]), (40, 40, note["w"], note["h"]))
            self.assertEqual((box(c, "office:1")["x"], box(c, "note:n1")["x"]), (dev["x"], note["x"]))   # 원래 것은 그대로
            again = app.hw_canvas({"figure": "process", "do": "copy", "keys": ["office:pop"], "dx": 40, "dy": 40})   # POP 은 2대뿐이다
            self.assertFalse(again["ok"])
            self.assertIn("모두 놓았습니다", again["errors"][0])


if __name__ == "__main__":
    unittest.main()
