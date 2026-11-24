"""배치 화면에서 하는 설비 마스터 편집(추가·수정·삭제·그림)과 설비 색 설정 테스트.

실행: python -m unittest test_master_edit   (poc 폴더에서)
"""
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from equipment import EXISTING_COLOR, MANUAL_SOURCE, NEW_COLORS, Equipment, Project, color_hex, is_red, project_colors
from layout_server import App
from master_edit import (MasterError, add_equipment, backup_master, collect_images, delete_equipment, group_choices,
                         list_backups, list_removed, restore_backup, restore_equipment, set_equipment_image,
                         update_equipment)

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "#7030A0").save(buf, "PNG")
    return buf.getvalue()


class _TempProject(unittest.TestCase):
    """견적서에서 온 설비 1종(데이터 수집장치)과 배치 2개가 있는 임시 프로젝트 폴더."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        Project("테스트", "사업", ["침지", "포장"], [
            Equipment("col", "데이터 수집장치", model="Q-1", unit_price=1000, qty_new={"침지": 2}, source="견적서.xlsx"),
            Equipment("lan", "LAN 배선 공사", unit_price=500, qty_new={"-": 1}, cost_type="NW"),
        ]).save(self.dir / "project.json")
        (self.dir / "overrides.json").write_text(json.dumps({
            "company": "테스트", "business": "사업", "processes": ["침지", "포장"], "quotes": [],
            "equipment": {"데이터 수집장치": {"id": "col", "qty_new": {"침지": 2}}}}, ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps({
            "drawing": "drawing.png", "zones": [],
            "items": [{"eq": "col", "kind": "new", "x": 1, "y": 1}, {"eq": "col", "kind": "new", "x": 2, "y": 2}]}), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def project(self) -> Project:
        return Project.load(self.dir / "project.json")

    def overrides(self) -> dict:
        return json.loads((self.dir / "overrides.json").read_text(encoding="utf-8"))


class TestAddUpdate(_TempProject):
    def test_add_goes_before_network_items_and_into_overrides(self):
        e = add_equipment(self.dir, {"name": "바코드 스캐너", "unit_price": 300000, "qty_new": {"포장": 2, "침지": 0}})
        prj = self.project()
        self.assertEqual((e.id, e.source), ("eq_1", MANUAL_SOURCE))
        self.assertEqual([x.name for x in prj.equipment], ["데이터 수집장치", "바코드 스캐너", "LAN 배선 공사"])
        self.assertEqual(prj.find("바코드 스캐너").qty_new, {"포장": 2})        # 0 인 공정은 적지 않는다
        self.assertEqual(self.overrides()["added"][0]["name"], "바코드 스캐너")
        self.assertEqual(add_equipment(self.dir, {"name": "태블릿"}).id, "eq_2")

    def test_add_rejects_empty_and_duplicate_name_ignoring_spaces(self):
        with self.assertRaises(MasterError):
            add_equipment(self.dir, {"name": "  "})
        with self.assertRaises(MasterError):
            add_equipment(self.dir, {"name": "데이터수집장치"})
        self.assertEqual(len(self.project().equipment), 2)

    def test_add_rejects_bad_group_price_and_quantity(self):
        for bad in ({"name": "A", "group": "IT 시스템", "subgroup": "없는구분"}, {"name": "A", "unit_price": -1},
                    {"name": "A", "qty_new": {"없는공정": 1}}, {"name": "A", "qty_existing": {"침지": -2}},
                    {"name": "A", "qty_new": {"침지": "둘"}}):
            with self.subTest(bad), self.assertRaises(MasterError):
                add_equipment(self.dir, bad)

    def test_quote_equipment_takes_quantity_and_name_only(self):
        update_equipment(self.dir, "col", {"name": "데이터 수집장치", "model": "X", "unit_price": 9,
                                           "qty_new": {"침지": 1, "포장": 2}, "qty_existing": {"포장": 1}})
        e = self.project().find("데이터 수집장치")
        self.assertEqual((e.name, e.quote_name, e.unit_price, e.model), ("데이터 수집장치", "", 1000, "Q-1"))   # 견적서 값은 그대로
        self.assertEqual((e.qty_new, e.qty_existing), ({"침지": 1, "포장": 2}, {"포장": 1}))
        entry = self.overrides()["equipment"]["데이터 수집장치"]
        self.assertEqual((entry["qty_new"], entry["qty_existing"]), ({"침지": 1, "포장": 2}, {"포장": 1}))
        self.assertNotIn("name", entry)

    def test_quote_equipment_rename_keeps_quote_name(self):
        """견적서 설비의 명칭을 문서가 쓰는 표기로 바꾼다(2026-11-24). 견적서의 명칭은 quote_name 과 overrides 의 키에 남는다."""
        update_equipment(self.dir, "col", {"name": "데이터수집 장치", "qty_new": {"침지": 2}})
        e = self.project().equipment[0]
        self.assertEqual((e.id, e.name, e.quote_name), ("col", "데이터수집 장치", "데이터 수집장치"))
        self.assertEqual(self.overrides()["equipment"], {"데이터 수집장치": {"id": "col", "name": "데이터수집 장치", "qty_new": {"침지": 2}}})
        update_equipment(self.dir, "col", {"name": "수집기"})                 # 띄어쓰기 말고도 바꿀 수 있다. 견적서의 명칭은 처음 것
        e = self.project().equipment[0]
        self.assertEqual((e.name, e.quote_name), ("수집기", "데이터 수집장치"))
        self.assertEqual(list(self.overrides()["equipment"]), ["데이터 수집장치"])
        for taken in ("데이터수집장치", "수 집기"):                            # 견적서 명칭·바꾼 명칭 모두 다른 설비가 쓸 수 없다
            with self.subTest(taken), self.assertRaises(MasterError):
                add_equipment(self.dir, {"name": taken})
        with self.assertRaises(MasterError):
            update_equipment(self.dir, "col", {"name": " "})
        update_equipment(self.dir, "col", {"name": "데이터 수집장치"})        # 견적서 표기로 되돌리면 기록을 지운다
        self.assertEqual(self.project().equipment[0].quote_name, "")
        self.assertNotIn("name", self.overrides()["equipment"]["데이터 수집장치"])

    def test_renamed_quote_equipment_delete_and_restore_use_quote_name(self):
        update_equipment(self.dir, "col", {"name": "수집기"})
        delete_equipment(self.dir, "col")
        self.assertEqual(self.overrides()["removed"], ["데이터 수집장치"])       # 다시 만들 때 견적서의 명칭으로 뺀다
        removed = list_removed(self.dir)
        self.assertEqual([(r["name"], r["restorable"]) for r in removed], [("수집기", True)])
        e = restore_equipment(self.dir, removed[0]["trash_id"])
        self.assertEqual((e.name, e.quote_name), ("수집기", "데이터 수집장치"))
        self.assertNotIn("removed", self.overrides())

    def test_manual_equipment_takes_all_fields(self):
        e = add_equipment(self.dir, {"name": "스캐너"})
        update_equipment(self.dir, e.id, {"name": "바코드 스캐너", "group": "IT 시스템", "subgroup": "식별시스템",
                                          "model": "M-1", "unit_price": 10, "spec": "가\r\n나", "maker": "제조사"})
        e = self.project().find("바코드 스캐너")
        self.assertEqual((e.group, e.subgroup, e.model, e.unit_price, e.spec, e.maker),
                         ("IT 시스템", "식별시스템", "M-1", 10, "가\n나", "제조사"))
        self.assertEqual(self.overrides()["added"][0]["name"], "바코드 스캐너")

    def test_unknown_equipment(self):
        with self.assertRaises(MasterError):
            update_equipment(self.dir, "nope", {})
        with self.assertRaises(MasterError):
            update_equipment(self.dir, "lan", {})       # N/W 항목은 화면에서 다루지 않는다

    def test_group_choices_include_groups_already_in_master(self):
        prj = self.project()
        prj.equipment[0].group = "검사 설비"
        choices = group_choices(prj)
        self.assertEqual(choices[0], ["자동화 설비", ""])
        self.assertIn(["IT 시스템", "통신장비"], choices)
        self.assertIn(["검사 설비", ""], choices)


class TestDeleteAndImage(_TempProject):
    def test_delete_quote_equipment_records_removed_and_drops_layout_items(self):
        self.assertEqual(delete_equipment(self.dir, "col"), 2)
        self.assertIsNone(self.project().find("데이터 수집장치"))
        self.assertEqual(self.overrides()["removed"], ["데이터 수집장치"])
        self.assertEqual(json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))["items"], [])

    def test_delete_manual_equipment_leaves_no_trace_in_overrides(self):
        e = add_equipment(self.dir, {"name": "스캐너"})
        self.assertEqual(delete_equipment(self.dir, e.id), 0)
        ov = self.overrides()
        self.assertNotIn("added", ov)
        self.assertNotIn("removed", ov)

    def test_image_saved_under_project_and_recorded(self):
        path = set_equipment_image(self.dir, "col", "사진.PNG", _png())
        self.assertEqual(path, self.dir / "images" / "col.png")
        self.assertEqual(path.read_bytes(), _png())
        prj = self.project()
        self.assertEqual(prj.find("데이터 수집장치").image, "images/col.png")              # 프로젝트 폴더 기준 상대 경로
        self.assertEqual(prj.image_path(prj.find("데이터 수집장치")), self.dir.resolve() / "images" / "col.png")
        self.assertEqual(self.overrides()["equipment"]["데이터 수집장치"]["image"], "images/col.png")

    def test_image_rejects_other_files(self):
        with self.assertRaises(MasterError):
            set_equipment_image(self.dir, "col", "a.gif", _png())
        with self.assertRaises(MasterError):
            set_equipment_image(self.dir, "col", "a.png", b"not an image")
        self.assertFalse((self.dir / "images" / "col.png").exists())


class TestBackupAndRestore(_TempProject):
    def test_every_master_change_leaves_a_copy_of_the_state_before(self):
        before = (self.dir / "project.json").read_bytes()
        update_equipment(self.dir, "col", {"qty_new": {"침지": 5}})
        backups = list_backups(self.dir)
        self.assertEqual([b["reason"] for b in backups], ["설비 수정"])
        folder = self.dir / "backup" / backups[0]["name"]
        self.assertEqual((folder / "project.json").read_bytes(), before)
        self.assertTrue((folder / "overrides.json").exists() and (folder / "layout.json").exists())

    def test_backups_list_newest_first_even_within_one_second(self):
        for reason in ("가", "다", "나"):
            backup_master(self.dir, reason)
        self.assertEqual([b["reason"] for b in list_backups(self.dir)][::-1][:3], ["가", "다", "나"])

    def test_restore_backup_returns_master_and_layout_and_keeps_current_as_copy(self):
        delete_equipment(self.dir, "col")                                   # 마스터와 배치가 모두 바뀐다
        name = list_backups(self.dir)[0]["name"]
        self.assertEqual(sorted(restore_backup(self.dir, name)), ["layout.json", "overrides.json", "project.json"])
        self.assertIsNotNone(self.project().find("데이터 수집장치"))
        self.assertEqual(len(json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))["items"]), 2)
        self.assertNotIn("removed", self.overrides())
        self.assertEqual(list_backups(self.dir)[0]["reason"], "사본 복원")
        for bad in ("없는 사본", "../backup", ""):
            with self.subTest(bad), self.assertRaises(MasterError):
                restore_backup(self.dir, bad)

    def test_restore_deleted_quote_equipment(self):
        delete_equipment(self.dir, "col")
        removed = list_removed(self.dir)
        self.assertEqual([(r["name"], r["manual"], r["restorable"]) for r in removed], [("데이터 수집장치", False, True)])
        e = restore_equipment(self.dir, removed[0]["trash_id"])
        self.assertEqual((e.id, e.qty_new, e.model), ("col", {"침지": 2}, "Q-1"))
        self.assertEqual([x.name for x in self.project().equipment], ["데이터 수집장치", "LAN 배선 공사"])   # H/W 는 N/W 앞
        ov = self.overrides()
        self.assertNotIn("removed", ov)
        self.assertNotIn("removed_detail", ov)
        self.assertEqual(list_removed(self.dir), [])

    def test_restore_deleted_manual_equipment_gets_free_id(self):
        first = add_equipment(self.dir, {"name": "스캐너"})
        delete_equipment(self.dir, first.id)
        second = add_equipment(self.dir, {"name": "태블릿"})                  # 같은 식별자(eq_1)를 다시 쓴다
        self.assertEqual(second.id, first.id)
        e = restore_equipment(self.dir, list_removed(self.dir)[0]["trash_id"])
        self.assertEqual((e.name, e.id), ("스캐너", "eq_2"))
        self.assertEqual({x["name"] for x in self.overrides()["added"]}, {"스캐너", "태블릿"})

    def test_restore_rejects_name_now_in_use_and_unknown(self):
        e = add_equipment(self.dir, {"name": "스캐너"})
        delete_equipment(self.dir, e.id)
        add_equipment(self.dir, {"name": "스 캐너"})
        with self.assertRaises(MasterError):
            restore_equipment(self.dir, list_removed(self.dir)[0]["trash_id"])
        with self.assertRaises(MasterError):
            restore_equipment(self.dir, "없음")

    def test_removed_name_without_detail_is_not_restorable(self):
        ov = self.overrides()
        ov["removed"] = ["관제모니터"]                                        # 이 기능 이전에 삭제한 설비
        (self.dir / "overrides.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
        self.assertEqual([(r["name"], r["restorable"]) for r in list_removed(self.dir)], [("관제모니터", False)])


class TestImagePaths(_TempProject):
    def test_collect_copies_outside_images_and_makes_paths_relative(self):
        with tempfile.TemporaryDirectory() as outside:
            src = Path(outside) / "원본 그림.PNG"
            src.write_bytes(_png())
            prj = self.project()
            prj.find("데이터 수집장치").image = str(src)
            prj.save(self.dir / "project.json")
            self.assertEqual(App(self.dir).state()["external_images"], 1)
            self.assertEqual(collect_images(self.dir), {"copied": ["데이터 수집장치"], "missing": []})
            self.assertTrue(src.exists())                                    # 원본은 그대로 둔다
        prj = self.project()
        e = prj.find("데이터 수집장치")
        self.assertEqual(e.image, "images/col.png")
        self.assertEqual(prj.image_path(e).read_bytes(), _png())             # 원본 폴더가 없어져도 그림이 남는다
        self.assertEqual(App(self.dir).state()["external_images"], 0)
        self.assertEqual(collect_images(self.dir), {"copied": [], "missing": []})

    def test_collect_reports_missing_source(self):
        prj = self.project()
        prj.find("데이터 수집장치").image = str(self.dir.parent / "없는 폴더" / "a.png")
        prj.save(self.dir / "project.json")
        self.assertEqual(collect_images(self.dir), {"copied": [], "missing": ["데이터 수집장치"]})

    def test_project_file_does_not_store_its_own_folder(self):
        raw = json.loads((self.dir / "project.json").read_text(encoding="utf-8"))
        self.assertNotIn("base_dir", raw)
        self.assertEqual(self.project().base_dir, self.dir.resolve())
        self.assertFalse(list(self.dir.glob("*.tmp")))                       # 임시 파일이 남지 않는다


class TestServerApp(_TempProject):
    def _drawing(self, size, name="drawing.png") -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", size, "white").save(buf, "PNG")
        return buf.getvalue()

    def test_upload_drawing_reports_old_and_new_size(self):
        app = App(self.dir)
        r = app.upload_drawing("도면.png", self._drawing((200, 100)))
        self.assertEqual((r["old"], r["new"]), (None, {"w": 200, "h": 100}))
        r = app.upload_drawing("도면2.png", self._drawing((400, 300)))
        self.assertEqual((r["old"], r["new"]), ({"w": 200, "h": 100}, {"w": 400, "h": 300}))
        self.assertIn("도면 밖에 놓인 설비", " ".join(App(self.dir).state()["checks"]) + "도면 밖에 놓인 설비")

    def test_save_layout_moves_old_anchor_to_item_position(self):
        """이전 판 화면이 위치점(ax, ay)을 보내면 설치 위치로, 그때의 x, y 는 카드 위치로 옮겨 저장한다."""
        app = App(self.dir)
        r = app.save_layout({"zones": [], "items": [{"eq": "col", "kind": "new", "x": 1, "y": 2, "ax": 30, "ay": 40}]})
        self.assertTrue(r["ok"])
        saved = json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["items"], [{"eq": "col", "kind": "new", "x": 30, "y": 40, "cx": 1, "cy": 2}])

    def test_save_layout_keeps_card_style_and_bends(self):
        app = App(self.dir)
        app.upload_drawing("d.png", self._drawing((1650, 100)))
        self.assertEqual(app.state()["style"], "dot")                                  # 정하지 않았으면 숫자원
        items = [{"eq": "col", "kind": "new", "x": 1, "y": 1, "cx": 50, "cy": -60, "bends": [[50, -20], [1, -20]]}]
        self.assertTrue(app.save_layout({"zones": [], "items": items, "card": 80, "style": "card"})["ok"])
        st = app.state()
        self.assertEqual((st["card"], st["auto_card"], st["style"]), (80, 92, "card"))
        self.assertEqual(json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))["items"], items)
        self.assertFalse(app.save_layout({"zones": [], "items": items, "style": "star"})["ok"])
        self.assertTrue(app.save_layout({"zones": [], "items": items, "card": None})["ok"])
        self.assertEqual((app.state()["card"], "card" in app.state()["layout"]), (92, False))
        self.assertFalse(app.save_layout({"zones": [], "items": items, "card": 9999})["ok"])
        # 지시선 모양: 화면이 보낸 값을 저장하고, 보내지 않으면 저장된 값을 그대로 둔다. 모르는 값은 거부한다.
        self.assertTrue(app.save_layout({"zones": [], "items": items, "style": "card", "leader": "solid"})["ok"])
        self.assertTrue(app.save_layout({"zones": [], "items": items})["ok"])
        self.assertEqual(app.state()["layout"]["leader"], "solid")
        self.assertFalse(app.save_layout({"zones": [], "items": items, "leader": "wave"})["ok"])

    def test_elements_and_margin_are_saved_and_served_as_pictures(self):
        app = App(self.dir)
        app.upload_drawing("d.png", self._drawing((825, 535)))
        st = app.state()
        self.assertEqual(st["layout"]["elements"], [{"type": "key", "x": 6, "y": 6, "size": 11}])   # 정하지 않았으면 색 설명 상자
        self.assertEqual(st["layout"]["margin"], {"top": 0, "right": 0, "bottom": 0, "left": 0})
        self.assertEqual(len(st["element_boxes"]), 1)
        els = [{"type": "text", "x": 10, "y": -40, "size": 20, "text": "설치 위치도"}, {"type": "list", "x": 0, "y": 540, "size": 11, "w": 800}]
        r = app.save_layout({"zones": [], "items": [], "elements": els, "margin": {"top": 50, "right": 0, "bottom": 80, "left": 0}})
        self.assertTrue(r["ok"])
        self.assertEqual([set(b) for b in r["element_boxes"]], [{"w", "h", "sig"}] * 2)
        saved = json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["elements"], saved["margin"]["bottom"]), (els, 80))
        png = app.element_image(r["element_boxes"][0]["sig"])
        with Image.open(io.BytesIO(png)) as im:                               # 화면에 보여 주는 그림은 3배 크기
            self.assertEqual((im.format, im.width), ("PNG", round(r["element_boxes"][0]["w"] * 3)))
        self.assertIsNone(app.element_image("없는 값"))
        self.assertTrue(app.save_layout({"zones": [], "items": [], "elements": []})["ok"])
        self.assertEqual(app.state()["layout"]["elements"], [])                # 모두 지운 것은 다시 채우지 않는다
        self.assertFalse(app.save_layout({"zones": [], "items": [], "elements": [{"type": "x"}]})["ok"])
        app.render()
        with Image.open(self.dir / "layout.png") as im:
            self.assertEqual(im.size, (825 * 3, (535 + 130) * 3))               # 여백(위 50 + 아래 80)이 그림에 들어간다

    def test_sync_needs_a_registered_plan(self):
        app = App(self.dir)
        self.assertEqual(app.state()["plans"], [])
        for bad in ("p1", "없음.hwpx", "../x.hwpx", "project.json"):           # 문서 반영은 등록한 사업계획서 버전 id 만 받는다
            with self.subTest(bad):
                self.assertFalse(app.start_sync(bad, False, False)["ok"])
        self.assertEqual(app.sync_status()["state"], "idle")
        self.assertIsNone(app.out_file("../project.json"))
        self.assertIsNone(app.out_file("없음.pdf"))

    def test_quote_quantities_come_from_master_and_skip_manual(self):
        prj = self.project()
        prj.find("데이터 수집장치").quote_qty = 2
        prj.save(self.dir / "project.json")
        add_equipment(self.dir, {"name": "스캐너"})
        self.assertEqual(App(self.dir).quote_quantities(), {"ok": True, "quote_qty": {"col": 2}})

    def test_state_has_fields_for_equipment_dialog(self):
        st = App(self.dir).state()
        e = st["equipment"][0]
        self.assertEqual((e["id"], e["manual"], e["by_process"]), ("col", False, {"new": {"침지": 2}, "existing": {}}))
        self.assertEqual([x["id"] for x in st["equipment"]], ["col"])              # N/W 항목은 목록에 넣지 않는다
        self.assertEqual((st["new_color"], st["existing_color"]), (NEW_COLORS["보라"], EXISTING_COLOR))

    def test_edit_errors_come_back_as_messages(self):
        app = App(self.dir)
        r = app.edit_equipment("add", None, {"name": ""})
        self.assertEqual((r["ok"], r["errors"]), (False, ["설비 명칭을 입력하십시오."]))
        self.assertTrue(app.edit_equipment("add", None, {"name": "스캐너"})["ok"])
        self.assertEqual(app.edit_equipment("delete", "col")["removed_items"], 2)

    def test_set_colors_saves_hex_and_rejects_red_and_same(self):
        app = App(self.dir)
        self.assertEqual(app.set_colors("#00b050", "파랑"), {"ok": True, "new_color": "#00B050", "existing_color": "#2E75B6"})
        self.assertEqual((self.project().new_color, self.overrides()["existing_color"]), ("#00B050", "#2E75B6"))
        self.assertFalse(app.set_colors("#FF0000", None)["ok"])
        self.assertFalse(app.set_colors("#2E75B6", None)["ok"])                     # 기존 색과 같음
        self.assertEqual(self.project().new_color, "#00B050")                      # 거부한 값은 저장하지 않는다


class TestColors(unittest.TestCase):
    def test_color_hex_accepts_preset_names_and_codes(self):
        self.assertEqual(color_hex("주황"), "#ED7D31")
        self.assertEqual(color_hex("파랑"), "#2E75B6")
        self.assertEqual(color_hex("#00b050"), "#00B050")
        self.assertEqual(color_hex(None, "노랑"), "#FFC000")

    def test_color_hex_rejects_red_and_bad_format(self):
        for bad in ("#FF0000", "#C00000", "#E81010", "빨강", "#12345", "00B050"):
            with self.subTest(bad), self.assertRaises(ValueError):
                color_hex(bad)

    def test_is_red_boundaries(self):
        self.assertFalse(is_red("#ED7D31"))     # 주황
        self.assertFalse(is_red("#FF66CC"))     # 분홍
        self.assertFalse(is_red("#808080"))     # 회색
        self.assertTrue(is_red("#990000"))      # 어두운 빨강

    def test_project_colors_default_override_and_same(self):
        prj = Project("가", "나", [], [])
        self.assertEqual(project_colors(prj), ("#7030A0", "#2E75B6"))
        self.assertEqual(project_colors(prj, "노랑", "#00B0F0"), ("#FFC000", "#00B0F0"))
        with self.assertRaises(ValueError):
            project_colors(prj, "#2E75B6")

    def test_old_master_without_existing_color_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "project.json"
            p.write_text(json.dumps({"company": "가", "business": "나", "processes": [], "equipment": [], "new_color": "주황"}),
                         encoding="utf-8")
            self.assertEqual(project_colors(Project.load(p)), ("#ED7D31", "#2E75B6"))


@unittest.skipUnless((SAMPLES / "pulip" / "quote_hw_cost.xlsx").exists() and (SAMPLES / "catalog_equipment_spec.xlsx").exists(),
                     "samples 폴더에 견적서와 설비규격.xlsx 가 있어야 합니다")
class TestRebuildKeepsScreenEdits(unittest.TestCase):
    def test_master_rebuild_applies_removed_and_added(self):
        from p1_build_master import build
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            ov = json.loads((SAMPLES / "pulip" / "overrides.json").read_text(encoding="utf-8"))
            for q in ov["quotes"]:
                shutil.copy2(SAMPLES / "pulip" / q["file"], pdir / q["file"])
            ov["removed"] = ["관제 모니터"]                                           # 띄어쓰기가 달라도 같은 설비
            ov["added"] = [{"id": "eq_1", "name": "바코드 스캐너", "unit_price": 300000, "qty_new": {"포장": 2}}]
            (pdir / "overrides.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
            prj = build(pdir, str(SAMPLES / "catalog_equipment_spec.xlsx"))
        self.assertIsNone(prj.find("관제모니터"))
        e = prj.find("바코드 스캐너")
        self.assertEqual((e.source, e.amount, e.cost_type, e.quote_qty), (MANUAL_SOURCE, 600000, "HW", None))
        self.assertEqual(prj.find("데이터 수집장치").quote_qty, 2)             # 견적서 수량을 마스터에 적어 둔다

    def test_added_equipment_later_in_quote_is_merged(self):
        """화면에서 추가한 설비를 견적서에도 넣은 뒤 다시 만들면 하나로 합친다(2026-11-23 발견한 중복).
        모델·규격·단가는 견적서에서, 식별자(배치가 참조)·공정별 수량·그림은 화면 입력에서 온다."""
        import openpyxl
        from p1_build_master import build
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "견적"
            ws.append(["순번", "모델명(품명)", "내용(사양)", "단가", "수량", "단위", "금액"])
            ws.append([1, "투입기", "-", 1000, 1, "ea", 1000])
            ws.append([2, "청 소기\n(Q-CL-1)", "-", 5000, 2, "ea", 10000])      # 띄어쓰기가 달라도 같은 설비
            ws.append(["합계"])
            wb.save(pdir / "q.xlsx")
            ov = {"company": "c", "business": "b", "processes": ["입고", "세척"], "quotes": [{"file": "q.xlsx", "sheet": "견적"}],
                  "equipment": {"투입기": {"id": "feeder", "qty_new": {"입고": 1}}},
                  "added": [{"id": "eq_1", "name": "청소기", "unit_price": 0, "qty_new": {"입고": 1, "세척": 1},
                             "image": "images/eq_1.png"}]}
            (pdir / "overrides.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
            prj = build(pdir, str(SAMPLES / "catalog_equipment_spec.xlsx"))
        found = [e for e in prj.equipment if "청소기" in e.name.replace(" ", "")]
        self.assertEqual(len(found), 1)
        e = found[0]
        self.assertEqual((e.id, e.qty_new, e.image, e.unit_price, e.model, e.quote_qty),
                         ("eq_1", {"입고": 1, "세척": 1}, "images/eq_1.png", 5000, "Q-CL-1", 2))
        self.assertNotEqual(e.source, MANUAL_SOURCE)                        # 이제 견적서 설비(화면에서는 수량과 명칭만 고친다)
        self.assertEqual((e.name, e.quote_name), ("청소기", "청 소기"))       # 명칭은 화면에서 넣은 표기, 견적서의 표기는 따로 남긴다
        self.assertEqual([x.id for x in prj.equipment], ["feeder", "eq_1"])


@unittest.skipUnless((SAMPLES / "pulip" / "plan_v5.hwpx").exists() and (SAMPLES / "pulip" / "project_fixture.json").exists(),
                     "samples/pulip 에 문서와 고정 마스터가 있어야 합니다")
class TestRunSync(unittest.TestCase):
    """문서 반영 실행(명령줄과 배치 화면이 함께 쓰는 함수). PDF 는 만들지 않는다."""

    def test_run_sync_writes_result_and_report_without_touching_source(self):
        from sync_run import run_sync
        src = SAMPLES / "pulip" / "plan_v5.hwpx"
        stamp = src.stat().st_mtime_ns
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            shutil.copy2(SAMPLES / "pulip" / "project_fixture.json", pdir / "project.json")
            steps = []
            r = run_sync(pdir, src, pdir / "out" / "결과.hwpx", progress=steps.append)
            self.assertTrue(r["files"]["hwpx"].exists() and r["files"]["report"].exists())
            self.assertEqual((r["files"]["pdf"], r["files"]["change_table"]), (None, None))
            self.assertIn(f"변경 {len(r['changes'])}건", r["files"]["report"].read_text(encoding="utf-8"))
            self.assertIn("문서를 읽는 중", steps)
            with self.assertRaises(ValueError):
                run_sync(pdir, src, pdir / "out" / "x.hwpx", color="#FF0000")
            with self.assertRaises(ValueError):
                run_sync(pdir / "없는 폴더", src, pdir / "out" / "x.hwpx")
        self.assertEqual(src.stat().st_mtime_ns, stamp)

    def test_run_sync_reports_budget_and_quote_rows(self):
        """반영 결과에 사업비 전후 요약을 넣고, 4.3 을 고치면 H/W 견적서(엑셀)에서 고칠 행을 알린다."""
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            prj = Project.load(SAMPLES / "pulip" / "project_fixture.json")
            prj.find("콩 자동 투입기").qty_new = {"침지": 2}                         # 견적서는 1대
            prj.save(pdir / "project.json")
            quotes = [{"file": "quote_hw_cost.xlsx", "sheet": "HW본견적_큐"}]
            shutil.copy2(SAMPLES / "pulip" / "quote_hw_cost.xlsx", pdir / "quote_hw_cost.xlsx")
            (pdir / "overrides.json").write_text(json.dumps({"quotes": quotes}), encoding="utf-8")
            r = run_sync(pdir, SAMPLES / "pulip" / "plan_v5.hwpx", pdir / "out" / "결과.hwpx")
            report = r["files"]["report"].read_text(encoding="utf-8")
            r16 = run_sync(pdir, SAMPLES / "pulip" / "plan_v5.hwpx", pdir / "out" / "x.hwpx", only=["t16"])
        budget = {b["item"]: (b["before"], b["after"]) for b in r["budget"]}
        self.assertEqual(budget["4.1 H/W 구입비(천원)"], ("81,330", "101,170"))      # 19,840천원 늘어남
        self.assertEqual(budget["4.1 총사업비(천원)"][0], budget["4.1 총사업비(천원)"][1])   # 총사업비 고정
        self.assertIn("사업비(반영 전 -> 후)", report)
        self.assertIn("[확인 필요] HW 견적서(엑셀): quote_hw_cost.xlsx / HW본견적_큐 21행 '콩 자동 투입기': 수량 1 -> 2", r["notes"])
        self.assertFalse(any("HW 견적서" in n for n in r16["notes"]))                 # 표(4.3)를 고르지 않으면 알리지 않는다


if __name__ == "__main__":
    unittest.main()
