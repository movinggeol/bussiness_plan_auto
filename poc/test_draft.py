"""공고 양식에서 설비 항목 초안 만들기 테스트(draft.py, 표 열 조작, 양식에서 드러난 버그의 회귀 테스트).

실행: python -m unittest test_draft   (poc 폴더에서)
samples/templates/forms 아래의 공고 양식 사본(2026-11-27 부터 forms/2026/제조AI특화_2026/form.hwpx)과 samples/pulip 고정본이 있을 때만
실행된다. 양식 사본 폴더가 있는데 쓰는 양식을 찾지 못하면 TestFormCopies 가 실패한다(경로가 바뀌어도 조용히 건너뛰지 않게).
"""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from equipment import Project
from hwpx_doc import HwpxDoc, NS, col_widths, delete_cols, duplicate_cols, norm

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
FORMS = SAMPLES / "templates" / "forms"
PULIP = SAMPLES / "pulip"


def form_copy(name: str, root: Path = FORMS) -> Path:
    """공고 양식 사본 경로(없으면 없는 경로). 폴더 이름 앞에 번호가 붙어도(2026-11-25 "26 충남소기업형_2026"처럼 정리), 연도 폴더 아래에
    있어도(2026-11-27 forms/2026/ 으로 옮김) 찾는다. 회귀(2026-11-30 전 영역 기능 시험): 바로 아래 폴더만 찾아, 옮긴 뒤 양식 초안
    테스트 등 28개가 실패 없이 건너뛰어졌다. test_exchange, test_table_layout, test_form_setup, test_form_config 도 이 함수로 찾는다."""
    hits = sorted(p for p in root.rglob("form.hwpx") if p.parent.name.endswith(name))
    return hits[0] if hits else root / name / "form.hwpx"


FORM = form_copy("제조AI특화_2026")
HAVE = FORM.exists() and (PULIP / "plan_v5.hwpx").exists() and (PULIP / "project_fixture.json").exists()


def grid_errors(t) -> list[str]:
    """표 칸이 겹치거나 비거나 표 밖으로 나가면 그 위치를, 셀 너비가 열 너비 합과 다르면 그 셀을 돌려준다(한글이 열지 못하는 표)."""
    out, seen = [], set()
    for c in t.cells():
        for r in range(c.row, c.row + c.rowspan):
            for k in range(c.col, c.col + c.colspan):
                if r >= t.rows or k >= t.cols:
                    out.append(f"표 밖 {r},{k}")
                elif (r, k) in seen:
                    out.append(f"겹침 {r},{k}")
                seen.add((r, k))
    out += [f"빈 칸 {r},{k}" for r in range(t.rows) for k in range(t.cols) if (r, k) not in seen]
    w = col_widths(t)
    for c in t.cells():
        if int(c.tc.find("hp:cellSz", NS).get("width")) != sum(w[c.col:c.col + c.colspan]):
            out.append(f"너비 {c.row},{c.col}")
    return out


def table22(doc):
    return doc.table_after("도입예정 장비 세부내역")


def process_names(t) -> list[str]:
    return [c.text.strip() for c in sorted((c for c in t.cells() if c.row == 1 and c.colspan == 2), key=lambda c: c.col)]


class TestFormCopies(unittest.TestCase):
    """공고 양식 사본 찾기(form_copy). 회귀(2026-11-30 전 영역 기능 시험): 양식 사본을 forms/2026/ 으로 옮긴 뒤 테스트가 옛 경로를 보고
    11-27 부터 28개가 건너뛰어졌다. 결과는 "OK (skipped=30)"로만 보여 알아차리지 못했다."""

    def test_finds_numbered_and_year_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ("2026/26 충남소기업형_2026", "2026/26-1 충남소기업형(2차)_2026", "2026/제조AI특화_2026", "경기도형_2026"):
                (root / d).mkdir(parents=True)
                (root / d / "form.hwpx").write_bytes(b"x")
            self.assertEqual(form_copy("충남소기업형_2026", root), root / "2026" / "26 충남소기업형_2026" / "form.hwpx")
            self.assertEqual(form_copy("제조AI특화_2026", root), root / "2026" / "제조AI특화_2026" / "form.hwpx")
            self.assertEqual(form_copy("경기도형_2026", root), root / "경기도형_2026" / "form.hwpx")    # 옛 자리도 찾는다
            self.assertFalse(form_copy("없는양식_2026", root).exists())

    @unittest.skipUnless(FORMS.exists(), "samples/templates/forms 가 없는 PC 에서는 건너뛴다")
    def test_samples_have_the_forms_tests_use(self):
        """양식 사본 폴더가 있는데 테스트가 쓰는 양식을 찾지 못하면 실패한다(그 양식을 쓰는 테스트가 조용히 건너뛰지 않게)."""
        for name in ("제조AI특화_2026", "충남소기업형_2026", "경기도형_2026"):
            self.assertTrue(form_copy(name).exists(), f"{name} 공고 양식 사본을 {FORMS} 아래에서 찾지 못했습니다")


