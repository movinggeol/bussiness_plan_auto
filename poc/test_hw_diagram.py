"""2.1 HW 구성도(라인 묶음 양식) 테스트: 자동 배치, 상자 위치 조정, 열 틀과 함께 옮겨지는 상자, 서버 주소.

실행: python -m unittest test_hw_diagram   (poc 폴더에서)
"""
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from collection import normalize, validate
from equipment import Equipment, Project, is_red
from equipment import project_colors
from hw_diagram import (EMPTY_SPACE_H, WRAP_PAD, draw_hw, geometry_for_screen, layout_hw, load_offsets, office_source, render,
                        save_offsets, upper_boxes)


def _project() -> Project:
    return Project("테스트", "사업", ["침지", "포장"], [
        Equipment("col", "데이터 수집장치", qty_new={"침지": 2}),
        Equipment("feeder", "콩 자동 투입기", qty_new={"침지": 1}),
        Equipment("pop", "POP", qty_new={"침지": 2}),
        Equipment("mon", "관제 모니터", qty_new={"포장": 1}),
        Equipment("vpn", "VPN 라우터", qty_new={"-": 1}, cost_type="NW"),
    ])


def _collection() -> dict:
    return normalize({
        "upper": ["MES", "VPN 라우터", "Edge PC"], "office": ["mon", "PC - 생산량"],
        "lines": [{"name": "두부라인_제조실", "groups": ["g1", "g2"]}],
        "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "targets": ["feeder"], "plc": True, "port": "RS485",
             "port_down": "RS232C", "data": ["가동 시간"], "inputs": [{"ref": "pop", "data": ["생산실적"]}, "바코드 프린터"]},
            {"id": "g2", "collector": "col", "kind": "new", "targets": ["침지기"], "plc": False, "data": ["수온"]},
        ]})


def _box(geo, bid):
    return next(b for b in geo["boxes"] if b["id"] == bid)


class TestLayout(unittest.TestCase):
    def test_structure_ids_and_lines(self):
        geo = layout_hw(_project(), _collection())
        ids = {b["id"] for b in geo["boxes"]}
        for want in ("legend", "upper:0", "upper:2", "line:두부라인_제조실", "frame:g1", "group:g1/collector", "group:g1/plc",
                     "group:g1/target:0", "group:g1/input:0", "group:g1/input:1", "frame:g2", "office:0", "office:1"):
            self.assertIn(want, ids)
        self.assertNotIn("group:g2/plc", ids)
        line, f1, f2 = _box(geo, "line:두부라인_제조실"), _box(geo, "frame:g1"), _box(geo, "frame:g2")
        self.assertAlmostEqual(line["x"], f1["x"])                                   # 라인 머리 띠가 두 열에 걸친다
        self.assertAlmostEqual(line["x"] + line["w"], f2["x"] + f2["w"])
        texts = [lb["text"] for lb in geo["labels"]]
        self.assertIn("RS485", texts)
        self.assertIn("RS232C", texts)
        self.assertIn("OPC-UA", texts)

    def test_frame_offset_moves_its_column_and_lines_follow(self):
        prj, col = _project(), _collection()
        base = layout_hw(prj, col)
        moved = layout_hw(prj, col, offsets={"frame:g1": {"dx": 30, "dy": 100}, "group:g1/plc": {"dx": 10, "dy": 0}, "없는:상자": {"dx": 1, "dy": 1}})
        for bid, ddx in (("frame:g1", 30), ("group:g1/collector", 30), ("group:g1/input:0", 30), ("group:g1/plc", 40)):
            self.assertAlmostEqual(_box(moved, bid)["x"] - _box(base, bid)["x"], ddx, msg=bid)
        self.assertEqual(_box(moved, "frame:g2")["x"], _box(base, "frame:g2")["x"])     # 다른 열은 그대로
        self.assertEqual(moved["unused"], ["없는:상자"])
        head = _box(moved, "group:g1/collector")
        hx = head["x"] + head["w"] / 2
        self.assertTrue(any(ln["pts"][-1] == (hx, head["y"] - WRAP_PAD) for ln in moved["lines"]))   # 선이 옮긴 집계 장치의 묶음 상자에 닿는다

    def test_bounds_grow_when_something_leaves_the_picture(self):
        """상자·선이 기본 영역 밖으로 나가면 그림 영역을 그 너머까지 넓힌다(2026-11-24 사용자 요청: 왼쪽 밖으로 나간 선이 잘려 안 보였다).
        나가지 않으면 지금까지와 같은 크기다."""
        from hw_diagram import W
        prj, col = _project(), _collection()
        base = layout_hw(prj, col)
        self.assertEqual(base["w"], W)
        left = layout_hw(prj, col, offsets={"frame:g1": {"dx": -600, "dy": 0}})
        self.assertGreaterEqual(min(b["x"] for b in left["boxes"]), 0)                 # 왼쪽으로 나간 만큼 모두 밀어 그림 안에 둔다
        self.assertGreaterEqual(min(p[0] for ln in left["lines"] for p in ln["pts"]), 0)
        self.assertGreater(left["w"], W)                                                # 밀린 만큼 오른쪽도 넓어진다
        right = layout_hw(prj, col, offsets={"office:0": {"dx": 900, "dy": 0}})
        box = _box(right, "office:0")
        self.assertGreater(right["w"], box["x"] + box["w"])
        im = draw_hw(prj, col, right)
        self.assertEqual(im.width, int(right["w"]))
        up = layout_hw(prj, col, offsets={"upper:0": {"dx": 0, "dy": -300}})
        self.assertGreaterEqual(min(b["y"] for b in up["boxes"]), 0)

    def test_per_row_setting_wraps_columns(self):
        """HW 구성도 한 줄의 칸 수를 데이터 수집 구성에서 정한다(per_row, 2026-11-24 사용자 요청). 없으면 자동."""
        prj = _project()
        auto = layout_hw(prj, _collection())
        self.assertEqual(_box(auto, "frame:g1")["y"], _box(auto, "frame:g2")["y"])      # 자동: 두 열이 한 줄
        one = _collection()
        one["per_row"] = 1
        self.assertEqual(normalize(one)["per_row"], 1)
        geo = layout_hw(prj, normalize(one))
        self.assertGreater(_box(geo, "frame:g2")["y"], _box(geo, "frame:g1")["y"] + _box(geo, "frame:g1")["h"] - 1)   # 한 줄에 한 칸
        self.assertNotIn("per_row", normalize({**_collection(), "per_row": "많이"}))

    def test_stacked_device_line_does_not_pass_through_the_device_above(self):
        """넓은 POP 오른쪽에 위아래로 쌓인 프린터·스캐너(2026-12-03 사용자 점검): 아래 기기(스캐너)의 TCP-IP 선이 위 기기(프린터)를
        뚫고 내려가 그 뒤에 가려졌다. 아래 기기는 옆으로 내려가 잇는다."""
        prj = Project("t", "s", ["포장"], [Equipment("col", "데이터 수집장치", qty_new={"-": 1}), Equipment("pop", "POP", qty_new={"-": 1}),
                      Equipment("pr", "바코드 프린터", qty_new={"-": 1}), Equipment("sc", "바코드 스캐너", qty_new={"-": 1})])
        col = normalize({"upper": ["MES"], "groups": [{"id": "g1", "collector": "col", "kind": "new", "process": "포장", "targets": [],
                         "data": ["x"], "inputs": [{"ref": "pop", "data": ["생산실적"]}, {"ref": "pr"}, {"ref": "sc"}]}]})
        for mode in ("process", "group"):
            geo = layout_hw(prj, col, mode=mode)
            pr, sc = _box(geo, "group:g1/input:1"), _box(geo, "group:g1/input:2")
            self.assertGreater(sc["y"], pr["y"] + pr["h"] - 1, mode)          # 위아래로 쌓였다
            for ln in geo["lines"]:
                for (x0, y0), (x1, y1) in zip(ln["pts"], ln["pts"][1:]):
                    if x0 == x1:                                          # 세로 선이 프린터 안을 지나지 않는다
                        crosses = pr["x"] < x0 < pr["x"] + pr["w"] and min(y0, y1) < pr["y"] + pr["h"] and max(y0, y1) > pr["y"] + pr["h"]
                        self.assertFalse(crosses, (mode, ln["pts"]))
            ends = [ln["pts"][-1] for ln in geo["lines"] if ln.get("dot")]
            self.assertIn((sc["x"], sc["y"] + 60.0), [tuple(p) for p in ends], mode)   # 스캐너 왼쪽에 닿는다

    def test_quantity_mark_is_what_the_box_says(self):
        """집계 장치·입력 장치 이름 뒤 수량은 상자마다 적은 대수만 붙인다(2026-12-03 사용자 결정: 상자 하나로만 나올 때 기준정보 전체
        수량을 붙이던 규칙은 그룹을 더하면 '태블릿 PC 4'가 '태블릿 PC'로 바뀌어 오락가락했다). 1대는 표기 없음, 신규 숫자·기존 괄호."""
        from hw_diagram import qty_mark
        prj, col = _project(), _collection()
        geo = layout_hw(prj, col)
        for bid in ("group:g1/collector", "group:g1/input:0", "office:0", "office:1"):
            self.assertEqual(qty_mark(prj, _box(geo, bid), geo["boxes"]), "", bid)   # POP 은 기준정보 신규 2대지만 상자 하나에 적은 것이 없다
        col["groups"][0]["counts"] = {"c:col": 2, "i:pop": 3}
        geo = layout_hw(prj, normalize(col))
        self.assertEqual(qty_mark(prj, _box(geo, "group:g1/collector"), geo["boxes"]), " 2")
        self.assertEqual(qty_mark(prj, _box(geo, "group:g1/input:0"), geo["boxes"]), " 3")
        self.assertEqual(qty_mark(prj, _box(geo, "group:g2/collector"), geo["boxes"]), "")

    def test_link_labels_sit_above_lines_and_no_wireless_text(self):
        """통신 표기는 선 바로 위의 띠(OPC-UA 분홍, TCP-IP 하늘색), 무선은 글자로 적지 않는다(2026-11-24 사용자 요청)."""
        from hw_diagram import link_fill, link_pill
        prj, col = _project(), _collection()
        col["groups"][1]["link"] = "무선"
        geo = layout_hw(prj, col)
        self.assertNotIn("무선", [lb["text"] for lb in geo["labels"]])
        opc = next(lb for lb in geo["labels"] if lb["text"] == "OPC-UA")
        x0, y0, x1, y1 = link_pill(opc, 100)
        self.assertLess(y1, opc["y"])                                                     # 띠의 아래 끝이 선보다 위
        self.assertEqual((link_fill("OPC-UA"), link_fill("TCP-IP")), ("#F4B6C2", "#9DC3E6"))
        self.assertFalse(is_red(link_fill("OPC-UA")))
        # 띠는 끌어 옮긴다(link:upper, link:office). 선은 그대로이고, 화면 손잡이도 나온다
        moved = layout_hw(prj, col, offsets={"link:upper": {"dx": 120, "dy": -40}})
        m = next(lb for lb in moved["labels"] if lb.get("id") == "link:upper")
        self.assertEqual((m["x"], m["y"]), (opc["x"] + 120, opc["y"] - 40))
        self.assertEqual(moved["lines"], geo["lines"])
        self.assertEqual(moved["unused"], [])
        with tempfile.TemporaryDirectory() as d:
            prj.base_dir = Path(d)
            ids = [b["id"] for b in geometry_for_screen(prj, col)["boxes"] if b["kind"] == "link"]
        self.assertEqual(sorted(ids), ["link:office", "link:upper"])

    def test_picture_and_name_stay_together(self):
        """이미지와 명칭은 늘 붙어 있다(2026-12-03 사용자 결정). 명칭만 옮긴 자리, 둘을 다르게 옮긴 자리(예전 저장·PPT)도 같은 거리로
        그린다(이미지 값 우선). '수정2' 좌표 방식은 test_hw_canvas 에서 본다."""
        prj, col = _project(), _collection()
        bid = "group:g1/input:0"
        base = _box(layout_hw(prj, col), bid)
        gap = lambda b: [b["parts"]["name"][i] - b["parts"]["pic"][i] for i in range(4)]   # noqa: E731
        for offs, d in (({bid + "#name": {"dx": 30, "dy": 12}}, (30, 12)),
                        ({bid + "#pic": {"dx": -20, "dy": 5}, bid + "#name": {"dx": 70, "dy": 40}}, (-20, 5))):
            m = _box(layout_hw(prj, col, offsets=offs), bid)
            self.assertEqual(gap(m), gap(base))
            self.assertEqual(m["parts"]["pic"][:2], [base["parts"]["pic"][0] + d[0], base["parts"]["pic"][1] + d[1]])
            self.assertEqual(m["parts"]["text"], base["parts"]["text"])               # 설명(text)은 따로

    def test_picture_name_and_text_are_separate_elements(self):
        """설비 상자의 사진·명칭·설명은 개별 요소다(2026-11-24 사용자 요청). 요소만 옮기면 그 요소만, 상자를 옮기면 요소가 따라간다.
        단, 사진과 명칭은 늘 붙어 있어 하나만 옮겨도 함께 옮겨진다(2026-12-03 사용자 결정). 화면 손잡이(geometry_for_screen)에도 요소마다 나온다."""
        prj, col = _project(), _collection()
        base = _box(layout_hw(prj, col), "group:g1/input:0")
        self.assertEqual(set(base["parts"]), {"pic", "name", "text"})                 # POP: 사진, 명칭, 데이터 항목
        moved = layout_hw(prj, col, offsets={"group:g1/input:0#pic": {"dx": 40, "dy": -10}, "group:g1/input:0#text": {"dx": 0, "dy": 25}})
        m = _box(moved, "group:g1/input:0")
        self.assertEqual((m["x"], m["y"]), (base["x"], base["y"]))                     # 상자는 그대로
        self.assertEqual(m["parts"]["pic"][:2], [base["parts"]["pic"][0] + 40, base["parts"]["pic"][1] - 10])
        self.assertEqual(m["parts"]["text"][1], base["parts"]["text"][1] + 25)
        self.assertEqual(m["parts"]["name"][:2], [base["parts"]["name"][0] + 40, base["parts"]["name"][1] - 10])   # 명칭은 사진과 함께
        self.assertEqual(moved["unused"], [])                                          # 요소 식별자도 아는 식별자다
        both = _box(layout_hw(prj, col, offsets={"group:g1/input:0": {"dx": 100, "dy": 0}, "group:g1/input:0#pic": {"dx": 40, "dy": 0}}),
                    "group:g1/input:0")
        self.assertEqual(both["parts"]["pic"][0], base["parts"]["pic"][0] + 140)       # 상자를 따라가고 요소 몫을 더한다
        self.assertEqual(both["parts"]["name"][0], base["parts"]["name"][0] + 140)
        with tempfile.TemporaryDirectory() as d:
            prj.base_dir = Path(d)
            screen = geometry_for_screen(prj, col)["boxes"]
            parts = [b for b in screen if b.get("parent") == "group:g1/collector"]
        # 화면은 틀(frame)과 함께 고른 상자를 따로 더 옮기지 않으려고 상자의 틀을 안다(2026-11-26: 함께 끌면 안쪽만 두 번 옮겨졌다)
        self.assertEqual(next(b for b in screen if b["id"] == "group:g1/collector")["frame"], "frame:g1")
        self.assertEqual(sorted(b["id"].split("#")[1] for b in parts), ["name", "pic", "text"])
        self.assertTrue(all(b["kind"] == "part" and b["label"].startswith("데이터 수집장치(집계) ") for b in parts))
        draw_hw(prj, col, moved)                                                       # 옮긴 자리로 그린다(오류 없음)

    def test_render_no_red_and_offsets_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            prj = _project()
            prj.base_dir = Path(tmp)
            save_offsets(tmp, {"frame:g1": {"dx": 12.4, "dy": 0}, "upper:0": {"dx": 0, "dy": 0}})
            self.assertEqual(load_offsets(tmp), {"frame:g1": {"dx": 12, "dy": 0}})       # 0 인 값은 남기지 않는다
            im = render(prj, _collection(), width=1200)
            self.assertEqual((im.mode, im.width), ("RGB", 1200))
            small = im.resize((200, max(1, im.height // 6)))
            self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in set(small.getdata())))
            self.assertEqual(geometry_for_screen(prj, _collection())["boxes"][0]["id"], "legend")

    def test_validate_lines(self):
        col = _collection()
        col["lines"].append({"name": "중복", "groups": ["g1", "g9"]})
        errs = " / ".join(validate(col, _project()))
        self.assertIn("두 라인에 들어 있습니다", errs)
        self.assertIn("없는 수집 그룹입니다(g9)", errs)


def _process_collection(n_extra: int = 0) -> dict:
    """공정별 열(담꽃 v3.1 2.1): 침지 열에 집계 장치 사슬 둘과 태블릿, 포장 열에 태블릿만. n_extra 만큼 사람 입력 그룹을 '기타'에 더한다.
    g1·g2 의 "location"(설치 위치)은 옛 자료의 값이다. 2026-12-04 사용자 요청으로 없앴으므로 정리(normalize)에서 버려진다."""
    groups = [
        {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "location": "침지실", "targets": ["feeder"], "plc": True,
         "port": "RS485", "port_down": "RS232C", "data": ["가동 시간"]},
        {"id": "g2", "collector": "col", "kind": "new", "process": "침지", "location": "침지실, 세척실", "targets": ["침지기"], "data": ["수온"]},
        {"id": "g3", "collector": "pop", "kind": "new", "link": "무선", "process": "침지", "manual": True, "targets": ["작업자"],
         "data": ["작업자", "투입량"], "inputs": [{"ref": "바코드 스캐너", "data": []}]},
        {"id": "g4", "collector": "pop", "kind": "new", "link": "무선", "process": "포장", "manual": True, "targets": ["작업자"], "data": ["포장 수량"]},
    ]
    groups += [{"id": f"x{i}", "collector": "pop", "kind": "new", "link": "무선", "process": f"공정{i}", "manual": True,
                "targets": [], "data": ["입력"]} for i in range(n_extra)]
    return normalize({"upper": ["MES"], "office": ["mon"], "columns": "process", "groups": groups})


class TestEmptyGroup(unittest.TestCase):
    """빈 그룹과 상위 시스템 선(2026-12-03 사용자 결정): 집계 장치를 비우면 틀만, 상위 시스템 선은 그룹마다 켜고 끈다."""

    def _col(self, **g2) -> dict:
        c = _collection()
        c["groups"][1] = {**c["groups"][1], **g2}
        return normalize(c)

    def _drops(self, geo) -> set:
        """집계 선에서 내려가는 선이 닿는 곳(점이 있는 집계 선 가지의 끝)."""
        return {ln["pts"][-1] for ln in geo["lines"] if ln.get("dot") and ln["color"] != "#1F1F1F"}

    def test_empty_group_is_a_frame_only_without_upper_line(self):
        col = self._col(collector="", targets=[], data=[], plc=True, standard="")
        g2 = col["groups"][1]
        self.assertEqual((g2["plc"], "upper_line" in g2), (False, False))        # PLC 는 집계 장치 아래에만, 선은 기본(꺼짐)
        self.assertEqual(validate(col, _project()), [])                          # 집계 장치를 비워도 된다
        for mode in ("group", "process"):
            geo = layout_hw(_project(), col, mode=mode)
            ids = {b["id"] for b in geo["boxes"]}
            self.assertNotIn("group:g2/collector", ids, mode)
            if mode == "group":                                                    # 시험 구성의 그룹은 공정이 없어 공정별 그림에 나오지 않는다
                self.assertIn("group:g1/collector", ids)
            render(_project(), col, mode=mode)                                    # 그리다 멈추지 않는다
        geo = layout_hw(_project(), col, mode="group")
        f2 = _box(geo, "frame:g2")
        self.assertFalse(any(abs(x - (f2["x"] + f2["w"] / 2)) < 1 for x, _ in self._drops(geo)))   # 빈 틀로 내려가는 선이 없다
        on = layout_hw(_project(), self._col(collector="", targets=[], data=[], upper_line=True), mode="group")
        f2 = _box(on, "frame:g2")
        self.assertIn((f2["x"] + f2["w"] / 2, f2["y"]), self._drops(on))           # 켜면 틀 위로 내려간다

    def test_upper_line_off_for_group_with_collector(self):
        geo = layout_hw(_project(), self._col(), mode="group")
        c2 = _box(geo, "group:g2/collector")
        top = (c2["x"] + c2["w"] / 2, c2["y"])
        self.assertIn(top, self._drops(geo))
        col = self._col(upper_line=False)
        self.assertIs(col["groups"][1]["upper_line"], False)                      # 기본(켜짐)과 다르면 적는다
        self.assertNotIn("upper_line", self._col(upper_line=True)["groups"][1])   # 기본과 같으면 적지 않는다
        geo = layout_hw(_project(), col, mode="group")
        c2 = _box(geo, "group:g2/collector")
        self.assertNotIn((c2["x"] + c2["w"] / 2, c2["y"]), self._drops(geo))
        self.assertTrue(self._drops(geo))                                         # 다른 그룹의 선은 그대로

    def test_rules_for_groups_without_collector(self):
        prj = _project()
        self.assertEqual(validate(self._col(collector="", manual=True), prj), [])   # 사람 입력 그룹도 비울 수 있다(2026-12-04 사용자 요청)
        errs = validate(self._col(collector="", standard="OPC-UA"), prj)
        self.assertTrue(any("표준 연계" in e for e in errs))
        from collection import group_label, inner_key_ok
        col = self._col(collector="")
        self.assertIn("집계 장치 없음", group_label(prj, col["groups"][1]))
        self.assertFalse(inner_key_ok("group:g2/collector", col))


class TestManualGroupWithoutCollector(unittest.TestCase):
    """집계 장치가 없는 사람 입력 그룹은 틀만 그린다(2026-12-04 사용자 요청: 집계 장치 칸에서 입력 장치를 고르라고 하지 않는다.
    태블릿 등은 연결 기기를 틀 안에 끌어 놓는다). 집계 장치를 고른 사람 입력 그룹은 지금처럼 상자(manual:<그룹>)로 그린다."""

    def _col(self, collector="", **more) -> dict:
        return normalize({"upper": ["MES"], "columns": "process", "office": ["mon", "pop"], **more, "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동"]},
            {"id": "g2", "collector": collector, "kind": "new", "process": "포장", "manual": True, "data": ["작업자"]}]})

    def test_frame_only_in_both_figures(self):
        prj, col = _project(), self._col()
        self.assertEqual(validate(col, prj), [])
        self.assertIs(col["groups"][1]["manual"], True)
        geo = layout_hw(prj, col, mode="process")
        ids = {b["id"] for b in geo["boxes"]}
        self.assertIn("pframe:포장", ids)                                          # 그 공정의 공정 공간이 생긴다
        self.assertNotIn("manual:g2", ids)                                         # 상자는 없다(전에는 기기 없는 빈 상자가 그려졌다)
        self.assertEqual([b["id"] for b in geo["boxes"] if b.get("frame") == "pframe:포장"], ["pframe:포장/head"])   # 안은 빈다
        f, o = _box(geo, "pframe:포장"), _box(geo, "office:0")
        self.assertGreater(f["h"], o["h"] + 120)                                   # 연결 기기 상자와 그 위 선이 들어갈 높이(전에는 160 으로 낮췄다)
        self.assertGreater(f["w"], 2 * 260)                                        # 기기 둘을 나란히 놓을 너비(이 구성에서)
        self.assertEqual(f["h"], EMPTY_SPACE_H)
        self.assertGreater(f["y"], _box(geo, "group:g1/target:0")["y"])            # 사슬이 없어 기기 줄 높이로 내려와 있다(사슬이 있는 공간의 아래쪽)
        # 사슬이 있는 공정에 빈 그룹을 더해도 칸과 높이를 더 차지하지 않는다
        both = normalize({**col, "groups": col["groups"] + [{"id": "g3", "collector": "", "manual": True, "process": "침지"}]})
        self.assertEqual(_box(layout_hw(prj, both, mode="process"), "pframe:침지")["w"], _box(geo, "pframe:침지")["w"])
        render(prj, col, mode="process")
        geo = layout_hw(prj, col, mode="group")
        ids = {b["id"] for b in geo["boxes"]}
        self.assertIn("frame:g2", ids)                                             # 그룹별 그림은 빈 그룹 틀
        self.assertFalse({"manual:g2", "group:g2/collector"} & ids)
        render(prj, col, mode="group")

    def test_office_devices_attach_to_the_empty_frame(self):
        prj = _project()
        col = self._col(office_at={"mon": {"space": "포장"}, "pop": {"host": "g2"}})
        self.assertEqual(col["office_at"], {"mon": {"space": "포장"}, "pop": {"host": "g2"}})   # 틀이 있는 그룹이라 붙일 수 있다
        geo = layout_hw(prj, col, mode="process")
        self.assertEqual((_box(geo, "office:0")["frame"], _box(geo, "office:1")["frame"]), ("pframe:포장", "pframe:포장"))
        f = _box(geo, "pframe:포장")
        for i in (0, 1):                                                            # 둘 다 틀 안에 있고 TCP-IP 선이 닿는다
            b = _box(geo, f"office:{i}")
            self.assertTrue(f["x"] <= b["x"] + b["w"] / 2 <= f["x"] + f["w"] and f["y"] <= b["y"] and b["y"] + b["h"] <= f["y"] + f["h"], i)
            self.assertTrue(any(ln.get("dot") and abs(ln["pts"][-1][0] - (b["x"] + b["w"] / 2)) < 1 and abs(ln["pts"][-1][1] - b["y"]) < b["h"]
                                for ln in geo["lines"]), i)
        geo = layout_hw(prj, col, mode="group")
        self.assertEqual(_box(geo, "office:1")["frame"], "frame:g2")

    def test_manual_group_with_collector_is_drawn_as_before(self):
        prj, col = _project(), self._col(collector="pop")
        for mode in ("process", "group"):
            geo = layout_hw(prj, col, mode=mode)
            b = _box(geo, "manual:g2")
            self.assertEqual((b["ref"], b["kind"]), ("pop", "input"), mode)
        self.assertEqual(_box(layout_hw(prj, col, mode="process"), "manual:g2")["frame"], "pframe:포장")
        self.assertNotIn("frame:g2", {b["id"] for b in layout_hw(prj, col, mode="group")["boxes"]})   # 그룹별 그림에서는 틀이 아니라 맨 아래 줄 상자


