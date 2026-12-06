"""문장 수정·대비표·그림 표시·N/W 테스트.

실행: python -m unittest test_text   (poc 폴더에서)
"""
import re
import unittest
from pathlib import Path

from lxml import etree

from change_table import by_page, summarize
from equipment import Equipment, Project
from hwp_auto import FOOTER_RE
from hwpx_doc import HP, NS, para_text, replace_in_paragraph, set_picture_tag
from sync import Change
from text_sync import build_delta, name_pattern

SAMPLES = Path(__file__).resolve().parent.parent / "samples" / "pulip"


def _para(*runs):
    """runs: 글자 묶음별 글자 목록. 목록 안의 None 은 줄바꿈 같은 비글자 요소."""
    p = etree.Element(HP + "p", nsmap={"hp": NS["hp"]})
    for texts in runs:
        run = etree.SubElement(p, HP + "run")
        for t in texts:
            if t is None:
                etree.SubElement(run, HP + "ctrl")
            else:
                etree.SubElement(run, HP + "t").text = t
    etree.SubElement(p, HP + "linesegarray")
    return p


class TestReplaceInParagraph(unittest.TestCase):
    def test_within_one_run(self):
        p = _para(["게이트웨이: cMT-FHDX-820 적용"])
        done = replace_in_paragraph(p, re.compile(re.escape("cMT-FHDX-820")), "cMT-G02X")
        self.assertEqual(done, [("cMT-FHDX-820", "cMT-G02X")])
        self.assertEqual(para_text(p), "게이트웨이: cMT-G02X 적용")
        self.assertIsNone(p.find("hp:linesegarray", NS))        # 줄 배치 정보는 지운다

    def test_across_runs(self):
        p = _para(["데이터 수집"], ["장치 2"], ["대를 설치"])
        pat = re.compile(f"({name_pattern('데이터 수집장치')}\\s*)2(\\s*대)")
        replace_in_paragraph(p, pat, lambda m: f"{m.group(1)}3{m.group(2)}")
        self.assertEqual(para_text(p), "데이터 수집장치 3대를 설치")

    def test_does_not_cross_non_text_element(self):
        p = _para(["콩 자동", None, " 투입기"])
        self.assertEqual(replace_in_paragraph(p, re.compile(name_pattern("콩 자동 투입기")), "X"), [])

    def test_multiple_matches(self):
        p = _para(["A 2대, A 2대"])
        self.assertEqual(len(replace_in_paragraph(p, re.compile(r"(A )2(대)"), lambda m: m.group(1) + "5" + m.group(2))), 2)
        self.assertEqual(para_text(p), "A 5대, A 5대")


class TestQtyPattern(unittest.TestCase):
    """문장 속 수량(M6): '설비명 2대' 꼴 밖의 괄호·'총'·콜론·곱셈 표기도 고친다. 다른 숫자는 건드리지 않는다."""

    def fix(self, text, name="데이터 수집장치", old="2", new="3"):
        from text_sync import qty_pattern
        p = _para([text])
        replace_in_paragraph(p, qty_pattern(name, old), lambda m: f"{m.group(1)}{new}{m.group(2)}")
        return para_text(p)

    def test_forms(self):
        self.assertEqual(self.fix("데이터 수집장치 2대를 설치"), "데이터 수집장치 3대를 설치")
        self.assertEqual(self.fix("데이터 수집장치(2대)를 설치"), "데이터 수집장치(3대)를 설치")
        self.assertEqual(self.fix("데이터 수집장치 총 2대"), "데이터 수집장치 총 3대")
        self.assertEqual(self.fix("데이터 수집장치: 2식"), "데이터 수집장치: 3식")
        self.assertEqual(self.fix("데이터 수집장치 x 2EA"), "데이터 수집장치 x 3EA")
        self.assertEqual(self.fix("데이터수집장치 2 대"), "데이터수집장치 3 대")

    def test_leaves_other_numbers(self):
        self.assertEqual(self.fix("데이터 수집장치 12대"), "데이터 수집장치 12대")          # 앞 숫자가 붙은 다른 수
        self.assertEqual(self.fix("데이터 수집장치 2.5초 주기"), "데이터 수집장치 2.5초 주기")
        self.assertEqual(self.fix("데이터 수집장치로 2개 공정"), "데이터 수집장치로 2개 공정")  # 조사가 끼면 다른 문장

    def test_latin_name_followed_by_qty_without_space(self):
        """회귀(2026-12-02 점검): 영문으로 끝나는 명칭 뒤의 경계('PCB'의 'PC'를 빼는 것)를 수량 표기에도 적용해 'CCTV2대', 'PLCx2EA'를
        고치지 않았다. 수량 표기는 뒤에 올 수 있는 글자(구분 표기와 수량)를 따로 정하므로 경계를 보지 않는다."""
        self.assertEqual(self.fix("CCTV2대 설치", name="CCTV"), "CCTV3대 설치")
        self.assertEqual(self.fix("PLCx2EA", name="PLC"), "PLCx3EA")
        self.assertEqual(self.fix("PCB 2대", name="PC"), "PCB 2대")               # 다른 낱말 안의 명칭은 그대로


