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


def _png(size) -> bytes:
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, "white").save(buf, format="PNG")
    return buf.getvalue()


def _pic(w: int, h: int, clip_top: int = 0, inline: bool = True, dim=(56280, 48480)) -> str:
    """같은 그림 파일(image1)을 쓰는 그림 틀. 옮김·배율 값은 풀잎라인 v5.0 2.7.1 범례 틀에서 가져왔다."""
    return (f'<hp:pic id="1" zOrder="1"><hp:offset x="4294948642" y="4294961152"/>'
            f'<hp:orgSz width="45000" height="38760"/><hp:curSz width="{w}" height="{h}"/>'
            f'<hp:rotationInfo angle="0" centerX="{w // 2}" centerY="{h // 2}" rotateimage="1"/>'
            '<hp:renderingInfo><hc:transMatrix e1="1" e2="0" e3="-18654" e4="0" e5="1" e6="-6144"/>'
            '<hc:scaMatrix e1="0.528444" e2="0" e3="18654" e4="0" e5="0.500206" e6="6144"/>'
            '<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
            '<hc:img binaryItemIDRef="image1"/>'
            '<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="45000" y="0"/><hc:pt2 x="45000" y="38760"/>'
            '<hc:pt3 x="0" y="38760"/></hp:imgRect>'
            f'<hp:imgClip left="0" right="{dim[0]}" top="{clip_top}" bottom="{dim[1]}"/>'
            f'<hp:imgDim dimwidth="{dim[0]}" dimheight="{dim[1]}"/>'
            f'<hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" heightRelTo="ABSOLUTE" protect="0"/>'
            f'<hp:pos treatAsChar="{int(inline)}" vertRelTo="PARA" horzRelTo="PARA"/></hp:pic>')


def _pic_doc(tmp: str, body: list[str]):
    """그림 틀(body: 문단마다 그림 하나, "cell:" 로 시작하면 표 칸 안, "text:" 로 시작하면 글자 문단)만 든 작은 HWPX 를 만들어 연다."""
    import zipfile
    from pathlib import Path
    from hwpx_doc import HwpxDoc
    paras = []
    for pic in body:
        if pic.startswith("text:"):
            paras.append(f'<hp:p><hp:run><hp:t>{pic[5:]}</hp:t></hp:run></hp:p>')
            continue
        if pic.startswith("cell:"):
            pic = (f'<hp:tbl><hp:tr><hp:tc><hp:subList><hp:p><hp:run>{pic[5:]}</hp:run><hp:linesegarray/></hp:p>'
                   '</hp:subList></hp:tc></hp:tr></hp:tbl>')
        paras.append(f'<hp:p><hp:run>{pic}</hp:run><hp:linesegarray/></hp:p>')
    sec = (f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="{NS["hp"]}" '
           f'xmlns:hc="{NS["hc"]}">{"".join(paras)}</hs:sec>')
    hpf = (f'<opf:package xmlns:opf="{NS["opf"]}"><opf:manifest><opf:item id="image1" href="BinData/image1.png" '
           'media-type="image/png" isEmbeded="1"/></opf:manifest></opf:package>')
    path = Path(tmp) / "pic.hwpx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Contents/content.hpf", hpf)
        z.writestr("Contents/section0.xml", sec)
        z.writestr("BinData/image1.png", _png((750, 611)))
    return HwpxDoc(str(path))


class TestSlotPicture(unittest.TestCase):
    """자동 생성 그림의 자리 찾기(HwpxDoc.slot_picture)."""

    def test_small_strip_before_drawing_is_not_the_slot(self):
        """회귀(2026-12-04 담꽃 v3.1): 2.3 절의 도면 그림(40633x37623) 앞에 색 안내 띠(15907x2930)가 있으면 띠를 설치 위치도 자리로
        골라, 도면을 띠 크기로 줄여 넣고 도면 그림은 그대로 두었다. 절에서 가장 큰 그림보다 많이 작은 그림은 자리로 쓰지 않는다."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            doc = _pic_doc(tmp, ["text:2.3 주요 장비 설치 위치도", _pic(15907, 2930), _pic(40633, 37623), "text:2.4 다음 절"])
            strip, drawing = (p for p, *_ in doc.pictures())
            hit = doc.slot_picture("bpa:layout", "주요 장비 설치 위치도", 0)
            self.assertIs(hit[0], drawing)
            self.assertEqual(hit[4], "위치")

    def test_only_picture_is_used_even_if_small(self):
        """절의 그림이 작은 것 하나뿐이면 그것을 쓴다(작다는 것은 같은 절의 가장 큰 그림에 견준다)."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            doc = _pic_doc(tmp, ["text:2.3 주요 장비 설치 위치도", _pic(15907, 2930)])
            self.assertIs(doc.slot_picture("bpa:layout", "주요 장비 설치 위치도", 0)[0], doc.pictures()[0][0])


