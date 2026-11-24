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
            parts = [b for b in geometry_for_screen(prj, col)["boxes"] if b.get("parent") == "group:g1/collector"]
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
        self.assertAlmostEqual(head["w"], frame["w"] - 28)                      # 공정명 띠가 틀 너비 전체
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
            self.assertEqual(json.loads((pdir / "hw_layout.json").read_text(encoding="utf-8")), {"boxes": {"frame:g2": {"dx": 0, "dy": 50}}})
            self.assertFalse(app.save_hw_layout({"boxes": {"frame:g2": {"dx": "a", "dy": 0}}})["ok"])
            self.assertTrue(app.render_hw_file()["ok"])
            with Image.open(io.BytesIO(app.hw_png())) as im:
                self.assertEqual(im.format, "PNG")


if __name__ == "__main__":
    unittest.main()
