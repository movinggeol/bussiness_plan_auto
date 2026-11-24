"""2.8 표준연계 그림(standard_diagram.py) 테스트.

실행: python -m unittest test_standard_diagram   (poc 폴더에서)
"""
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import standard_diagram
from collection import normalize
from equipment import Equipment, Project, is_red
from standard_diagram import ARROW, caption, layout_standard, render, standard_groups, standard_upper


def _project(base: Path | None = None) -> Project:
    eq = [Equipment("feeder", "콩 자동 투입기", qty_new={"침지": 1}),
          Equipment("tester", "식품 물성 측정기", qty_new={"침지": 1}),
          Equipment("gw", "데이터 수집장치", qty_new={"침지": 2})]
    prj = Project("c", "b", ["침지"], eq)
    prj.base_dir = base
    return prj


def _collection(prj: Project, opc=("g1",)) -> dict:
    groups = [{"id": "g1", "collector": "gw", "kind": "new", "targets": ["feeder"], "standard": "OPC-UA" if "g1" in opc else ""},
              {"id": "g2", "collector": "gw", "kind": "new", "targets": ["tester", "침지조"], "standard": "OPC-UA" if "g2" in opc else ""},
              {"id": "g3", "collector": "gw", "kind": "new", "targets": ["침지조"], "standard": ""}]
    return normalize({"upper": ["AI Server", "MES", "Edge PC"], "groups": groups})


class TestStandardDiagram(unittest.TestCase):
    def test_no_standard_group_draws_nothing(self):
        prj = _project()
        col = _collection(prj, opc=())
        self.assertEqual(standard_groups(col), [])
        self.assertIsNone(layout_standard(prj, col))
        self.assertIsNone(render(prj, col))

    def test_single_group_is_one_vertical_chain(self):
        """양식(표준연계.pptx): 상위 시스템 <- HUB <- OPC-UA 게이트웨이 <- 설비. 화살표는 모두 위를 가리킨다."""
        prj = _project()
        col = _collection(prj)
        geo = layout_standard(prj, col)
        self.assertEqual(standard_upper(col), "MES")                            # 이름에 MES 가 든 상위 시스템
        self.assertEqual(geo["upper"]["name"], "MES")
        c, = geo["columns"]
        self.assertEqual(c["caption"], "콩 자동 투입기 및 데이터 수집장치")      # 기준정보 표기
        self.assertEqual([p["ref"] for p in c["pics"]], ["feeder", "gw"])
        ys = [geo["upper"]["y"], geo["hub"]["y"], c["gateway"]["y"], c["pics"][0]["y"]]
        self.assertEqual(ys, sorted(ys))                                        # 위에서 아래 순서
        self.assertEqual(len(geo["lines"]), 3)
        for ln in geo["lines"]:
            self.assertEqual((ln["color"], ln["arrow"], ln["dash"]), (ARROW, "end", False))
            self.assertEqual(ln["pts"][0][0], ln["pts"][-1][0])                  # 곧은 세로선
            self.assertLess(ln["pts"][-1][1], ln["pts"][0][1])                   # 촉이 위쪽
        self.assertEqual(geo["lines"][0]["pts"][-1][1], geo["upper"]["y"] + geo["upper"]["h"])

    def test_groups_side_by_side_join_under_hub(self):
        prj = _project()
        geo = layout_standard(prj, _collection(prj, opc=("g1", "g2")))
        a, b = geo["columns"]
        self.assertLess(a["gateway"]["x"] + a["gateway"]["w"], b["gateway"]["x"])
        self.assertEqual(a["gateway"]["y"], b["gateway"]["y"])
        self.assertEqual(b["caption"], "식품 물성 측정기, 침지조 및 데이터 수집장치")   # 자유 글자 설비도 그대로 적는다
        self.assertEqual(len(b["pics"]), 3)
        hub_x = geo["hub"]["x"] + geo["hub"]["w"] / 2
        joins = [ln for ln in geo["lines"] if len(ln["pts"]) == 3]
        self.assertEqual([ln["pts"][-1][0] for ln in joins], [hub_x, hub_x])    # 열마다 HUB 아래 한 점으로 모인다
        into_hub = [ln for ln in geo["lines"] if ln.get("arrow") and ln["pts"][-1] == (hub_x, geo["hub"]["y"] + geo["hub"]["h"])]
        self.assertEqual(len(into_hub), 1)
        self.assertLessEqual(max(p["x"] + p["w"] for c in geo["columns"] for p in c["pics"]), geo["w"])

    def test_render_has_no_red_and_works_without_hub_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGB", (60, 80), "#707070").save(Path(tmp) / "gw.png")
            prj = _project(Path(tmp))
            prj.find("데이터 수집장치").image = "gw.png"
            col = _collection(prj, opc=("g1", "g2"))
            im = render(prj, col)
            geo = layout_standard(prj, col)
            self.assertEqual(im.size, (geo["w"], geo["h"]))
            colors = set(im.resize((im.width // 4, im.height // 4)).getdata())
            self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in colors))
            hub = geo["hub"]
            center = (round(hub["x"] + hub["w"] / 2), round(hub["y"] + hub["h"] - 20))
            self.assertNotEqual(im.getpixel(center), (255, 255, 255))            # HUB 아이콘
            old = standard_diagram.HUB_ICON
            standard_diagram.HUB_ICON = Path(tmp) / "없음.png"                  # 아이콘 파일이 없어도 그린다(빈 상자와 이름)
            try:
                self.assertEqual(render(prj, col).size, im.size)
            finally:
                standard_diagram.HUB_ICON = old

    def test_bundled_hub_icon_has_no_red(self):
        with Image.open(standard_diagram.HUB_ICON) as im:
            colors = set(im.convert("RGB").getdata())
        self.assertFalse(any(is_red("#%02X%02X%02X" % c) for c in colors))

    def test_caption_without_targets(self):
        prj = _project()
        self.assertEqual(caption(prj, {"targets": [], "collector": "gw"}), "데이터 수집장치")


if __name__ == "__main__":
    unittest.main()
