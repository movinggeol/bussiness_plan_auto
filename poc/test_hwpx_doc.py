"""hwpx_doc 순수 함수 단위 테스트 (표준 라이브러리 unittest).

실행: python -m unittest test_hwpx_doc   (poc 폴더에서)
기대값은 풀잎라인 v5.0 사업계획서의 실제 표 값과 한글이 저장해 둔 계산 결과에서 가져왔다.
"""
import unittest

from lxml import etree

from hwpx_doc import (HP, NS, PRINT_DPI, FormulaError, Table, cell_number, clickhere_command, eval_formula, format_result,
                      norm, print_ready, recalc_table)


def grid_lookup(grid):
    return lambda r, c: cell_number(grid[r][c]) if r < len(grid) and c < len(grid[r]) else 0.0


class TestCellNumber(unittest.TestCase):
    def test_units_and_commas(self):
        self.assertEqual(cell_number("81,330천원"), 81330)
        self.assertEqual(cell_number("2개"), 2)
        self.assertEqual(cell_number("17,823,286원 "), 17823286)
        self.assertEqual(cell_number("-57,865,712"), -57865712)
        self.assertEqual(cell_number("410.246"), 410.246)
        self.assertEqual(cell_number(""), 0)
        self.assertEqual(cell_number("합계"), 0)


class TestEvalFormula(unittest.TestCase):
    # 4.3 H/W 구입비 소계 열(0부터 센 6열), 합계는 7행째(1부터 셈) =SUM(?2:?6)
    grid = [["구분", "", "", "", "", "", "소 계"]] + [["", "", "", "", "", "", v] for v in
                                                    ["19,840", "55,000", "890", "600", "5,000"]] + \
        [["합계", "", "", "", "", "", "81,330천원"]]

    def test_sum_current_column(self):
        self.assertEqual(eval_formula("=SUM(?2:?6)", grid_lookup(self.grid), 6, 6), 81330)

    def test_cell_refs_and_arithmetic(self):
        g = [["", "10"], ["", "2,000"], ["", "3"]]
        self.assertEqual(eval_formula("=B1+B2", grid_lookup(g), 2, 1), 2010)
        self.assertEqual(eval_formula("=B2*B3-B1", grid_lookup(g), 2, 1), 5990)
        self.assertEqual(eval_formula("=(B1+B2)/B3", grid_lookup(g), 2, 1), 670)

    def test_functions(self):
        g = [["4"], ["6"], ["8"]]
        self.assertEqual(eval_formula("=AVG(A1:A3)", grid_lookup(g), 0, 0), 6)
        self.assertEqual(eval_formula("=MAX(A1:A3)", grid_lookup(g), 0, 0), 8)
        self.assertEqual(eval_formula("=PRODUCT(A1,A2)", grid_lookup(g), 0, 0), 24)

    def test_direction_skips_text_cells(self):
        # 광스틸 V5.0 의 4.3 소계 "=PRODUCT(LEFT)": 왼쪽의 구분·품명·규격 칸(글자)은 빼고 단가 × 수량("2개")만 곱한다.
        # 글자 칸을 0 으로 넣으면 0 이 되어, 대조는 거짓 차이를 내고 반영은 소계를 0 으로 썼다(2026-11-23)
        from hwpx_doc import is_number_cell
        row = ["자동화 설비", "오토프론트게이지", "1) 정밀도: 0.01 m/m", "45,660", "2개", ""]
        at = lambda r, c: cell_number(row[c]) if is_number_cell(row[c]) else None      # noqa: E731
        self.assertEqual(eval_formula("=PRODUCT(LEFT)", at, 0, 5, (1, 6)), 91320)
        self.assertEqual(eval_formula("=SUM(LEFT)", at, 0, 5, (1, 6)), 45662)
        self.assertEqual(eval_formula("=A1+D1", at, 0, 5, (1, 6)), 45660)             # 셀 참조에서는 글자 칸을 0 으로 본다
        self.assertEqual([is_number_cell(x) for x in ("45,660", "2개", "62,280천원", "-1.5%", "", "65“ UHD TV", "1) 정밀도", "합계")],
                         [True, True, True, True, False, False, False, False])

    def test_direction_arguments(self):
        """한글의 방향 인자(정부일반형 양식의 =SUM(ABOVE)): 같은 열의 위·아래, 같은 행의 왼쪽·오른쪽 칸 전부."""
        g = [["단가", "1"], ["2", "3"], ["4", "5"], ["", ""]]
        self.assertEqual(eval_formula("=SUM(ABOVE)", grid_lookup(g), 3, 1, (4, 2)), 9)     # 머리글 글자는 0으로 본다
        self.assertEqual(eval_formula("=SUM(BELOW)", grid_lookup(g), 0, 0, (4, 2)), 6)
        self.assertEqual(eval_formula("=sum(left)+1", grid_lookup(g), 2, 1, (4, 2)), 5)
        self.assertEqual(eval_formula("=SUM(RIGHT)", grid_lookup(g), 1, 0, (4, 2)), 3)
        with self.assertRaises(FormulaError):                                           # 표 크기 없이 방향 인자는 계산하지 않는다
            eval_formula("=SUM(ABOVE)", grid_lookup(g), 3, 1)


class TestFormatResult(unittest.TestCase):
    def test_comma_format(self):
        self.assertEqual(format_result(381000, "%g,"), "381,000")
        self.assertEqual(format_result(410.246, "%g,"), "410.246")
        self.assertEqual(format_result(-57865712, "%g,"), "-57,865,712")
        self.assertEqual(format_result(7, "%g,"), "7")
        self.assertEqual(format_result(1.5, "%.2f"), "1.50")


