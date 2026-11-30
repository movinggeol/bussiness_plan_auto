"""다른 모듈과 주고받는 파일(exchange.py, milestones M5) 테스트.

실행: python -m unittest test_exchange   (poc 폴더에서)
문서 시험은 samples/pulip, samples/담꽃, 공고 양식 사본이 있을 때만 실행된다.
"""
import json
import tempfile
import unittest
from pathlib import Path

from equipment import Equipment, Project
from exchange import EQUIPMENT_FORMAT, PROCESSES_FORMAT, ExchangeError, export_equipment, import_processes, process_findings
from test_draft import form_copy

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PULIP = SAMPLES / "pulip"
DAMKKOT = SAMPLES / "담꽃"
FORM = form_copy("제조AI특화_2026")                 # 공고 양식 사본(연도 폴더 아래에 있어도 찾는다)


def _project(pdir: Path) -> None:
    Project("시험", "사업", ["입고", "세척", "포장"], [
        Equipment("col", "데이터 수집장치", unit_price=2500000, qty_new={"세척": 2}, qty_existing={"포장": 1}),
        Equipment("tab", "태블릿 PC", unit_price=600000, qty_existing={"입고": 1}),
        Equipment("vpn", "VPN", unit_price=500000, qty_new={"-": 1}, cost_type="NW")]).save(pdir / "project.json")
    (pdir / "overrides.json").write_text(json.dumps({"company": "시험", "business": "사업", "processes": ["입고", "세척", "포장"],
                                                     "quotes": [], "equipment": {}}, ensure_ascii=False), encoding="utf-8")
    (pdir / "collection.json").write_text(json.dumps({"groups": [{"id": "g1", "collector": "col", "process": "세척",
                                                                  "targets": ["세척기"], "data": ["수온"]}]},
                                                     ensure_ascii=False), encoding="utf-8")


class TestExchange(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        _project(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def test_export(self):
        d = export_equipment(self.dir)
        self.assertEqual((d["format"], d["processes"], d["totals"]), (EQUIPMENT_FORMAT, ["입고", "세척", "포장"], {"hw": 5000000, "nw": 500000}))
        col, tab, vpn = d["equipment"]
        self.assertEqual((col["kind"], col["qty_new"], col["qty_existing"], col["amount"]), ("both", {"세척": 2}, {"포장": 1}, 5000000))
        self.assertEqual((tab["kind"], vpn["cost_type"], vpn["number"]), ("existing", "NW", None))   # N/W 는 범례 번호가 없다
        self.assertEqual(d["collection"]["groups"][0]["collector"], "데이터 수집장치")                 # 식별자 대신 이름
        json.dumps(d, ensure_ascii=False)                                                              # 파일로 쓸 수 있다

    def test_import_renames_and_reorders(self):
        r = import_processes(self.dir, {"format": PROCESSES_FORMAT, "processes": ["입고", "세정", "포장", "출하"],
                                        "renamed": {"세척": "세정"}})
        self.assertEqual((r["renamed"], r["removed"]), ({"세척": "세정"}, []))
        prj = Project.load(self.dir / "project.json")
        self.assertEqual(prj.processes, ["입고", "세정", "포장", "출하"])
        self.assertEqual(prj.find("데이터 수집장치").qty_new, {"세정": 2})                             # 수량도 옮긴다
        self.assertEqual(json.loads((self.dir / "collection.json").read_text(encoding="utf-8"))["groups"][0]["process"], "세정")
        self.assertEqual(json.loads((self.dir / "overrides.json").read_text(encoding="utf-8"))["processes"], prj.processes)

    def test_import_refuses_busy_process_and_bad_file(self):
        from workspace import WorkspaceError
        with self.assertRaises(WorkspaceError):                                    # 설비 수량에 쓰이는 공정은 뺄 수 없다
            import_processes(self.dir, {"format": PROCESSES_FORMAT, "processes": ["입고", "포장"]})
        self.assertEqual(Project.load(self.dir / "project.json").processes, ["입고", "세척", "포장"])
        for bad in ({"processes": ["입고"]}, {"format": PROCESSES_FORMAT, "processes": "입고"},
                    {"format": PROCESSES_FORMAT, "processes": ["입고"], "renamed": {"세척": "없음"}}):
            with self.assertRaises(ExchangeError):
                import_processes(self.dir, bad)


class TestProcessFindings(unittest.TestCase):
    @unittest.skipUnless((PULIP / "plan_v5.hwpx").exists(), "samples/pulip 이 있어야 합니다")
    def test_pulip_has_no_process_difference(self):
        from form_config import open_doc
        self.assertEqual(process_findings(open_doc(PULIP / "plan_v5.hwpx", None), Project.load(PULIP / "project_fixture.json")), [])

    @unittest.skipUnless((DAMKKOT / "plans" / "p2.hwpx").exists(), "samples/담꽃 이 있어야 합니다")
    def test_damkkot_doc_has_processes_master_lacks(self):
        from form_config import open_doc
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            (pdir / "form.json").write_text(json.dumps({"base": "전북지역특화형_2026"}), encoding="utf-8")
            Project("담꽃", "사업", ["입고", "가열", "배합(믹싱)", "충진"], []).save(pdir / "project.json")
            found = process_findings(open_doc(DAMKKOT / "plans" / "p2.hwpx", pdir), Project.load(pdir / "project.json"))
        self.assertTrue(found[0].startswith("[공정] 2.2 설치 수량 열에 기준정보에 없는 공정이 있습니다: 내포장, 금속검출"))
        self.assertTrue(found[1].startswith("[공정] 수집 표의 공정 칸에 기준정보에 없는 공정이 있습니다"))

    @unittest.skipUnless((SAMPLES / "gdr" / "plan_v5.hwpx").exists(), "samples/gdr 이 있어야 합니다")
    def test_other_naming_systems_are_not_flagged(self):
        """지디알(경기도형): 2.2 는 3단 머리글(장소), 수집 표는 공정 단계. 머리글 줄을 공정으로 읽거나 다른 이름 체계를 알리지 않는다."""
        from form_config import open_doc
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            (pdir / "form.json").write_text(json.dumps({"base": "경기도형_2026"}), encoding="utf-8")
            prj = Project.load(SAMPLES / "gdr" / "project_fixture.json")
            prj.base_dir = None
            self.assertEqual(process_findings(open_doc(SAMPLES / "gdr" / "plan_v5.hwpx", pdir), prj), [])

    @unittest.skipUnless(FORM.exists() and (PULIP / "project_fixture.json").exists(), "공고 양식 사본과 풀잎라인 고정본이 있어야 합니다")
    def test_draft_from_handed_over_form_has_no_process_difference(self):
        """넘겨받은 초안(여기서는 공고 양식)에 설비 항목을 채우면 2.2 공정 열이 기준정보 공정과 같아진다(roadmap 5.7 방안 A)."""
        import shutil
        from form_config import open_doc
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            shutil.copy2(PULIP / "project_fixture.json", pdir / "project.json")
            self.assertTrue(process_findings(open_doc(FORM, pdir), Project.load(pdir / "project.json")))   # 양식 예시 공정
            r = run_sync(pdir, FORM, pdir / "out" / "draft.hwpx", only=["draft", "tables", "t16"])
            self.assertEqual(process_findings(open_doc(r["files"]["hwpx"], pdir), Project.load(pdir / "project.json")), [])


if __name__ == "__main__":
    unittest.main()
