"""결과물 저장(nas_store.py, docs/nas_store.md) 테스트. 실제 NAS·다운로드 폴더 대신 임시 폴더를 쓴다(실제 NAS 에는 쓰지 않는다).

실행: python -m unittest test_nas_store   (poc 폴더에서)
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import nas_store
from equipment import Project
from workspace import create_company

BIZ = "2026 제조AI특화 스마트공장"
NAME = "(주) 풀잎라인"
RESULT = "1. 사업계획서 반영 결과"


def make_company(ws: Path) -> Path:
    """반영 결과·대비표·도면·견적서가 있는 고객사 폴더."""
    pdir = ws / create_company(ws, {"name": NAME, "business": BIZ})
    (pdir / "drawings.json").write_text(json.dumps({"drawings": [{"id": "d1", "name": "도면 1", "layout": "layout.json"}]},
                                                   ensure_ascii=False), encoding="utf-8")
    (pdir / "layout.json").write_text(json.dumps({"drawing": "drawing.png", "zones": [], "items": []}), encoding="utf-8")
    for f in ("drawing.png", "layout.png", "hw.png"):
        (pdir / f).write_bytes(b"png " + f.encode())
    (pdir / "quote_hw.xlsx").write_bytes(b"xlsx")
    ov = json.loads((pdir / "overrides.json").read_text(encoding="utf-8"))
    ov["quotes"] = [{"file": "quote_hw.xlsx", "sheet": "HW"}]
    (pdir / "overrides.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
    out = pdir / "out"
    out.mkdir()
    for f in ("plan_v5_synced.hwpx", "plan_v5_synced.pdf", "plan_v5_synced_변경내역.txt", "plan_v5_synced_대비표.hwpx", "도면.pptx"):
        (out / f).write_bytes(f.encode())
    return pdir


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self._tmp.name)
        self.nas = t / "nas"
        self.nas.mkdir()
        self.dl = t / "다운로드"
        self.dl.mkdir()
        (t / "ws").mkdir()
        self.pdir = make_company(t / "ws")
        self.prj = Project.load(self.pdir / "project.json")
        self.folder = self.nas / BIZ / NAME
        # 사용자 설정 파일(화면에서 바꾼 경로)은 임시 위치로: 실제 설정이 시험의 NAS 경로를 바꾸지 않게 한다
        self._env = mock.patch.dict(os.environ, {"BPA_NAS_SETTINGS": str(t / "nas.json"), "BPA_NAS_SAVE_DIR": str(self.nas),
                                                 "BPA_DOWNLOAD_DIR": str(self.dl)})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def plan(self, cats, **kw):
        return nas_store.plan(self.pdir, self.prj, cats, root=self.nas, **kw)


class PlanTest(Base):
    def test_structure_and_categories(self):
        p = self.plan(["doc", "pdf", "report", "change_table", "drawings", "master"])
        self.assertTrue(p["ok"], p["errors"])
        self.assertTrue(p["nas_ok"])
        self.assertEqual(p["folder"], str(self.folder))
        got = {(it["cat"], it["name"]) for it in p["items"]}
        self.assertEqual(got, {
            ("doc", "plan_v5_synced.hwpx"), ("pdf", "plan_v5_synced.pdf"), ("report", "plan_v5_synced_변경내역.txt"),
            ("change_table", "plan_v5_synced_대비표.hwpx"),
            ("drawings", "도면 원본_도면 1.png"), ("drawings", "2.3 설치 위치도_도면 1.png"), ("drawings", "2.1 HW 구성도.png"),
            ("drawings", "도면.pptx"),
            ("master", "quote_hw.xlsx"), ("master", "project.json"), ("master", "overrides.json")})
        for it in p["items"]:
            self.assertEqual(Path(it["dest"]).parent, self.folder / nas_store.CAT_DIR[it["cat"]])
            self.assertEqual(it["action"], "copy")
        self.assertEqual(sorted(it["id"] for it in p["items"]), list(range(len(p["items"]))))

    def test_each_result_separately(self):
        """수정본·PDF·대비표를 따로 고른다(2026-11-30 사용자 요청: 결과물마다 체크 상자)."""
        self.assertEqual([it["name"] for it in self.plan(["pdf"])["items"]], ["plan_v5_synced.pdf"])
        self.assertEqual([it["name"] for it in self.plan(["change_table"])["items"]], ["plan_v5_synced_대비표.hwpx"])
        both = self.plan(["doc", "change_table"])["items"]
        self.assertEqual([Path(it["dest"]).parent.name for it in both], [RESULT, "2. 수정전후 대비표"])

    def test_dated_result_name(self):
        """결과 이름에 날짜를 붙인 반영(plan_v5_synced_261130.hwpx)도 그 줄기의 PDF·대비표를 찾는다. 가장 최근 것을 쓴다."""
        out = self.pdir / "out"
        for f in ("plan_v5_synced_261130.hwpx", "plan_v5_synced_261130.pdf", "plan_v5_synced_261130_대비표.hwpx"):
            (out / f).write_bytes(f.encode())
        os.utime(out / "plan_v5_synced_261130.hwpx", (2e9, 2e9))
        names = [it["name"] for it in self.plan(["doc", "pdf", "change_table"])["items"]]
        self.assertEqual(names, ["plan_v5_synced_261130.hwpx", "plan_v5_synced_261130.pdf", "plan_v5_synced_261130_대비표.hwpx"])

    def test_assets(self):
        """설비 그림(도구가 쓰는 에셋): images/ 아래(하위 폴더 유지)와 기준정보가 가리키는 폴더 밖의 그림."""
        (self.pdir / "images" / "c").mkdir(parents=True)
        (self.pdir / "images" / "a.png").write_bytes(b"a")
        (self.pdir / "images" / "c" / "b.png").write_bytes(b"b")
        far = self.t / "라이브러리" / "far.png"
        far.parent.mkdir()
        far.write_bytes(b"far")
        prj = json.loads((self.pdir / "project.json").read_text(encoding="utf-8"))
        prj["equipment"] = [{"id": "e1", "name": "카메라", "image": str(far)}, {"id": "e2", "name": "센서", "image": "images/a.png"}]
        (self.pdir / "project.json").write_text(json.dumps(prj, ensure_ascii=False), encoding="utf-8")
        p = self.plan(["assets"])
        self.assertTrue(p["ok"], p["errors"])
        self.assertEqual(sorted(it["rel"] for it in p["items"]), ["a.png", "c/b.png", "far.png"])
        self.assertIn(str(self.folder / "5. 설비 그림" / "c" / "b.png"), [it["dest"] for it in p["items"]])

    def test_common(self):
        """공용 자료: 업체 폴더가 아니라 <뿌리>\\0. 공용 자료 아래에 원본 폴더 구조대로 둔다. 열린 파일의 임시본(~$)은 뺀다."""
        icons, forms = self.t / "assets", self.t / "templates"
        (forms / "forms" / "2027").mkdir(parents=True)
        icons.mkdir()
        (icons / "hub.png").write_bytes(b"hub")
        (forms / "change_table_template.hwpx").write_bytes(b"ct")
        (forms / "forms" / "2027" / "양식.hwpx").write_bytes(b"f")
        (forms / "~$열린.hwpx").write_bytes(b"x")
        with mock.patch.object(nas_store, "common_roots", return_value=[(icons, "아이콘"), (forms, "양식")]):
            p = self.plan(["common"])
        dests = sorted(it["dest"] for it in p["items"])
        base = self.nas / nas_store.COMMON_DIR
        self.assertEqual(dests, sorted(str(x) for x in (base / "아이콘" / "hub.png", base / "양식" / "change_table_template.hwpx",
                                                        base / "양식" / "forms" / "2027" / "양식.hwpx")))

    def test_real_common_roots(self):
        """실제 공용 자료 위치(도구 아이콘, 대비표 양식)를 찾는다."""
        names = [rel for _, rel in nas_store.common_files()]
        self.assertIn("도구 아이콘/hub.png", names)
        if (nas_store.HERE.parent / "samples" / "templates").is_dir():
            self.assertIn("양식/change_table_template.hwpx", names)

    def test_plan_writes_nothing(self):
        self.plan(["doc", "drawings"])
        self.assertEqual(list(self.nas.iterdir()), [])          # 미리 보기는 NAS 에 폴더도 만들지 않는다

    def test_missing_root_still_lists(self):
        """NAS 에 닿지 못해도 목록은 보인다(이 PC 에 내려받기는 할 수 있다). NAS 에 넣기는 거부한다."""
        p = nas_store.plan(self.pdir, self.prj, ["doc"], root=self.nas / "없음")
        self.assertTrue(p["ok"])
        self.assertFalse(p["nas_ok"])
        self.assertIn("NAS", p["nas_error"])
        self.assertEqual(p["items"][0]["action"], "")
        self.assertFalse(nas_store.put(self.pdir, p["items"], root=self.nas / "없음")["ok"])
        self.assertFalse((self.nas / "없음").exists())

    def test_missing_business_or_category(self):
        self.prj.business = " "
        p = self.plan(["doc"])
        self.assertFalse(p["ok"])
        self.assertIn("사업명", p["errors"][0])
        self.prj.business = BIZ
        self.assertFalse(self.plan(["모름"])["ok"])

    def test_safe_name(self):
        self.assertEqual(nas_store.safe_name('a/b:c*?. '), "a_b_c_")
        self.prj.company = "가:나"
        self.assertEqual(nas_store.company_dir(self.prj, self.nas), self.nas / BIZ / "가_나")


class SettingsTest(Base):
    def test_priority_and_save(self):
        """경로: 화면에서 정한 값 > 환경변수 > 기본값. 없는 폴더는 저장하지 않는다. 빈 값이면 기본값으로 돌린다."""
        self.assertEqual(nas_store.root_dir(), self.nas)
        other = self.t / "다른 NAS"
        other.mkdir()
        r = nas_store.save_settings(root=str(other), download=str(self.t))
        self.assertEqual((r["root"], r["download"]), (str(other), str(self.t)))
        self.assertEqual(nas_store.root_dir(), other)
        self.assertEqual(nas_store.download_dir(), self.t)
        with self.assertRaises(nas_store.NasError):
            nas_store.save_settings(root=str(self.t / "없는 폴더"))
        self.assertEqual(nas_store.root_dir(), other)                 # 거부한 값은 저장하지 않는다
        nas_store.save_settings(root="", download="")
        self.assertEqual(nas_store.root_dir(), self.nas)
        with mock.patch.dict(os.environ, {"BPA_NAS_SAVE_DIR": ""}):
            self.assertEqual(str(nas_store.root_dir()), nas_store.DEFAULT_ROOT)


class PutTest(Base):
    def test_copy_and_log(self):
        p = self.plan(["doc", "pdf", "report"])
        r = nas_store.put(self.pdir, p["items"], root=self.nas)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(len(r["copied"]), 3)
        dest = self.folder / RESULT / "plan_v5_synced.hwpx"
        self.assertEqual(dest.read_bytes(), b"plan_v5_synced.hwpx")
        log = (self.pdir / nas_store.LOG_FILE).read_text(encoding="utf-8")
        self.assertEqual(log.count("\tNAS\t넣음\t"), 3)
        self.assertIn(str(dest), log)

    def test_picks(self):
        p = self.plan(["doc", "pdf"])
        pdf = next(it["id"] for it in p["items"] if it["cat"] == "pdf")
        r = nas_store.put(self.pdir, p["items"], root=self.nas, picks=[pdf])
        self.assertEqual([Path(c["dest"]).name for c in r["copied"]], ["plan_v5_synced.pdf"])
        self.assertFalse((self.folder / RESULT / "plan_v5_synced.hwpx").exists())

    def test_never_overwrites(self):
        d = self.folder / RESULT
        d.mkdir(parents=True)
        (d / "plan_v5_synced.hwpx").write_bytes(b"other")              # 같은 이름, 다른 내용
        (d / "plan_v5_synced.pdf").write_bytes(b"plan_v5_synced.pdf")   # 같은 이름, 같은 내용
        p = self.plan(["doc", "pdf"])
        acts = {it["name"]: it["action"] for it in p["items"]}
        self.assertEqual(acts["plan_v5_synced (2).hwpx"], "rename")
        self.assertEqual(acts["plan_v5_synced.pdf"], "skip")
        r = nas_store.put(self.pdir, p["items"], root=self.nas)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual((d / "plan_v5_synced.hwpx").read_bytes(), b"other")          # 기존 파일은 그대로
        self.assertEqual((d / "plan_v5_synced (2).hwpx").read_bytes(), b"plan_v5_synced.hwpx")
        self.assertEqual(len(r["skipped"]), 1)

    def test_same_size_different_content_is_not_skipped(self):
        """크기는 같고 내용이 다르면(수정 시각도 다름) 건너뛰지 않는다."""
        d = self.folder / RESULT
        d.mkdir(parents=True)
        (d / "plan_v5_synced.hwpx").write_bytes(b"X" * len(b"plan_v5_synced.hwpx"))
        os.utime(d / "plan_v5_synced.hwpx", (1e9, 1e9))
        self.assertEqual(self.plan(["doc"])["items"][0]["action"], "rename")

    def test_name_taken_after_preview(self):
        """미리 본 뒤 다른 사람이 같은 이름을 만들었으면 덮어쓰지 않고 다음 이름으로 둔다."""
        p = self.plan(["change_table"])
        d = self.folder / "2. 수정전후 대비표"
        d.mkdir(parents=True)
        (d / "plan_v5_synced_대비표.hwpx").write_bytes(b"someone")
        r = nas_store.put(self.pdir, p["items"], root=self.nas)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual((d / "plan_v5_synced_대비표.hwpx").read_bytes(), b"someone")
        self.assertEqual(Path(r["copied"][0]["dest"]).name, "plan_v5_synced_대비표 (2).hwpx")

    def test_refuses_outside_root(self):
        outside = self.t / "밖" / "x.hwpx"
        r = nas_store.put(self.pdir, [{"id": 0, "src": str(self.pdir / "hw.png"), "dest": str(outside), "action": "copy"}],
                          root=self.nas)
        self.assertFalse(r["ok"])
        self.assertFalse(outside.exists())


class DownloadTest(Base):
    def test_one_folder_named_after_company(self):
        """이 PC 에 내려받기: <내려받을 폴더>\\<업체명> 한 폴더에 모은다(하위 폴더는 이름에 붙인다). NAS 에는 쓰지 않는다."""
        (self.pdir / "images" / "c").mkdir(parents=True)
        (self.pdir / "images" / "c" / "b.png").write_bytes(b"b")
        p = self.plan(["doc", "change_table", "assets"])
        r = nas_store.download(self.pdir, self.prj, p["items"])
        self.assertTrue(r["ok"], r["errors"])
        folder = self.dl / NAME
        self.assertEqual(r["folder"], str(folder))
        self.assertEqual(sorted(f.name for f in folder.iterdir()), ["c_b.png", "plan_v5_synced.hwpx", "plan_v5_synced_대비표.hwpx"])
        self.assertEqual(list(self.nas.iterdir()), [])
        again = nas_store.download(self.pdir, self.prj, p["items"])     # 같은 파일은 건너뛴다
        self.assertEqual((len(again["copied"]), len(again["skipped"])), (0, 3))
        self.assertIn("\tPC\t건너뜀\t", (self.pdir / nas_store.LOG_FILE).read_text(encoding="utf-8"))


class ServerTest(Base):
    """서버(App.nas_plan, nas_put): 미리 본 목록 중 고른 것만, NAS 에는 한 번만 넣는다."""
    def test_plan_then_put(self):
        from layout_server import App
        app = App(self.pdir)
        self.assertFalse(app.nas_plan([])["ok"])
        p = app.nas_plan(["doc", "pdf"], "plan_v5_synced.hwpx")
        self.assertTrue(p["ok"], p["errors"])
        self.assertFalse(app.nas_put("다른 id")["ok"])
        self.assertFalse(app.nas_put(p["id"], [])["ok"])                # 하나도 고르지 않으면 거부
        pc = app.nas_put(p["id"], [0], "pc")
        self.assertTrue(pc["ok"], pc["errors"])
        self.assertEqual(len(pc["copied"]), 1)
        r = app.nas_put(p["id"], None, "nas")                            # 내려받은 뒤에도 같은 목록으로 NAS 에 넣을 수 있다
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(len(r["copied"]), 2)
        self.assertFalse(app.nas_put(p["id"])["ok"])                     # NAS 에는 같은 목록을 두 번 넣지 않는다

    def test_requests_finish_out_of_order(self):
        """분류를 연달아 바꿔 목록 요청이 두 번 나가고 서버가 늦게 받은 쪽을 먼저 처리해도, 화면이 가진(나중에 보낸) 목록으로 넣는다
        (2026-11-30 Edge 화면 점검에서 '미리 보기가 바뀌었습니다'로 실패한 일)."""
        from layout_server import App
        app = App(self.pdir)
        later = app.nas_plan(["doc", "report"], "plan_v5_synced.hwpx")      # 화면이 쓰는 목록(나중에 보낸 요청)
        app.nas_plan(["doc"], "plan_v5_synced.hwpx")                         # 먼저 보냈지만 서버가 나중에 처리한 요청
        r = app.nas_put(later["id"], None, "pc")
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(len(r["copied"]), 2)


if __name__ == "__main__":
    unittest.main()
