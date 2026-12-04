"""배치 화면에서 하는 설비 마스터 편집(추가·수정·삭제·그림)과 설비 색 설정 테스트.

실행: python -m unittest test_master_edit   (poc 폴더에서)
"""
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from equipment import EXISTING_COLOR, MANUAL_SOURCE, NEW_COLORS, Equipment, Project, color_hex, is_red, project_colors
from layout_server import App
from master_edit import (MasterError, QuoteExists, add_equipment, add_quote, backup_master, collect_images, delete_equipment,
                         group_choices, list_backups, list_quotes, list_removed, rebuild_master, remove_quote, restore_backup,
                         restore_equipment, set_equipment_image, set_quote_sheet, update_equipment)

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


class TestLocations(_TempProject):
    """설치 위치(설비 표의 열, 2.2 설치 수량 열)를 공정과 따로 둔다(2026-11-25 사용자 결정, docs/location_table.md)."""

    def test_columns_follow_processes_until_locations_are_set(self):
        prj = self.project()
        self.assertEqual((prj.locations, prj.columns), (None, ["침지", "포장"]))    # 이전 고객사: 공정이 2.2 열
        from master_edit import set_locations
        set_locations(self.dir, ["세척실", "포장실", "사무실"], {"침지": "세척실", "포장": "포장실"})
        prj = self.project()
        self.assertEqual((prj.locations, prj.columns, prj.processes), (["세척실", "포장실", "사무실"],) * 2 + (["침지", "포장"],))
        self.assertEqual(prj.find("데이터 수집장치").qty_new, {"세척실": 2})            # 이름을 바꾼 위치로 수량이 옮겨진다
        ov = self.overrides()
        self.assertEqual((ov["locations"], ov["equipment"]["데이터 수집장치"]["qty_new"]), (["세척실", "포장실", "사무실"], {"세척실": 2}))
        update_equipment(self.dir, "col", {"qty_new": {"사무실": 1, "세척실": 1}})
        with self.assertRaises(MasterError) as cm:
            update_equipment(self.dir, "col", {"qty_new": {"침지": 1}})              # 공정 이름은 이제 열이 아니다
        self.assertIn("없는 설치 위치", str(cm.exception))
        import openpyxl
        from p1_build_master import build
        cat = openpyxl.Workbook()
        cat.active.append(["구분", "설비명"])
        cat.save(self.dir / "catalog.xlsx")
        self.assertEqual(build(self.dir, str(self.dir / "catalog.xlsx"), say=lambda m: None).locations,
                         ["세척실", "포장실", "사무실"])                                # 견적서로 다시 만들어도 남는다

    def test_swap_and_refuse_removing_used_location(self):
        from master_edit import set_locations
        set_locations(self.dir, ["A", "B"], {"침지": "A", "포장": "B"})
        update_equipment(self.dir, "col", {"qty_new": {"A": 2}, "qty_existing": {"B": 1}})
        set_locations(self.dir, ["A", "B"], {"A": "B", "B": "A"})                     # 맞바꿔도 섞이지 않는다
        e = self.project().find("데이터 수집장치")
        self.assertEqual((e.qty_new, e.qty_existing), ({"B": 2}, {"A": 1}))
        # 수량이 있는 위치를 빼면 그 수량은 '미정'(키 "-")으로 돌아가고 설비 수량 합계는 그대로다(2026-11-26 사용자 요청, 전에는 거부)
        moved = {}
        set_locations(self.dir, ["B"], None, moved)
        e = self.project().find("데이터 수집장치")
        self.assertEqual((e.qty_new, e.qty_existing, moved), ({"B": 2}, {"-": 1}, {"A": 1}))
        self.assertEqual((e.new_total, e.existing_total), (2, 1))
        set_locations(self.dir, ["A", "B"])
        for bad in (["A", "B", " B "], ["A", "B", "A,B"], ["A", "B", ""], ["A", "B", "-"], "A"):   # 겹침, 쉼표, 빈 이름, 예약어, 목록 아님
            with self.assertRaises(MasterError):
                set_locations(self.dir, bad)
        set_locations(self.dir, ["A", "B", "C"])
        self.assertEqual(self.project().locations, ["A", "B", "C"])

    def test_rename_reports_moved_and_merged(self):
        """이름을 바꾸면 수량도 옮겨지고, 바꾼 이름이 삭제한 위치의 이름과 같으면 남은 수량과 합쳐진다. 무엇을 옮겼는지 돌려준다
        (2026-12-02 사용자 점검: 화장실 수량이 알림 없이 완제품 냉동실로 넘어갔다. 화면은 저장 전에 확인받고 저장 뒤 이 값으로 알린다)."""
        from master_edit import set_locations
        set_locations(self.dir, ["화장실", "완제품 냉동실", "사무실"], {"침지": "화장실"})
        update_equipment(self.dir, "col", {"qty_new": {"화장실": 2, "완제품 냉동실": 1}, "qty_existing": {"화장실": 1}})
        back, moved = {}, {}
        set_locations(self.dir, ["완제품 냉동실", "사무실"], {"화장실": "완제품 냉동실"}, back, moved)   # 완제품 냉동실 줄을 지우고 화장실 이름을 바꿨다
        e = self.project().find("데이터 수집장치")
        self.assertEqual((e.qty_new, e.qty_existing), ({"완제품 냉동실": 3}, {"완제품 냉동실": 1}))
        self.assertEqual(moved, {"화장실": {"to": "완제품 냉동실", "qty": 3, "merged": 1}})
        self.assertEqual(back, {})                    # 삭제한 줄의 이름을 다시 썼으므로 '미정'으로 돌린 수량은 없다
        moved = {}
        set_locations(self.dir, ["창고", "사무실"], {"완제품 냉동실": "창고", "사무실": "사무실"}, None, moved)
        self.assertEqual(moved, {"완제품 냉동실": {"to": "창고", "qty": 4, "merged": 0}})
        moved = {}
        set_locations(self.dir, ["사무실", "창고"], {"창고": "사무실", "사무실": "창고"}, None, moved)   # 맞바꾸기는 합쳐지지 않는다
        self.assertEqual(moved, {"창고": {"to": "사무실", "qty": 4, "merged": 0}})
        self.assertEqual(self.project().find("데이터 수집장치").qty_new, {"사무실": 3})

    def test_process_edits_do_not_touch_location_quantities(self):
        from master_edit import set_locations
        from workspace import update_company
        set_locations(self.dir, ["세척실", "포장실"], {"침지": "세척실", "포장": "포장실"})
        update_company(self.dir, {"processes": ["입고", "출하"]})                       # 공정은 수량과 따로 고친다
        prj = self.project()
        self.assertEqual((prj.processes, prj.columns, prj.find("데이터 수집장치").qty_new), (["입고", "출하"], ["세척실", "포장실"], {"세척실": 2}))


