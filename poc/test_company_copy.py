"""다른 고객사에서 복사(company_copy.py, docs/company_copy.md) 시험."""
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import history
from company_copy import CopyError, copy_company, plan
from equipment import Equipment, Project
from layout import load_layout, save_layout
from master_edit import restore_backup
from workspace import list_drawings


def _png(color="white") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (200, 100), color).save(buf, "PNG")
    return buf.getvalue()


def _company(root: Path, folder: str, name: str, eqs, processes=("침지",), locations=None, image_color="white") -> Path:
    pdir = root / folder
    (pdir / "images").mkdir(parents=True)
    prj = Project(name, f"{name} 사업", list(processes), eqs, locations=locations)
    prj.funding = {"hw": {"gov": 100}}
    prj.save(pdir / "project.json")
    (pdir / "overrides.json").write_text(json.dumps({"company": name, "business": f"{name} 사업", "processes": list(processes),
                                                     "quotes": [], "equipment": {}}, ensure_ascii=False), encoding="utf-8")
    (pdir / "images" / "pc.png").write_bytes(_png(image_color))
    (pdir / "drawing.png").write_bytes(_png(image_color))
    save_layout(pdir, {"drawing": "drawing.png", "zones": [], "items": [{"eq": e.id, "kind": "new", "x": 10, "y": 10} for e in eqs]})
    return pdir