class TestAttachUnderTarget(unittest.TestCase):
    """대상 설비 아래에 기기 붙이기(1:N, 2026-11-30 시연 회의 조치: 포장기 하나에 태블릿·스캐너·프린터, 청소기 바로 아래에 태블릿).
    전에는 입력 장치를 열 아래에만 둘 수 있어 특정 설비 아래에 맞춰 붙이지 못했다."""

    def test_attached_inputs_sit_under_their_target_in_both_figures(self):
        from collection import apply_edit
        prj = _project()
        col = _collection()                                   # g1: 대상 feeder, 입력 장치 pop(데이터), 바코드 프린터
        col = apply_edit(col, prj, {"op": "attach_input", "id": "g1", "index": 0, "ref": "pop"})
        col = apply_edit(col, prj, {"op": "attach_input", "id": "g1", "index": 0, "ref": "바코드 스캐너"})
        g1 = col["groups"][0]
        self.assertEqual([x.get("under") for x in g1["inputs"]], [None, None, "feeder", "feeder"])
        for mode in ("group", "process"):
            c = dict(col, groups=[dict(g, process="침지") for g in col["groups"]])
            geo = layout_hw(prj, c, mode=mode)
            t = _box(geo, "group:g1/target:0")
            att = [_box(geo, f"group:g1/input:{j}") for j in (2, 3)]
            for b in att:                                     # 대상 설비 바로 아래, 그 설비의 가로 범위 안
                self.assertGreaterEqual(b["y"], t["y"] + t["h"])
                self.assertTrue(t["x"] - 1 <= b["x"] and b["x"] + b["w"] <= t["x"] + t["w"] + 1, (mode, b["id"]))
            self.assertAlmostEqual(att[0]["y"], att[1]["y"])     # 나란히
            free = _box(geo, "group:g1/input:0")                  # 붙이지 않은 입력 장치는 그 아래 줄
            self.assertGreater(free["y"], att[0]["y"] + att[0]["h"])
            # 아래 줄 입력 장치는 붙인 장치를 가로지르지 않게 왼쪽 옆으로 내려가 TCP-IP 선에 잇는다
            ln = next(x for x in geo["lines"] if len(x["pts"]) == 3 and x["pts"][-1] == (free["x"], x["pts"][-1][1]))
            self.assertLess(ln["pts"][0][0], free["x"])
            for b in att:                                     # 붙인 장치는 바로 위에서 선이 내려온다
                cx = b["x"] + b["w"] / 2
                self.assertTrue(any(x.get("dot") and x["pts"][-1] == (cx, b["y"]) for x in geo["lines"]), (mode, b["id"]))

    def test_attach_edits(self):
        from collection import CollectionError, apply_edit, check_input
        prj = _project()
        col = apply_edit(_collection(), prj, {"op": "attach_input", "id": "g1", "index": 0, "ref": "pop"})
        col = apply_edit(col, prj, {"op": "set_input_under", "id": "g1", "index": 0, "under": "feeder"})
        self.assertEqual(col["groups"][0]["inputs"][0]["under"], "feeder")
        col = apply_edit(col, prj, {"op": "set_input_under", "id": "g1", "index": 0, "under": ""})
        self.assertNotIn("under", col["groups"][0]["inputs"][0])
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_input_under", "id": "g1", "index": 0, "under": "침지기"})   # 다른 그룹의 설비
        moved = apply_edit(col, prj, {"op": "move_target", "id": "g1", "index": 0, "to": "g2"})          # 붙인 기기도 함께 옮긴다
        self.assertEqual([x.get("under") for x in moved["groups"][1]["inputs"]], ["feeder"])
        self.assertFalse(any(x.get("under") for x in moved["groups"][0]["inputs"]))
        gone = apply_edit(col, prj, {"op": "remove_target", "id": "g1", "index": 0})                      # 설비를 빼면 열 아래로
        self.assertFalse(any(x.get("under") for x in gone["groups"][0]["inputs"]))
        self.assertEqual(check_input(col, prj)["groups"][0]["inputs"][-1]["under"], "feeder")             # 저장 형식에 남는다


class TestHostAndPlace(unittest.TestCase):
    """바깥 TCP-IP 흐름(태블릿 등)과 안쪽 OPC-UA 흐름(집계 장치 사슬)을 그룹·공정에 맞춘다(2026-11-30 시연 회의 조치, Figma 풀잎라인 v5.0·
    담꽃 V3.1·HW구성도_양식 2.1). 사람 입력 그룹은 붙일 수집 그룹(host)·대상 설비(under)를 정하고, 기기마다 틀 안 / 틀 아래(place)를 고른다.
    전에는 그룹별 그림에서 사람 입력 그룹이 어느 틀에도 들지 않고 맨 아래 줄에 떠 있었다."""

    def _col(self):
        return normalize({"upper": ["MES"], "office": ["mon"], "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder", "침지기"], "data": ["가동"]},
            {"id": "g2", "collector": "col", "kind": "new", "process": "침지", "targets": ["침지조"], "data": ["수온"]},
            {"id": "m1", "collector": "pop", "kind": "new", "manual": True, "process": "침지", "targets": ["작업자"], "data": ["투입량"]}]})

    def test_manual_group_hosted_in_group_frame_or_below(self):
        from collection import apply_edit
        prj = _project()
        base = layout_hw(prj, self._col(), mode="group")
        self.assertIsNone(_box(base, "manual:m1").get("frame"))                 # 붙일 곳이 없으면 맨 아래 줄(이전과 같다)
        col = apply_edit(self._col(), prj, {"op": "set_host", "id": "m1", "host": "g1", "under": "침지기"})
        geo = layout_hw(prj, col, mode="group")
        m, fr, t = _box(geo, "manual:m1"), _box(geo, "frame:g1"), _box(geo, "group:g1/target:1")
        self.assertEqual(m["frame"], "frame:g1")
        self.assertTrue(fr["y"] < m["y"] and m["y"] + m["h"] <= fr["y"] + fr["h"])   # 틀 안
        self.assertTrue(t["x"] - 1 <= m["x"] and m["x"] + m["w"] <= t["x"] + t["w"] + 1)   # 침지기 바로 아래
        self.assertGreaterEqual(m["y"], t["y"] + t["h"])
        low = apply_edit(col, prj, {"op": "set_place", "id": "m1", "place": "below"})
        geo = layout_hw(prj, low, mode="group")
        m, fr = _box(geo, "manual:m1"), _box(geo, "frame:g1")
        self.assertGreater(m["y"], fr["y"] + fr["h"])                           # 틀 아래(틀은 감싸지 않는다)
        self.assertTrue(m.get("outside"))
        cx = m["x"] + m["w"] / 2
        self.assertTrue(any(ln.get("dot") and ln["pts"][-1] == (cx, m["y"]) for ln in geo["lines"]))   # TCP-IP 선으로 잇는다
        pg = layout_hw(prj, low, mode="process")                               # 공정별 그림: 그 공정 공간 아래
        m, fr = _box(pg, "manual:m1"), _box(pg, "pframe:침지")
        self.assertGreater(m["y"], fr["y"] + fr["h"])

    def test_input_place_below_and_host_edits(self):
        from collection import CollectionError, apply_edit
        prj = _project()
        col = apply_edit(_collection(), prj, {"op": "set_place", "id": "g1", "index": 0, "place": "below"})
        self.assertEqual(col["groups"][0]["inputs"][0]["place"], "below")
        geo = layout_hw(prj, col, mode="group")
        b, fr = _box(geo, "group:g1/input:0"), _box(geo, "frame:g1")
        self.assertGreater(b["y"], fr["y"] + fr["h"])
        col = apply_edit(col, prj, {"op": "set_place", "id": "g1", "index": 0, "place": "in"})
        self.assertNotIn("place", col["groups"][0]["inputs"][0])
        c = self._col()
        for bad in ({"op": "set_host", "id": "g1", "host": "g2"}, {"op": "set_host", "id": "m1", "host": "없음"},
                    {"op": "set_host", "id": "m1", "host": "g1", "under": "침지조"}):
            with self.assertRaises(CollectionError, msg=str(bad)):
                apply_edit(c, prj, bad)
        c = apply_edit(c, prj, {"op": "set_host", "id": "m1", "host": "g2", "under": "침지조"})
        self.assertNotIn("under", apply_edit(c, prj, {"op": "remove_target", "id": "g2", "index": 0})["groups"][2])
        self.assertNotIn("host", apply_edit(c, prj, {"op": "remove_group", "id": "g2"})["groups"][1])


class TestOfficeAt(unittest.TestCase):
    """연결 기기를 각 그룹 또는 공정 아래에 넣는다(2026-11-30 사용자 요청: 관제모니터·태블릿 PC·PC-생산량·Mobile·콩 자동 투입기가
    모두 오른쪽 열에만 있었다). office_at: {기기: {host, under, space, place}}."""

    def _col(self, **office_at):
        return normalize({"upper": ["MES"], "office": ["mon", "PC - 생산량", "feeder"], "office_at": office_at, "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["침지기", "feeder"], "data": ["가동"]},
            {"id": "g2", "collector": "col", "kind": "new", "process": "포장", "targets": ["포장기"], "data": ["수온"]}]})

    def test_normalize_drops_unknown(self):
        col = self._col(mon={"host": "g1", "under": "없는 설비"}, 없는기기={"host": "g1"}, feeder={"host": "없음"},
                        **{"PC - 생산량": {"space": "포장", "place": "below"}})
        self.assertEqual(col["office_at"], {"mon": {"host": "g1"}, "PC - 생산량": {"space": "포장", "place": "below"}})
        self.assertNotIn("office_at", self._col())

    def test_group_figure_puts_device_in_host_frame(self):
        prj = _project()
        base = layout_hw(prj, self._col(), mode="group")
        self.assertEqual(_box(base, "office:0")["kind"], "office")              # 붙이지 않으면 오른쪽 열(이전과 같다)
        geo = layout_hw(prj, self._col(mon={"host": "g1", "under": "feeder"}), mode="group")
        m, fr, t = _box(geo, "office:0"), _box(geo, "frame:g1"), _box(geo, "group:g1/target:1")
        self.assertEqual((m["kind"], m["frame"]), ("input", "frame:g1"))
        self.assertTrue(fr["y"] < m["y"] and m["y"] + m["h"] <= fr["y"] + fr["h"])   # 틀 안
        self.assertTrue(t["x"] - 1 <= m["x"] and m["x"] + m["w"] <= t["x"] + t["w"] + 1)   # 콩 자동 투입기 바로 아래
        self.assertEqual(_box(geo, "office:1")["kind"], "office")               # 나머지는 오른쪽 열
        cx = m["x"] + m["w"] / 2
        self.assertTrue(any(ln.get("dot") and ln["pts"][-1] == (cx, m["y"]) for ln in geo["lines"]))   # TCP-IP 선으로 잇는다

    def test_attached_device_image_centered_on_host_frame(self):
        """2026-12-02 사용자 요청: 붙일 곳을 정한 기기는 이미지의 가로 가운데를 붙인 틀의 가로 가운데에 맞춰 아래에 둔다(상자 크기를 늘여도).
        사람이 옮긴 상자는 그대로 둔다. 공정별 그림은 공정 공간 틀에 맞춘다"""
        prj = _project()
        pic_cx = lambda b: (b["parts"]["pic"][0] + b["parts"]["pic"][2]) / 2   # noqa: E731
        # '틀 아래'에 둔 기기: 크기를 늘여도 이미지는 틀 가운데(늘이기 전에는 상자 가운데를 따라 오른쪽으로 밀렸다)
        col = self._col(mon={"host": "g1", "place": "below"})
        big = layout_hw(prj, col, offsets={"size:office:0": {"dx": 900, "dy": 0}}, mode="group")
        fr = _box(big, "frame:g1")
        self.assertAlmostEqual(pic_cx(_box(big, "office:0")), fr["x"] + fr["w"] / 2, places=3)
        moved = layout_hw(prj, col, offsets={"office:0": {"dx": 300, "dy": 0}}, mode="group")
        self.assertAlmostEqual(_box(moved, "office:0")["x"], _box(layout_hw(prj, col, mode="group"), "office:0")["x"] + 300, places=3)   # 옮긴 상자는 그대로
        pf = layout_hw(prj, self._col(mon={"space": "포장", "place": "below"}), offsets={"size:office:0": {"dx": 600, "dy": 0}}, mode="process")
        sp = _box(pf, "pframe:포장")
        self.assertAlmostEqual(pic_cx(_box(pf, "office:0")), sp["x"] + sp["w"] / 2, places=3)

    def test_straight_snap_skips_neighbor_device_line_start(self):
        """회귀(2026-12-02 코드 정리): 두 점 선 맞춤이 이어진 선의 다음 점에 맞출 때, 그 점이 이웃 기기로 내려가는 선의 시작이면 기기가
        이웃 기기 바로 위·아래로 맞춰져 겹쳤다. 그런 점은 빼고, 세로선에서 꺾여 오는 선(세로선 끝)은 전처럼 맞춘다."""
        from hw_diagram import straight_snap
        dev = {"id": "office:1", "kind": "office", "x": 300, "y": 500, "w": 100, "h": 60}
        drop = {"pts": [[330, 400], [330, 500]]}                         # 끄는 기기로 내려오는 두 점 선
        row = {"pts": [[200, 400], [330, 400]]}                          # 그 선의 위 끝으로 오는 가로선
        nb = {"id": "office:0", "kind": "office", "x": 150, "y": 500, "w": 100, "h": 60}
        geo = {"boxes": [dev, nb], "lines": [drop, row, {"pts": [[200, 400], [200, 500]]}]}   # 이웃 기기로 내려가는 선이 (200, 400)에서 시작
        self.assertIsNone(straight_snap(geo, ["office:1"], 200)["x"])
        up = {"id": "upper:0", "kind": "upper", "x": 150, "y": 0, "w": 100, "h": 60}
        geo = {"boxes": [dev, up], "lines": [drop, row, {"pts": [[200, 60], [200, 400]]}]}     # 세로선 끝에서 꺾여 온다
        self.assertEqual(straight_snap(geo, ["office:1"], 200)["x"], {"d": -130.0, "at": 200.0})

    def test_moved_attached_device_keeps_centered_base(self):
        """회귀(2026-12-02 사용자 지적·코드 정리): 붙인 기기를 옮기면 가운데 맞춤에서 빠져, 기준이 맞추기 전 자리로 바뀌어 놓은 자리가 화면과
        달랐고(튐) 같은 틀의 다른 기기가 다시 가운데로 움직였다. 옮긴 상자도 맞춘 자리에 옮긴 만큼 더하고, 다른 기기는 그대로다."""
        prj = _project()
        pic_cx = lambda b: (b["parts"]["pic"][0] + b["parts"]["pic"][2]) / 2   # noqa: E731
        col = self._col(mon={"host": "g1", "place": "below"})
        size = {"size:office:0": {"dx": 900, "dy": 0}}                    # 상자를 넓혀 맞추기 전·후 자리가 크게 다르게
        for off, d in (({"office:0": {"dx": 300, "dy": 0}}, 300), ({"office:0#pic": {"dx": 120, "dy": 0}}, 120)):   # 상자, 이미지 조각
            geo = layout_hw(prj, col, offsets={**size, **off}, mode="group")
            fr = _box(geo, "frame:g1")                                       # 그림이 여백 안으로 밀릴 수 있어 같은 그림의 틀로 잰다
            self.assertAlmostEqual(pic_cx(_box(geo, "office:0")), fr["x"] + fr["w"] / 2 + d, places=3)
        two = self._col(mon={"host": "g1", "place": "below"}, **{"PC - 생산량": {"host": "g1", "place": "below"}})
        still = _box(layout_hw(prj, two, mode="group"), "office:1")["x"]
        self.assertAlmostEqual(_box(layout_hw(prj, two, offsets={"office:0": {"dx": 400, "dy": 0}}, mode="group"), "office:1")["x"], still, places=3)

    def test_process_figure_space_and_all_placed_still_connected(self):
        prj = _project()
        col = self._col(mon={"host": "g1"}, **{"PC - 생산량": {"space": "포장", "place": "below"}}, feeder={"space": "포장"})
        geo = layout_hw(prj, col, mode="process")
        fr1, fr2 = _box(geo, "pframe:침지"), _box(geo, "pframe:포장")
        mon, pc, fd = _box(geo, "office:0"), _box(geo, "office:1"), _box(geo, "office:2")
        self.assertEqual(mon["frame"], "pframe:침지")                           # 그룹의 공정 공간
        self.assertEqual(fd["frame"], "pframe:포장")                            # 정한 공정
        self.assertTrue(fr2["y"] < fd["y"] and fd["y"] + fd["h"] <= fr2["y"] + fr2["h"])
        self.assertGreater(pc["y"], fr2["y"] + fr2["h"] + 50)                   # 틀 아래: TCP-IP 선이 틀 테두리와 겹치지 않게 띄운다
        self.assertFalse(any(b["kind"] == "office" for b in geo["boxes"]))      # 오른쪽 열이 비어도
        from hw_diagram import NET
        bus = [ln for ln in geo["lines"] if len(ln["pts"]) == 2 and ln["pts"][0][0] == ln["pts"][1][0] and ln["color"] == NET
               and ln["pts"][0][0] > fr2["x"] + fr2["w"]]
        self.assertTrue(bus)                                                     # TCP-IP 세로선이 남아 상위 시스템에 잇는다
        gs = layout_hw(prj, col, mode="group")                                  # 공정만 정한 기기는 그룹별 그림에서 오른쪽 열
        self.assertEqual((_box(gs, "office:1")["kind"], _box(gs, "office:0")["frame"]), ("office", "frame:g1"))

    def test_edit_ops(self):
        from collection import CollectionError, apply_edit
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "set_office_at", "index": 0, "host": "g1", "under": "침지기"})
        self.assertEqual(col["office_at"], {"mon": {"host": "g1", "under": "침지기"}})
        col = apply_edit(col, prj, {"op": "set_office_place", "index": 0, "place": "below"})
        self.assertEqual(col["office_at"]["mon"]["place"], "below")
        col = apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "포장"})
        self.assertEqual(col["office_at"]["mon"], {"space": "포장", "place": "below"})   # 틀 안·아래는 그대로
        self.assertNotIn("office_at", apply_edit(col, prj, {"op": "set_office_at", "index": 0}))   # 떼기
        for bad in ({"op": "set_office_at", "index": 0, "host": "없음"}, {"op": "set_office_at", "index": 0, "host": "g2", "under": "침지기"},
                    {"op": "set_office_at", "index": 0, "space": "없는 공정"}, {"op": "set_office_place", "index": 1, "place": "below"}):
            with self.assertRaises(CollectionError, msg=str(bad)):
                apply_edit(col, prj, bad)
        c = apply_edit(self._col(mon={"host": "g2"}), prj, {"op": "remove_group", "id": "g2"})
        self.assertNotIn("office_at", c)                                         # 붙인 그룹이 없어지면 뗀다
        c = apply_edit(self._col(mon={"host": "g1"}), prj, {"op": "remove_office", "index": 0})
        self.assertNotIn("office_at", c)


    def test_wire_touches_photo_of_placed_device(self):
        """틀에 붙인 연결 기기는 TCP-IP 선이 상자 테두리가 아니라 사진에 닿는다(2026-12-01 사용자 요청). 사진을 옮기면 선도 따라가고,
        사진이 없는 기기는 지금처럼 상자에 닿는다."""
        prj = _project()
        col = normalize({**self._col(**{"PC - 생산량": {"host": "g1", "place": "below"}}), "pictures": {"PC - 생산량": "pc.png"}})
        for offs in ({}, {"office:1#pic": {"dx": 40, "dy": 30}}):
            geo = layout_hw(prj, col, offsets=offs, mode="group")
            pic = _box(geo, "office:1")["parts"]["pic"]
            ends = [ln["pts"][-1] for ln in geo["lines"] if ln.get("dot")]
            self.assertIn(((pic[0] + pic[2]) / 2, pic[1]), ends, offs)
        geo0 = layout_hw(prj, self._col(**{"PC - 생산량": {"host": "g1", "place": "below"}}), mode="group")
        b0 = _box(geo0, "office:1")
        self.assertIn((b0["x"] + b0["w"] / 2, b0["y"]), [ln["pts"][-1] for ln in geo0["lines"] if ln.get("dot")])

    def test_office_note(self):
        """연결 기기 메모(2026-12-01 사용자 요청): 기기 오른쪽 노란 메모와 가는 점선. 기기를 옮기면 함께 옮겨지고, 기기를 빼면 메모도 빠진다."""
        from collection import CollectionError, apply_edit
        prj = _project()
        col = apply_edit(self._col(**{"PC - 생산량": {"host": "g1", "place": "below"}}), prj,
                         {"op": "add_office_note", "index": 1, "lines": ["작업자 입력", "교대마다"]})
        self.assertEqual(col["office_notes"], [{"office": "PC - 생산량", "lines": ["작업자 입력", "교대마다"]}])
        geo = layout_hw(prj, col, mode="group")
        dev, nt = _box(geo, "office:1"), _box(geo, "onote:0")
        self.assertEqual((nt["kind"], nt["style"]), ("unote", "memo"))
        self.assertGreater(nt["x"], dev["x"] + dev["w"])                                  # 오른쪽 옆
        self.assertAlmostEqual(nt["y"] + nt["h"] / 2, dev["y"] + dev["h"] / 2, delta=1)
        self.assertTrue(any(ln["pts"][0] == (nt["x"], nt["y"] + nt["h"] / 2) and ln["pts"][-1] == (dev["x"] + dev["w"], dev["y"] + dev["h"] / 2)
                            for ln in geo["lines"]))                                      # 점선으로 잇는다
        moved = layout_hw(prj, col, offsets={"office:1": {"dx": 100, "dy": 50}}, mode="group")
        self.assertEqual((_box(moved, "onote:0")["x"] - nt["x"], _box(moved, "onote:0")["y"] - nt["y"]), (100, 50))
        self.assertEqual(apply_edit(col, prj, {"op": "set_office_note", "note": 0, "lines": ["메모"]})["office_notes"][0]["lines"], ["메모"])
        self.assertNotIn("office_notes", apply_edit(col, prj, {"op": "remove_office_note", "note": 0}))
        self.assertNotIn("office_notes", apply_edit(col, prj, {"op": "remove_office", "index": 1}))   # 기기를 빼면 메모도
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "add_office_note", "index": 1, "lines": []})
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        self.assertIsNotNone(add_hw_slide(Deck(), prj, col))                            # PPT 내보내기도 메모를 다룬다


class TestProcessBand(unittest.TestCase):
    def test_band_stays_on_its_frame(self):
        """공정명 띠와 본문 틀은 하나다(2026-12-01 사용자 요청: 띠만 따로 끌려 틀에서 떨어졌다). 띠의 위치 조정은 쓰지 않고, 틀을 옮기거나
        늘이면 띠가 틀 바로 위 가운데(틀 너비의 86%)를 따라간다."""
        from hw_diagram import BAND_H
        prj = _project()
        offs = {"pframe:침지/head": {"dx": 60, "dy": -40}, "pframe:침지": {"dx": 30, "dy": 20}, "size:pframe:침지": {"dx": 120, "dy": 0}}
        geo = layout_hw(prj, TestOfficeAt()._col(), offsets=offs, mode="process")
        fr, hd = _box(geo, "pframe:침지"), _box(geo, "pframe:침지/head")
        self.assertAlmostEqual(hd["w"], fr["w"] * 0.86, delta=0.5)
        self.assertAlmostEqual(hd["x"] + hd["w"] / 2, fr["x"] + fr["w"] / 2, delta=0.5)
        self.assertAlmostEqual(hd["y"] + BAND_H, fr["y"], delta=0.5)
        self.assertIn("pframe:침지/head", geo["unused"])                             # 옛 띠 위치 조정은 저장 때 지운다


class TestPulipV5Form(unittest.TestCase):
    """Figma (주)풀잎라인_v5.0 2.1 HW 구성도(21쪽)처럼 그리기(2026-11-30 사용자 요청): 공정명 띠 없이 틀만, 넓은 칸의 태블릿은 가로 배치
    (왼쪽 작업자·가운데 사진과 이름·오른쪽 데이터), AI Server 옆 'GPU 서버' 상자와 노란 메모."""

    def _col(self, **extra):
        unit = {"kind": "new", "process": "침지", "plc": True, "port": "RS485", "port_down": "RS232C"}
        return normalize({"upper": ["AI Server", "MES", "Edge PC"], "office": ["mon"], "columns": "process", **extra, "groups": [
            {"id": "g1", "collector": "col", "targets": ["침지기"], "data": ["수온"], **unit},
            {"id": "g2", "collector": "col", "targets": ["feeder"], "data": ["가동 시간"], **unit},
            {"id": "g3", "collector": "col", "targets": ["측정기"], "data": ["경도"], **unit},
            {"id": "m1", "collector": "pop", "kind": "new", "manual": True, "process": "침지", "targets": ["작업자"],
             "data": ["콩 종류", "콩 크기", "작업일자"]}]})

    def test_band_hidden_and_wide_input(self):
        prj = _project()
        geo = layout_hw(prj, self._col(), mode="process")
        self.assertIn("pframe:침지/head", {b["id"] for b in geo["boxes"]})
        geo = layout_hw(prj, self._col(process_band=False), mode="process")
        self.assertNotIn("pframe:침지/head", {b["id"] for b in geo["boxes"]})       # 띠 없이 틀만
        fr, m = _box(geo, "pframe:침지"), _box(geo, "manual:m1")
        self.assertTrue(m.get("wide"))
        self.assertGreater(m["w"], fr["w"] * 0.9)                                     # 틀 너비를 다 쓴다
        from hw_diagram import part_boxes
        pt = part_boxes(m)
        self.assertLess(pt["pic"][2], pt["text"][0])                                  # 사진·이름은 가운데, 데이터는 오른쪽
        self.assertGreater(pt["pic"][0], m["x"] + m["w"] * 0.25)
        im = draw_hw(prj, self._col(process_band=False), geo)
        self.assertGreater(im.width, 0)

    def test_upper_notes(self):
        from collection import CollectionError, apply_edit
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "add_upper_note", "index": 0, "style": "box", "side": "left", "lines": ["GPU 서버", "-RTX5090 32GB*2"]})
        col = apply_edit(col, prj, {"op": "add_upper_note", "index": 0, "style": "memo", "side": "right", "lines": ["AI 분석 데이터"]})
        col = normalize(col)
        self.assertEqual([n["style"] for n in col["upper_notes"]], ["box", "memo"])
        geo = layout_hw(prj, col, mode="process")
        up, gpu, memo = _box(geo, "upper:0"), _box(geo, "unote:0"), _box(geo, "unote:1")
        self.assertLess(gpu["x"] + gpu["w"], up["x"])                                  # 왼쪽 옆
        self.assertGreater(memo["x"], up["x"] + up["w"])                               # 오른쪽 옆
        self.assertAlmostEqual(gpu["y"] + gpu["h"] / 2, up["y"] + up["h"] / 2, delta=1)
        self.assertTrue(any(ln["pts"][0] == (gpu["x"] + gpu["w"], gpu["y"] + gpu["h"] / 2) for ln in geo["lines"]))   # 점선으로 잇는다
        col2 = apply_edit(col, prj, {"op": "set_upper_note", "note": 0, "side": "right", "lines": ["GPU"]})
        self.assertEqual((col2["upper_notes"][0]["side"], col2["upper_notes"][0]["lines"]), ("right", ["GPU"]))
        self.assertNotIn("upper_notes", apply_edit(apply_edit(col, prj, {"op": "remove_upper_note", "note": 0}), prj,
                                                   {"op": "remove_upper_note", "note": 0}))
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "add_upper_note", "index": 0, "lines": []})
        self.assertNotIn("upper_notes", normalize({**col, "upper": ["MES"]}))          # 상위 시스템이 없어지면 버린다
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        s = add_hw_slide(Deck(), prj, {**col, "process_band": False})               # PPT 내보내기도 옆 상자·넓은 입력 장치를 다룬다
        self.assertIsNotNone(s)


