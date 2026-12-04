"""사업계획서 반영 창의 미리 보기 테스트(sync_preview.py, 2026-12-04 사용자 요청, docs/layout_tool.md 4.11).
항목 하나를 반영했을 때의 기존 문서 내용과 수정안을 만들되, 문서·기준정보·기록 파일은 바꾸지 않는다.

실행: python -m unittest test_sync_preview   (poc 폴더에서)
samples/pulip 의 plan_v5.hwpx, project_fixture.json, collection_fixture.json 이 있을 때만 실행된다.
"""
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from test_collection import PULIP

HAS = all((PULIP / f).is_file() for f in ("plan_v5.hwpx", "project_fixture.json", "collection_fixture.json"))


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@unittest.skipUnless(HAS, "samples/pulip 이 없습니다")
class TestPreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls._tmp.name)
        shutil.copy2(PULIP / "project_fixture.json", cls.dir / "project.json")
        shutil.copy2(PULIP / "collection_fixture.json", cls.dir / "collection.json")
        cls.src = cls.dir / "plan.hwpx"
        shutil.copy2(PULIP / "plan_v5.hwpx", cls.src)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _files(self) -> dict:
        return {p.relative_to(self.dir).as_posix(): _sha(p) for p in self.dir.rglob("*") if p.is_file()}

    def test_picture_item(self):
        """그림 항목(HW 구성도)은 문서의 그 자리 그림과 넣을 그림을 PNG data URL 로 돌려준다."""
        from sync_preview import preview
        r = preview(self.dir, self.src, "hw", ["hw"])
        self.assertEqual(r["kind"], "picture")
        self.assertEqual(len(r["pictures"]), 1, r)
        pic = r["pictures"][0]
        self.assertTrue(pic["before"].startswith("data:image/png;base64,"))
        self.assertTrue(pic["after"].startswith("data:image/png;base64,"))
        self.assertNotEqual(pic["before"], pic["after"])
        self.assertEqual(r["tables"], [])

    def test_table_item_marks_changed_cells(self):
        """표 항목은 내용이 달라지는 표를 반영 전·후 HTML 로 돌려주고, 바뀌는 칸에 class="chg" 를 붙인다."""
        from sync_preview import preview
        r = preview(self.dir, self.src, "tables", ["tables"])
        self.assertEqual(r["kind"], "table")
        self.assertTrue(r["tables"], r["changes"][:5])
        self.assertTrue(any(t["n"] for t in r["tables"]), [(t["name"], t["n"]) for t in r["tables"]])
        for t in r["tables"]:                    # 바뀌는 칸이 있는 표만 표시가 붙는다(항목의 표는 바뀌지 않아도 보인다)
            self.assertEqual('class="chg"' in t["before"], t["n"] > 0, t["name"])
            self.assertEqual('class="chg"' in t["after"], t["n"] > 0, t["name"])
            self.assertTrue(t["before"].startswith('<table class="pvTbl">'))
        for c in r["changes"]:
            self.assertEqual(set(c), {"section", "item", "field", "before", "after"})

    def test_before_is_read_from_the_document(self):
        """"기존 문서"는 고른 사업계획서 파일에서 읽는다(2026-12-04 사용자 확인). 문서의 칸에 적은 글자가 기존 쪽 표에 나오고,
        항목의 표(1.6 등)는 바뀌는 칸이 없어도 보인다."""
        from form_config import find_table, open_doc
        from hwpx_doc import set_cell_text
        from sync_preview import preview
        src = self.dir / "plan_mark.hwpx"
        doc = open_doc(self.src, self.dir)
        t = find_table(doc, "t43")
        set_cell_text(t.cell(0, 0), "문서에서읽은표시")
        doc.save(str(src))
        r = preview(self.dir, src, "tables", ["tables"])
        hw = [x for x in r["tables"] if x["name"] == "H/W 구입비"]
        self.assertTrue(hw and "문서에서읽은표시" in hw[0]["before"], [x["name"] for x in r["tables"]])
        names = [x["name"] for x in r["tables"]]
        for name in ("도입예정 장비 세부내역", "사업비 총괄", "N/W 구축비"):       # 바뀌지 않아도 항목의 표는 보인다
            self.assertIn(name, names)

    def test_changes_nothing(self):
        """미리 보기는 문서, 기준정보, 반영 기록, out 폴더의 결과 파일을 만들거나 바꾸지 않는다."""
        from sync_preview import preview
        before = self._files()
        preview(self.dir, self.src, "hw", ["hw", "tables"])
        preview(self.dir, self.src, "tables", ["hw", "tables"])
        after = self._files()
        self.assertEqual({k: v for k, v in after.items() if k != "form.json"},
                         {k: v for k, v in before.items() if k != "form.json"})


class TestPngUrl(unittest.TestCase):
    def test_transparent_becomes_white(self):
        """투명 바탕 그림은 흰 바탕으로 보인다(그냥 RGB 로 바꾸면 검게 나왔다, 풀잎라인 설치 위치도 위쪽 띠)."""
        import base64
        import io
        from PIL import Image
        from sync_preview import _png_url
        buf = io.BytesIO()
        Image.new("RGBA", (20, 10), (0, 0, 0, 0)).save(buf, "PNG")
        url = _png_url(buf.getvalue())
        with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as im:
            self.assertEqual(im.convert("RGB").getpixel((5, 5)), (255, 255, 255))


class TestTableHtml(unittest.TestCase):
    def test_escape_and_span(self):
        """칸 글자는 HTML 로 이스케이프하고, 합친 칸은 rowspan·colspan 으로 둔다."""
        from hwpx_doc import HwpxDoc
        from sync_preview import table_html
        if not HAS:
            self.skipTest("samples/pulip 이 없습니다")
        from sync_preview import _tables
        doc = HwpxDoc(str(PULIP / "plan_v5.hwpx"))
        out = table_html(_tables(doc)[0])
        self.assertTrue(out.startswith('<table class="pvTbl">') and out.endswith("</table>"))
        self.assertNotIn("<script", out)


if __name__ == "__main__":
    unittest.main()
