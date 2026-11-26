"""라이브러리 사진 고르기(library.py, milestones M7) 테스트.

실행: python -m unittest test_library   (poc 폴더에서)
시험용 라이브러리를 임시 폴더에 만든다(NAS 에 접속하지 않는다).
"""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from equipment import Equipment, Project
from library import LibraryError, list_library, read_library


def _png(path: Path, color="#3060c0"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (30, 20), color).save(path)


class TestLibrary(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "images"
        for rel in ("데이터 수집장치/1.png", "데이터 수집장치/2.png", "온도 데이터 수집장치/1.png", "PLC.png", "모바일1.png", "PC(1).png"):
            _png(self.root / rel)
        (self.root / "설명.txt").write_text("그림 아님", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_same_name_first_then_partial(self):
        items = list_library("데이터수집장치", self.root)                      # 띄어쓰기 무시
        self.assertEqual([(i["path"], i["match"]) for i in items[:3]],
                         [("데이터 수집장치/1.png", "exact"), ("데이터 수집장치/2.png", "exact"), ("온도 데이터 수집장치/1.png", "partial")])
        self.assertEqual(len(items), 6)                                         # 그림 파일만
        self.assertEqual([i["label"] for i in list_library("모바일", self.root) if i["match"] == "exact"], ["모바일"])   # 끝 번호를 뗀다
        self.assertEqual([i["path"] for i in list_library("PC", self.root) if i["match"] == "exact"], ["PC(1).png"])

    def test_read_only_inside_library(self):
        self.assertTrue(read_library("PLC.png", self.root).startswith(b"\x89PNG"))
        for bad in ("../images/PLC.png/../../x.png", "설명.txt", "없는.png", "../" + self.root.name + "/../secret.png"):
            with self.assertRaises(LibraryError):
                read_library(bad, self.root)

    def test_missing_library(self):
        with self.assertRaises(LibraryError):
            list_library("PLC", self.root / "없음")

    def _deck(self) -> Path:
        """시험용 아이콘 모음: 1쪽(제목 "아이콘")에 그림 둘과 이름표 둘, 2쪽(제목 없음)에 그림 하나."""
        import zipfile
        ns = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
              'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
              'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')

        def pic(rid, x, y, crop=""):
            return (f'<p:pic><p:nvPicPr><p:cNvPr id="1" name="p"/></p:nvPicPr><p:blipFill><a:blip r:embed="{rid}"/>{crop}</p:blipFill>'
                    f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="100" cy="100"/></a:xfrm></p:spPr></p:pic>')

        def text(x, y, *lines):
            body = "".join(f"<a:p><a:r><a:t>{s}</a:t></a:r></a:p>" for s in lines)
            return (f'<p:sp><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="100" cy="30"/></a:xfrm></p:spPr>'
                    f'<p:txBody>{body}</p:txBody></p:sp>')

        def slide(inner):
            return f'<p:sld {ns}><p:cSld><p:spTree>{inner}</p:spTree></p:cSld></p:sld>'

        rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Target="../media/a.png"/><Relationship Id="rId2" Target="../media/b.png"/></Relationships>')
        buf = io.BytesIO()
        Image.new("RGB", (40, 20), "#208040").save(buf, "PNG")
        deck = Path(self._tmp.name) / "아이콘모음.pptx"            # 사진 폴더(images)에서 두 단계 위는 아니므로 환경변수로 가리킨다
        with zipfile.ZipFile(deck, "w") as z:
            z.writestr("ppt/slides/slide1.xml", slide(
                text(500, 0, "아이콘") + pic("rId1", 0, 100) + text(0, 210, "클라우드 서버", "CLOUD SERVER")
                + pic("rId2", 1000, 100, '<a:srcRect l="50000"/>') + text(1000, 210, "허브(데모센터)")))
            z.writestr("ppt/slides/_rels/slide1.xml.rels", rels)
            z.writestr("ppt/slides/slide2.xml", slide(pic("rId1", 0, 100) + text(0, 210, "화면 예시")))
            z.writestr("ppt/slides/_rels/slide2.xml.rels", rels)
            z.writestr("ppt/media/a.png", buf.getvalue())
            z.writestr("ppt/media/b.png", buf.getvalue())
        return deck

    def test_icon_deck_pictures_follow_nearest_label(self):
        """아이콘 모음(Figma "아이콘_모음"의 원본 PPT)의 그림도 라이브러리 목록에 나온다(2026-11-24)."""
        old = os.environ.get("BPA_ICON_DECK")
        os.environ["BPA_ICON_DECK"] = str(self._deck())
        try:
            items = list_library("Cloud Server", self.root)                     # 이름표의 어느 줄과 같아도 같은 이름
            self.assertEqual((items[0]["path"], items[0]["label"], items[0]["match"]),
                             ("아이콘모음/클라우드 서버/1-1.png", "클라우드 서버", "exact"))
            self.assertEqual(len(items), 6 + 2)                                 # 제목 "아이콘"이 없는 쪽의 그림은 빼고
            hub = [i for i in list_library("허브", self.root) if i["match"] == "exact"]
            self.assertEqual([i["path"] for i in hub], ["아이콘모음/허브(데모센터)/1-2.png"])   # 괄호 설명은 떼고 견준다
            with Image.open(io.BytesIO(read_library(hub[0]["path"], self.root))) as im:
                self.assertEqual(im.size, (20, 20))                             # PowerPoint 에서 자른 범위만
            with self.assertRaises(LibraryError):
                read_library("아이콘모음/없음/9-9.png", self.root)
            self.assertEqual(len(list_library("허브", self.root / "없음")), 2)   # 사진 폴더가 없어도 아이콘 모음은 쓴다
            os.environ["BPA_ICON_DECK"] = ""                                    # 빈 값이면 쓰지 않는다
            self.assertEqual(len(list_library("허브", self.root)), 6)
        finally:
            if old is None:
                os.environ.pop("BPA_ICON_DECK", None)
            else:
                os.environ["BPA_ICON_DECK"] = old

    def test_fill_pictures_only_for_missing_and_same_name(self):
        """양식 초안의 그림 자동 채우기(2026-11-24): 그림 없는 설비에 이름이 같은 첫 그림만 넣는다."""
        from library import fill_pictures
        pdir = Path(self._tmp.name) / "고객사"
        pdir.mkdir()
        _png(pdir / "images" / "own.png", "#101010")
        Project("c", "b", ["가"], [Equipment("col", "데이터수집장치", qty_new={"가": 1}),             # 띄어쓰기만 다른 이름
                                   Equipment("temp", "온도 수집장치", qty_new={"가": 1}),              # 일부만 같은 이름
                                   Equipment("hub", "허브", qty_existing={"가": 1}, image="images/own.png"),  # 그림이 이미 있다
                                   Equipment("gone", "모바일", qty_existing={"가": 1}, image="images/없음.png")]).save(pdir / "project.json")
        (pdir / "collection.json").write_text(json.dumps({"office": ["PC", "관제 화면"], "groups": [
            {"id": "g1", "collector": "col", "kind": "new", "targets": ["침지조"], "plc": True}]}, ensure_ascii=False), encoding="utf-8")
        filled, left = fill_pictures(pdir, self.root)
        self.assertEqual(filled, [("데이터수집장치", "데이터 수집장치/1.png"), ("모바일", "모바일1.png"),   # 파일이 없는 그림도 채운다
                                  ("PC", "PC(1).png"), ("PLC", "PLC.png")])     # 수집 구성의 자유 글자 장치(사무실 기기, PLC)
        pics = json.loads((pdir / "collection.json").read_text(encoding="utf-8"))["pictures"]
        self.assertEqual(sorted(pics), ["PC", "PLC"])                           # 같은 이름이 없는 "침지조", "관제 화면"은 그대로
        self.assertTrue(all((pdir / v).is_file() for v in pics.values()))
        self.assertEqual(left, ["온도 수집장치"])                                 # 일부만 같은 그림은 넣지 않는다
        prj = Project.load(pdir / "project.json")
        self.assertEqual([e.image for e in prj.equipment], ["images/col.png", "", "images/own.png", "images/gone.png"])
        self.assertTrue((pdir / "images" / "col.png").is_file())
        self.assertEqual(len(list((pdir / "backup").iterdir())), 1)             # 사본은 한 번만 남긴다
        self.assertEqual(fill_pictures(pdir, self.root), ([], ["온도 수집장치"]))   # 다시 해도 바뀌지 않는다
        self.assertEqual(len(list((pdir / "backup").iterdir())), 1)
        with self.assertRaises(LibraryError):
            fill_pictures(pdir, self.root / "없음")                              # 채울 설비가 있는데 라이브러리가 없다

    def test_server_lists_and_copies_into_project(self):
        from layout_server import App
        pdir = Path(self._tmp.name) / "고객사"
        pdir.mkdir()
        Project("c", "b", ["가"], [Equipment("col", "데이터 수집장치", qty_new={"가": 1})]).save(pdir / "project.json")
        old = os.environ.get("BPA_LIBRARY_DIR")
        os.environ["BPA_LIBRARY_DIR"] = str(self.root)
        try:
            app = App(pdir)
            listed = app.library_list("데이터 수집장치")
            self.assertTrue(listed["ok"])
            self.assertEqual(listed["items"][0]["path"], "데이터 수집장치/1.png")
            self.assertIsNotNone(app.library_file("PLC.png"))
            self.assertIsNone(app.library_file("../x.png"))
            r = app.edit_equipment("library", "col", {"path": "데이터 수집장치/2.png"})
            self.assertTrue(r["ok"], r)
            e = Project.load(pdir / "project.json").find("데이터 수집장치")
            self.assertTrue(e.image.startswith("images/"))                     # 고객사 폴더로 복사했다
            with Image.open(io.BytesIO((pdir / e.image).read_bytes())) as im:
                self.assertEqual(im.size, (30, 20))
            self.assertFalse(app.edit_equipment("library", "col", {"path": "../밖.png"})["ok"])
        finally:
            if old is None:
                os.environ.pop("BPA_LIBRARY_DIR", None)
            else:
                os.environ["BPA_LIBRARY_DIR"] = old


if __name__ == "__main__":
    unittest.main()
