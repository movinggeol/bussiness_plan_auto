"""사업계획서 반영 계획 테스트: 반영할 수 있는 항목은 모두 미리 고르고, 고른 항목만 반영하며, 표시 없는 그림은 확인을 거쳐 바꾼다.

실행: python -m unittest test_sync_plan   (poc 폴더에서)
samples/pulip 의 plan_v5.hwpx 와 project_fixture.json 이 있을 때만 실행된다.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from equipment import Project
from hwpx_doc import HwpxDoc

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PULIP = SAMPLES / "pulip"


@unittest.skipUnless((PULIP / "plan_v5.hwpx").exists() and (PULIP / "project_fixture.json").exists(),
                     "samples/pulip 사본이 없으면 건너뛴다")
class TestSyncPlan(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        shutil.copy2(PULIP / "project_fixture.json", self.dir / "project.json")
        Image.new("RGB", (825, 535), "white").save(self.dir / "drawing.png")
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": [
            {"eq": "data_collector", "kind": "new", "x": 300, "y": 300}]}), encoding="utf-8")
        self.src = PULIP / "plan_v5.hwpx"

    def tearDown(self):
        self._tmp.cleanup()

    def plan(self):
        from sync_plan import plan
        return {it["key"]: it for it in plan(self.dir, self.src, "p1")["items"]}

    def sync(self, only, name="out.hwpx"):
        from sync_run import run_sync
        return run_sync(self.dir, self.src, self.dir / "out" / name, only=only, state_key="p1")

    def test_first_plan_checks_tables_but_asks_for_untagged_pictures(self):
        from sync_plan import plan
        r = plan(self.dir, self.src, "p1")
        items = {it["key"]: it for it in r["items"]}
        self.assertTrue(items["tables"]["check"] and items["t16"]["check"])
        self.assertEqual((items["legend"]["picture"]["how"], items["legend"]["check"]), ("원본 이름", False))
        self.assertEqual((items["layout:d1"]["picture"]["how"], items["layout:d1"]["check"]), ("위치", False))
        self.assertNotEqual(items["layout:d1"]["picture"]["href"], items["legend"]["picture"]["href"])   # 범례 그림을 설치 위치도 자리로 잡지 않는다
        self.assertFalse(items["hw"]["available"])                                    # 수집 구성이 없다
        self.assertEqual(r["findings_note"], "")                                     # 반영 전 점검(명령줄 check 와 같은 점검)
        self.assertTrue(any("공급기업 표기" in f for f in r["findings"]))

    def test_screen_plan_skips_precheck_and_check_comes_separately(self):
        """반영 창 첫 열기 지연(2026-11-26): 반영 전 점검(그림 글자 읽기, 견적서 읽기)이 항목 목록과 한 요청에 묶여 창이 10초 넘게
        늦게 떴다. 화면의 항목 요청(App.sync_plan)은 점검을 하지 않고, 점검은 App.sync_check 가 따로 돌려준다."""
        from unittest import mock

        import sync_plan
        from layout_server import App
        app = App(self.dir)
        with mock.patch("layout_server.plan_hwpx", return_value=self.src), \
                mock.patch.object(sync_plan, "precheck", wraps=sync_plan.precheck) as spy:
            r = app.sync_plan("p1")
            self.assertTrue(r["ok"])
            self.assertTrue(r["items"])
            self.assertNotIn("findings", r)
            spy.assert_not_called()
            c = app.sync_check("p1")
            spy.assert_called_once()
        self.assertTrue(c["ok"])
        self.assertEqual(c["findings_note"], "")
        self.assertTrue(any("공급기업 표기" in f for f in c["findings"]))       # plan() 의 점검과 같은 결과

    def test_only_selected_items_change_and_state_follows(self):
        src = HwpxDoc(str(self.src))
        plan0 = self.plan()
        r = self.sync(["layout:d1"])                                                  # 범례는 고르지 않았다
        self.assertEqual(r["applied"], ["layout:d1"])
        self.assertIn("반영한 항목: 설치 위치도 그림: ", r["lines"][1])                     # 변경 내역에는 키 대신 화면의 항목 이름
        out = HwpxDoc(str(r["files"]["hwpx"]))
        legend_href = plan0["legend"]["picture"]["href"]
        self.assertEqual(out.data[legend_href], src.data[legend_href])                # 고르지 않은 범례 그림은 그대로
        self.assertNotEqual(out.data[plan0["layout:d1"]["picture"]["href"]], src.data[plan0["layout:d1"]["picture"]["href"]])
        # 표는 고치지 않았고, 다시 그린 설치 위치도만 변경으로 남는다(2026-11-25: 그림 반영도 결과와 대비표에 보인다)
        self.assertEqual(r["changes"], ["2.3 주요 장비 설치 위치도 | 설치 위치도(도면 1) | 그림: '이전 그림' -> '다시 그린 그림'"])
        from sync_run import run_sync
        again = run_sync(self.dir, r["files"]["hwpx"], self.dir / "out" / "again.hwpx", only=["layout:d1"], state_key="p9")
        self.assertEqual((again["applied"], again["changes"]), (["layout:d1"], []))   # 같은 그림으로 다시 그리면 변경이 아니다
        items = self.plan()
        lay = items["layout:d1"]
        self.assertEqual((lay["picture"]["confirmed"], lay["check"]), (True, True))   # 확인한 그림은 다음부터 미리 고른다
        self.assertFalse(items["legend"]["check"])                                    # 처음 바꾸는 그림이므로 확인을 기다린다

    def test_tables_always_checked_without_comparing_last_sync(self):
        """사용자 결정(2026-11-18 재확인): 지난 반영과 비교하지 않는다. 바뀐 것이 없어도 반영할 수 있는 항목은 미리 고른다."""
        self.sync(["tables"])
        items = self.plan()
        self.assertTrue(items["tables"]["check"] and items["t16"]["check"])
        self.assertFalse(any("changed" in it or "again" in it for it in items.values()))
        state = json.loads((self.dir / "sync_state.json").read_text(encoding="utf-8"))
        # 요약값 기록(last)을 남기지 않는다. written 은 사업계획서 값 가져오기의 기준 값이며 반영 항목 고르기에는 쓰지 않는다(docs/doc_import.md 6.1)
        self.assertEqual(sorted(state), ["sources", "written"])

    def test_written_plan_offers_collect_picture(self):
        """2026-11-25 사용자 요청: 데이터 집계 포인트 탭에서 작업한 그림을 작성된 사업계획서에도 반영한다(전에는 양식 초안에서만).
        표시 없는 그림이므로 처음에는 그림을 보여 주고 확인을 받는다. 범례와 같은 그림 파일(image47)은 자리로 잡지 않는다."""
        shutil.copy2(PULIP / "collection_fixture.json", self.dir / "collection.json")
        items = self.plan()
        self.assertEqual((items["collect"]["available"], items["collect"]["check"]), (True, False))
        self.assertEqual((items["collect"]["picture"]["href"], items["collect"]["picture"]["how"]), ("BinData/image56.png", "위치"))
        r = self.sync(["collect"])
        self.assertEqual(r["applied"], ["collect"])
        self.assertEqual(r["changes"], ["2.7.1 데이터 집계 포인트 | 데이터 집계 포인트 | 그림: '이전 그림' -> '다시 그린 그림'"])
        out, src = HwpxDoc(str(r["files"]["hwpx"])), HwpxDoc(str(self.src))
        self.assertNotEqual(out.data["BinData/image56.png"], src.data["BinData/image56.png"])
        self.assertEqual(out.data["BinData/image47.png"], src.data["BinData/image47.png"])      # 범례 그림은 그대로
        self.assertTrue(self.plan()["collect"]["check"])                                    # 확인한 그림은 다음부터 미리 고른다
        (self.dir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": []}), encoding="utf-8")
        self.assertEqual(self.plan()["collect"]["reason"], "설비를 놓은 도면이 없습니다")

    def test_sync_16_keeps_rows_the_tool_did_not_make(self):
        from sync import Change, sync_16
        prj = Project.load(PULIP / "project_fixture.json")
        prj.equipment = [e for e in prj.equipment if e.name != "콩 자동 투입기"]
        free, keep = [], []
        sync_16(HwpxDoc(str(self.src)), prj, free)                                    # 이전 동작: 마스터에 없는 신규 행을 지운다
        notes: list[str] = []
        sync_16(HwpxDoc(str(self.src)), prj, keep, notes, deletable=set())
        self.assertFalse(any(c.field == "행 삭제" for c in keep))
        self.assertTrue(any(c.field == "행 삭제" for c in free))
        self.assertTrue(any("'콩 자동 투입기' 행은" in n and "삭제하지 않았습니다" in n for n in notes))
        allowed: list[Change] = []
        sync_16(HwpxDoc(str(self.src)), prj, allowed, [], deletable={"콩자동투입기"})
        self.assertEqual([c.field == "행 삭제" for c in allowed], [c.field == "행 삭제" for c in free])

    def test_sync_16_existing_only_item_is_not_new(self):
        """기준정보에 기존 수량만 있는 설비는 '마스터에 없다'고 알리지 않고, 보유 O·미도입으로 맞춘다."""
        from sync import sync_16
        prj = Project.load(PULIP / "project_fixture.json")
        e = next(x for x in prj.equipment if x.name == "콩 자동 투입기")
        e.qty_new, e.qty_existing = {}, {"침지": 1}
        doc = HwpxDoc(str(self.src))
        changes, notes = [], []
        sync_16(doc, prj, changes, notes, deletable=set())
        self.assertFalse(any("콩 자동 투입기" in n for n in notes))
        got = {c.field: c.after for c in changes if c.item == "콩 자동 투입기"}
        self.assertEqual(got, {"보유여부": "O", "신규 도입": "", "미도입": "√", "추정금액(백만원)": ""})
        self.assertFalse(any(c.field == "행 삭제" for c in changes))

    def test_written_document_reports_unassigned_quantity_and_blank_spec_cell(self):
        """회귀(2026-12-04 풀잎라인 테스트1 반영 점검): 설치 위치(공정)를 정하지 않은 수량은 2.2 의 칸에 들어가지 않고 합계에만 드는데
        반영 전 점검에도 반영 결과에도 알림이 없었다. 값은 바꾸지 않고 알린다. 4.3 규격 칸이 빈 행도 규칙으로 알린다
        (기준정보에 모델명·제조사가 없는 설비는 모델명·제조사 규칙에 걸리지 않아 빈칸이 그대로 지나갔다)."""
        from checker import check_43
        from form_config import find_table
        from hwpx_doc import set_tc_lines
        from sync_plan import plan
        prj = Project.load(self.dir / "project.json")
        prj.find("관제모니터").qty_new = {"-": 1}                           # 설비 표의 '미정'
        prj.save(self.dir / "project.json")
        want = "공정을 정하지 않은 수량이 있어 2.2 설치 수량의 공정별 칸 합과 합계가 다릅니다: 관제모니터 신규 1대"
        self.assertIn(f"[기준정보] {want}", plan(self.dir, self.src, "p1")["findings"])
        r = self.sync(["tables"])
        self.assertIn(f"[확인 필요] 기준정보: {want}", r["notes"])
        self.assertFalse(any("4.3 규격(모델명·제조사 포함 必)에 쓸 값" in n for n in r["notes"]))   # 작성된 문서는 문서의 규격 칸으로 본다
        doc = HwpxDoc(str(r["files"]["hwpx"]))
        t = doc.table_after("도입예정 장비 세부내역")
        row = next(c.row for c in t.cells() if c.col == 0 and "".join(c.text.split()) == "관제모니터")
        tot = next(c.col for c in t.cells() if c.row == 1 and c.text.strip() == "합계")
        self.assertEqual([t.cell(row, k).text.strip() for k in range(2, tot)], [""] * (tot - 2))     # 어느 공정 칸에도 없다
        self.assertEqual(t.cell(row, tot).text.strip(), "1")                                          # 합계에만 든다(수량은 바꾸지 않는다)
        rule = "규격(모델명·제조사 포함 必)"
        self.assertEqual([f for f in check_43(doc, prj) if f.field == rule], [])
        t43 = find_table(doc, "t43")
        cell = next(c for c in t43.cells() if c.text.strip() == "태블릿 PC")
        set_tc_lines(t43.cell(cell.row, cell.col + 1).tc, [""])                                       # 규격 칸을 비운 문서
        self.assertEqual([(f.item, f.doc, f.kind) for f in check_43(doc, prj) if f.field == rule], [("태블릿 PC", "빈칸", "규칙")])


if __name__ == "__main__":
    unittest.main()