class TestDelta(unittest.TestCase):
    def test_removed_added_qty_and_model_token(self):
        old22 = {"a": {"_name": "관제모니터", 16: "1"}, "b": {"_name": "데이터 수집장치", 16: "2"}}
        new22 = {"b": {"_name": "데이터 수집장치", 16: "3"}, "c": {"_name": "Edge PC", 16: "1"}}
        old43 = {"b": {"_name": "데이터 수집장치", "규격": "-게이트웨이: cMT-FHDX-820\n-LS PLC-DN32S"}}
        new43 = {"b": {"_name": "데이터 수집장치", "규격": "- 게이트웨이 : cMT-G02X\n- LS PLC-DN32S"}}
        d = build_delta(old22, new22, 16, old43, new43)
        self.assertEqual((d["removed"], d["added"]), (["관제모니터"], ["Edge PC"]))
        self.assertEqual(d["qty"], {"데이터 수집장치": ("2", "3")})
        self.assertEqual(d["tokens"], {"cMT-FHDX-820": ("cMT-G02X", "데이터 수집장치")})

    def test_same_name_row_removed_but_name_kept(self):
        """회귀(2026-12-02 점검): 같은 명칭 설비 둘 중 하나를 지우면 둘째 행의 열쇠("명칭#+1")만 없어진다. 이를 지운 설비로 보아 기준정보에
        남은 설비를 본문 설치 하드웨어 목록에서 빼고 '삭제된 설비'로 알렸다. 같은 명칭의 행이 남아 있으면 지운 설비가 아니다."""
        old22 = {"데이터수집장치": {"_name": "데이터 수집장치", 16: "2"}, "데이터수집장치#+1": {"_name": "데이터 수집장치", 16: "1"},
                 "관제모니터": {"_name": "관제모니터", 16: "1"}}
        new22 = {"데이터수집장치": {"_name": "데이터수집장치", 16: "2"}}
        self.assertEqual(build_delta(old22, new22, 16, {}, {})["removed"], ["관제모니터"])


class TestChangeTable(unittest.TestCase):
    def test_summarize_groups_by_section_and_skips_layout(self):
        rows = summarize([
            Change("4.3 H/W 구입비", "관제 모니터", "행 삭제", "단가(천원) 890, 수량 1개", "없음"),
            Change("4.3 H/W 구입비", "데이터 수집장치", "수량", "2개", "3개"),
            Change("4.3 H/W 구입비", "표 속성", "쪽 경계 나눔", "a", "b"),
            Change("4.1 총괄", "총 사업비", "합계", "381,000", "385,670"),
        ])
        self.assertEqual([r[0] for r in rows], ["4.3 H/W 구입비", "4.1 총괄"])
        self.assertEqual(rows[0][1], ["- 관제 모니터 (단가(천원) 890, 수량 1개)", "- 데이터 수집장치 수량: 2개"])
        self.assertEqual(rows[0][2], ["- 관제 모니터 삭제", "- 데이터 수집장치 수량: 3개"])

    def test_multiline_shows_only_changed_lines(self):
        rows = summarize([Change("4.3 H/W 구입비", "데이터 수집장치", "규격",
                                 "-외함:ABS\n-게이트웨이: cMT-FHDX-820", "-외함:ABS\n-게이트웨이: cMT-G02X")])
        self.assertEqual(rows[0][1], ["- 데이터 수집장치 규격:", "   -게이트웨이: cMT-FHDX-820"])
        self.assertEqual(rows[0][2], ["- 데이터 수집장치 규격:", "   -게이트웨이: cMT-G02X"])

    def test_rows_follow_page_order(self):
        rows = [("4.3 H/W 구입비", [], []), ("□ 유지관리 및 하자보수 대상", [], []), ("4.1 총괄", [], []), ("1.6 SW·HW", [], [])]
        got = by_page(rows, {"4.3 H/W 구입비": "64", "4.1 총괄": "62", "1.6 SW·HW": "20"})
        self.assertEqual([r[0] for r in got], ["1.6 SW·HW", "4.1 총괄", "4.3 H/W 구입비", "□ 유지관리 및 하자보수 대상"])
        self.assertEqual(by_page(rows, None), rows)                                  # 쪽 번호가 없으면 순서를 바꾸지 않는다