class TestCompanyCopy(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        history.set_window("")
        self.src = _company(self.root, "원본", "원본업체", [
            Equipment("eq_1", "작업용 PC", image="images/pc.png", qty_new={"사무실": 2}),
            Equipment("eq_2", "데이터 수집장치", qty_new={"사무실": 1})], locations=["사무실"], image_color="#3060c0")
        (self.src / "collection.json").write_text(json.dumps({"groups": [{"collector": "eq_2", "targets": []}]}), encoding="utf-8")
        self.dst = _company(self.root, "대상", "대상업체", [Equipment("eq_1", "컨베이어", qty_new={"침지": 1})], processes=("침지", "포장"))

    def tearDown(self):
        self._tmp.cleanup()

    def test_equipment_only_keeps_company_and_clears_placements(self):
        """설비만 가져오면 고객사명·사업명·공정·재원은 대상 것, 대상 도면의 표시는 지운다(eq_1 이 다른 설비를 가리키게 되므로)."""
        before = (self.dst / "project.json").read_text(encoding="utf-8")
        p = plan(self.src, self.dst, [])
        self.assertEqual((self.dst / "project.json").read_text(encoding="utf-8"), before)     # 미리 보기는 바꾸지 않는다
        self.assertTrue(p["has_data"])
        self.assertTrue(any("표시 1개를 지웁니다" in x for x in p["lines"]), p)
        r = copy_company(self.src, self.dst, [])
        prj = Project.load(self.dst / "project.json")
        self.assertEqual((prj.company, prj.business, prj.processes), ("대상업체", "대상업체 사업", ["침지", "포장"]))
        self.assertEqual(prj.funding, {"hw": {"gov": 100}})
        self.assertEqual([e.name for e in prj.equipment], ["작업용 PC", "데이터 수집장치"])
        self.assertEqual(prj.locations, ["사무실"])
        self.assertEqual(json.loads((self.dst / "overrides.json").read_text(encoding="utf-8"))["company"], "대상업체")
        self.assertEqual(load_layout(self.dst)["items"], [])
        self.assertFalse((self.dst / "collection.json").exists())
        # 내용이 다른 그림은 덮어쓰기 전에 사본 폴더에 둔다
        self.assertEqual((self.dst / "images" / "pc.png").read_bytes(), (self.src / "images" / "pc.png").read_bytes())
        self.assertTrue((self.dst / "backup" / r["backup"] / "덮어쓴 파일" / "images" / "pc.png").is_file())
        self.assertEqual(history.read(self.dst)[0]["action"], "다른 고객사에서 복사")
        restore_backup(self.dst, r["backup"])                                                  # 그 직전으로 되돌린다
        self.assertEqual([e.name for e in Project.load(self.dst / "project.json").equipment], ["컨베이어"])
        self.assertEqual(len(load_layout(self.dst)["items"]), 1)

    def test_drawings_and_hw_are_copied_and_old_drawing_goes_to_trash(self):
        copy_company(self.src, self.dst, ["drawings", "hw"])
        self.assertEqual(len(load_layout(self.dst)["items"]), 2)
        self.assertEqual((self.dst / "drawing.png").read_bytes(), (self.src / "drawing.png").read_bytes())
        self.assertEqual([d["name"] for d in list_drawings(self.dst)], ["도면 1"])
        self.assertEqual(json.loads((self.dst / "collection.json").read_text(encoding="utf-8"))["groups"][0]["collector"], "eq_2")
        trash = list((self.dst / "trash").iterdir())
        self.assertTrue(any("복사 전 도면" in t.name for t in trash), trash)
        self.assertEqual(json.loads((self.src / "project.json").read_text(encoding="utf-8"))["company"], "원본업체")  # 원본은 그대로

    def test_groups_with_processes_missing_here_are_announced(self):
        """원본 수집 그룹의 공정이 대상 공정 목록에 없으면 미리 보기와 결과에 알린다(공정은 대상 것을 둔다). 2026-12-04 기능 점검: 복사한
        그룹 12개가 모두 공정별 그림에서 빠졌는데 알림이 없었다."""
        (self.src / "collection.json").write_text(json.dumps({"groups": [{"collector": "eq_2", "process": "입고", "targets": []},
                                                                         {"collector": "eq_2", "process": "침지", "targets": []}]}, ensure_ascii=False), encoding="utf-8")
        self.assertFalse(any("없는 공정" in x for x in plan(self.src, self.dst, [])["lines"]))       # HW 구성도를 가져오지 않으면 알리지 않는다
        lines = plan(self.src, self.dst, ["hw"])["lines"]
        self.assertTrue(any("수집 그룹 1개가 이 고객사에 없는 공정(입고)" in x for x in lines), lines)
        r = copy_company(self.src, self.dst, ["hw"])
        self.assertTrue(any("없는 공정(입고)" in x for x in r["lines"]))
        self.assertEqual(Project.load(self.dst / "project.json").processes, ["침지", "포장"])      # 공정 목록은 바꾸지 않는다

    def test_source_without_locations_uses_its_processes_as_locations(self):
        src = _company(self.root, "공정원본", "공정업체", [Equipment("eq_1", "작업용 PC", qty_new={"세척": 1})], processes=("세척",))
        self.assertTrue(any("설치 위치로 둡니다" in x for x in plan(src, self.dst, [])["lines"]))
        copy_company(src, self.dst, [])
        prj = Project.load(self.dst / "project.json")
        self.assertEqual((prj.locations, prj.processes, prj.equipment[0].qty_new), (["세척"], ["침지", "포장"], {"세척": 1}))

    def test_same_or_missing_company_is_refused(self):
        with self.assertRaises(CopyError):
            plan(self.dst, self.dst, [])
        with self.assertRaises(CopyError):
            copy_company(self.root / "없음", self.dst, [])

    def test_server_preview_and_copy(self):
        from layout_server import make_studio
        st = make_studio(self.root)
        app = st.app("대상")
        self.assertFalse(app.company_copy("../원본", [], True)["ok"])                      # 경로는 받지 않는다
        r = app.company_copy("원본", ["drawings"], False)
        self.assertTrue(r["ok"] and r["lines"], r)
        self.assertEqual([e.name for e in Project.load(self.dst / "project.json").equipment], ["컨베이어"])
        r = app.company_copy("원본", ["drawings"], True)
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(app.state()["layout"]["items"]), 2)


if __name__ == "__main__":
    unittest.main()
