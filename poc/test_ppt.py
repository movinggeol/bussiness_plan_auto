"""도면 PPT 내보내기 테스트(pptx_writer.py, diagram_ppt.py).

실행: python -m unittest test_ppt   (poc 폴더에서)
PowerPoint 로 여는 확인은 사람이 한다(docs/ppt_export.md). 여기서는 파일 구조와 도형을 본다.
samples/pulip 의 project_fixture.json·collection_fixture.json 이 있을 때 통합 시험을 한다.
"""
import json
import re
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from lxml import etree
from PIL import Image

from equipment import is_red
from pptx_writer import Deck

SAMPLES = Path(__file__).resolve().parent.parent / "samples" / "pulip"
HAVE = (SAMPLES / "project_fixture.json").exists() and (SAMPLES / "collection_fixture.json").exists()
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def slide_xml(path, n):
    with zipfile.ZipFile(path) as z:
        return etree.fromstring(z.read(f"ppt/slides/slide{n}.xml"))


class TestWriter(unittest.TestCase):
    def test_package_parts_and_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "t.pptx"
            deck = Deck()
            s = deck.slide(1000, 500, "시험")
            s.rect(10, 10, 100, 50, fill="#FFFFFF", line="#7030A0", dash=True, text="상자 & <글자>", size=20)
            s.polyline([(0, 0), (100, 0), (100, 80)], "#2E75B6", width=2, dash=True, arrow="start")
            s.begin_group()
            s.ellipse(200, 200, 30, 30, fill="#7030A0", text="1", size=14, bold=True, color="#FFFFFF")
            s.picture(Image.new("RGB", (40, 20), "white"), 240, 200, 80, 80)
            s.end_group("묶음")
            deck.save(out)
            with zipfile.ZipFile(out) as z:
                names = z.namelist()
                for n in names:
                    if n.endswith((".xml", ".rels")):
                        etree.fromstring(z.read(n))                    # 모든 XML 이 올바르다
            for part in ("[Content_Types].xml", "ppt/presentation.xml", "ppt/slides/slide1.xml", "ppt/theme/theme1.xml",
                         "ppt/slideMasters/slideMaster1.xml", "ppt/slideLayouts/slideLayout1.xml", "ppt/media/image1.png"):
                self.assertIn(part, names)
            root = slide_xml(out, 1)
            tree = root.find(f".//{P}spTree")
            self.assertEqual([etree.QName(c).localname for c in tree][2:], ["sp", "sp", "grpSp"])
            ids = [c.get("id") for c in root.iter(f"{P}cNvPr")]
            self.assertEqual(len(ids), len(set(ids)))                    # 도형 id 가 겹치지 않는다
            self.assertIn("상자 & <글자>", [t.text for t in root.iter(f"{A}t")])
            # 꺾인 선의 화살촉(2026-11-30: 데이터 집계 포인트의 집계 선 화살촉이 PPT 에서 빠졌다)
            self.assertEqual([e.get("type") for e in root.iter(f"{A}headEnd")], ["triangle"])
            self.assertEqual(list(root.iter(f"{A}tailEnd")), [])
            grp = tree.find(f"{P}grpSp/{P}grpSpPr/{A}xfrm")
            off, ext = grp.find(f"{A}off"), grp.find(f"{A}ext")
            choff = grp.find(f"{A}chOff")
            self.assertEqual((off.get("x"), off.get("y")), (choff.get("x"), choff.get("y")))
            self.assertLess(int(ext.get("cx")), 12192000)                # 묶음 범위는 자식 범위(슬라이드 전체가 아니다)

    def test_units_fit_slide(self):
        deck = Deck()
        s = deck.slide(2400, 1200)
        self.assertLessEqual(s._x(2400), 12192000)
        self.assertLessEqual(s._y(1200), 6858000)
        self.assertAlmostEqual(s._l(2400) / s._l(1200), 2, places=3)