@unittest.skipUnless(HAVE, "공고 양식 사본이나 samples/pulip 고정본이 없으면 건너뛴다")
class TestColumns(unittest.TestCase):
    def setUp(self):
        self.t = table22(HwpxDoc(str(FORM)))

    def test_delete_pair_keeps_grid(self):
        width = sum(col_widths(self.t))
        delete_cols(self.t, 4, 2)                              # '와인딩' 신규·기존
        self.assertEqual((self.t.cols, grid_errors(self.t)), (17, []))
        self.assertEqual(process_names(self.t), ["입고", "조립", "에이징", "검사", "포장", "출하", "합계"])
        self.assertEqual(next(c.colspan for c in self.t.cells() if c.row == 0 and norm(c.text) == "설치수량"), 14)
        self.assertEqual(sum(col_widths(self.t)), width - 2 * 1719)

    def test_duplicate_pair_keeps_grid(self):
        duplicate_cols(self.t, 14, 2)                          # '출하' 쌍 복제
        self.assertEqual((self.t.cols, grid_errors(self.t)), (21, []))
        self.assertEqual(process_names(self.t)[-3:], ["출하", "출하", "합계"])

    def test_partial_merge_is_refused(self):
        with self.assertRaises(ValueError):
            delete_cols(self.t, 3, 2)                          # 공정 칸(2칸 병합)을 반만 지우면 표가 깨진다
        with self.assertRaises(ValueError):
            duplicate_cols(self.t, 5, 2)


