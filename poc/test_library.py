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
        """양식 초안의 그림 자동 채우기(2026-11-24): 그림 없는 설비에 이름이 같은 그림만 넣는다.
        이름이 같은 그림이 여럿이면 그중 무작위 하나이고, 같은 고객사에서는 늘 같은 그림이다(2026-11-30, pick_same)."""
        from library import fill_pictures, pick_same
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
        col_pick = pick_same("데이터수집장치", pdir.name, self.root)
        self.assertIn(col_pick, ["데이터 수집장치/1.png", "데이터 수집장치/2.png"])
        self.assertEqual(filled, [("데이터수집장치", col_pick), ("모바일", "모바일1.png"),   # 파일이 없는 그림도 채운다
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

class TestIconFolder(unittest.TestCase):
    """NAS 아이콘 폴더(0. 공용 자료\\아이콘, 2026-11-30): 파일 이름이 명칭, "명칭 (2)"는 같은 설비의 다른 그림. 임시 폴더로 시험한다."""

    def setUp(self):
        from unittest import mock
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.icons = base / "아이콘"
        self.icons.mkdir()
        for name, color in (("데이터 수집장치.png", "#101010"), ("데이터 수집장치 (2).png", "#202020"), ("온도 데이터 수집장치.png", "#303030"),
                            ("데이터 저장장치.png", "#404040"), ("PLC.png", "#505050"), ("청소기.jpg", "#606060")):
            _png(self.icons / name, color)
        self.photos = base / "images"                                   # 옛 원천(범례 생성기 사진 폴더)
        for rel, color in (("데이터 수집장치/1.png", "#101010"), ("데이터 수집장치/2.png", "#707070"), ("PLC.png", "#808080")):
            _png(self.photos / rel, color)
        self._env = mock.patch.dict(os.environ, {"BPA_ICON_DIR": str(self.icons), "BPA_ICON_DECK": ""})
        self._env.start()
        os.environ.pop("BPA_LIBRARY_DIR", None)

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def test_labels_and_similar_order(self):
        items = list_library("데이터수집장치")
        self.assertEqual([(i["path"], i["label"], i["match"]) for i in items[:3]],
                         [("아이콘/데이터 수집장치.png", "데이터 수집장치", "exact"), ("아이콘/데이터 수집장치 (2).png", "데이터 수집장치", "exact"),
                          ("아이콘/온도 데이터 수집장치.png", "온도 데이터 수집장치", "partial")])
        self.assertEqual(items[3]["label"], "데이터 저장장치")                     # 나머지는 이름이 비슷한 순서
        self.assertEqual({i["label"] for i in items[4:]}, {"PLC", "청소기"})
        self.assertEqual(len(items), 6)                                          # 아이콘 폴더가 있으면 옛 원천은 보이지 않는다

    def test_find_only_close(self):
        self.assertEqual([i["label"] for i in list_library("수집", close_only=True)],
                         ["데이터 수집장치", "데이터 수집장치", "온도 데이터 수집장치"])
        self.assertEqual([i["label"] for i in list_library("plc", close_only=True)], ["PLC"])
        self.assertEqual(list_library("없는것", close_only=True), [])

    def test_read_icon_only_inside_folder(self):
        self.assertTrue(read_library("아이콘/PLC.png").startswith(b"\x89PNG"))
        for bad in ("아이콘/../images/PLC.png", "아이콘/없음.png", "아이콘/하위/PLC.png"):
            with self.assertRaises(LibraryError):
                read_library(bad)

    def test_empty_icon_folder_falls_back(self):
        empty = Path(self._tmp.name) / "빈 아이콘"
        empty.mkdir()
        os.environ["BPA_ICON_DIR"] = str(empty)
        os.environ["BPA_LIBRARY_DIR"] = str(self.photos)
        self.assertEqual([i["path"] for i in list_library("PLC") if i["match"] == "exact"], ["PLC.png"])

    def test_explicit_library_root_skips_default_icon_folder(self):
        """사진 폴더를 따로 정하면(인자, BPA_LIBRARY_DIR) 기본 아이콘 폴더(NAS)는 보지 않는다(시험이 실제 NAS 를 읽지 않게)."""
        from library import icon_dir
        os.environ.pop("BPA_ICON_DIR")
        self.assertIsNone(icon_dir(root_given=True))
        os.environ["BPA_LIBRARY_DIR"] = str(self.photos)
        self.assertIsNone(icon_dir())

    def test_pick_same_is_random_but_stable(self):
        from library import pick_same
        both = {"아이콘/데이터 수집장치.png", "아이콘/데이터 수집장치 (2).png"}
        picks = {pick_same("데이터 수집장치", f"고객사{i}") for i in range(20)}
        self.assertEqual(picks, both)                                            # 고객사마다 다르게(무작위로) 고른다
        self.assertEqual(pick_same("데이터 수집장치", "가"), pick_same("데이터수집장치", "가"))   # 같은 고객사·이름은 늘 같다
        self.assertIsNone(pick_same("온도", "가"))                                # 일부만 같은 이름은 고르지 않는다

    def _img(self, color="#a0a0a0", fmt="PNG") -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", (12, 8), color).save(buf, fmt)
        return buf.getvalue()

    def test_add_icon_new_files_only(self):
        from library import add_icon
        r = add_icon("데이터 수집장치", "새.png", self._img())
        self.assertEqual(r["path"], "아이콘/데이터 수집장치 (3).png")             # 같은 명칭은 다음 번호(같은 설비의 다른 그림)
        self.assertEqual(add_icon("새 설비", "x.jpeg", self._img(fmt="JPEG"))["path"], "아이콘/새 설비.jpg")
        self.assertEqual(add_icon("새 설비 (5)", "y.png", self._img("#0000ff"))["path"], "아이콘/새 설비 (2).png")   # 번호는 도구가 정한다
        self.assertEqual(add_icon('a/b:c', "z.png", self._img("#00ff00"))["label"], "a b c")
        before = (self.icons / "데이터 수집장치.png").read_bytes()
        with self.assertRaises(LibraryError):
            add_icon("데이터 수집장치", "같은.png", before)                       # 같은 명칭에 같은 그림은 더하지 않는다
        self.assertEqual((self.icons / "데이터 수집장치.png").read_bytes(), before)
        for name, fn, body in (("", "a.png", self._img()), ("x", "a.gif", self._img()), ("x", "a.png", b"not image")):
            with self.assertRaises(LibraryError):
                add_icon(name, fn, body)
        self.assertEqual([i["label"] for i in list_library("새 설비") if i["match"] == "exact"], ["새 설비", "새 설비"])

    def test_export_icons_once(self):
        from library import export_icons
        dest = Path(self._tmp.name) / "옮길 곳"
        dest.mkdir()
        _png(dest / "PLC.png", "#808080")                                       # 같은 명칭·같은 그림은 이미 있다
        preview = export_icons(dest, self.photos)
        self.assertEqual(sorted(dest.iterdir()), [dest / "PLC.png"])             # 미리 보기는 쓰지 않는다
        self.assertEqual([(i["label"], i["name"], i["action"]) for i in preview["items"]],
                         [("PLC", "", "skip"), ("데이터 수집장치", "데이터 수집장치.png", "copy"),
                          ("데이터 수집장치", "데이터 수집장치 (2).png", "copy")])
        r = export_icons(dest, self.photos, apply=True)
        self.assertEqual(r["copied"], 2)
        self.assertEqual(sorted(p.name for p in dest.iterdir()), ["PLC.png", "데이터 수집장치 (2).png", "데이터 수집장치.png"])
        self.assertEqual(export_icons(dest, self.photos, apply=True)["copied"], 0)   # 다시 해도 같은 그림은 넣지 않는다

    def test_server_find_and_add(self):
        from layout_server import App
        pdir = Path(self._tmp.name) / "고객사"
        pdir.mkdir()
        Project("c", "b", ["가"], [Equipment("col", "데이터 수집장치", qty_new={"가": 1})]).save(pdir / "project.json")
        app = App(pdir)
        r = app.library_list("데이터 수집장치", "청소")
        self.assertEqual(([i["label"] for i in r["items"]], r["source"], r["icon_dir"]), (["청소기"], "icons", str(self.icons)))
        add = app.library_add("허브", "h.png", self._img())
        self.assertTrue(add["ok"], add)
        self.assertTrue((self.icons / "허브.png").is_file())
        self.assertFalse(app.library_add("허브", "h.txt", b"x")["ok"])
        self.assertTrue(app.edit_equipment("library", "col", {"path": "아이콘/허브.png"})["ok"])   # 고르면 고객사 폴더로 복사


class TestPresets(unittest.TestCase):
    """설비 추가 창의 자주 쓰는 설비(library.equipment_presets, 2026-11-27 시연 회의)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.lib = base / "images"
        for rel in ("데이터 수집장치/1.png", "데이터 수집장치/2.png", "데이터 수집장치/3.png", "PLC.png"):
            _png(self.lib / rel)
        self.ws = base / "ws"
        for cid, items in (("가", [Equipment("a", "데이터수집장치", model="Q-1", unit_price=550000, maker="큐", qty_new={"-": 1})]),
                           ("나", [Equipment("b", "데이터 수집장치", model="Q-2", unit_price=600000, qty_new={"-": 1}),
                                   Equipment("c", "청소기", unit_price=10, qty_new={"-": 1}),
                                   Equipment("n", "LAN 공사", unit_price=5, qty_new={"-": 1}, cost_type="NW")]),
                           ("다", [])):
            (self.ws / cid).mkdir(parents=True)
            Project(cid, "사업", [], items).save(self.ws / cid / "project.json")
        os.utime(self.ws / "가" / "project.json", (1, 1))                           # 나가 더 최근에 고쳤다

    def tearDown(self):
        self._tmp.cleanup()

    def test_used_values_then_library_with_stable_random_picture(self):
        from library import equipment_presets
        r = equipment_presets(self.ws / "다", self.lib)
        by = {i["name"]: i for i in r["items"]}
        self.assertEqual(r["library_error"], "")
        self.assertEqual(r["items"][0]["name"], "데이터 수집장치")                 # 두 곳에서 쓴 것이 맨 앞, 이름은 최근 고객사의 표기
        top = r["items"][0]
        self.assertEqual((top["count"], top["values"]["model"], top["values"]["unit_price"], top["pictures"]), (2, "Q-2", 600000, 3))
        self.assertIn(top["pick"], ["데이터 수집장치/1.png", "데이터 수집장치/2.png", "데이터 수집장치/3.png"])
        self.assertEqual(equipment_presets(self.ws / "다", self.lib)["items"][0]["pick"], top["pick"])   # 같은 고객사는 늘 같은 그림
        self.assertEqual((by["청소기"]["pick"], by["청소기"]["count"]), (None, 1))       # 같은 이름의 사진이 없다
        self.assertEqual((by["PLC"]["values"], by["PLC"]["pick"]), (None, "PLC.png"))      # 라이브러리에만 있는 이름
        self.assertNotIn("LAN 공사", by)                                                # N/W 항목은 넣지 않는다
        picks = {equipment_presets(self.ws / c, self.lib)["items"][0]["pick"] for c in ("다", "가", "나")}
        self.assertTrue(picks <= {"데이터 수집장치/1.png", "데이터 수집장치/2.png", "데이터 수집장치/3.png"})

    def test_sources_by_company_newest_first(self):
        """값이 서로 다른 고객사가 여럿이면 sources 로 모두 준다(최근 고객사 먼저, 값이 같은 고객사는 하나만). 화면이 '값 출처'에서 고른다
        (2026-12-02 사용자 점검)."""
        from library import equipment_presets
        (self.ws / "라").mkdir()
        Project("라", "사업", [], [Equipment("x", "데이터 수집장치", model="Q-2", unit_price=600000, qty_new={"-": 1})]).save(self.ws / "라" / "project.json")
        os.utime(self.ws / "라" / "project.json", (2, 2))
        r = equipment_presets(self.ws / "다", self.lib)
        by = {i["name"]: i for i in r["items"]}
        top = r["items"][0]
        self.assertEqual(([(s["company"], s["values"]["model"]) for s in top["sources"]], top["count"]), ([("나", "Q-2"), ("가", "Q-1")], 3))
        self.assertEqual(top["values"], top["sources"][0]["values"])
        self.assertEqual((len(by["청소기"]["sources"]), by["PLC"]["sources"]), (1, []))

    def test_other_company_pictures(self):
        """라이브러리 창에 같은 작업 폴더의 다른 고객사 설비 그림도 나온다(2026-12-02 사용자 점검: 다른 고객사의 그림이 나오지 않았다).
        마스터에 적힌 images/ 의 그림만, 지금 고객사는 빼고. 고르면 지금 고객사 폴더로 복사한다. 다른 폴더의 파일은 읽지 않는다."""
        from unittest import mock

        from layout_server import App
        ga = self.ws / "가"
        _png(ga / "images" / "a.png", "#ff8800")
        prj = Project.load(ga / "project.json")
        prj.equipment[0].image = "images/a.png"
        prj.save(ga / "project.json")
        _png(self.ws / "나" / "images" / "c.png")                                   # 마스터에 적히지 않은 파일은 보이지 않는다
        Project("다", "사업", [], [Equipment("d", "PLC", qty_new={"-": 1})]).save(self.ws / "다" / "project.json")
        here = self.ws / "다"
        co = [(i["path"], i["label"], i["company"], i["match"]) for i in list_library("데이터 수집장치", self.lib, pdir=here) if i["company"]]
        self.assertEqual(co, [("고객사/가/a.png", "데이터수집장치", "가", "exact")])
        self.assertFalse(any(i["company"] for i in list_library("데이터 수집장치", self.lib)))      # 고객사 폴더를 주지 않으면 없다
        self.assertFalse(any(i["company"] for i in list_library("데이터 수집장치", self.lib, pdir=ga)))   # 지금 고객사의 그림은 빼고
        self.assertTrue(read_library("고객사/가/a.png", self.lib, pdir=here).startswith(b"\x89PNG"))
        for bad in ("고객사/가/../가/images/a.png", "고객사/../가/a.png", "고객사/가/project.json", "고객사/다/a.png", "고객사/없음/a.png",
                    "고객사/나/x.png", "고객사/가/"):
            with self.assertRaises(LibraryError, msg=bad):
                read_library(bad, self.lib, pdir=here)
        with self.assertRaises(LibraryError):
            read_library("고객사/가/a.png", self.lib)                                  # 고객사 폴더 없이는 라이브러리 안의 경로로 본다
        with mock.patch.dict(os.environ, {"BPA_LIBRARY_DIR": str(self.lib), "BPA_ICON_DECK": ""}):
            app = App(here)
            listed = app.library_list("데이터 수집장치")
            self.assertIn("고객사/가/a.png", [i["path"] for i in listed["items"]])
            self.assertIsNotNone(app.library_file("고객사/가/a.png"))
            self.assertIsNone(app.library_file("고객사/다/a.png"))
            r = app.edit_equipment("library", "d", {"path": "고객사/가/a.png"})
            self.assertTrue(r["ok"], r)
        e = Project.load(here / "project.json").find("PLC")
        self.assertEqual((here / e.image).read_bytes(), (ga / "images" / "a.png").read_bytes())   # 지금 고객사 폴더로 복사했다

    def test_library_unreachable_still_lists_used(self):
        from library import equipment_presets
        old = os.environ.get("BPA_ICON_DECK")
        os.environ["BPA_ICON_DECK"] = ""
        try:
            r = equipment_presets(self.ws / "다", self.lib / "없음")
        finally:
            if old is None:
                os.environ.pop("BPA_ICON_DECK", None)
            else:
                os.environ["BPA_ICON_DECK"] = old
        self.assertTrue(r["library_error"])
        self.assertEqual([i["name"] for i in r["items"]], ["데이터 수집장치", "청소기"])


if __name__ == "__main__":
    unittest.main()