@unittest.skipUnless(HAVE, "samples/pulip 고정본이 없으면 건너뛴다")
class TestDiagramPpt(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        shutil.copy2(SAMPLES / "project_fixture.json", self.dir / "project.json")
        shutil.copy2(SAMPLES / "collection_fixture.json", self.dir / "collection.json")
        Image.new("RGB", (825, 535), "white").save(self.dir / "drawing.png")
        (self.dir / "layout.json").write_text(json.dumps({
            "drawing": "drawing.png", "style": "card",
            "elements": [{"type": "text", "x": 10, "y": -50, "size": 22, "text": "장비 설치 위치도"},
                         {"type": "key", "x": 600, "y": -45, "size": 11}, {"type": "list", "x": 10, "y": 545, "size": 11, "w": 800}],
            "items": [{"eq": "data_collector", "kind": "new", "x": 300, "y": 300, "cx": 300, "cy": 200},
                      {"eq": "texture_analyzer", "kind": "new", "x": 500, "y": 300}]}), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_export_has_layout_legend_hw_slides(self):
        from diagram_ppt import export_pptx
        out = self.dir / "out" / "도면.pptx"
        r = export_pptx(self.dir, out)
        # 2.7.1 데이터 집계 포인트 슬라이드는 2026-11-26 부터 함께 내보낸다(docs/ppt_roundtrip.md)
        self.assertEqual(r["slides"], ["2.3 설치 위치도: 도면 1", "범례", "2.7.1 데이터 집계 포인트: 도면 1", "2.1 HW 구성도"])
        names = [c.get("name") for c in slide_xml(out, 1).iter(f"{P}cNvPr")]
        for want in ("도면", "제목", "색 설명 상자", "설치 장비 목록", "카드 틀", "지시선", "위치점"):
            self.assertTrue(any(n.startswith(want) for n in names), want)
        self.assertTrue(any(re.match(r"\d+ 식품 물성 측정기\(신규\)", n) for n in names))     # 번호 원(카드 미포함)
        self.assertTrue(any(n.startswith("카드 ") for n in names))                         # 카드 묶음
        texts = [t.text for t in slide_xml(out, 4).iter(f"{A}t")]
        self.assertIn("데이터 수집장치", texts)
        self.assertTrue(any(n.startswith("연결선") for n in (c.get("name") for c in slide_xml(out, 4).iter(f"{P}cNvPr"))))
        collect = [c.get("name") for c in slide_xml(out, 3).iter(f"{P}cNvPr")]
        self.assertTrue(any(n.startswith("집계 영역") for n in collect))
        self.assertTrue(list(slide_xml(out, 3).iter(f"{A}headEnd")))                    # 집계 선의 화살촉(그림과 같다)

    def test_leader_shape_follows_layout(self):
        """지시선 모양(2026-11-20): 정하지 않았으면 점선, leader 가 solid 이면 PPT 지시선도 직선이다."""
        from diagram_ppt import export_pptx

        def leader_dashed():
            out = self.dir / "t.pptx"
            export_pptx(self.dir, out)
            sp = [s for s in slide_xml(out, 1).iter(f"{P}sp") if s.find(f".//{P}cNvPr").get("name").startswith("지시선")]
            self.assertTrue(sp)
            return [s.find(f".//{A}prstDash") is not None for s in sp]

        self.assertEqual(set(leader_dashed()), {True})
        lay = json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))
        (self.dir / "layout.json").write_text(json.dumps({**lay, "leader": "solid"}), encoding="utf-8")
        self.assertEqual(set(leader_dashed()), {False})

    def test_no_red_colors(self):
        from diagram_ppt import export_pptx
        out = self.dir / "t.pptx"
        export_pptx(self.dir, out)
        with zipfile.ZipFile(out) as z:
            colors = set()
            for n in z.namelist():
                if n.startswith("ppt/slides/slide") and n.endswith(".xml"):
                    colors |= set(re.findall(r'srgbClr val="([0-9A-F]{6})"', z.read(n).decode("utf-8")))
        self.assertTrue(colors)
        self.assertFalse([c for c in colors if is_red("#" + c)])

    def test_nothing_to_export(self):
        from diagram_ppt import export_pptx
        prj = json.loads((self.dir / "project.json").read_text(encoding="utf-8"))
        prj["equipment"] = []
        (self.dir / "project.json").write_text(json.dumps(prj, ensure_ascii=False), encoding="utf-8")
        for f in ("layout.json", "drawing.png", "collection.json"):
            (self.dir / f).unlink()
        with self.assertRaises(ValueError):
            export_pptx(self.dir, self.dir / "x.pptx")


if __name__ == "__main__":
    unittest.main()
