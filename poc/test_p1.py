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
        m = NAME_MODEL_RE.match("스마트 충진기\n(Q-PK-OP-0010")                  # 견적서에서 닫는 괄호가 빠진 경우(담꽃 견적서)
        self.assertEqual((m.group(1), m.group(2)), ("스마트 충진기", "Q-PK-OP-0010"))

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


class TestQuoteFixes(unittest.TestCase):
    """H/W 견적서(엑셀)에서 기준정보와 다른 곳을 행 번호와 함께 알린다(견적서는 고치지 않는다)."""

    def test_reports_rows_to_fix(self):
        import json
        import openpyxl
        from equipment import quote_fixes
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "견적"
            ws.append(["견적서"])
            ws.append(["순번", "모델명(품명)", "내용(사양)", "단가", "수량", "단위", "금액"])
            ws.append([1, "투입기\n(Q-EC-1)", "-", 1000, 2, "EA", 2000])        # 3행: 수량이 다르다(품명 끝 괄호는 모델 코드)
            ws.append([2, "측정기", "-", 500, 1, "EA", 500])                     # 4행: 단가가 다르다
            ws.append([3, "삭제기", "-", 10, 1, "EA", 10])                       # 5행: 기준정보에 없다
            ws.append([4, "보유기", "-", 70, 1, "EA", 70])                       # 6행: 신규 수량이 없다
            ws.append([5, "바코드스캐너", "-", 30, 1, "EA", 30])                 # 7행: 화면에서 띄어쓰기만 바꿨다(알리지 않는다)
            ws.append([6, "HMI 15인치", "-", 40, 1, "EA", 40])                   # 8행: 화면에서 명칭을 바꿨다
            ws.append(["합계"])
            wb.save(pdir / "q.xlsx")
            (pdir / "overrides.json").write_text(json.dumps({"quotes": [{"file": "q.xlsx", "sheet": "견적"}]}), encoding="utf-8")
            prj = Project("c", "b", ["가"], [
                Equipment("a", "투입기", unit_price=1000, qty_new={"가": 3}),
                Equipment("b", "측정 기", unit_price=600, qty_new={"가": 1}),        # 띄어쓰기만 달라도 같은 설비
                Equipment("c", "신규기", unit_price=90, qty_new={"가": 1}),
                Equipment("d", "보유기", unit_price=70, qty_existing={"가": 1}),
                Equipment("f", "바코드 스캐너", unit_price=30, qty_new={"가": 1}, quote_name="바코드스캐너"),
                Equipment("g", "터치 패널", unit_price=40, qty_new={"가": 1}, quote_name="HMI 15인치"),
                Equipment("e", "VPN", unit_price=5, qty_new={"가": 1}, cost_type="NW")])   # N/W 는 견적서와 대조하지 않는다
            got = quote_fixes(pdir, prj)
        self.assertEqual(got, [
            "q.xlsx / 견적 3행 '투입기': 수량 2 -> 3",
            "q.xlsx / 견적 4행 '측정기': 단가 500원 -> 600원",
            "'신규기'이(가) 견적서에 없습니다. 견적서에 행을 추가해야 합니다(신규 1대, 단가 90원)",
            "q.xlsx / 견적 6행 '보유기': 수량 1 -> 0. 신규 수량이 없으므로 행을 삭제해야 합니다",
            "q.xlsx / 견적 8행 'HMI 15인치': 명칭 -> '터치 패널'",
            "q.xlsx / 견적 5행 '삭제기': 기준정보에 없는 설비입니다(삭제한 설비). 견적서에서 행을 삭제해야 합니다"])

    def test_no_quotes_no_notes(self):
        import json
        from equipment import quote_fixes
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(quote_fixes(tmp, Project("c", "b", [], [])), [])
            # 견적서 목록이 빈 고객사(화면에서 설비를 직접 넣음): 설비마다 "견적서에 없습니다"를 내지 않는다(2026-11-27 2027 양식 시험)
            (Path(tmp) / "overrides.json").write_text(json.dumps({"quotes": []}), encoding="utf-8")
            prj = Project("c", "b", ["가"], [Equipment("a", "투입기", unit_price=1000, qty_new={"가": 3})])
            self.assertEqual(quote_fixes(tmp, prj), [])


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