class TestAddUpdate(_TempProject):
    def test_quantity_must_be_whole_number_within_limit(self):
        """수량은 0~999 의 정수만 받는다. 소수를 버리거나 반올림해 저장하지 않는다(2026-12-04 기능 점검: 2.5 가 창마다 2·3·25 로 저장됐다)."""
        from master_edit import MAX_QTY
        for bad in (2.5, -1, MAX_QTY + 1, "2.5", "a", True):
            with self.assertRaises(MasterError, msg=repr(bad)):
                update_equipment(self.dir, "col", {"qty_new": {"침지": bad}})
        with self.assertRaises(MasterError):
            update_equipment(self.dir, "col", {"qty_plan": {"new": MAX_QTY + 1}})
        update_equipment(self.dir, "col", {"qty_new": {"침지": MAX_QTY}})
        self.assertEqual(self.project().find("데이터 수집장치").qty_new, {"침지": MAX_QTY})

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

    def test_same_name_with_different_model(self):
        """같은 명칭이라도 모델명(없으면 규격)이 다르면 추가한다(2026-11-26 사용자 결정). 모델명까지 같으면 받지 않는다."""
        e = add_equipment(self.dir, {"name": "데이터 수집장치", "model": "Q-2", "unit_price": 55000, "maker": "엘스", "spec": "규격 2"})
        self.assertEqual([x.name for x in self.project().equipment if x.name == "데이터 수집장치"], ["데이터 수집장치"] * 2)
        self.assertNotEqual(e.id, "col")
        with self.assertRaises(MasterError):
            add_equipment(self.dir, {"name": "데이터수집장치", "model": "Q- 2"})        # 모델명도 같다(띄어쓰기 무시)
        with self.assertRaises(MasterError):
            update_equipment(self.dir, e.id, {"model": "Q-1"})                       # 고쳐서 같아지는 것도 받지 않는다
        add_equipment(self.dir, {"name": "데이터 수집장치", "spec": "LTE 모델"})      # 모델명이 없으면 규격으로 가른다

    def test_plan_kept_only_while_locations_exceed_it(self):
        """설비 표 합계 칸에 정한 수량(qty_plan)은 위치별 수량의 합이 그보다 많을 때만 남는다. 막지 않고 알리기만 한다(2026-11-27 사용자 결정)."""
        from equipment import plan_excess, plan_notes
        update_equipment(self.dir, "col", {"qty_new": {"침지": 3}, "qty_plan": {"new": 2}})
        e = self.project().find("데이터 수집장치")
        self.assertEqual((e.qty_plan, e.new_total, plan_excess(e)), ({"new": 2}, 3, {"new": 1}))
        self.assertEqual(self.overrides()["equipment"]["데이터 수집장치"]["qty_plan"], {"new": 2})   # 마스터를 다시 만들어도 남는다
        self.assertTrue(any("1대 많습니다" in m for m in plan_notes(self.project())))
        update_equipment(self.dir, "col", {"qty_new": {"침지": 2}})          # 위치 합이 정한 수량 이하가 되면 지운다(설비 정보 창의 저장도 같다)
        self.assertEqual(self.project().find("데이터 수집장치").qty_plan, {})
        self.assertNotIn("qty_plan", self.overrides()["equipment"]["데이터 수집장치"])
        update_equipment(self.dir, "col", {"qty_new": {"침지": 3}, "qty_plan": {"new": 4}})   # 정한 수량이 더 크면 남기지 않는다
        self.assertEqual(self.project().find("데이터 수집장치").qty_plan, {})
        add_equipment(self.dir, {"name": "사무실 PC", "qty_new": {"침지": 2}, "qty_plan": {"new": 1, "existing": 0}})
        self.assertEqual(self.project().find("사무실 PC").qty_plan, {"new": 1})
        self.assertEqual(next(a for a in self.overrides()["added"] if a["name"] == "사무실 PC")["qty_plan"], {"new": 1})
        for bad in ({"new": -1}, {"없는구분": 1}, {"new": "둘"}, [1]):
            with self.subTest(bad), self.assertRaises(MasterError):
                update_equipment(self.dir, "col", {"qty_plan": bad})

    def test_funding_total_rounds_half_up_like_the_screen(self):
        """회귀(2026-12-02 전사 점검): 재원 합의 기준을 은행가 반올림(round)으로 잡아, 합계 끝자리가 500원이고 천원 자리가 짝수이면
        화면(Math.round, 사사오입)이 요구하는 합을 서버가 거부했다. 천원 사사오입으로 같은 기준을 쓴다."""
        from master_edit import funding_total, set_funding
        prj = self.project()
        e = next(x for x in prj.hw_items if x.new_total > 0)               # 합계를 끝자리 500원, 천원 자리 짝수로 맞춘다
        t = next(t for t in range(prj.hw_total, prj.hw_total + 4_000_000) if t % 1000 == 500 and (t // 1000) % 2 == 0
                 and (t - prj.hw_total) % e.new_total == 0)
        e.unit_price += (t - prj.hw_total) // e.new_total
        prj.save(self.dir / "project.json")
        total = self.project().hw_total
        self.assertEqual((total % 1000, (total // 1000) % 2), (500, 0))
        self.assertEqual(funding_total(total), (total // 1000 + 1) * 1000)      # 화면 Math.round(total / 1000) 과 같다
        hw = {"gov": funding_total(total) - 2000, "cash": 1000, "kind": 1000}
        set_funding(self.dir, {"hw": hw})
        self.assertEqual(self.project().funding, {"hw": hw})

    def test_funding_amounts_saved_and_checked(self):
        """4.1 설비 행의 재원(2026-11-27 시연 회의, 2026-11-30 사용자 요청으로 비율 대신 금액): 행(hw·nw)마다 정부지원금·현금·현물(원,
        천원 단위)이고 합이 지금 그 합계와 같아야 한다. overrides.json 에도 적어 다시 만들어도 남는다. 비우면 지운다."""
        from master_edit import set_funding
        k = round(self.project().hw_total / 1000)                     # 지금 H/W 구입비(천원)
        self.assertGreaterEqual(k, 2)
        hw = {"gov": (k - 2) * 1000, "cash": 1000, "kind": 1000}
        set_funding(self.dir, {"hw": hw})
        self.assertEqual(self.project().funding, {"hw": hw})
        self.assertEqual(self.overrides()["funding"], {"hw": hw})
        for bad in ({"hw": dict(hw, gov=hw["gov"] + 1000)},             # 합이 지금 H/W 구입비와 다르다
                    {"hw": dict(hw, cash=1500, kind=500)},              # 합은 같지만 천원 단위가 아니다
                    {"hw": dict(hw, cash=-1000, gov=hw["gov"] + 2000)}, {"hw": {"정부": k * 1000}},
                    {"gov": 50, "cash": 50, "kind": 0},                   # 이전 형식(비율)
                    {"nw": {"gov": 2000, "cash": 0, "kind": 0}},          # N/W 는 500원(천원 사사오입 1천원, 2026-12-02)인데 합이 다르다
                    [100]):
            with self.subTest(bad), self.assertRaises(MasterError):
                set_funding(self.dir, bad)
        set_funding(self.dir, None)
        self.assertEqual(self.project().funding, {})
        self.assertNotIn("funding", self.overrides())

    def test_add_rejects_bad_group_price_and_quantity(self):
        for bad in ({"name": "A", "group": "IT 시스템", "subgroup": "없는구분"}, {"name": "A", "unit_price": -1},
                    {"name": "A", "qty_new": {"없는공정": 1}}, {"name": "A", "qty_existing": {"침지": -2}},
                    {"name": "A", "qty_new": {"침지": "둘"}}):
            with self.subTest(bad), self.assertRaises(MasterError):
                add_equipment(self.dir, bad)

    def test_quantity_without_process(self):
        """공정에 속하지 않는 설비(사무실 PC 등)도 수량을 넣는다: 키 "-"(공정 없음, 2026-11-24 사용자 요청). 합계에 든다."""
        e = add_equipment(self.dir, {"name": "사무실 PC", "qty_existing": {"-": 2}, "qty_new": {"침지": 1, "-": 1}})
        saved = self.project().find("사무실 PC")
        self.assertEqual((saved.qty_existing, saved.qty_new, saved.new_total, saved.existing_total),
                         ({"-": 2}, {"침지": 1, "-": 1}, 2, 2))
        self.assertEqual(saved.id, e.id)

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

    def test_image_clear(self):
        """이미지 빼기(2026-11-30 사용자 요청): 설비는 마스터의 image 를 비우고, 자유 글자는 수집 구성의 pictures 에서 뺀다. 파일은 남긴다."""
        from collection import load_collection, normalize, remove_picture, save_collection, set_picture
        from master_edit import clear_equipment_image
        path = set_equipment_image(self.dir, "col", "a.png", _png())
        self.assertTrue(clear_equipment_image(self.dir, "col"))
        self.assertEqual(self.project().find("데이터 수집장치").image, "")
        self.assertTrue(path.exists())
        self.assertFalse(clear_equipment_image(self.dir, "col"))                       # 뺄 것이 없으면 False
        save_collection(self.dir, normalize({"upper": ["GPU 서버"]}))
        set_picture(self.dir, "GPU 서버", "g.png", _png())
        self.assertIn("GPU 서버", load_collection(self.dir)["pictures"])
        self.assertTrue(remove_picture(self.dir, "GPU 서버"))
        self.assertNotIn("GPU 서버", load_collection(self.dir).get("pictures") or {})
        self.assertFalse(remove_picture(self.dir, "GPU 서버"))
        app = App(self.dir)                                                            # 서버 주소 처리
        self.assertEqual(app.edit_equipment("image_clear", "col"), {"ok": True, "removed": False})

    def test_image_rejects_other_files(self):
        with self.assertRaises(MasterError):
            set_equipment_image(self.dir, "col", "a.gif", _png())
        with self.assertRaises(MasterError):
            set_equipment_image(self.dir, "col", "a.png", b"not an image")
        self.assertFalse((self.dir / "images" / "col.png").exists())


class TestDeleteCleansCollection(_TempProject):
    """설비를 지우면 수집 구성(2.1 HW 구성도·2.8 표준연계)의 참조도 뺀다(2026-11-30 결함: 2.1 의 연결 기기 줄에 식별자 'control_monitor' 가
    그대로 그려졌고 점검도 알리지 않았다). 되살리면 뺀 자리에 다시 넣는다."""

    def _setup(self):
        from collection import normalize, save_collection
        mon = add_equipment(self.dir, {"name": "관제 모니터", "qty_new": {"침지": 1}})
        save_collection(self.dir, normalize({"upper": ["MES"], "office": [mon.id, "PC - 생산량"], "office_at": {mon.id: {"host": "g1"}},
            "std": {"chain": [{"name": "MES", "style": "pill"}], "targets": [mon.id]},
            "groups": [{"id": "g1", "collector": "col", "kind": "new", "targets": [mon.id], "counts": {f"t:{mon.id}": 2},
                        "inputs": [{"ref": mon.id, "data": ["a"]}]},
                       {"id": "g2", "collector": "col", "kind": "new", "targets": ["침지기"]}]}))
        return mon

    def test_delete_and_restore_references(self):
        from collection import check_collection, display_name, load_collection
        mon = self._setup()
        delete_equipment(self.dir, mon.id)
        col = load_collection(self.dir)
        self.assertEqual(col["office"], ["PC - 생산량"])
        self.assertNotIn("office_at", col)
        self.assertEqual((col["groups"][0]["targets"], col["groups"][0]["inputs"], col["groups"][0]["counts"]), ([], [], {}))
        self.assertEqual(col["std"]["targets"], [])
        prj = self.project()
        self.assertNotIn(mon.id, [display_name(prj, r) for r in col["office"]])        # 2.1 에 식별자가 그려지지 않는다
        self.assertFalse([m for m in check_collection(prj, col) if "삭제한 설비" in m])
        trash = next(d for d in self.overrides()["removed_detail"] if d["equipment"]["id"] == mon.id)
        self.assertIn("collection", trash)
        e = restore_equipment(self.dir, trash["trash_id"])
        col = load_collection(self.dir)
        self.assertEqual(col["office"], [e.id, "PC - 생산량"])
        self.assertEqual(col["office_at"], {e.id: {"host": "g1"}})
        self.assertEqual((col["groups"][0]["targets"], col["groups"][0]["counts"]), ([e.id], {f"t:{e.id}": 2}))
        self.assertEqual([x["ref"] for x in col["groups"][0]["inputs"]], [e.id])
        self.assertEqual(col["std"]["targets"], [e.id])

    def test_delete_collector_removes_its_groups_and_restore_brings_back(self):
        from collection import load_collection
        self._setup()
        delete_equipment(self.dir, "col")
        self.assertEqual(load_collection(self.dir)["groups"], [])                       # 집계 장치가 없는 그룹은 저장할 수 없다
        trash = next(d for d in self.overrides()["removed_detail"] if d["equipment"]["id"] == "col")
        restore_equipment(self.dir, trash["trash_id"])
        self.assertEqual([g["id"] for g in load_collection(self.dir)["groups"]], ["g1", "g2"])

    def test_check_warns_about_references_left_before_fix(self):
        """이 고침 전에 지운 설비는 수집 구성에 남아 있다: 점검이 알린다(반영 결과·변경 내역에 나온다)."""
        from collection import check_collection, load_collection, save_collection
        mon = self._setup()
        before = load_collection(self.dir)
        delete_equipment(self.dir, mon.id)
        save_collection(self.dir, before)                                                # 고침 전처럼 참조가 남은 구성
        msgs = check_collection(self.project(), load_collection(self.dir))
        self.assertTrue(any("삭제한 설비 '관제 모니터'" in m and "연결 기기" in m for m in msgs), msgs)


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

    def test_zero_quantity_drops_its_placements(self):
        """회귀(2026-11-26 화면 시연): 도면에 놓은 설비의 수량을 설비 표에서 0 으로 줄이면 그 설비가 범례에서 빠져, 남은 표시 때문에
        배치 저장이 모두 거부되었다("기준정보에 없거나 범례에서 뺀 설비입니다"). 사업계획서 반영도 막혔다. 수량이 0 이 되면 표시를 뺀다."""
        from layout import load_layout, validate_layout
        app = App(self.dir)
        r = app.edit_equipment("update", "col", {"qty_new": {"침지": 1}})        # 수량이 남아 있으면 표시를 그대로 둔다
        self.assertEqual((r["ok"], r["removed_items"], len(load_layout(self.dir)["items"])), (True, 0, 2))
        r = app.edit_equipment("update", "col", {"qty_new": {}, "qty_existing": {}})
        self.assertEqual((r["ok"], r["removed_items"]), (True, 2))
        lay = load_layout(self.dir)
        self.assertEqual(lay["items"], [])
        self.assertEqual(validate_layout(lay, self.project()), [])           # 다시 저장할 수 있다

    def test_set_colors_saves_hex_and_red_but_rejects_same(self):
        app = App(self.dir)
        self.assertEqual(app.set_colors("#00b050", "파랑"), {"ok": True, "new_color": "#00B050", "existing_color": "#2E75B6"})
        self.assertEqual((self.project().new_color, self.overrides()["existing_color"]), ("#00B050", "#2E75B6"))
        self.assertFalse(app.set_colors("#2E75B6", None)["ok"])                     # 기존 색과 같음
        self.assertEqual(self.project().new_color, "#00B050")                      # 거부한 값은 저장하지 않는다
        # 사용자가 직접 고른 빨간색은 막지 않는다(2026-12-02 사용자 결정: 화면은 옆에 작은 알림만)
        self.assertEqual(app.set_colors("#FF0000", None)["new_color"], "#FF0000")
        self.assertEqual(self.project().new_color, "#FF0000")


def _quote(rows, sheets=("HW본견적",), cover=True) -> bytes:
    """본견적 양식 견적서(엑셀). cover 면 머리글 없는 표지 시트를 앞에 둔다. sheets 마다 같은 품목을 넣는다."""
    import openpyxl
    wb = openpyxl.Workbook()
    first = wb.active
    if cover:
        first.title = "표지"
        first.append(["H/W 견적서"])
    for i, name in enumerate(sheets):
        ws = first if not cover and i == 0 else wb.create_sheet(name)
        ws.title = name
        ws.append(["순번", "모델명(품명)", "내용(사양)", "단가", "수량", "단위", "금액"])
        for r in rows:
            ws.append(r)
        ws.append(["합계"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


NL = chr(10)


def _quote_pdf(rows, compare=None) -> bytes:
    """엑셀 견적서를 PDF 로 저장한 것 같은 견적서: 1쪽 표지, 2쪽부터 선이 있는 본견적 표(행마다 한 쪽에 두 행, 다음 쪽에 머리글을 다시
    두고 이어진다), compare 가 있으면 그 뒤 쪽에 비교견적 표. 품명 칸은 줄을 나누고, 단가에는 ₩·원·쉼표를 붙인다."""
    import pymupdf
    xs = [40, 70, 210, 330, 410, 450, 490, 560]
    head = ["순 번", "모 델 명\n(품명)", "내용(사양)", "단 가", "수량", "단위", "금액"]

    def table(page, rows):
        y = 60
        for r in rows:
            for x in xs:
                page.draw_line((x, y), (x, y + 30))
            page.draw_line((xs[0], y), (xs[-1], y))
            page.draw_line((xs[0], y + 30), (xs[-1], y + 30))
            for j, v in enumerate(r):
                for k, line in enumerate(str(v).split("\n")):
                    page.insert_text((xs[j] + 3, y + 12 + 11 * k), line, fontname="korea", fontsize=8)
            y += 30

    def cells(r):
        no, name, spec, price, qty = r[:5]
        return [str(no), name.replace(" ", "\n", 1) if " " in name else name, spec, f"₩{price:,}원", str(qty), "ea", f"{price * qty:,}"]

    doc = pymupdf.open()
    doc.new_page().insert_text((60, 80), "H/W 견적서", fontname="korea", fontsize=20)
    body = [cells(r) for r in rows]
    for i in range(0, len(body), 2):
        last = i + 2 >= len(body)
        table(doc.new_page(), [head, *body[i:i + 2], *([["합계", "", "", "", "", "", ""]] if last else [])])
    if compare:
        table(doc.new_page(), [head, *[cells(r) for r in compare], ["합계", "", "", "", "", "", ""]])
    return doc.tobytes()


class TestQuotes(_TempProject):
    """화면만으로 작업하기 1단계(docs/web_only.md 4장): 견적서 올리기·시트·빼기, 견적서로 기준정보 다시 만들기(미리 보기, 적용)."""

    def setUp(self):
        super().setUp()
        import openpyxl
        cat = openpyxl.Workbook()
        cat.active.append(["구분", "설비명"])
        cat.active.append(["키오스크", "산업용 PDA"])
        cat.save(self.dir / "catalog.xlsx")
        self._old_cat = os.environ.get("BPA_CATALOG")
        os.environ["BPA_CATALOG"] = str(self.dir / "catalog.xlsx")
        ov = self.overrides()
        ov["network"] = [{"id": "lan", "name": "LAN 배선 공사", "unit_price": 500}]
        (self.dir / "overrides.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
        self.rows = [[1, "데이터 수집장치(Q-1)", "게이트웨이", 1200, 2, "ea", 2400], [2, "산업용 PDA", "안드로이드", 500000, 1, "ea", 500000]]

    def tearDown(self):
        if self._old_cat is None:
            os.environ.pop("BPA_CATALOG", None)
        else:
            os.environ["BPA_CATALOG"] = self._old_cat
        super().tearDown()

    def test_add_picks_main_quote_sheet_and_registers_without_touching_master(self):
        before = (self.dir / "project.json").read_bytes()
        r = add_quote(self.dir, "견적.xlsx", _quote(self.rows, sheets=("비교견적_A사", "HW본견적_큐")))
        self.assertEqual((r["sheet"], [s["sheet"] for s in r["sheets"]]), ("HW본견적_큐", ["비교견적_A사", "HW본견적_큐"]))  # 표지는 건너뛴다
        self.assertEqual(self.overrides()["quotes"], [{"file": "견적.xlsx", "sheet": "HW본견적_큐"}])
        self.assertEqual((self.dir / "project.json").read_bytes(), before)
        rows = list_quotes(self.dir)
        self.assertEqual((rows[0]["items"], rows[0]["error"]), (2, ""))

    def test_add_rejects_other_files_and_leaves_nothing(self):
        for name, body in (("견적.xls", b"x"), ("견적.txt", b"x"), ("견적.xlsx", _quote([], sheets=()))):
            with self.subTest(name), self.assertRaises(MasterError):
                add_quote(self.dir, name, body)
        self.assertEqual(self.overrides()["quotes"], [])
        self.assertEqual(sorted(p.name for p in self.dir.glob("*.xls*")), ["catalog.xlsx"])

    def test_same_name_needs_replace_and_old_file_stays_in_backup(self):
        add_quote(self.dir, "q.xlsx", _quote(self.rows))
        old = (self.dir / "q.xlsx").read_bytes()
        with self.assertRaises(QuoteExists):
            add_quote(self.dir, "q.xlsx", _quote(self.rows[:1]))
        add_quote(self.dir, "q.xlsx", _quote(self.rows[:1]), replace=True)
        self.assertEqual(len(self.overrides()["quotes"]), 1)
        saved = [p for p in (self.dir / "backup").rglob("q.xlsx")]
        self.assertEqual([p.read_bytes() for p in saved], [old])
        self.assertEqual(list_quotes(self.dir)[0]["items"], 1)

    def test_sheet_change_and_remove(self):
        add_quote(self.dir, "q.xlsx", _quote(self.rows, sheets=("비교견적", "HW본견적")))
        set_quote_sheet(self.dir, "q.xlsx", "비교견적")
        self.assertEqual(self.overrides()["quotes"][0]["sheet"], "비교견적")
        with self.assertRaises(MasterError):
            set_quote_sheet(self.dir, "q.xlsx", "표지")              # 견적 머리글이 없는 시트
        remove_quote(self.dir, "q.xlsx")
        self.assertEqual((self.overrides()["quotes"], (self.dir / "q.xlsx").exists()), ([], True))   # 파일은 둔다
        with self.assertRaises(MasterError):
            remove_quote(self.dir, "q.xlsx")

    def test_pdf_quote_reads_tables_across_pages_and_compare_table(self):
        """PDF 견적서(2026-11-30 사용자 요청): 엑셀 견적서와 같은 양식의 표를 읽는다. 다음 쪽으로 이어진 표는 하나로, 비교견적 표는
        따로 고른다. 줄을 나눈 품명은 잇고, 단가의 ₩·원·쉼표는 뺀다. 표지 쪽은 건너뛴다."""
        from equipment import import_quote
        rows = [*self.rows, [3, "관제 모니터", "55인치", 300000, 1, "ea", 300000]]
        r = add_quote(self.dir, "견적.pdf", _quote_pdf(rows, compare=[[1, "산업용 PDA", "비교", 600000, 1, "ea", 600000]]))
        self.assertEqual((r["sheet"], r["sheets"]), ("2쪽", [{"sheet": "2쪽", "items": 3}, {"sheet": "4쪽", "items": 1}]))
        items = import_quote(self.dir / "견적.pdf")
        self.assertEqual([(it["name"], it["model"], it["spec"], it["unit_price"], it["qty"]) for it in items],
                         [("데이터 수집장치", "Q-1", "게이트웨이", 1200, 2), ("산업용 PDA", "", "안드로이드", 500000, 1),
                          ("관제 모니터", "", "55인치", 300000, 1)])
        self.assertEqual((items[2]["source"], items[2]["row"]), ("견적.pdf / 2쪽", 3))
        set_quote_sheet(self.dir, "견적.pdf", "4쪽")
        self.assertEqual(list_quotes(self.dir)[0]["items"], 1)
        r = rebuild_master(self.dir)                                    # 기준정보 다시 만들기도 PDF 품목을 쓴다
        self.assertIn("추가: 산업용 PDA (단가 600,000원, 견적 수량 1)", r["changes"])

    def test_pdf_spec_joins_wrapped_lines_but_keeps_bullet_lines(self):
        """PDF 규격 칸: 칸 폭으로 넘긴 줄은 잇고(한글끼리는 붙여서), 머리표로 시작하는 줄만 줄바꿈으로 둔다. 전에는 엑셀 견적서를 PDF 로
        저장하면 '디멘시티'가 '디멘(줄바꿈)시티'로 들어와 4.3 표 규격에 끊긴 글자가 들어갔다(2026-11-30 표본으로 확인)."""
        from equipment import _pdf_cell, import_quote
        self.assertEqual(_pdf_cell("갤럭시탭 / 디멘" + NL + "시티 7300" + NL + "6GB", "spec"), "갤럭시탭 / 디멘시티 7300 6GB")
        self.assertEqual(_pdf_cell("-전원: 220V" + NL + "- 주요구성: PLC," + NL + "터치스크린" + NL + "1. 설치", "spec"),
                         "-전원: 220V" + NL + "- 주요구성: PLC, 터치스크린" + NL + "1. 설치")
        add_quote(self.dir, "q.pdf", _quote_pdf([[1, "산업용 PDA", "갤럭시탭 디멘" + NL + "시티 7300", 500000, 1, "ea", 500000]]))
        self.assertEqual(import_quote(self.dir / "q.pdf")[0]["spec"], "갤럭시탭 디멘시티 7300")

    def test_pdf_without_quote_table_is_rejected(self):
        import pymupdf
        doc = pymupdf.open()
        doc.new_page().insert_text((60, 80), "H/W 견적서", fontname="korea", fontsize=20)
        with self.assertRaises(MasterError) as cm:
            add_quote(self.dir, "그림.pdf", doc.tobytes())
        self.assertIn("스캔한 그림 PDF", str(cm.exception))
        self.assertEqual((self.overrides()["quotes"], (self.dir / "그림.pdf").exists()), ([], False))

    def test_rebuild_previews_then_applies_and_keeps_screen_quantities(self):
        add_quote(self.dir, "q.xlsx", _quote(self.rows))
        before = (self.dir / "project.json").read_bytes()
        r = rebuild_master(self.dir)
        self.assertFalse(r["applied"])
        self.assertEqual((self.dir / "project.json").read_bytes(), before)       # 미리 보기는 파일을 바꾸지 않는다
        self.assertIn("바뀜: 데이터 수집장치: 단가 1,000원 → 1,200원, 규격 (없음) → 게이트웨이", r["changes"])
        self.assertIn("추가: 산업용 PDA (단가 500,000원, 견적 수량 1)", r["changes"])
        self.assertTrue(any(n.startswith("[주의] 산업용 PDA") for n in r["notes"]), r["notes"])   # 공정별 수량을 아직 정하지 않음
        r = rebuild_master(self.dir, apply=True)
        self.assertTrue(r["applied"])
        prj = self.project()
        col, pda = prj.find("데이터 수집장치"), prj.find("산업용 PDA")
        self.assertEqual((col.id, col.unit_price, col.qty_new, col.quote_qty), ("col", 1200, {"침지": 2}, 2))   # 수량은 화면 값
        self.assertEqual((pda.group, pda.subgroup), ("IT 시스템", "키오스크"))           # 설비규격으로 분류
        self.assertEqual([e.name for e in prj.nw_items], ["LAN 배선 공사"])
        self.assertTrue(any(b["reason"] == "견적서로 다시 만들기" for b in list_backups(self.dir)))
        self.assertEqual(rebuild_master(self.dir)["changes"], [])                # 다시 보면 바뀔 것이 없다

    def test_rebuild_keeps_renamed_quote_equipment(self):
        """화면에서 바꾼 명칭은 견적서로 다시 만들어도 유지된다. 견적서의 명칭을 화면 표기로 고친 뒤에도 같은 설비로 본다."""
        add_quote(self.dir, "q.xlsx", _quote(self.rows))
        rebuild_master(self.dir, apply=True)
        update_equipment(self.dir, "col", {"name": "수집 게이트웨이", "qty_new": {"침지": 2}})
        self.assertEqual(rebuild_master(self.dir)["changes"], [])
        rebuild_master(self.dir, apply=True)
        col = next(e for e in self.project().equipment if e.id == "col")
        self.assertEqual((col.name, col.quote_name, col.qty_new, col.unit_price), ("수집 게이트웨이", "데이터 수집장치", {"침지": 2}, 1200))
        self.assertEqual(App(self.dir).quote_quantities()["quote_qty"]["col"], 2)
        from equipment import quote_fixes
        self.assertEqual([m for m in quote_fixes(self.dir, self.project()) if "명칭" in m],
                         ["q.xlsx / HW본견적 2행 '데이터 수집장치': 명칭 -> '수집 게이트웨이'"])
        rows = [[1, "수집게이트웨이(Q-1)", "게이트웨이", 1200, 2, "ea", 2400], self.rows[1]]   # 견적서의 명칭을 고쳤다(띄어쓰기는 다르다)
        add_quote(self.dir, "q.xlsx", _quote(rows), replace=True)
        self.assertEqual(rebuild_master(self.dir)["changes"],                    # 설비가 빠졌다 다시 추가되지 않는다
                         ["바뀜: 수집 게이트웨이: 견적서의 명칭 데이터 수집장치 → 수집게이트웨이"])
        rebuild_master(self.dir, apply=True)
        col = next(e for e in self.project().equipment if e.id == "col")
        self.assertEqual((col.name, col.quote_name, col.qty_new), ("수집 게이트웨이", "수집게이트웨이", {"침지": 2}))
        update_equipment(self.dir, "col", {"qty_new": {"침지": 2}})               # 저장하면 overrides 의 키가 새 견적서 명칭으로 옮겨진다
        self.assertEqual([k for k in self.overrides()["equipment"] if "수집" in k], ["수집게이트웨이"])
        self.assertEqual([m for m in quote_fixes(self.dir, self.project()) if "명칭" in m], [])

    def test_rebuild_drops_placements_of_equipment_not_in_quotes(self):
        add_quote(self.dir, "q.xlsx", _quote(self.rows[1:]))                     # 데이터 수집장치가 없는 견적서
        r = rebuild_master(self.dir)
        self.assertEqual((r["dropped"], "빠짐: 데이터 수집장치" in r["changes"]), (2, True))
        self.assertEqual(len(json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))["items"]), 2)
        rebuild_master(self.dir, apply=True)
        self.assertEqual(json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))["items"], [])

    def test_same_name_rows_with_different_models_stay_separate(self):
        """회귀(2026-11-27 2027 양식 시험): 한 견적서에 명칭이 같고 모델명이 다른 행이 둘이면 마지막 행만 남아 앞 행의 설비가 알림 없이
        기준정보에서 빠졌다(2026-11-26 결정: 명칭이 같아도 모델명이 다르면 다른 설비). 화면 수량·삭제·견적서 대조도 행마다 따로 한다."""
        from equipment import quote_fixes
        rows = [[1, "온습도 센서\n(TH-100)", "실내형", 120000, 4, "ea", 480000], [2, "온습도 센서\n(TH-200)", "방수형", 180000, 2, "ea", 360000],
                self.rows[1]]
        add_quote(self.dir, "q.xlsx", _quote(rows))
        r = rebuild_master(self.dir)
        self.assertIn("추가: 온습도 센서 (TH-100) (단가 120,000원, 견적 수량 4)", r["changes"])
        self.assertIn("추가: 온습도 센서 (TH-200) (단가 180,000원, 견적 수량 2)", r["changes"])
        rebuild_master(self.dir, apply=True)
        sensors = [e for e in self.project().hw_items if e.name == "온습도 센서"]
        self.assertEqual([(e.model, e.unit_price, e.quote_qty) for e in sensors], [("TH-100", 120000, 4), ("TH-200", 180000, 2)])
        self.assertEqual(len({e.id for e in sensors}), 2)
        a, b = sensors
        update_equipment(self.dir, a.id, {"qty_new": {"침지": 4}})                 # 화면 수량은 행마다 따로 남는다
        update_equipment(self.dir, b.id, {"qty_new": {"포장": 2}})
        self.assertEqual(rebuild_master(self.dir)["changes"], [])
        rebuild_master(self.dir, apply=True)
        got = {e.model: e.qty_new for e in self.project().hw_items if e.name == "온습도 센서"}
        self.assertEqual(got, {"TH-100": {"침지": 4}, "TH-200": {"포장": 2}})
        self.assertFalse([m for m in quote_fixes(self.dir, self.project()) if "온습도" in m])   # 두 행 모두 견적서와 같다
        delete_equipment(self.dir, b.id)                                          # 하나만 지우면 다시 만들어도 그것만 빠진다
        rebuild_master(self.dir, apply=True)
        self.assertEqual([e.model for e in self.project().hw_items if e.name == "온습도 센서"], ["TH-100"])
        self.assertTrue(any("TH-200" in m and "삭제한 설비" in m for m in quote_fixes(self.dir, self.project())))

    def test_rebuild_refuses_without_catalog_or_quotes(self):
        before = (self.dir / "project.json").read_bytes()
        with self.assertRaisesRegex(MasterError, "등록한 견적서가 없습니다"):
            rebuild_master(self.dir, apply=True)
        add_quote(self.dir, "q.xlsx", _quote(self.rows))
        os.environ["BPA_CATALOG"] = str(self.dir / "없는 설비규격.xlsx")
        with self.assertRaisesRegex(MasterError, "설비규격 파일을 찾지 못해"):
            rebuild_master(self.dir, apply=True)
        self.assertEqual((self.dir / "project.json").read_bytes(), before)

    def test_server_reports_existing_name_and_rebuild(self):
        app = App(self.dir)
        body = _quote(self.rows)
        self.assertTrue(app.quote_action("add", "q.xlsx", body=body)["ok"])
        r = app.quote_action("add", "q.xlsx", body=body)
        self.assertEqual((r["ok"], r.get("exists")), (False, True))
        self.assertEqual([q["file"] for q in app.quotes()["quotes"]], ["q.xlsx"])
        self.assertTrue(app.rebuild_master(False)["changes"])
        self.assertTrue(app.rebuild_master(True)["applied"])
        self.assertEqual(app.quote_quantities()["quote_qty"]["col"], 2)


class TestColors(unittest.TestCase):
    def test_color_hex_accepts_preset_names_and_codes(self):
        self.assertEqual(color_hex("주황"), "#ED7D31")
        self.assertEqual(color_hex("파랑"), "#2E75B6")
        self.assertEqual(color_hex("#00b050"), "#00B050")
        self.assertEqual(color_hex(None, "노랑"), "#FFC000")

    def test_color_hex_rejects_bad_format_but_keeps_red(self):
        for bad in ("빨강", "#12345", "00B050"):
            with self.subTest(bad), self.assertRaises(ValueError):
                color_hex(bad)
        for red in ("#FF0000", "#c00000", "#E81010"):                                  # 사용자가 고른 빨간색은 받는다(2026-12-02 사용자 결정)
            self.assertEqual(color_hex(red), red.upper())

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
                  "equipment": {"투입기": {"id": "feeder", "qty_new": {"입고": 1}, "qty_plan": {"new": 0}}},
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
        self.assertEqual(prj.find("투입기").qty_plan, {"new": 0})          # 합계 칸에 정한 수량도 보충 입력에서 받는다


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
                run_sync(pdir, src, pdir / "out" / "x.hwpx", color="#12345")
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