TEMPLATE = SAMPLES.parent / "templates" / "change_table_template.hwpx"


@unittest.skipUnless((SAMPLES / "plan_v5.pdf").exists() and TEMPLATE.exists(), "풀잎라인 PDF 와 대비표 양식이 있어야 합니다")
class TestChangePictures(unittest.TestCase):
    """대비표의 수정 전·후 그림(2026-11-23 결정, roadmap 5.11 방안 B)."""

    def test_section_capture(self):
        import io
        from PIL import Image
        from change_table import section_capture
        png = section_capture(SAMPLES / "plan_v5.pdf", "2.2 도입예정 장비 세부내역")
        with Image.open(io.BytesIO(png)) as im:
            self.assertGreater(im.width, im.height)                                  # 쪽 너비, 높이는 쪽의 절반 이하
        self.assertIsNone(section_capture(SAMPLES / "plan_v5.pdf", "없는 절 제목입니다"))

    def test_capture_whole_section_and_marks(self):
        """절 전체를 자르고(전에는 쪽 절반이라 표가 잘렸다, 2026-11-27 시연 회의) 바뀐 값을 주황 상자로 표시한다. 빈 바탕은 잘라 낸다."""
        import io
        from PIL import Image
        from change_table import MARK_COLOR, change_marks, section_capture
        half = 841 * 110 / 72 * 0.5                                                 # 전의 높이(쪽 절반, 110 dpi)
        with Image.open(io.BytesIO(section_capture(SAMPLES / "plan_v5.pdf", "4.3 H/W 구입비"))) as im:
            self.assertGreater(im.height, half)                                     # 4.3 표가 합계 행까지 들어간다
        with Image.open(io.BytesIO(section_capture(SAMPLES / "plan_v5.pdf", "4.1 총괄"))) as im:
            self.assertLess(im.height, half)                                        # 표 아래 빈 바탕은 잘라 낸다
        changes = [Change("4.3 H/W 구입비", "관제모니터", "단가", "1,000", "890"), Change("4.3 H/W 구입비", "청소기", "행 추가", "", "1대"),
                   Change("2.2 도입예정 장비 세부내역", "관제모니터", "단가", "1", "2")]
        before, after = change_marks(changes, "4.3 H/W 구입비")
        self.assertEqual((before, after), ([("관제모니터", "1,000")], [("관제모니터", "890"), ("청소기", "")]))
        orange = lambda png: sum(1 for p in Image.open(io.BytesIO(png)).convert("RGB").getdata() if p == MARK_COLOR)   # noqa: E731
        self.assertEqual(orange(section_capture(SAMPLES / "plan_v5.pdf", "4.3 H/W 구입비")), 0)
        self.assertGreater(orange(section_capture(SAMPLES / "plan_v5.pdf", "4.3 H/W 구입비", after)), 50)   # 관제모니터 행의 890 두 곳

    def test_build_with_pictures(self):
        import tempfile
        from change_table import CAPTURE_TAG, build_change_table, section_capture
        from hwpx_doc import HwpxDoc
        proto = HwpxDoc(str(SAMPLES / "plan_v5.hwpx")).pictures()[0][0]
        png = section_capture(SAMPLES / "plan_v5.pdf", "4.3 H/W 구입비")
        changes = [Change("4.3 H/W 구입비", "데이터 수집장치", "수량", "2개", "3개"), Change("4.1 총괄", "H/W", "합계", "1", "2")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ct.hwpx"
            build_change_table(str(TEMPLATE), str(out), changes, "풀잎라인", "사업", {"4.3 H/W 구입비": "64"},
                               pictures={"4.3 H/W 구입비": (png, png), "4.1 총괄": (None, png)}, proto_pic=proto)
            doc = HwpxDoc(str(out))
            pics = [p for p, _, _, c in doc.pictures() if c.startswith(CAPTURE_TAG)]
            self.assertEqual(len(pics), 3)                                            # 4.3 전·후, 4.1 후
            self.assertTrue(all(next(p.iterancestors(HP + "tc"), None) is not None for p in pics))   # 표 칸 안
            self.assertTrue(all(h in doc.data for _, _, h, c in doc.pictures() if c.startswith(CAPTURE_TAG)))
            # 그림 위 띠에 이름표(쪽·절·수정 전후)를 그려 넣는다: 행이 쪽 끝에서 나뉘어도 어느 절의 그림인지 보인다
            import io
            from PIL import Image
            with Image.open(io.BytesIO(png)) as src:
                raw_h = src.height
            hrefs = [h for _, _, h, c in doc.pictures() if c.startswith(CAPTURE_TAG)]
            with Image.open(io.BytesIO(doc.data[hrefs[0]])) as im:
                self.assertGreater(im.height, raw_h)                                  # 띠만큼 높다
                band = im.crop((0, 0, im.width // 2, im.height - raw_h)).convert("L")
                self.assertLess(min(band.getdata()), 100)                             # 띠에 글자(어두운 점)가 있다
            notes = [c for _, _, _, c in doc.pictures() if c.startswith(CAPTURE_TAG)]
            self.assertIn("64p 4.3 H/W 구입비 · 수정 전", notes[0])
            # 행을 쪽 경계에서 나누지 않는다: 양식 값("CELL")이면 한 행의 그림이 다음 쪽으로 밀려 다음 행의 글자와 함께
            # 보였다(2026-11-26 사용자 지적, 한글 PDF 로 "TABLE"이면 행 단위로 넘어가는 것을 확인)
            tbl = next(next(iter(doc.sections.values())).iter(HP + "tbl"))
            self.assertEqual(tbl.get("pageBreak"), "TABLE")

    def test_pictures_fit_one_page(self):
        """회귀(2026-11-30 전 영역 기능 시험, 풀잎라인 변경 시나리오의 대비표 한글 PDF): 행을 쪽 경계에서 나누지 않으므로 행 높이(칸의
        글 + 그림)가 한 쪽을 넘으면 그림이 쪽 아래에서 잘렸다. 4.3 수정 후 그림에서 바뀐 행과 합계가 보이지 않았다.
        그림 너비를 줄여 행이 한 쪽 본문 안에 들게 한다. 글이 긴 칸의 그림은 더 작아지고, 첫 행은 제목 아래 남은 자리에 맞춘다.
        낮은 그림은 칸 너비 그대로 둔다."""
        import io
        import tempfile
        from PIL import Image
        from change_table import CAPTURE_TAG, PIC_INSET, ROOM_SAFETY, build_change_table
        from hwpx_doc import HwpxDoc

        def png(w, h):
            buf = io.BytesIO()
            Image.new("RGB", (w, h), "white").save(buf, "PNG")
            return buf.getvalue()
        tall, low = png(800, 2400), png(1200, 300)
        secs = ["1.6 SW·HW 보유현황", "2.2 도입예정 장비 세부내역", "4.1 총괄", "4.3 H/W 구입비"]
        changes = [Change(secs[0], "A", "수량", "1", "2"), Change(secs[1], "A", "수량", "1", "2"), Change(secs[2], "H/W", "합계", "1", "2")]
        changes += [Change(secs[3], f"설비 {k}", "규격", "가", "나" * 40) for k in range(6)]          # 수정 후 칸의 글이 길다
        pages = dict(zip(secs, ("20", "22", "62", "64")))
        pictures = {secs[0]: (tall, tall), secs[1]: (tall, tall), secs[2]: (low, low), secs[3]: (tall, tall)}
        proto = HwpxDoc(str(SAMPLES / "plan_v5.hwpx")).pictures()[0][0]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ct.hwpx"
            build_change_table(str(TEMPLATE), str(out), changes, "풀잎라인", "사업", pages, pictures=pictures, proto_pic=proto)
            doc = HwpxDoc(str(out))
            size = {}
            for pic, _, _, note in doc.pictures():
                if note.startswith(CAPTURE_TAG):
                    sec = next(s for s in secs if s in note)
                    size[(sec, "전" if "수정 전" in note else "후")] = (int(pic.find("hp:sz", NS).get("width")),
                                                                     int(pic.find("hp:sz", NS).get("height")))
            tbl = next(next(iter(doc.sections.values())).iter(HP + "tbl"))
            head = int(tbl.find(".//hp:tc/hp:cellSz", NS).get("height"))                        # 머리글 행(쪽마다 되풀이)
            room = (doc.body_size(tbl)[1] - head) * (1 - ROOM_SAFETY)
            self.assertEqual(len(size), 8)
            for key, (w, h) in size.items():
                self.assertLess(h, room, key)                                    # 전에는 칸 너비 그대로라 높이가 쪽의 두 배를 넘었다
            cell_w = int(next(c for c in tbl.iter(HP + "tc") if c.find("hp:cellAddr", NS).get("colAddr") == "2")
                         .find("hp:cellSz", NS).get("width"))
            self.assertEqual(size[(secs[2], "후")][0], cell_w - PIC_INSET)      # 낮은 그림은 줄이지 않는다
            self.assertLess(size[(secs[3], "후")][1], size[(secs[3], "전")][1])  # 글이 긴 칸의 그림이 더 작다
            self.assertLess(size[(secs[0], "후")][1], size[(secs[1], "후")][1])  # 첫 행은 첫 쪽 제목 아래 남은 자리에 맞춘다

    def test_caption_band(self):
        import io
        from PIL import Image
        from change_table import caption_band
        src = io.BytesIO()
        Image.new("RGB", (600, 200), "white").save(src, "PNG")
        with Image.open(io.BytesIO(caption_band(src.getvalue(), "22p 2.2 도입예정 장비 세부내역 · 수정 전"))) as im:
            self.assertEqual(im.width, 600)
            self.assertGreater(im.height, 200)

    def test_run_sync_puts_before_after_pictures(self):
        import shutil
        import tempfile
        from change_table import CAPTURE_TAG
        from hwpx_doc import HwpxDoc
        from p1_sync_demo import scenario
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj = Project.load(SAMPLES / "project_fixture.json")
            scenario(prj)
            prj.save(pdir / "project.json")
            shutil.copy2(SAMPLES / "plan_v5.hwpx", pdir / "plan.hwpx")                # 옆에 PDF 가 없어 수정 전 PDF 를 만든다
            made = []

            def fake_pdf(src, dst):                                                  # 한글 대신 풀잎라인 PDF 를 쓴다
                made.append(Path(dst).name)
                shutil.copy2(SAMPLES / "plan_v5.pdf", dst)
            r = run_sync(pdir, pdir / "plan.hwpx", pdir / "out" / "v.hwpx", change_table=TEMPLATE, pdf_convert=fake_pdf,
                         no_layout=True, no_collect=True)
            self.assertEqual(made, ["v.pdf", "v_수정전.pdf"])
            self.assertFalse(any("수정 전후 그림을 넣지 못했습니다" in n for n in r["notes"]))
            ct = HwpxDoc(str(r["files"]["change_table"]))
            self.assertGreaterEqual(len([1 for _, _, _, c in ct.pictures() if c.startswith(CAPTURE_TAG)]), 2)


class TestMisc(unittest.TestCase):
    def test_footer_page_number(self):
        self.assertEqual(FOOTER_RE.search("- 64 -\n4.3 H/W 구입비(B)\n구 분").group(1), "64")
        self.assertIsNone(FOOTER_RE.search("단가 - 64 - 원"))

    def test_pdf_copy_prints_one_page_per_sheet(self):
        """모아 찍기로 저장된 문서(PrintMethod 4)는 PDF 가 한 장에 두 쪽씩 나와 쪽 번호·절 그림이 어긋났다(2026-11-23 상진).
        PDF 를 만들 때 한 쪽씩 찍는 사본을 쓴다. 다른 파일과 순서·압축 방식은 그대로 둔다."""
        import tempfile
        import zipfile
        from hwp_auto import single_page_copy
        item = '<config:config-item name="PrintMethod" type="short">{}</config:config-item>'
        with tempfile.TemporaryDirectory() as tmp:
            for method, want in (("4", True), ("3", True), ("0", False)):
                src, dst = Path(tmp) / f"s{method}.hwpx", Path(tmp) / f"d{method}.hwpx"
                with zipfile.ZipFile(src, "w") as z:
                    z.writestr(zipfile.ZipInfo("mimetype"), "application/hwp+zip")
                    z.writestr("settings.xml", "<x>" + item.format(method) + "</x>", compress_type=zipfile.ZIP_DEFLATED)
                    z.writestr("Contents/section0.xml", "<sec/>", compress_type=zipfile.ZIP_DEFLATED)
                self.assertEqual(single_page_copy(src, dst), want)
                self.assertEqual(dst.exists(), want)
                if want:
                    with zipfile.ZipFile(dst) as z:
                        self.assertEqual([i.filename for i in z.infolist()], ["mimetype", "settings.xml", "Contents/section0.xml"])
                        self.assertEqual(z.infolist()[0].compress_type, zipfile.ZIP_STORED)
                        self.assertIn(item.format("0"), z.read("settings.xml").decode())
                        self.assertEqual(z.read("Contents/section0.xml"), b"<sec/>")

    def test_picture_tag(self):
        pic = etree.Element(HP + "pic", nsmap={"hp": NS["hp"]})
        set_picture_tag(pic, "bpa:legend", "설명")
        self.assertEqual(pic.find("hp:shapeComment", NS).text.split("\n")[0], "bpa:legend")

    def test_nw_items_are_separate_from_hw(self):
        prj = Project("c", "b", ["침지"], [
            Equipment("a", "태블릿 PC", unit_price=600_000, qty_new={"침지": 1}),
            Equipment("n", "LAN 배선 공사", unit_price=1_500_000, qty_new={"-": 1}, cost_type="NW")])
        self.assertEqual((prj.hw_total, prj.nw_total), (600_000, 1_500_000))
        self.assertEqual([e.name for e in prj.hw_items], ["태블릿 PC"])

    def test_zero_price_new_equipment_is_reported(self):
        from equipment import zero_price_notes
        prj = Project("c", "b", ["침지"], [
            Equipment("a", "청소기", unit_price=0, qty_new={"침지": 2}),
            Equipment("b", "콩 자동 투입기", unit_price=0, qty_existing={"침지": 1}),     # 기존만 있으면 금액에 들어가지 않는다
            Equipment("n", "LAN 배선 공사", unit_price=0, qty_new={"-": 1}, cost_type="NW")])
        notes = zero_price_notes(prj)
        self.assertEqual(len(notes), 2)
        self.assertEqual(notes[0], "'청소기' 단가가 0원입니다(신규 2대)")     # 뒤의 설명은 붙이지 않는다(2026-12-04 사용자 지시)
        self.assertIn("LAN 배선 공사", notes[1])

    def test_unassigned_quantity_is_reported(self):
        """회귀(2026-12-04 풀잎라인 테스트1 반영 점검): 설치 위치를 정하지 않은 수량('미정', 키 "-")은 2.2 의 위치 칸에 들어가지 않고
        합계에만 든다(정해진 동작). 관제 모니터 신규 1대가 미정이라 위치별 신규 합 5 와 합계 6 이 달랐는데 알림이 없었다.
        수량은 바꾸지 않고 한 줄로 알린다. 문구는 사실만 적는다(2026-12-04 사용자 지시)."""
        from equipment import unassigned_notes
        eq = [Equipment("a", "관제 모니터", unit_price=890_000, qty_new={"-": 1}),
              Equipment("b", "모바일", qty_new={"사무실": 1}, qty_existing={"-": 2, "없앤 위치": 1}),   # 열에 없는 키도 칸에 들어가지 않는다
              Equipment("c", "태블릿 PC", unit_price=600_000, qty_new={"사무실": 2}),
              Equipment("n", "LAN 배선 공사", unit_price=1_500_000, qty_new={"-": 1}, cost_type="NW")]   # N/W 항목은 2.2 에 넣지 않는다
        prj = Project("c", "b", ["입고"], eq, locations=["사무실", "세척실"])
        self.assertEqual(unassigned_notes(prj), ["설치 위치를 정하지 않은 수량이 있어 2.2 설치 수량의 위치별 칸 합과 합계가 다릅니다: "
                                                 "관제 모니터 신규 1대, 모바일 기존 3대"])
        prj.locations, prj.processes = None, ["사무실"]                      # 설치 위치를 정하지 않은 고객사는 공정이 열이다
        self.assertEqual(unassigned_notes(prj), ["공정을 정하지 않은 수량이 있어 2.2 설치 수량의 공정별 칸 합과 합계가 다릅니다: "
                                                 "관제 모니터 신규 1대, 모바일 기존 3대"])
        for e in eq[:2]:
            e.qty_new, e.qty_existing = {"사무실": 1}, {}
        self.assertEqual(unassigned_notes(prj), [])

    def test_blank_spec_values_are_reported(self):
        """회귀(2026-12-04 풀잎라인 테스트1 반영 점검): 양식 초안의 4.3 규격 칸(머리글 '모델명·제조사 포함 必')에 침지기는 빈칸으로,
        관제 모니터·태블릿 PC 는 제조사 없이 들어갔는데 알림이 없었다. 4.3 에 들어가는 설비(신규 수량이 있는 H/W)만 한 줄로 알린다."""
        from equipment import spec_gap_notes
        prj = Project("c", "b", ["침지"], [
            Equipment("a", "침지기", unit_price=10_000, qty_new={"침지": 1}),
            Equipment("b", "관제 모니터", spec="65“ UHD TV", unit_price=890_000, qty_new={"침지": 1}),
            Equipment("c", "데이터 수집장치", spec="- 게이트웨이", maker="주식회사 큐이노텍", unit_price=1, qty_new={"침지": 1}),
            Equipment("d", "식품 물성 측정기", model="Q-EC-OP-0025", spec="-규격", unit_price=1, qty_new={"침지": 1}),   # Q- 모델은 제조사를 채운다
            Equipment("e", "콩 자동 투입기", qty_existing={"침지": 1}),                 # 기존 설비는 4.3 에 넣지 않는다
            Equipment("n", "LAN 배선 공사", unit_price=1, qty_new={"-": 1}, cost_type="NW")])
        self.assertEqual(spec_gap_notes(prj), ["4.3 규격(모델명·제조사 포함 必)에 쓸 값이 비어 있습니다: 침지기(규격·모델명·제조사), "
                                               "관제 모니터(모델명·제조사), 데이터 수집장치(모델명)"])
        prj.equipment = prj.equipment[3:]
        self.assertEqual(spec_gap_notes(prj), [])


@unittest.skipUnless((SAMPLES / "plan_v5.hwpx").exists() and (SAMPLES / "project_fixture.json").exists(),
                     "풀잎라인 샘플이 없어 통합 테스트를 건너뜁니다")
class TestPulipText(unittest.TestCase):
    def test_install_hardware_line_follows_automation_equipment(self):
        from hwpx_doc import HwpxDoc
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        prj.equipment = [e for e in prj.equipment if e.name != "식품 물성 측정기"]
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        changes, notes = sync_all(d, prj)
        _, p = d.find_paragraph("설치 하드웨어")
        self.assertTrue(para_text(p).strip().endswith("설치 하드웨어 : 콩 자동 투입기 외"))
        self.assertTrue(any(c.field == "설비 목록(본문)" for c in changes))
        self.assertTrue(any("삭제된 설비 '식품 물성 측정기'" in n for n in notes))   # 문장은 고치지 않고 알린다

    def test_install_hardware_line_only_gets_added_and_removed_equipment(self):
        """설비를 넣으면 문장 끝에만 붙이고, 넣고 뺀 것이 없으면 사람이 쓴 문장을 그대로 둔다. 전에는 목록을 통째로 다시 써서
        상진 V6.0 의 "압출기 및 AI 비전 검사기 외"가 설비 변경 없이 "비전 검사기 외"로 바뀌었다(2026-11-23 다른 업체 시험)."""
        from equipment import Equipment
        from hwpx_doc import HwpxDoc
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        prj.equipment.reverse()                                   # 기준정보 순서가 달라도 문장은 그대로
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        before = para_text(d.find_paragraph("설치 하드웨어")[1])
        changes, _ = sync_all(d, prj)
        self.assertEqual(para_text(d.find_paragraph("설치 하드웨어")[1]), before)
        self.assertFalse(any(c.field == "설비 목록(본문)" for c in changes))
        prj.equipment.append(Equipment("x", "시험 설비", unit_price=1_000_000, qty_new={prj.processes[0]: 1}))
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        sync_all(d, prj)
        self.assertTrue(para_text(d.find_paragraph("설치 하드웨어")[1]).strip().endswith(
            "설치 하드웨어 : 콩 자동 투입기, 식품 물성 측정기, 시험 설비 외"))

    def test_body_fixes_skip_other_names_and_longer_models(self):
        """회귀(2026-12-02 전사 점검): 본문 수량·모델 수정이 설비명·모델 앞뒤 경계를 보지 않아 'PC' 수량을 고치면 '태블릿 PC 1대',
        '모니터'는 '관제모니터 1대'까지 바뀌었고, 모델 XGB-1 을 바꾸면 XGB-10 도 XGB-20 이 되었다."""
        from hwpx_doc import HwpxDoc
        from sync import Change
        from text_sync import sync_text
        prj = Project.load(SAMPLES / "project_fixture.json")
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        _, p = d.find_paragraph("설치 하드웨어")
        ts_ = p.findall(".//hp:t", NS)
        ts_[0].text = "PC 1대와 태블릿 PC 1대, 관제모니터 1대, 모델 XGB-1 과 XGB-10"
        for t in ts_[1:]:
            t.text = ""
        delta = {"removed": [], "added": [], "qty": {"PC": ("1", "2"), "모니터": ("1", "3")},
                 "tokens": {"XGB-1": ("XGB-2", "PLC")}}
        changes, notes = [], []
        sync_text(d, prj, delta, changes, notes, Change)
        self.assertEqual(para_text(p), "PC 2대와 태블릿 PC 1대, 관제모니터 1대, 모델 XGB-2 과 XGB-10")
        self.assertEqual(sorted(c.field for c in changes if c.before.startswith(("PC", "XGB"))), ["모델 표기(본문)", "수량(본문)"])

    def test_body_qty_right_after_latin_name(self):
        """회귀(2026-12-02 점검): 영문으로 끝나는 설비명 바로 뒤에 수량·곱셈 표기가 붙은 'CCTV2대', 'PLCx1EA'를 고치지 않았다."""
        from hwpx_doc import HwpxDoc
        from sync import Change
        from text_sync import sync_text
        prj = Project.load(SAMPLES / "project_fixture.json")
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        _, p = d.find_paragraph("설치 하드웨어")
        ts_ = p.findall(".//hp:t", NS)
        ts_[0].text = "CCTV2대, PLCx1EA, PCB 1대"
        for t in ts_[1:]:
            t.text = ""
        delta = {"removed": [], "added": [], "qty": {"CCTV": ("2", "4"), "PLC": ("1", "2"), "PC": ("1", "5")}, "tokens": {}}
        changes, notes = [], []
        sync_text(d, prj, delta, changes, notes, Change)
        self.assertEqual(para_text(p), "CCTV4대, PLCx2EA, PCB 1대")

    def test_text_change_sections_get_page_headings(self):
        """대비표 쪽 번호: 본문 문장을 고친 절(예: □ 유지관리 및 하자보수 대상)도 찾을 제목에 들어간다."""
        from hwpx_doc import HwpxDoc
        from sync import section_headings, sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        prj.equipment = [e for e in prj.equipment if e.name != "식품 물성 측정기"]
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        changes, _ = sync_all(d, prj)
        sec = next(c.section for c in changes if c.field == "설비 목록(본문)")
        self.assertTrue(sec.startswith("□"))
        self.assertIn(sec, section_headings(d, changes))

    def test_sync_reports_zero_price(self):
        from hwpx_doc import HwpxDoc
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        next(e for e in prj.equipment if e.name == "태블릿 PC").unit_price = 0
        _, notes = sync_all(HwpxDoc(str(SAMPLES / "plan_v5.hwpx")), prj, parts=("tables",))
        self.assertTrue(any(n.startswith("[확인 필요] 기준정보: '태블릿 PC' 단가가 0원입니다") for n in notes))

    def test_legend_found_by_original_name_then_by_tag(self):
        from hwpx_doc import HwpxDoc
        from legend import apply_legend, find_legend_picture
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        self.assertEqual(find_legend_picture(d)[3], "원본 이름")
        apply_legend(d, Project.load(SAMPLES / "project_fixture.json"), "노랑")
        self.assertEqual(find_legend_picture(d)[3], "표시")

    def test_nw_item_reaches_44_and_41(self):
        from checker import check_44
        from hwpx_doc import HwpxDoc
        from sync import sync_all
        prj = Project.load(SAMPLES / "project_fixture.json")
        prj.equipment.append(Equipment("lan", "LAN 배선 공사", "네트워크", spec="UTP CAT.6", unit_price=1_500_000,
                                       qty_new={"-": 1}, cost_type="NW"))
        d = HwpxDoc(str(SAMPLES / "plan_v5.hwpx"))
        self.assertTrue(check_44(d, prj))                      # 동기화 전에는 어긋남이 잡힌다
        sync_all(d, prj)
        self.assertEqual(check_44(d, prj), [])
        t41 = d.table_after("4.1 총괄")
        self.assertEqual(t41.cell(5, 4).text.strip(), "1,500")              # N/W 구축비(D) 행
        self.assertIn("381,000", t41.cell(t41.rows - 1, 4).text)            # 총사업비는 고정(S/W 개발비로 맞춤)


if __name__ == "__main__":
    unittest.main()
