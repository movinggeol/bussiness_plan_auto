"""그림 속 설비명 대조(picture_text, milestones M6) 테스트.

실행: python -m unittest test_picture_text   (poc 폴더에서)
실제 OCR 시험은 Windows 한국어 OCR 이 있을 때만, 문서 시험은 samples/pulip 이 있을 때만 실행된다.
"""
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from equipment import Project
from picture_text import OcrError, contains_name, flatten, ocr_text, picture_findings, run_ocr

PULIP = Path(__file__).resolve().parent.parent / "samples" / "pulip"


def _png(mode="RGBA", color=(0, 0, 0, 0), size=(40, 20)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


def _ocr_ok() -> bool:
    if sys.platform != "win32":
        return False
    try:
        run_ocr(flatten(_png("RGB", "white")))
        return True
    except (OcrError, OSError, subprocess.SubprocessError):
        return False


class TestMatch(unittest.TestCase):
    def test_contains_name(self):
        self.assertTrue(contains_name("데이터\n수집장치 수온", "데이터 수집장치"))     # 줄바꿈·띄어쓰기 무시
        self.assertTrue(contains_name("식품 물성 측정7I", "식품 물성 측정기"))        # 한 글자 오인식
        self.assertFalse(contains_name("콩 자동 투입기", "콩 자동 투입장치"))
        self.assertFalse(contains_name("PLC", "PC"))                                  # 짧은 이름은 그대로 맞아야 한다
        self.assertTrue(contains_name("모바일 PC", "PC"))

    def test_flatten_puts_transparent_on_white_and_enlarges(self):
        with Image.open(io.BytesIO(flatten(_png()))) as im:
            self.assertEqual(im.getpixel((0, 0)), (255, 255, 255))                    # 투명 바탕은 흰색
            self.assertEqual(max(im.size), 2000)

    def test_cache(self):
        calls = []

        def fake(png):
            calls.append(1)
            return "글자"
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(ocr_text(_png(), tmp, fake), "글자")
            self.assertEqual(ocr_text(_png(), tmp, fake), "글자")
            self.assertTrue((Path(tmp) / "out" / "ocr_cache.json").exists())
        self.assertEqual(len(calls), 1)


@unittest.skipUnless((PULIP / "plan_v5.hwpx").exists(), "samples/pulip 문서가 있어야 합니다")
class TestPulipPictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from form_config import open_doc
        cls.doc = open_doc(PULIP / "plan_v5.hwpx", None)

    def setUp(self):
        self.prj = Project.load(PULIP / "project_fixture.json")

    def test_reports_names_missing_from_untagged_pictures(self):
        seen = []

        def fake(png):
            seen.append(1)
            return "콩 자동 투입기 식품 물성 측정기 관제 모니터 태블릿 PC"            # 데이터 수집장치가 없다
        found = picture_findings(self.doc, self.prj, None, fake)
        self.assertEqual(len(seen), 2)                                                 # 2.1 그림과 범례 그림
        self.assertEqual(len(found), 2)
        self.assertTrue(all("'데이터 수집장치'이(가) 보이지 않습니다" in f for f in found))

    def test_hint_when_shorter_name_is_drawn(self):
        """앞 낱말을 뺀 이름이 그림에 있으면 표기 차이일 수 있다고 덧붙인다(담꽃 2.1: '무선 바코드 스캐너' -> '바코드 스캐너')."""
        self.prj.equipment[0].name = "무선 콩 자동 투입기"
        found = picture_findings(self.doc, self.prj, None,
                                 lambda png: "콩 자동 투입기 식품 물성 측정기 관제모니터 태블릿 PC 데이터 수집장치")
        self.assertEqual(len(found), 2)
        self.assertTrue(all(f.endswith("그림에 '콩 자동 투입기'은(는) 있습니다(표기 차이인지 확인)") for f in found))

    def test_picture_without_any_name_is_not_judged(self):
        """설비를 번호·아이콘으로만 그린 그림(메딕 2.1)은 이름이 하나도 읽히지 않으므로 대조하지 않는다(잘못된 알림 방지)."""
        self.assertEqual(picture_findings(self.doc, self.prj, None, lambda png: "TCP/IP Ethernet 생산동 사무동 1 2 3"), [])

    def test_tool_made_pictures_are_not_read(self):
        from diagrams import HW_TAG
        from hwpx_doc import set_picture_tag
        from legend import LEGEND_TAG, find_legend_picture
        from form_config import open_doc
        doc = open_doc(PULIP / "plan_v5.hwpx", None)
        set_picture_tag(doc.pictures_in_section("HW 구성도")[0][0], HW_TAG)
        set_picture_tag(find_legend_picture(doc)[0], LEGEND_TAG)
        self.assertEqual(picture_findings(doc, self.prj, None, lambda png: self.fail("읽으면 안 된다")), [])

    def test_ocr_failure_is_one_note(self):
        def broken(png):
            raise OcrError("한국어 OCR 인식기가 없습니다")
        found = picture_findings(self.doc, self.prj, None, broken)
        self.assertEqual(len(found), 1)
        self.assertIn("대조하지 않았습니다", found[0])

    @unittest.skipUnless(_ocr_ok(), "Windows 한국어 OCR 이 있어야 합니다")
    def test_real_ocr_finds_all_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(picture_findings(self.doc, self.prj, tmp), [])


@unittest.skipUnless(_ocr_ok(), "Windows 한국어 OCR 이 있어야 합니다")
class TestRealOcr(unittest.TestCase):
    def test_reads_korean(self):
        im = Image.new("RGB", (900, 200), "white")
        ImageDraw.Draw(im).text((30, 60), "데이터 수집장치", font=ImageFont.truetype("malgun.ttf", 64), fill="black")
        buf = io.BytesIO()
        im.save(buf, "PNG")
        self.assertTrue(contains_name(run_ocr(flatten(buf.getvalue())), "데이터 수집장치"))


if __name__ == "__main__":
    unittest.main()