class TestWireHandles(unittest.TestCase):
    """위치 탭에서 선 자리도 옮긴다(2026-11-30 사용자 요청): 줄마다 집계 선 높이(wire:obus:<줄>), TCP-IP 선 높이(wire:tcp:<순번>),
    오른쪽 TCP-IP 세로선(wire:net)은 한 방향으로 끄는 손잡이를 주고, 위치 조정으로 옮긴다."""

    def test_handles_move_lines(self):
        from layout_server import App
        prj, col = _project(), _collection()
        geo = layout_hw(prj, col, mode="group")
        hd = {x["id"]: x for x in geo["handles"]}
        self.assertTrue({"wire:obus:0", "wire:tcp:0", "wire:net"} <= set(hd))
        self.assertEqual((hd["wire:obus:0"]["axis"], hd["wire:net"]["axis"]), ("y", "x"))
        by = hd["wire:obus:0"]["y"] + 10
        nx = hd["wire:net"]["x"] + 10
        moved = layout_hw(prj, col, mode="group", offsets={"wire:obus:0": {"dx": 0, "dy": 30}, "wire:net": {"dx": 40, "dy": 0}})
        hm = {x["id"]: x for x in moved["handles"]}
        self.assertAlmostEqual(hm["wire:obus:0"]["y"] + 10, by + 30)
        self.assertAlmostEqual(hm["wire:net"]["x"] + 10, nx + 40)
        self.assertTrue(any(len(ln["pts"]) == 2 and ln["pts"][0][1] == ln["pts"][1][1] == by + 30 for ln in moved["lines"]))   # 집계 선
        self.assertTrue(any(ln["pts"][0][0] == ln["pts"][-1][0] == nx + 40 for ln in moved["lines"]))   # TCP-IP 세로선
        self.assertEqual(moved["unused"], [])                                   # 손잡이 식별자는 알려진 것
        with tempfile.TemporaryDirectory() as tmp:                             # 화면 값과 저장(모르는 식별자는 버린다)
            pdir = Path(tmp)
            prj.save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            g = {b["id"]: b for b in app.hw_geometry(False, "group")["boxes"]}
            self.assertEqual((g["wire:tcp:0"]["kind"], g["wire:tcp:0"]["axis"]), ("wire", "y"))
            app.save_hw_layout({"boxes": {"wire:tcp:0": {"dx": 0, "dy": -20}}, "figure": "group"})
            self.assertEqual(load_offsets(pdir, "group"), {"wire:tcp:0": {"dx": 0, "dy": -20}})


class TestCarryOffsets(unittest.TestCase):
    """구성을 고친 뒤 다른 틀로 옮겨 간 상자의 위치 조정은 버린다(2026-11-30: 옛 자리에서 잰 거리라 엉뚱한 곳에 놓였다)."""

    def test_rehomed_box_loses_offset_and_empty_space_is_low(self):
        from hw_diagram import carry_offsets
        prj = _project()
        old = normalize({"upper": ["MES"], "office": ["mon"], "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"]},
            {"id": "m1", "collector": "pop", "kind": "new", "manual": True, "process": "침지", "targets": ["작업자"]}]})
        new = {**old, "groups": [old["groups"][0], {**old["groups"][1], "process": "포장"}], "office_at": {"mon": {"host": "g1"}}}
        new = normalize(new)
        off = {"manual:m1": {"dx": 300, "dy": 40}, "manual:m1#pic": {"dx": 5, "dy": 5}, "group:g1/collector": {"dx": 10, "dy": 0},
               "office:0": {"dx": -50, "dy": 0}, "pframe:침지": {"dx": 0, "dy": 20}}
        got = carry_offsets(prj, old, new, off, "process")
        self.assertEqual(got, {"group:g1/collector": {"dx": 10, "dy": 0}, "pframe:침지": {"dx": 0, "dy": 20}})
        self.assertEqual(carry_offsets(prj, old, old, off, "process"), off)     # 틀이 그대로면 모두 남는다
        # 안에 든 상자를 모두 밖으로 옮긴 공간은 처음 높이로 길게 남지 않는다
        col = normalize(old)
        geo = layout_hw(prj, col, mode="process", offsets={"manual:m1": {"dx": 3000, "dy": 0}, "group:g1/collector": {"dx": 3000, "dy": 0},
                                                             "group:g1/target:0": {"dx": 3000, "dy": 0}})
        from hw_diagram import EMPTY_FRAME_H, FRAME_IN
        self.assertEqual(_box(geo, "pframe:침지")["h"], EMPTY_FRAME_H)
        # 키 큰 상자를 작은 틀에 끌어 놓아 위쪽이 틀 위로 나가면 틀 안으로 내리고 틀이 늘어난다(회귀: 상자가 틀과 공정명 띠를 덮었다)
        base = layout_hw(prj, col, mode="process")
        fr, m = _box(base, "pframe:침지"), _box(base, "manual:m1")
        dy = fr["y"] - 100 - m["y"]                                            # 상자 위쪽을 틀 위쪽보다 100 위로(가운데는 틀 안)
        self.assertGreater(m["h"] / 2, 100)
        geo = layout_hw(prj, col, mode="process", offsets={"manual:m1": {"dx": 0, "dy": dy}})
        fr2, m2 = _box(geo, "pframe:침지"), _box(geo, "manual:m1")
        self.assertEqual(m2["y"], fr2["y"] + FRAME_IN)
        self.assertGreaterEqual(fr2["y"] + fr2["h"], m2["y"] + m2["h"])

    def test_removed_note_drops_its_offsets(self):
        """회귀(2026-12-02 점검): 메모를 지우고 새로 더하면 같은 번호(n1)를 다시 써서, 지운 메모의 위치 조정·크기가 새 메모에 붙었다."""
        import copy
        from collection import apply_edit
        from hw_diagram import carry_offsets
        prj = _project()
        old = normalize({**_collection(), "notes": [{"id": "n1", "pos": {"group": [200, 150]}, "lines": ["메모"]}]})
        new = normalize(apply_edit(copy.deepcopy(old), prj, {"op": "remove_note", "id": "n1"}))
        off = {"note:n1": {"dx": 300, "dy": 120}, "size:note:n1": {"dx": 40, "dy": 10}, "upper:0": {"dx": 5, "dy": 5}}
        self.assertEqual(carry_offsets(prj, old, new, off, "group"), {"upper:0": {"dx": 5, "dy": 5}})
        self.assertEqual(carry_offsets(prj, old, old, off, "group"), off)          # 메모가 그대로면 남는다


class TestQuantityText(unittest.TestCase):
    def test_new_and_existing_quantity_text(self):
        """그림 속 수량 표기(2026-11-30 팀장님 시연 회의 조치, 사용자 결정: x 없이): 신규는 숫자, 기존은 괄호로 옆에 붙인다."""
        from diagrams import _qty_suffix, qty_text
        from hw_diagram import count_mark
        self.assertEqual(qty_text(4, 2), "4(2)")
        self.assertEqual(qty_text(0, 2), "(2)")
        self.assertEqual(qty_text(4, 0), "4")
        self.assertEqual((qty_text(1, 0), qty_text(0, 1)), ("", ""))                 # 1대는 이전처럼 붙이지 않는다
        self.assertEqual(qty_text(1, 1), "1(1)")
        e = Equipment("t", "태블릿 PC", qty_new={"침지": 4}, qty_existing={"포장": 2})
        self.assertEqual(_qty_suffix(e), " 4(2)")
        self.assertEqual((count_mark(3, "new"), count_mark(3, "existing"), count_mark(1, "new")), (" 3", " (3)", ""))


