"""P1(설비 마스터·점검기·범례) 단위 테스트.

실행: python -m unittest test_p1   (poc 폴더에서)
"""
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from checker import SUPPLIER_WRONG_RE, _spec_diff
from equipment import EXISTING_COLOR, NEW_COLORS, NAME_MODEL_RE, Equipment, Project, money
from legend import render_legend


class TestEquipment(unittest.TestCase):
    def test_qty_label(self):
        self.assertEqual(Equipment("a", "x", qty_new={"침지": 2}, qty_existing={"침지": 1}).qty_label(), "2(1)")
        self.assertEqual(Equipment("a", "x", qty_existing={"사무실": 1}).qty_label(), "(1)")
        self.assertEqual(Equipment("a", "x", qty_new={"침지": 1}).qty_label(), "1")

    def test_amount_excludes_existing(self):
        e = Equipment("a", "데이터 수집장치", unit_price=2_500_000, qty_new={"침지": 2}, qty_existing={"침지": 1})
        self.assertEqual(e.amount, 5_000_000)

    def test_money_units(self):
        # 풀잎라인 v5: 2.2 만원, 4.3 천원, 1.6 백만원
        self.assertEqual(money(2_500_000, "만원"), "250")
        self.assertEqual(money(19_840_000, "만원"), "1,984")
        self.assertEqual(money(81_330_000, "천원"), "81,330")
        self.assertEqual(money(19_840_000, "백만원", 2), "19.84")
        self.assertEqual(money(890_000, "백만원", 2), "0.89")
        self.assertEqual(money(600_000, "백만원", 2), "0.6")

    def test_name_model_split(self):
        m = NAME_MODEL_RE.match("콩 자동 투입기 (Q-EC-IP-0002)")
        self.assertEqual((m.group(1), m.group(2)), ("콩 자동 투입기", "Q-EC-IP-0002"))
        self.assertIsNone(NAME_MODEL_RE.match("관제모니터"))
        self.assertIsNone(NAME_MODEL_RE.match("태블릿 PC (갤럭시탭 A11 플러스)"))  # 괄호 안이 코드가 아님

    def test_no_red_in_palette(self):
        for hex_color in list(NEW_COLORS.values()) + [EXISTING_COLOR]:
            r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
            self.assertFalse(r > 180 and g < 90 and b < 90, f"빨간색 계열 사용 금지: {hex_color}")


class TestChecker(unittest.TestCase):
    def test_spec_ignores_spaces_and_bullets(self):
        self.assertIsNone(_spec_diff("-전원: 220V\n주요구성: PLC", "-전원: 220V - 주요구성: PLC"))

    def test_spec_model_change_detected(self):
        diff = _spec_diff("-게이트웨이: cMT-FHDX-820", "- 게이트웨이 : cMT-G02X")
        self.assertIn("cMT-FHDX-820", diff)
        self.assertIn("cMT-G02X", diff)

    def test_spec_wording_change_detected(self):
        self.assertIn("케이스", _spec_diff("갤럭시탭 A11 Plus", "갤럭시탭 A11 Plus / 케이스(거치대) 포함"))

    def test_supplier_rule(self):
        for bad in ("(주)큐이노텍", "㈜큐이노텍", "(주) 큐이노텍", "큐이노텍(주)"):
            self.assertIsNotNone(SUPPLIER_WRONG_RE.search(bad), bad)
        self.assertIsNone(SUPPLIER_WRONG_RE.search("주식회사 큐이노텍"))


class TestLegend(unittest.TestCase):
    def test_render_size_and_order(self):
        prj = Project("테스트", "사업", ["침지", "사무실"], [
            Equipment("pc", "PC", qty_existing={"사무실": 1}),
            Equipment("c", "데이터 수집장치", qty_new={"침지": 2}, qty_existing={"침지": 1}),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "legend.png"
            names = render_legend(prj, str(out), new_color="주황", size=(750, 646))
            with Image.open(out) as im:
                self.assertEqual(im.size, (750, 646))
        self.assertEqual(names, ["PC", "데이터 수집장치"])  # 신규·기존 구분 없이 기준정보 순서(2026-11-20 사용자 결정)


if __name__ == "__main__":
    unittest.main()
