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
from test_draft import form_copy

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PULIP = SAMPLES / "pulip" / "plan_v5.hwpx"
FORM = form_copy("제조AI특화_2026")                 # 공고 양식 사본(연도 폴더 아래에 있어도 찾는다)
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

    def test_columns_differ_from_master_block_tables(self):
        """회귀(2026-12-02 전사 점검): 설치 위치를 정한 고객사를 공정 열로 된 문서(풀잎라인 v5)에 반영하면 반영이 기준정보 열만 써서
        문서에만 있는 열('입고'·'세척')의 수량이 빈칸이 되고 변경 내역에도 나오지 않았다. 열이 다르면 표·본문을 쓰지 않고 알리며,
        반영 창의 표 항목도 막는다. 열이 같으면(시험 고정본) 막지 않는다. docs/location_table.md 8.5"""
        from equipment import Project
        from sync import sync_all
        from sync_plan import unreadable_22
        from table_layout import column_gap
        fixture = SAMPLES / "pulip" / "project_fixture.json"
        if not fixture.exists():
            self.skipTest("project_fixture.json 이 없습니다")
        doc, t = table22(PULIP)
        prj = Project.load(fixture)
        self.assertEqual((column_gap(doc, prj.columns), unreadable_22(doc, prj)), ("", ""))
        prj.locations = ["사무실", "세척실"] + prj.columns[2:]          # 앞의 두 열(입고, 세척)을 설치 위치 '사무실'·'세척실'로
        gap = column_gap(doc, prj.columns)
        self.assertIn("(문서에만 있음: 입고, 세척 / 기준정보에만 있음: 세척실)", gap)
        self.assertIn(gap, unreadable_22(doc, prj))
        before = [c.text for c in t.cells()]
        changes, notes = sync_all(doc, prj, parts={"tables"})
        self.assertEqual((changes, [c.text for c in t.cells()]), ([], before))
        self.assertIn(f"[확인 필요] 2.2 도입예정 장비 세부내역: 2.2·4.x 표와 본문 문장을 반영하지 않았습니다. {gap}", notes)
        prj.locations = None
        self.assertIn("기준정보의 공정과 다릅니다", column_gap(doc, ["입고"], "공정"))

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
        # 남는 것은 설비명 표기 한 건이다: 표의 설비명은 기준정보 표기로 통일한다(문서 "태블릿 PC", 견적서 "태블릿PC", 2026-11-24)
        found = check_22(doc, Project.load(self.dir / "project.json"))
        self.assertEqual([(f.item, f.field, f.doc) for f in found], [("태블릿PC", "명칭", "태블릿 PC")])

    def test_whole_check_with_form_preset(self):
        # 사업별 설정(충남소기업형_2026): 4.3 제목 "H/W 구입비", 1.6 에 기존 장비 행 없음. 4.3 구분이 한 칸, 4.4 "해당 없음"이 품명 칸.
        # 남는 것은 문서의 실제 오타(4.3 구분 "식별시스템 (RFID, 바코드" 닫는 괄호 빠짐)뿐이다
        from checker import doc_findings
        from equipment import Project
        from form_config import open_doc
        (self.dir / "form.json").write_text(json.dumps({"base": "충남소기업형_2026"}), encoding="utf-8")
        found = doc_findings(open_doc(MEDIC / "plan_v2.hwpx", self.dir), Project.load(self.dir / "project.json"), self.dir)
        found = [f for f in found if not f.startswith("[그림]")]          # 그림 속 글자 점검(M6)은 이 시험의 대상이 아니다
        # 2026-11-24: 표의 설비명 표기 차이도 알린다(2.2·4.3 의 "태블릿 PC", 도구가 쓰지 않는 수집 표는 [명칭] 알림 한 건)
        typo = [f for f in found if "| 구분:" in f]
        self.assertEqual(len(typo), 2, found)
        self.assertTrue(all("4.3 H/W 구입비" in f and "바코드/" in f for f in typo), found)
        self.assertEqual(sorted(f.split(" | ")[0] for f in found if "| 명칭:" in f), ["[불일치] 2.2 도입예정 장비 세부내역", "[불일치] 4.3 H/W 구입비"])
        self.assertEqual(sum(f.startswith("[명칭]") for f in found), 1, found)
        self.assertEqual(len(found), 5, found)

    def test_review_check_groups_are_selectable(self):
        # 5단계부터 이 양식도 반영하므로 찾기 창의 도구 대조 묶음을 고를 수 있다(남은 차이: 4.3 구분 오타 2건 -> 표 묶음)
        from plan_review import check_items
        from workspace import add_plan
        (self.dir / "form.json").write_text(json.dumps({"base": "충남소기업형_2026"}), encoding="utf-8")
        pid = add_plan(self.dir, "V2.0", "plan_v2.hwpx", (MEDIC / "plan_v2.hwpx").read_bytes())["id"]
        chk = check_items(self.dir, pid)
        self.assertEqual(chk["note"], "")
        self.assertIn("tables", {i["tool_item"] for i in chk["items"]})

    def test_unreadable_quantity_blocks_check_and_sync(self):
        # 수량 칸을 숫자로 읽지 못하면(예: "약 2") 칸 단위 대조를 하지 않고 "[구조]" 한 건으로 알리며, 표·1.6 을 반영하지 않는다
        from checker import check_22
        from equipment import Project
        from plan_review import check_tool
        from sync import sync_all
        from sync_plan import unreadable_16, unreadable_22
        from table_layout import read_22
        doc, t = table22(MEDIC / "plan_v2.hwpx")
        lay = read_22(t)
        set_cell_text(t.cell(lay.data_rows[2], lay.process_cols["원료대기실"]), "약 2")
        prj = Project.load(self.dir / "project.json")
        found = check_22(doc, prj)
        self.assertEqual([(f.kind, f.doc) for f in found], [("구조", "읽지 못함")])
        self.assertIn("숫자로 읽지 못한 행", found[0].expected)
        self.assertEqual(check_tool(found[0]), "none")                   # 찾기 창에서 고를 수 있는 묶음이 아니다
        before = [c.text for c in t.cells()]
        changes, notes = sync_all(doc, prj, parts={"tables", "t16"}, deletable_16=set())
        self.assertEqual((changes, [c.text for c in t.cells()]), ([], before))
        self.assertTrue(any("2.2·4.x 표와 본문 문장을 반영하지 않았습니다" in n for n in notes), notes)
        self.assertTrue(any(n.startswith("[확인 필요] 1.6 SW·HW 보유현황:") for n in notes), notes)
        self.assertIn("반영할 수 없습니다", unreadable_22(doc))
        self.assertIn("1.6 표는 반영할 수 없습니다", unreadable_16(doc))

    def test_sync_writes_single_style_tables(self):
        # 5단계: 한 칸 + 괄호 표기 양식(충남 소기업형)을 반영한다. 수량 하나 변경, 설비 하나 추가 -> 반영 직후 대조 0건.
        # 1.6 은 "보유여부" 대신 "도입여부" 열, 4.3 은 구분 한 칸, 4.4 는 "N/W 공사 | 해당 없음" 행을 그대로 두고,
        # 4.1(구분·금액·비고 표)은 반영하지 않고 알린다. 한글 PDF 확인은 docs/form_generalization.md 13장
        from checker import check_16, check_22, check_43, check_44
        from equipment import Equipment, Project
        from form_config import find_table, open_doc
        from sync import sync_all
        from sync_plan import unreadable_16, unreadable_22
        from table_layout import read_16
        (self.dir / "form.json").write_text(json.dumps({"base": "충남소기업형_2026"}), encoding="utf-8")
        doc = open_doc(MEDIC / "plan_v2.hwpx", self.dir)
        self.assertEqual((unreadable_22(doc), unreadable_16(doc), read_16(find_table(doc, "t16"))), ("", "", []))
        prj = Project.load(self.dir / "project.json")
        next(e for e in prj.equipment if e.name == "태블릿PC").qty_new["원료 대기실"] = 2
        prj.equipment.append(Equipment(id="label_printer", name="라벨 프린터", group="식별시스템(RFID, 바코드)",
                                       spec="L-100 / 감열식", unit_price=200_000, qty_new={"보관실": 1}))
        changes, notes = sync_all(doc, prj, parts={"tables", "t16"}, deletable_16=set())
        for check in (check_16, check_22, check_43, check_44):
            with self.subTest(check.__name__):
                self.assertEqual(check(doc, prj), [])
        t22 = find_table(doc, "t22")
        rows = {"".join(c.text.split()): c.row for c in t22.cells() if c.col == 0}
        self.assertEqual(t22.cell(rows["태블릿PC"], 2).text.strip(), "2")          # 원료 대기실(한 칸)
        self.assertEqual(t22.cell(rows["계"], 7).text.strip(), "11")             # 신규 도입 합계
        self.assertEqual(t22.cell(rows["계"], 6).text.strip(), "(2)")            # 사무실: 기존 PC·모바일
        t43 = find_table(doc, "t43")
        self.assertIn("3,380천원", "".join(c.text for c in t43.cells()))
        self.assertIn("N/W공사", "".join("".join(c.text.split()) for c in find_table(doc, "t44").cells()))
        self.assertTrue(any(n.startswith("[확인 필요] 4.1 총괄(사업비): 이 양식의 표 구성이 달라") for n in notes), notes)
        t16 = find_table(doc, "t16")
        printer = next(c.row for c in t16.cells() if c.col == 1 and "".join(c.text.split()) == "바코드프린터")
        self.assertEqual(t16.cell(printer, 8).text.strip(), "0.70")            # 값이 같으면 문서 표기("0.70")를 둔다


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
        # 2026-11-24: 표의 설비명 표기 차이 3건이 더 나온다(2.2 "관제 모니터", 도구가 쓰지 않는 표 두 곳의 "태블릿PC")
        self.assertIn("[불일치] 2.2 도입예정 장비 세부내역 | 관제모니터 | 명칭: 문서='관제 모니터'", text)
        self.assertEqual(sum(f.startswith("[명칭]") and "태블릿PC" in f for f in found), 2)
        self.assertEqual(len(found), 12, text)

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

    def test_sync_writes_three_level_header_in_won(self):
        # 5단계: 경기도형 반영. 3단 공정 머리글, H/W 구입비(7.1) 원 단위와 소계의 "원" 글자, 별칭·묶은 행.
        # 수량 하나 변경, 설비 하나 추가 -> 반영 직후 대조 0건
        from checker import check_16, check_22, check_43, check_44
        from equipment import Equipment, Project
        from form_config import find_table, open_doc
        from sync import sync_all
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "form.json").write_text(json.dumps(
                {"base": "경기도형_2026",
                 "aliases": {"온·습도 데이터 수집장치": "data_collector", "온·습도 데이터 수집 장치": "data_collector"},
                 "grouped_rows": {"RFID(무선 바코드 스캐너/ 바코드 프린터)": ["scanner", "printer"]}}, ensure_ascii=False),
                encoding="utf-8")
            doc = open_doc(GDR / "plan_v5.hwpx", d)
        prj = Project.load(GDR / "project_fixture.json")
        next(e for e in prj.equipment if e.name == "관제모니터").qty_new = {"사무실": 2}
        prj.equipment.append(Equipment(id="pda", name="산업용 PDA", group="키오스크", spec="PDA X-1 / 안드로이드",
                                       unit_price=500_000, qty_new={"성형동(2동)": 1}))
        changes, notes = sync_all(doc, prj, parts={"tables", "t16"}, deletable_16=set())
        for check in (check_16, check_22, check_43, check_44):
            with self.subTest(check.__name__):
                self.assertEqual(check(doc, prj), [])
        text43 = "".join(c.text for c in find_table(doc, "t43").cells())
        self.assertIn("1,780,000원", text43)
        self.assertIn("13,440,000원", text43)
        t22 = find_table(doc, "t22")
        rows = {"".join(c.text.split()): c.row for c in t22.cells() if c.col == 0}
        self.assertEqual(t22.cell(rows["산업용PDA"], 5).text.strip(), "1")       # 성형동(2동)
        self.assertEqual(t22.cell(rows["계"], 10).text.strip(), "31")          # 신규 도입 합계 29 + 관제 1 + PDA 1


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
            self.assertEqual(load_form(None)["t16_existing_rows"], False)      # 기본값: 기대하지 않는다(2026-11-24 결정)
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
            # 2.2 한 칸 + 괄호 표기도 5단계부터 반영하므로 "반영하지 않음"을 알리지 않는다(화면 확인에서 발견, 2026-11-23)
            self.assertNotIn("반영하지 않", s["text"])
            self.assertTrue(next(t for t in probe(MEDIC / "plan_v2.hwpx", d)["forms"]["충남소기업형_2026"]["tables"]
                                 if t["key"] == "t22")["writable"])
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