class TestProcessColumns(unittest.TestCase):
    """공정별 열(collection.json 의 columns = process, 2026-11-23 담꽃 v3.1 2.1)과 여러 줄 나눔."""

    def test_process_columns_hold_chains_and_inputs(self):
        geo = layout_hw(_project(), _process_collection())
        ids = [b["id"] for b in geo["boxes"]]
        self.assertEqual([i for i in ids if i.startswith("pframe:") and "/" not in i], ["pframe:침지", "pframe:포장"])   # 공정 목록 순서
        frame, c1, c2 = _box(geo, "pframe:침지"), _box(geo, "group:g1/collector"), _box(geo, "group:g2/collector")
        # 같은 공정의 집계 장치 사슬은 틀 안에 가로로 나란히(Figma HW구성도_양식: 공정마다 사슬이 아래로 길어지지 않게)
        self.assertGreater(c2["x"], c1["x"] + c1["w"])
        self.assertTrue(c1["wrapped"] and not c2["wrapped"])                    # g1 만 PLC 가 있다
        self.assertAlmostEqual(c1["y"] - WRAP_PAD, c2["y"])                     # 같은 높이에서 시작(묶음 상자 여백만큼 안쪽)
        self.assertGreater(frame["w"], 2 * _box(geo, "pframe:포장")["w"])     # 두 칸 너비
        head = _box(geo, "pframe:침지/head")
        # 공정명 띠는 틀 바로 위, 틀 너비의 86% 가운데(2026-11-26 Figma HW구성도_양식)
        self.assertAlmostEqual(head["y"] + head["h"], frame["y"])
        self.assertAlmostEqual(head["w"], frame["w"] * 0.86)
        self.assertAlmostEqual(head["x"] + head["w"] / 2, frame["x"] + frame["w"] / 2)
        tablet, scanner = _box(geo, "manual:g3"), _box(geo, "group:g3/input:0")    # 사람 입력 그룹과 그 입력 장치도 열 안에
        for b in (tablet, scanner):
            self.assertTrue(frame["x"] <= b["x"] and b["x"] + b["w"] <= frame["x"] + frame["w"] and b["y"] + b["h"] <= frame["y"] + frame["h"], b["id"])
        self.assertEqual(tablet["y"], _box(geo, "manual:g4")["y"])             # 줄 안에서 입력 장치 높이를 맞춘다
        self.assertEqual(tablet["title"], "작업자")
        # 사슬마다 집계 선에서 바로 내려온다(갈림점 표시)
        for c in (c1, c2):
            cx = c["x"] + c["w"] / 2
            self.assertTrue(any(ln.get("dot") and ln["pts"][-1][0] == cx for ln in geo["lines"]), c["id"])
        moved = layout_hw(_project(), _process_collection(), offsets={"pframe:침지": {"dx": 40, "dy": 0}})
        for bid in ("pframe:침지/head", "group:g2/collector", "manual:g3", "group:g3/input:0"):
            self.assertAlmostEqual(_box(moved, bid)["x"] - _box(geo, bid)["x"], 40, msg=bid)   # 공정 틀을 옮기면 열 전체가 옮겨진다

    def test_group_without_process_is_not_drawn_in_process_figure(self):
        """공정별 그림에는 공정 목록에서 고른 공정의 공간만 있다(2026-11-30 시연 회의 조치: 그룹별과 공정별이 한 그림에 섞여 나왔다).
        공정을 정하지 않은 그룹은 이 그림에 나오지 않고 알린다('공정 없음' 공간 없음). 집계 선은 공간 틀 안 위쪽을 지나고,
        공정명 띠는 상위 시스템과 겹치지 않는다(Figma HW구성도_양식)."""
        from hw_diagram import BAND_H
        col = _process_collection()
        col["groups"][3]["process"] = ""                                          # 포장 그룹의 공정을 비운다
        geo = layout_hw(_project(), col)
        self.assertFalse(any(b["id"].startswith("pframe:기타") or b["id"] == "manual:g4" for b in geo["boxes"]))
        head, frame = _box(geo, "pframe:침지/head"), _box(geo, "pframe:침지")
        self.assertEqual(head["name"], "침지")
        self.assertEqual(frame["process"], "침지")
        bus = [ln for ln in geo["lines"] if ln["dash"] and len(ln["pts"]) == 2 and ln["pts"][0][1] == ln["pts"][1][1]
               and ln["pts"][0][0] < frame["x"] + frame["w"] / 2 < ln["pts"][1][0]]
        self.assertTrue(bus and frame["y"] < bus[0]["pts"][0][1] < frame["y"] + 60)
        upper = _box(geo, "upper:0")
        self.assertGreaterEqual(head["y"], upper["y"] + upper["h"] + 20)
        self.assertEqual(head["h"], BAND_H)
        scr = geometry_for_screen(_project(), col)                              # 화면은 공간의 공정과 빠진 그룹을 읽는다
        self.assertEqual({b["id"]: b.get("process") for b in scr["boxes"] if b["kind"] == "frame"}, {"pframe:침지": "침지"})
        self.assertEqual(scr["hidden"], ["g4"])
        from collection import missing_parts                                     # 빠진 것 확인에도 알린다
        self.assertTrue(any(m.startswith("공정별 그림에 나오지 않는 그룹이 있습니다: ") for m in missing_parts(_project(), col)))
        grp = geometry_for_screen(_project(), col, mode="group")                # 같은 자료의 그룹별 그림에는 모두 나온다
        self.assertEqual(grp["mode"], "group")
        self.assertTrue(any(b["id"] == "manual:g4" for b in grp["boxes"]))
        self.assertFalse(any(b["kind"] == "phead" for b in grp["boxes"]))

    def test_upper_link_label_clears_process_band(self):
        """집계 선 표기(OPC-UA 등)는 공정명 띠와 겹치지 않는다(2026-11-27 사용자 요청: 침지 공정명과 'TCP-IP'가 겹쳤다).
        띠가 있으면 표기를 띠 위, 상위 시스템 아래에 둔다."""
        from PIL import ImageDraw
        from diagrams import FONT_B, _font
        from hw_diagram import link_pill
        probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        col = _process_collection()
        col["upper_link"] = "TCP-IP"
        geo = layout_hw(_project(), col)
        lb = next(x for x in geo["labels"] if x.get("id") == "link:upper")
        pill = link_pill(lb, probe.textlength(lb["text"], font=_font(FONT_B, 28)))
        heads = [b for b in geo["boxes"] if b["kind"] == "phead"]
        self.assertTrue(heads)
        for h in heads:
            apart = pill[2] <= h["x"] or pill[0] >= h["x"] + h["w"] or pill[3] <= h["y"] or pill[1] >= h["y"] + h["h"]
            self.assertTrue(apart, (pill, h["id"]))
        up = _box(geo, "upper:0")
        self.assertGreaterEqual(pill[1], up["y"] + up["h"])                       # 상위 시스템 상자와도 겹치지 않는다

    def test_process_frames_fit_own_content_and_moved_out_boxes(self):
        """공정 틀은 저마다 안에 든 것만큼의 높이다(2026-11-27 사용자 요청: 같은 줄의 가장 긴 틀에 맞춰 과하게 길었다).
        위치 조정으로 틀 밖에 옮긴 상자는 빼고 재며, 다음 줄도 그만큼 올라온다. 옮긴 입력 장치가 연결 기기 선 밖이어도 TCP-IP 선이
        그 장치 상단 가운데까지 간다(선이 길이 0 으로 끊겼다)."""
        prj = _project()
        prj.processes = ["침지", "포장"] + [f"공정{i}" for i in range(3)]
        col = _process_collection(n_extra=3)
        col["process_per_row"] = 2                                               # 침지(2칸) 한 줄, 다음 줄에 포장·공정0(공정별 그림의 칸 수)
        base = layout_hw(prj, col)
        moved = layout_hw(prj, col, offsets={"manual:g3": {"dx": 2600, "dy": 0}, "group:g3/input:0": {"dx": 2600, "dy": 0}})
        f0, f1 = _box(base, "pframe:침지"), _box(moved, "pframe:침지")
        self.assertLess(f1["h"], f0["h"] - 100)                                  # 옮긴 입력 장치 자리만큼 줄었다
        self.assertLess(_box(moved, "pframe:포장")["y"], _box(base, "pframe:포장")["y"] - 100)   # 다음 줄이 올라온다
        tb = _box(moved, "manual:g3")
        cx = tb["x"] + tb["w"] / 2
        bus = [ln for ln in moved["lines"] if ln["dash"] and len(ln["pts"]) == 2 and ln["pts"][0][1] == ln["pts"][1][1]
               and ln["pts"][0][1] < tb["y"] and ln["pts"][0][0] <= cx <= ln["pts"][1][0] and ln["pts"][1][0] - ln["pts"][0][0] > 50]
        self.assertTrue(bus, "옮긴 입력 장치까지 가는 TCP-IP 가로선")
        # 한 줄에 높이가 다른 틀: 각자 안에 든 것만큼
        geo = layout_hw(prj, _process_collection())
        a, b = _box(geo, "pframe:침지"), _box(geo, "pframe:포장")
        self.assertNotEqual(round(a["h"]), round(b["h"]))

    def test_set_space_process(self):
        """공정별 그림의 공간은 그룹이 쓰는 공정이다(2026-12-01 사용자 결정: '공정 공간'을 따로 고르지 않는다). 저장된 process_spaces 는
        쓰지 않고 정리하면 지운다. 공간 하나의 공정을 바꾸면(set_space_process) 그 공간의 그룹 공정이 바뀌고, 같은 공정의 공간과 합쳐진다.
        목록에 없는 공정·그룹 없는 공간은 거부하고, 공간을 고르던 op(add_space·remove_space·move_space)는 없다."""
        from collection import CollectionError, apply_edit, hidden_in_process_figure, space_list
        prj, col = _project(), _process_collection()
        self.assertEqual(space_list(col, prj), ["침지", "포장"])
        old = {**col, "process_spaces": ["포장"]}                                 # 예전에 고른 공간: 쓰지 않는다
        self.assertEqual(space_list(old, prj), ["침지", "포장"])
        self.assertNotIn("process_spaces", normalize(old))
        self.assertEqual([b["id"] for b in layout_hw(prj, old)["boxes"] if b["kind"] == "frame"], ["pframe:침지", "pframe:포장"])
        out = apply_edit(col, prj, {"op": "set_space_process", "from": "침지", "to": "포장"})
        self.assertEqual({g["process"] for g in out["groups"]}, {"포장"})        # 같은 공정의 공간과 합쳐진다
        self.assertEqual(space_list(out, prj), ["포장"])
        nop = normalize({**col, "groups": [{**col["groups"][0], "process": ""}] + col["groups"][1:]})
        self.assertIn(col["groups"][0]["id"], [g["id"] for g in hidden_in_process_figure(nop, prj)])   # 공정을 정하지 않은 그룹만 빠진다
        for bad in ({"op": "set_space_process", "from": "침지", "to": "없는 공정"}, {"op": "set_space_process", "from": "없는 공간", "to": "침지"},
                    {"op": "add_space", "name": "포장"}, {"op": "remove_space", "name": "침지"}, {"op": "move_space", "name": "침지", "to": 1}):
            with self.assertRaises(CollectionError, msg=str(bad)):
                apply_edit(col, prj, bad)

    def test_frame_shape_follows_form(self):
        """공간 틀은 왼쪽 위·오른쪽 아래만 둥글고 그림자가 있다(양식 round2DiagRect). 오른쪽 위 모서리는 각지게 그린다."""
        geo = layout_hw(_project(), _process_collection())
        frame = _box(geo, "pframe:포장")
        im = draw_hw(_project(), _process_collection(), geo)
        x1, y0 = round(frame["x"] + frame["w"]), round(frame["y"])
        self.assertLess(sum(im.getpixel((x1 - 2, y0 + 2))), 300)               # 오른쪽 위: 각진 모서리(검은 선)
        x0 = round(frame["x"])
        self.assertGreater(sum(im.getpixel((x0 + 3, y0 + 3))), 600)            # 왼쪽 위: 둥근 모서리 바깥은 흰 바탕
        sx, sy = x1 + 5, round(frame["y"] + frame["h"] / 2)
        self.assertNotEqual(im.getpixel((sx, sy)), (255, 255, 255))              # 오른쪽 그림자

    def test_space_without_chain_starts_low_with_devices_in_bottom_cell(self):
        """Figma 주식회사담꽃_V3.1 2.1(29쪽): 사슬이 없는 공간(입고·가열 등)은 사슬이 있는 공간보다 낮게 시작하고, 기기는 줄의 TCP-IP 선
        아래칸에 둔다(2026-11-30 사용자 요청). 전에는 모든 틀이 줄 위쪽에서 시작해 사슬이 없는 공간은 기기 위가 크게 비었다."""
        geo = layout_hw(_project(), _process_collection())
        dip, pack = _box(geo, "pframe:침지"), _box(geo, "pframe:포장")
        tab = _box(geo, "manual:g4")
        self.assertGreater(pack["y"], dip["y"] + 200)                            # 포장(태블릿만)은 낮게 시작한다
        self.assertLess(tab["y"] - pack["y"], 200)                               # 기기 위가 비지 않는다
        self.assertGreaterEqual(pack["y"] + pack["h"], tab["y"] + tab["h"])      # 아래칸의 기기는 틀 안(모자라면 틀이 늘어난다)
        ty = tab["y"] - 50                                                       # 줄의 TCP-IP 선이 틀 안 위쪽, 기기 바로 위를 지난다
        self.assertTrue(pack["y"] < ty)
        self.assertTrue(any(len(ln["pts"]) == 2 and ln["pts"][0][1] == ln["pts"][1][1] == ty for ln in geo["lines"]))

    def test_many_columns_wrap_into_rows(self):
        prj = _project()
        prj.processes = ["침지", "포장"] + [f"공정{i}" for i in range(6)]
        geo = layout_hw(prj, _process_collection(n_extra=6))                     # 침지(사슬 둘, 2칸)·포장 + 6 공정 = 8 열, 9 칸
        frames = [b for b in geo["boxes"] if b["kind"] == "frame"]
        # 줄은 틀 안 기기의 줄 번호로 센다(2026-11-30: 사슬이 없는 공간은 틀이 내려와 같은 줄이어도 틀 위쪽 높이가 다르다)
        row_of = {f["id"]: next(b["row"] for b in geo["boxes"] if b.get("frame") == f["id"] and isinstance(b.get("row"), int)) for f in frames}
        self.assertEqual(sorted(set(row_of.values())), [0, 1, 2])                # 4칸씩 세 줄
        self.assertEqual([f["id"] for f in frames if row_of[f["id"]] == 0], ["pframe:침지", "pframe:포장", "pframe:공정0"])
        tops = sorted({round(b["y"]) for b in frames if row_of[b["id"]] in (0, 1)})
        self.assertGreater(min(b["w"] for b in frames), 400)
        rows = sorted({round(ln["pts"][0][1]) for ln in geo["lines"] if ln["dash"] and len(ln["pts"]) == 2
                       and ln["pts"][0][1] == ln["pts"][1][1] and ln.get("dot") is None and ln["pts"][0][1] < tops[1]})
        self.assertTrue(rows)
        im = render(prj, _process_collection(n_extra=6), width=1200)
        small = im.resize((200, max(1, im.height // 6)))
        self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in set(small.getdata())))

    def test_group_columns_wrap_and_bus_reaches_second_row(self):
        col = normalize({"upper": ["MES"], "groups": [
            {"id": f"g{i}", "collector": "col", "kind": "new", "targets": ["feeder"], "data": ["가동"]} for i in range(6)]})
        geo = layout_hw(_project(), col)
        frames = [_box(geo, f"frame:g{i}") for i in range(6)]
        self.assertEqual(len({round(f["y"]) for f in frames}), 2)               # 열이 좁아지지 않게 두 줄로 나눈다
        second = _box(geo, "group:g5/collector")
        hx = second["x"] + second["w"] / 2
        self.assertTrue(any(ln["pts"][-1] == (hx, second["y"]) and ln.get("dot") for ln in geo["lines"]))   # 둘째 줄 집계 장치에도 선이 닿는다

    def test_columns_are_kept(self):
        col = _process_collection()
        self.assertEqual(col["columns"], "process")
        self.assertNotIn("columns", normalize({"groups": []}))                   # 기본(수집 그룹별)은 적지 않는다

    def test_old_location_is_dropped_and_not_drawn(self):
        """설치 위치를 없앴다(2026-12-04 사용자 요청: 그룹 창의 설치 위치 칸 대신 그림의 메모로 적는다). 옛 자료의 값(groups[].location)은
        정리에서 버리고, 공정명 아래의 설치 장소 상자(loc)는 작업판·문서용 그림·PPT 어디에도 그리지 않는다. 긴 값이 남아 있어도 저장을 막지 않는다."""
        from hw_diagram import SIZE_KINDS, link_key
        raw = {"upper": ["MES"], "columns": "process", "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "location": "침지실, 세척실", "targets": ["feeder"], "data": ["가동 시간"]},
            {"id": "g2", "collector": "pop", "kind": "new", "link": "무선", "process": "포장", "location": "가" * 61, "manual": True,
             "targets": ["작업자"], "data": ["포장 수량"]}]}
        col = normalize(raw)
        self.assertTrue(all("location" not in g for g in col["groups"]))
        self.assertEqual(validate(col, _project()), [])                         # 60자를 넘는 옛 값이 있어도 오류가 아니다
        for mode in ("process", "group"):
            geo = layout_hw(_project(), col, mode=mode)
            self.assertEqual([b["id"] for b in geo["boxes"] if b["kind"] == "loc" or "/loc:" in b["id"]], [], mode)
            self.assertFalse(any(b["kind"] == "loc" for b in geometry_for_screen(_project(), col, mode=mode, offsets={})["boxes"]), mode)
        geo = layout_hw(_project(), col, mode="process")
        # 장소 상자의 자리(한 줄에 54)를 비워 두지 않는다: 사슬은 값이 없던 자료와 같은 자리에서 시작한다
        plain = layout_hw(_project(), normalize({**raw, "groups": [{k: v for k, v in g.items() if k != "location"} for g in raw["groups"]]}),
                          mode="process")
        self.assertEqual([(b["id"], b["x"], b["y"], b["w"], b["h"]) for b in geo["boxes"]],
                         [(b["id"], b["x"], b["y"], b["w"], b["h"]) for b in plain["boxes"]])
        draw_hw(_project(), col, geo)                                           # 문서용 그림을 오류 없이 그린다
        # 위치 조정 방식의 옛 파일(hw_layout.json)에 장소 상자를 옮기거나 늘인 값이 남아 있어도 다른 상자는 그대로다
        stale = layout_hw(_project(), col, mode="process", offsets={"pframe:침지/loc:0": {"dx": 30, "dy": 5}, "size:pframe:침지/loc:0": {"dx": 10, "dy": 4}})
        self.assertEqual([(b["id"], b["x"], b["y"], b["w"], b["h"]) for b in stale["boxes"]],
                         [(b["id"], b["x"], b["y"], b["w"], b["h"]) for b in geo["boxes"]])
        self.assertNotIn("loc", SIZE_KINDS)
        self.assertIsNone(link_key({"id": "pframe:침지/loc:0", "kind": "loc", "frame": "pframe:침지", "name": "침지실"}))   # 열쇠도 없다

    def test_old_location_box_is_not_exported_to_ppt(self):
        """PPT 로 내보낸 HW 구성도에도 설치 위치 도형이 없다(2026-12-04 사용자 요청)."""
        import zipfile
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        col = normalize({"upper": ["MES"], "columns": "process", "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "location": "침지실", "targets": ["feeder"], "data": ["가동 시간"]}]})
        with tempfile.TemporaryDirectory() as tmp:
            deck = Deck()
            add_hw_slide(deck, _project(), col)
            out = Path(tmp) / "hw.pptx"
            deck.save(out)
            with zipfile.ZipFile(out) as z:
                xml = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
        self.assertIn("공정명", xml)                                             # 공정명 띠는 그대로 있다
        self.assertNotIn("설치 위치", xml)
        self.assertNotIn("침지실", xml)


class TestFigmaTemplate(unittest.TestCase):
    """Figma HW구성도_양식 반영(2026-11-24): 집계 장치·PLC 묶음 상자, 틀 안 입력 장치, 사진 든 상위 시스템, 사무실 기기."""

    def test_collector_and_plc_share_one_wrap_box(self):
        geo = layout_hw(_project(), _collection())
        wraps = {w["id"]: w for w in geo["wraps"]}
        self.assertEqual(list(wraps), ["group:g1/unit"])                          # PLC 가 없는 g2 는 묶지 않는다
        w, c, p = wraps["group:g1/unit"], _box(geo, "group:g1/collector"), _box(geo, "group:g1/plc")
        for b in (c, p):
            self.assertTrue(w["x"] < b["x"] and b["x"] + b["w"] < w["x"] + w["w"] and w["y"] < b["y"] and b["y"] + b["h"] < w["y"] + w["h"], b["id"])
        port_down = next(lb for lb in geo["labels"] if lb["text"] == "RS232C")    # PLC 아래 통신 표기도 묶음 안
        self.assertTrue(p["y"] + p["h"] < port_down["y"] < w["y"] + w["h"] - 20)
        self.assertEqual(w["color"], "new")
        self.assertTrue(c["wrapped"] and not _box(geo, "group:g2/collector")["wrapped"])
        moved = layout_hw(_project(), _collection(), offsets={"frame:g1": {"dx": 30, "dy": 0}})
        self.assertAlmostEqual(moved["wraps"][0]["x"] - w["x"], 30)               # 틀을 옮기면 묶음 상자도 따라간다

    def test_group_inputs_sit_inside_frame_below_tcp_line(self):
        geo = layout_hw(_project(), _collection())
        frame, tgt, pop = _box(geo, "frame:g1"), _box(geo, "group:g1/target:0"), _box(geo, "group:g1/input:0")
        self.assertLessEqual(pop["y"] + pop["h"], frame["y"] + frame["h"])       # 입력 장치가 틀 안 맨 아래
        self.assertEqual(frame["h"], _box(geo, "frame:g2")["h"])                  # 줄 안의 틀 높이를 맞춘다
        tcp = [ln for ln in geo["lines"] if ln["color"] == "#1F4E79" and len(ln["pts"]) == 2
               and ln["pts"][0][1] == ln["pts"][1][1] and tgt["y"] + tgt["h"] < ln["pts"][0][1] < pop["y"]]
        self.assertTrue(tcp)                                                      # TCP-IP 선이 설비와 입력 장치 사이로 틀을 지난다
        self.assertLess(tcp[0]["pts"][0][1], frame["y"] + frame["h"])

    def test_upper_with_picture_and_network_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            pic = Path(tmp) / "p.png"
            Image.new("RGB", (40, 30), "#808080").save(pic)
            prj = _project()
            prj.equipment += [Equipment("edge", "Edge PC", qty_new={"-": 1}, image=str(pic))]
            prj.equipment[4].image = str(pic)                                    # VPN 라우터(N/W)
            col = _collection()
            ups = upper_boxes(prj, col, 1000, 50)
            mes, vpn, edge = ups
            self.assertEqual((mes["kind"], mes.get("pic")), ("upper", None))     # 사진 없음: 이름만 든 둥근 상자
            self.assertEqual(vpn["kind"], "device")                               # 망 장비: 상자 없이 이름과 사진
            self.assertEqual(edge["kind"], "upper")                               # 사진 있는 상위 시스템: 둥근 상자 안에 사진과 이름
            self.assertEqual(Path(edge["pic"]), pic)
            self.assertIs(office_source(ups), vpn)                                # 사무실 선은 VPN 라우터에서 나간다
            render(prj, col, width=600)                                           # 그리기 오류 없음

    def test_office_without_box_and_no_outer_border(self):
        """바깥 테두리는 두르지 않는다(양식 원본 PPT 에 없다. Figma 화면의 테두리는 섹션 외곽선이었다, 2026-11-24)."""
        prj, col = _project(), _collection()
        geo = layout_hw(prj, col)
        im = draw_hw(prj, col, geo)
        new_rgb = tuple(int(project_colors(prj)[0][i:i + 2], 16) for i in (1, 3, 5))
        mon = _box(geo, "office:0")                                               # 관제 모니터(신규): 점선 상자 없이 이름만
        crop = im.crop((int(mon["x"]), int(mon["y"]), int(mon["x"] + mon["w"]), int(mon["y"] + mon["h"])))
        self.assertNotIn(new_rgb, set(crop.getdata()))
        for x in range(0, 20):                                                    # 그림 가장자리에 테두리 선이 없다
            self.assertEqual(im.getpixel((x, im.height // 2)), (255, 255, 255))
            self.assertEqual(im.getpixel((im.width // 2, im.height - 1 - x)), (255, 255, 255))
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        deck = Deck()
        add_hw_slide(deck, prj, col)
        self.assertNotIn("바깥 테두리", repr(deck.slides[-1].shapes))             # PPT 에도 테두리 도형이 없다

    def test_ppt_export_with_process_columns(self):
        """공정명 띠·설치 위치 상자에는 ref·color 가 없어 PPT 내보내기가 KeyError 로 멈췄다(2026-11-24 수정)."""
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        add_hw_slide(Deck(), _project(), _process_collection())


class TestNameWrap(unittest.TestCase):
    """회귀(2026-11-25): 좁은 상자의 이름을 한 줄로 적어 옆 상자의 이름과 겹쳤다(대상 설비가 여럿인 그룹, 입력 장치가 나란한 열).
    양식(Figma HW구성도_양식의 "바코드 / 스캐너")처럼 상자 너비에서 줄을 나눈다."""

    @staticmethod
    def _wide_project() -> Project:
        return Project("테스트", "사업", ["입고", "가공"], [
            Equipment("col", "데이터 수집장치", qty_new={"가공": 1}),
            Equipment("tab", "태블릿 PC", qty_new={"입고": 1}),
            Equipment("scan", "무선 바코드 스캐너", qty_new={"입고": 2, "가공": 1}),
        ])

    @staticmethod
    def _wide_collection(columns: str) -> dict:
        return normalize({"upper": ["MES"], "office": [], "columns": columns, "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "가공", "plc": True, "data": ["가동 시간"],
             "targets": ["CNC 선반 1호기", "CNC 선반 2호기", "머시닝센터 3호기"],
             "inputs": [{"ref": "tab", "data": ["작업 실적"]}, "scan"]},
            {"id": "g2", "collector": "tab", "kind": "new", "process": "입고", "manual": True, "targets": ["작업자"],
             "data": ["입고 실적"], "inputs": [{"ref": "scan", "data": ["LOT 번호"]}]},
        ]})

    def test_names_wrap_inside_narrow_boxes(self):
        from PIL import ImageDraw
        from diagrams import FONT_B, _font
        from hw_diagram import NAME_LH, input_label, name_lines, part_boxes, target_label
        probe, font = ImageDraw.Draw(Image.new("RGB", (1, 1))), _font(FONT_B, 28)
        for columns in ("group", "process"):
            prj, col = self._wide_project(), self._wide_collection(columns)
            geo = layout_hw(prj, col)
            named = [b for b in geo["boxes"] if b["kind"] in ("target", "input")]
            self.assertTrue(any(b["name_rows"] > 1 for b in named), columns)        # 한 줄에 들어가지 않는 이름이 있는 구성이다
            for b in named:
                label = target_label(prj, b["ref"]) if b["kind"] == "target" else input_label(prj, b, geo["boxes"])
                lines = name_lines(label, b["w"])
                self.assertLessEqual(len(lines), b["name_rows"], b["id"])             # 배치가 잡아 둔 줄 수 안에 든다
                for t in lines:                                                       # 줄마다 상자 너비 안(옆 상자로 넘어가지 않는다)
                    self.assertLessEqual(probe.textlength(t, font=font), b["w"], (b["id"], t))
                pt = part_boxes(b)
                self.assertGreaterEqual(pt["name"][3] - pt["name"][1], 36 + (b["name_rows"] - 1) * NAME_LH, b["id"])
                self.assertLessEqual(pt["name"][3], b["y"] + b["h"], b["id"])         # 이름 자리가 상자 안
                if "text" in pt:                                                      # 데이터 항목은 이름 아래, 상자 안
                    self.assertGreaterEqual(pt["text"][1], pt["name"][3], b["id"])
                    self.assertLessEqual(pt["text"][3], b["y"] + b["h"], b["id"])
                if b["kind"] == "target":                                             # 사진 칸은 이름 아래
                    self.assertGreaterEqual(pt["pic"][1], pt["name"][3], b["id"])
            inputs = sorted((b for b in named if b["kind"] == "input" and b["group"] == "g1"), key=lambda b: b["x"])
            for a, b in zip(inputs, inputs[1:]):                                      # 나란한 입력 장치 상자는 겹치지 않는다
                if abs(a["y"] - b["y"]) < 1:
                    self.assertLessEqual(a["x"] + a["w"], b["x"], columns)
            render(prj, col, width=600)                                               # 그리기 오류 없음
            from diagram_ppt import add_hw_slide
            from pptx_writer import Deck
            deck = Deck()
            add_hw_slide(deck, prj, col)                                              # PPT 도 같은 줄로 나눈다(줄 바꿈이 든 글자 상자)
            shapes = repr(deck.slides[-1].shapes)
            self.assertNotIn("<a:t>머시닝센터 3호기</a:t>", shapes)
            self.assertIn("<a:t>3호기</a:t>", shapes)

    def test_single_line_names_keep_their_place(self):
        """한 줄에 들어가는 이름은 줄 수 1, 상자 높이와 이름 자리는 이전 값 그대로다."""
        from hw_diagram import part_boxes
        geo = layout_hw(_project(), _collection())
        pop, tgt = _box(geo, "group:g1/input:0"), _box(geo, "group:g1/target:0")
        self.assertEqual((pop["name_rows"], tgt["name_rows"]), (1, 1))
        self.assertEqual(pop["h"], 150 + 40 + len(pop["lines"]) * 30 + 20)
        pt = part_boxes(tgt)
        self.assertEqual(pt["name"], [tgt["x"], tgt["y"] + 6, tgt["x"] + tgt["w"], tgt["y"] + 46])
        self.assertEqual(pt["pic"][1], tgt["y"] + 52)


class TestServer(unittest.TestCase):
    def test_drop_changes_process_host_and_place(self):
        """위치 탭에서 끌어 놓으면 구성도 바꾼다(2026-11-30 사용자 요청): 다른 공정 공간에 놓으면 공정, 연결 기기는 그 공간에 붙는다.
        같은 틀 안에서 옮기기만 하면 구성은 그대로다. 배치할 자리(틀 안·틀 아래)는 2026-12-01 부터 끌어 놓아도 바뀌지 않는다."""
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_process_collection(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            geo = lambda: {b["id"]: b for b in app.hw_geometry(False, "process")["boxes"]}   # noqa: E731
            g = geo()
            col, pack = g["group:g1/collector"], g["pframe:포장"]
            self.assertEqual(app.hw_drop({"id": "group:g1/collector", "dx": 5, "dy": 5, "figure": "process"})["changed"], False)
            dx = pack["x"] + pack["w"] / 2 - (col["x"] + col["w"] / 2)
            dy = pack["y"] + 60 - (col["y"] + col["h"] / 2)
            r = app.hw_drop({"id": "group:g1/collector", "dx": dx, "dy": dy, "figure": "process"})
            self.assertTrue(r["ok"] and r["changed"], r)
            self.assertEqual(next(x for x in app.collection()["groups"] if x["id"] == "g1")["process"], "포장")
            self.assertEqual(geo()["group:g1/collector"]["frame"], "pframe:포장")
            # 배치할 자리(틀 안·틀 아래)는 끌어 놓아도 바뀌지 않는다(2026-12-01 사용자 지시. 전에는 틀 아래에 놓으면 '틀 아래'로 바꿨다)
            g = geo()
            tab, fr = g["manual:g4"], g["pframe:포장"]
            r = app.hw_drop({"id": "manual:g4", "dx": 0, "dy": fr["y"] + fr["h"] + 80 - tab["y"], "figure": "process"})
            self.assertEqual(r, {"ok": True, "changed": False})
            self.assertNotIn("place", next(x for x in app.collection()["groups"] if x["id"] == "g4"))
            g3 = geo()
            # 연결 기기를 공간에 놓으면 그 공간에 붙는다
            mon, dip = g3["office:0"], g3["pframe:침지"]
            r = app.hw_drop({"id": "office:0", "dx": dip["x"] + 100 - mon["x"], "dy": dip["y"] + 100 - mon["y"], "figure": "process"})
            self.assertTrue(r["changed"], r)
            self.assertEqual(app.collection()["office_at"], {"mon": {"space": "침지"}})

    def test_route_preview_returns_only_moved_lines(self):
        """끄는 동안 선의 예상 경로(2026-11-30 사용자 요청): 옮긴 상자에 이어지는 선만 새 좌표로 주고, 파일은 바꾸지 않는다."""
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            self.assertEqual(app.hw_route({"boxes": {}})["lines"], [])                         # 옮기지 않으면 바뀌는 선이 없다
            up = next(b for b in app.hw_geometry()["boxes"] if b["id"] == "upper:0")
            r = app.hw_route({"boxes": {"upper:0": {"dx": 40, "dy": 0}}})
            self.assertTrue(r["ok"] and r["lines"])
            cx = up["x"] + up["w"] / 2 + 40                                                      # 옮긴 상자의 가운데에서 나가는 선이 있다
            self.assertTrue(any(abs(p[0] - cx) < 1 for ln in r["lines"] for p in ln["pts"]))
            self.assertFalse((pdir / "hw_layout.json").exists())
            self.assertFalse(app.hw_route({"boxes": {"upper:0": {"dx": "a", "dy": 0}}})["ok"])
            # 끄는 상자를 주면 그 상자에 닿는 선만(회귀: 바뀐 선을 모두 주어 그림 전체에 예상 경로가 깔렸다)
            fid = "frame:g2"
            fr = next(b for b in app.hw_geometry()["boxes"] if b["id"] == fid)
            every = app.hw_route({"boxes": {fid: {"dx": 300, "dy": 200}}})["lines"]
            near = app.hw_route({"boxes": {fid: {"dx": 300, "dy": 200}}, "ids": [fid]})["lines"]
            self.assertTrue(near)
            self.assertLess(len(near), len(every))                                              # 옮긴 틀에 닿지 않는 바뀐 선은 뺀다
            x0, y0, x1, y1 = fr["x"] + 300 - 8, fr["y"] + 200 - 8, fr["x"] + fr["w"] + 300 + 8, fr["y"] + fr["h"] + 200 + 8
            for ln in near:                                                                       # 모두 옮긴 틀에 닿는다
                self.assertTrue(any(min(a[0], b[0]) <= x1 and max(a[0], b[0]) >= x0 and min(a[1], b[1]) <= y1 and max(a[1], b[1]) >= y0
                                    for a, b in zip(ln["pts"], ln["pts"][1:])), ln)
            self.assertEqual(app.hw_route({"boxes": {"link:upper": {"dx": 50, "dy": 0}}, "ids": ["link:upper"]})["lines"], [])   # 선이 없는 띠

    def test_geometry_save_and_render_routes(self):
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            g = app.hw_geometry()
            self.assertTrue(g["ok"] and g["has_groups"])
            r = app.save_hw_layout({"boxes": {"frame:g2": {"dx": 0, "dy": 50}, "모름": {"dx": 1, "dy": 1}}})
            self.assertTrue(r["ok"])
            self.assertEqual(json.loads((pdir / "hw_layout.json").read_text(encoding="utf-8")), {"group": {"frame:g2": {"dx": 0, "dy": 50}}})   # 열 기준별
            self.assertFalse(app.save_hw_layout({"boxes": {"frame:g2": {"dx": "a", "dy": 0}}})["ok"])
            self.assertTrue(app.render_hw_file()["ok"])
            with Image.open(io.BytesIO(app.hw_png())) as im:
                self.assertEqual(im.format, "PNG")
            # 데이터 수집 구성 창의 미리 보기(2026-11-24): 저장하지 않은 구성으로 그리고 파일은 바꾸지 않는다
            before = (pdir / "collection.json").read_bytes()
            draft = _collection()
            draft["upper"] = ["MES"]
            with Image.open(io.BytesIO(app.hw_preview(draft))) as im:
                self.assertEqual((im.format, im.width), ("PNG", 1600))
            self.assertEqual((pdir / "collection.json").read_bytes(), before)
            from collection import CollectionError
            draft["groups"][0]["collector"] = "없는 설비"
            with self.assertRaises(CollectionError):
                app.hw_preview(draft)

    def test_preview_geometry_marks_only_changed_boxes(self):
        """수집 구성 창의 강조(2026-11-26): 그룹의 데이터 항목을 고치면 그 집계 장치 상자의 요약값만 바뀌고,
        대상 설비를 더하면 새 상자가 생긴다. 다른 그룹 상자의 요약값은 같다(자리만 밀린 것은 바뀐 것이 아니다)."""
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            sig = lambda geo: {b["id"]: b["sig"] for b in geo["boxes"]}          # noqa: E731
            base = sig(app.preview_geometry("hw", _collection()))
            draft = _collection()
            draft["groups"][0]["data"] = ["가동 시간", "생산 수량"]
            draft["groups"][0]["targets"].append("침지기")
            got = sig(app.preview_geometry("hw", draft))
            changed = {k for k in got if k not in base or base[k] != got[k]}
            self.assertIn("group:g1/collector", changed)
            self.assertTrue(any(k.startswith("group:g1/target:") and k not in base for k in got))   # 새 대상 설비 상자
            self.assertFalse({k for k in changed if "g2" in k})

    def test_offsets_are_kept_per_column_mode(self):
        """위치 조정은 열 기준(수집 그룹별·공정별)마다 따로 둔다(2026-11-27 사용자 요청: 공정별과 그룹별을 독립적으로, 그림도 독립적으로).
        예전 형식(boxes)은 지금 구성의 열 기준 것이고, 열 기준을 바꿔 저장해도 다른 열 기준의 위치 조정은 그대로 남는다."""
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
            (pdir / "hw_layout.json").write_text(json.dumps({"boxes": {"upper:0": {"dx": 40, "dy": 0}}}), encoding="utf-8")   # 예전 형식
            self.assertEqual(load_offsets(pdir), {"upper:0": {"dx": 40, "dy": 0}})            # 지금(수집 그룹별) 것
            self.assertEqual(load_offsets(pdir, "process"), {})                               # 공정별은 아직 없다
            app = App(pdir)
            col = _collection()
            col["columns"] = "process"
            self.assertTrue(app.save_collection(col)["ok"])                                    # 공정별로 바꿔 저장
            self.assertEqual(load_offsets(pdir), {})
            save_offsets(pdir, {"upper:0": {"dx": -15, "dy": 5}})                              # 공정별에서 옮긴다
            self.assertEqual(load_offsets(pdir, "group"), {"upper:0": {"dx": 40, "dy": 0}})    # 수집 그룹별 것은 그대로
            self.assertEqual(load_offsets(pdir), {"upper:0": {"dx": -15, "dy": 5}})
            # 미리 보기는 그리는 구성의 열 기준 것으로 그린다
            g = app.preview_geometry("hw", _collection())
            p = app.preview_geometry("hw", col)
            self.assertNotEqual(next(b["x"] for b in g["boxes"] if b["id"] == "upper:0"), next(b["x"] for b in p["boxes"] if b["id"] == "upper:0"))

    def test_dialog_preview_edits_draft_without_saving(self):
        """구성은 '수정' 창 미리 보기에서 고친다(2026-11-27 사용자 요청: 작업판은 늘 위치 다듬기). 미리 보기는 빈 자리와 그 받는 것을 주고,
        고치기 하나(draft_edit)는 저장 전 구성에만 적용한다. 저장할 때는 순번으로 가리키던 위치 조정을 새 순번으로 옮긴다."""
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            plain = app.preview_geometry("hw", _collection())
            self.assertFalse(any(b["kind"] == "slot" for b in plain["boxes"]))
            geo = app.preview_geometry("hw", {**_collection(), "_slots": True})
            slots = {b["id"]: b for b in geo["boxes"] if b["kind"] == "slot"}
            self.assertEqual((slots["slot:target:g2"]["accept"], slots["slot:target:g2"]["group"]), ("eq", "g2"))
            self.assertIn("slot:newcol", slots)
            with Image.open(io.BytesIO(app.hw_preview({**_collection(), "_slots": True}))) as a,                     Image.open(io.BytesIO(app.hw_preview(_collection()))) as b:
                self.assertGreater(a.height, b.height)                      # 빈 자리만큼 비운 그림
            before = (pdir / "collection.json").read_text(encoding="utf-8")
            r = app.draft_edit({"collection": _collection(), "op": {"op": "add_target", "id": "g2", "ref": "feeder"}})
            self.assertTrue(r["ok"])
            self.assertIn("feeder", next(g for g in r["collection"]["groups"] if g["id"] == "g2")["targets"])
            self.assertNotIn("pictures", r["collection"])
            self.assertEqual((pdir / "collection.json").read_text(encoding="utf-8"), before)   # 파일은 그대로
            self.assertFalse(app.draft_edit({"collection": _collection(), "op": {"op": "add_target", "id": "없음", "ref": "feeder"}})["ok"])
            # 저장: 상위 시스템 첫째(MES)를 빼면 둘째의 위치 조정(upper:1)이 upper:0 으로 옮겨진다
            save_offsets(pdir, {"upper:1": {"dx": 30, "dy": 0}})
            col = _collection()
            col["upper"] = col["upper"][1:]
            self.assertTrue(app.save_collection(col)["ok"])
            self.assertEqual(load_offsets(pdir), {"upper:0": {"dx": 30, "dy": 0}})


if __name__ == "__main__":
    unittest.main()


class TestBuildSlots(unittest.TestCase):
    """작업판 "구성" 모드의 빈 자리(layout_hw slots, 2026-11-25)."""

    def test_group_columns_get_slots_and_picture_is_unchanged_without(self):
        prj, col = _project(), _collection()
        plain = layout_hw(prj, col)
        self.assertFalse(any(b["kind"] == "slot" for b in plain["boxes"]))
        geo = layout_hw(prj, col, slots=True)
        ids = {b["id"]: b for b in geo["boxes"] if b["kind"] == "slot"}
        self.assertEqual(set(ids), {"slot:upper", "slot:newcol", "slot:target:g1", "slot:target:g2", "slot:plc:g2", "slot:input", "slot:office"})
        self.assertEqual(ids["slot:target:g2"]["group"], "g2")
        # 대상 설비 자리는 대상 설비와 같은 줄, PLC 자리는 PLC 가 있는 열의 PLC 와 같은 높이
        self.assertEqual(ids["slot:target:g1"]["y"], _box(geo, "group:g1/target:0")["y"])
        self.assertEqual(ids["slot:plc:g2"]["y"], _box(geo, "group:g1/plc")["y"])
        self.assertEqual(ids["slot:office"]["x"], _box(geo, "office:0")["x"])
        # 빈 자리는 그리지 않는다: 같은 구성의 그림은 빈 자리만큼 비어 있을 뿐 그려진 상자는 같다
        im = draw_hw(prj, col, geo)
        self.assertEqual(im.width, round(geo["w"]))

    def test_process_figure_slots_show_spaces_and_add_space(self):
        """구성 자리: 공정별 그림은 공간마다 "+ 집계 장치"·"+ 입력 장치"(2026-11-30). 공간은 그룹이 쓰는 공정이라 "+ 공정" 자리는 없다(2026-12-01).
        이전에는 공정 목록의 모든 공정을 열로 보였다(그룹별 그림과 섞였다)."""
        prj = _project()
        col = normalize({"upper": ["MES"], "columns": "process", "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동 시간"]}]})
        geo = layout_hw(prj, col, slots=True)
        self.assertEqual([b["name"] for b in geo["boxes"] if b["kind"] == "phead"], ["침지"])
        slots = {b["id"]: b for b in geo["boxes"] if b["kind"] == "slot"}
        self.assertEqual(slots["slot:newcol:침지"]["process"], "침지")
        self.assertIn("slot:input:침지", slots)
        self.assertNotIn("slot:space", slots)                                     # 공간은 그룹이 쓰는 공정(2026-12-01). "+ 공정" 자리는 없다
        col["groups"].append({**col["groups"][0], "id": "g2", "process": "포장"})
        self.assertEqual([b["name"] for b in layout_hw(prj, col, slots=True)["boxes"] if b["kind"] == "phead"], ["침지", "포장"])
        self.assertFalse(any(b["kind"] == "slot" for b in layout_hw(prj, col)["boxes"]))
        col["process_per_row"], col["per_row"] = 1, 5                           # 그림마다 칸 수가 따로
        rows = {round(b["y"]) for b in layout_hw(prj, col)["boxes"] if b["kind"] == "frame"}
        self.assertEqual(len(rows), 2)

    def test_empty_collection_has_slots(self):
        geo = geometry_for_screen(_project(), normalize({"groups": []}), slots=True)
        self.assertEqual(sorted(b["id"] for b in geo["boxes"] if b["kind"] == "slot"), ["slot:input", "slot:newcol", "slot:office", "slot:upper"])
        s = next(b for b in geo["boxes"] if b["id"] == "slot:newcol")
        self.assertEqual((s["accept"], s["label"]), ("eq", "+ 집계 장치"))

    def test_remap_offsets_follows_order_changes(self):
        from hw_diagram import remap_offsets
        old = {"upper": ["A", "B", "C"], "office": ["x", "y"], "groups": [{"id": "g1", "targets": ["t1", "t2"]}]}
        new = {"upper": ["C", "A"], "office": ["y"], "groups": [{"id": "g1", "targets": ["t2"]}]}
        got = remap_offsets({"upper:0": 1, "upper:1": 2, "upper:2#pic": 3, "office:1": 4, "office:0": 5,
                             "group:g1/target:1#name": 6, "group:g1/target:0": 7, "frame:g1": 8, "link:upper": 9}, old, new)
        self.assertEqual(got, {"upper:1": 1, "upper:0#pic": 3, "office:0": 4, "group:g1/target:0#name": 6, "frame:g1": 8, "link:upper": 9})

    def test_removed_group_offsets_are_dropped(self):
        """뺀 수집 그룹의 틀·상자·크기·조각 위치 조정은 버린다(2026-12-03 사용자 지적: 지운 그룹의 식별자를 새 그룹이 받으면 옛 자리가 붙었다)."""
        from hw_diagram import remap_offsets
        old = {"groups": [{"id": "g1", "targets": []}, {"id": "g3", "targets": ["t"]}]}
        new = {"groups": [{"id": "g1", "targets": []}]}
        got = remap_offsets({"frame:g3": 1, "group:g3/collector": 2, "group:g3/target:0#pic": 3, "size:group:g3/target:0": 4, "manual:g3": 5,
                             "frame:g1": 6, "group:g1/collector": 7}, old, new)
        self.assertEqual(got, {"frame:g1": 6, "group:g1/collector": 7})

    def test_save_keeps_moved_frames_when_groups_are_added(self):
        """그룹을 더해 저장하면 열 자리가 바뀌어도 옮겨 둔 그룹 틀은 그림의 제자리에 있다(2026-12-03 사용자 지적: 저장하면 틀이 겹쳤다)."""
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            col = _collection()
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            save_offsets(pdir, {"frame:g2": {"dx": 40, "dy": 300}}, "group")
            app = App(pdir)
            fr = lambda geo: _box(geo, "frame:g2")   # noqa: E731
            anchor = lambda geo: _box(geo, "upper:0")   # noqa: E731
            g0 = layout_hw(_project(), col, offsets=load_offsets(pdir, "group"), mode="group")
            more = json.loads(json.dumps(col))
            more["groups"].insert(0, {**col["groups"][0], "id": "g9"})
            self.assertTrue(app.save_collection(more)["ok"])
            g1 = layout_hw(_project(), app.collection(), offsets=load_offsets(pdir, "group"), mode="group")
            self.assertAlmostEqual(fr(g1)["x"] - anchor(g1)["x"], fr(g0)["x"] - anchor(g0)["x"], delta=1)
            self.assertAlmostEqual(fr(g1)["y"] - anchor(g1)["y"], fr(g0)["y"] - anchor(g0)["y"], delta=1)

    def test_server_edit_route_saves_and_remaps(self):
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(_collection(), ensure_ascii=False), encoding="utf-8")
            save_offsets(pdir, {"office:1": {"dx": 5, "dy": 5}})
            app = App(pdir)
            g = app.hw_geometry(True)
            self.assertTrue(g["slots"] and any(b["kind"] == "slot" for b in g["boxes"]))
            self.assertFalse(any(b["kind"] == "slot" for b in app.hw_geometry()["boxes"]))
            r = app.edit_collection({"op": "remove_office", "index": 0})
            self.assertTrue(r["ok"])
            self.assertEqual(r["collection"]["office"], ["PC - 생산량"])
            self.assertEqual(load_offsets(pdir), {"office:0": {"dx": 5, "dy": 5}})      # 남은 기기의 위치 조정이 따라온다
            self.assertFalse(app.edit_collection({"op": "add_group", "ref": "없는 장치"})["ok"])
            app.edit_collection({"op": "set_data", "id": "g2", "lines": []})
            self.assertFalse(any("데이터 항목이 없습니다" in c for c in app.state()["checks"]))   # 그럴 수 있어 알리지 않는다(2026-12-04)
            app.edit_collection({"op": "set_plc", "id": "g2", "on": True})
            app.edit_collection({"op": "set_port", "id": "g2", "text": ""})
            self.assertIn("빠진 것: 그룹 2(데이터 수집장치)의 PLC 통신 방식이 없습니다", app.state()["checks"])
            with Image.open(io.BytesIO(app.hw_png(True))) as im:
                self.assertEqual(im.format, "PNG")


class TestRowLink(unittest.TestCase):
    """다음 줄 잇기(2026-12-02 사용자 요청, Figma 주식회사담꽃_V3.1 2.1): 다음 줄 집계 장치로 가는 선이 왼쪽 여백 대신 윗줄 틀 사이의 빈 곳으로
    내려와 줄 사이 틈을 지난다(row_link·process_row_link = "gap"). 기본은 지금처럼 왼쪽 여백."""

    def _col(self, **kw):
        return normalize({"upper": ["MES"], "office": [], "columns": "process", "process_per_row": 2, **kw, "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["침지기"], "data": ["가동"]},
            {"id": "g2", "collector": "col", "kind": "new", "process": "포장", "targets": ["포장기"], "data": ["수온"]},
            {"id": "g3", "collector": "col", "kind": "new", "process": "출하", "targets": ["포장기"], "data": ["x"]}]})

    def test_normalize_keeps_gap_only(self):
        self.assertEqual(self._col(process_row_link="gap", row_link="gap")["process_row_link"], "gap")
        self.assertNotIn("process_row_link", self._col(process_row_link="left"))
        self.assertNotIn("row_link", self._col())

    def test_gap_route_between_frames_and_rows(self):
        prj = _project()
        prj.processes = prj.processes + ["출하"]
        vert = lambda g: [ln for ln in g["lines"] if ln.get("dash") and not ln.get("w") and len(ln["pts"]) == 2   # noqa: E731
                          and ln["pts"][0][0] == ln["pts"][1][0] and abs(ln["pts"][1][1] - ln["pts"][0][1]) > 300]
        base = layout_hw(prj, self._col(), mode="process")
        f1, f2, f3 = (_box(base, f"pframe:{p}") for p in ("침지", "포장", "출하"))
        self.assertLess(vert(base)[0]["pts"][0][0], f1["x"])                         # 기본: 왼쪽 여백으로 내려간다
        geo = layout_hw(prj, self._col(process_row_link="gap"), mode="process")
        t = vert(geo)[0]["pts"]
        self.assertTrue(f1["x"] + f1["w"] < t[0][0] < f2["x"])                       # 윗줄 두 틀 사이로 내려온다
        gy = t[1][1]
        self.assertTrue(max(f1["y"] + f1["h"], f2["y"] + f2["h"]) < gy < _box(geo, "pframe:출하/head")["y"])   # 줄 사이 틈에서 멈춘다
        c3 = _box(geo, "group:g3/collector")
        self.assertTrue(any(ln["pts"][0] == (c3["x"] + c3["w"] / 2, gy) and ln["pts"][-1][1] == c3["y"] for ln in geo["lines"]))   # 거기서 아랫줄 집계 장치로
        moved = layout_hw(prj, self._col(process_row_link="gap"), offsets={"wire:trunk": {"dx": 10, "dy": 0}}, mode="process")
        self.assertEqual(vert(moved)[0]["pts"][0][0], t[0][0] + 10)                  # 세로선은 끌어 옮길 수 있다
        self.assertEqual(f3["x"], _box(geo, "pframe:출하")["x"])                       # 틀 자리는 그대로

    def test_trunk_handle_snaps_to_line_below(self):
        """다음 줄로 내려가는 세로선 손잡이를 좌우로 끌 때 아래로 이어지는 선(아랫줄 집계 장치로 내려가는 선)의 x 에 맞출 수 있다
        (2026-12-03 사용자 요청, PPT 처럼 끄는 동안 붙는다. 화면은 snap 값을 쓴다)."""
        prj = _project()
        prj.processes = prj.processes + ["출하"]
        g = geometry_for_screen(prj, self._col(process_row_link="gap"), False, "process", {"wire:trunk": {"dx": 18, "dy": 0}})
        tr = _box(g, "wire:trunk")
        c3 = _box(g, "group:g3/collector")
        self.assertAlmostEqual(tr["x"] + tr["w"] / 2, c3["x"] + c3["w"] / 2 + 18, places=1)   # 옮긴 세로선은 아래 선과 어긋나 있다
        self.assertIn(round(c3["x"] + c3["w"] / 2, 1), tr["snap"])                          # 그 아래 선의 x 에 맞출 수 있다
        self.assertNotIn(round(tr["x"] + tr["w"] / 2, 1), tr["snap"])                        # 제 자리는 빼고

    def test_process_flow_arrows(self):
        """공정 순서 선(2026-12-02 사용자 요청, 담꽃 V3.1 2.1): 공정 목록 순서대로 이웃한 공정을 회색 화살표로 잇는다. 같은 줄은 띠 사이,
        줄이 바뀌면 앞 공정 틀 아래에서 내려와 다음 공정 띠 위로 들어간다. 그룹별 그림과 끈 때는 긋지 않는다"""
        from hw_diagram import FLOW
        prj = _project()
        prj.processes = prj.processes + ["출하"]
        arrows = lambda g: [ln for ln in g["lines"] if ln.get("arrow")]   # noqa: E731
        self.assertEqual(arrows(layout_hw(prj, self._col(), mode="process")), [])
        self.assertEqual(normalize({**self._col(), "process_flow": "예"}).get("process_flow"), None)
        col = self._col(process_flow=True)
        geo = layout_hw(prj, col, mode="process")
        h1, h2, h3, f2 = (_box(geo, k) for k in ("pframe:침지/head", "pframe:포장/head", "pframe:출하/head", "pframe:포장"))
        a1, a2 = arrows(geo)
        self.assertEqual((a1["color"], a1["arrow"], a1["dash"]), (FLOW, "end", False))
        self.assertTrue(a1["pts"][0][0] >= h1["x"] + h1["w"] and a1["pts"][-1][0] <= h2["x"])                # 침지 → 포장: 띠 사이
        self.assertEqual(a2["pts"][0], (f2["x"] + f2["w"] / 2, f2["y"] + f2["h"]))                            # 포장 → 출하: 틀 아래에서
        self.assertTrue(h3["x"] < a2["pts"][-1][0] < h3["x"] + h3["w"] and a2["pts"][-1][1] < h3["y"])       # 다음 띠 위로
        self.assertEqual(arrows(layout_hw(prj, col, mode="group")), [])
        im = draw_hw(prj, col, geo)
        y = int(a1["pts"][0][1])
        self.assertTrue(any(im.getpixel((x, y))[:3] == (0x8C, 0x8C, 0x8C) for x in range(int(a1["pts"][0][0]), int(a1["pts"][-1][0]))))


class TestInnerLinks(unittest.TestCase):
    """공정 안 요소 잇기(2026-12-02 사용자 결정, docs/hw_inner_links.md): 요소의 뜻으로 가리키는 열쇠(inner_links), 가는 점선, 화살촉은 고르면,
    이미지에 닿음, 끝이 없어진 선은 버림, 그림(fig)마다 따로"""

    def _col(self, **kw):
        return normalize({"upper": ["MES"], "office": ["mon"], "office_at": {"mon": {"space": "침지"}}, "columns": "process", **kw, "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "location": "원재료 냉장실", "targets": ["침지기"],
             "data": ["가동"], "plc": True}]})                                   # location: 옛 자료의 값(2026-12-04 부터 버린다)

    def test_keys_ops_and_cleanup(self):
        from collection import CollectionError, apply_edit, inner_key_ok
        prj = _project()
        col = self._col()
        for k, ok in (("group:g1/plc", True), ("group:g1/target:침지기", True), ("group:g1/target:없음", False), ("office:mon", True),
                      ("loc:침지|원재료 냉장실", False),                       # 설치 장소 상자는 없앴다(2026-12-04 사용자 요청)
                      ("group:g9/collector", False), ("아무거나", False)):
            self.assertEqual(inner_key_ok(k, col), ok, k)
        col = apply_edit(col, prj, {"op": "add_inner_link", "fig": "process", "from": "group:g1/plc", "to": "office:mon"})
        self.assertEqual(col["inner_links"], [{"fig": "process", "from": "group:g1/plc", "to": "office:mon"}])
        for bad in ({"from": "group:g1/plc", "to": "group:g1/plc"}, {"from": "office:mon", "to": "group:g1/plc"}, {"from": "group:g1/plc", "to": "x"},
                    {"from": "group:g1/plc", "to": "loc:침지|원재료 냉장실"}):
            with self.assertRaises(CollectionError):
                apply_edit(col, prj, {"op": "add_inner_link", "fig": "process", **bad})   # 자기 자신, 이미 이음(방향 무관), 모르는 요소, 없앤 장소 상자
        col = apply_edit(col, prj, {"op": "set_inner_link", "index": 0, "arrow": True, "flip": True})
        self.assertEqual(col["inner_links"][0], {"fig": "process", "from": "office:mon", "to": "group:g1/plc", "arrow": True})
        self.assertNotIn("inner_links", apply_edit(col, prj, {"op": "remove_inner_link", "index": 0}))
        gone = normalize({**col, "groups": [{**col["groups"][0], "plc": False}]})           # PLC 를 빼면 그 선도 없어진다
        self.assertNotIn("inner_links", gone)

    def test_old_links_and_groups_to_location_box_are_dropped(self):
        """옛 자료의 지시선·그룹이 설치 장소 상자(loc:<공정>|<장소>)를 가리키면 조용히 버린다(2026-12-04 사용자 요청: 설치 위치를 없앴다).
        다른 지시선과, 장소 상자를 뺀 뒤에도 둘 이상 남는 그룹은 그대로 둔다."""
        col = self._col(inner_links=[{"fig": "process", "from": "group:g1/plc", "to": "loc:침지|원재료 냉장실", "arrow": True},
                                     {"fig": "process", "from": "group:g1/target:침지기", "to": "office:mon"}],
                        obj_groups=[{"fig": "process", "keys": ["loc:침지|원재료 냉장실", "group:g1/plc"]},
                                    {"fig": "process", "keys": ["loc:침지|원재료 냉장실", "group:g1/collector", "office:mon"]}])
        self.assertEqual(col["inner_links"], [{"fig": "process", "from": "group:g1/target:침지기", "to": "office:mon"}])
        self.assertEqual(col["obj_groups"], [{"fig": "process", "keys": ["group:g1/collector", "office:mon"]}])
        geo = layout_hw(_project(), col, mode="process")
        self.assertEqual([ln["ilink"] for ln in geo["lines"] if ln.get("ilink") is not None], [0])

    def test_drawn_with_keys_and_figure_scope(self):
        from hw_diagram import INK, LINK_W
        prj = _project()
        col = self._col(inner_links=[{"fig": "process", "from": "group:g1/plc", "to": "group:g1/collector", "arrow": True},
                                     {"fig": "process", "from": "group:g1/target:침지기", "to": "office:mon"}])
        geo = layout_hw(prj, col, mode="process")
        ls = [ln for ln in geo["lines"] if ln.get("ilink") is not None]
        self.assertEqual([ln["ilink"] for ln in ls], [0, 1])
        plc, top = _box(geo, "group:g1/plc"), _box(geo, "group:g1/collector")
        self.assertEqual((top["key"], plc["key"]), ("group:g1/collector", "group:g1/plc"))
        self.assertEqual((ls[0]["color"], ls[0]["w"], ls[0]["dash"], ls[0]["arrow"]), (INK, LINK_W, True, "end"))
        pp = plc["parts"]["pic"]
        self.assertEqual(ls[0]["pts"][0], ((pp[0] + pp[2]) / 2, pp[1]))                     # PLC 이미지 위에서 위의 집계 장치로
        self.assertIsNone(ls[1]["arrow"])                                                   # 화살촉은 고른 선만
        mon = _box(geo, "office:0")
        pic = mon["parts"]["pic"]
        self.assertEqual(ls[1]["pts"][-1], ((pic[0] + pic[2]) / 2, pic[1]))                 # 이미지가 있는 상자는 이미지에 닿는다
        self.assertEqual([ln for ln in layout_hw(prj, col, mode="group")["lines"] if ln.get("ilink") is not None], [])   # 그림마다 따로
        scr = geometry_for_screen(prj, col, mode="process", offsets={})
        self.assertEqual(sorted(b["id"] for b in scr["boxes"] if b["kind"] == "ilink"), ["ilink:0", "ilink:1"])
        self.assertEqual(next(b for b in scr["boxes"] if b["id"] == "group:g1/plc")["key"], "group:g1/plc")


