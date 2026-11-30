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
from hw_diagram import (WRAP_PAD, draw_hw, geometry_for_screen, layout_hw, load_offsets, office_source, render,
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

    def test_quantity_mark_only_when_one_box(self):
        """집계 장치·입력 장치·사무실 기기 이름 뒤 수량(2026-11-24 사용자 요청): 그림에 상자 하나로만 나올 때만 붙인다.
        표기는 신규 숫자, 기존 괄호(2026-11-30 시연 회의 조치: 이전 " x2")."""
        from hw_diagram import qty_mark
        prj, col = _project(), _collection()
        geo = layout_hw(prj, col)
        self.assertEqual(qty_mark(prj, _box(geo, "group:g1/collector"), geo["boxes"]), "")    # 데이터 수집장치 2대가 그룹 둘에 나뉨
        self.assertEqual(qty_mark(prj, _box(geo, "group:g1/input:0"), geo["boxes"]), " 2")    # POP 신규 2대, 상자 하나
        self.assertEqual(qty_mark(prj, _box(geo, "office:0"), geo["boxes"]), "")              # 관제 모니터 1대
        self.assertEqual(qty_mark(prj, _box(geo, "office:1"), geo["boxes"]), "")              # 기준정보에 없는 기기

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

    def test_picture_name_and_text_are_separate_elements(self):
        """설비 상자의 사진·명칭·설명은 개별 요소다(2026-11-24 사용자 요청). 요소만 옮기면 그 요소만, 상자를 옮기면 요소가 따라간다.
        화면 손잡이(geometry_for_screen)에도 요소마다 나온다."""
        prj, col = _project(), _collection()
        base = _box(layout_hw(prj, col), "group:g1/input:0")
        self.assertEqual(set(base["parts"]), {"pic", "name", "text"})                 # POP: 사진, 명칭, 데이터 항목
        moved = layout_hw(prj, col, offsets={"group:g1/input:0#pic": {"dx": 40, "dy": -10}, "group:g1/input:0#text": {"dx": 0, "dy": 25}})
        m = _box(moved, "group:g1/input:0")
        self.assertEqual((m["x"], m["y"]), (base["x"], base["y"]))                     # 상자는 그대로
        self.assertEqual(m["parts"]["pic"][:2], [base["parts"]["pic"][0] + 40, base["parts"]["pic"][1] - 10])
        self.assertEqual(m["parts"]["text"][1], base["parts"]["text"][1] + 25)
        self.assertEqual(m["parts"]["name"], base["parts"]["name"])
        self.assertEqual(moved["unused"], [])                                          # 요소 식별자도 아는 식별자다
        both = _box(layout_hw(prj, col, offsets={"group:g1/input:0": {"dx": 100, "dy": 0}, "group:g1/input:0#pic": {"dx": 40, "dy": 0}}),
                    "group:g1/input:0")
        self.assertEqual(both["parts"]["pic"][0], base["parts"]["pic"][0] + 140)       # 상자를 따라가고 요소 몫을 더한다
        self.assertEqual(both["parts"]["name"][0], base["parts"]["name"][0] + 100)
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
    """공정별 열(담꽃 v3.1 2.1): 침지 열에 집계 장치 사슬 둘과 태블릿, 포장 열에 태블릿만. n_extra 만큼 사람 입력 그룹을 '기타'에 더한다."""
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
        col = normalize({**old, "process_spaces": ["침지", "포장"]})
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

    def test_process_columns_hold_chains_locations_and_inputs(self):
        geo = layout_hw(_project(), _process_collection())
        ids = [b["id"] for b in geo["boxes"]]
        self.assertEqual([i for i in ids if i.startswith("pframe:") and "/" not in i], ["pframe:침지", "pframe:포장"])   # 공정 목록 순서
        self.assertEqual([_box(geo, i)["name"] for i in ids if "/loc:" in i and i.startswith("pframe:침지")], ["침지실", "세척실"])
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
        for bid in ("pframe:침지/head", "pframe:침지/loc:0", "group:g2/collector", "manual:g3", "group:g3/input:0"):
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
        self.assertTrue(any(m.startswith("공정별 그림에 나오지 않는 그룹 1개") for m in missing_parts(_project(), col)))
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
        """공간 하나의 공정을 바꾼다(set_space_process): 그 공간의 수집 그룹과 공간 목록이 함께 바뀐다. 같은 공정의 공간이 있으면 합쳐지고,
        목록에 없는 공정은 거부한다. 공간 더하기·빼기·옮기기(add_space·remove_space·move_space, 2026-11-30)."""
        from collection import CollectionError, apply_edit, hidden_in_process_figure, space_list
        prj, col = _project(), _process_collection()
        self.assertEqual(space_list(col, prj), ["침지", "포장"])                  # 공간을 정하지 않았으면 그룹이 쓰는 공정
        out = apply_edit(col, prj, {"op": "set_space_process", "from": "침지", "to": "포장"})
        self.assertEqual({g["process"] for g in out["groups"]}, {"포장"})        # 같은 공정의 공간과 합쳐진다
        self.assertEqual(out["process_spaces"], ["포장"])
        out = apply_edit(col, prj, {"op": "remove_space", "name": "포장"})
        self.assertEqual((out["process_spaces"], [g["id"] for g in hidden_in_process_figure(out, prj)]), (["침지"], ["g4"]))
        self.assertNotIn("pframe:포장", [b["id"] for b in layout_hw(prj, out)["boxes"]])
        out = apply_edit(out, prj, {"op": "add_space", "name": "포장", "index": 0})
        self.assertEqual(out["process_spaces"], ["포장", "침지"])
        self.assertEqual([b["id"] for b in layout_hw(prj, out)["boxes"] if b["kind"] == "frame"], ["pframe:포장", "pframe:침지"])
        out = apply_edit(out, prj, {"op": "move_space", "name": "포장", "to": 2})
        self.assertEqual(out["process_spaces"], ["침지", "포장"])
        for bad in ({"op": "set_space_process", "from": "침지", "to": "없는 공정"}, {"op": "add_space", "name": "없는 공정"},
                    {"op": "add_space", "name": "침지"}, {"op": "remove_space", "name": "없는 공정"}):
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

    def test_columns_and_location_are_kept_and_checked(self):
        col = _process_collection()
        self.assertEqual(col["columns"], "process")
        self.assertNotIn("columns", normalize({"groups": []}))                   # 기본(수집 그룹별)은 적지 않는다
        col["groups"][0]["location"] = "가" * 61
        self.assertIn("60자 이내", " / ".join(validate(col, _project())))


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
        """위치 탭에서 끌어 놓으면 구성도 바꾼다(2026-11-30 사용자 요청): 다른 공정 공간에 놓으면 공정, 붙인 기기를 틀 아래에 놓으면 틀 아래
        (틀은 그대로), 다시 틀 안에 놓으면 틀 안(틀이 늘어난다). 같은 틀 안에서 옮기기만 하면 구성은 그대로다."""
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
            # 포장의 태블릿(사람 입력 g4)을 틀 아래에 놓으면 틀 아래, 틀은 늘지 않는다
            g = geo()
            tab, fr = g["manual:g4"], g["pframe:포장"]
            dy = fr["y"] + fr["h"] + 80 - tab["y"]
            r = app.hw_drop({"id": "manual:g4", "dx": 0, "dy": dy, "figure": "process"})
            self.assertTrue(r["changed"], r)
            self.assertEqual(next(x for x in app.collection()["groups"] if x["id"] == "g4").get("place"), "below")
            g2 = geo()
            self.assertAlmostEqual(g2["manual:g4"]["y"], tab["y"] + dy, delta=1)             # 놓은 자리
            self.assertLess(g2["pframe:포장"]["y"] + g2["pframe:포장"]["h"], g2["manual:g4"]["y"])   # 틀은 감싸지 않는다
            # 다시 틀 안에 놓으면 틀 안, 틀이 상자까지 늘어난다
            fr = g2["pframe:포장"]
            back = fr["y"] + fr["h"] - 40 - (g2["manual:g4"]["y"] + g2["manual:g4"]["h"] / 2)   # 가운데가 틀 안
            r = app.hw_drop({"id": "manual:g4", "dx": 0, "dy": back, "figure": "process"})
            self.assertTrue(r["changed"], r)
            self.assertNotIn("place", next(x for x in app.collection()["groups"] if x["id"] == "g4"))
            g3 = geo()
            self.assertGreaterEqual(g3["pframe:포장"]["y"] + g3["pframe:포장"]["h"], g3["manual:g4"]["y"] + g3["manual:g4"]["h"])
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
        """구성 자리: 공정별 그림은 고른 공간마다 "+ 집계 장치"·"+ 입력 장치", 끝에 공정 목록에서 공간을 더하는 "+ 공정"(2026-11-30).
        이전에는 공정 목록의 모든 공정을 열로 보였다(그룹별 그림과 섞였다)."""
        prj = _project()
        col = normalize({"upper": ["MES"], "columns": "process", "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동 시간"]}]})
        geo = layout_hw(prj, col, slots=True)
        self.assertEqual([b["name"] for b in geo["boxes"] if b["kind"] == "phead"], ["침지"])
        slots = {b["id"]: b for b in geo["boxes"] if b["kind"] == "slot"}
        self.assertEqual(slots["slot:newcol:침지"]["process"], "침지")
        self.assertIn("slot:input:침지", slots)
        self.assertEqual((slots["slot:space"]["accept"], slots["slot:space"]["label"]), ("space", "+ 공정"))
        col["process_spaces"] = ["침지", "포장"]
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
            self.assertIn("빠진 것: 2열(데이터 수집장치)에 데이터 항목이 없습니다", app.state()["checks"])
            with Image.open(io.BytesIO(app.hw_png(True))) as im:
                self.assertEqual(im.format, "PNG")
