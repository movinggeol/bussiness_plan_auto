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
from hw_diagram import geometry_for_screen, layout_hw, load_offsets, render, save_offsets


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
        self.assertTrue(any(ln["pts"][-1] == (hx, head["y"]) for ln in moved["lines"]))   # 선이 옮긴 집계 장치에 닿는다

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
