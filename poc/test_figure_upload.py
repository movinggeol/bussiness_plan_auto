"""그림을 이미지 파일로 주고받기 테스트(figure_upload.py, 2026-12-04 사용자 요청, docs/figure_image.md).
올린 그림은 사업계획서 반영 때 그 그림 자리에 자동 그림 대신 들어가고, 되돌리면 다시 도구가 그린다.

실행: python -m unittest test_figure_upload   (poc 폴더에서)
반영 통합 테스트는 samples/pulip 의 plan_v5.hwpx, project_fixture.json, collection_fixture.json 이 있을 때만 실행된다.
"""
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import figure_upload
from test_collection import PULIP, _collection, _drawing, _layout, _project
from test_draft import FORM

PURPLE = (112, 48, 160)          # 올린 그림의 색(문서에서 찾기 쉬운 색)


def _png(size=(300, 200), color=PURPLE + (255,), mode="RGBA") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


def _center(data: bytes) -> tuple:
    with Image.open(io.BytesIO(data)) as im:
        return im.convert("RGB").getpixel((im.width // 2, im.height // 2))


class TestStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        _project().save(self.dir / "project.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_list_and_remove(self):
        body = _png(color=(0, 0, 0, 0))                    # 투명한 그림은 흰 바탕으로 둔다(문서의 그림과 같은 바탕)
        item = figure_upload.save(self.dir, "hw", "고친 구성도.png", body)
        self.assertEqual((item["name"], item["w"], item["h"]), ("고친 구성도.png", 300, 200))
        self.assertEqual(list(figure_upload.listing(self.dir)), ["hw"])
        im = figure_upload.image(self.dir, "hw")
        self.assertEqual((im.mode, im.getpixel((5, 5))), ("RGB", (255, 255, 255)))
        self.assertEqual(figure_upload.doc_note(self.dir, "hw"), "올린 그림 '고친 구성도.png'")
        figure_upload.save(self.dir, "hw", "두번째.jpg", _png(mode="RGB", color=PURPLE))   # 다시 올리면 바꾼다
        self.assertEqual(figure_upload.listing(self.dir)["hw"]["name"], "두번째.jpg")
        self.assertTrue(figure_upload.remove(self.dir, "hw"))
        self.assertEqual(figure_upload.listing(self.dir), {})
        self.assertIsNone(figure_upload.image(self.dir, "hw"))
        self.assertFalse(figure_upload.remove(self.dir, "hw"))

    def test_keeps_resolution_and_jpeg_quality(self):
        """2026-12-04 사용자 요청(화질): 올린 그림은 문서의 기존 그림 화소 크기로 줄이지 않고 틀 비율만 맞춘다(fit_keep).
        JPEG 자리에는 높은 품질로 저장한다(encode_picture). 아주 큰 그림은 긴 변 UPLOAD_MAX 까지 줄인다."""
        from layout import UPLOAD_MAX, encode_picture, fit_keep
        im = Image.new("RGB", (3000, 1000), PURPLE)
        out = fit_keep(im, (600, 400))                                    # 기존 그림 600x400(3:2)
        self.assertEqual(out.size, (3000, 2000))                          # 너비는 그대로, 높이는 틀 비율로 흰 여백
        self.assertEqual(out.getpixel((1500, 1000)), PURPLE)
        self.assertEqual(out.getpixel((1500, 10)), (255, 255, 255))
        self.assertEqual(max(fit_keep(Image.new("RGB", (9000, 3000), PURPLE), (600, 200)).size), UPLOAD_MAX)
        # 글자 같은 가는 선: 높은 품질 JPEG 는 원본과 차이가 작다(기본 품질보다)
        from PIL import ImageChops, ImageDraw
        pic = Image.new("RGB", (400, 200), "white")
        ImageDraw.Draw(pic).text((10, 80), "ABC 가나다 123", fill=(0, 0, 0))
        def err(data):
            with Image.open(io.BytesIO(data)) as j:
                return sum(ImageChops.difference(pic, j.convert("RGB")).convert("L").getdata())
        low = io.BytesIO()
        pic.save(low, format="JPEG")
        self.assertLess(err(encode_picture(pic, "JPEG")), err(low.getvalue()) / 2)
        self.assertEqual(encode_picture(pic, "PNG")[1:4], b"PNG")

    def test_choose_auto_keeps_upload(self):
        """2026-12-07 사용자 요청(자동 그림과 올린 그림을 함께 관리): 넣을 그림을 자동 그림으로 골라도 올린 그림은 남고,
        반영에 쓰는 그림(image)과 알림(doc_note)만 자동 그림이 된다. 다시 올린 그림을 고르면 그 그림을 넣는다. 다시 올리면 올린 그림을 넣는다."""
        figure_upload.save(self.dir, "hw", "고친 구성도.png", _png())
        self.assertTrue(figure_upload.listing(self.dir)["hw"]["use"])
        figure_upload.set_use(self.dir, "hw", False)
        item = figure_upload.listing(self.dir)["hw"]
        self.assertEqual((item["name"], item["use"]), ("고친 구성도.png", False))
        self.assertIsNone(figure_upload.image(self.dir, "hw"))
        self.assertEqual(figure_upload.doc_note(self.dir, "hw"), "")
        self.assertIsNotNone(figure_upload.png_bytes(self.dir, "hw"))            # 작업판에 띄울 올린 그림은 남는다
        self.assertEqual(figure_upload.state(self.dir, "hw")["use"], False)      # 버전에도 고른 그림을 남긴다
        figure_upload.set_use(self.dir, "hw", True)
        self.assertEqual(_center(figure_upload.png_bytes(self.dir, "hw")), PURPLE)
        self.assertIsNotNone(figure_upload.image(self.dir, "hw"))
        self.assertNotIn("use", figure_upload.state(self.dir, "hw"))              # 올린 그림을 넣으면 전과 같은 버전 자료
        figure_upload.set_use(self.dir, "hw", False)
        figure_upload.save(self.dir, "hw", "다시.png", _png())
        self.assertTrue(figure_upload.listing(self.dir)["hw"]["use"])
        with self.assertRaises(figure_upload.UploadError):
            figure_upload.set_use(self.dir, "layout:없는도면", True)
        figure_upload.remove(self.dir, "hw")
        with self.assertRaises(figure_upload.UploadError):
            figure_upload.set_use(self.dir, "hw", True)                          # 올린 그림이 없으면 고를 수 없다
        # use 를 적지 않은 전 자료는 올린 그림을 넣는다
        figure_upload.save(self.dir, "hw", "전.png", _png())
        idx = self.dir / figure_upload.UPLOAD_DIR / figure_upload.INDEX
        data = json.loads(idx.read_text(encoding="utf-8"))
        data["hw"].pop("use")
        idx.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.assertTrue(figure_upload.listing(self.dir)["hw"]["use"])
        self.assertIsNotNone(figure_upload.image(self.dir, "hw"))

    def test_rejects_bad_files_and_keys(self):
        for key, name, body, msg in [("hw", "a.pptx", _png(), "그림 파일(PNG, JPG, BMP)"),
                                     ("hw", "a.png", b"not an image", "읽지 못했습니다"),
                                     ("hw", "a.png", b"", "비어 있습니다"),
                                     ("layout:없는도면", "a.png", _png(), "그림을 찾지 못했습니다")]:
            with self.assertRaises(figure_upload.UploadError) as cm:
                figure_upload.save(self.dir, key, name, body)
            self.assertIn(msg, str(cm.exception))
        self.assertEqual(figure_upload.listing(self.dir), {})


class TestServer(unittest.TestCase):
    def setUp(self):
        from collection import save_collection
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        _project().save(self.dir / "project.json")
        (self.dir / "layout.json").write_text(json.dumps(_layout(), ensure_ascii=False), encoding="utf-8")
        _drawing(self.dir)
        save_collection(self.dir, _collection())

    def tearDown(self):
        self._tmp.cleanup()

    def test_download_upload_and_revert(self):
        from layout_server import App
        app = App(self.dir)
        did = app.state()["drawing_id"]
        for key in ("hw", f"layout:{did}", f"collect:{did}"):
            r = app.figure_png(key)
            self.assertTrue(r["ok"] and not r["uploaded"], (key, r))
            self.assertTrue((self.dir / "out" / r["file"]).is_file())
        key = f"layout:{did}"
        auto = (self.dir / "out" / app.figure_png(key)["file"]).read_bytes()
        r = app.upload_figure(key, "고친 도면.png", _png())
        self.assertTrue(r["ok"], r)
        self.assertEqual(list(r["uploads"]), [key])
        self.assertEqual(app.state()["figure_uploads"][key]["name"], "고친 도면.png")
        down = app.figure_png(key)                         # 다운로드는 사업계획서에 넣는 그림(올린 그림)
        self.assertTrue(down["uploaded"])
        self.assertEqual(_center((self.dir / "out" / down["file"]).read_bytes()), PURPLE)
        self.assertFalse(app.upload_figure(key, "도면.pptx", b"PK")["ok"])
        r = app.figure_revert(key)
        self.assertTrue(r["removed"] and r["uploads"] == {}, r)
        self.assertEqual((self.dir / "out" / app.figure_png(key)["file"]).read_bytes(), auto)
        self.assertFalse(app.figure_png("layout:없음")["ok"])

    def test_upload_makes_version_and_image(self):
        """2026-12-04 사용자 요청: 올린 그림을 작업판(흰 도화지)에 띄우고, 버전으로도 불러온다.
        올리면 '이미지 올림' 버전이 생기고, 작업판용 그림(/api/figure/image)을 준다. 자동 그림으로 되돌린 뒤 그 버전을 복원하면
        올린 그림이 다시 생기고, 올린 그림이 없던 버전을 복원하면 지운다. 같은 그림을 같은 이름으로 다시 올리면 버전을 새로 만들지 않는다."""
        from diagram_versions import list_versions, restore_version, save_version
        from layout_server import App
        app = App(self.dir)
        key = "hw"
        plain = save_version(self.dir, key, "수동")                    # 올린 그림이 없는 버전
        self.assertIsNone(app.figure_image(key))
        r = app.upload_figure(key, "고친 구성도.png", _png())
        self.assertTrue(r["ok"] and r["version"]["created"], r)
        v = r["version"]["v"]
        self.assertEqual(list_versions(self.dir, key)[0]["source"], "이미지 올림")
        self.assertEqual(list_versions(self.dir, key)[0]["note"], "고친 구성도.png")
        self.assertEqual(_center(app.figure_image(key)), PURPLE)
        self.assertIsNone(app.figure_image("layout:없음"))
        self.assertFalse(app.upload_figure(key, "고친 구성도.png", _png())["version"]["created"])   # 같은 그림·같은 이름: 같은 버전
        app.figure_revert(key)
        self.assertEqual(app.versions(key)["current"], plain["v"])        # 되돌리면 올리기 전 버전과 같다
        restore_version(self.dir, key, v)
        self.assertEqual(figure_upload.listing(self.dir)[key]["name"], "고친 구성도.png")
        self.assertEqual(_center(app.figure_image(key)), PURPLE)
        self.assertEqual(app.versions(key)["current"], v)
        restore_version(self.dir, key, plain["v"])                    # 올린 그림이 없던 버전: 자동 그림으로
        self.assertNotIn(key, figure_upload.listing(self.dir))

    def test_choose_picture_to_insert(self):
        """2026-12-07 사용자 요청: 넣을 그림 고르기(/api/figure/use). 자동 그림을 고르면 다운로드는 자동 그림이고 올린 그림은 남는다.
        고른 상태는 버전에 남아, 자동 그림을 고른 버전을 복원하면 올린 그림은 있되 자동 그림을 넣는다."""
        from diagram_versions import restore_version, save_version
        from layout_server import App
        app = App(self.dir)
        key = f"layout:{app.state()['drawing_id']}"
        auto = (self.dir / "out" / app.figure_png(key)["file"]).read_bytes()
        app.upload_figure(key, "고친 도면.png", _png())
        r = app.figure_use(key, False)
        self.assertTrue(r["ok"] and r["uploads"][key]["use"] is False, r)
        self.assertEqual(app.state()["figure_uploads"][key]["use"], False)
        down = app.figure_png(key)
        self.assertFalse(down["uploaded"])
        self.assertEqual((self.dir / "out" / down["file"]).read_bytes(), auto)
        self.assertEqual(_center(app.figure_image(key)), PURPLE)            # 작업판에 띄울 올린 그림은 남는다
        v_auto = save_version(self.dir, key, "수동")
        self.assertTrue(v_auto["created"])                                  # 고른 그림이 바뀌면 다른 버전
        self.assertTrue(app.figure_use(key, True)["uploads"][key]["use"])
        self.assertTrue(app.figure_png(key)["uploaded"])
        restore_version(self.dir, key, v_auto["v"])
        self.assertEqual(figure_upload.listing(self.dir)[key]["use"], False)
        self.assertFalse(app.figure_use("layout:없음", True)["ok"])
        app.figure_revert(key)
        self.assertFalse(app.figure_use(key, True)["ok"])                   # 지운 뒤에는 고를 수 없다


@unittest.skipUnless((PULIP / "plan_v5.hwpx").exists() and (PULIP / "project_fixture.json").exists()
                     and (PULIP / "collection_fixture.json").exists(), "samples/pulip 사본이 없으면 건너뛴다")
class TestSync(unittest.TestCase):
    def test_uploaded_pictures_go_into_the_document(self):
        """올린 그림은 2.1·2.3·2.7.1 그림 자리에 자동 그림 대신 들어가고, 되돌리면 다시 도구가 그린다."""
        from diagrams import COLLECT_TAG, HW_TAG
        from hwpx_doc import HwpxDoc
        from layout import LAYOUT_TAG
        from sync_run import run_sync
        from workspace import list_drawings
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            shutil.copy2(PULIP / "project_fixture.json", pdir / "project.json")
            shutil.copy2(PULIP / "collection_fixture.json", pdir / "collection.json")
            _drawing(pdir, (825, 535))
            lay = {"drawing": "drawing.png", "zones": [{"process": "침지", "x": 0, "y": 0, "w": 825, "h": 535}],
                   "items": [{"eq": "data_collector", "kind": "new", "x": 300, "y": 300, "group": "g2"}]}
            (pdir / "layout.json").write_text(json.dumps(lay, ensure_ascii=False), encoding="utf-8")
            did = list_drawings(pdir)[0]["id"]
            keys = {"hw": HW_TAG, f"layout:{did}": LAYOUT_TAG, f"collect:{did}": COLLECT_TAG}
            for key in keys:
                figure_upload.save(pdir, key, key.split(":")[0] + ".png", _png((3000, 2000)))   # 문서의 그림보다 큰 그림
            r = run_sync(pdir, PULIP / "plan_v5.hwpx", pdir / "out" / "결과.hwpx")
            for key in keys:
                self.assertTrue(any(f"올린 그림 '{key.split(':')[0]}.png'" in x for x in r["lines"]), (key, r["lines"]))
            out = HwpxDoc(str(r["files"]["hwpx"]))
            for key, tag in keys.items():
                hit = out.find_picture(tag)
                self.assertIsNotNone(hit, key)
                self.assertEqual(_center(out.data[hit[2]]), PURPLE, key)     # 틀 비율에 맞춰 흰 여백을 둘러도 가운데는 올린 그림
                with Image.open(io.BytesIO(out.data[hit[2]])) as im:          # 화소를 줄이지 않는다(2026-12-04 사용자 요청: 화질)
                    self.assertTrue(im.width >= 3000 and im.height >= 2000, (key, im.size))
                    # 한글 PDF 도 화소를 줄이지 않게 높은 해상도 정보(2026-12-07: 300dpi 로 적으면 PDF 에서 2000화소로 줄었다)
                    self.assertGreater(im.info["dpi"][0], 1190, key)
            for key in keys:                                  # 넣을 그림을 자동 그림으로 고르면 올린 그림이 있어도 도구가 그린다(2026-12-07)
                figure_upload.set_use(pdir, key, False)
            r2 = run_sync(pdir, PULIP / "plan_v5.hwpx", pdir / "out" / "결과2.hwpx")
            self.assertFalse([x for x in r2["lines"] if "올린 그림" in x])
            out2 = HwpxDoc(str(r2["files"]["hwpx"]))
            for key, tag in keys.items():
                self.assertNotEqual(_center(out2.data[out2.find_picture(tag)[2]]), PURPLE, key)

    @unittest.skipUnless(FORM.exists(), "공고 양식 사본이 없으면 건너뛴다")
    def test_draft_keeps_uploaded_pixels(self):
        """회귀(2026-12-07 사용자 요청: HW 구성도를 이미지로 올렸을 때 화질 유지). 공고 양식에 처음 반영(양식 초안)하면 올린 그림도
        도구 그림처럼 shrink_for_page(2000화소)로 줄여, 3200화소 그림이 2000화소로 들어갔다. 이제 화소를 그대로 두고(keep_size)
        해상도 정보를 UPLOAD_DPI 로 적는다(한글 PDF 가 300dpi 로 다시 뽑지 않게)."""
        from diagrams import HW_TAG
        from hwpx_doc import HwpxDoc
        from layout import LAYOUT_TAG
        from sync_run import run_sync
        from workspace import list_drawings
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            shutil.copy2(PULIP / "project_fixture.json", pdir / "project.json")
            shutil.copy2(PULIP / "collection_fixture.json", pdir / "collection.json")
            _drawing(pdir, (825, 535))
            lay = {"drawing": "drawing.png", "zones": [{"process": "침지", "x": 0, "y": 0, "w": 825, "h": 535}],
                   "items": [{"eq": "data_collector", "kind": "new", "x": 300, "y": 300, "group": "g2"}]}
            (pdir / "layout.json").write_text(json.dumps(lay, ensure_ascii=False), encoding="utf-8")
            did = list_drawings(pdir)[0]["id"]
            keys = {"hw": HW_TAG, f"layout:{did}": LAYOUT_TAG}
            for key in keys:
                figure_upload.save(pdir, key, "큰 그림.png", _png((3200, 2400)))
            r = run_sync(pdir, FORM, pdir / "out" / "초안.hwpx")
            out = HwpxDoc(str(r["files"]["hwpx"]))
            for key, tag in keys.items():
                with Image.open(io.BytesIO(out.data[out.find_picture(tag)[2]])) as im:
                    self.assertEqual(im.size, (3200, 2400), key)
                    self.assertGreater(im.info["dpi"][0], 1190, key)        # hwpx_doc.UPLOAD_DPI


if __name__ == "__main__":
    unittest.main()
