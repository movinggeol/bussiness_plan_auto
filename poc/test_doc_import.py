"""사업계획서 값 가져오기(doc_import.py, docs/doc_import.md) 테스트.

실행: python -m unittest test_doc_import   (poc 폴더에서)
- 단위: 세 값 비교 판정, 규격·구분 나누기, 여러 설비 한 번에 고치기(master_edit.apply_edits)
- 통합: samples/pulip 이 있으면 고정본 기준정보로 반영한 결과를 lxml 로 고쳐(한글에서 고친 것처럼) 가져오기를 시험한다
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from doc_import import MARK_PREFIX, DocImportError, _split_group, _split_spec, _state, apply, candidates, doc_mark, read_values
from equipment import MANUAL_SOURCE, Equipment, Project
from master_edit import MasterError, add_equipment, apply_edits, list_backups, list_removed, update_equipment

PULIP = Path(__file__).resolve().parent.parent / "samples" / "pulip"


class TestState(unittest.TestCase):
    def test_three_way(self):
        self.assertIsNone(_state("q43", 2, 2, 1, True))            # 문서와 기준정보가 같다
        self.assertEqual(_state("q43", 3, 2, 2, True), "doc")      # 문서만 고쳤다(미리 고른다)
        self.assertIsNone(_state("q43", 2, 3, 2, True))            # 기준정보만 고쳤다(반영하면 문서가 바뀐다)
        self.assertEqual(_state("q43", 4, 3, 2, True), "both")     # 양쪽에서 고쳤다
        self.assertEqual(_state("q43", 3, 2, None, False), "nobase")
        self.assertEqual(_state("q43", 3, 2, None, True), "nobase")   # 그 항목의 기준 값이 없다

    def test_units_names_and_spec(self):
        self.assertIsNone(_state("p22", 198.4, 198.4000001, 198.4, True))           # 반올림 차이는 고친 것이 아니다
        self.assertEqual(_state("name22", "관제 모니터", "관제모니터", "관제모니터", True), "doc")   # 표의 띄어쓰기도 표기다
        self.assertIsNone(_state("spec43", "- 사양 : A", "", "- 사양 : A", True))     # 기준정보 규격이 비면 문서 규격을 둔다

    def test_split(self):
        self.assertEqual(_split_spec("- 사양 : 10인치\n- 모델명 : Q-T10\n- 제조사 : 주식회사 큐이노텍"),
                         {"spec": "- 사양 : 10인치", "model": "Q-T10", "maker": "주식회사 큐이노텍"})
        self.assertEqual(_split_group("IT 시스템/디스플레이"), {"group": "IT 시스템", "subgroup": "디스플레이"})


class TestApplyEdits(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        Project("테스트", "사업", ["침지", "포장"], [
            Equipment("col", "데이터 수집장치", unit_price=1000, qty_new={"침지": 2}, source="견적서.xlsx"),
            Equipment("cl", "청소기", unit_price=5000, qty_new={"포장": 1}, source=MANUAL_SOURCE),
        ]).save(self.dir / "project.json")
        (self.dir / "overrides.json").write_text(json.dumps({
            "company": "테스트", "business": "사업", "processes": ["침지", "포장"], "quotes": [],
            "equipment": {"데이터 수집장치": {"id": "col", "qty_new": {"침지": 2}}}}, ensure_ascii=False), encoding="utf-8")
        (self.dir / "layout.json").write_text(json.dumps({
            "drawing": "drawing.png", "zones": [], "items": [{"eq": "cl", "kind": "new", "x": 1, "y": 1}]}), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_one_backup_for_many_changes(self):
        r = apply_edits(self.dir, {"col": {"qty_new": {"침지": 3}, "unit_price": 9}},
                        [{"name": "포장기", "qty_new": {"포장": 1}, "unit_price": 100}], ["cl"], "사업계획서 값 가져오기")
        prj = Project.load(self.dir / "project.json")
        col = prj.find("데이터 수집장치")
        self.assertEqual((col.qty_new, col.unit_price), ({"침지": 3}, 1000))   # 견적서 설비의 단가는 받지 않는다
        self.assertIsNone(prj.find("청소기"))
        self.assertEqual((prj.find("포장기").source, r["placed_removed"]), (MANUAL_SOURCE, 1))
        self.assertEqual([b["reason"] for b in list_backups(self.dir)], ["사업계획서 값 가져오기"])
        self.assertEqual(json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))["items"], [])
        self.assertEqual([(x["name"], x["restorable"]) for x in list_removed(self.dir)], [("청소기", True)])   # 관리 창에서 되살린다

    def test_nothing_saved_when_one_fails(self):
        before = (self.dir / "project.json").read_bytes()
        with self.assertRaises(MasterError):
            apply_edits(self.dir, {"col": {"qty_new": {"침지": 5}}}, [{"name": "청소 기"}], [], "사업계획서 값 가져오기")
        self.assertEqual((self.dir / "project.json").read_bytes(), before)
        self.assertEqual(list_backups(self.dir), [])


@unittest.skipUnless((PULIP / "plan_v5.hwpx").exists() and (PULIP / "project_fixture.json").exists(),
                     "samples/pulip 문서가 있어야 합니다")
class TestPulip(unittest.TestCase):
    """고정본 기준정보로 반영한 결과(out.hwpx)를 고쳐 가져온다."""

    def setUp(self):
        from sync_run import run_sync
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        Project.load(PULIP / "project_fixture.json").save(self.dir / "project.json")
        shutil.copy(PULIP / "plan_v5.hwpx", self.dir / "plan_v5.hwpx")
        self.out = self.dir / "out" / "out.hwpx"
        run_sync(self.dir, self.dir / "plan_v5.hwpx", self.out, only=["tables", "t16"])

    def tearDown(self):
        self._tmp.cleanup()

    def prj(self) -> Project:
        return Project.load(self.dir / "project.json")

    def edit(self, fn, name="edited.hwpx") -> Path:
        """반영 결과를 열어 fn(문서, 2.2 표, 4.3 표, 행 찾기)으로 고치고 저장한다(한글에서 고친 것을 흉내 낸다)."""
        from form_config import find_table, open_doc
        from hwpx_doc import norm
        doc = open_doc(self.out, self.dir)
        t22, t43 = find_table(doc, "t22"), find_table(doc, "t43")

        def row(t, col, name):
            return next(c.row for c in t.cells() if c.col == col and norm(c.text) == norm(name))
        fn(doc, t22, t43, row)
        out = self.dir / name
        doc.save(str(out))
        return out

    def cands(self, path) -> dict:
        from form_config import open_doc
        return candidates(open_doc(path, self.dir), self.prj(), self.dir)

    @staticmethod
    def col43(t43, head):
        from hwpx_doc import norm
        return next(c.col for c in t43.cells() if c.row == 0 and norm(c.text).startswith(head))

    def set22(self, process, value, name="식품 물성 측정기"):
        from checker import process_cols
        from hwpx_doc import norm, set_cell_text

        def fn(doc, t22, t43, row):
            set_cell_text(t22.cell(row(t22, 0, name), process_cols(t22)[norm(process)]), str(value))
        return fn

    def test_same_name_43_rows_pair_by_model(self):
        """회귀(2026-12-02 전사 점검): 값 가져오기가 4.3 의 같은 명칭 행을 규격 칸의 모델명이 아니라 행 순서로 짝지어, 두 행의 순서가
        기준정보와 다르면(반영은 문서의 행 순서를 지킨다) 서로 다른 설비의 단가·규격을 가져왔다. 반영처럼 모델명으로 짝짓는다."""
        import copy as _copy
        from form_config import open_doc
        from hwpx_doc import norm, set_cell_text
        from sync_run import run_sync
        prj = self.prj()
        base = prj.find("데이터 수집장치")
        twin = _copy.deepcopy(base)
        twin.id, twin.model, twin.spec, twin.unit_price = "eq_twin", "TWIN-100", "- 통신: LTE", 777_000
        twin.qty_new, twin.qty_existing = {prj.columns[0]: 1}, {}
        prj.equipment.insert(prj.equipment.index(base) + 1, twin)
        prj.save(self.dir / "project.json")
        run_sync(self.dir, self.dir / "plan_v5.hwpx", self.out, only=["tables", "t16"])

        def swap(doc, t22, t43, row):                    # 두 행의 값을 맞바꾼다 = 문서의 행 순서가 기준정보와 반대
            name_col = self.col43(t43, "품명")
            rows = [c.row for c in t43.cells() if c.col == name_col and norm(c.text) == norm(base.name)]
            cols = [self.col43(t43, h) for h in ("규격", "단가", "수량", "소계")]
            a, b = [t43.cell(rows[0], c).text for c in cols], [t43.cell(rows[1], c).text for c in cols]
            for c, x, y in zip(cols, a, b):
                set_cell_text(t43.cell(rows[0], c), y)
                set_cell_text(t43.cell(rows[1], c), x)
        doc = open_doc(self.edit(swap), self.dir)
        v = read_values(doc, self.prj())["rows"]
        self.assertIn("TWIN-100", v["eq_twin"]["spec43"])
        self.assertNotIn("TWIN-100", v[base.id]["spec43"])
        self.assertEqual(v["eq_twin"]["p43"], 777)

    def test_right_after_sync_nothing_to_import(self):
        from form_config import open_doc
        doc = open_doc(self.out, self.dir)
        self.assertTrue(doc_mark(doc).startswith(MARK_PREFIX))
        c = candidates(doc, self.prj(), self.dir)
        self.assertEqual((c["items"], c["count"]), ([], 0))
        self.assertEqual(c["base"]["mark"], doc_mark(doc))
        state = json.loads((self.dir / "sync_state.json").read_text(encoding="utf-8"))
        self.assertIn("sources", state)                                   # 그림 확인 기록과 함께 남는다
        self.assertEqual(list(state["written"]), [doc_mark(doc)])

    def test_edited_quantity_survives_next_sync(self):
        # 사용자 질문(2026-11-25): 한글에서 고치고 반영하면 고친 값이 남는가. 가져온 뒤 반영하면 2.2·4.3 이 모두 고친 값이 된다
        from checker import check_all
        from form_config import open_doc
        from sync_run import run_sync
        edited = self.edit(self.set22("침지", 2))
        c = self.cands(edited)
        self.assertEqual([(it["key"], it["state"], it["check"], it["value"]) for it in c["items"]],
                         [("texture_analyzer|qty_new:침지", "doc", True, 2)])
        doc = open_doc(edited, self.dir)
        r = apply(self.dir, doc, [{"key": it["key"], "value": it["value"]} for it in c["items"] if it["check"]])
        self.assertEqual(r["changes"], ["식품 물성 측정기: 침지 신규 수량 1 → 2"])
        self.assertEqual(self.prj().find("식품 물성 측정기").qty_new, {"침지": 2})
        again = self.dir / "out" / "again.hwpx"
        run_sync(self.dir, edited, again, only=["tables", "t16"])
        d2 = open_doc(again, self.dir)
        findings = [f for f in check_all(d2, self.prj()) if not f.section.startswith(("문서 앞부분", "1.6 SW, HW"))]
        self.assertEqual(findings, [])
        self.assertEqual(candidates(d2, self.prj(), self.dir)["items"], [])

    def test_sync_without_import_reverts_and_plan_warns(self):
        # 가져오지 않고 반영하면 지금처럼 기준정보 값으로 돌아간다. 반영 창은 그 전에 알린다
        from checker import check_22
        from form_config import open_doc
        from sync_plan import plan
        from sync_run import run_sync
        edited = self.edit(self.set22("침지", 2))
        p = plan(self.dir, edited, "file:edited.hwpx")
        self.assertEqual((p["import_count"], p["import_base"]), (1, True))
        again = self.dir / "out" / "again.hwpx"
        run_sync(self.dir, edited, again, only=["tables"])
        self.assertEqual(check_22(open_doc(again, self.dir), self.prj()), [])

    def test_master_change_after_sync_is_not_listed(self):
        update_equipment(self.dir, "texture_analyzer", {"qty_new": {"침지": 3}})    # 반영 뒤 기준정보에서 고침
        self.assertEqual(self.cands(self.out)["items"], [])
        c = self.cands(self.edit(self.set22("침지", 2)))                          # 양쪽에서 고침
        self.assertEqual([(it["state"], it["check"], it["base"]) for it in c["items"]], [("both", False, "1")])

    def test_original_without_mark_has_no_base(self):
        c = self.cands(self.dir / "plan_v5.hwpx")
        self.assertIsNone(c["base"])
        self.assertTrue(c["items"])
        self.assertFalse(any(it["check"] for it in c["items"]))                 # 결정 12-3: 미리 고르지 않는다
        self.assertEqual({it["state"] for it in c["items"]} - {"nobase", "inner"}, set())

    def test_quote_price_is_blocked_manual_price_is_taken(self):
        from hwpx_doc import set_cell_text
        add_equipment(self.dir, {"name": "청소기", "group": "자동화 설비", "unit_price": 5000, "qty_new": {"포장": 1}})
        from sync_run import run_sync
        run_sync(self.dir, self.dir / "plan_v5.hwpx", self.out, only=["tables", "t16"])

        def fn(doc, t22, t43, row):
            price = self.col43(t43, "단가")
            set_cell_text(t43.cell(row(t43, self.col43(t43, "품명"), "식품 물성 측정기"), price), "9,999")
            set_cell_text(t43.cell(row(t43, self.col43(t43, "품명"), "청소기"), price), "7")
        c = self.cands(self.edit(fn))
        got = {it["label"]: it for it in c["items"] if it["title"] == "단가"}
        self.assertTrue(got["식품 물성 측정기"]["blocked"].startswith("견적서에서 온 설비입니다"))   # 결정 12-1
        self.assertEqual((got["청소기"]["value"], got["청소기"]["check"], got["청소기"]["blocked"]), (7000, True, ""))
        from form_config import open_doc
        with self.assertRaises(DocImportError):
            apply(self.dir, open_doc(self.dir / "edited.hwpx", self.dir),
                  [{"key": got["식품 물성 측정기"]["key"], "value": got["식품 물성 측정기"]["value"]}])
        with self.assertRaises(DocImportError):                                  # 값이 다르면(창을 연 뒤 바뀜) 받지 않는다
            apply(self.dir, open_doc(self.dir / "edited.hwpx", self.dir), [{"key": got["청소기"]["key"], "value": 1}])

    def test_server_lists_without_saving_then_imports(self):
        from layout_server import App
        from workspace import add_plan
        edited = self.edit(self.set22("침지", 2))
        pid = add_plan(self.dir, "고친 판", "edited.hwpx", edited.read_bytes())["id"]
        before = (self.dir / "project.json").read_bytes()
        app = App(self.dir)
        r = app.plan_import(pid)
        self.assertEqual((r["ok"], r["count"]), (True, 1))
        self.assertEqual((self.dir / "project.json").read_bytes(), before)       # 후보만 보일 때는 저장하지 않는다
        self.assertEqual(app.sync_plan(pid)["import_count"], 1)                  # 반영 창 알림
        r = app.plan_import(pid, [{"key": it["key"], "value": it["value"]} for it in r["items"]])
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.prj().find("식품 물성 측정기").qty_new, {"침지": 2})
        self.assertFalse(app.plan_import(pid, [])["ok"])                          # 고른 것이 없으면 거부
        self.assertFalse(app.plan_import("없음")["ok"])

    def test_rename_added_row_and_deleted_row(self):
        from hwpx_doc import delete_row, set_cell_text

        def fn(doc, t22, t43, row):
            for t, col in ((t22, 0), (t43, self.col43(t43, "품명"))):
                set_cell_text(t.cell(row(t, col, "식품 물성 측정기"), col), "식품 물성 측정장치")   # 명칭만 바꿈(단가·금액 같음)
                delete_row(t, row(t, col, "관제모니터"))                                          # 행을 지움
        c = self.cands(self.edit(fn))
        by = {it["key"]: it for it in c["items"]}
        self.assertEqual((by["texture_analyzer|name"]["value"], by["texture_analyzer|name"]["check"]), ("식품 물성 측정장치", True))
        self.assertEqual((by["control_monitor|delete"]["state"], by["control_monitor|delete"]["check"]), ("doc", False))  # 결정 12-2
        self.assertNotIn("doc:식품물성측정장치|add", by)                         # 이름이 바뀐 같은 설비로 본다