class TestFrameEdits1130(unittest.TestCase):
    """2026-11-30 사용자 요청 묶음: 틀의 둥근 모서리, 연결 기기 선이 붙는 쪽, 틀 안에 넣으면 틀이 늘어남, 구성 탭과 위치 탭의 자리, 라인 한 틀."""

    def _col(self, **extra):
        return normalize({"upper": ["MES", "Edge PC"], "office": ["mon", "PC - 생산량"], "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "targets": ["feeder"], "plc": True, "data": ["가동 시간"]},
            {"id": "g2", "collector": "col", "kind": "new", "targets": ["침지기"], "plc": True, "data": ["수온"]},
            {"id": "g3", "collector": "col", "kind": "new", "targets": ["pop"], "plc": False, "data": ["생산량"]}], **extra})

    def test_rounded_corner_does_not_cut_boxes(self):
        """대상 설비 상자의 아래 모서리가 틀의 둥근 모서리 밖으로 삐져나왔다(반지름 80, 안쪽 여백 14·24): 반지름을 줄인다."""
        geo = layout_hw(_project(), self._col(), mode="group")
        for fb in [b for b in geo["boxes"] if b["kind"] == "frame"]:
            r = fb["r"]
            self.assertLess(r, 80)
            inner = [b for b in geo["boxes"] if b.get("frame") == fb["id"]] + [w for w in geo["wraps"]
                                                                               if fb["x"] <= w["x"] + w["w"] / 2 <= fb["x"] + fb["w"]]
            for b in inner:
                for px, py in ((b["x"] - fb["x"], b["y"] - fb["y"]), (fb["x"] + fb["w"] - b["x"] - b["w"], fb["y"] + fb["h"] - b["y"] - b["h"])):
                    if px < r and py < r:                  # 둥근 모서리 자리의 꼭짓점은 원호 안이다
                        self.assertLessEqual((r - px) ** 2 + (r - py) ** 2, r * r + 1e-6, (fb["id"], b.get("id")))

    def test_office_line_ends_at_chosen_side(self):
        """세로선 왼쪽으로 옮긴 연결 기기는 선이 기기를 뚫고 왼쪽 끝까지 갔다. 기본은 세로선 쪽 면, office_side 로 위·아래·왼쪽·오른쪽."""
        prj, offs = _project(), {"office:0": {"dx": -900, "dy": 500}}
        geo = layout_hw(prj, self._col(), offsets=offs, mode="group")
        m = _box(geo, "office:0")
        ends = [ln["pts"][-1] for ln in geo["lines"] if ln.get("dot") and m["y"] - 40 <= ln["pts"][-1][1] <= m["y"] + m["h"] + 40]
        self.assertIn((m["x"] + m["w"], m["y"] + m["h"] / 2), ends)               # 세로선을 향한 오른쪽 면 가운데
        self.assertNotIn((m["x"], m["y"] + m["h"] / 2), ends)
        want = {"top": (m["x"] + m["w"] / 2, m["y"]), "bottom": (m["x"] + m["w"] / 2, m["y"] + m["h"]),
                "left": (m["x"], m["y"] + m["h"] / 2), "right": (m["x"] + m["w"], m["y"] + m["h"] / 2)}
        for side, pt in want.items():
            g = layout_hw(prj, self._col(office_side={"mon": side}), offsets=offs, mode="group")
            line = next(ln for ln in g["lines"] if ln.get("dot") and ln["pts"][-1] == pt)
            xs = [p[0] for p in line["pts"]]
            self.assertFalse(any(m["x"] < x < m["x"] + m["w"] and m["y"] < y < m["y"] + m["h"] for x, y in line["pts"][:-1]), (side, xs))

    def test_office_side_normalize_and_edit(self):
        from collection import apply_edit
        col = self._col(office_side={"mon": "left", "없는 기기": "top", "PC - 생산량": "가운데"})
        self.assertEqual(col["office_side"], {"mon": "left"})
        col = apply_edit(col, _project(), {"op": "set_office_side", "index": 1, "side": "bottom"})
        self.assertEqual(col["office_side"], {"mon": "left", "PC - 생산량": "bottom"})
        col = apply_edit(col, _project(), {"op": "remove_office", "index": 0})
        self.assertEqual(col["office_side"], {"PC - 생산량": "bottom"})                  # 뺀 기기의 값은 뗀다
        col = apply_edit(col, _project(), {"op": "set_office_side", "index": 0, "side": ""})
        self.assertNotIn("office_side", col)

    def test_group_frame_grows_with_box_moved_below_and_shrinks_back(self):
        """그룹 틀 안 상자를 틀 아래 너머로 옮기면 틀이 그만큼 늘고, 되돌리면 처음 높이로(전에는 공정 틀만 늘었다)."""
        prj, col = _project(), self._col()
        base = _box(layout_hw(prj, col, mode="group"), "frame:g1")
        t = _box(layout_hw(prj, col, mode="group"), "group:g1/target:0")
        geo = layout_hw(prj, col, offsets={"group:g1/target:0": {"dx": 0, "dy": 300}}, mode="group")
        fr = _box(geo, "frame:g1")
        self.assertAlmostEqual(fr["y"] + fr["h"], t["y"] + t["h"] + 300 + 24, delta=1)
        geo = layout_hw(prj, col, offsets={"group:g1/target:0": {"dx": 0, "dy": -10}}, mode="group")
        self.assertAlmostEqual(_box(geo, "frame:g1")["h"], base["h"], delta=1)          # 처음 높이보다 줄지는 않는다

    def test_slot_layout_uses_position_tab_places(self):
        """위치 탭에서 틀 순서를 바꿔 놓으면 구성 탭(빈 자리 있는 그림)에서 틀이 겹쳤다: 위치 탭과 같은 자리에 둔다."""
        prj, col = _project(), self._col(office=["mon"])
        a, b = _box(layout_hw(prj, col, mode="group"), "frame:g1"), _box(layout_hw(prj, col, mode="group"), "frame:g2")
        offs = {"frame:g1": {"dx": b["x"] - a["x"], "dy": 0}, "frame:g2": {"dx": a["x"] - b["x"], "dy": 0}}
        real = layout_hw(prj, col, offsets=offs, mode="group")
        slot = layout_hw(prj, col, offsets=offs, slots=True, mode="group")
        frames = [x for x in slot["boxes"] if x["kind"] == "frame"]
        for f in frames:
            r = _box(real, f["id"])
            self.assertEqual((round(f["x"]), round(f["y"])), (round(r["x"]), round(r["y"])))
        for f in frames:
            for o in frames + [x for x in slot["boxes"] if x["id"] == "slot:newcol"]:
                if o is not f:
                    self.assertFalse(f["x"] < o["x"] + o["w"] and o["x"] < f["x"] + f["w"] and f["y"] < o["y"] + o["h"]
                                     and o["y"] < f["y"] + f["h"], (f["id"], o["id"]))

    def test_line_box_puts_groups_in_one_frame(self):
        """라인 묶음의 '한 틀에 묶기'(Figma 담꽃 V3.1 2.1): 그룹들을 감싸는 틀 하나, 그룹 틀은 그리지 않는 안쪽 틀. 띠를 끄면 이름 띠가 없다."""
        prj = _project()
        col = self._col(lines=[{"name": "라인A", "groups": ["g1", "g2"], "box": True, "band": False}])
        self.assertEqual(col["lines"][0], {"name": "라인A", "groups": ["g1", "g2"], "box": True, "band": False})
        geo = layout_hw(prj, col, mode="group")
        lf, f1, f2, f3 = (_box(geo, k) for k in ("lframe:라인A", "frame:g1", "frame:g2", "frame:g3"))
        self.assertTrue(f1["inner"] and f2["inner"] and not f3.get("inner"))
        self.assertEqual((f1["frame"], f2["frame"]), ("lframe:라인A", "lframe:라인A"))
        self.assertEqual((lf["x"], lf["x"] + lf["w"]), (f1["x"], f2["x"] + f2["w"]))
        self.assertFalse(any(b["kind"] == "line" for b in geo["boxes"]))
        # 라인 틀을 옮기면 안쪽 그룹 틀과 그 안 상자가 함께, 그룹 틀만 옮기면 라인 틀이 그만큼 넓어진다
        c0 = _box(geo, "group:g1/collector")
        g = layout_hw(prj, col, offsets={"lframe:라인A": {"dx": 40, "dy": 30}}, mode="group")
        self.assertEqual((_box(g, "group:g1/collector")["x"], _box(g, "group:g1/collector")["y"]), (c0["x"] + 40, c0["y"] + 30))
        g = layout_hw(prj, col, offsets={"frame:g2": {"dx": 100, "dy": 0}}, mode="group")
        self.assertAlmostEqual(_box(g, "lframe:라인A")["w"], lf["w"] + 100, delta=1)
        # 그림: 그룹 틀(안쪽)은 그리지 않는다. PPT 에도 안쪽 틀은 없고 라인 틀은 있다
        with_band = layout_hw(prj, self._col(lines=[{"name": "라인A", "groups": ["g1", "g2"], "box": True}]), mode="group")
        self.assertTrue(any(b["id"] == "line:라인A" for b in with_band["boxes"]))
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        deck = Deck()
        add_hw_slide(deck, prj, col)
        self.assertEqual(repr(deck.slides[-1].shapes).count("round2DiagRect"), 2)    # 라인 틀과 그룹 3 틀만(안쪽 틀 2개는 없다)

    def test_place_setting_decides_frame_not_drop(self):
        """배치할 자리(틀 안·틀 아래)가 틀을 정한다(2026-12-01 사용자 지시: '틀 안'이면 기기를 멀리 둬도 틀이 그만큼 커지고, '틀 아래'면
        가까워도 틀이 넓어지지 않는다). 끌어 놓아도 배치할 자리는 바뀌지 않는다(전에는 틀 아래 테두리에 걸쳐 놓으면 '틀 안'으로 바꿨다)."""
        from collection import apply_edit
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            col = self._col(office=["mon"], office_at={"mon": {"host": "g1", "place": "below"}})
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            geo = lambda: {b["id"]: b for b in app.hw_geometry(False, "group")["boxes"]}   # noqa: E731
            g = geo()
            m, fr = g["office:0"], g["frame:g1"]
            # '틀 아래': 틀 아래 테두리에 걸쳐 놓아도 그대로이고 틀은 넓어지지 않는다
            dy = fr["y"] + fr["h"] - 50 - m["y"]
            r = app.hw_drop({"id": "office:0", "dx": 0, "dy": dy, "figure": "group"})
            self.assertEqual(r, {"ok": True, "changed": False})
            g1 = {b["id"]: b for b in layout_hw(_project(), app.collection(), offsets={"office:0": {"dx": 0, "dy": dy}}, mode="group")["boxes"]}
            self.assertEqual((g1["frame:g1"]["y"], g1["frame:g1"]["h"]), (fr["y"], fr["h"]))
            # '틀 안': 멀리 아래·오른쪽에 두어도 틀이 감싼다. 끌어 놓아도 배치할 자리는 '틀 안' 그대로
            inside = apply_edit(app.collection(), _project(), {"op": "set_office_place", "index": 0, "place": "in"})
            (pdir / "collection.json").write_text(json.dumps(inside, ensure_ascii=False), encoding="utf-8")
            m0 = geo()["office:0"]
            far = {"dx": 700, "dy": 900}
            self.assertEqual(app.hw_drop({"id": "office:0", "figure": "group", **far}), {"ok": True, "changed": False})
            g2 = {b["id"]: b for b in layout_hw(_project(), app.collection(), offsets={"office:0": far}, mode="group")["boxes"]}
            f2, d2 = g2["frame:g1"], g2["office:0"]
            self.assertAlmostEqual(d2["y"], m0["y"] + 900, delta=1)
            self.assertGreaterEqual(f2["y"] + f2["h"], d2["y"] + d2["h"])
            self.assertGreaterEqual(f2["x"] + f2["w"], d2["x"] + d2["w"])
            self.assertNotIn("place", app.collection()["office_at"]["mon"])

    def test_straight_snap_makes_leader_straight(self):
        """누른 채 멈추면 지시선대로 맞추되 꺾인 선 없이 곧게(2026-11-30 사용자 요청): 꺾인 선은 상자 쪽 마디를 다른 끝에, 두 점 선은
        다른 끝에서 꺾여 이어지는 선의 다음 점(TCP-IP 세로선)에 맞춘다."""
        from hw_diagram import NET, straight_snap
        prj = _project()
        col = self._col()
        geo = layout_hw(prj, col, offsets={"upper:1": {"dx": 12, "dy": 0}}, mode="group")
        self.assertEqual(straight_snap(geo, ["upper:1"], 50)["x"]["d"], -12)             # 상위 시스템 사이 Z 선
        self.assertIsNone(straight_snap(geo, ["upper:1"], 5)["x"])                         # 허용 거리 밖
        col = self._col(office=["mon", "PC - 생산량"], office_at={"mon": {"host": "g1", "place": "below"}})
        base = layout_hw(prj, col, mode="group")
        m = _box(base, "office:0")
        bus = next(ln for ln in base["lines"] if ln["color"] == NET and len(ln["pts"]) == 2 and ln["pts"][0][0] == ln["pts"][1][0]
                   and abs(ln["pts"][0][1] - ln["pts"][1][1]) > 300)["pts"][0][0]          # 오른쪽 TCP-IP 세로선
        off = {"office:0": {"dx": bus + 20 - (m["x"] + m["w"] / 2), "dy": 0}}
        geo = layout_hw(prj, col, offsets=off, mode="group")
        s = straight_snap(geo, ["office:0"], 50)
        self.assertAlmostEqual(s["x"]["d"], -20, delta=0.2)
        self.assertEqual(s["x"]["at"], round(bus, 1))
        off["office:0"]["dx"] += s["x"]["d"]                                                # 맞춘 뒤에는 더 맞출 것이 없다
        self.assertIsNone(straight_snap(layout_hw(prj, col, offsets=off, mode="group"), ["office:0"], 50)["x"])

    def test_device_line_segments_move_and_line_below_attaches_to_bottom(self):
        """기기 쪽 꺾인 마디도 옮긴다(2026-11-30 사용자 요청: 줄의 TCP-IP 선은 옮겨지는데 태블릿 쪽 마디는 옮길 수 없었다). 줄의 TCP-IP 선을
        기기 아래로 옮기면 선이 기기 아래 가운데에 닿는다(전에는 위 가운데로 가며 기기를 뚫었다)."""
        prj = _project()
        col = self._col(office=["mon", "PC - 생산량"], office_at={"mon": {"host": "g1", "place": "below"}}, office_side={"mon": "bottom"})
        geo = layout_hw(prj, col, mode="group")
        hs = {h["id"]: h for h in geo["handles"]}
        self.assertEqual((hs["wire:office:0:v"]["axis"], hs["wire:office:0:h"]["axis"]), ("x", "y"))
        line = lambda g: next(ln["pts"] for ln in g["lines"] if ln.get("dot") and len(ln["pts"]) == 4)   # noqa: E731
        p0, b0 = line(geo), _box(geo, "office:0")
        g2 = layout_hw(prj, col, offsets={"wire:office:0:v": {"dx": -40, "dy": 0}, "wire:office:0:h": {"dx": 0, "dy": 25}}, mode="group")
        p1, b1 = line(g2), _box(g2, "office:0")                                          # 그림이 왼쪽으로 넓어지면 전체가 밀리므로 기기 기준으로 잰다
        self.assertEqual((p1[0][0] - b1["x"], p1[1][0] - b1["x"]), (p0[0][0] - b0["x"] - 40, p0[1][0] - b0["x"] - 40))   # 세로 마디가 왼쪽으로
        self.assertEqual((p1[1][1] - b1["y"], p1[2][1] - b1["y"]), (p0[1][1] - b0["y"] + 25, p0[2][1] - b0["y"] + 25))   # 가로 마디가 아래로
        self.assertIn("wire:office:0:v", {h["id"] for h in geometry_for_screen(prj, col, False, "group",
                                                                               {"wire:office:0:v": {"dx": -40, "dy": 0}})["boxes"]})
        # 줄의 TCP-IP 선을 기기 아래로(위 가운데 대신 아래 가운데에 닿는다)
        col = self._col(office=["mon", "PC - 생산량"], office_at={"mon": {"host": "g1", "place": "below"}})
        m = _box(layout_hw(prj, col, mode="group"), "office:0")
        g3 = layout_hw(prj, col, offsets={"wire:tcp:0": {"dx": 0, "dy": m["h"] + 120}}, mode="group")
        m3 = _box(g3, "office:0")
        from hw_diagram import NET
        drop = next(ln["pts"] for ln in g3["lines"] if ln.get("dot") and ln["color"] == NET and ln["pts"][-1][0] == m3["x"] + m3["w"] / 2)
        self.assertEqual(drop[-1][1], m3["y"] + m3["h"])
        self.assertFalse(any(m3["y"] < y < m3["y"] + m3["h"] for _, y in drop))

    def test_zone_size_and_merge(self):
        """구성 탭 = 구역 편집(2026-11-30 사용자 결정): 틀 크기("size:<틀>" 위치 조정, 안에 든 것보다 작아지지 않음), 한 틀로 묶기·풀기."""
        from collection import CollectionError, apply_edit
        prj, col = _project(), self._col()
        f0 = _box(layout_hw(prj, col, mode="group"), "frame:g1")
        g = layout_hw(prj, col, offsets={"size:frame:g1": {"dx": 120, "dy": 80}}, mode="group")
        f1 = _box(g, "frame:g1")
        self.assertEqual((f1["w"], f1["h"]), (f0["w"] + 120, f0["h"] + 80))
        self.assertNotIn("size:frame:g1", g["unused"])
        f2 = _box(layout_hw(prj, col, offsets={"size:frame:g1": {"dx": -500, "dy": -900}}, mode="group"), "frame:g1")
        self.assertTrue(f0["w"] - 30 <= f2["w"] <= f0["w"] and f2["h"] >= f0["h"] - 30)                 # 안에 든 것보다 작아지지 않는다
        scr = geometry_for_screen(prj, col, False, "group", {"size:frame:g1": {"dx": 120, "dy": 80}})
        self.assertEqual(next(b for b in scr["boxes"] if b["id"] == "frame:g1")["size"], {"dx": 120, "dy": 80})
        # 한 틀로 묶기: 새 묶음(이름 띠 없음), 둘 미만이면 오류, 같은 라인이면 그 라인을 한 틀로, 풀기
        m = apply_edit(col, prj, {"op": "merge_groups", "ids": ["g3", "g1"]})
        self.assertEqual(m["lines"], [{"name": "묶음 1", "groups": ["g1", "g3"], "box": True, "band": False}])
        self.assertEqual(_box(layout_hw(prj, m, mode="group"), "frame:g1")["frame"], "lframe:묶음 1")
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "merge_groups", "ids": ["g1"]})
        self.assertEqual(apply_edit(m, prj, {"op": "unmerge_line", "name": "묶음 1"})["lines"], [])
        named = self._col(lines=[{"name": "두부라인", "groups": ["g1", "g2"]}])
        m2 = apply_edit(named, prj, {"op": "merge_groups", "ids": ["g1", "g2"]})
        self.assertEqual(m2["lines"], [{"name": "두부라인", "groups": ["g1", "g2"], "box": True}])
        self.assertEqual(apply_edit(m2, prj, {"op": "unmerge_line", "name": "두부라인"})["lines"], [{"name": "두부라인", "groups": ["g1", "g2"]}])
        # 라인 틀 크기: 안쪽 틀을 감싼 뒤 늘어난다
        lf = _box(layout_hw(prj, m, mode="group"), "lframe:묶음 1")
        lf2 = _box(layout_hw(prj, m, offsets={"size:lframe:묶음 1": {"dx": 0, "dy": 200}}, mode="group"), "lframe:묶음 1")
        self.assertEqual(lf2["h"], lf["h"] + 200)

    def test_zone_size_is_saved_by_server(self):
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(self._col(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            r = app.save_hw_layout({"boxes": {"size:frame:g2": {"dx": 60, "dy": 40}, "size:없는틀": {"dx": 5, "dy": 5}}, "figure": "group"})
            self.assertTrue(r["ok"])
            self.assertEqual(load_offsets(pdir, "group"), {"size:frame:g2": {"dx": 60, "dy": 40}})
            self.assertEqual(next(b for b in r["boxes"] if b["id"] == "frame:g2")["size"], {"dx": 60, "dy": 40})

    def test_zones_data_and_layout(self):
        """구역(2026-11-30 사용자 결정: 구성 탭에서 구역을 만들고 요소를 더한다, Figma 담꽃 V3.1 2.1 의 작업자·태블릿 PC·데이터 목록 칸)."""
        from collection import CollectionError, apply_edit, remove_refs, restore_refs
        from hw_diagram import NET
        prj = _project()
        raw = self._col(zones=[{"id": "z1", "host": "lframe:A", "items": [{"t": "text", "lines": "작업자"}, {"t": "eq", "ref": "pop"},
                                                                            {"t": "list", "lines": ["콩 종류", "작업일자"]}, {"t": "모름"}]},
                                {"id": "z1", "items": []}, {"id": "bad"}, {"id": "z2", "host": "엉뚱함", "items": [{"t": "text", "lines": []}]}])
        self.assertEqual(raw["zones"], [{"id": "z1", "host": "lframe:A", "items": [{"t": "text", "lines": ["작업자"]}, {"t": "eq", "ref": "pop"},
                                                                                {"t": "list", "lines": ["콩 종류", "작업일자"]}]},
                                        {"id": "z2", "items": []}])
        # 고치기
        col = self._col(office=["mon"], lines=[{"name": "A", "groups": ["g1", "g2"], "box": True, "band": False}])
        col = apply_edit(col, prj, {"op": "add_zone", "host": "lframe:A"})
        for it in ({"t": "text", "lines": ["작업자"]}, {"t": "eq", "ref": "pop"}, {"t": "list", "lines": ["콩 종류", "작업일자"]}):
            col = apply_edit(col, prj, {"op": "add_zone_item", "id": "z1", **it})
        self.assertEqual([i["t"] for i in col["zones"][0]["items"]], ["text", "eq", "list"])
        self.assertEqual([i["t"] for i in apply_edit(col, prj, {"op": "move_zone_item", "id": "z1", "index": 2, "to": 0})["zones"][0]["items"]],
                         ["list", "text", "eq"])
        self.assertEqual(apply_edit(col, prj, {"op": "set_zone_item", "id": "z1", "index": 0, "lines": ["작업자", "관리자"]})["zones"][0]["items"][0]["lines"],
                         ["작업자", "관리자"])
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_zone_item", "id": "z1", "index": 1, "lines": ["x"]})     # 기기는 글자가 없다
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "add_zone", "host": "틀 아님"})
        self.assertNotIn("zones", apply_edit(col, prj, {"op": "remove_zone", "id": "z1"}))
        # 그림: 라인 틀 안 그룹 아래, 요소는 가로로, 기기는 오른쪽 TCP-IP 세로선에서 구역 위 선으로 잇는다
        geo = layout_hw(prj, col, mode="group")
        lf, z = _box(geo, "lframe:A"), _box(geo, "zone:z1")
        tg = max(b["y"] + b["h"] for b in geo["boxes"] if b["kind"] == "target" and b.get("group") in ("g1", "g2"))
        self.assertEqual(z["frame"], "lframe:A")
        self.assertTrue(lf["x"] < z["x"] and z["x"] + z["w"] < lf["x"] + lf["w"] and tg + 30 < z["y"] and z["y"] + z["h"] < lf["y"] + lf["h"])
        items = [_box(geo, f"zone:z1/item:{k}") for k in range(3)]
        self.assertEqual([i["kind"] for i in items], ["ztext", "zdev", "zlist"])
        self.assertTrue(items[0]["x"] + items[0]["w"] < items[1]["x"] < items[1]["x"] + items[1]["w"] < items[2]["x"])
        dev = items[1]
        self.assertTrue(any(ln.get("dot") and ln["color"] == NET and ln["pts"][-1] == (dev["x"] + dev["w"] / 2, dev["y"]) for ln in geo["lines"]))
        self.assertTrue(any(h["id"] == "wire:zone:z1" for h in geo["handles"]))
        # 옮기기: 라인 틀을 옮기면 구역과 요소가 함께(세 겹), 구역만 옮겨도 요소가 함께
        g2 = layout_hw(prj, col, offsets={"lframe:A": {"dx": 30, "dy": 40}, "zone:z1": {"dx": 5, "dy": 0}}, mode="group")
        self.assertEqual((_box(g2, "zone:z1/item:0")["x"], _box(g2, "zone:z1/item:0")["y"]), (items[0]["x"] + 35, items[0]["y"] + 40))
        # 그룹 틀에 넣으면 그 틀(과 줄의 틀)이 늘어나 감싸고, 넣을 틀이 없으면 그림 아래
        c2 = apply_edit(col, prj, {"op": "set_zone_host", "id": "z1", "host": "frame:g3"})
        g3 = layout_hw(prj, c2, mode="group")
        f3, z3 = _box(g3, "frame:g3"), _box(g3, "zone:z1")
        self.assertTrue(f3["y"] < z3["y"] and z3["y"] + z3["h"] + 20 <= f3["y"] + f3["h"])
        c3 = apply_edit(col, prj, {"op": "set_zone_host", "id": "z1", "host": ""})
        for mode in ("group", "process"):
            g4 = layout_hw(prj, c3, mode=mode)
            z4 = _box(g4, "zone:z1")
            self.assertNotIn("frame", z4)
            self.assertGreater(z4["y"], max((b["y"] + b["h"] for b in g4["boxes"] if b["kind"] in ("frame", "target", "upper")), default=0))
        # 구역 크기, PPT, 설비 삭제·되살리기
        g5 = layout_hw(prj, col, offsets={"size:zone:z1": {"dx": 0, "dy": 60}}, mode="group")
        self.assertEqual(_box(g5, "zone:z1")["h"], z["h"] + 60)
        self.assertGreaterEqual(_box(g5, "lframe:A")["y"] + _box(g5, "lframe:A")["h"], _box(g5, "zone:z1")["y"] + _box(g5, "zone:z1")["h"] + 20)
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        deck = Deck()
        add_hw_slide(deck, prj, col)
        shapes = repr(deck.slides[-1].shapes)
        self.assertIn("구역", shapes)
        self.assertIn("데이터 목록", shapes)
        pruned, rec = remove_refs(col, "pop")
        self.assertEqual([i["t"] for i in pruned["zones"][0]["items"]], ["text", "list"])
        self.assertEqual([i.get("ref") for i in restore_refs(pruned, rec, "pop2")["zones"][0]["items"]], [None, "pop2", None])

    def test_merge_keeps_frames_in_place(self):
        """틀을 옮겨 둔 그림에서 한 틀로 묶으면 열 순서가 바뀌어 틀이 겹쳤다(2026-11-30 마우스 시험): 묶기·풀기 뒤에도 그룹 틀은 제자리에 남는다."""
        from layout_server import App
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(self._col(), ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            g = {b["id"]: b for b in app.hw_geometry(False, "group")["boxes"]}
            a, b = g["frame:g1"], g["frame:g2"]                       # 그룹 1·2 자리를 바꿔 둔다
            app.save_hw_layout({"boxes": {"frame:g1": {"dx": b["x"] - a["x"], "dy": 0}, "frame:g2": {"dx": a["x"] - b["x"], "dy": 0}}, "figure": "group"})
            before = {k: (round(v["x"]), round(v["y"])) for k, v in ((b_["id"], b_) for b_ in app.hw_geometry(False, "group")["boxes"]) if k.startswith("frame:")}
            self.assertTrue(app.edit_collection({"op": "merge_groups", "ids": ["g1", "g3"]})["ok"])
            after = {b_["id"]: b_ for b_ in app.hw_geometry(False, "group")["boxes"]}
            near = lambda got: all(abs(got[k]["x"] - before[k][0]) <= 1 and abs(got[k]["y"] - before[k][1]) <= 1 for k in before)   # noqa: E731
            self.assertTrue(near(after), {k: (after[k]["x"], after[k]["y"]) for k in before})    # 위치 조정은 정수라 1 안쪽
            lf = after["lframe:묶음 1"]                                 # 묶음 틀은 묶인 틀이 있던 자리를 감싼다
            self.assertAlmostEqual(lf["x"], min(after["frame:g1"]["x"], after["frame:g3"]["x"]), delta=0.5)
            self.assertAlmostEqual(lf["x"] + lf["w"], max(after["frame:g1"]["x"] + after["frame:g1"]["w"], after["frame:g3"]["x"] + after["frame:g3"]["w"]), delta=0.5)
            self.assertTrue(app.edit_collection({"op": "unmerge_line", "name": "묶음 1"})["ok"])
            again = {b_["id"]: b_ for b_ in app.hw_geometry(False, "group")["boxes"]}
            self.assertTrue(near(again), {k: (again[k]["x"], again[k]["y"]) for k in before})

    def test_zone_fits_moved_inner_frames(self):
        """묶음 틀 안의 그룹 틀을 옮겨 둔 그림에서 구역이 묶음 틀보다 좁았다(2026-11-30 점검): 구역은 옮긴 자리까지 넣은 묶음 틀 너비이고,
        안쪽 그룹 틀이 늘어나 내려오면 구역도 그 아래로 내려간다."""
        from collection import apply_edit
        prj = _project()
        col = self._col(office=["mon"], lines=[{"name": "A", "groups": ["g1", "g2", "g3"], "box": True, "band": False}])
        col = apply_edit(apply_edit(col, prj, {"op": "add_zone", "host": "lframe:A"}), prj, {"op": "add_zone_item", "id": "z1", "t": "text", "lines": ["작업자"]})
        g = layout_hw(prj, col, offsets={"frame:g3": {"dx": 300, "dy": 0}, "group:g1/target:0": {"dx": 0, "dy": 200}}, mode="group")
        lf, z, f1 = _box(g, "lframe:A"), _box(g, "zone:z1"), _box(g, "frame:g1")
        self.assertAlmostEqual(z["x"], lf["x"] + 14, delta=1)
        self.assertAlmostEqual(z["x"] + z["w"], lf["x"] + lf["w"] - 14, delta=1)
        self.assertGreaterEqual(z["y"], f1["y"] + f1["h"] + 40 - 1)
        self.assertGreaterEqual(lf["y"] + lf["h"], z["y"] + z["h"] + 20)
        t0 = _box(g, "zone:z1/item:0")
        self.assertTrue(z["y"] <= t0["y"] and t0["y"] + t0["h"] <= z["y"] + z["h"])                # 요소도 함께 내려간다

    def test_zone_only_in_its_figure(self):
        """그룹별 그림에서 만든 구역이 공정별 그림에도 아래에 나왔다(2026-11-30 점검): 구역은 만든 그림(fig)에만 그린다."""
        from collection import apply_edit
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "add_zone", "fig": "group"})
        self.assertEqual(col["zones"][0]["fig"], "group")
        self.assertTrue(any(b["kind"] == "zone" for b in layout_hw(prj, col, mode="group")["boxes"]))
        self.assertFalse(any(b["kind"] == "zone" for b in layout_hw(prj, col, mode="process")["boxes"]))
        self.assertEqual(normalize({**col, "zones": [{"id": "z1", "fig": "엉뚱함", "items": []}]})["zones"], [{"id": "z1", "items": []}])

    def _col4(self, **extra):
        col = self._col(**extra)
        return normalize({**col, "groups": col["groups"] + [{"id": "g4", "collector": "col", "kind": "new", "targets": ["pop"], "plc": False, "data": ["x"]}]})

    def test_review_keep_places_with_moved_box_and_shifted_figure(self):
        """2026-11-30 검토: 다른 묶음 틀을 옮겨 둔 채 묶으면 그 안 틀에 거리가 한 번 더 더해졌고, 틀 하나를 그림 왼쪽 밖으로 옮겨 둔 채 묶으면
        모든 틀이 상위 시스템에 비해 밀렸다."""
        from collection import apply_edit
        from hw_diagram import keep_frame_places
        prj = _project()
        old = self._col4(lines=[{"name": "A", "groups": ["g1", "g2"], "box": True, "band": False}])
        offs = {"lframe:A": {"dx": 0, "dy": 150}}
        new = apply_edit(old, prj, {"op": "merge_groups", "ids": ["g3", "g4"]})
        kept = keep_frame_places(prj, old, new, offs, dict(offs), "group")
        g0, g1 = layout_hw(prj, old, offsets=offs, mode="group"), layout_hw(prj, new, offsets=kept, mode="group")
        for fid in ("frame:g1", "frame:g2"):
            self.assertAlmostEqual(_box(g1, fid)["y"], _box(g0, fid)["y"], delta=1)
        # 틀 하나를 왼쪽 밖으로 옮겨 그림이 오른쪽으로 밀린 경우: 상위 시스템과의 상대 자리를 지킨다
        old2 = self._col4()
        offs2 = {"frame:g4": {"dx": -1800, "dy": 0}}                                       # 그림 왼쪽 밖(x < 0)으로: 그림 맞춤이 전체를 민다
        self.assertGreater(_box(layout_hw(prj, old2, offsets=offs2, mode="group"), "upper:0")["x"],
                           _box(layout_hw(prj, old2, mode="group"), "upper:0")["x"] + 100)
        new2 = apply_edit(old2, prj, {"op": "merge_groups", "ids": ["g1", "g2"]})
        kept2 = keep_frame_places(prj, old2, new2, offs2, dict(offs2), "group")
        a, b = layout_hw(prj, old2, offsets=offs2, mode="group"), layout_hw(prj, new2, offsets=kept2, mode="group")
        for fid in ("frame:g1", "frame:g2", "frame:g3", "frame:g4"):
            self.assertAlmostEqual(_box(b, fid)["x"] - _box(b, "upper:0")["x"], _box(a, fid)["x"] - _box(a, "upper:0")["x"], delta=1)

    def test_review_zone_offsets_follow_items_and_removed_zone(self):
        """2026-11-30 검토: 구역을 지우고 새로 만들면 옛 위치 조정이 같은 번호의 새 구역에 붙었고, 요소를 빼거나 옮기면 위치 조정이 다른 요소에 붙었다."""
        from collection import apply_edit
        from hw_diagram import carry_offsets
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "add_zone"})
        for it in ({"t": "text", "lines": ["작업자"]}, {"t": "list", "lines": ["콩 종류"]}):
            col = apply_edit(col, prj, {"op": "add_zone_item", "id": "z1", **it})
        offs = {"zone:z1": {"dx": 400, "dy": 0}, "size:zone:z1": {"dx": 300, "dy": 0}, "zone:z1/item:1": {"dx": 0, "dy": 30},
                "zone:z1/item:1#text": {"dx": 5, "dy": 0}}
        gone = apply_edit(col, prj, {"op": "remove_zone_item", "id": "z1", "index": 0})
        moved = carry_offsets(prj, col, gone, offs, "group")
        self.assertEqual(moved.get("zone:z1/item:0"), {"dx": 0, "dy": 30})                     # 목록이 0번이 되어 따라간다
        self.assertEqual(moved.get("zone:z1/item:0#text"), {"dx": 5, "dy": 0})
        self.assertNotIn("zone:z1/item:1", moved)
        swapped = apply_edit(col, prj, {"op": "move_zone_item", "id": "z1", "index": 1, "to": 0})
        self.assertEqual(carry_offsets(prj, col, swapped, offs, "group").get("zone:z1/item:0"), {"dx": 0, "dy": 30})
        removed = apply_edit(col, prj, {"op": "remove_zone", "id": "z1"})
        again = apply_edit(removed, prj, {"op": "add_zone"})
        left = carry_offsets(prj, col, removed, offs, "group")
        self.assertFalse([k for k in left if "zone:" in k])                                    # 뺀 구역의 위치 조정은 버린다
        self.assertEqual(again["zones"][0]["id"], "z1")

    def test_review_zone_wraps_items_in_narrow_frame(self):
        """2026-11-30 검토: 좁은 그룹 틀에 요소 셋을 넣으면 구역이 틀보다 넓어져 옆 틀과 겹쳤다. 틀 너비 안에서 여러 줄로 놓는다."""
        from collection import apply_edit
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "add_zone", "host": "frame:g1"})
        for it in ({"t": "text", "lines": ["작업자"]}, {"t": "eq", "ref": "pop"}, {"t": "list", "lines": ["콩 종류", "콩 크기"]}):
            col = apply_edit(col, prj, {"op": "add_zone_item", "id": "z1", **it})
        g = layout_hw(prj, col, mode="group")
        f1, f2, z = _box(g, "frame:g1"), _box(g, "frame:g2"), _box(g, "zone:z1")
        self.assertLessEqual(z["x"] + z["w"], f1["x"] + f1["w"])
        self.assertLess(z["x"] + z["w"], f2["x"])
        items = [_box(g, f"zone:z1/item:{k}") for k in range(3)]
        for it in items:
            self.assertTrue(z["x"] <= it["x"] and it["x"] + it["w"] <= z["x"] + z["w"] and z["y"] <= it["y"] and it["y"] + it["h"] <= z["y"] + z["h"])
        for i, a in enumerate(items):                                                          # 요소끼리 겹치지 않는다(여러 줄)
            for b in items[i + 1:]:
                self.assertFalse(a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"],
                                 (a["id"], b["id"]))
        self.assertGreaterEqual(f1["y"] + f1["h"], z["y"] + z["h"] + 20)

    def test_review_drop_and_unmerge_with_box(self):
        """2026-11-30 검토: 묶음 안 그룹의 기기를 보이는 묶음 틀 아래 테두리에 걸쳐 놓아도 바뀌지 않았고, 묶음을 풀면 그 틀의 구역이 그림 맨 아래로
        떨어졌으며, 구역이 없는 묶음 틀은 24 더 높아 틀 아래 기기가 다른 틀보다 멀었다."""
        from collection import apply_edit
        from layout_server import App
        prj = _project()
        col = self._col(office=["mon"], office_at={"mon": {"host": "g1", "place": "below"}},
                        lines=[{"name": "A", "groups": ["g1", "g2"], "box": True, "band": False}])
        g = layout_hw(prj, col, mode="group")
        lf, f1, m = _box(g, "lframe:A"), _box(g, "frame:g1"), _box(g, "office:0")
        self.assertAlmostEqual(lf["y"] + lf["h"], f1["y"] + f1["h"], delta=1)                  # 구역이 없으면 안쪽 틀 높이 그대로
        self.assertAlmostEqual(m["y"] - (lf["y"] + lf["h"]), 90, delta=2)                       # 틀 아래 기기 간격은 다른 틀과 같다
        # 묶음 틀에 구역을 넣어 묶음 틀 아래가 안쪽 틀 아래보다 낮을 때, 보이는 묶음 틀 아래 테두리에 걸쳐 놓는다
        zcol = apply_edit(apply_edit(col, prj, {"op": "add_zone", "host": "lframe:A"}), prj, {"op": "add_zone_item", "id": "z1", "t": "text", "lines": ["작업자"]})
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj.save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(zcol, ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            gg = {b["id"]: b for b in app.hw_geometry(False, "group")["boxes"]}
            m, lf = gg["office:0"], gg["lframe:A"]
            self.assertGreater(lf["y"] + lf["h"], gg["frame:g1"]["y"] + gg["frame:g1"]["h"] + 100)
            # 붙일 곳을 그대로 둘지는 보이는 묶음 틀 아래를 기준으로 잰다(2026-12-01 배치할 자리는 끌어 놓아도 바꾸지 않는다): 묶음 틀 아래 가까이는
            # 그대로(안쪽 틀 아래로 재면 BELOW_NEAR 밖이다), 더 멀면 붙일 곳을 뗀다
            from layout_server import BELOW_NEAR
            dy = lf["y"] + lf["h"] + 60 - m["y"]
            self.assertGreater(lf["y"] + lf["h"] + 60 - (gg["frame:g1"]["y"] + gg["frame:g1"]["h"]), BELOW_NEAR)
            r = app.hw_drop({"id": "office:0", "dx": 0, "dy": dy, "figure": "group"})
            self.assertEqual(r, {"ok": True, "changed": False})
            r = app.hw_drop({"id": "office:0", "dx": 0, "dy": dy + BELOW_NEAR + 100, "figure": "group"})
            self.assertTrue(r["ok"] and r["changed"], r)
            self.assertNotIn("office_at", app.collection())
        z = apply_edit(apply_edit(col, prj, {"op": "add_zone", "host": "lframe:A"}), prj, {"op": "unmerge_line", "name": "A"})
        self.assertEqual(z["zones"][0]["host"], "frame:g1")

    def test_review_zone_device_without_office_and_side_segment_gap(self):
        """2026-11-30 검토: 연결 기기가 없으면 구역의 기기에 TCP-IP 선이 없었고, 틀에 붙인 기기의 왼쪽 선 마디가 바로 옆 기기를 세로로 지나갔다."""
        from collection import apply_edit
        from hw_diagram import NET
        prj = _project()
        col = apply_edit(apply_edit(self._col(office=[]), prj, {"op": "add_zone", "host": "frame:g1"}), prj,
                         {"op": "add_zone_item", "id": "z1", "t": "eq", "ref": "pop"})
        g = layout_hw(prj, col, mode="group")
        d = _box(g, "zone:z1/item:0")
        self.assertTrue(any(ln.get("dot") and ln["color"] == NET and ln["pts"][-1] == (d["x"] + d["w"] / 2, d["y"]) for ln in g["lines"]))
        self.assertTrue(any(h["id"] == "wire:net" for h in g["handles"]))                     # 오른쪽 TCP-IP 세로선
        # 같은 설비 아래 나란한 기기(틈 8): 오른쪽 기기의 선을 왼쪽에 붙이면 세로 마디는 틈 안
        col2 = self._col(office=["mon"], office_at={"mon": {"host": "g1", "under": "feeder"}}, office_side={"mon": "left"})
        col2["groups"][0]["inputs"] = [{"ref": "pop", "under": "feeder", "data": []}]
        g2 = layout_hw(prj, normalize(col2), mode="group")
        left, m = _box(g2, "group:g1/input:0"), _box(g2, "office:0")
        pts = next(ln["pts"] for ln in g2["lines"] if ln.get("dot") and ln["pts"][-1] == (m["x"], ln["pts"][-1][1]) and len(ln["pts"]) == 3)
        self.assertTrue(left["x"] + left["w"] <= pts[0][0] <= m["x"], (left["x"] + left["w"], pts[0][0], m["x"]))

    def test_zone_device_that_is_also_office_drawn_once(self):
        """2026-12-01: 연결 기기(틀 아래에 붙인 태블릿 PC)를 구역에도 넣으면 구역과 틀 아래에 두 번 그려졌다. 구역에만 그리고,
        뒤의 연결 기기는 순번(office:i)이 그대로라 위치 조정이 이어진다. 다른 그림(공정별)의 구역은 영향이 없다."""
        from collection import apply_edit
        prj = _project()
        col = self._col(office=["pop", "mon"], office_at={"pop": {"host": "g1", "under": "feeder", "place": "below"}})
        col = apply_edit(apply_edit(col, prj, {"op": "add_zone", "host": "frame:g1", "fig": "group"}), prj,
                         {"op": "add_zone_item", "id": "z1", "t": "eq", "ref": "pop"})
        g = layout_hw(prj, col, mode="group")
        self.assertEqual([b["id"] for b in g["boxes"] if b.get("ref") == "pop" and b["kind"] in ("office", "input", "zdev")], ["zone:z1/item:0"])
        self.assertEqual(_box(g, "office:1")["ref"], "mon")
        p = layout_hw(prj, col, mode="process")
        self.assertIn("office:0", [b["id"] for b in p["boxes"]])

    def test_device_box_size(self):
        """2026-12-01 사용자 요청: 태블릿 PC 같은 설비 상자도 틀처럼 크기를 바꾼다(위치 조정 "size:<상자>"). 틀 안 기기를 늘이면 틀도
        그만큼 늘고, 너무 줄이면 가장 작은 크기에서 멈춘다. 서버 저장도 그 값을 남기고, 기기 순번이 바뀌면 따라간다."""
        from hw_diagram import BOX_SIZE_MIN, remap_offsets
        from layout_server import App
        prj = _project()
        col = self._col(office=["mon", "pop"], office_at={"pop": {"host": "g1"}})
        g0 = {b["id"]: b for b in layout_hw(prj, col, mode="group")["boxes"]}
        dev, fr = g0["office:1"], g0["frame:g1"]
        g1 = {b["id"]: b for b in layout_hw(prj, col, offsets={"size:office:1": {"dx": 120, "dy": 200}}, mode="group")["boxes"]}
        self.assertEqual((g1["office:1"]["w"], g1["office:1"]["h"]), (dev["w"] + 120, dev["h"] + 200))
        self.assertGreaterEqual(g1["frame:g1"]["y"] + g1["frame:g1"]["h"], g1["office:1"]["y"] + g1["office:1"]["h"])
        self.assertGreater(g1["frame:g1"]["h"], fr["h"])
        g2 = {b["id"]: b for b in layout_hw(prj, col, offsets={"size:office:1": {"dx": -5000, "dy": -5000}}, mode="group")["boxes"]}
        self.assertEqual((g2["office:1"]["w"], g2["office:1"]["h"]), BOX_SIZE_MIN)
        self.assertEqual(remap_offsets({"size:office:1": {"dx": 1, "dy": 2}}, {"office": ["mon", "pop"]}, {"office": ["pop"]}),
                         {"size:office:0": {"dx": 1, "dy": 2}})
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj.save(pdir / "project.json")
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            r = app.save_hw_layout({"boxes": {"size:office:1": {"dx": 60, "dy": 0}}, "figure": "group"})
            b = next(x for x in r["boxes"] if x["id"] == "office:1")
            self.assertEqual(b["size"], {"dx": 60, "dy": 0})
            self.assertAlmostEqual(b["w"], dev["w"] + 60, delta=0.1)

    def test_office_count_replaces_master_total(self):
        """2026-12-01 사용자 요청: 데이터 수집장치·청소기처럼 여러 대인 연결 기기에 기준정보 총 수량을 띄우지 말고 몇 대인지 적게 한다.
        적지 않으면 수량 표기가 없고, 적으면 그 대수(2 이상)를 붙인다. 1 이하·숫자가 아니면 지우고, 기기를 빼면 함께 지운다."""
        from collection import CollectionError, apply_edit
        from hw_diagram import qty_mark
        prj = _project()
        col = normalize({"upper": ["MES"], "office": ["mon", "pop"],          # pop 은 연결 기기로만 나온다(기준정보 총 2대)
                         "groups": [{"id": "g1", "collector": "col", "kind": "new", "targets": ["feeder"], "data": ["가동"]}]})
        g = layout_hw(prj, col, mode="group")
        self.assertEqual(qty_mark(prj, _box(g, "office:0"), g["boxes"]), "")
        self.assertEqual(qty_mark(prj, _box(g, "office:1"), g["boxes"]), "")          # pop 은 기준정보 총 2대(전에는 " 2"가 붙었다)
        col2 = apply_edit(col, prj, {"op": "set_office_count", "index": 0, "n": 3})
        self.assertEqual(col2["office_counts"], {"mon": 3})
        g2 = layout_hw(prj, col2, mode="group")
        self.assertIn("3", qty_mark(prj, _box(g2, "office:0"), g2["boxes"]))
        self.assertNotIn("office_counts", apply_edit(col2, prj, {"op": "set_office_count", "index": 0, "n": 1}))
        with self.assertRaises(CollectionError):
            apply_edit(col2, prj, {"op": "set_office_count", "index": 0, "n": "많이"})
        self.assertEqual(normalize({**col2, "office_counts": {"mon": "x", "pop": 1000, "없음": 4}}).get("office_counts"), None)
        self.assertNotIn("office_counts", normalize({**col2, "office": ["pop"]}))   # 기기를 빼면 그 수량도 지운다

    def test_office_box_outline(self):
        """2026-12-04 사용자 요청: 연결 기기(관제 모니터 등)도 이미지 바깥에 외곽선을 둔다. 메모 형태의 외곽선 설정(점선·실선, 색)을 그대로 쓰고,
        기본은 외곽선 없음, 색을 정하지 않으면 신규·기존 색. 색만 고르면 점선, '없음'으로 지우고, 기기를 빼면 함께 지운다."""
        from collection import CollectionError, apply_edit
        prj = _project()
        col = normalize({"upper": ["MES"], "office": ["mon", "pop"],
                         "groups": [{"id": "g1", "collector": "col", "kind": "new", "targets": ["feeder"], "data": ["가동"]}]})
        plain = draw_hw(prj, col, layout_hw(prj, col, mode="group")).convert("RGB")
        col2 = apply_edit(col, prj, {"op": "set_office_style", "index": 0, "border": "solid", "edge": "#2e75b6"})
        self.assertEqual(col2["office_style"], {"mon": {"border": "solid", "edge": "#2e75b6"}})
        g = layout_hw(prj, col2, mode="group")
        b = _box(g, "office:0")
        im = draw_hw(prj, col2, g).convert("RGB")
        x, y = round(b["x"] + b["w"] / 2), round(b["y"] + 1)               # 위쪽 외곽선 가운데
        self.assertEqual(im.getpixel((x, y)), (0x2e, 0x75, 0xb6))
        self.assertNotEqual(plain.getpixel((x, y)), (0x2e, 0x75, 0xb6))    # 정하지 않으면 외곽선이 없다
        self.assertEqual(apply_edit(col, prj, {"op": "set_office_style", "index": 1, "edge": "#7030a0"})["office_style"], {"pop": {"border": "dashed", "edge": "#7030a0"}})
        self.assertNotIn("office_style", apply_edit(col2, prj, {"op": "set_office_style", "index": 0, "border": "none"}))
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_office_style", "index": 0, "border": "wavy"})
        self.assertNotIn("office_style", normalize({**col2, "office": ["pop"]}))   # 기기를 빼면 외곽선도 지운다

    def test_outline_resize_keeps_picture(self):
        """2026-12-04 사용자 지시: 외곽선을 둔 연결 기기는 크기를 바꾸면 외곽선만 커지고 줄며, 안의 이미지·명칭은 크기를 바꾸지 않는다.
        외곽선이 없으면 전처럼 이미지가 상자를 따라 커진다. 좌표 배치(apply_pins)도 같고, 자동 크기보다 작게 줄지 않는다."""
        from collection import apply_edit
        from hw_diagram import apply_pins, canvas_keys
        prj = _project()
        col = normalize({"upper": ["MES"], "office": ["mon"],
                         "groups": [{"id": "g1", "collector": "col", "kind": "new", "targets": ["feeder"], "data": ["가동"]}]})
        lined = apply_edit(col, prj, {"op": "set_office_style", "index": 0, "border": "solid"})
        size = {"size:office:0": {"dx": 80, "dy": 60}}
        for c, keep in ((lined, True), (col, False)):
            b0 = _box(layout_hw(prj, c, mode="group"), "office:0")
            b1 = _box(layout_hw(prj, c, offsets=size, mode="group"), "office:0")
            self.assertEqual((b1["w"], b1["h"]), (b0["w"] + 80, b0["h"] + 60))          # 상자(외곽선)는 커진다
            p0, p1 = b0["parts"]["pic"], b1["parts"]["pic"]
            same = (round(p1[2] - p1[0], 1), round(p1[3] - p1[1], 1)) == (round(p0[2] - p0[0], 1), round(p0[3] - p0[1], 1))
            self.assertEqual(same, keep)                                                    # 외곽선이 있으면 이미지 크기 그대로
        b0 = _box(layout_hw(prj, lined, mode="group"), "office:0")
        small = _box(layout_hw(prj, lined, offsets={"size:office:0": {"dx": -60, "dy": -60}}, mode="group"), "office:0")
        self.assertEqual((small["w"], small["h"]), (b0["w"], b0["h"]))                     # 자동 크기보다 작게 줄지 않는다
        geo = layout_hw(prj, lined, mode="group")
        boxes = geo["boxes"]
        b = _box(geo, "office:0")
        pic0 = list(b["parts"]["pic"])
        key = canvas_keys(boxes)["office:0"]
        apply_pins(boxes, {"boxes": {key: {"x": b["x"], "y": b["y"], "w": b["w"] + 100, "h": b["h"] + 50}}})
        self.assertEqual([round(v, 1) for v in b["parts"]["pic"]], [round(v, 1) for v in pic0])

    def test_inner_frame_visible(self):
        """2026-12-04 사용자 지시: 그리지 않는 안쪽 그룹 틀(묶음 틀 안)의 여백까지 고르기·맞춤에 잡혀 다른 것과 맞추지 못했다.
        화면 값에 보이는 범위(vis: 든 상자와 집계 장치·PLC 묶음 상자를 감싼 곳)를 준다. 그 범위는 틀보다 작고 든 상자를 모두 감싼다."""
        prj = _project()
        col = self._col(lines=[{"name": "라인A", "groups": ["g1", "g2"], "box": True, "band": False}])
        boxes = geometry_for_screen(prj, col, mode="group")["boxes"]
        by = {b["id"]: b for b in boxes}
        f1 = by["frame:g1"]
        self.assertTrue(f1["inner"])
        x, y, w, h = f1["vis"]
        self.assertTrue(x > f1["x"] and x + w < f1["x"] + f1["w"] and y + h < f1["y"] + f1["h"])   # 틀의 여백은 빠진다
        for b in boxes:
            if b.get("frame") == "frame:g1" and b["kind"] not in ("slot", "part"):
                self.assertTrue(x <= b["x"] and b["x"] + b["w"] <= x + w + 0.2 and y <= b["y"] and b["y"] + b["h"] <= y + h + 0.2, b["id"])
        self.assertNotIn("vis", by["frame:g3"])                                              # 그리는 틀은 그대로

    def test_note_shape_size_and_frame(self):
        """2026-12-01 사용자 요청: 메모는 노란 것 말고도 배경색 유무(색 고르기)와 외곽선(점선·실선)을 고르고, 틀 안에서 위치·크기를 자유롭게.
        모양 값 정리·고치기(set_note_shape), 그림(배경 없음·실선이면 안은 흰 바탕, 테두리는 NOTE_EDGE), 크기 점(size:onote:i),
        '틀 안' 기기의 메모를 멀리 옮기면 그룹 틀이 감싼다."""
        from collection import CollectionError, apply_edit
        from hw_diagram import NOTE_EDGE, NOTE_FILL
        prj = _project()
        col = apply_edit(self._col(office=["mon"], office_at={"mon": {"host": "g1"}}), prj,
                         {"op": "add_office_note", "index": 0, "lines": ["작업자"]})
        self.assertNotIn("fill", col["office_notes"][0])                                   # 처음은 노란 메모(원래 모양)
        col = apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, "fill": "none", "border": "solid"})
        self.assertEqual((col["office_notes"][0]["fill"], col["office_notes"][0]["border"]), ("none", "solid"))
        self.assertEqual(normalize({**col, "office_notes": [{**col["office_notes"][0], "fill": "빨강", "border": "물결"}]})["office_notes"][0],
                         {"office": "mon", "lines": ["작업자"]})                            # 모르는 값은 버린다
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, "border": "물결"})
        self.assertNotIn("border", apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, "border": ""})["office_notes"][0])
        g = layout_hw(prj, col, mode="group")
        nb = _box(g, "onote:0")
        im = draw_hw(prj, col, g)
        cx, cy = int(nb["x"] + nb["w"] / 2), int(nb["y"] + 6)
        self.assertEqual(im.getpixel((int(nb["x"] + 1), cy))[:3], tuple(int(NOTE_EDGE[i:i + 2], 16) for i in (1, 3, 5)))   # 실선 테두리
        self.assertEqual(im.getpixel((cx, cy))[:3], (255, 255, 255))                       # 배경 없음(노란 바탕이 아니다)
        self.assertNotEqual(im.getpixel((cx, cy))[:3], tuple(int(NOTE_FILL[i:i + 2], 16) for i in (1, 3, 5)))
        touch = lambda gg, bx: [ln for ln in gg["lines"] if any(abs(p[0] - bx["x"]) < 1 or abs(p[0] - bx["x"] - bx["w"]) < 1 for p in (ln["pts"][0], ln["pts"][-1]))
                                and any(bx["y"] - 1 <= p[1] <= bx["y"] + bx["h"] + 1 for p in (ln["pts"][0], ln["pts"][-1]))]   # noqa: E731
        self.assertEqual(touch(g, nb), [])                                                  # 모양을 정한 메모(틀 안 상자)는 기기와 잇지 않는다
        # 외곽선 색(같은 날 사용자 요청): 고른 색으로 그리고, 빈 값이면 기본(NOTE_EDGE)
        ecol = apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, "edge": "#7F7F7F"})
        self.assertEqual(ecol["office_notes"][0]["edge"], "#7f7f7f")
        ge = layout_hw(prj, ecol, mode="group")
        self.assertEqual(draw_hw(prj, ecol, ge).getpixel((int(_box(ge, "onote:0")["x"] + 1), cy))[:3], (127, 127, 127))
        self.assertNotIn("edge", apply_edit(ecol, prj, {"op": "set_note_shape", "which": "office", "note": 0, "edge": ""})["office_notes"][0])
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, "edge": "회색"})
        # 글자 색·크기(같은 날 사용자 요청): 크기를 키우면 메모가 그만큼 커지고, 글자는 고른 색으로 그린다. 범위 밖 크기는 거부
        tcol = apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, "size": "56", "ink": "#7030A0"})
        self.assertEqual((tcol["office_notes"][0]["size"], tcol["office_notes"][0]["ink"]), (56, "#7030a0"))
        gt = layout_hw(prj, tcol, mode="group")
        tb = _box(gt, "onote:0")
        self.assertGreater(tb["h"], nb["h"] + 20)
        timg = draw_hw(prj, tcol, gt)
        reds = sum(1 for x in range(int(tb["x"]), int(tb["x"] + tb["w"])) for y in range(int(tb["y"]), int(tb["y"] + tb["h"]), 2)
                   if timg.getpixel((x, y))[:3] == (112, 48, 160))
        self.assertGreater(reds, 20)                                                         # 고른 글자 색
        # 사용자가 직접 고른 빨간색은 막지 않는다(2026-12-02 사용자 결정: 화면은 옆에 작은 알림만). 고치기·정규화 모두 그대로 둔다
        for key in ("fill", "edge", "ink"):
            self.assertEqual(apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, key: "#E00000"})["office_notes"][0][key], "#e00000")
        self.assertEqual(normalize({**col, "office_notes": [{**col["office_notes"][0], "fill": "#ff0000", "edge": "#c00000", "ink": "#e00000"}]})["office_notes"][0],
                         {"office": "mon", "lines": ["작업자"], "fill": "#ff0000", "border": "solid", "edge": "#c00000", "ink": "#e00000"})
        # 8줄이 넘는 메모도 저장한다(2026-12-01 사용자 지적: 데이터 목록 메모가 8줄에서 잘렸다). 한도(30줄)를 넘으면 잘라 버리지 않고 알린다
        many = [f"항목 {n}" for n in range(14)]
        self.assertEqual(apply_edit(col, prj, {"op": "set_office_note", "note": 0, "lines": many})["office_notes"][0]["lines"], many)
        self.assertEqual(normalize(apply_edit(col, prj, {"op": "set_office_note", "note": 0, "lines": many}))["office_notes"][0]["lines"], many)
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_office_note", "note": 0, "lines": [f"항목 {n}" for n in range(31)]})
        for bad in ({"size": "5"}, {"size": "큰"}, {"ink": "빨강"}):
            with self.assertRaises(CollectionError, msg=str(bad)):
                apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, **bad})
        plain = layout_hw(prj, apply_edit(col, prj, {"op": "set_note_shape", "which": "office", "note": 0, "fill": "", "border": ""}), mode="group")
        self.assertTrue(touch(plain, _box(plain, "onote:0")))                              # 노란 메모(원래 모양)는 전처럼 잇는다
        g2 = layout_hw(prj, col, offsets={"size:onote:0": {"dx": 200, "dy": 300}, "onote:0": {"dx": 0, "dy": 600}}, mode="group")
        n2, f2 = _box(g2, "onote:0"), _box(g2, "frame:g1")
        self.assertEqual((n2["w"], n2["h"]), (nb["w"] + 200, nb["h"] + 300))
        self.assertGreaterEqual(f2["y"] + f2["h"], n2["y"] + n2["h"])                      # '틀 안' 기기의 메모는 틀이 감싼다
        self.assertGreaterEqual(f2["x"] + f2["w"], n2["x"] + n2["w"])

    def test_drop_far_below_frame_detaches_device(self):
        """2026-12-01 사용자 지적: '그룹 1(틀 아래)' 기기를 틀에서 멀리 옮겨도 '틀 아래'로 남아 실제 그림과 달랐다. 틀 아래 BELOW_NEAR 안이면
        그대로 틀 아래, 더 멀면 붙일 곳을 떼고 놓은 자리에 둔다."""
        from layout_server import App, BELOW_NEAR
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            _project().save(pdir / "project.json")
            col = self._col(office=["mon"], office_at={"mon": {"host": "g1", "place": "below"}})
            (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            app = App(pdir)
            geo = lambda: {b["id"]: b for b in app.hw_geometry(False, "group")["boxes"]}   # noqa: E731
            g = geo()
            m, fr = g["office:0"], g["frame:g1"]
            self.assertTrue(m.get("outside"))
            near = fr["y"] + fr["h"] + BELOW_NEAR - 20 - m["y"]                     # 틀 아래 가까이: 구성은 그대로
            self.assertFalse(app.hw_drop({"id": "office:0", "dx": 0, "dy": near, "figure": "group"})["changed"])
            far = fr["y"] + fr["h"] + BELOW_NEAR + 300 - m["y"]
            r = app.hw_drop({"id": "office:0", "dx": 0, "dy": far, "figure": "group"})
            self.assertTrue(r["ok"] and r["changed"], r)
            self.assertNotIn("office_at", app.collection())
            g2 = geo()
            self.assertIsNone(g2["office:0"].get("frame"))
            self.assertAlmostEqual(g2["office:0"]["x"], m["x"], delta=1)                  # 놓은 자리에 남는다
            self.assertAlmostEqual(g2["office:0"]["y"], m["y"] + far, delta=1)


class TestOfficeInstances(unittest.TestCase):
    """같은 연결 기기를 여러 번 놓기(2026-12-04 사용자 요청, 담꽃 V3.1 2.1 의 공정마다 태블릿 PC). 놓은 것마다 상자가 따로 생기고,
    이름·이미지·색은 같은 기기의 것이며 놓은 번호("~2")는 그림·화면·PPT 어디에도 나오지 않는다."""

    def _col(self, **extra):
        return normalize({"upper": ["MES"], "office": ["pop", "pop~2", "PC - 생산량", "PC - 생산량~2"], "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["침지기", "feeder"], "data": ["가동"]},
            {"id": "g2", "collector": "col", "kind": "new", "process": "포장", "targets": ["포장기"], "data": ["수온"]}], **extra})

    def test_each_instance_is_its_own_box_with_the_same_name(self):
        from hw_diagram import canvas_keys
        prj, col = _project(), self._col()
        self.assertEqual(validate(col, prj), [])
        geo = layout_hw(prj, col, mode="group")
        boxes = [_box(geo, f"office:{i}") for i in range(4)]
        self.assertEqual([b["name"] for b in boxes], ["POP", "POP", "PC - 생산량", "PC - 생산량"])
        self.assertEqual([b["ref"] for b in boxes], ["pop", "pop", "PC - 생산량", "PC - 생산량"])
        self.assertEqual(len({(b["x"], b["y"]) for b in boxes}), 4)                         # 자리가 따로다
        self.assertEqual([b["color"] for b in boxes[:2]], ["new", "new"])
        self.assertEqual(boxes[0]["pic"], boxes[1]["pic"])
        keys = canvas_keys(geo["boxes"])                                                # 좌표 배치·지시선·그룹의 열쇠는 놓은 것마다 따로
        self.assertEqual([keys[f"office:{i}"] for i in range(4)], ["office:pop", "office:pop~2", "office:PC - 생산량", "office:PC - 생산량~2"])
        scr = geometry_for_screen(prj, col, offsets={}, mode="group")
        self.assertFalse(any("~" in (b.get("label") or "") for b in scr["boxes"]))       # 화면의 상자 이름에 번호가 없다
        self.assertEqual([b["label"] for b in scr["boxes"] if b["id"] in ("office:0", "office:1")], ["POP", "POP"])
        self.assertEqual(render(prj, col, mode="group").size[0], 2400)

    def test_settings_follow_the_instance(self):
        prj = _project()
        col = self._col(office_at={"pop~2": {"host": "g1"}}, office_style={"PC - 생산량~2": {"border": "solid"}},
                        office_counts={"pop~2": 2}, office_side={"PC - 생산량~2": "top"})
        geo = layout_hw(prj, col, mode="group")
        self.assertIsNone(_box(geo, "office:0").get("frame"))                           # 첫째 POP 은 오른쪽 열
        self.assertEqual((_box(geo, "office:1")["frame"], _box(geo, "office:1")["kind"]), ("frame:g1", "input"))   # 둘째만 그룹 1 틀 안
        self.assertEqual((_box(geo, "office:0")["count"], _box(geo, "office:1")["count"]), (1, 2))
        self.assertFalse(_box(geo, "office:2").get("outline"))
        self.assertTrue(_box(geo, "office:3").get("outline"))                           # 외곽선도 놓은 것마다
        b3 = _box(geo, "office:3")
        ends = [ln["pts"][-1] for ln in geo["lines"] if ln.get("dot")]
        self.assertIn((b3["x"] + b3["w"] / 2, b3["y"]), ends)                           # 선 붙는 쪽(위)도 그 상자에만
        b2 = _box(geo, "office:2")
        self.assertNotIn((b2["x"] + b2["w"] / 2, b2["y"]), ends)
        draw_hw(prj, col, geo)

    def test_inner_links_and_groups_point_at_one_instance(self):
        prj = _project()
        col = self._col(inner_links=[{"fig": "group", "from": "office:pop~2", "to": "group:g1/collector"},
                                     {"fig": "group", "from": "office:pop~9", "to": "group:g1/collector"}],
                        obj_groups=[{"fig": "group", "keys": ["office:pop", "office:pop~2"]}])
        self.assertEqual([x["from"] for x in col["inner_links"]], ["office:pop~2"])     # 없는 것을 가리키는 선은 버린다
        self.assertEqual(col["obj_groups"][0]["keys"], ["office:pop", "office:pop~2"])
        geo = layout_hw(prj, col, mode="group")
        ln = next(x for x in geo["lines"] if x.get("ilink") == 0)
        b1 = _box(geo, "office:1")
        self.assertTrue(any(b1["x"] - 1 <= x <= b1["x"] + b1["w"] + 1 and b1["y"] - 1 <= y <= b1["y"] + b1["h"] + 1 for x, y in ln["pts"]))

    def test_zone_takes_only_the_first_instance(self):
        """구역에 넣은 기기는 구역에만 그린다(2026-12-01). 같은 기기를 여러 번 놓았으면 구역이 맡는 것은 첫째 하나뿐이다."""
        prj = _project()
        col = self._col(zones=[{"id": "z1", "fig": "group", "items": [{"t": "eq", "ref": "pop"}]}])
        ids = {b["id"] for b in layout_hw(prj, col, mode="group")["boxes"]}
        self.assertNotIn("office:0", ids)
        self.assertTrue({"office:1", "office:2", "office:3", "zone:z1/item:0"} <= ids)

    def test_ppt_has_no_instance_number(self):
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        deck = Deck()
        add_hw_slide(deck, _project(), self._col(office_at={"pop~2": {"host": "g1"}}))
        text = repr(deck.slides[-1].shapes)
        self.assertNotIn("~", text)
        self.assertEqual(text.count(">POP<"), 2)                                         # 명칭 글자 상자가 놓은 것마다 하나씩


