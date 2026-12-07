"""설치 위치도 배치 화면을 실제 브라우저에서 점검한다.

Node 22 이상과 Chrome 또는 Edge 가 있어야 한다(없으면 건너뛴다). 설치된 브라우저마다 실행한다.
프로젝트 폴더는 임시로 만든 것을 쓴다(샘플 폴더는 바꾸지 않는다).
실행: python -m unittest test_ui   (poc 폴더에서)
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from layout_server import serve

HERE = Path(__file__).resolve().parent
SAMPLE = HERE.parent / "samples" / "pulip"
BROWSERS = {"Chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
            "Edge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                     r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]}
CHECKS = ["drag_does_not_reload_images", "old_anchor_data_upgraded", "undo_redo_keys",
          "undo_redo_buttons_and_delete", "equipment_list_on_right", "left_drawer_fold", "narrow_auto_fold", "layout_select_all_delete", "equipment_cards", "equipment_table_locations", "equipment_table_fast_typing", "stale_tab_notice", "equipment_full_frozen_after_scroll", "equipment_table_typing_keys_wheel", "collection_upper_edit", "mini_bar_groups", "check_goto", "progress_bar", "straight_leader_rebends", "drag_reorder_by_grip",
          "location_names_from_drawing", "popup_drag_by_header", "dialog_resize_remember", "col_before_after", "note_free_memo", "hw_run_overlap", "hw_canvas_edit", "place_by_room_names", "drop_from_list",
          "click_to_place_from_list", "real_mouse_drag_from_list", "selected_equipment_marked_in_list", "zoom_wheel_and_buttons",
          "pan_by_dragging_empty_area", "band_select_items_and_elements", "multi_select_copy_paste_nudge_align", "photo_style_cards_at_position", "number_dots_only_and_size", "place_on_background", "place_outside_drawing", "card_style_anchor_and_bends",
          "save_failure_notice_and_retry", "flush_save_only_when_changed", "load_drops_missing_selection", "save_button_busy", "equipment_quote_quantity", "equipment_add_edit_image_delete",
          "manage_restore_equipment_and_backup", "color_dialog", "elements_and_margin_wysiwyg", "drawing_replace_rescale",
          "sync_result_choices", "sync_document", "collection_dialog_without_collect_view", "collection_dialog_pickers", "hw_board_drag_undo_auto", "hw_parts_separate", "hw_build_mode_slots", "collect_tab_drag_undo_render", "collect_tab_moves_equipment", "collect_tab_zone_circle", "collection_dialog_highlight", "company_business_forms", "legend_numbering_dialog", "workspace_companies_plans_drawings",
          "workspace_fold_sections", "company_find_and_groups", "sync_funding", "equipment_full_map_locations", "equipment_dialog_location_map", "equipment_save_reduces_location", "hw_reload_once", "hw_qty_left_upper_rename", "drawing_views_in_tree", "file_drag_and_drop", "quote_upload_rebuild",
          "equipment_number_edit", "upload_size_limit", "equipment_presets_pick", "equipment_library_pick",
          "leader_dash_on_one_line", "leader_click_selects_item", "dwell_snap_align", "leader_shape_select", "stage_centered", "dialog_drag_by_header", "plan_review_dialog", "figure_image_files", "ppt_reimport_and_versions", "plan_import_dialog", "program_exit", "claude_login",
          "dialog_escape_close_confirm", "buttons_after_empty_or_failure",          # 2026-12-02 전사 점검 3단계(화면 결함)
          "equipment_full_size_paging",                                               # 2026-12-02 설비 표 창 크기·쪽 넘기기
          # 점검 목록에서 빠져 있던 셋(2026-12-02 전사 점검: 11-27·11-30 에 생긴 뒤 판정되지 않아 실패해도 통과했다)
          "std_dialog", "slanted_leader_reroutes", "office_attach", "office_instances", "hw_frame_goal", "hw_line_looks"]
DOC = "plan_v5.hwpx"            # 문서 반영 점검에 쓰는 문서(없으면 그 점검은 안내 문구만 확인한다)
# 시험용 배치. 샘플 폴더의 layout.json 은 사용자가 화면에서 바꾸므로 쓰지 않는다. 도면도 고정 크기로 새로 만든다.
DRAWING_SIZE = (825, 535)
LAYOUT = {"drawing": "drawing.png",
          "zones": [{"process": "포장", "x": 12, "y": 160, "w": 345, "h": 312},
                    {"process": "침지", "x": 455, "y": 228, "w": 92, "h": 126}],
          # 0번은 이전 판의 위치점(ax, ay)을 가진 자료다. 읽을 때 설치 위치 (250, 400), 카드 (548, 37)로 바뀐다(old_anchor_data_upgraded).
          "items": [{"eq": "bean_feeder", "kind": "existing", "x": 548, "y": 37, "ax": 250, "ay": 400},
                    {"eq": "texture_analyzer", "kind": "new", "x": 660, "y": 60},
                    {"eq": "control_monitor", "kind": "new", "x": 720, "y": 60},
                    {"eq": "tablet_pc", "kind": "new", "x": 780, "y": 60},
                    {"eq": "data_collector", "kind": "new", "x": 584, "y": 108}]}


def _browsers() -> dict[str, str]:
    """설치된 브라우저 {이름: 실행 파일}."""
    return {name: next(p for p in paths if Path(p).exists()) for name, paths in BROWSERS.items()
            if any(Path(p).exists() for p in paths)}


def _node_ok() -> bool:
    node = shutil.which("node")
    if not node:
        return False
    out = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    return out.split(".")[0].isdigit() and int(out.split(".")[0]) >= 22


def make_project(pdir: Path, with_doc: bool = True) -> Path:
    """임시 프로젝트 폴더를 만든다. 시험 자료 폴더(2배 크기 도면)를 돌려준다."""
    from PIL import Image, ImageDraw
    pdir.mkdir(parents=True)
    # 샘플의 project.json 은 배치 화면에서 바뀌므로 고정본(project_fixture.json)을 쓴다.
    shutil.copy2(SAMPLE / "project_fixture.json", pdir / "project.json")
    ov = json.loads((SAMPLE / "overrides.json").read_text(encoding="utf-8"))
    for key in ("added", "removed", "removed_detail", "new_color", "existing_color"):
        ov.pop(key, None)
    (pdir / "overrides.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
    for q in ov.get("quotes", []):                        # 견적서 수량 표시 점검에 쓴다
        if (SAMPLE / q["file"]).exists():
            shutil.copy2(SAMPLE / q["file"], pdir / q["file"])
    if with_doc and (SAMPLE / DOC).exists():
        shutil.copy2(SAMPLE / DOC, pdir / DOC)
    im = Image.new("RGB", DRAWING_SIZE, "white")
    d = ImageDraw.Draw(im)
    d.rectangle([10, 150, 360, 480], outline="#404040", width=2)
    d.rectangle([450, 220, 660, 390], outline="#404040", width=2)
    im.save(pdir / "drawing.png")
    fx = pdir.parent / "fixtures"
    fx.mkdir()
    im.resize((DRAWING_SIZE[0] * 2, DRAWING_SIZE[1] * 2)).save(fx / "drawing2.png")
    if (SAMPLE / DOC).exists():                           # 사업계획서 등록 점검에 쓴다
        shutil.copy2(SAMPLE / DOC, fx / DOC)
    _quote_fixtures(fx)
    (pdir / "layout.json").write_text(json.dumps(LAYOUT, ensure_ascii=False), encoding="utf-8")
    if with_doc and (SAMPLE / DOC).exists():
        seed_review(pdir)
    seed_rooms(pdir)
    return fx


ROOM_LABELS = ([150, 300, 220, 320], [520, 290, 600, 310])   # 시험 도면의 두 사각형(방) 안의 장소 이름 자리


def room_rows(cols: list[str], k: float = 1) -> list[dict]:
    """시험 도면의 두 방(ROOM_LABELS)을 Claude 로 읽은 결과와 같은 꼴로. k: 그림 배율(2배 도면은 2)."""
    names = [c for c in ("침지", "포장") if c in cols] or cols[:2]      # 고정본의 수량은 침지에 있다
    return [{"text": name, "box": [round(v * k) for v in box], "match": name} for name, box in zip(names, ROOM_LABELS)]


def seed_rooms(pdir: Path) -> None:
    """장소로 놓기 점검용: 시험 도면을 Claude 로 읽은 결과(rooms.json)를 미리 넣는다. 점검은 실제 Claude 를 부르지 않는다."""
    from equipment import Project
    from room_find import ROOMS_FILE, drawing_key
    cols = Project.load(pdir / "project.json").columns
    entry = {"size": list(DRAWING_SIZE), "rooms": room_rows(cols), "names": cols, "at": "2026-11-25 00:00:00"}
    (pdir / ROOMS_FILE).write_text(json.dumps({drawing_key(pdir / "drawing.png"): entry}, ensure_ascii=False), encoding="utf-8")


def fake_rooms(path, names, progress=None) -> list[dict]:
    """화면 점검에서 실제 Claude 대신 끼우는 장소 찾기(App.rooms_runner). 도면을 올리면 장소를 읽어 두므로(2026-12-02 사용자 결정)
    점검이 올리는 2배 도면(drawing2.png)도 이것으로 읽는다. 그림 크기에 맞춰 시험 도면의 두 방을 돌려준다."""
    from PIL import Image as _Image
    with _Image.open(path) as im:
        k = im.width / DRAWING_SIZE[0]
    return room_rows(list(names), k)


def _quote_fixtures(fx: Path) -> None:
    """견적서 창 점검용(quote_upload_rebuild): 견적서(머리글 없는 표지 시트 + 본견적 시트 품목 2개)와 설비규격(BPA_CATALOG)."""
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.title = "표지"
    wb.active.append(["H/W 견적서"])
    ws = wb.create_sheet("HW본견적")
    ws.append(["순번", "모델명(품명)", "내용(사양)", "단가", "수량", "단위", "금액"])
    ws.append([1, "산업용 PDA", "안드로이드", 500000, 1, "ea", 500000])
    ws.append([2, "데이터 수집장치(Q-1)", "게이트웨이", 1000, 2, "ea", 2000])
    ws.append(["합계"])
    wb.save(fx / "quote_test.xlsx")
    cat = openpyxl.Workbook()
    cat.active.append(["구분", "설비명"])
    cat.active.append(["키오스크", "산업용 PDA"])
    cat.save(fx / "catalog.xlsx")


def seed_review(pdir: Path, pid: str = "p1") -> None:
    """설비 부분 찾기 창 점검용 결과(실제 Claude API 는 부르지 않는다): 찾은 곳 2개, 고친 결과 미리 보기 1개."""
    from PIL import Image
    cap = pdir / "review" / pid
    cap.mkdir(parents=True)
    for name in ("b_f1", "b_f2", "a_f1"):
        Image.new("RGB", (400, 120), "white").save(cap / f"{name}.png")
    (pdir / "out").mkdir(exist_ok=True)
    shutil.copy2(SAMPLE / DOC, pdir / "out" / "v5_검토반영.hwpx")
    base = {"printed_page": "23", "kind": "table", "quote": "도입예정 장비", "region": [], "before": "", "after": "",
            "confidence": "high", "found": "글자", "pdf_page": 23}
    rev = {"at": "2026-11-20 09:00:00", "model": "claude-opus-5-5", "pdf": "p1.pdf", "summary": "시험 결과", "usage": {},
           "cost_usd": 1.0,
           "findings": [{**base, "id": "f1", "page": 23, "section": "2.2 도입예정 장비 세부내역", "topic": "도입 예정 장비 표",
                         "owner": "설비", "relation": "tool_item", "tool_item": "tables", "issue": "문서: 3대, 기준정보: 2대"},
                        {**base, "id": "f2", "page": 40, "section": "2.5 AI 시스템", "topic": "AI 구성도", "kind": "picture",
                         "owner": "다른 담당", "relation": "needs_rewrite", "tool_item": "none", "issue": "투입기 그림"}],
           "preview": {"at": "2026-11-20 09:05:00", "ids": ["f1"], "only": ["tables"], "hwpx": "v5_검토반영.hwpx",
                       "pdf": "v5_검토반영.pdf", "report": "", "changes": [], "notes": ["시험 알림"],
                       "pairs": [{"id": "f1", "topic": "도입 예정 장비 표", "section": "2.2 도입예정 장비 세부내역",
                                  "before_page": 23, "after_page": 23, "after_found": "글자"}]}}
    (pdir / "review" / f"{pid}.json").write_text(json.dumps(rev, ensure_ascii=False), encoding="utf-8")


def run_checks(browser: str, tmp: Path, shot: str | None = None, only: str | None = None) -> dict:
    """임시 프로젝트로 서버를 띄우고 브라우저 점검을 실행한다. {점검 이름: {"ok", "detail"}} 를 돌려준다.
    only: 쉼표로 이은 점검 이름(그 점검만, 고칠 때 빨리 다시 본다)."""
    pdir = tmp / "pulip"
    fx = make_project(pdir)
    lib = tmp / "library"                                 # 라이브러리 사진 고르기 점검용(library.py, BPA_LIBRARY_DIR)
    from PIL import Image as _Image
    (lib / "데이터 수집장치").mkdir(parents=True)
    _Image.new("RGB", (60, 40), "#3060c0").save(lib / "데이터 수집장치" / "1.png")
    _Image.new("RGB", (60, 40), "#808080").save(lib / "PLC.png")
    old_lib, old_cat = os.environ.get("BPA_LIBRARY_DIR"), os.environ.get("BPA_CATALOG")
    old_biz = {k: os.environ.get(k) for k in ("BPA_BIZ_DIR", "BPA_BIZ_YEARS", "BPA_NAS_SAVE_DIR", "BPA_NAS_SETTINGS", "BPA_DOWNLOAD_DIR")}
    (tmp / "nas_save").mkdir()                            # 결과물 저장 점검(nas_store.py): 실제 NAS·다운로드 폴더 대신 임시 폴더
    (tmp / "pc_down").mkdir()
    os.environ["BPA_NAS_SAVE_DIR"], os.environ["BPA_DOWNLOAD_DIR"] = str(tmp / "nas_save"), str(tmp / "pc_down")
    os.environ["BPA_NAS_SETTINGS"] = str(tmp / "nas.json")   # 화면에서 바꾼 경로(사용자 설정)가 시험의 경로를 바꾸지 않게 한다
    from test_biz_forms import make_nas                   # 고객사 등록 창의 사업명 고르기: 실제 NAS 대신 같은 구조의 임시 폴더
    make_nas(tmp / "nas")
    os.environ["BPA_BIZ_DIR"], os.environ["BPA_BIZ_YEARS"] = str(tmp / "nas"), "2026,2027"
    import biz_forms
    biz_forms._cache.clear()
    os.environ["BPA_LIBRARY_DIR"] = str(lib)
    os.environ["BPA_CATALOG"] = str(fx / "catalog.xlsx")   # 견적서로 기준정보 다시 만들기 점검(master_edit.catalog_file)
    import ui_build
    ui_build.ensure_built()   # 화면(poc/ui)을 먼저 빌드한다. 첫 화면 요청에서 빌드하면 점검의 첫 기다림 시간을 넘을 수 있다
    srv = serve(str(pdir), 0)
    srv.studio.rooms_runner = fake_rooms                 # 도면을 올리면 장소를 읽는다. 실제 Claude 는 부르지 않는다
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        cmd = [shutil.which("node"), str(HERE / "ui_check.mjs"), f"http://127.0.0.1:{srv.server_address[1]}/", browser,
               f"--fixtures={fx}"] + ([f"--shot={shot}"] if shot else []) + ([f"--only={only}"] if only else [])
        run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=600)
        lines = run.stdout.strip().splitlines()
        return json.loads(lines[-1]) if lines else {"__run": {"ok": False, "detail": run.stderr[-500:]}}
    finally:
        srv.shutdown()
        srv.server_close()
        biz_forms._cache.clear()
        for key, old in (("BPA_LIBRARY_DIR", old_lib), ("BPA_CATALOG", old_cat), *old_biz.items()):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old


@unittest.skipUnless(_node_ok() and _browsers() and (SAMPLE / "project_fixture.json").exists(),
                     "Node 22 이상, Chrome/Edge, samples/pulip 이 있어야 합니다")
class TestLayoutUi(unittest.TestCase):
    """설치된 Chromium 계열 브라우저(Chrome, Edge)마다 같은 점검을 실행한다."""

    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for name, path in _browsers().items():
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                cls.results[name] = run_checks(path, Path(tmp))

    def test_browser_run(self):
        for name, results in self.results.items():
            with self.subTest(name):
                self.assertNotIn("__run", results, results.get("__run"))
                # ui_check.mjs 의 점검은 모두 CHECKS 에 있어야 판정된다(2026-12-02 전사 점검: 셋이 빠져 실패해도 통과했다)
                self.assertEqual(sorted(set(results) - set(CHECKS)), [], "CHECKS 에 없는 점검")

    def test_checks(self):
        for name, results in self.results.items():
            for check in CHECKS:
                with self.subTest(browser=name, check=check):
                    r = results.get(check, {"ok": False, "detail": "점검이 실행되지 않았습니다"})
                    self.assertTrue(r["ok"], r["detail"])


if __name__ == "__main__":
    unittest.main()
