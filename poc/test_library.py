"""라이브러리 사진 고르기(library.py, milestones M7) 테스트.

실행: python -m unittest test_library   (poc 폴더에서)
시험용 라이브러리를 임시 폴더에 만든다(NAS 에 접속하지 않는다).
"""
import io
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