class TestLineLooks(unittest.TestCase):
    """선의 모양과 범례 방향(2026-12-07 사용자 지시: Figma 풀잎라인 v5.0·담꽃 V3.1 의 2.1 에 있는 것은 모두 그릴 수 있게, docs/collection.md 2.1).
    상위 시스템 사이 기본 선(upper_lines: 숨기기, 종류·굵기·색·화살표), 요소 잇는 선(inner_links 의 모양, 같은 두 요소 사이에 나란히 둘),
    그림 안 범례의 세로 배치. 정하지 않은 자료는 지금까지와 같은 값으로 그린다."""

    def _col(self, **kw):
        return normalize({"upper": ["AI Server", "MES", "Edge PC"], "office": ["mon"], **kw, "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["침지기"], "data": ["가동"], "plc": True}]})

    def _ulines(self, geo):
        return {ln["uline"]: ln for ln in geo["lines"] if ln.get("uline") is not None}

    def test_old_data_draws_the_same_lines_and_legend(self):
        from hw_diagram import INK, LINK_W
        prj = _project()
        col = self._col(inner_links=[{"fig": "group", "from": "upper:AI Server", "to": "office:mon", "arrow": True}])
        for key in ("upper_lines", "legend_dir", "process_legend_dir"):
            self.assertNotIn(key, col)
        geo = layout_hw(prj, col, mode="group")
        ups = [_box(geo, f"upper:{i}") for i in range(3)]
        for n, (a, b) in enumerate(zip(ups, ups[1:]), start=1):                         # 검은 굵은 점선과 위쪽 끝점(굵기 값은 적지 않는다)
            top = (a["x"] + a["w"] / 2, a["y"] + a["h"])
            self.assertEqual(self._ulines(geo)[n], {"pts": [top, (b["x"] + b["w"] / 2, b["y"])], "color": INK, "dash": True, "dot": top, "uline": n})
        il = next(ln for ln in geo["lines"] if ln.get("ilink") == 0)
        self.assertEqual((il["color"], il["dash"], il["w"], il["arrow"]), (INK, True, LINK_W, "end"))
        lg = _box(geo, "legend")
        self.assertEqual((lg["w"], lg["h"], "dir" in lg), (470, 64, False))

    def test_upper_line_look_hide_and_cleanup(self):
        from collection import CollectionError, apply_edit
        from hw_diagram import LINK_W
        prj = _project()
        col = self._col()
        with self.assertRaises(CollectionError):                                        # 맨 위 상위 시스템에는 내려오는 선이 없다
            apply_edit(col, prj, {"op": "set_upper_line", "fig": "group", "index": 0, "hide": True})
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_upper_line", "fig": "group", "index": 1, "color": "red"})
        col = apply_edit(col, prj, {"op": "set_upper_line", "fig": "group", "index": 1, "hide": True})
        col = apply_edit(col, prj, {"op": "set_upper_line", "fig": "group", "index": 2, "color": "trunk", "line": "solid", "w": "thin", "arrow": "both"})
        self.assertEqual(col["upper_lines"], [{"fig": "group", "to": "MES", "hide": True},
                                              {"fig": "group", "to": "Edge PC", "line": "solid", "w": "thin", "color": "trunk", "arrow": "both"}])
        self.assertEqual(normalize(col)["upper_lines"], col["upper_lines"])
        ul = self._ulines(layout_hw(prj, col, mode="group"))
        self.assertEqual(sorted(ul), [2])                                               # 숨긴 선은 긋지 않는다
        new_hex = project_colors(prj)[0]
        self.assertEqual((ul[2]["color"], ul[2]["dash"], ul[2]["w"], ul[2]["arrow"], "dot" in ul[2]), (new_hex, False, LINK_W, "both", False))
        self.assertEqual(sorted(self._ulines(layout_hw(prj, col, mode="process"))), [1, 2])   # 그림마다 따로
        scr = geometry_for_screen(prj, col, mode="group", offsets={})
        self.assertEqual([b["id"] for b in scr["boxes"] if b["id"].startswith("uline:")], ["uline:2"])
        # 기본과 같은 값은 적지 않고, 다 지우면 항목도 없앤다. 사용자가 고른 빨간색은 막지 않는다(화면이 옆에 알린다)
        one = apply_edit(col, prj, {"op": "set_upper_line", "fig": "group", "index": 2, "color": "#ff0000", "line": "dashed", "w": "thick", "arrow": ""})
        self.assertEqual(one["upper_lines"][1], {"fig": "group", "to": "Edge PC", "color": "#ff0000"})
        back = apply_edit(apply_edit(one, prj, {"op": "set_upper_line", "fig": "group", "index": 2, "color": ""}),
                          prj, {"op": "set_upper_line", "fig": "group", "index": 1, "hide": False})
        self.assertNotIn("upper_lines", back)
        gone = apply_edit(col, prj, {"op": "remove_upper", "index": 0})                 # MES 가 맨 위가 되면 그 선의 모양은 없어진다
        self.assertEqual(gone["upper_lines"], [{"fig": "group", "to": "Edge PC", "line": "solid", "w": "thin", "color": "trunk", "arrow": "both"}])

    def test_inner_link_look(self):
        from collection import CollectionError, apply_edit
        from hw_diagram import INK, LINK_W, THICK_W
        prj = _project()
        col = self._col(inner_links=[{"fig": "group", "from": "upper:AI Server", "to": "office:mon"}])
        col = apply_edit(col, prj, {"op": "set_inner_link", "index": 0, "line": "solid", "w": "thick", "color": "#1B6B8A", "arrow": "both"})
        self.assertEqual(col["inner_links"][0], {"fig": "group", "from": "upper:AI Server", "to": "office:mon", "arrow": "both",
                                                 "line": "solid", "w": "thick", "color": "#1b6b8a"})
        ln = next(x for x in layout_hw(prj, col, mode="group")["lines"] if x.get("ilink") == 0)
        self.assertEqual((ln["color"], ln["dash"], ln["w"], ln["arrow"]), ("#1B6B8A", False, THICK_W, "both"))
        back = apply_edit(col, prj, {"op": "set_inner_link", "index": 0, "line": "dashed", "w": "thin", "color": "", "arrow": False})
        self.assertEqual(back["inner_links"][0], {"fig": "group", "from": "upper:AI Server", "to": "office:mon"})
        ln = next(x for x in layout_hw(prj, back, mode="group")["lines"] if x.get("ilink") == 0)
        self.assertEqual((ln["color"], ln["dash"], ln["w"], ln["arrow"]), (INK, True, LINK_W, None))
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_inner_link", "index": 0, "w": "아주 굵게"})

    def test_two_links_between_the_same_boxes_run_side_by_side(self):
        from collection import CollectionError, apply_edit
        from hw_diagram import PAIR_GAP
        prj = _project()
        col = self._col(inner_links=[{"fig": "group", "from": "upper:MES", "to": "upper:AI Server", "arrow": True, "line": "solid", "color": "#1b6b8a"}])
        one = next(x for x in layout_hw(prj, col, mode="group")["lines"] if x.get("ilink") == 0)["pts"]
        col = apply_edit(col, prj, {"op": "dup_inner_link", "index": 0})
        self.assertEqual(col["inner_links"][1], {"fig": "group", "from": "upper:AI Server", "to": "upper:MES", "arrow": True, "line": "solid",
                                                 "color": "#1b6b8a"})                    # 같은 모양, 반대 방향
        with self.assertRaises(CollectionError):                                        # 같은 두 상자 사이에는 둘까지
            apply_edit(col, prj, {"op": "dup_inner_link", "index": 1})
        three = normalize({**col, "inner_links": col["inner_links"] + [col["inner_links"][0]]})
        self.assertEqual(len(three["inner_links"]), 2)
        ls = {x["ilink"]: x["pts"] for x in layout_hw(prj, col, mode="group")["lines"] if x.get("ilink") is not None}
        self.assertEqual(ls[0], [(x - PAIR_GAP, y) for x, y in one])                    # 첫째는 왼쪽
        self.assertEqual(ls[1], [(x + PAIR_GAP, y) for x, y in one][::-1])              # 둘째는 오른쪽, 방향이 반대라 점 순서도 반대
        scr = geometry_for_screen(prj, col, mode="group", offsets={})
        self.assertEqual(sorted(b["id"] for b in scr["boxes"] if b["id"].startswith("ilink:")), ["ilink:0", "ilink:1"])
        left = apply_edit(col, prj, {"op": "remove_inner_link", "index": 0})            # 하나를 지우면 남은 선은 가운데로
        self.assertEqual(next(x for x in layout_hw(prj, left, mode="group")["lines"] if x.get("ilink") == 0)["pts"], one[::-1])

    def test_side_by_side_paths_keep_right_angles(self):
        from hw_diagram import pair_paths
        a, b = pair_paths([(0, 0), (0, 50), (100, 50), (100, 120)], 10)                 # 아래로, 오른쪽으로, 아래로
        self.assertEqual(a, [(-10, 0), (-10, 60), (90, 60), (90, 120)])
        self.assertEqual(b, [(10, 0), (10, 40), (110, 40), (110, 120)])
        up, down = pair_paths([(300, 10), (200, 10)], 10)                                # 가로 선은 첫째가 위
        self.assertEqual((up, down), ([(300, 0), (200, 0)], [(300, 20), (200, 20)]))

    def test_arrow_heads_drawn_at_both_ends(self):
        prj = _project()
        col = self._col(inner_links=[{"fig": "group", "from": "upper:AI Server", "to": "office:mon", "line": "solid", "w": "thick", "color": "#00a0a0"}])
        def teal(c):
            geo = layout_hw(prj, c, mode="group")
            im = draw_hw(prj, c, geo)
            return sum(n for n, p in im.getcolors(1 << 24) if p == (0, 0xa0, 0xa0))
        plain = teal(col)
        self.assertGreater(plain, 100)                                                  # 고른 색의 실선
        end = teal(normalize({**col, "inner_links": [{**col["inner_links"][0], "arrow": True}]}))
        both = teal(normalize({**col, "inner_links": [{**col["inner_links"][0], "arrow": "both"}]}))
        self.assertGreater(end, plain + 100)                                            # 화살촉만큼 그 색이 는다
        self.assertGreater(both, end + 100)

    def test_legend_vertical(self):
        from collection import apply_edit
        from hw_diagram import apply_pins
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "set_legend", "fig": "group", "dir": "vertical"})
        self.assertEqual((col.get("legend_dir"), col.get("process_legend_dir")), ("vertical", None))
        geo = layout_hw(prj, col, mode="group")
        lg, flat = _box(geo, "legend"), _box(layout_hw(prj, self._col(), mode="group"), "legend")
        self.assertEqual((lg["x"], lg["y"], lg["dir"]), (flat["x"], flat["y"], "vertical"))   # 왼쪽 위 자리는 그대로
        self.assertLess(lg["w"], flat["w"])
        self.assertGreater(lg["h"], flat["h"] + 30)
        self.assertNotIn("dir", _box(layout_hw(prj, col, mode="process"), "legend"))    # 그림마다 따로
        new_rgb, old_rgb = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in project_colors(prj))
        im = draw_hw(prj, col, geo)
        rows = []
        for rgb in (new_rgb, old_rgb):                                                  # 색 표시가 위아래로 쌓인다(신규가 위)
            ys = [y for y in range(int(lg["y"]), int(lg["y"] + lg["h"])) if im.getpixel((int(lg["x"]) + 40, y)) == rgb]
            self.assertTrue(ys, rgb)
            rows.append(min(ys))
        self.assertLess(rows[0] + 30, rows[1])
        # 좌표 방식('수정2')이 굳혀 둔 가로 범례의 크기는 쓰지 않는다(방향에 맞춘 자동 크기)
        pinned = _box(layout_hw(prj, col, mode="group", pins={"boxes": {"legend": {"x": 30.0, "y": 20.0, "w": 470.0, "h": 64.0}}, "wires": {}}), "legend")
        self.assertEqual((pinned["w"], pinned["h"]), (lg["w"], lg["h"]))
        self.assertNotIn("legend_dir", apply_edit(col, prj, {"op": "set_legend", "fig": "group", "dir": ""}))

    def test_ppt_matches_line_looks_and_vertical_legend(self):
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        prj = _project()
        with tempfile.TemporaryDirectory() as d:
            prj.base_dir = Path(d)
            col = self._col(legend_dir="vertical", upper_lines=[{"fig": "group", "to": "MES", "hide": True}],
                            inner_links=[{"fig": "group", "from": "upper:AI Server", "to": "upper:MES", "arrow": "both", "line": "solid", "color": "#1b6b8a"}])
            xml = "".join(sh[0] for sh in add_hw_slide(Deck(), prj, col).shapes)
            plain = "".join(sh[0] for sh in add_hw_slide(Deck(), prj, self._col()).shapes)
        tip = [x for x in xml.split("<p:sp>") if "1B6B8A" in x.upper()]
        self.assertEqual(len(tip), 1)
        self.assertTrue("headEnd" in tip[0] and "tailEnd" in tip[0] and "prstDash" not in tip[0])   # 양쪽 화살촉, 실선
        self.assertEqual(plain.count('name="연결점 ') - xml.count('name="연결점 '), 1)   # 숨긴 선은 끝점 원도 없다
        self.assertEqual(xml.count('name="색 표시 '), 2)
        marks = [int(x.split('<a:off x="')[1].split('"')[0]) for x in xml.split("<p:sp>") if 'name="색 표시 ' in x]
        self.assertEqual(marks[0], marks[1])                                            # 세로 범례: 색 표시의 왼쪽이 같다


