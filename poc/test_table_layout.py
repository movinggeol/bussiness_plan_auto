"""양식 일반화 시험(docs/form_generalization.md): 1단계 2.2 표 구조 판정과 자기 검증, 2단계 한 칸 + 괄호 표기 읽기와 양식 설정,
3단계 설비명 대조(별칭·묶은 행·이름 후보, name_match.py).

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

    def test_check_reads_single_style_without_false_differences(self):
        # 이전에는 열이 한 칸씩 밀려 실제 차이가 없는 문서에서 2.2 거짓 차이 14건이 나왔다(2026-11-23).
        # 2단계: 공정마다 한 칸 + 괄호 표기를 읽는다. 견적서와 문서가 같으므로 2.2 차이 0건
        from checker import check_22
        from equipment import Project
        from table_layout import SINGLE, read_22
        doc, t = table22(MEDIC / "plan_v2.hwpx")
        lay = read_22(t)
        self.assertEqual((lay.qty_style, lay.ok, len(lay.data_rows)), (SINGLE, True, 6))
        self.assertEqual(lay.total_cols, {"new": 7, "old": 8})
        self.assertEqual(check_22(doc, Project.load(self.dir / "project.json")), [])

    def test_whole_check_with_form_preset(self):
        # 사업별 설정(충남소기업형_2026): 4.3 제목 "H/W 구입비", 1.6 에 기존 장비 행 없음. 4.3 구분이 한 칸, 4.4 "해당 없음"이 품명 칸.
        # 남는 것은 문서의 실제 오타(4.3 구분 "식별시스템 (RFID, 바코드" 닫는 괄호 빠짐)뿐이다
        from checker import doc_findings
        from equipment import Project
        from form_config import open_doc
        (self.dir / "form.json").write_text(json.dumps({"base": "충남소기업형_2026"}), encoding="utf-8")
        found = doc_findings(open_doc(MEDIC / "plan_v2.hwpx", self.dir), Project.load(self.dir / "project.json"), self.dir)
        found = [f for f in found if not f.startswith("[그림]")]          # 그림 속 글자 점검(M6)은 이 시험의 대상이 아니다
        self.assertEqual(len(found), 2, found)
        self.assertTrue(all("4.3 H/W 구입비" in f and "| 구분:" in f and "바코드/" in f for f in found), found)

    def test_review_check_is_reference_only_for_unsupported_form(self):
        # 찾기 창의 도구 대조: 반영을 지원하지 않는 양식이면 묶음을 고를 수 없게(모두 참고) 하고 이유를 안내한다.
        # 고를 수 있게 두면 "고친 결과 보기"를 눌러도 반영이 막혀 아무것도 바뀌지 않는다
        from plan_review import check_items
        from workspace import add_plan
        (self.dir / "form.json").write_text(json.dumps({"base": "충남소기업형_2026"}), encoding="utf-8")
        pid = add_plan(self.dir, "V2.0", "plan_v2.hwpx", (MEDIC / "plan_v2.hwpx").read_bytes())["id"]
        chk = check_items(self.dir, pid)
        self.assertTrue(chk["items"])
        self.assertEqual({i["tool_item"] for i in chk["items"]}, {"none"})
        self.assertIn("참고로만", chk["note"])

    def test_unreadable_quantity_is_reported_once(self):
        # 수량 칸을 숫자로 읽지 못하면(예: "약 2") 칸 단위 대조를 하지 않고 "[구조]" 한 건으로 알린다
        from checker import check_22
        from equipment import Project
        from plan_review import check_tool
        doc, t = table22(MEDIC / "plan_v2.hwpx")
        from table_layout import read_22
        lay = read_22(t)
        set_cell_text(t.cell(lay.data_rows[2], lay.process_cols["원료대기실"]), "약 2")
        found = check_22(doc, Project.load(self.dir / "project.json"))
        self.assertEqual([(f.kind, f.doc) for f in found], [("구조", "읽지 못함")])
        self.assertIn("숫자로 읽지 못한 행", found[0].expected)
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
        # 2단계에서 한 칸 방식을 읽게 되었어도 반영(쓰기)은 5단계 전까지 하지 않는다(결정 4)
        self.assertTrue(any("아직 반영하지 않습니다" in n and "2.2·4.x 표와 본문 문장을 반영하지 않았습니다" in n
                            for n in notes), notes)
        self.assertEqual(changes, [])                                      # 4.x 표(열 구성이 다름)와 본문 문장도 쓰지 않는다
        self.assertIn("반영할 수 없습니다", unreadable_22(doc))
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
        self.assertTrue(any(n.startswith("[확인 필요] 1.6 SW·HW 보유현황:") and "반영하지 않았습니다" in n for n in notes), notes)
        self.assertIn("1.6 표는 반영할 수 없습니다", unreadable_16(doc))
        if PULIP.exists():
            self.assertEqual(unreadable_16(table22(PULIP)[0]), "")


@unittest.skipUnless((GDR / "plan_v5.hwpx").exists(), "samples/gdr 이 있어야 합니다")
class TestThreeLevelHeader(unittest.TestCase):
    """경기도형: 공정 머리글이 3단이고 공정마다 한 칸, "합계"(신규+기존)·"신규 도입"·"기존 활용" 열, 금액은 원 단위."""

    @classmethod
    def setUpClass(cls):
        cls.doc, cls.t = table22(GDR / "plan_v5.hwpx")

    def test_reads_three_level_header(self):
        from table_layout import SINGLE, read_22
        lay = read_22(self.t)
        self.assertEqual((lay.qty_style, lay.ok, len(lay.data_rows)), (SINGLE, True, 8))
        self.assertEqual(lay.total_cols, {"sum": 9, "new": 10, "old": 11})
        self.assertEqual(lay.process_paths["압출동(2공장)"], "2공장 (기존 구축지) > 압출동 (2공장)")

    def test_self_referencing_formula_is_kept(self):
        # "=SUM(D?:K?)"가 자기 합계 칸을 포함한다. 이전에는 반복 계산이 자기 값을 계속 더해 147이 되었다(대조는 거짓 차이,
        # 반영 모드라면 문서에 147을 썼다). 계산하지 않고 저장된 값(7)을 두며, 확인 모드에서만 알린다
        from hwpx_doc import recalc_table
        doc, t = table22(GDR / "plan_v5.hwpx")
        report = recalc_table(t, apply=False)
        self.assertEqual([(r["row"], r["col"], r.get("self_ref")) for r in report], [(7, 9, True)])
        self.assertEqual(recalc_table(t, apply=True), [])
        self.assertEqual(t.cell(7, 9).text.strip(), "7")
        self.assertEqual(t.cell(11, 9).text.strip(), "34")                  # 그 칸을 더하는 "계" 행도 그대로

    def _check(self, form):
        from checker import doc_findings
        from equipment import Project
        from form_config import open_doc
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            shutil.copy2(GDR / "project_fixture.json", d / "project.json")
            (d / "form.json").write_text(json.dumps(form, ensure_ascii=False), encoding="utf-8")
            found = doc_findings(open_doc(GDR / "plan_v5.hwpx", d), Project.load(d / "project.json"), d)
        return [f for f in found if not f.startswith("[그림]")]           # 그림 속 글자 점검(M6)은 이 시험의 대상이 아니다

    def test_whole_check_shows_only_real_differences(self):
        # 사업별 설정(경기도형_2026): 4.3 은 "7.1 H/W 구입비"(원 단위). 견적서(3월)와 문서 V5.0 의 실제 차이만 남는다.
        # 3단계: 이름이 다른 같은 설비(문서 "온·습도 데이터 수집장치", 1.6 묶은 행 "RFID(무선 바코드 스캐너/바코드 프린터)")는
        # "행 없음"과 "문서에만 있음" 두 건 대신 "명칭 후보" 한 건으로 알린다(같은 단가·금액, 분류 행과 낱말 공유)
        found = self._check({"base": "경기도형_2026"})
        text = "\n".join(found)
        self.assertNotIn("단가(원)", text)                                   # 원 단위로 대조한다
        self.assertIn("4.3 H/W 구입비 | 바코드 프린터 | 규격", text)
        self.assertIn("자기 칸을 포함한 계산식(순환 참조)", text)              # 문서의 계산식 "=SUM(D?:K?)"가 자기 합계 열을 포함
        self.assertNotIn("태블릿 PC | 규격", text)                           # 줄 구분 기호("/")만 다른 규격은 같다
        self.assertEqual(sum(f.startswith("[명칭 후보]") and "| 데이터 수집장치 |" in f for f in found), 3)   # 1.6·2.2·4.3
        self.assertEqual(sum(f.startswith("[명칭 후보] 1.6") and "RFID" in f for f in found), 2)          # 스캐너·프린터
        self.assertNotIn("[문서에만 있음]", text)
        self.assertEqual(len(found), 9, text)

    def test_aliases_and_grouped_rows(self):
        # 고객사 form.json 에 별칭과 묶은 행을 적으면 같은 설비로 대조한다. 남는 것: 명칭 차이(반영하면 기준정보 이름으로 고친다)와,
        # 이제 행이 맞아 드러나는 데이터 수집장치 규격 차이(게이트웨이 cMT-FHDX-820 -> cMT-SVR-200)
        found = self._check({"base": "경기도형_2026",
                             "aliases": {"온·습도 데이터 수집장치": "data_collector", "온·습도 데이터 수집 장치": "data_collector"},
                             "grouped_rows": {"RFID(무선 바코드 스캐너/ 바코드 프린터)": ["scanner", "printer"]}})
        text = "\n".join(found)
        self.assertNotIn("[명칭 후보]", text)
        self.assertEqual(sum("| 데이터 수집장치 | 명칭:" in f for f in found), 3, text)
        self.assertIn("4.3 H/W 구입비 | 데이터 수집장치 | 규격", text)
        self.assertNotIn("RFID", text)                                       # 묶은 행 금액 2.66 = 스캐너 0.91 + 프린터 1.75


@unittest.skipUnless(PULIP.exists() and (SAMPLES / "pulip" / "project_fixture.json").exists(), "samples/pulip 이 있어야 합니다")
class TestNameMatch16(unittest.TestCase):
    """1.6 반영의 이름 대조(3단계). 담꽃 반영 시험(2026-11-23)과 같은 상황: 문서에 오타 행("테블릿 PC")과 금액을 적은 분류 행
    ("RFID(바코드, QR코드)")이 있는데, 반영이 "태블릿 PC"·"바코드 스캐너" 행을 더 넣어 같은 설비가 두 번 계산되었다."""

    def setUp(self):
        from equipment import Equipment, Project
        from form_config import find_table
        self.doc = HwpxDoc(str(PULIP))
        self.t = find_table(self.doc, "t16")
        self.prj = Project.load(SAMPLES / "pulip" / "project_fixture.json")
        self.prj.equipment.append(Equipment(id="scanner_t", name="바코드 스캐너", group="IT 시스템", subgroup="식별시스템",
                                            unit_price=130_000, qty_new={"입고": 1}))
        head = {"".join(c.text.split()): c.col for c in self.t.cells() if c.row == 1}
        self.new_col = next(c for k, c in head.items() if k.startswith("신규"))
        self.amt_col = next(c for k, c in head.items() if k.startswith("추정금액"))
        for c in self.t.cells():
            if c.col == 1 and c.text.replace(" ", "") == "태블릿PC":
                set_cell_text(c, "테블릿 PC")
            if c.col == 1 and "".join(c.text.split()).startswith("RFID"):
                self.rfid = c.row
                set_cell_text(self.t.cell(c.row, self.new_col), "√")
                set_cell_text(self.t.cell(c.row, self.amt_col), "0.13")

    def names(self):
        return [" ".join(c.text.split()) for c in self.t.cells() if c.col == 1]

    def test_candidates_are_not_added_twice(self):
        from sync import sync_all
        changes, notes = sync_all(self.doc, self.prj, parts={"t16"}, deletable_16=set())
        names = self.names()
        self.assertNotIn("태블릿 PC", names)
        self.assertNotIn("바코드 스캐너", names)
        self.assertIn("테블릿 PC", names)
        self.assertTrue(any("'테블릿 PC' 행이 '태블릿 PC'과(와) 같은 설비일 수 있어 행을 넣지 않았습니다" in n for n in notes), notes)
        self.assertTrue(any("RFID" in n and "'바코드 스캐너'과(와) 같은 설비일 수 있어" in n for n in notes), notes)

    def test_aliases_and_grouped_rows_are_written(self):
        import copy
        from checker import check_16
        from form_config import DEFAULT_FORM, attach
        from sync import sync_all
        form = copy.deepcopy(DEFAULT_FORM)
        form["aliases"] = {"테블릿 PC": "tablet_pc"}
        form["grouped_rows"] = {"RFID(바코드, QR코드)": ["scanner_t"]}
        attach(self.doc, form)
        set_cell_text(self.t.cell(self.rfid, self.amt_col), "0.5")          # 묶은 행 금액이 틀린 상태에서 반영
        changes, notes = sync_all(self.doc, self.prj, parts={"t16"}, deletable_16=set())
        names = self.names()
        self.assertIn("태블릿 PC", names)                                    # 별칭 행을 기준정보 이름으로 고친다
        self.assertNotIn("테블릿 PC", names)
        self.assertNotIn("바코드 스캐너", names)                              # 묶은 행에 들어가므로 따로 넣지 않는다
        self.assertEqual(self.t.cell(self.rfid, self.amt_col).text.strip(), "0.13")
        self.assertTrue(any(c.field == "명칭" and c.before == "테블릿 PC" for c in changes), changes)
        self.assertEqual(check_16(self.doc, self.prj), [])                  # 반영 직후 대조 0건


class TestFormOptions(unittest.TestCase):
    """2단계에서 더한 양식 설정: 표별 금액 단위(units), 1.6 기존 장비 행(t16_existing_rows)."""

    def test_presets_and_errors(self):
        from form_config import DEFAULT_FORM, FormError, load_form
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "form.json").write_text(json.dumps({"base": "경기도형_2026"}), encoding="utf-8")
            form = load_form(d)
            self.assertEqual((form["units"]["t43"], form["units"]["t22"], form["t16_existing_rows"]), ("원", "만원", False))
            self.assertEqual(load_form(None)["t16_existing_rows"], True)
            self.assertEqual(DEFAULT_FORM["units"]["t43"], "천원")                    # 기본값은 바뀌지 않는다
            for bad in ({"t16_existing_rows": "아니요"}, {"units": {"t99": "원"}}):
                (d / "form.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
                with self.assertRaises(FormError):
                    load_form(d)


class TestNameMatchRules(unittest.TestCase):
    """name_match.py 의 판정 규칙."""

    def test_rules(self):
        from name_match import candidate_for, is_category, one_edit_apart, remap, shares_word
        self.assertTrue(one_edit_apart("테블릿 PC", "태블릿PC"))            # 오타 한 글자(띄어쓰기 무시)
        self.assertTrue(one_edit_apart("데이터 수집장치", "데이터 수집 장치1"))
        self.assertFalse(one_edit_apart("관제모니터", "관제 모니터"))        # 띄어쓰기만 다르면 같은 이름(후보가 아니다)
        self.assertFalse(one_edit_apart("PC", "PD"))                         # 세 글자 미만은 보지 않는다
        self.assertTrue(shares_word("무선 바코드 스캐너", "RFID\n(바코드, QR코드)"))
        self.assertFalse(shares_word("관제모니터", "RFID(바코드, QR코드)"))
        self.assertTrue(is_category("RFID (바코드, QR코드)") and not is_category("바코드 스캐너"))
        self.assertEqual(candidate_for("무선 바코드 스캐너", ["Edge PC"], ["RFID(바코드, QR코드)"]), "RFID(바코드, QR코드)")
        self.assertIsNone(candidate_for("청소기", ["Edge PC"], ["RFID(바코드, QR코드)"]))
        self.assertEqual(remap({"a": 1, "b": 2}, {"a": "x", "b": "a"}), {"x": 1, "b": 2})   # 이미 있는 이름은 덮지 않는다


class TestFormProbe(unittest.TestCase):
    """양식 판별(4단계, form_probe.py): 시험 문서마다 맞는 사업별 설정을 고른다. 표지의 사업 이름이 가장 강한 근거다
    (표 구조만으로는 정부일반형·전북 지역특화형처럼 같은 점수가 나는 설정이 있다)."""
    DOCS = [(PULIP, ""), (SAMPLES / "담꽃" / "plans" / "p2.hwpx", "전북지역특화형_2026"),
            (SAMPLES / "dulpul" / "plan_v4.hwpx", "정부일반형_2026"), (MEDIC / "plan_v2.hwpx", "충남소기업형_2026"),
            (GDR / "plan_v5.hwpx", "경기도형_2026")]

    def test_picks_matching_preset(self):
        from form_probe import probe
        for path, want in self.DOCS:
            if not path.exists():
                continue
            with self.subTest(path.parent.name):
                self.assertEqual(probe(path)["best"], want)

    def test_summary_and_write_base(self):
        from form_probe import probe, summary, write_base
        if not (MEDIC / "plan_v2.hwpx").exists():
            self.skipTest("samples/medic 이 없습니다")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "form.json").write_text(json.dumps({"aliases": {"테블릿 PC": "tablet_pc"}}, ensure_ascii=False), encoding="utf-8")
            s = summary(probe(MEDIC / "plan_v2.hwpx", d))
            self.assertIn("양식: 제조AI특화 2026", s["text"])                   # 지금 설정(base 없음 = 기본값)
            self.assertIn("대조만 합니다", s["text"])                            # 2.2 한 칸 + 괄호 표기: 표 반영 안 함
            self.assertIn('{"base": "충남소기업형_2026"}', s["advice"])
            write_base(d, "충남소기업형_2026")
            own = json.loads((d / "form.json").read_text(encoding="utf-8"))
            self.assertEqual(own, {"aliases": {"테블릿 PC": "tablet_pc"}, "base": "충남소기업형_2026"})   # 다른 값은 둔다
            s = summary(probe(MEDIC / "plan_v2.hwpx", d))
            self.assertEqual(s["advice"], "")
            self.assertIn("양식: 충남 소기업형 2026 · 설비 표 5개 중 4개 읽음", s["text"])
            self.assertTrue(any(x.startswith("4.3 H/W 구입비: 읽음, 금액 단위 천원") for x in s["details"]), s["details"])


class TestParseQty(unittest.TestCase):
    def test_single_style_notation(self):
        from table_layout import parse_qty
        self.assertEqual([parse_qty(x) for x in ("", "2", "(1)", "7(3)", "1 (2)", "약 2", "1,0")],
                         [(0, 0), (2, 0), (0, 1), (7, 3), (1, 2), None, None])


if __name__ == "__main__":
    unittest.main()
