"""2.2 표 구조 판정과 자기 검증(table_layout, docs/form_generalization.md 1단계).

samples/ 의 시험 문서가 있을 때만 실행한다(풀잎라인, 공고 양식, 충남 소기업형 메딕프로코리아, 경기도형 지디알 사본).
실행: python -m unittest test_table_layout   (poc 폴더에서)
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from hwpx_doc import HwpxDoc, set_cell_text

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PULIP = SAMPLES / "pulip" / "plan_v5.hwpx"
FORM = SAMPLES / "templates" / "forms" / "제조AI특화_2026" / "form.hwpx"
MEDIC = SAMPLES / "medic"
GDR = SAMPLES / "gdr"


def table22(path):
    from form_config import find_table
    doc = HwpxDoc(str(path))
    return doc, find_table(doc, "t22")


@unittest.skipUnless(PULIP.exists() and FORM.exists(), "samples/pulip, 공고 양식 사본이 있어야 합니다")
class TestPairStyle(unittest.TestCase):
    """공정마다 신규·기존 두 칸인 표(제조AI특화): 지금처럼 읽는다."""

    def test_filled_and_blank_form_are_readable(self):
        from table_layout import PAIR, read_22
        for path in (PULIP, FORM):
            with self.subTest(path.name):
                lay = read_22(table22(path)[1])
                self.assertEqual((lay.qty_style, lay.ok), (PAIR, True), lay.reason)
        self.assertEqual(len(read_22(table22(PULIP)[1]).data_rows), 5)

    def test_sync_skips_missing_table_without_stopping(self):
        # 양식의 절 제목이 달라 4.3 표를 찾지 못하면 반영이 오류로 멈췄다(2026-11-23, 충남 소기업형 "4.3 H/W 구입비").
        # 그 표만 건너뛰고 알리며, 나머지(2.2 등)는 반영한다
        import copy
        from equipment import Project
        from form_config import DEFAULT_FORM, attach
        from sync import sync_all
        fixture = SAMPLES / "pulip" / "project_fixture.json"
        if not fixture.exists():
            self.skipTest("project_fixture.json 이 없습니다")
        form = copy.deepcopy(DEFAULT_FORM)
        form["headings"]["t43"] = "이 문서에 없는 제목"
        doc = attach(HwpxDoc(str(PULIP)), form)
        changes, notes = sync_all(doc, Project.load(fixture), parts={"tables"})
        self.assertTrue(any(n.startswith("[확인 필요] 4.3 H/W 구입비: 문서에서 표를 찾지 못해") for n in notes), notes)
        self.assertFalse(any(c.section.startswith("4.3") for c in changes))

    def test_misread_is_detected_by_row_totals(self):
        # 공정 칸의 합이 '합계' 칸과 맞지 않는 행이 절반 이상이면 구조를 잘못 읽은 것으로 본다. 한 행만이면 문서 계산 문제로 보고 대조는 한다
        from table_layout import read_22
        _, t = table22(PULIP)
        lay = read_22(t)
        total = lay.process_cols["합계"]
        set_cell_text(t.cell(lay.data_rows[0], total), "9")
        self.assertTrue(read_22(t).ok)
        for r in lay.data_rows[1:3]:
            set_cell_text(t.cell(r, total), "9")
        bad = read_22(t)
        self.assertFalse(bad.ok)
        self.assertIn("3/5행", bad.reason)


@unittest.skipUnless((MEDIC / "plan_v2.hwpx").exists(), "samples/medic 이 있어야 합니다")
class TestSingleStyle(unittest.TestCase):
    """공정마다 한 칸이고 기존 수량을 괄호로 적는 표(충남 소기업형): 아직 읽지 않고, 거짓 차이 대신 한 건으로 알리며 반영하지 않는다."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        shutil.copy2(MEDIC / "project_fixture.json", self.dir / "project.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_check_reports_structure_once_instead_of_cell_differences(self):
        # 이전에는 열이 한 칸씩 밀려 실제 차이가 없는 문서에서 2.2 거짓 차이 14건이 나왔다(2026-11-23)
        from checker import check_22
        from equipment import Project
        from plan_review import check_tool
        from table_layout import SINGLE, read_22
        doc, t = table22(MEDIC / "plan_v2.hwpx")
        self.assertEqual(read_22(t).qty_style, SINGLE)
        found = check_22(doc, Project.load(self.dir / "project.json"))
        self.assertEqual([(f.kind, f.field, f.doc) for f in found], [("구조", "표 구조", "읽지 못함")])
        self.assertEqual(check_tool(found[0]), "none")                   # 찾기 창에서 고를 수 있는 묶음이 아니다

    def test_sync_skips_unreadable_22_and_plan_disables_tables(self):
        from equipment import Project
        from sync import sync_all
        from sync_plan import unreadable_22
        doc, t = table22(MEDIC / "plan_v2.hwpx")
        before = [c.text for c in t.cells()]
        prj = Project.load(self.dir / "project.json")
        prj.equipment[2].qty_new = {"원료 대기실": 2, "사출실": 1, "금형 작업실": 1}      # 기준정보를 바꿔도
        changes, notes = sync_all(doc, prj, parts={"tables"})
        self.assertEqual([c.text for c in t.cells()], before)              # 2.2 는 쓰지 않는다
        self.assertTrue(any("표를 읽지 못해 2.2·4.x 표와 본문 문장을 반영하지 않았습니다" in n for n in notes), notes)
        self.assertEqual(changes, [])                                      # 4.x 표(열 구성이 다름)와 본문 문장도 쓰지 않는다
        self.assertIn("2.2 표를 읽지 못해", unreadable_22(doc))
        self.assertEqual(unreadable_22(table22(PULIP)[0]) if PULIP.exists() else "", "")

    def test_t16_is_not_written_for_unsupported_form(self):
        # 충남 소기업형 1.6 머리글은 "보유여부"가 아니라 "도입여부"라 반영이 StopIteration 으로 멈췄다. 경기도형은 반영은 되지만
        # 묶은 행("RFID(무선 바코드 스캐너/바코드 프린터)")을 몰라 같은 설비 행을 따로 넣었다(2026-11-23 반영 시험).
        # 표 반영을 지원하지 않는 양식(2.2 를 읽지 못함)은 1.6 도 쓰지 않고, 반영 창에서도 고르지 못한다
        from equipment import Project
        from form_config import find_table
        from sync import sync_all
        from sync_plan import unreadable_16
        from table_layout import read_16
        doc, _ = table22(MEDIC / "plan_v2.hwpx")
        t16 = find_table(doc, "t16")
        before = [c.text for c in t16.cells()]
        self.assertIn("'보유'", read_16(t16)[0])
        changes, notes = sync_all(doc, Project.load(self.dir / "project.json"), parts={"t16"})
        self.assertEqual((changes, [c.text for c in t16.cells()]), ([], before))
        self.assertTrue(any(n.startswith("[확인 필요] 1.6 SW·HW 보유현황: 이 양식의 2.2 표를 읽지 못합니다") for n in notes), notes)
        self.assertIn("1.6 표는 반영할 수 없습니다", unreadable_16(doc))
        if PULIP.exists():
            self.assertEqual(unreadable_16(table22(PULIP)[0]), "")


@unittest.skipUnless((GDR / "plan_v5.hwpx").exists(), "samples/gdr 이 있어야 합니다")
class TestThreeLevelHeader(unittest.TestCase):
    def test_gdr_is_single_style(self):
        # 경기도형: 공정 머리글이 3단이고 공정마다 한 칸, 기존은 괄호("7(3)")
        from table_layout import SINGLE, read_22
        lay = read_22(table22(GDR / "plan_v5.hwpx")[1])
        self.assertEqual((lay.qty_style, lay.ok), (SINGLE, False))


if __name__ == "__main__":
    unittest.main()
