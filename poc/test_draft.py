"""공고 양식에서 설비 항목 초안 만들기 테스트(draft.py, 표 열 조작, 양식에서 드러난 버그의 회귀 테스트).

실행: python -m unittest test_draft   (poc 폴더에서)
samples/templates/forms/제조AI특화_2026/form.hwpx(공고 양식 사본)와 samples/pulip 고정본이 있을 때만 실행된다.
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
FORM = SAMPLES / "templates" / "forms" / "제조AI특화_2026" / "form.hwpx"
PULIP = SAMPLES / "pulip"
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
        self.assertFalse([n for n in notes if "할인" in n or "[규칙]" in n or "총사업비가" in n and "바뀌었" in n])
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
        self.assertEqual(r["findings"], [])                   # 작성 전 양식은 점검하지 않고 이유를 보인다
        self.assertIn("작성 전 양식", r["findings_note"])
        self.assertEqual((items[0]["key"], items[0]["check"]), ("draft", True))
        legend = next(it for it in items if it["key"] == "legend")
        self.assertFalse(legend["available"])                 # 양식 2.3 에는 범례 자리가 없다
        self.assertNotIn("draft", [it["key"] for it in plan(self.dir, PULIP / "plan_v5.hwpx", "p1")["items"]])

    def test_draft_from_form(self):
        from sync_run import run_sync
        prj = self.prj()
        e = prj.find("콩 자동 투입기")
        e.qty_new, e.qty_existing = {}, {"침지": 1}                # 기존 수량만 있는 설비
        prj.save(self.dir / "project.json")
        r = run_sync(self.dir, FORM, self.dir / "out" / "draft.hwpx", state_key="p1")
        self.assertEqual(r["applied"][0], "draft")
        doc = HwpxDoc(str(r["files"]["hwpx"]))
        t = table22(doc)
        self.assertEqual(process_names(t), prj.processes + ["합계"])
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
        notes = "\n".join(r["notes"])
        self.assertNotIn("삭제된 설비", notes)                  # 양식 예시 설비를 지운 설비로 알리지 않는다
        self.assertIn("범례 그림 자리가 없어", notes)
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
        self.assertEqual(len(done), 4)                                        # 2.3, 범례 자리, 2.7.1, 2.1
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

    def test_draft_draws_collect_points_only_for_blank_form(self):
        """데이터 집계 포인트(2.7.1)는 양식 초안에서만 그린다(2026-11-23 결정, docs/collect_point_plan.md 방안 A)."""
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
        self.assertNotIn("collect", written)                                  # 작성된 사업계획서에는 없다

    def test_draft_key_is_ignored_for_written_plan(self):
        from sync_run import run_sync
        r = run_sync(self.dir, PULIP / "plan_v5.hwpx", self.dir / "out" / "v5.hwpx", only=["draft", "tables"], state_key="p1")
        self.assertEqual(r["applied"], ["tables"])


if __name__ == "__main__":
    unittest.main()