class TestNormAndCommand(unittest.TestCase):
    def test_norm_ignores_spaces(self):
        self.assertEqual(norm("식품 물성 측정기"), norm("식품물성측정기"))
        self.assertEqual(norm("데이터 수집 장치"), norm("데이터 수집장치"))

    def test_clickhere_command_matches_hangul(self):
        # 한글 2024 가 CreateField("click here", "eq memo", ...) 로 만든 값
        self.assertEqual(clickhere_command("click here", "eq memo"),
                         "Clickhere:set:60:Direction:wstring:10:click here HelpState:wstring:7:eq memo  ")


def _make_table(values, formula_row, formula):
    """한 열짜리 표 XML 을 만든다. formula_row 셀에 계산식 필드를 넣는다."""
    tbl = etree.Element(HP + "tbl", rowCnt=str(len(values)), colCnt="1", nsmap={"hp": NS["hp"]})
    for r, v in enumerate(values):
        tr = etree.SubElement(tbl, HP + "tr")
        tc = etree.SubElement(tr, HP + "tc")
        sub = etree.SubElement(tc, HP + "subList")
        p = etree.SubElement(sub, HP + "p")
        run = etree.SubElement(p, HP + "run")
        if r == formula_row:
            ctrl = etree.SubElement(run, HP + "ctrl")
            fb = etree.SubElement(ctrl, HP + "fieldBegin", id="1", type="FORMULA", dirty="0")
            prm = etree.SubElement(fb, HP + "parameters")
            for k, val in (("Command", f"{formula}??%g,;;{v}"), ("Formula", formula),
                           ("ResultFormat", "%g,"), ("LastResult", v)):
                etree.SubElement(prm, HP + "stringParam", name=k).text = val
            etree.SubElement(run, HP + "t").text = v
            ctrl2 = etree.SubElement(run, HP + "ctrl")
            etree.SubElement(ctrl2, HP + "fieldEnd", beginIDRef="1")
        else:
            etree.SubElement(run, HP + "t").text = v
        etree.SubElement(tc, HP + "cellAddr", colAddr="0", rowAddr=str(r))
        etree.SubElement(tc, HP + "cellSpan", colSpan="1", rowSpan="1")
    return Table(tbl)


class TestRecalcTable(unittest.TestCase):
    def test_recalc_updates_stale_total(self):
        # 데이터 수집장치 소계를 5,000 -> 7,500 으로 바꿨는데 합계가 81,330 으로 남은 상황
        t = _make_table(["19,840", "55,000", "890", "600", "7,500", "81,330"], 5, "=SUM(?1:?5)")
        report = recalc_table(t)
        self.assertEqual(report[0]["new"], "83,830")
        self.assertEqual(recalc_table(t, apply=False), [])  # 반영 후에는 어긋남이 없어야 한다

    def test_check_mode_reports_manual_override(self):
        # 표시값을 사람이 직접 고친 경우(4.2 표 사례): apply=False 로 감지만 한다
        t = _make_table(["10", "20", "31"], 2, "=SUM(?1:?2)")
        report = recalc_table(t, apply=False)
        self.assertEqual((report[0]["shown"], report[0]["new"]), ("31", "30"))
        self.assertEqual(t.cells()[2].text, "31")  # 문서는 바뀌지 않는다


class TestPrintReady(unittest.TestCase):
    """회귀(2026-11-25): 한글의 PDF 저장은 그림을 '문서에 놓인 크기 x 그림 파일에 적힌 해상도'의 화소로 다시 만든다. 해상도 정보가
    없는 PNG·BMP 는 96dpi 로 보아, 2000px 로 그린 HW 구성도가 PDF 에서 563px 로 줄어 그림 안 글자를 읽을 수 없었다."""

    @staticmethod
    def _file(fmt: str, **kw) -> bytes:
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (40, 30), "#336699").save(buf, fmt, **kw)
        return buf.getvalue()

    def test_dpi_is_written_and_pixels_kept(self):
        import io
        from PIL import Image
        for fmt in ("PNG", "BMP", "JPEG"):
            raw = self._file(fmt)
            out = print_ready(raw)
            with Image.open(io.BytesIO(raw)) as a, Image.open(io.BytesIO(out)) as b:
                self.assertEqual(a.convert("RGB").tobytes(), b.convert("RGB").tobytes(), fmt)      # 화소는 그대로
                self.assertEqual([round(v) for v in b.info["dpi"]], [PRINT_DPI, PRINT_DPI], fmt)   # 해상도 정보만 적는다
            self.assertEqual(print_ready(out), out, fmt)                                           # 두 번 적용해도 같다

    def test_existing_dpi_is_replaced_and_unknown_kept(self):
        import io
        from PIL import Image
        out = print_ready(self._file("PNG", dpi=(96, 96)))
        self.assertEqual(out.count(b"pHYs"), 1)
        with Image.open(io.BytesIO(out)) as im:
            self.assertEqual(round(im.info["dpi"][0]), PRINT_DPI)
        self.assertEqual(print_ready(b"not a picture"), b"not a picture")
        self.assertEqual(print_ready(b""), b"")

    def test_document_pictures_get_dpi(self):
        """문서에 넣는 그림(바꾸기 replace_bin, 새로 넣기 _add_png)에 해상도 정보가 적힌다."""
        import io
        from PIL import Image
        from hwpx_doc import HwpxDoc
        doc = HwpxDoc.__new__(HwpxDoc)
        doc.data = {"BinData/image1.png": b"old"}
        doc.replace_bin("BinData/image1.png", self._file("PNG"))
        with Image.open(io.BytesIO(doc.data["BinData/image1.png"])) as im:
            self.assertEqual(round(im.info["dpi"][0]), PRINT_DPI)
        with self.assertRaises(KeyError):
            doc.replace_bin("BinData/none.png", b"")


if __name__ == "__main__":
    unittest.main()