class TestFitFrames(unittest.TestCase):
    """그림 파일을 바꾸면 그 파일을 쓰는 그림 틀을 새 그림에 맞춘다(HwpxDoc.fit_frames, replace_bin 이 부른다)."""

    @staticmethod
    def _frame(pic):
        clip = pic.find("hp:imgClip", NS)
        return (int(pic.find("hp:sz", NS).get("width")), int(pic.find("hp:sz", NS).get("height")),
                tuple(int(clip.get(k)) for k in ("left", "top", "right", "bottom")))

    def test_cropped_copy_shows_whole_picture_in_its_frame(self):
        """회귀(2026-11-30 풀잎라인 v5.0 한글 PDF 확인): 2.7.1 범례는 2.3 범례와 같은 그림 파일을 쓰고 위쪽을 잘라 보이게(top 2592)
        해 두었다. 범례를 다시 그리면 그림 위쪽 끝의 '범례' 제목이 잘렸다. 잘라 보이기를 없애고 원래 틀 안에 비율대로 넣는다."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            doc = _pic_doc(tmp, [_pic(29287, 25226, dim=(56250, 48450)), _pic(23780, 19388, clip_top=2592)])
            main, copy_ = (p for p, *_ in doc.pictures())
            before = etree.tostring(main)
            fitted = doc.replace_bin("BinData/image1.png", _png((750, 646)))
            self.assertEqual(fitted, [copy_])
            self.assertEqual(etree.tostring(main), before)            # 잘라 보이기가 없고 비율이 같은 틀은 그대로
            w, h, clip = self._frame(copy_)
            self.assertEqual(clip, (0, 0, 750 * 75, 646 * 75))      # 그림 전체가 보인다
            self.assertAlmostEqual(h / w, 646 / 750, places=3)        # 그림 비율
            self.assertEqual(h, 19388)                                # 원래 틀 안(높이에 맞춰 너비가 조금 준다)
            self.assertLess(w, 23780)
            self.assertEqual({copy_.find("hp:offset", NS).get(k) for k in ("x", "y")}, {"0"})
            self.assertEqual({m.get("e3") for m in copy_.find("hp:renderingInfo", NS)}, {"0"})
            self.assertIsNone(next(copy_.iterancestors(HP + "p")).find("hp:linesegarray", NS))

    def test_too_small_keeps_width_and_grows_height(self):
        """틀 안에 비율대로 넣으면 원래 너비의 FIT_MIN 배보다 작아지는 그림: 본문 그림은 너비를 두고 높이를 늘린다(자리가 모자라면
        한글이 다음 쪽으로 넘긴다). 표 칸 안의 그림과 글 위에 놓인 그림은 틀 안에만 넣는다."""
        import tempfile
        from hwpx_doc import FIT_MIN
        with tempfile.TemporaryDirectory() as tmp:
            wide = _pic(30000, 15000)
            doc = _pic_doc(tmp, [wide, "cell:" + wide, _pic(30000, 15000, inline=False)])
            body, cell, floating = (p for p, *_ in doc.pictures())
            self.assertEqual(len(doc.replace_bin("BinData/image1.png", _png((750, 646)))), 3)
            fit_w = int(15000 * 750 / 646)
            self.assertLess(fit_w, 30000 * FIT_MIN)
            w, h, _ = self._frame(body)
            self.assertEqual((w, h), (30000, round(30000 * 646 / 750)))
            for pic in (cell, floating):
                w, h, _ = self._frame(pic)
                self.assertEqual(w, fit_w)
                self.assertLessEqual(h, 15000)

    def test_not_a_picture_leaves_frames(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            doc = _pic_doc(tmp, [_pic(23780, 19388, clip_top=2592)])
            self.assertEqual(doc.replace_bin("BinData/image1.png", b"not a picture"), [])
            self.assertEqual(self._frame(doc.pictures()[0][0])[2], (0, 2592, 56280, 48480))


def _page_doc(tmp: str, landscape: str | None):
    """쪽 설정(A4, 수정전후 대비표 양식의 여백) 하나만 든 작은 HWPX. landscape 가 None 이면 쪽 설정을 넣지 않는다."""
    import zipfile
    from pathlib import Path
    from hwpx_doc import HwpxDoc
    page = ("" if landscape is None else
            f'<hp:p><hp:run><hp:secPr><hp:pagePr landscape="{landscape}" width="59528" height="84188" gutterType="LEFT_ONLY">'
            '<hp:margin header="4251" footer="4251" gutter="0" left="5669" right="5669" top="2834" bottom="2834"/>'
            '</hp:pagePr></hp:secPr></hp:run></hp:p>')
    sec = (f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="{NS["hp"]}" '
           f'xmlns:hc="{NS["hc"]}">{page}<hp:p><hp:run><hp:t>본문</hp:t></hp:run></hp:p></hs:sec>')
    path = Path(tmp) / f"page_{landscape}.hwpx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Contents/content.hpf", f'<opf:package xmlns:opf="{NS["opf"]}"><opf:manifest/></opf:package>')
        z.writestr("Contents/section0.xml", sec)
    return HwpxDoc(str(path))


class TestBodySize(unittest.TestCase):
    """쪽 본문 크기(HwpxDoc.body_size). 수정전후 대비표가 행 높이를 한 쪽 안에 맞출 때 쓴다(2026-11-30)."""

    def test_portrait_and_landscape(self):
        """가로 쪽(landscape="NARROWLY", 대비표 양식과 풀잎라인 v5.0 첫 구역)은 width·height 가 세로 기준으로 적혀 있어 바꿔 읽는다.
        높이는 위아래 여백과 머리말·꼬리말 자리를 뺀다."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            side, vert = 5669 * 2, 2834 * 2 + 4251 * 2
            self.assertEqual(_page_doc(tmp, "WIDELY").body_size(), (59528 - side, 84188 - vert))
            landscape = _page_doc(tmp, "NARROWLY")
            self.assertEqual(landscape.body_size(), (84188 - side, 59528 - vert))
            el = next(iter(landscape.sections.values())).find(".//hp:t", NS)
            self.assertEqual(landscape.body_size(el), (84188 - side, 59528 - vert))    # 글이 든 구역의 쪽 설정
            self.assertIsNone(_page_doc(tmp, None).body_size())


if __name__ == "__main__":
    unittest.main()