@unittest.skipUnless(HAVE, "공고 양식 사본이나 samples/pulip 고정본이 없으면 건너뛴다")
class TestDraft(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        shutil.copy2(PULIP / "project_fixture.json", self.dir / "project.json")
        Image.new("RGB", (825, 535), "white").save(self.dir / "drawing.png")
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": [
            {"eq": "data_collector", "kind": "new", "x": 300, "y": 300}]}), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def prj(self, processes=None):
        prj = Project.load(self.dir / "project.json")
        if processes is not None:
            prj.processes = processes
        return prj

    def test_blank_form_is_detected(self):
        from draft import is_blank_form
        self.assertTrue(is_blank_form(HwpxDoc(str(FORM))))
        self.assertFalse(is_blank_form(HwpxDoc(str(PULIP / "plan_v5.hwpx"))))

    def test_processes_follow_master_and_keep_width(self):
        from draft import set_processes_22
        for procs in (["입고", "침지", "포장"], ["입고", "세척", "침지", "여과", "포장", "사무실", "출하"],
                      ["가", "나", "다", "라", "마", "바", "사", "아", "자", "차"]):
            doc = HwpxDoc(str(FORM))
            width = sum(col_widths(table22(doc)))
            changes, notes = [], []
            set_processes_22(doc, self.prj(procs), changes, notes)
            t = table22(doc)
            self.assertEqual(process_names(t), procs + ["합계"])
            self.assertEqual((grid_errors(t), notes), ([], []))
            self.assertEqual(sum(col_widths(t)), width)        # 설치 수량 열 전체 너비를 지킨다
            self.assertEqual(changes[0].field, "공정 열")

    def test_22_columns_follow_locations(self):
        """설치 위치를 정하면 2.2 설치 수량 열은 설치 위치다(2026-11-25 사용자 결정). 공정 목록은 바뀌지 않고, 반영 직후 점검은 0건."""
        from checker import check_22
        from master_edit import set_locations
        from sync_run import run_sync
        procs = self.prj().processes
        locs = [p + "실" for p in procs]
        set_locations(self.dir, locs, {p: p + "실" for p in procs})
        prj = self.prj()
        self.assertEqual((prj.processes, prj.columns), (procs, locs))
        r = run_sync(self.dir, FORM, self.dir / "out" / "loc.hwpx", state_key="p1")
        doc = HwpxDoc(str(r["files"]["hwpx"]))
        t = table22(doc)
        self.assertEqual(process_names(t), locs + ["합계"])
        self.assertEqual([str(f) for f in check_22(doc, prj)], [])

    def test_no_processes_is_reported(self):
        from draft import set_processes_22
        notes = []
        set_processes_22(HwpxDoc(str(FORM)), self.prj([]), [], notes)
        self.assertIn("공정이 없어", notes[0])

    def test_sync_44_unmerges_group_cell(self):
        # 회귀: 양식 4.4 의 'N/W 공사' 칸(3행 병합)을 그대로 복제해 '해당없음' 칸이 합계 행과 겹쳤다(한글이 열지 못함)
        from sync import sync_44
        doc = HwpxDoc(str(FORM))
        sync_44(doc, self.prj(), [])
        t = doc.table_after("N/W 구축비")
        self.assertEqual((t.rows, grid_errors(t)), (3, []))
        self.assertEqual(t.cell(1, 0).text, "해당없음")

    def test_sync_44_merges_same_group_rows(self):
        from sync import sync_44
        prj = self.prj()
        for name in ("공유기", "스위치"):
            e = copy.deepcopy(prj.find("관제모니터"))
            e.name, e.cost_type, e.group = name, "NW", "N/W 공사"
            prj.equipment.append(e)
        doc = HwpxDoc(str(FORM))
        sync_44(doc, prj, [])
        t = doc.table_after("N/W 구축비")
        self.assertEqual(grid_errors(t), [])
        self.assertEqual((t.cell(1, 0).rowspan, t.cell(2, 0).text, t.cell(1, 1).text, t.cell(2, 1).text),
                         (2, "N/W 공사", "공유기", "스위치"))

    def test_legend_position_stays_in_section(self):
        # 회귀: 2.3 절에 그림이 하나뿐인 양식에서 2.4 SW 구성도 그림을 범례 자리로 잡아 덮어썼다
        from legend import find_legend_picture
        self.assertIsNone(find_legend_picture(HwpxDoc(str(FORM))))
        self.assertEqual(find_legend_picture(HwpxDoc(str(PULIP / "plan_v5.hwpx")))[3], "원본 이름")

    def test_first_fill_of_41_does_not_touch_discount(self):
        from sync import sync_41
        doc = HwpxDoc(str(FORM))
        prj = self.prj()
        changes, notes = [], []
        sync_41(doc, prj, changes, notes)
        t = doc.table_after("4.1 총괄")
        row = next(c.row for c in t.cells() if c.col == 0 and norm(c.text).startswith("H/W구입비"))
        want = f"{prj.hw_total // 1000:,}"
        self.assertEqual((t.cell(row, 3).text, t.cell(row, 4).text), (want, want))
        self.assertFalse([n for n in notes if "할인" in n or "절반을 넘습니다" in n or "총사업비가" in n and "바뀌었" in n])
        self.assertTrue(any("확인하지 못했습니다" in n for n in notes))

    def test_plain_char_pr_drops_italic_and_color(self):
        doc = HwpxDoc(str(FORM))
        props = doc.header.find(".//hh:charProperties", NS)
        n0 = len(props.findall("hh:charPr", NS))
        new = doc.plain_char_pr("222")                       # 4.1 빈 칸: 회색 기울임
        self.assertEqual(doc.plain_char_pr("222"), new)      # 두 번째는 같은 id
        self.assertEqual(doc.plain_char_pr("49"), "49")      # 이미 본문 글자
        el = next(c for c in props.findall("hh:charPr", NS) if c.get("id") == new)
        self.assertEqual((el.find("hh:italic", NS), el.get("textColor")), (None, "#000000"))
        self.assertEqual(props.get("itemCnt"), str(len(props.findall("hh:charPr", NS))))
        self.assertLessEqual(len(props.findall("hh:charPr", NS)), n0 + 1)
        out = self.dir / "plain.hwpx"
        doc.save(str(out))
        again = HwpxDoc(str(out)).header.find(".//hh:charProperties", NS)
        self.assertEqual(again.get("itemCnt"), props.get("itemCnt"))

    def test_plan_offers_draft_only_for_blank_form(self):
        from sync_plan import plan
        r = plan(self.dir, FORM, "p1")
        items = r["items"]
        # 작성 전 양식은 문서와 대조하지 않는다. 기준정보만으로 알 수 있는 것만 알린다(2026-12-04, test_blank_form_precheck_reports_master_gaps)
        self.assertEqual([f for f in r["findings"] if not f.startswith("[기준정보] ")], [])
        self.assertEqual((items[0]["key"], items[0]["check"]), ("draft", True))
        # 회귀(2026-11-25): 양식 2.3 에는 범례 자리가 없어 범례를 고를 수 없었고, 양식의 예시 그림도 "처음 바꾸는 그림"이라
        # 미리 고르지 않아 그림이 반영되지 않았다. 반영 계획이 표준 초안 양식처럼 그림 자리를 먼저 정한다(draft.prepare_form)
        by = {it["key"]: it for it in items}
        self.assertEqual((by["legend"]["available"], by["legend"]["check"], by["legend"]["picture"]["how"]), (True, True, "표시"))
        self.assertTrue(by["layout:d1"]["check"])
        self.assertFalse(HwpxDoc(str(FORM)).find_picture("bpa:legend"))        # 계획은 양식 파일을 바꾸지 않는다
        self.assertNotIn("draft", [it["key"] for it in plan(self.dir, PULIP / "plan_v5.hwpx", "p1")["items"]])

    def test_blank_form_precheck_reports_master_gaps(self):
        """회귀(2026-12-04 풀잎라인 테스트1·초안생성 테스트 반영 점검): 작성 전 양식은 반영 전 점검을 통째로 건너뛰어, 설치 위치를 정하지
        않은 수량(2.2 의 위치 칸 합 5 와 합계 6 이 다름)과 4.3 규격에 쓸 값이 빈 설비(침지기 빈칸, 관제 모니터·태블릿 PC 제조사 없음)가
        반영 전에도 결과에도 알려지지 않았다. 값은 바꾸지 않고 알린다. 알릴 것이 없으면 전처럼 '작성 전 양식' 안내만 보인다."""
        from equipment import Equipment
        from form_config import find_table, open_doc
        from sync_plan import plan
        from sync_run import run_sync
        prj = self.prj()
        prj.find("관제모니터").qty_new = {"-": 1}                           # 설비 표의 '미정'
        prj.equipment.append(Equipment("dip", "침지기", unit_price=10000, qty_new={"침지": 1}))        # 규격·모델명·제조사 없음
        prj.equipment.append(Equipment("old", "기존 저울", qty_existing={"포장": 1}))                  # 기존 설비는 4.3 에 넣지 않는다
        prj.save(self.dir / "project.json")
        gap = "공정을 정하지 않은 수량이 있어 2.2 설치 수량의 공정별 칸 합과 합계가 다릅니다: 관제모니터 신규 1대"
        spec = ("4.3 규격(모델명·제조사 포함 必)에 쓸 값이 비어 있습니다: 관제모니터(모델명·제조사), 태블릿 PC(모델명·제조사), "
                "데이터 수집장치(모델명), 침지기(규격·모델명·제조사)")
        r = plan(self.dir, FORM, "p1")
        self.assertEqual((r["findings"], r["findings_note"]), ([f"[기준정보] {gap}", f"[기준정보] {spec}"], ""))
        out = run_sync(self.dir, FORM, self.dir / "out" / "gap.hwpx", state_key="p1")
        self.assertIn(f"[확인 필요] 기준정보: {gap}", out["notes"])
        self.assertIn(f"[확인 필요] 기준정보: {spec}", out["notes"])
        doc = open_doc(out["files"]["hwpx"], self.dir)
        t = find_table(doc, "t22")                                  # 알리는 내용이 문서와 같은지: 위치 칸 합과 합계 칸이 1 다르다
        total = next(c.row for c in t.cells() if c.col == 0 and norm(c.text) == "계")
        tot = next(c.col for c in t.cells() if c.row == 1 and c.text.strip() == "합계")
        num = lambda k: int(t.cell(total, k).text.strip() or 0)     # noqa: E731
        self.assertEqual(num(tot) - sum(num(k) for k in range(2, tot, 2)), 1)
        t43 = find_table(doc, "t43")
        row = next(c.row for c in t43.cells() if c.text.strip() == "침지기")
        self.assertEqual(t43.cell(row, 3).text.strip(), "")          # 규격 칸은 채우지 않는다(기준정보가 기준이다)
        # 알릴 것이 없는 기준정보: 전과 같은 안내
        for e in prj.equipment:
            if e.new_total:
                e.qty_new, e.model, e.maker, e.spec = {"침지": e.new_total}, e.model or "M-1", e.maker or "제조사", e.spec or "규격"
        prj.save(self.dir / "project.json")
        r = plan(self.dir, FORM, "p1")
        self.assertEqual(r["findings"], [])
        self.assertIn("작성 전 양식", r["findings_note"])

    def test_draft_keeps_table_settings(self):
        """회귀(2026-12-04 사용자 지적, 2027 양식 초안): 초안에서 도구가 다시 만든 표(1.6, 2.2, 4.3)를 셀 단위로 나뉘는 표로 바꾸고
        머리글 줄을 반복하게 해, 통째로 다음 쪽으로 넘어가던 2.2 표가 넘치는 부분만 다음 쪽으로 나뉘었다. 양식의 표 속성은 그대로 둔다
        (사용자 결정: 기존 양식의 표 설정은 바꾸지 않고 항목만 추가한다. 2026-11-30 에 나뉘는 표로 바꾸던 것을 되돌림)."""
        from form_config import find_table, open_doc
        from sync_run import run_sync
        from test_sync import table_settings
        r = run_sync(self.dir, FORM, self.dir / "out" / "split.hwpx", state_key="p1")
        doc, src = open_doc(r["files"]["hwpx"], self.dir), open_doc(FORM, self.dir)
        self.assertEqual([c for c in r["changes"] if "표 속성" in c], [])
        for key in ("t16", "t22", "t43"):
            self.assertEqual(table_settings(find_table(doc, key)), table_settings(find_table(src, key)), key)

    def test_draft_from_form(self):
        from sync_run import run_sync
        prj = self.prj()
        e = prj.find("콩 자동 투입기")
        e.qty_new, e.qty_existing = {}, {"침지": 1}                # 기존 수량만 있는 설비
        from equipment import Equipment
        prj.equipment.append(Equipment("scan", "바코드 스캐너", unit_price=130000, qty_new={"포장": 1}))   # 양식 예시 행과 같은 이름
        prj.save(self.dir / "project.json")
        r = run_sync(self.dir, FORM, self.dir / "out" / "draft.hwpx", state_key="p1")
        self.assertEqual(r["applied"][0], "draft")
        doc = HwpxDoc(str(r["files"]["hwpx"]))
        t = table22(doc)
        self.assertEqual(process_names(t), prj.processes + ["합계"])
        # 양식의 예시 행("바코드스캐너")은 기준으로 삼지 않는다: 행 순서와 설비명 표기는 기준정보를 따른다(2026-11-23 상진 초안에서
        # 예시 행과 이름이 같은 설비가 맨 앞에 오고 붙여 쓴 표기가 남았다)
        self.assertEqual([c.text.strip() for c in sorted(t.cells(), key=lambda c: c.row) if c.col == 0 and c.row >= 3][:-1],
                         [x.name for x in prj.hw_items])
        self.assertEqual(grid_errors(t), [])
        total = next(c.row for c in t.cells() if c.col == 0 and norm(c.text) == "계")
        self.assertEqual(t.cell(total, t.cols - 1).text, f"{prj.hw_total / 10000:,.0f}")   # 계산식 없는 '계' 칸을 채운다
        italic = {c.get("id") for c in doc.header.iter("{%s}charPr" % NS["hh"]) if c.find("hh:italic", NS) is not None}
        used = {run.get("charPrIDRef") for c in t.cells() if c.row >= 3 for run in c.tc.iter("{%s}run" % NS["hp"])}
        self.assertFalse(used & italic)                         # 양식 예시 행의 기울임 글자를 본문 글자로
        t16 = doc.table_after("SW, HW 보유현황")
        names = [t16.cell(r, 1).text.strip() for r in range(t16.rows)]
        k = names.index("콩 자동 투입기")
        self.assertEqual((t16.cell(k, 3).text, t16.cell(k, 8).text, names[k + 1]), ("O", "√", "기타"))
        t43 = doc.table_after("H/W 구입비(B)")
        self.assertEqual(t43.cell(t43.rows - 1, t43.cols - 1).text, f"{prj.hw_total // 1000:,}천원")
        # 초안의 그림 틀은 양식의 예시 그림 크기를 따르지 않고 본문 너비로 키운다(2026-11-24 사용자 결정, HwpxDoc.grow_picture)
        pic = doc.find_picture("bpa:layout")[0]
        page = next(p for root in doc.sections.values() for p in root.iter("{%s}pagePr" % NS["hp"]))
        m = page.find("hp:margin", NS)
        text_w = int(page.get("width")) - int(m.get("left")) - int(m.get("right")) - int(m.get("gutter") or 0)
        text_h = int(page.get("height")) - sum(int(m.get(k)) for k in ("top", "bottom", "header", "footer"))
        w, h = (int(pic.find("hp:sz", NS).get(k)) for k in ("width", "height"))
        self.assertTrue(w == text_w or h == int(text_h * 0.75), (w, h, text_w, text_h))
        self.assertAlmostEqual(h / w, int(pic.find("hp:imgDim", NS).get("dimheight")) / int(pic.find("hp:imgDim", NS).get("dimwidth")), 2)
        # 그린 그대로 넣되 화소 크기에는 상한이 있다: 도면 원본이 크면 그림이 13,000화소를 넘어 다시 반영할 때 열지 못했다(광스틸)
        from layout import GROW_MAX, shrink_for_page
        big = shrink_for_page(Image.new("RGBA", (6000, 9000), "white"))
        self.assertEqual((big.mode, big.width <= GROW_MAX[0], big.height <= GROW_MAX[1]), ("RGB", True, True))
        self.assertAlmostEqual(big.height / big.width, 1.5, 2)
        self.assertEqual(shrink_for_page(Image.new("RGB", (800, 600), "white")).size, (800, 600))
        notes = "\n".join(r["notes"])
        self.assertNotIn("삭제된 설비", notes)                  # 양식 예시 설비를 지운 설비로 알리지 않는다
        # 범례 자리가 없는 공고 양식도 설치 위치도 바로 뒤에 범례를 넣는다(2026-11-25, 전에는 알리기만 했다)
        self.assertNotIn("범례 그림 자리가 없어", notes)
        self.assertIn("legend", r["applied"])
        sec = doc.pictures_in_section("주요 장비 설치 위치도")
        self.assertEqual([x[3].split("\n", 1)[0] for x in sec][:2], ["bpa:layout", "bpa:legend"])
        self.assertIn("반영한 항목: 양식 초안", r["lines"][1])

    def test_standard_form_has_tagged_slots_and_draft_fills_legend(self):
        """표준 초안 양식(2026-11-23 결정): 공고 양식 2.3 뒤에 범례 자리를 넣고 2.3·2.1 그림에 표시를 붙인다.
        이 양식으로 초안을 만들면 범례가 그 자리에 그려지고, 처음 바꾸는 그림 확인 없이 모두 미리 골라진다."""
        from diagrams import HW_TAG
        from draft import make_standard_form
        from layout import LAYOUT_TAG
        from legend import LEGEND_TAG
        from sync_plan import plan
        from sync_run import run_sync
        std = self.dir / "standard.hwpx"
        done = make_standard_form(FORM, std)
        self.assertEqual(len(done), 5)                                        # 2.3, 범례 자리, 2.7.1, 2.8, 2.1
        doc = HwpxDoc(str(std))
        lay, legend, hw = (doc.find_picture(t) for t in (LAYOUT_TAG, LEGEND_TAG, HW_TAG))
        self.assertTrue(lay and legend and hw)
        self.assertIn(legend[2], doc.data)                                    # 새 그림 파일과 목록 항목
        self.assertIn(legend[1], {it.get("id") for it in doc.manifest.iter("{%s}item" % NS["opf"])})
        sec = doc.pictures_in_section("주요 장비 설치 위치도")
        self.assertEqual([x[2] for x in sec][:2], [lay[2], legend[2]])          # 설치 위치도 바로 뒤
        self.assertEqual(make_standard_form(std, self.dir / "again.hwpx"), [])  # 이미 표시가 있으면 그대로
        items = {it["key"]: it for it in plan(self.dir, std, "p1")["items"]}
        self.assertTrue(items["legend"]["check"] and items["layout:d1"]["check"])
        r = run_sync(self.dir, std, self.dir / "out" / "std.hwpx", state_key="p1")
        self.assertIn("legend", r["applied"])
        self.assertFalse(any("범례 그림 자리가 없어" in n for n in r["notes"]))
        # 범례는 본문 너비의 0.47(사용자가 보여 준 제출본의 비율)로, 높이는 설비 줄 수에 맞춘다. 전에는 본문 너비로 키우고
        # 자리 그림(가로:세로 2:1)의 크기로 그려, 설비가 적어도 범례가 쪽의 절반 가까이를 차지했다(2026-11-26 사용자 요청)
        from legend import LEGEND_WIDTH_RATIO, natural_size
        out = HwpxDoc(str(r["files"]["hwpx"]))
        pic, _, href = out.find_picture(LEGEND_TAG)
        page = next(p for root in out.sections.values() for p in root.iter("{%s}pagePr" % NS["hp"]))
        margin = page.find("hp:margin", NS)
        body_w = int(page.get("width")) - sum(int(margin.get(k) or 0) for k in ("left", "right", "gutter"))
        sz = pic.find("hp:sz", NS)
        w, h = int(sz.get("width")), int(sz.get("height"))
        self.assertAlmostEqual(w / body_w, LEGEND_WIDTH_RATIO, delta=0.01)
        px = natural_size(Project.load(self.dir / "project.json"))
        self.assertAlmostEqual(h / w, px[1] / px[0], delta=0.01)
        import io
        with Image.open(io.BytesIO(out.data[href])) as im:
            self.assertEqual(im.size, px)

    def test_draft_draws_collect_points(self):
        """데이터 집계 포인트(2.7.1)를 양식 초안에 그린다(docs/collect_point_plan.md 방안 A). 2026-11-25 사용자 요청으로 작성된
        사업계획서에도 반영 항목으로 나온다(전에는 양식 초안에서만, 2026-11-23 결정)."""
        from diagrams import COLLECT_TAG, collect_points, render_collect
        from draft import make_standard_form
        from sync_plan import plan
        from sync_run import run_sync
        shutil.copy2(PULIP / "collection_fixture.json", self.dir / "collection.json")
        col = __import__("collection").load_collection(self.dir)
        lay = json.loads((self.dir / "layout.json").read_text(encoding="utf-8"))
        placed, unplaced = collect_points(self.prj(), col, lay)
        self.assertEqual(([g["id"] for g, _, _ in placed], [g["id"] for g in unplaced]), (["g1", "g2", "g3"], ["g4"]))
        im = render_collect(self.prj(), col, lay, self.dir)
        self.assertGreater(im.height, 535 * 3)                                # 설치 위치도 위에 상위 시스템 띠
        std = self.dir / "standard.hwpx"
        make_standard_form(FORM, std)
        items = {it["key"]: it for it in plan(self.dir, std, "p1")["items"]}
        self.assertTrue(items["collect"]["check"])
        r = run_sync(self.dir, std, self.dir / "out" / "c.hwpx", state_key="p1")
        self.assertIn("collect", r["applied"])
        self.assertTrue(any("도면에 놓지 않은 그룹" in n and "태블릿 PC" in n for n in r["notes"]))    # 태블릿 PC 를 놓지 않은 그룹
        self.assertIsNotNone(HwpxDoc(str(r["files"]["hwpx"])).find_picture(COLLECT_TAG))
        written = {it["key"] for it in plan(self.dir, PULIP / "plan_v5.hwpx", "p1")["items"]}
        self.assertIn("collect", written)                                     # 작성된 사업계획서에도 나온다(2026-11-25)

    def test_draft_draws_standard_link(self):
        """2.8 표준연계 그림은 OPC-UA 표준연계 그룹이 있을 때 그린다(2026-11-24 양식 초안, 2026-11-25 사용자 요청으로 작성된
        사업계획서에도 반영 항목으로 나온다. 데이터 집계 포인트와 같은 기준)."""
        from diagrams import STANDARD_TAG
        from draft import make_standard_form
        from sync_plan import plan
        from sync_run import run_sync
        shutil.copy2(PULIP / "collection_fixture.json", self.dir / "collection.json")
        col = json.loads((self.dir / "collection.json").read_text(encoding="utf-8"))
        std = self.dir / "standard.hwpx"
        done = make_standard_form(FORM, std)
        self.assertTrue(any(STANDARD_TAG in d for d in done))                   # 표준 초안 양식이 표시를 붙인다
        keys = [it["key"] for it in plan(self.dir, std, "p1")["items"]]
        self.assertEqual("standard" in keys, any(g.get("standard") == "OPC-UA" for g in col["groups"]))
        for g in col["groups"]:                                               # 한 그룹을 표준연계 대상으로 둔다
            g["standard"] = "OPC-UA" if g["id"] == "g1" else ""
        (self.dir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
        items = {it["key"]: it for it in plan(self.dir, std, "p1")["items"]}
        self.assertTrue(items["standard"]["check"])
        r = run_sync(self.dir, std, self.dir / "out" / "s.hwpx", state_key="p1")
        self.assertIn("standard", r["applied"])
        self.assertTrue(any(n.startswith("표준연계 그림을 그렸습니다") for n in r["notes"]))
        out = HwpxDoc(str(r["files"]["hwpx"]))
        hit = out.find_picture(STANDARD_TAG)
        self.assertIsNotNone(hit)
        self.assertNotEqual(out.data[hit[2]], HwpxDoc(str(std)).data[hit[2]])  # 예시 그림이 바뀌었다
        written = {it["key"]: it for it in plan(self.dir, PULIP / "plan_v5.hwpx", "p2")["items"]}
        self.assertEqual((written["standard"]["available"], written["standard"]["check"]), (True, False))   # 작성된 문서: 확인 후
        for g in col["groups"]:
            g["standard"] = ""
        (self.dir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
        self.assertNotIn("standard", [it["key"] for it in plan(self.dir, std, "p1")["items"]])   # 표준연계 그룹이 없으면 항목도 없다

    def test_draft_fills_missing_pictures_from_library(self):
        """양식 초안을 만들 때 그림 없는 설비에 라이브러리에서 이름이 같은 그림을 넣는다(2026-11-24). 켠 경우에만, 초안에서만."""
        import os
        from sync_run import run_sync
        prj = self.prj()
        for e in prj.equipment:
            e.image = ""
        prj.save(self.dir / "project.json")
        name = prj.hw_items[0].name
        lib = self.dir / "lib" / "images"
        (lib / name).mkdir(parents=True)
        Image.new("RGB", (30, 20), "#3060c0").save(lib / name / "1.png")
        old = os.environ.get("BPA_LIBRARY_DIR")
        os.environ["BPA_LIBRARY_DIR"] = str(lib)
        try:
            r = run_sync(self.dir, FORM, self.dir / "out" / "a.hwpx", state_key="p1")
            self.assertFalse(any("라이브러리 그림" in n for n in r["notes"]))        # 켜지 않으면 기준정보를 바꾸지 않는다
            self.assertEqual(self.prj().hw_items[0].image, "")
            r = run_sync(self.dir, PULIP / "plan_v5.hwpx", self.dir / "out" / "w.hwpx", state_key="p2", fill_pictures=True)
            self.assertEqual(self.prj().hw_items[0].image, "")                   # 작성된 사업계획서에는 쓰지 않는다
            r = run_sync(self.dir, FORM, self.dir / "out" / "b.hwpx", state_key="p1", fill_pictures=True)
            self.assertTrue(any(n.startswith("그림이 없는 설비에 라이브러리 그림을 넣었습니다") and name in n for n in r["notes"]))
            self.assertTrue(any("같은 이름의 그림이 없어" in n for n in r["notes"]))
            self.assertTrue((self.dir / self.prj().hw_items[0].image).is_file())
            os.environ["BPA_LIBRARY_DIR"] = str(self.dir / "없는 폴더" / "images")
            r = run_sync(self.dir, FORM, self.dir / "out" / "c.hwpx", state_key="p1", fill_pictures=True)
            self.assertTrue(any("라이브러리 그림을 넣지 못했습니다" in n for n in r["notes"]))   # 연결이 안 되면 멈추지 않고 알린다
        finally:
            if old is None:
                os.environ.pop("BPA_LIBRARY_DIR", None)
            else:
                os.environ["BPA_LIBRARY_DIR"] = old

    def test_collect_picture_uses_pictures_filled_in_same_run(self):
        """회귀(2026-11-27 2027 양식 시험): 그림 자동 채우기가 수집 구성의 자유 글자 장치(Edge PC)에 넣은 그림을 같은 반영의 2.7.1
        그림이 쓰지 않았다(기준정보만 다시 읽었다). 첫 초안에만 그림이 빠지고, 다시 반영하면 그림이 바뀌었다."""
        from unittest import mock
        import sync_run
        shutil.copy2(PULIP / "collection_fixture.json", self.dir / "collection.json")

        def fake_fill(pdir, say):                     # 라이브러리 대신 수집 구성에 그림 하나를 넣는다(fill_pictures 와 같은 저장)
            col = json.loads((Path(pdir) / "collection.json").read_text(encoding="utf-8"))
            col.setdefault("pictures", {})["시험 장치"] = "images/c_test.png"
            (Path(pdir) / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
            return ["그림이 없는 설비에 라이브러리 그림을 넣었습니다(기준정보에 저장): 시험 장치"]

        seen = {}

        def fake_collect(doc, prj, col, *args, **kw):
            seen["collect"] = dict(col.get("pictures") or {})
            return args[4]                            # notes

        def fake_standard(doc, prj, col, color, hit, notes, *args, **kw):
            seen["standard"] = dict(col.get("pictures") or {})
            return notes

        with mock.patch.object(sync_run, "_fill_pictures", fake_fill), \
                mock.patch.object(sync_run, "_apply_collect_picture", fake_collect), \
                mock.patch.object(sync_run, "_apply_standard_picture", fake_standard):
            sync_run.run_sync(self.dir, FORM, self.dir / "out" / "f.hwpx", only=["draft", "collect", "standard"], state_key="p1",
                              fill_pictures=True)
        self.assertEqual(seen["collect"].get("시험 장치"), "images/c_test.png")
        self.assertEqual(seen["standard"].get("시험 장치"), "images/c_test.png")

    def test_draft_key_is_ignored_for_written_plan(self):
        from sync_run import run_sync
        r = run_sync(self.dir, PULIP / "plan_v5.hwpx", self.dir / "out" / "v5.hwpx", only=["draft", "tables"], state_key="p1")
        self.assertEqual(r["applied"], ["tables"])


class TestSingleColumnForms(unittest.TestCase):
    """충남 소기업형·경기도형 공고 양식(공정마다 한 칸, 사업비 총괄 표 구성이 다름)에서 초안 만들기.
    2026-11-23 후암석재·해성메탈 시험: 작성 전 양식으로 알아보지 못했고, 공정 열을 바꾸지 못했고, 값이 한 칸씩 밀렸다."""

    def draft(self, form_name: str, base: str):
        from checker import check_all
        from form_config import open_doc
        from sync_run import run_sync
        form = form_copy(form_name)
        if not form.exists():
            self.skipTest(f"{form_name} 공고 양식 사본이 없습니다")
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            (pdir / "form.json").write_text(json.dumps({"base": base}), encoding="utf-8")
            from equipment import Equipment
            prj = Project("시험", "사업", ["입고", "가공", "조립 (몸통)", "검사", "조립 (핸들)", "포장", "보관", "출고", "사무실"], [
                Equipment("tab", "태블릿 PC", group="IT 시스템", subgroup="키오스크", unit_price=400000, spec="11인치",
                          qty_new={"입고": 1, "가공": 2}),
                Equipment("pc", "PC", qty_existing={"사무실": 1})])
            prj.save(pdir / "project.json")
            from draft import is_blank_form
            self.assertTrue(is_blank_form(open_doc(form, pdir)))
            r = run_sync(pdir, form, pdir / "out" / "draft.hwpx")
            self.assertEqual(r["applied"][0], "draft")
            doc = open_doc(r["files"]["hwpx"], pdir)
            self.assertFalse(is_blank_form(doc))                 # 초안을 만든 뒤에는 작성된 문서다
            from form_config import find_table
            from table_layout import read_22
            t = find_table(doc, "t22")
            lay = read_22(t)
            self.assertTrue(lay.ok, lay.reason)
            self.assertEqual(list(lay.process_cols), [norm(p) for p in prj.processes])   # 공정 7개 -> 9개
            self.assertEqual(grid_errors(t), [])
            row = {c.col: c.text.strip() for c in t.cells() if c.row == lay.data_rows[0]}
            self.assertEqual((row[lay.name_col], row[lay.process_cols["입고"]], row[lay.process_cols["가공"]],
                              row[lay.total_cols["sum"]], row[lay.total_cols["new"]]), ("태블릿 PC", "1", "2", "3", "3"))
            pc = {c.col: c.text.strip() for c in t.cells() if c.row == lay.data_rows[1]}
            self.assertEqual((pc[lay.process_cols["사무실"]], pc[lay.total_cols["sum"]]), ("(1)", "1"))
            self.assertEqual([str(f) for f in check_all(doc, prj) if f.kind != "규칙"], [])
            return doc

    def test_gyeonggi_44_follows_won_unit(self):
        """회귀(2026-12-02 전사 점검): 4.4 반영이 양식 단위 설정(units.t44)을 보지 않고 천원으로 써, 경기도형("원" 단위)에서
        N/W 금액이 1000분의 1(3,600,000원 -> "3,600")이 되었다. 4.3 처럼 양식 단위를 따른다."""
        from equipment import Equipment
        from form_config import find_table, open_doc
        from sync import sync_44
        form = form_copy("경기도형_2026")
        if not form.exists():
            self.skipTest("경기도형_2026 공고 양식 사본이 없습니다")
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            (pdir / "form.json").write_text(json.dumps({"base": "경기도형_2026"}), encoding="utf-8")
            prj = Project("시험", "사업", ["입고"], [Equipment("sw", "스위치", cost_type="NW", group="N/W 공사",
                                                             unit_price=3600000, qty_new={"입고": 1})])
            doc = open_doc(form, pdir)
            changes = []
            sync_44(doc, prj, changes)
            t = find_table(doc, "t44")
            self.assertEqual([t.cell(1, c).text.strip() for c in (1, 3, 5)], ["스위치", "3,600,000", "3,600,000"])
            self.assertEqual(t.cell(2, t.cols - 1).text.strip(), "3,600,000원")
            self.assertTrue(any("소계(원)" in str(c) for c in changes))

    def test_chungnam_form(self):
        self.draft("충남소기업형_2026", "충남소기업형_2026")

    def test_form_setting_is_chosen_when_missing(self):
        """회귀(2026-11-25 '테스트' 고객사): form.json 이 없는 고객사가 충남 소기업형 공고 양식을 올리면 기본 설정(제조AI특화)으로
        4.3 표를 찾지 못하고 작성 전 양식으로도 보지 않아 초안이 되지 않았다. 판별은 form.json 에 넣으라고 안내만 해서 화면에서는
        바꿀 수 없었다. 반영 창을 열면 더 맞는 설정을 정해 적고 알린다. 이미 정해 둔 설정은 바꾸지 않는다."""
        from equipment import Equipment
        from sync_plan import plan
        form = form_copy("충남소기업형_2026")
        if not form.exists():
            self.skipTest("충남소기업형_2026 공고 양식 사본이 없습니다")
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            Project("시험", "사업", ["입고"], [Equipment("tab", "태블릿 PC", unit_price=400000, qty_new={"입고": 1})]
                    ).save(pdir / "project.json")
            r = plan(pdir, form, "p1")
            self.assertEqual(json.loads((pdir / "form.json").read_text(encoding="utf-8")), {"base": "충남소기업형_2026"})
            self.assertTrue(r["form"]["advice"].startswith("문서에 맞춰 양식 설정을 '충남 소기업형 2026'(으)로 정했습니다."))
            items = {it["key"]: it for it in r["items"]}
            self.assertTrue(items["draft"]["check"] and items["tables"]["check"] and items["legend"]["check"])
            (pdir / "form.json").write_text(json.dumps({"base": "경기도형_2026"}), encoding="utf-8")
            plan(pdir, form, "p1")
            own = json.loads((pdir / "form.json").read_text(encoding="utf-8"))
            self.assertEqual(own["base"], "경기도형_2026")                 # 정해 둔 설정(base)은 바꾸지 않는다
            # 그 설정으로 찾지 못하는 필수 항목의 제목은 문서에서 찾아 덧붙인다(form_setup.complete, 2026-11-25): 경기도형 설정의
            # "H/W구성도"·"Data 집계 포인트"·"사업비 내역"은 충남 양식에 없거나 그 절에 표가 없다
            self.assertEqual(own.get("headings"), {"hw": "HW 구성도", "collect": "데이터 집계 포인트", "t41": "4.1 총괄"})

    def test_gyeonggi_form_without_price_columns(self):
        self.draft("경기도형_2026", "경기도형_2026")


if __name__ == "__main__":
    unittest.main()