class TestFramedOfficeDevice(unittest.TestCase):
    """틀에 붙인 연결 기기를 꾸미는 두 길이 같은 그림이 되는지(2026-12-07 사용자 목표: 태블릿에 외곽선을 두고 안에 메모를 넣어 공정 틀 안에 배치한다).
    (가) 틀에 붙인 뒤 외곽선, (나) 외곽선을 정한 뒤 틀에 붙이기. 전에는 붙인 기기가 입력 장치 상자로 그려져 외곽선 설정이 듣지 않고, 크기를
    늘이면 이미지가 커졌다."""

    def _col(self, **extra):
        return normalize({"upper": ["MES"], "columns": "process", "office": ["mon", "pop"], "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동"]},
            {"id": "g2", "collector": "", "manual": True, "process": "포장"}], **extra})

    def test_outline_applies_to_an_attached_device_either_way(self):
        from collection import apply_edit
        prj, col = _project(), self._col()
        free = apply_edit(col, prj, {"op": "set_office_style", "index": 0, "border": "solid", "edge": "#2e75b6"})
        a = apply_edit(apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "포장", "fig": "process"}), prj,
                       {"op": "set_office_style", "index": 0, "border": "solid", "edge": "#2e75b6"})        # (가) 붙인 뒤 외곽선
        b = apply_edit(free, prj, {"op": "set_office_at", "index": 0, "space": "포장", "fig": "process"})   # (나) 외곽선 뒤 붙이기
        self.assertEqual(a, b)
        fb, ab = _box(layout_hw(prj, free, mode="process"), "office:0"), _box(layout_hw(prj, a, mode="process"), "office:0")
        self.assertEqual((fb["kind"], ab["kind"], ab["frame"]), ("office", "input", "pframe:포장"))
        self.assertTrue(fb["outline"] and ab["outline"])
        self.assertEqual((ab["w"], ab["h"], ab["nat"]), (fb["w"], fb["h"], fb["nat"]))            # 붙여도 크기가 같다
        rel = lambda bx: {k: [round(r[0] - bx["x"], 1), round(r[1] - bx["y"], 1), round(r[2] - bx["x"], 1), round(r[3] - bx["y"], 1)]   # noqa: E731
                          for k, r in bx["parts"].items()}
        self.assertEqual(rel(ab), rel(fb))                                                        # 이미지·명칭 자리도 같다
        # 외곽선을 정하지 않은 붙인 기기는 전처럼 입력 장치 상자다(연결 기기로서의 자동 크기 onat 만 알려 준다)
        plain = _box(layout_hw(prj, apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "포장", "fig": "process"}), mode="process"), "office:0")
        self.assertFalse(plain.get("outline"))
        self.assertEqual(plain["onat"], (fb["w"], fb["h"]))
        # 그 크기(이미지 없는 기기는 높이 70)로 좌표 배치에 두어도 명칭이 상자 안에 든다(전에는 아래 테두리에 걸쳤다)
        geo = layout_hw(prj, apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "포장", "fig": "process"}), mode="process",
                        pins={"boxes": {"office:mon": {"x": 300, "y": 900, "w": plain["onat"][0], "h": plain["onat"][1]}}, "wires": {}})
        low = _box(geo, "office:0")
        self.assertTrue(low["y"] <= low["parts"]["name"][1] and low["parts"]["name"][3] <= low["y"] + low["h"], (low["y"], low["h"], low["parts"]))

    def test_attached_device_can_drop_its_dashed_box(self):
        """2026-12-07 사용자 결정("점선 상자 없음 가능"): 틀에 붙인 기기의 기본 점선 상자를 외곽선 '없음'으로 끈다. 붙이지 않은 기기의
        '없음'은 전처럼 값을 지운다(원래 외곽선이 없다)."""
        from collection import apply_edit
        prj, col = _project(), self._col()
        self.assertNotIn("office_style", apply_edit(col, prj, {"op": "set_office_style", "index": 0, "border": "none"}))   # 붙이지 않은 기기
        at = apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "포장", "fig": "process"})
        off = apply_edit(at, prj, {"op": "set_office_style", "index": 0, "border": "none"})
        self.assertEqual(off["office_style"], {"mon": {"border": "none"}})
        self.assertEqual(normalize(off)["office_style"], {"mon": {"border": "none"}})
        plain, bare = _box(layout_hw(prj, at, mode="process"), "office:0"), _box(layout_hw(prj, off, mode="process"), "office:0")
        self.assertFalse(plain.get("outline"))
        self.assertEqual((bare["kind"], bare["frame"], bare["outline"], (bare["w"], bare["h"])), ("input", "pframe:포장", True, plain["onat"]))
        kind = tuple(int(project_colors(prj)[0][i:i + 2], 16) for i in (1, 3, 5))
        edge = lambda c, b: draw_hw(prj, c, layout_hw(prj, c, mode="process")).getpixel((int(b["x"] + 30), int(b["y"] + 1)))   # noqa: E731
        self.assertEqual(edge(at, plain), kind)                                                   # 기본: 신규 색 점선 상자
        self.assertEqual(edge(off, bare), (255, 255, 255))                                        # 없음: 상자를 그리지 않는다
        # 그룹별 그림에서는 붙지 않은 기기라 정하지 않은 것과 같다(외곽선 없음)
        self.assertFalse(_box(layout_hw(prj, off, mode="group"), "office:0").get("outline"))
        # 색은 두지 않고, 다시 기본을 고르면 값이 없어진다. 색을 고르면 점선이 된다
        self.assertEqual(apply_edit(off, prj, {"op": "set_office_style", "index": 0, "border": "none", "edge": "#2e75b6"})["office_style"], {"mon": {"border": "none"}})
        self.assertNotIn("office_style", apply_edit(off, prj, {"op": "set_office_style", "index": 0, "border": ""}))
        self.assertEqual(apply_edit(off, prj, {"op": "set_office_style", "index": 0, "edge": "#2e75b6"})["office_style"], {"mon": {"border": "dashed", "edge": "#2e75b6"}})
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        deck = Deck()
        add_hw_slide(deck, prj, off)
        self.assertNotIn("외곽선", repr(deck.slides[-1].shapes))

    def test_attached_outline_is_drawn_and_resize_keeps_picture(self):
        from collection import apply_edit
        prj, col = _project(), self._col()
        col = apply_edit(apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "포장", "fig": "process"}), prj,
                         {"op": "set_office_style", "index": 0, "border": "solid", "edge": "#2e75b6"})
        geo = layout_hw(prj, col, mode="process")
        b = _box(geo, "office:0")
        im = draw_hw(prj, col, geo)
        self.assertEqual(im.getpixel((int(b["x"] + b["w"] / 2), int(b["y"] + 1))), (0x2E, 0x75, 0xB6))   # 고른 색의 실선 외곽선
        pins = {"boxes": {"office:mon": {"x": b["x"] - geo["shift"][0], "y": b["y"] - geo["shift"][1], "w": b["w"], "h": b["h"] + 200}}, "wires": {}}
        big = _box(layout_hw(prj, col, mode="process", pins=pins), "office:0")
        self.assertEqual(big["h"], b["h"] + 200)                                                 # 외곽선만 늘어나고
        self.assertEqual([round(v - big["x"], 1) for v in big["parts"]["pic"][::2]], [round(v - b["x"], 1) for v in b["parts"]["pic"][::2]])
        self.assertEqual(round(big["parts"]["pic"][3] - big["parts"]["pic"][1], 1), round(b["parts"]["pic"][3] - b["parts"]["pic"][1], 1))   # 이미지 크기는 그대로
        # PPT 도 같은 외곽선을 도형으로 둔다(붙인 기기는 입력 장치 상자가 아니다)
        from diagram_ppt import add_hw_slide
        from pptx_writer import Deck
        deck = Deck()
        add_hw_slide(deck, prj, col)
        text = repr(deck.slides[-1].shapes)
        self.assertIn("외곽선", text)


