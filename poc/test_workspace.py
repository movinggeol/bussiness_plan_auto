"""작업 폴더(여러 업체), 업체별 사업계획서 버전, 여러 도면의 테스트.

실행: python -m unittest test_workspace   (poc 폴더에서)
"""
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from equipment import Equipment, Project
from layout import check_layout, load_layout, save_layout
from layout_server import App, make_studio
from master_edit import backup_master, delete_equipment, list_backups, restore_backup
from workspace import (WorkspaceError, add_drawing, add_plan, companies, convert_plan, create_company, delete_company,
                       delete_drawing, delete_plan, folder_name, layouts, list_drawings, list_plans, move_drawing, plan_hwpx,
                       rename_drawing, update_company, update_plan)

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def _png(size=(200, 100)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "white").save(buf, "PNG")
    return buf.getvalue()


class _Root(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def legacy_company(self, name="기존업체") -> Path:
        """이전 판 업체 폴더: drawings.json·plans.json 없이 layout.json, drawing.png, 문서 두 개가 있다."""
        pdir = self.root / name
        pdir.mkdir()
        Project("㈜기존", "사업", ["침지", "포장"], [Equipment("col", "데이터 수집장치", qty_new={"침지": 2})]).save(pdir / "project.json")
        (pdir / "overrides.json").write_text(json.dumps({"company": "㈜기존", "business": "사업", "processes": ["침지", "포장"],
                                                         "quotes": [], "equipment": {}}), encoding="utf-8")
        (pdir / "drawing.png").write_bytes(_png())
        save_layout(pdir, {"drawing": "drawing.png", "zones": [{"process": "침지", "x": 0, "y": 0, "w": 100, "h": 100}],
                           "items": [{"eq": "col", "kind": "new", "x": 10, "y": 10}]})
        (pdir / "plan_v4.hwpx").write_bytes(b"PK v4")
        (pdir / "plan_v5.hwpx").write_bytes(b"PK v5")
        return pdir


class TestCompanies(_Root):
    def test_create_lists_and_rejects_duplicates(self):
        cid = create_company(self.root, {"name": "㈜풀잎라인", "business": "2026 사업", "processes": "입고, 포장,입고"})
        self.assertEqual(cid, "㈜풀잎라인")
        prj = Project.load(self.root / cid / "project.json")
        self.assertEqual((prj.company, prj.business, prj.processes, prj.equipment), ("㈜풀잎라인", "2026 사업", ["입고", "포장"], []))
        self.assertEqual(list_drawings(self.root / cid), [])                    # 새 업체는 도면 없이 시작한다
        self.assertEqual(companies(self.root), [{"id": cid, "name": "㈜풀잎라인", "business": "2026 사업"}])
        for bad in ({"name": "㈜풀잎 라인", "processes": "입고"}, {"name": " ", "processes": "입고"}):
            with self.subTest(bad), self.assertRaises(WorkspaceError):
                create_company(self.root, bad)
        # 등록은 고객사명·사업명만 받는다(2026-11-26 사용자 요청): 공정은 HW 구성도에서, 설치 위치는 설치 위치 창에서 넣는다
        cid2 = create_company(self.root, {"name": "새 업체", "business": "2027 사업"})
        self.assertEqual(Project.load(self.root / cid2 / "project.json").processes, [])

    def test_folder_name_is_safe_and_unique(self):
        self.assertEqual(folder_name(self.root, '가/나:다*'), "가_나_다_")
        (self.root / "업체").mkdir()
        self.assertEqual(folder_name(self.root, "업체"), "업체_2")
        self.assertEqual(folder_name(self.root, "..."), "업체_2")

    def test_delete_company_moves_folder_to_workspace_trash(self):
        pdir = self.legacy_company("가업체")
        self.legacy_company("나업체")
        (pdir / "trash").mkdir()                                                  # 업체 안의 trash(지운 도면)도 함께 옮긴다
        trash = delete_company(self.root, "가업체")
        self.assertEqual(trash.parent, self.root / "trash")
        self.assertIn("_고객사_㈜기존", trash.name)
        self.assertFalse(pdir.exists())
        self.assertTrue((trash / "가업체" / "project.json").is_file())
        self.assertTrue((trash / "가업체" / "layout.json").is_file())
        self.assertEqual([c["id"] for c in companies(self.root)], ["나업체"])    # trash 폴더는 업체로 보지 않는다
        with self.assertRaises(WorkspaceError):
            delete_company(self.root, "가업체")
        self.assertEqual(folder_name(self.root, "trash"), "trash_2")             # trash 는 업체 폴더 이름으로 쓰지 않는다
        shutil.rmtree(self.root / "trash")
        self.assertEqual(folder_name(self.root, "Trash"), "Trash_2")

    def test_delete_company_refused_while_converting_or_locked(self):
        from unittest import mock
        pdir = self.legacy_company()
        (pdir / "plans.json").write_text(json.dumps({"plans": [{"id": "p1", "version": "v6", "file": "plans/p1.hwpx",
                                                                "source": "a.hwp", "status": "converting"}]}), encoding="utf-8")
        with self.assertRaises(WorkspaceError):
            delete_company(self.root, "기존업체")
        (pdir / "plans.json").unlink()
        with mock.patch("shutil.move", side_effect=PermissionError("사용 중")), self.assertRaises(WorkspaceError) as cm:
            delete_company(self.root, "기존업체")                                # 파일이 열려 있어 옮기지 못하면
        self.assertIn("열려 있어", str(cm.exception))
        self.assertTrue((pdir / "project.json").is_file())
        self.assertEqual(list((self.root / "trash").iterdir()), [])              # 빈 trash 폴더를 남기지 않는다

    def test_folders_without_master_are_not_companies(self):
        (self.root / "templates").mkdir()
        self.legacy_company()
        self.assertEqual([c["id"] for c in companies(self.root)], ["기존업체"])

    def test_update_company_keeps_processes_in_use(self):
        pdir = self.legacy_company()
        update_company(pdir, {"name": "㈜기존(변경)", "business": "새 사업", "processes": "침지, 포장, 출하"})
        prj = Project.load(pdir / "project.json")
        self.assertEqual((prj.company, prj.processes), ("㈜기존(변경)", ["침지", "포장", "출하"]))
        ov = json.loads((pdir / "overrides.json").read_text(encoding="utf-8"))
        self.assertEqual((ov["company"], ov["business"]), ("㈜기존(변경)", "새 사업"))
        with self.assertRaises(WorkspaceError):                                  # 침지는 설비 수량에 쓰인다
            update_company(pdir, {"processes": "포장"})
        update_company(pdir, {"processes": "침지, 포장"})                         # 쓰이지 않는 출하는 뺄 수 있다
        self.assertEqual(list_backups(pdir)[0]["reason"], "고객사 정보 수정")

    def test_rename_process_follows_into_groups_and_layouts(self):
        """공정 이름을 바꾸면 수집 그룹의 공정과 HW 구성도 배치의 공정 틀 키도 바뀐다. 그룹이 쓰는 공정은 삭제할 수 없다
        (2026-12-04 기능 점검: 입고 → 입고R 로 바꾸자 그룹이 숨은 그룹이 되어 그림에서 빠지고 편집기 '저장'이 막혔다)."""
        pdir = self.legacy_company()
        update_company(pdir, {"processes": "침지, 포장, 입고"})
        col = {"groups": [{"id": "g1", "process": "입고", "targets": []}, {"id": "g2", "process": "포장", "targets": []}]}
        (pdir / "collection.json").write_text(json.dumps(col, ensure_ascii=False), encoding="utf-8")
        canvas = {"process": {"on": True, "boxes": {"pframe:입고": {"x": 1}, "pframe:입고 2": {"x": 2}, "loc:입고|창고": {"x": 3}}}}
        (pdir / "hw_canvas.json").write_text(json.dumps(canvas, ensure_ascii=False), encoding="utf-8")
        update_company(pdir, {"processes": "침지, 포장, 입고R", "renamed": {"입고": "입고R"}})
        from collection import load_collection
        got = load_collection(pdir)
        self.assertEqual([g["process"] for g in got["groups"]], ["입고R", "포장"])
        boxes = json.loads((pdir / "hw_canvas.json").read_text(encoding="utf-8"))["process"]["boxes"]
        # 이름이 다른 공정('입고 2')은 그대로. 설치 장소 상자의 옛 키(loc:)는 2026-12-04 부터 쓰지 않으므로 고치지 않는다(다음 저장 때 버려진다)
        self.assertEqual(sorted(boxes), ["loc:입고|창고", "pframe:입고 2", "pframe:입고R"])
        with self.assertRaises(WorkspaceError) as cm:                           # 그룹 g2 가 쓰는 포장은 지울 수 없다
            update_company(pdir, {"processes": "침지, 입고R"})
        self.assertIn("포장", str(cm.exception))

    def test_process_only_in_old_zone_can_be_removed(self):
        """공정 구역 기능을 없앴으므로, 화면에 보이지 않는 이전 판 구역의 공정 때문에 공정을 못 빼는 일이 없어야 한다."""
        pdir = self.legacy_company()
        save_layout(pdir, {"drawing": "drawing.png", "zones": [{"process": "포장", "x": 0, "y": 0, "w": 50, "h": 50}],
                           "items": [{"eq": "col", "kind": "new", "x": 10, "y": 10}]})
        update_company(pdir, {"processes": "침지"})
        self.assertEqual(Project.load(pdir / "project.json").processes, ["침지"])
        app = App(pdir)                                                         # 구역이 남은 배치도 그대로 저장된다
        self.assertTrue(app.save_layout(load_layout(pdir))["ok"])
        self.assertEqual(load_layout(pdir)["zones"][0]["process"], "포장")


class TestCompanyGroups(_Root):
    """고객사 그룹(2026-11-27 사용자 요청: 고객사끼리 자율적으로 묶는다). 작업 폴더의 company_groups.json."""

    def test_assign_rename_merge_ungroup(self):
        from workspace import company_groups, rename_company_group, set_company_group, ungroup_companies
        for n in ("가업체", "나업체", "다업체"):
            create_company(self.root, {"name": n, "business": "사업"})
        self.assertEqual(company_groups(self.root), [])
        set_company_group(self.root, "가업체", "2027 업종특화")
        set_company_group(self.root, "나업체", "2027업종특화")                    # 띄어쓰기만 다르면 같은 그룹
        set_company_group(self.root, "다업체", "시험")
        self.assertEqual(company_groups(self.root), [{"name": "2027 업종특화", "companies": ["가업체", "나업체"]},
                                                     {"name": "시험", "companies": ["다업체"]}])
        set_company_group(self.root, "다업체", "2027 업종특화")                   # 옮겨도 빈 그룹은 남는다(2026-11-30, 지우는 것은 그룹 풀기)
        self.assertEqual(company_groups(self.root)[1], {"name": "시험", "companies": []})
        ungroup_companies(self.root, "시험")
        self.assertEqual([g["name"] for g in company_groups(self.root)], ["2027 업종특화"])
        set_company_group(self.root, "나업체", "")                                # 빈 값이면 그룹에서 뺀다
        self.assertEqual(company_groups(self.root)[0]["companies"], ["가업체", "다업체"])
        set_company_group(self.root, "나업체", "제조AI")
        rename_company_group(self.root, "제조AI", "2027 업종특화")                # 같은 이름으로 바꾸면 합친다
        self.assertEqual(company_groups(self.root), [{"name": "2027 업종특화", "companies": ["가업체", "다업체", "나업체"]}])
        rename_company_group(self.root, "2027 업종특화", "2027")
        ungroup_companies(self.root, "2027")
        self.assertEqual(company_groups(self.root), [])
        for bad in (lambda: set_company_group(self.root, "없는업체", "가"), lambda: rename_company_group(self.root, "없음", "가"),
                    lambda: set_company_group(self.root, "가업체", "가" * 61), lambda: ungroup_companies(self.root, "없음")):
            with self.assertRaises(WorkspaceError):
                bad()

    def test_members_checked_in_one_go(self):
        """그룹의 고객사를 체크 상자로 한 번에 정한다(2026-11-27 사용자 요청). 다른 그룹에 있던 고객사는 옮겨 온다."""
        from workspace import company_groups, set_company_group, set_group_members, ungroup_companies
        for n in ("가업체", "나업체", "다업체", "라업체"):
            create_company(self.root, {"name": n, "business": "사업"})
        set_company_group(self.root, "가업체", "A")
        set_company_group(self.root, "나업체", "A")
        set_company_group(self.root, "다업체", "B")
        set_group_members(self.root, "A", ["나업체", "다업체", "라업체", "다업체"])   # 가 빼기, 다(B 에서 옮김)·라 넣기
        self.assertEqual(company_groups(self.root), [{"name": "A", "companies": ["나업체", "다업체", "라업체"]},
                                                     {"name": "B", "companies": []}])       # 빈 B 도 남는다
        set_group_members(self.root, "새 그룹", ["가업체"])                           # 없는 이름이면 만든다
        self.assertEqual([g["name"] for g in company_groups(self.root)], ["A", "B", "새 그룹"])
        set_group_members(self.root, "A", [])                                          # 비워도 그룹은 남는다
        self.assertEqual(company_groups(self.root)[0], {"name": "A", "companies": []})
        ungroup_companies(self.root, "A")
        ungroup_companies(self.root, "B")
        with self.assertRaises(WorkspaceError):
            set_group_members(self.root, "A", ["없는업체"])
        st = make_studio(self.root)
        self.assertTrue(st.company_group({"action": "members", "group": "새 그룹", "companies": ["가업체", "나업체"]})["ok"])
        self.assertEqual(st.workspace()["groups"], [{"name": "새 그룹", "companies": ["가업체", "나업체"]}])

    def test_create_group_first(self):
        """그룹을 먼저 만든다(2026-11-30 사용자 요청: 고객사 머리글의 등록에서 고객사·그룹 중 고른다). 고객사 없이도, 고른 고객사와 함께도."""
        from workspace import company_groups, create_group, set_company_group
        for n in ("가업체", "나업체"):
            create_company(self.root, {"name": n, "business": "사업"})
        set_company_group(self.root, "가업체", "기존")
        create_group(self.root, "빈 그룹")
        create_group(self.root, "새 그룹", ["가업체", "나업체"])                         # 가업체는 '기존'에서 옮긴다
        self.assertEqual(company_groups(self.root), [{"name": "기존", "companies": []}, {"name": "빈 그룹", "companies": []},
                                                     {"name": "새 그룹", "companies": ["가업체", "나업체"]}])
        for bad in (lambda: create_group(self.root, "빈그룹"), lambda: create_group(self.root, " "),
                    lambda: create_group(self.root, "다른 그룹", ["없는업체"])):
            with self.assertRaises(WorkspaceError):
                bad()
        st = make_studio(self.root)
        self.assertTrue(st.company_group({"action": "create", "group": "화면에서", "companies": []})["ok"])
        self.assertFalse(st.company_group({"action": "create", "group": "화면에서"})["ok"])
        self.assertEqual(st.workspace()["groups"][-1], {"name": "화면에서", "companies": []})

    def test_deleted_company_drops_out_and_screen_route(self):
        from workspace import company_groups, set_company_group
        self.legacy_company("가업체")
        self.legacy_company("나업체")
        set_company_group(self.root, "가업체", "묶음")
        set_company_group(self.root, "나업체", "묶음")
        delete_company(self.root, "가업체")
        self.assertEqual(company_groups(self.root), [{"name": "묶음", "companies": ["나업체"]}])
        st = make_studio(self.root)
        self.assertEqual(st.workspace()["groups"], [{"name": "묶음", "companies": ["나업체"]}])
        self.assertTrue(st.company_group({"action": "rename", "group": "묶음", "name": "새 묶음"})["ok"])
        self.assertFalse(st.company_group({"action": "assign", "company": "없음", "group": "가"})["ok"])
        self.assertFalse(st.company_group({"action": "없는작업"})["ok"])
        self.assertTrue(st.company_group({"action": "ungroup", "group": "새 묶음"})["ok"])
        self.assertEqual(st.workspace()["groups"], [])


class TestDrawings(_Root):
    def test_legacy_layout_is_drawing_one(self):
        pdir = self.legacy_company()
        self.assertEqual(list_drawings(pdir), [{"id": "d1", "name": "도면 1", "layout": "layout.json"}])
        self.assertFalse((pdir / "drawings.json").exists())                      # 읽기만 해서는 파일을 만들지 않는다

    def test_add_rename_move_delete(self):
        pdir = self.legacy_company()
        d2 = add_drawing(pdir, "2층", "평면.PNG", _png((300, 150)))
        self.assertEqual(d2, "d2")
        self.assertEqual([d["layout"] for d in list_drawings(pdir)], ["layout.json", "layouts/d2.json"])
        self.assertEqual(load_layout(pdir, "layouts/d2.json"), {"drawing": "drawings/d2.png", "zones": [], "items": []})
        self.assertTrue((pdir / "drawings" / "d2.png").exists())
        rename_drawing(pdir, d2, "2층 사무실")
        move_drawing(pdir, d2, -1)
        self.assertEqual([d["name"] for d in list_drawings(pdir)], ["2층 사무실", "도면 1"])
        move_drawing(pdir, d2, 5)                                                # 끝을 넘으면 맨 뒤
        self.assertEqual(list_drawings(pdir)[-1]["id"], d2)
        trash = delete_drawing(pdir, "d1")                                       # 첫 도면(layout.json)도 지울 수 있다
        self.assertEqual(sorted(p.name for p in trash.iterdir()), ["drawing.png", "layout.json"])
        self.assertFalse((pdir / "layout.json").exists())
        self.assertEqual([d["id"] for d in list_drawings(pdir)], [d2])
        for bad in (lambda: rename_drawing(pdir, "없음", "가"), lambda: rename_drawing(pdir, d2, ""),
                    lambda: add_drawing(pdir, "3층", "a.gif", _png()), lambda: add_drawing(pdir, "3층", "a.png", b"x")):
            with self.assertRaises(WorkspaceError):
                bad()

    def test_new_company_first_drawing_uses_layout_json(self):
        cid = create_company(self.root, {"name": "새업체", "processes": "입고"})
        did = add_drawing(self.root / cid, "1층", "a.png", _png())
        self.assertEqual(list_drawings(self.root / cid), [{"id": did, "name": "1층", "layout": "layout.json"}])
        self.assertEqual(load_layout(self.root / cid)["drawing"], "drawing.png")

    def test_quantities_are_summed_over_drawings(self):
        pdir = self.legacy_company()
        d2 = add_drawing(pdir, "2층", "a.png", _png())
        save_layout(pdir, {"drawing": "drawings/d2.png", "zones": [{"process": "침지", "x": 0, "y": 0, "w": 50, "h": 50}],
                           "items": [{"eq": "col", "kind": "new", "x": 5, "y": 5}]}, f"layouts/{d2}.json")
        prj = Project.load(pdir / "project.json")
        self.assertEqual(check_layout(prj, [ly for _, ly in layouts(pdir)]), [])      # 1층 1대 + 2층 1대 = 마스터 2대
        self.assertTrue(check_layout(prj, load_layout(pdir)))                    # 한 도면만 보면 1대가 모자란다

    def test_equipment_delete_and_backup_cover_all_drawings(self):
        pdir = self.legacy_company()
        d2 = add_drawing(pdir, "2층", "a.png", _png())
        f2 = f"layouts/{d2}.json"
        save_layout(pdir, {"drawing": "drawings/d2.png", "zones": [], "items": [{"eq": "col", "kind": "new", "x": 5, "y": 5}]}, f2)
        folder = backup_master(pdir, "시험")
        self.assertTrue((folder / f2).exists() and (folder / "drawings.json").exists())
        self.assertEqual(delete_equipment(pdir, "col"), 2)                      # 두 도면의 표시를 모두 지운다
        self.assertEqual([load_layout(pdir)["items"], load_layout(pdir, f2)["items"]], [[], []])
        done = restore_backup(pdir, list_backups(pdir)[0]["name"])              # 삭제 직전 사본
        self.assertIn(f2, done)
        self.assertEqual(len(load_layout(pdir, f2)["items"]), 1)


class TestPlans(_Root):
    def test_legacy_hwpx_files_are_versions(self):
        pdir = self.legacy_company()
        self.assertEqual([(p["id"], p["version"], p["file"]) for p in list_plans(pdir)],
                         [("p1", "plan_v4", "plan_v4.hwpx"), ("p2", "plan_v5", "plan_v5.hwpx")])
        self.assertEqual(plan_hwpx(pdir, "p2"), pdir / "plan_v5.hwpx")

    def test_add_update_delete_hwpx(self):
        pdir = self.legacy_company()
        plan = add_plan(pdir, "v6.0 협약변경", "사업계획서.hwpx", b"PK new", "메모")
        self.assertEqual((plan["id"], plan["status"], plan["file"], plan["source"]), ("p3", "ready", "plans/p3.hwpx", "사업계획서.hwpx"))
        self.assertEqual(len(list_plans(pdir)), 3)                               # 기존 문서도 목록에 남는다
        update_plan(pdir, "p3", {"version": "v6.1", "note": ""})
        self.assertEqual((list_plans(pdir)[-1]["version"], list_plans(pdir)[-1]["note"]), ("v6.1", ""))
        trash = delete_plan(pdir, "p3")
        self.assertEqual([p.name for p in trash.iterdir()], ["p3.hwpx"])
        self.assertEqual([p["id"] for p in list_plans(pdir)], ["p1", "p2"])
        for bad in (("v7", "a.docx", b"PK"), ("v7", "a.hwpx", b"no zip"), ("v7", "a.hwp", b"PK"), ("", "a.hwpx", b"PK")):
            with self.subTest(bad), self.assertRaises(WorkspaceError):
                add_plan(pdir, *bad)

    def test_hwp_is_converted_and_failure_is_kept(self):
        pdir = self.legacy_company()
        hwp = b"\xd0\xcf\x11\xe0 hwp"
        plan = add_plan(pdir, "v7", "원본.hwp", hwp)
        self.assertEqual(plan["status"], "converting")
        self.assertIsNone(plan_hwpx(pdir, plan["id"]))                          # 바꾸기 전에는 반영에 쓸 수 없다
        done = convert_plan(pdir, plan["id"], convert=lambda src, dst: dst.write_bytes(b"PK converted"))
        self.assertEqual((done["status"], done["file"]), ("ready", f"plans/{plan['id']}.hwpx"))
        self.assertEqual(plan_hwpx(pdir, plan["id"]).read_bytes(), b"PK converted")
        trash = delete_plan(pdir, plan["id"])                                    # 바꾼 .hwpx 와 원본 .hwp 를 함께 옮긴다
        self.assertEqual(sorted(p.suffix for p in trash.iterdir()), [".hwp", ".hwpx"])
        bad = add_plan(pdir, "v8", "b.hwp", hwp)

        def fail(src, dst):
            raise RuntimeError("한글 없음")
        done = convert_plan(pdir, bad["id"], convert=fail)
        self.assertEqual(done["status"], "error")
        self.assertIn("한글 없음", done["error"])


class TestStudio(_Root):
    def test_review_id_outside_folder_is_refused(self):
        """회귀(2026-12-02 전사 점검): 설비 부분 찾기의 사업계획서 id 에 ../ 나 한글을 넣으면 review 폴더 밖 경로를 만들거나 서버 오류(500)가
        났다. 없는 버전으로 알리고 그림은 없다고 한다."""
        app = make_studio(self.legacy_company("가업체")).app()
        for bad in ("../x", "..\\x", "한글"):
            r = app.review_get(bad)
            self.assertFalse(r["ok"], bad)
            self.assertIn("없는 사업계획서 버전", r["errors"][0])
            self.assertIsNone(app.review_image(bad, "b_f1.png"), bad)

    def test_company_folder_opens_its_workspace(self):
        pdir = self.legacy_company("가업체")
        self.legacy_company("나업체")
        st = make_studio(pdir)
        self.assertEqual((st.root, st.current), (self.root.resolve(), "가업체"))
        self.assertEqual(make_studio(self.root).current, "가업체")               # 작업 폴더면 첫 업체
        self.assertFalse(st.select("없음", None)["ok"])
        st.select("나업체", None)
        self.assertEqual(st.app().dir.name, "나업체")

    def test_delete_company_from_screen(self):
        self.legacy_company("가업체")
        self.legacy_company("나업체")
        st = make_studio(self.root)
        st.select("나업체", None)
        app = st.app()
        app._sync["state"] = "running"                                           # 문서 반영이 도는 중이면 지우지 않는다
        self.assertFalse(st.delete_company("나업체")["ok"])
        app._sync["state"] = "done"
        r = st.delete_company("나업체")
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["trash"].startswith("trash"))
        self.assertEqual((st.current, [c["id"] for c in st.workspace()["companies"]]), ("가업체", ["가업체"]))
        self.assertNotIn("나업체", st.apps)
        self.assertTrue(st.delete_company("가업체")["ok"])                       # 마지막 업체를 지우면 여는 업체가 없다
        self.assertIsNone(st.current)
        self.assertIsNone(st.app())
        with self.assertRaises(WorkspaceError):                                  # 화면에는 처리기가 오류 문장으로 돌려준다
            st.delete_company("없음")

    def test_each_window_saves_to_its_own_company(self):
        """회귀(2026-11-24, 2026-12-02): 서버의 '지금 고객사'가 하나뿐이어서 창 두 개가 서로 다른 고객사를 열면, 한 창의 저장이 다른
        고객사에 쓰이거나(티니호박 배치가 담꽃에 저장) 거부되고, 다른 고객사 상태를 받은 뒤 되돌리기를 하면 '기준정보에 없는 설비'
        오류가 났다. 요청마다 보낸 고객사·도면(머리글, 그림 주소는 co·dr)으로 처리한다(Studio.bind)."""
        import shutil
        import threading
        import urllib.request
        from layout_server import serve
        a = self.legacy_company("가업체")
        b = self.legacy_company("나업체")
        before_b = (b / "layout.json").read_bytes()
        srv = serve(str(self.root), 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        win_a = {"X-Company": urllib.parse.quote("가업체"), "X-Drawing": "d1"}

        def call(path, obj=None, headers=None):
            data = json.dumps(obj).encode("utf-8") if obj is not None else None
            req = urllib.request.Request(base + path, data=data, method="POST" if obj is not None else "GET",
                                         headers={"Content-Type": "application/json", **(headers or {})})
            try:
                with urllib.request.urlopen(req) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:                                  # 거부(409)도 본문에 이유가 있다
                with e:
                    return json.loads(e.read().decode("utf-8"))
        try:
            call("/api/select", {"company": "나업체"})                       # 다른 창(창 B)이 나업체를 열었다
            st = call("/api/state", headers=win_a)                               # 창 A 는 여전히 가업체를 받는다
            self.assertEqual(st["company_id"], "가업체")
            self.assertEqual(call("/api/state?co=" + urllib.parse.quote("가업체"))["company_id"], "가업체")   # 그림 주소 방식
            self.assertEqual(call("/api/state")["company_id"], "나업체")         # 고객사를 보내지 않으면 마지막으로 고른 고객사
            r = call("/api/layout", {"zones": [], "items": [{"eq": "col", "kind": "new", "x": 99, "y": 99}]}, win_a)
            self.assertTrue(r["ok"], r)                                          # 창 A 의 저장은 가업체에 된다
            self.assertEqual(json.loads((a / "layout.json").read_text(encoding="utf-8"))["items"][0]["x"], 99)
            self.assertEqual((b / "layout.json").read_bytes(), before_b)         # 나업체 배치는 그대로
            r = call("/api/layout", {"zones": [], "items": [{"eq": "col", "kind": "new", "x": 1, "y": 1}]},
                     {**win_a, "X-Drawing": "gone"})                       # 다른 창에서 지운 도면에는 쓰지 않는다
            self.assertFalse(r["ok"])
            self.assertIn("새로 고치십시오", r["errors"][0])
            self.assertNotIn("gone", call("/api/alive", headers=win_a))          # 있는 고객사는 알리지 않는다
            shutil.rmtree(a)                                                     # 다른 창에서 고객사를 지웠다
            # 화면이 1분마다 보내는 알림의 응답으로 낡은 창임을 안다(2026-12-04 기능 점검: 응답이 {"ok": true} 뿐이었다)
            self.assertIn("새로 고치십시오", call("/api/alive", headers=win_a)["gone"])
            r = call("/api/equipment/col", {"qty_new": {"침지": 5}}, win_a)
            self.assertFalse(r["ok"])
            self.assertIn("새로 고치십시오", r["errors"][0])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_second_server_on_same_port_is_refused(self):
        """회귀(2026-11-27): 윈도에서 같은 포트에 서버를 다시 띄우면 오류 없이 함께 붙어, 먼저 띄운 서버(고치기 전 코드)가 계속 응답했다.
        이미 쓰는 포트면 시작하지 않는다."""
        from layout_server import serve
        self.legacy_company("가업체")
        srv = serve(str(self.root), 0)
        try:
            with self.assertRaises(OSError):
                serve(str(self.root), srv.server_address[1]).server_close()
        finally:
            srv.server_close()

    def test_many_requests_at_once_are_not_refused(self):
        """회귀(2026-12-07): 받기를 기다리는 연결 칸이 5개(표준 라이브러리 기본값)라, 서버가 바쁜 사이 브라우저가 한꺼번에 보낸 요청 가운데
        칸을 넘은 것을 윈도가 거절해 화면에 "서버에 연결하지 못했습니다"가 떴다. 서버가 받지 못하는 동안(여기서는 serve_forever 를 돌리지
        않는다)에도 30개 연결이 모두 맺어져야 한다."""
        import socket
        from layout_server import serve
        self.legacy_company("가업체")
        srv = serve(str(self.root), 0)
        held = []
        try:
            for i in range(30):
                c = socket.socket()
                c.settimeout(5)
                held.append(c)
                try:
                    c.connect(("127.0.0.1", srv.server_address[1]))
                except OSError as e:
                    self.fail(f"{i + 1}번째 연결이 거절됨: {type(e).__name__}")
        finally:
            for c in held:
                c.close()
            srv.server_close()

    def test_request_closed_by_screen_is_not_answered_again(self):
        """회귀(2026-11-30): 화면이 HW 구성도 그림(/img/hw)을 새로 부르면 브라우저는 아직 받는 중인 앞 요청을 끊는다. 서버는 끊긴 연결에
        쓰다 난 오류(WinError 10053)를 화면에 알릴 오류로 보고 같은 연결에 500 응답을 다시 쓰다 또 실패해, 콘솔에 오류 기록을 남겼다.
        끊긴 연결에는 더 쓰지 않고 연결을 닫는다(모든 응답이 쓰는 _send 의 문제라 가벼운 주소로 확인한다)."""
        from types import SimpleNamespace

        from layout_server import make_handler

        class Gone:                                                              # 브라우저가 끊은 연결: 쓰면 오류가 난다
            def __init__(self, err):
                self.err, self.writes = err, 0

            def write(self, b):
                self.writes += 1
                raise self.err(10053, "연결이 중단되었습니다")

            def flush(self):
                pass

        self.legacy_company()
        handler = make_handler(make_studio(self.root))
        for err in (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            with self.subTest(err=err.__name__):
                h = handler.__new__(handler)                                     # 소켓 없이 처리기만 만든다
                h.wfile, h.close_connection = Gone(err), False
                h.server, h.headers = SimpleNamespace(server_address=("127.0.0.1", 8765)), {"Host": "127.0.0.1:8765"}   # 요청 주소 확인(_refuse)
                h.command, h.path, h.request_version = "GET", "/api/alive", "HTTP/1.1"
                h.requestline = "GET /api/alive HTTP/1.1"
                h.do_GET()                                                       # 고치기 전: 두 번째 쓰기의 오류가 밖으로 나왔다
                self.assertEqual(h.wfile.writes, 1)                              # 오류 응답을 다시 쓰지 않는다
                self.assertTrue(h.close_connection)                              # 끊긴 연결에서 다음 요청을 기다리지 않는다

    def test_connection_closed_before_request_is_read_is_not_logged(self):
        """회귀(2026-11-30): 서버가 요청 줄을 읽기 전에 브라우저가 끊으면 표준 라이브러리(handle_one_request)에서 WinError 10054 가 나
        콘솔에 오류 기록을 남겼다. 끊긴 연결은 기록하지 않고, 다른 오류는 그대로 기록한다."""
        import contextlib
        from layout_server import serve
        self.legacy_company()
        srv = serve(str(self.root), 0)
        try:
            for err, logged in ((ConnectionResetError, False), (ConnectionAbortedError, False), (BrokenPipeError, False),
                                (ValueError, True)):
                with self.subTest(err=err.__name__):
                    out = io.StringIO()
                    with contextlib.redirect_stderr(out):
                        try:
                            raise err("시험")
                        except err:                                              # 처리기 밖으로 나온 오류를 서버가 받는 자리
                            srv.handle_error(None, ("127.0.0.1", 0))
                    self.assertEqual("Traceback" in out.getvalue(), logged)
        finally:
            srv.server_close()

    def test_upload_limit_fits_real_plan_and_is_sent_to_screen(self):
        # 회귀(2026-11-20): 실제 수정사업계획서 .hwp 가 210,684,416바이트(약 201MB)로 한도 200MB 를 넘어 서버가 받지 않았고,
        # 화면은 끊긴 연결을 "서버에 연결하지 못했습니다"로 보였다. 한도를 늘리고 화면이 보내기 전에 크기를 확인하도록 한도를 알린다.
        from layout_server import MAX_UPLOAD
        self.assertGreater(MAX_UPLOAD, 210_684_416 * 2)                          # 실제 문서의 두 배 넘게 둔다
        st = make_studio(self.legacy_company())
        self.assertEqual(st.app().state()["max_upload"], MAX_UPLOAD)

    def test_layout_command_accepts_workspace_folder(self):
        # bpa.py layout <작업 폴더> 가 project.json 이 없다고 끝나지 않고 모든 업체를 담은 서버를 연다
        import bpa
        import layout_server
        from unittest import mock
        self.legacy_company("가업체")
        self.legacy_company("나업체")
        opened = []

        class FakeServer:
            def serve_forever(self):
                pass

        def fake_serve(folder, port):
            opened.append(make_studio(folder))
            return FakeServer()
        with mock.patch.object(layout_server, "serve", fake_serve), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(bpa.main(["layout", str(self.root)]), 0)
            with self.assertRaises(SystemExit):
                bpa.main(["layout", str(self.root / "없는 폴더")])
        self.assertEqual(opened[0].root, self.root.resolve())
        self.assertEqual([c["id"] for c in opened[0].workspace()["companies"]], ["가업체", "나업체"])

    def test_state_and_layout_follow_the_selected_drawing(self):
        pdir = self.legacy_company()
        st = make_studio(self.root)
        app = st.app()
        r = st.drawing_action(app, None, "add", {"name": "2층"}, "a.png", _png((300, 150)))
        self.assertEqual(app.drawing_id, r["id"])
        s = app.state()
        self.assertEqual((s["drawing_name"], s["drawing"], s["layout"]["items"]), ("2층", {"w": 300, "h": 150}, []))
        self.assertEqual(s["placed_elsewhere"], {"col": {"new": 1, "existing": 0}})
        self.assertEqual([d["name"] for d in s["drawings"]], ["도면 1", "2층"])
        self.assertEqual([p["version"] for p in s["plans"]], ["plan_v4", "plan_v5"])
        self.assertTrue(app.save_layout({"zones": [], "items": [{"eq": "col", "kind": "new", "x": 1, "y": 1}]})["ok"])
        self.assertEqual(len(load_layout(pdir, f"layouts/{r['id']}.json")["items"]), 1)
        self.assertEqual(len(load_layout(pdir)["items"]), 1)                    # 첫 도면은 그대로
        self.assertEqual(app.out_name(), f"layout_{r['id']}.png")
        self.assertTrue(app.render()["ok"])
        self.assertTrue((pdir / f"layout_{r['id']}.png").exists())
        st.select(None, "d1")
        self.assertEqual((app.state()["drawing_name"], app.out_name()), ("도면 1", "layout.png"))
        st.drawing_action(app, "d1", "delete", {})
        self.assertEqual(app.state()["drawing_name"], "2층")                    # 지운 도면을 보고 있었으면 첫 도면으로

    def test_company_without_drawing(self):
        st = make_studio(self.root)
        self.assertIsNone(st.app())
        cid = st.create_company({"name": "새업체", "processes": "입고"})["id"]
        app = st.app()
        self.assertEqual((st.current, app.state()["drawing"], app.state()["drawings"]), (cid, None, []))
        self.assertFalse(app.save_layout({"zones": [], "items": []})["ok"])
        r = app.upload_drawing("a.png", _png())                                  # 도면이 없으면 "도면1"을 만든다(기본 이름 "도면N", 2026-12-02)
        self.assertTrue(r["ok"])
        self.assertEqual([d["name"] for d in app.state()["drawings"]], ["도면1"])
        self.assertFalse(app.start_sync("p1", False, False)["ok"])               # 등록한 사업계획서가 없다

    def test_hwp_upload_starts_conversion(self):
        import threading
        import workspace
        self.legacy_company()
        st = make_studio(self.root)
        done = threading.Event()
        real = workspace.convert_plan

        def fake(pdir, pid, convert=None, lock=None):
            real(pdir, pid, convert=lambda s, d: d.write_bytes(b"PK"), lock=lock)
            done.set()
        import layout_server
        layout_server.convert_plan = fake
        try:
            r = st.add_plan(st.app(), "v9", "", "c.hwp", b"\xd0\xcf\x11\xe0 hwp")
            self.assertEqual(r["status"], "converting")
            self.assertTrue(done.wait(10))
        finally:
            layout_server.convert_plan = real
        self.assertEqual(next(p for p in list_plans(st.app().dir) if p["id"] == r["id"])["status"], "ready")


@unittest.skipUnless((SAMPLES / "pulip" / "plan_v5.hwpx").exists() and (SAMPLES / "pulip" / "project_fixture.json").exists(),
                     "samples/pulip 에 문서와 고정 마스터가 있어야 합니다")
class TestMultiDrawingSync(unittest.TestCase):
    """도면이 둘이면 2.3 의 그림을 도면 순서대로 하나씩 쓴다. 풀잎라인 2.3 에는 그림 자리가 하나(나머지는 범례)뿐이다."""

    def test_second_drawing_without_a_picture_slot_is_reported_and_legend_is_kept(self):
        from hwpx_doc import HwpxDoc
        from sync_run import run_sync
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            shutil.copy2(SAMPLES / "pulip" / "project_fixture.json", pdir / "project.json")
            (pdir / "drawing.png").write_bytes(_png((400, 300)))
            items = [{"eq": "data_collector", "kind": "new", "x": 50, "y": 50}]
            save_layout(pdir, {"drawing": "drawing.png", "zones": [], "items": items})
            d2 = add_drawing(pdir, "2층", "b.png", _png((400, 300)))
            save_layout(pdir, {"drawing": "drawings/d2.png", "zones": [], "items": items}, f"layouts/{d2}.json")
            r = run_sync(pdir, SAMPLES / "pulip" / "plan_v5.hwpx", pdir / "out" / "결과.hwpx", no_collect=True)
            doc = HwpxDoc(str(r["files"]["hwpx"]))
            src = HwpxDoc(str(SAMPLES / "pulip" / "plan_v5.hwpx"))
        notes = " ".join(r["notes"])
        self.assertIn("'도면 1' 도면", notes)
        self.assertIn("'2층' 도면의 설치 위치도를 넣지 못했습니다", notes)
        self.assertIsNotNone(doc.find_picture("bpa:layout"))
        self.assertIsNone(doc.find_picture("bpa:layout#2"))
        legend = doc.find_picture("bpa:legend")
        self.assertIsNotNone(legend)
        self.assertNotEqual(doc.data[legend[2]], src.data[doc.find_picture("bpa:layout")[2]])   # 범례 자리에 위치도를 넣지 않았다

    def test_section_pictures_stop_at_next_heading_and_skip_tagged(self):
        from hwpx_doc import HwpxDoc, set_picture_tag
        doc = HwpxDoc(str(SAMPLES / "pulip" / "plan_v5.hwpx"))
        sec = doc.pictures_in_section("주요 장비 설치 위치도")
        self.assertEqual(len(sec), 2)                                            # 설치 위치도와 범례(다음 절의 그림은 넣지 않는다)
        self.assertEqual(doc.slot_picture("bpa:layout", "주요 장비 설치 위치도", 0)[1], sec[0][1])
        set_picture_tag(sec[1][0], "bpa:legend")
        set_picture_tag(sec[0][0], "bpa:layout")
        self.assertIsNone(doc.slot_picture("bpa:layout", "주요 장비 설치 위치도", 1))   # 범례는 두 번째 자리로 쓰지 않는다


class TestRequestOrigin(unittest.TestCase):
    """회귀(2026-12-02 전사 점검): 서버가 요청 주소(Host)·출처(Origin)를 보지 않아, 도구를 켠 채 다른 사이트를 열면 그 사이트가 쓰기
    요청을 보낼 수 있었고 DNS 재바인딩이면 응답도 읽혔다. 이 PC 주소만, 쓰기는 같은 출처만 받는다(layout_server Handler._refuse)."""

    def setUp(self):
        import tempfile
        import threading
        from http.server import ThreadingHTTPServer
        from layout_server import Studio, make_handler
        self._tmp = tempfile.TemporaryDirectory()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Studio(self._tmp.name)))
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self._tmp.cleanup()

    def status(self, method, path, headers):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest(method, path, skip_host=True)
        for k, v in headers.items():
            c.putheader(k, v)
        body = b"{}" if method == "POST" else b""
        c.putheader("Content-Length", str(len(body)))
        c.endheaders(body)
        res = c.getresponse()
        res.read()
        return res.status

    def test_host_and_origin(self):
        import os
        me = f"127.0.0.1:{self.port}"
        self.assertNotEqual(self.status("GET", "/api/workspace", {"Host": me}), 403)
        self.assertNotEqual(self.status("GET", "/api/workspace", {"Host": f"localhost:{self.port}"}), 403)
        self.assertEqual(self.status("GET", "/api/workspace", {"Host": "evil.example"}), 403)          # DNS 재바인딩
        self.assertEqual(self.status("GET", "/api/workspace", {"Host": "127.0.0.1:1"}), 403)           # 다른 포트
        post = "/api/none"                  # 쓰기 요청의 출처는 주소를 찾기 전에 본다(없는 주소도 같다)
        self.assertNotEqual(self.status("POST", post, {"Host": me}), 403)                               # 출처 없는 도구·시험
        self.assertNotEqual(self.status("POST", post, {"Host": me, "Origin": "http://" + me}), 403)     # 화면(같은 출처)
        self.assertEqual(self.status("POST", post, {"Host": me, "Origin": "http://evil.example"}), 403)
        self.assertEqual(self.status("POST", post, {"Host": me, "Origin": "null"}), 403)
        self.assertEqual(self.status("POST", post, {"Host": me, "Sec-Fetch-Site": "cross-site"}), 403)
        os.environ["BPA_ALLOWED_HOSTS"] = "plan.example.com"                                             # 서버에 올릴 때 더하는 주소
        try:
            self.assertNotEqual(self.status("GET", "/api/workspace", {"Host": "plan.example.com"}), 403)
            self.assertNotEqual(self.status("POST", post, {"Host": "plan.example.com", "Origin": "http://plan.example.com"}), 403)
            self.assertNotEqual(self.status("POST", post, {"Host": "plan.example.com", "Origin": "https://plan.example.com"}), 403)
            self.assertEqual(self.status("POST", post, {"Host": "plan.example.com", "Origin": "https://evil.example"}), 403)
        finally:
            del os.environ["BPA_ALLOWED_HOSTS"]


if __name__ == "__main__":
    unittest.main()
