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
        """집계 장치·입력 장치·사무실 기기 이름 뒤 수량(" x2", 2026-11-24 사용자 요청): 그림에 상자 하나로만 나올 때만 붙인다."""
        from hw_diagram import qty_mark
        prj, col = _project(), _collection()
        geo = layout_hw(prj, col)
        self.assertEqual(qty_mark(prj, _box(geo, "group:g1/collector"), geo["boxes"]), "")    # 데이터 수집장치 2대가 그룹 둘에 나뉨
        self.assertEqual(qty_mark(prj, _box(geo, "group:g1/input:0"), geo["boxes"]), " x2")   # POP 2대, 상자 하나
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

    def test_space_without_process_has_no_band_and_bus_runs_inside(self):
        """공정을 넣지 않은 공간은 공정명 띠 없이 그린다(2026-11-26 사용자 요청: 이전에는 '기타' 띠가 붙었다. 풀잎라인 v5.0 2.1).
        집계 선은 공간 틀 안 위쪽을 지나고, 띠는 상위 시스템과 겹치지 않는다(Figma HW구성도_양식)."""
        from hw_diagram import BAND_H
        col = _process_collection()
        col["groups"][3]["process"] = ""                                          # 포장 그룹을 공정 없는 공간으로
        geo = layout_hw(_project(), col)
        free = _box(geo, "pframe:기타")
        self.assertEqual(free["name"], "공정 없는 영역")
        self.assertEqual(free["process"], "")
        self.assertFalse(any(b["id"] == "pframe:기타/head" for b in geo["boxes"]))
        head, frame = _box(geo, "pframe:침지/head"), _box(geo, "pframe:침지")
        self.assertEqual(head["name"], "침지")
        self.assertEqual(frame["process"], "침지")
        bus = [ln for ln in geo["lines"] if ln["dash"] and len(ln["pts"]) == 2 and ln["pts"][0][1] == ln["pts"][1][1]
               and ln["pts"][0][0] < frame["x"] + frame["w"] / 2 < ln["pts"][1][0]]
        self.assertTrue(bus and frame["y"] < bus[0]["pts"][0][1] < frame["y"] + 60)
        upper = _box(geo, "upper:0")
        self.assertGreaterEqual(head["y"], upper["y"] + upper["h"] + 20)
        self.assertEqual(head["h"], BAND_H)
        scr = geometry_for_screen(_project(), col)                              # 화면의 "공정:" 단추가 공간의 공정을 읽는다
        self.assertEqual({b["id"]: b.get("process") for b in scr["boxes"] if b["kind"] == "frame"},
                         {"pframe:침지": "침지", "pframe:기타": ""})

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
        col["per_row"] = 2                                                       # 침지(2칸) 한 줄, 다음 줄에 포장·공정0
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
        """공간 하나의 공정을 바꾸거나 뺀다(set_space_process): 그 공간의 수집 그룹이 모두 옮겨진다. 목록에 없는 공정은 거부한다."""
        from collection import CollectionError, apply_edit
        prj, col = _project(), _process_collection()
        out = apply_edit(col, prj, {"op": "set_space_process", "from": "침지", "to": ""})
        self.assertEqual([g["process"] for g in out["groups"]], ["", "", "", "포장"])
        self.assertIn("pframe:기타", [b["id"] for b in layout_hw(prj, out)["boxes"]])
        back = apply_edit(out, prj, {"op": "set_space_process", "from": "", "to": "포장"})
        self.assertEqual({g["process"] for g in back["groups"]}, {"포장"})        # 같은 공정의 공간과 합쳐진다
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_space_process", "from": "침지", "to": "없는 공정"})
        with self.assertRaises(CollectionError):
            apply_edit(col, prj, {"op": "set_space_process", "from": "", "to": "포장"})   # 공정 없는 공간이 없다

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

    def test_many_columns_wrap_into_rows(self):
        prj = _project()
        prj.processes = ["침지", "포장"] + [f"공정{i}" for i in range(6)]
        geo = layout_hw(prj, _process_collection(n_extra=6))                     # 침지(사슬 둘, 2칸)·포장 + 6 공정 = 8 열, 9 칸
        frames = [b for b in geo["boxes"] if b["kind"] == "frame"]
        tops = sorted({round(b["y"]) for b in frames})
        self.assertEqual(len(tops), 3)                                          # 4칸씩 세 줄
        self.assertEqual([b["id"] for b in frames if round(b["y"]) == tops[0]], ["pframe:침지", "pframe:포장", "pframe:공정0"])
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

    def test_process_columns_show_every_process_with_slots(self):
        prj = _project()
        col = normalize({"upper": ["MES"], "columns": "process", "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "process": "침지", "targets": ["feeder"], "data": ["가동 시간"]}]})
        geo = layout_hw(prj, col, slots=True)
        heads = [b["name"] for b in geo["boxes"] if b["kind"] == "phead"]
        self.assertEqual(heads, ["침지", "포장"])                                 # 아직 그룹이 없는 공정도 열로 보인다
        slots = {b["id"]: b for b in geo["boxes"] if b["kind"] == "slot"}
        for p in ("침지", "포장"):
            self.assertEqual(slots[f"slot:newcol:{p}"]["process"], p)
            self.assertIn(f"slot:input:{p}", slots)
        self.assertEqual([b["name"] for b in layout_hw(prj, col)["boxes"] if b["kind"] == "phead"], ["침지"])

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