class TestOfficeAtPerFigure(unittest.TestCase):
    """끌어 놓기는 그 그림의 붙일 곳만 바꾼다(2026-12-07 사용자 점검: 공정별 그림에서 '입고'에 붙인 태블릿을 그룹별 그림의 그룹 틀에 놓으면
    공정별 그림의 붙일 곳이 없어졌다). 공정별 그림은 space(없으면 host 그룹의 공정), 그룹별 그림은 host 를 쓴다."""

    def _col(self, **office_at):
        return normalize({"upper": ["MES"], "office": ["mon", "pop"], "office_at": office_at, "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동"]},
            {"id": "g2", "collector": "col", "kind": "new", "process": "포장", "targets": ["침지기"], "data": ["수온"]}]})

    def _frames(self, col):
        prj = _project()
        return tuple(_box(layout_hw(prj, col, mode=m), "office:0").get("frame") for m in ("group", "process"))

    def test_attach_in_one_figure_keeps_the_other(self):
        from collection import apply_edit
        prj = _project()
        col = apply_edit(self._col(mon={"space": "포장"}), prj, {"op": "set_office_at", "index": 0, "host": "g1", "fig": "group"})
        self.assertEqual(col["office_at"], {"mon": {"host": "g1", "space": "포장"}})              # 공정별 그림의 '포장'이 남는다
        self.assertEqual(self._frames(col), ("frame:g1", "pframe:포장"))
        col = apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "침지", "fig": "process"})
        self.assertEqual(col["office_at"], {"mon": {"host": "g1", "space": "침지"}})              # 그룹별 그림의 g1 이 남는다
        # 값을 함께 보내는 경로(붙일 곳 선택, fig 없음)는 전처럼 통째로 바꾼다
        self.assertEqual(apply_edit(col, prj, {"op": "set_office_at", "index": 0, "host": "g2"})["office_at"], {"mon": {"host": "g2"}})

    def test_attach_does_not_attach_in_the_other_figure(self):
        from collection import apply_edit
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "set_office_at", "index": 0, "host": "g2", "fig": "group"})
        self.assertEqual(col["office_at"], {"mon": {"host": "g2", "loose": True}})
        self.assertEqual(self._frames(col), ("frame:g2", None))                                   # 공정별 그림에서는 붙이지 않은 그대로
        self.assertEqual(self._frames(self._col(mon={"host": "g2"})), ("frame:g2", "pframe:포장"))   # 옛 값(host 만)은 전처럼 두 그림 모두
        # loose 는 host 만 있을 때의 표시다: 공정을 정하면 없어지고, host 가 없으면 버린다
        self.assertEqual(apply_edit(col, prj, {"op": "set_office_at", "index": 0, "space": "침지", "fig": "process"})["office_at"],
                         {"mon": {"host": "g2", "space": "침지"}})
        self.assertNotIn("office_at", normalize({**self._col(), "office_at": {"mon": {"loose": True}}}))
        self.assertEqual(normalize({**self._col(), "office_at": {"mon": {"host": "g1", "space": "포장", "loose": True}}})["office_at"],
                         {"mon": {"host": "g1", "space": "포장"}})

    def test_detach_only_in_that_figure(self):
        from collection import apply_edit
        prj = _project()
        both = self._col(mon={"host": "g1"})                                                      # 옛 값: 두 그림 모두 붙어 있다
        g = apply_edit(both, prj, {"op": "set_office_at", "index": 0, "fig": "group"})
        self.assertEqual(g["office_at"], {"mon": {"space": "침지"}})
        self.assertEqual(self._frames(g), (None, "pframe:침지"))
        p = apply_edit(both, prj, {"op": "set_office_at", "index": 0, "fig": "process"})
        self.assertEqual(p["office_at"], {"mon": {"host": "g1", "loose": True}})
        self.assertEqual(self._frames(p), ("frame:g1", None))
        self.assertNotIn("office_at", apply_edit(p, prj, {"op": "set_office_at", "index": 0, "fig": "group"}))   # 두 그림 모두 떼면 항목이 없다
        self.assertNotIn("office_at", apply_edit(both, prj, {"op": "set_office_at", "index": 0}))                # fig 없이 비우면 전처럼 모두 뗀다

    def test_add_office_straight_into_a_process_frame(self):
        """공정 틀 도구줄의 "연결 기기 추가"(2026-12-07 사용자 결정): 한 번의 고치기로 더하고 그 공정에 붙인다. 같은 기기는 새 열쇠로 하나 더."""
        from collection import CollectionError, apply_edit
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "add_office", "ref": "pop", "space": "포장"})
        self.assertEqual((col["office"], col["office_at"]), (["mon", "pop", "pop~2"], {"pop~2": {"space": "포장"}}))
        self.assertEqual(_box(layout_hw(prj, col, mode="process"), "office:2")["frame"], "pframe:포장")
        self.assertIsNone(_box(layout_hw(prj, col, mode="process"), "office:1").get("frame"))     # 먼저 놓은 같은 기기는 그대로
        with self.assertRaises(CollectionError):                                                  # 기준정보 수량(2대)을 넘으면 거부
            apply_edit(col, prj, {"op": "add_office", "ref": "pop", "space": "포장"})
        with self.assertRaises(CollectionError):
            apply_edit(self._col(), prj, {"op": "add_office", "ref": "PC - 생산량", "space": "없는 공정"})

    def test_note_placed_without_background(self):
        from collection import apply_edit
        prj = _project()
        col = apply_edit(self._col(), prj, {"op": "add_note", "fig": "process", "x": 10, "y": 20, "lines": ["작업자"], "fill": "none"})
        self.assertEqual(col["notes"][0]["fill"], "none")
        self.assertNotIn("fill", apply_edit(self._col(), prj, {"op": "add_note", "fig": "process", "x": 10, "y": 20, "lines": ["작업자"]})["notes"][0])

    def test_copy_objs(self):
        """복제(2026-12-07): 연결 기기는 같은 기기를 하나 더(외곽선·붙일 곳 그대로), 메모는 글·형태 그대로 옮긴 자리에, 복제한 것끼리 그룹."""
        from collection import CollectionError, apply_edit
        prj = _project()
        col = normalize({**self._col(pop={"space": "포장"}), "columns": "process", "office_style": {"pop": {"border": "dashed"}},
                         "notes": [{"id": "n1", "pos": {"process": [100, 200]}, "lines": ["작업자", "품명"], "style": "memo", "fill": "none"}],
                         "obj_groups": [{"fig": "process", "keys": ["office:pop", "note:n1"]}]})
        new = apply_edit(col, prj, {"op": "copy_objs", "fig": "process", "keys": ["office:pop", "note:n1"], "dx": 40, "dy": 30})
        self.assertEqual(new["office"], ["mon", "pop", "pop~2"])
        self.assertEqual(new["office_style"], {"pop": {"border": "dashed"}, "pop~2": {"border": "dashed"}})
        self.assertEqual(new["office_at"], {"pop": {"space": "포장"}, "pop~2": {"space": "포장"}})
        self.assertEqual(new["notes"][1], {"id": "n2", "pos": {"process": [140.0, 230.0]}, "lines": ["작업자", "품명"], "style": "memo", "fill": "none"})
        self.assertEqual(new["obj_groups"], [{"fig": "process", "keys": ["office:pop", "note:n1"]}, {"fig": "process", "keys": ["office:pop~2", "note:n2"]}])
        self.assertEqual(new["notes"][0], col["notes"][0])                                       # 원래 것은 그대로
        with self.assertRaises(CollectionError):                                                  # 기준정보 수량(POP 2대)을 모두 놓았다
            apply_edit(new, prj, {"op": "copy_objs", "fig": "process", "keys": ["office:pop"]})
        with self.assertRaises(CollectionError):                                                  # 연결 기기·메모가 아닌 것
            apply_edit(col, prj, {"op": "copy_objs", "fig": "process", "keys": ["group:g1/collector"]})

