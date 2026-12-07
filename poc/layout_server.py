"""설치 위치도 배치 도구의 로컬 서버(추가 설치 없이 Python 기본 기능만 사용).

사용: python layout_server.py <작업 폴더 또는 업체 폴더> [포트(기본 8765)]
브라우저에서 http://127.0.0.1:8765 를 연다. 이 PC 에서만 접속할 수 있다(127.0.0.1 에만 연다).

작업 폴더 아래의 업체 폴더(project.json 이 있는 하위 폴더)를 업체로 본다. 업체 폴더를 주면 그 상위 폴더를 작업 폴더로 하고
그 업체를 먼저 연다. 업체별 기능은 요청이 보낸 업체·도면(머리글 X-Company·X-Drawing 또는 주소의 co·dr, Studio.bind)에 하고,
보내지 않은 요청은 마지막으로 고른 업체(Studio.current)와 그 업체의 도면(App.drawing_id)에 한다.
업체 폴더의 파일: project.json(설비 마스터), overrides.json(보충 입력), drawings.json(도면 목록), layout.json·layouts/*.json(배치),
drawing.*·drawings/*(도면), collection.json(수집 구성), hw_layout.json·collect_layout.json(HW 구성도·데이터 집계 포인트 위치 조정),
images/(설비 그림), plans.json·plans/(사업계획서 버전), layout*.png·collect*.png·hw.png(만든 그림), out/(문서 반영 결과),
backup/(마스터 사본), trash/(지운 도면·사업계획서). 데이터 집계 포인트는 docs/collect_point_plan.md 7장을 본다.
주소 목록과 설계는 docs/layout_tool.md, 업체·도면·사업계획서는 docs/workspace.md, 수집 구성은 docs/collection.md 를 본다.
"""
from __future__ import annotations

import copy
import io
import json
import mimetypes
import os
import re
import sys
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from PIL import Image

import figure_upload
import ui_build
from collection import (CollectionError, check_collection, collection_rev, free_names, group_label, load_collection, missing_parts,
                        save_input, set_picture)
from diagrams import render_hw
from equipment import EXISTING_COLORS, NEW_COLORS, Project, import_quote, plan_notes, project_colors, zero_price_notes
from hwpx_doc import norm
from layout import (ELEMENT_SCALE, card_size, check_layout, draw_element, element_boxes,
                    canvas_bounds, elements_of, load_layout, margins, render_layout, save_layout, style_of,
                    drop_anchors, drop_collect_view, validate_layout)
from legend import LEGEND_DEFAULTS, in_legend, legend_items, legend_style, render_legend
from workspace import (WorkspaceError, add_drawing, add_plan, companies, company_groups, convert_plan, create_company, delete_company,
                       create_group, rename_company_group, set_company_group, set_group_members, ungroup_companies,
                       delete_drawing, delete_plan, find_drawing, find_plan, layouts, list_drawings, list_plans, move_drawing, plan_hwpx,
                       set_drawing_pos,
                       rename_drawing, save_drawing_image, update_company, update_plan)
from history import BIG_LAYOUT, read as read_history, record, set_window, who
from master_edit import (MasterError, QuoteExists, add_equipment, add_quote, backup_master, catalog_file, collect_images,
                         delete_equipment, external_images, group_choices, is_manual, list_backups, list_quotes, list_removed, rebuild_master,
                         remove_quote, restore_backup, restore_equipment, save_master, set_equipment_image, set_legend,
                         set_quote_sheet, update_equipment)

# 화면(poc/ui, Vue)과 서버가 주고받는 자료의 판. 둘 중 하나만 바뀌면 화면이 "서버를 다시 실행하라"고 알린다.
# 자료 형식이나 주소를 바꾸면 이 값과 화면의 API_VERSION(ui/src/legacy/01_state.js)을 함께 올린다.
API_VERSION = 52
# '틀 아래' 기기를 끌어 놓을 때 붙일 곳을 그대로 두는 거리(그림 좌표): 놓은 상자 위쪽이 틀 아래에서 이만큼 안. 더 멀거나 틀 옆이면 붙일 곳을 뗀다.
# 2026-12-01 사용자 지적: '그룹 2(틀 아래)' 기기를 멀리 옮겨도 그대로 '틀 아래'로 남아 실제 그림과 달랐다. 기본 틀 아래 여백(hw_diagram.BELOW_GAP 90)의 두 배.
# ui/src/legacy/26_hw_zones.js 의 hwDropMay 와 같다
BELOW_NEAR = 180
# 올리는 파일 한도. 사업계획서는 50MB 안팎이 많지만 그림이 많은 .hwp 는 200MB 를 넘는다(실제 문서 약 201MB, 2026-11-20).
# 화면이 보내기 전에 같은 값으로 크기를 확인한다(state 의 max_upload). 한도를 넘으면 서버는 받지 않고 413 을 돌려준다.
MAX_UPLOAD = 500 * 1024 * 1024
OUT_DIR = "out"                                  # 문서 반영 결과를 두는 폴더(프로젝트 폴더 아래)
TEMPLATE_NAME = "change_table_template.hwpx"     # 수정전후 대비표 양식. 프로젝트 폴더에 없으면 저장소의 samples/templates 를 쓴다


class App:
    def __init__(self, project_dir: str | Path):
        self.dir = Path(project_dir).resolve()
        if not (self.dir / "project.json").exists():
            raise FileNotFoundError(f"project.json이 없습니다: {self.dir}")
        self.lock = threading.RLock()        # 요청을 한 번에 하나씩 처리한다(저장과 조회가 겹치지 않게)
        self._quote_qty: dict[str, int] | None = None
        self._sync_lock = threading.Lock()
        self._sync = {"state": "idle", "step": "", "result": None, "error": ""}
        self._review_lock = threading.Lock()
        self._check: dict[str, tuple] = {}         # 버전별 도구 대조 결과(찾기 결과 시각, check_items)
        self._review = {"state": "idle", "step": "", "doc": "", "action": "", "error": ""}
        self._rooms_lock = threading.Lock()
        self._rooms = {"state": "idle", "step": "", "error": ""}   # 도면에서 장소 찾기(Claude, room_find.py)
        self.rooms_runner = None             # 장소 찾기 함수(room_find.call_rooms 와 같은 꼴). 시험에서 바꿔 끼운다
        self._imports: dict[str, dict] = {}  # 올린 PPT(ppt_import.compare 결과, Claude 제안)
        self._pptx_lock = threading.Lock()
        self._pptx = {"state": "idle", "step": "", "error": ""}    # 새 도형 Claude 로 읽기
        self.pptx_runner = None              # Claude 로 읽는 함수(ppt_import.claude_proposals 와 같은 꼴). 시험에서 바꿔 끼운다
        self.drawing_id: str | None = None   # 지금 보는 도면(없으면 첫 도면)
        self._nas_plans: dict[str, list] = {}   # 결과물 저장 목록(nas_plan) {id: items}, 최근 것 몇 개

    # ---- 지금 보는 도면
    def meta(self) -> dict | None:
        """지금 보는 도면의 정보 {"id", "name", "layout"}. 고른 도면이 없어졌으면 첫 도면, 도면이 없으면 None."""
        return find_drawing(self.dir, self.drawing_id) or find_drawing(self.dir, None)

    def load(self) -> dict:
        m = self.meta()
        return load_layout(self.dir, m["layout"]) if m else {"drawing": "", "zones": [], "items": []}

    def drawing_file(self, lay: dict | None = None) -> Path | None:
        lay = lay if lay is not None else self.load()
        return self.dir / lay["drawing"] if lay.get("drawing") else None

    def out_name(self) -> str:
        """만든 설치 위치도 그림의 파일 이름: 첫 도면(layout.json)은 layout.png, 그 밖에는 layout_<id>.png."""
        m = self.meta()
        return "layout.png" if not m or m["layout"] == "layout.json" else f"layout_{m['id']}.png"

    def template(self) -> Path | None:
        """수정전후 대비표 양식의 위치(없으면 None)."""
        for p in (self.dir / TEMPLATE_NAME, Path(__file__).resolve().parent.parent / "samples" / "templates" / TEMPLATE_NAME):
            if p.exists():
                return p
        return None

    def project(self) -> Project:
        return Project.load(self.dir / "project.json")

    def collection(self) -> dict:
        col = load_collection(self.dir)
        if col.get("upper_notes") or col.get("office_notes"):   # 옛 메모를 새 메모로 한 번 바꾼다(2026-12-02 사용자 결정, docs/hw_notes.md 4장)
            from hw_notes import migrate_notes
            try:
                migrate_notes(self.dir, self.project())
            except CollectionError:
                # 지금 검사에 걸리는 저장본(예: 그룹이 쓰는 공정을 공정 목록에서 뺐다)은 바꾸지 않고 옛 메모로 그린다. '수정'에서 고쳐
                # 저장하면 다음에 바꾼다(2026-12-02 점검: 예외로 그 고객사 화면이 열리지 않았다)
                return col
            col = load_collection(self.dir)
        return col

    def state(self) -> dict:
        prj, lay, col, meta = self.project(), self.load(), self.collection(), self.meta()
        drawing = self.drawing_file(lay)
        size = None
        if drawing is not None and drawing.exists():
            with Image.open(drawing) as im:
                size = {"w": im.width, "h": im.height}
        all_lays = layouts(self.dir)
        others = [ly for m, ly in all_lays if not meta or m["id"] != meta["id"]]
        placed_elsewhere: dict[str, dict[str, int]] = {}  # 다른 도면에 놓인 수(수량 제한과 목록의 배치 수는 모든 도면을 합친다)
        for ly in others:
            for it in ly.get("items", []):
                c = placed_elsewhere.setdefault(it["eq"], {"new": 0, "existing": 0})
                c[it["kind"]] = c.get(it["kind"], 0) + 1
        number = {e.id: i for i, e in enumerate(legend_items(prj), start=1)}
        new_hex, existing_hex = project_colors(prj)
        # 꾸밈 요소를 정하지 않은 배치는 기본 요소(색 설명 상자)를 채워 보낸다. 화면이 저장할 때 함께 저장된다.
        lay["elements"] = elements_of(lay, size["w"] if size else None)
        lay["margin"] = dict(zip(("top", "right", "bottom", "left"), margins(lay)))
        checks = check_layout(prj, [ly for _, ly in all_lays]) if size else \
            ["도면이 없습니다. 왼쪽 '도면'에서 도면을 추가하십시오." if meta is None else "도면 그림이 없습니다. 도면 그림을 업로드하십시오."]
        # 그림 영역(도면과 여백, 그 밖에 놓인 것까지). 화면이 같은 규칙으로 계산한 값과 같아야 한다.
        bounds = {"layout": canvas_bounds(prj, lay, (size["w"], size["h"]))} if size else None
        checks += ["데이터 수집 구성: " + m for m in check_collection(prj, col)]
        checks += ["빠진 것: " + m for m in missing_parts(prj, col)] if col["groups"] or col.get("office") else []
        checks += ["기준정보: " + m for m in zero_price_notes(prj)]
        checks += ["기준정보: " + m for m in plan_notes(prj)]
        return {
            "api_version": API_VERSION, "bounds": bounds, "company_id": self.dir.name, "max_upload": MAX_UPLOAD,
            "drawing_id": meta["id"] if meta else None, "drawing_name": meta["name"] if meta else "",
            "drawings": [{"id": m["id"], "name": m["name"], "items": len(ly.get("items", [])),
                          "has_image": bool(ly.get("drawing")) and (self.dir / ly["drawing"]).exists(), **self.frame_info(m, ly, prj)}
                         for m, ly in all_lays],
            "placed_elsewhere": placed_elsewhere, "plans": list_plans(self.dir), "business": prj.business,
            "company": prj.company, "processes": prj.processes, "new_color": new_hex, "existing_color": existing_hex,
            # 설비 표의 열(2.2 설치 수량 열): 설치 위치, 정하지 않았으면 공정. locations 가 null 이면 아직 정하지 않았다(2026-11-25)
            "columns": prj.columns, "locations": prj.locations, "funding": prj.funding,
            "presets": {**NEW_COLORS, **EXISTING_COLORS}, "drawing": size, "layout": lay,
            "card": card_size(lay, size["w"] if size else None), "style": style_of(lay),
            "auto_card": card_size({}, size["w"] if size else None),     # 도면 너비에 비례한 크기(화면의 '자동'은 이것과 방 맞춤 fit 으로 정한다)
            "element_boxes": element_boxes(prj, lay, size["w"] if size else None),   # 요소의 크기와 그림 식별 값
            # 수집 구성(collection.json): 2.1 HW 구성도의 원천
            "collection": col, "collection_rev": collection_rev(self.dir),       # 판: '수정' 창의 저장이 다른 창의 저장을 지우지 않게(save_collection)
            "group_labels": {g["id"]: group_label(prj, g) for g in col["groups"]},
            "free_names": free_names(prj, col),
            "has_template": self.template() is not None,
            "external_images": len(external_images(prj)),
            "groups": group_choices(prj),
            # 설비 목록: 범례 번호 순서(번호가 있는 설비 먼저), 그다음 번호 없는 H/W 설비(범례에서 뺐거나 수량 0).
            # N/W 항목은 범례에 넣은 것만 나온다(nw). in_legend: 범례 포함 여부(도면에 놓을 수 있는지).
            "equipment": [{"id": e.id, "name": e.name, "number": number.get(e.id), "has_image": bool(e.image),
                           "qty_new": e.new_total, "qty_existing": e.existing_total,
                           "by_process": {"new": e.qty_new, "existing": e.qty_existing},
                           "group": e.group, "subgroup": e.subgroup, "model": e.model, "spec": e.spec,
                           "unit_price": e.unit_price, "maker": e.maker, "manual": is_manual(e),
                           "quote_qty": e.quote_qty, "quote_name": e.quote_name, "qty_plan": e.qty_plan,
                           "nw": e.cost_type != "HW", "in_legend": in_legend(e)}
                          for e in legend_items(prj) + [x for x in prj.hw_items if x.id not in number]],
            # 범례 창: 모든 설비(N/W 포함)의 포함 여부, 지금 번호 순서, 모양
            "legend_all": [{"id": e.id, "name": e.name, "nw": e.cost_type != "HW", "in_legend": in_legend(e),
                            "qty": e.qty_label(), "number": number.get(e.id)} for e in prj.equipment],
            "legend_style": legend_style(prj), "legend_defaults": LEGEND_DEFAULTS,
            "checks": checks,
            "figure_uploads": figure_upload.listing(self.dir),   # 그림 메뉴에서 올린 그림 {그림 키: {name, time}}(2026-12-04)
        }

    def quote_quantities(self) -> dict:
        """견적서의 설비별 수량 {식별자: 수량}. 마스터에 견적 수량이 없는 이전 마스터를 위해 견적서를 한 번 읽어 둔다."""
        prj = self.project()
        if self._quote_qty is None and any(e.quote_qty is None and not is_manual(e) for e in prj.hw_items):
            found: dict[str, int] = {}
            try:
                ov = json.loads((self.dir / "overrides.json").read_text(encoding="utf-8"))
                for q in ov.get("quotes", []):
                    for it in import_quote(self.dir / q["file"], q.get("sheet")):
                        found[norm(it["name"])] = it["qty"]
            except Exception:      # 견적서를 읽지 못하면 수량 표시만 생략한다
                found = {}
            self._quote_qty = found
        out = {}
        for e in prj.hw_items:
            q = e.quote_qty if e.quote_qty is not None else (self._quote_qty or {}).get(norm(e.quote_label))
            if q is not None and not is_manual(e):
                out[e.id] = q
        return {"ok": True, "quote_qty": out}

    def save_layout(self, layout: dict) -> dict:
        prj, meta = self.project(), self.meta()
        if meta is None:
            return {"ok": False, "errors": ["도면이 없습니다. 왼쪽 '도면'에서 도면을 추가하십시오."]}
        cur = self.load()
        new = {"drawing": cur["drawing"], "zones": layout.get("zones", []), "items": layout.get("items", [])}
        for key in ("card", "fit", "style", "leader", "margin", "elements"):   # 표시 크기, 방 맞춤 지름, 표시 방식, 지시선 모양, 여백, 꾸밈 요소(선택)
            value = layout.get(key, cur.get(key))
            if value is not None:
                new[key] = value
        drop_anchors(new)                            # 이전 판 화면이 보낸 위치점(ax, ay)은 지금 형식으로 바꾼다(모르는 표시 방식은 거부)
        drop_collect_view(new)                       # 없앤 데이터 집계 보기의 값(수집 그룹, 상위 시스템 상자)은 거부하지 않고 뺀다
        errs = validate_layout(new, prj)
        if errs:
            return {"ok": False, "errors": errs}
        gone = Counter(it["eq"] for it in cur.get("items", [])) - Counter(it["eq"] for it in new["items"])
        folder = None
        if gone:                                     # 지운 표시를 변경 기록에 남긴다. 많이(또는 모두) 지우면 지우기 전 사본도(2026-12-03)
            n = sum(gone.values())
            if n >= BIG_LAYOUT or not new["items"]:
                folder = backup_master(self.dir, "배치 삭제")
            names = {e.id: e.name for e in prj.equipment}
            what = ", ".join(f"{names.get(k, k)}{'' if c == 1 else f' {c}개'}" for k, c in list(gone.items())[:5])
            record(self.dir, "배치 삭제", f"{meta['name']}: {what}{' 등' if len(gone) > 5 else ''}", n, folder)
        save_layout(self.dir, new, meta["layout"])
        st = self.state()
        return {"ok": True, "checks": st["checks"], "element_boxes": st["element_boxes"], "bounds": st["bounds"]}

    def collection_import(self, doc: str) -> dict:
        """사업계획서 버전(doc)의 수집 표에서 수집 그룹 초안을 만든다(collection.import_from_doc). 저장은 화면이 확인 뒤 한다."""
        from collection import import_from_doc
        from form_config import open_doc
        src = plan_hwpx(self.dir, doc)
        if src is None:
            return {"ok": False, "errors": ["한글 변환을 마친 사업계획서 버전을 선택하십시오."]}
        groups, notes = import_from_doc(open_doc(src, self.dir), self.project(), load_collection(self.dir))
        if not groups:
            return {"ok": False, "errors": notes or ["수집 표에서 가져올 행이 없습니다."]}
        return {"ok": True, "groups": groups, "notes": notes}

    def save_collection(self, data: dict) -> dict:
        """수집 구성을 확인해 collection.json 에 저장한다(바꾸기 전 사본을 남긴다).
        순번으로 가리키던 위치 조정(상위 시스템·연결 기기·대상 설비)은 새 순번으로 옮긴다(2026-11-27: 구성은 '수정' 창에서만 고치므로
        창에서 상위 시스템을 빼거나 순서를 바꾸면 위치 조정이 다른 상자에 붙었다. edit_collection 과 같은 처리)."""
        from collection import stale_base
        from history import actor
        from hw_diagram import carry_offsets, keep_frame_places, load_offsets, pin_legacy_offsets, save_offsets
        base = data.pop("_base", None) if isinstance(data, dict) else None     # 창이 마지막으로 맞춘 판(collection_rev)
        if isinstance(base, str) and stale_base(self.dir, base, actor()["window"]):
            return {"ok": False, "conflict": True, "errors": ["다른 창에서 수집 구성을 저장했습니다. 이 창의 내용으로 저장하면 그 내용이 지워지므로 "
                                                             "저장하지 않았습니다. 창을 닫고 다시 열어 고치십시오."]}
        old = self.collection()
        pin_legacy_offsets(self.dir)                     # 열 기준을 바꿔 저장해도 예전 위치 조정은 원래 열 기준 것으로 남는다
        try:
            save_input(self.dir, data, self.project())
        except CollectionError as e:
            return {"ok": False, "errors": [str(e)]}
        new = self.collection()
        for mode in ("group", "process"):                # 두 그림의 위치 조정 모두(그림마다 따로, 2026-11-27·11-30)
            offsets = load_offsets(self.dir, mode)
            moved = carry_offsets(self.project(), old, new, offsets, mode)   # 순번 옮기기, 다른 틀로 간 상자는 버린다(2026-11-30)
            # 그룹을 더하거나 빼거나 순서를 바꾸면 열 자리가 바뀐다. 옮겨 둔 그룹 틀은 그림의 제자리에 남긴다(2026-12-03 사용자 지적:
            # 저장하면 옛 위치 조정이 바뀐 열 자리에 더해져 틀이 겹쳤다. 묶기·풀기와 같은 처리)
            if mode == "group" and [g["id"] for g in old["groups"]] != [g["id"] for g in new["groups"]] and any(k.startswith("frame:") for k in moved):
                moved = keep_frame_places(self.project(), old, new, offsets, moved, mode)
            if moved != offsets:
                save_offsets(self.dir, moved, mode)
        self._canvas_sync(old, new)
        return {"ok": True}

    def draft_edit(self, data: dict) -> dict:
        """'수정' 창 미리 보기의 고치기 하나(2026-11-27 사용자 요청: 작업판의 '구성' 기능을 창의 미리 보기로 옮김). 저장하지 않은 구성
        (collection)에 collection.apply_edit 를 적용해 돌려준다. 파일은 바꾸지 않는다("저장"을 누르면 save_collection).
        돌려주는 값: {"ok", "collection"} 또는 {"ok": False, "errors"}."""
        from collection import apply_edit, check_input
        draft, op = data.get("collection"), data.get("op")
        if not isinstance(draft, dict) or not isinstance(op, dict):
            return {"ok": False, "errors": ["수정할 구성과 작업이 필요합니다."]}
        cur = load_collection(self.dir)
        draft = {k: v for k, v in draft.items() if not k.startswith("_")}
        for key in ("pictures", "headings", "renamed"):     # 창이 보내지 않는 값은 파일의 값(확인에 쓰고 돌려줄 때는 뺀다)
            if key not in draft and key in cur:
                draft[key] = cur[key]
        prj = self.project()
        try:
            out = check_input(apply_edit(check_input(draft, prj), prj, op), prj)
        except CollectionError as e:
            return {"ok": False, "errors": [str(e)]}
        for key in ("pictures", "headings", "renamed"):
            out.pop(key, None)
        return {"ok": True, "collection": out}

    def _hw_draft(self, data: dict):
        """저장하지 않은 수집 구성(데이터 수집 구성 창이 보낸 값)으로 HW 구성도를 그릴 값: (prj, 구성, 그림 종류 fig, 빈 자리 slots, 그림 mode,
        위치 조정). 창이 보내지 않는 값(pictures, headings, renamed)은 파일의 값을 쓴다. 위치 조정은 저장하면 쓸 것(순번 옮기기, 다른 틀로 간
        상자는 버림)이다. 입력이 틀리면 CollectionError."""
        from collection import check_input
        from hw_diagram import carry_offsets, figure_mode, load_offsets
        cur = load_collection(self.dir)
        data = {k: v for k, v in data.items() if k not in ("_area_pins", "_zones")}   # 집계 장치·집계 원은 2.1 그림과 관계없다
        slots = bool(data.pop("_slots", False))           # 빈 자리만큼 비운 그림(창 미리 보기에서 구성을 고칠 때, 2026-11-27)
        fig = data.pop("_figure", None)                   # 그릴 그림(group | process, 없으면 사업계획서에 넣는 그림, 2026-11-30)
        canvas = bool(data.pop("_canvas", False))         # '수정2' 창의 미리 보기(좌표 배치로 그린다)
        for key in ("pictures", "headings", "renamed"):
            if key not in data and key in cur:
                data[key] = cur[key]
        prj = self.project()
        col = check_input(data, prj)
        mode = figure_mode(col, fig)
        if canvas:
            # '수정2' 창: 저장하면 쓸 좌표 배치(작업판 그림의 배치에 고친 구성을 맞춘 것, sync_after_edit 와 같다)로 그린다
            # (2026-12-04 사용자 지적: 틀을 옮겨 둔 뒤 그룹 '수정'을 누르면 미리 보기가 옮기기 전 위치 조정 그림으로 돌아갔다)
            import hw_canvas as hc
            pins = hc.after_edit(prj, cur, col, mode, hc.ensure(prj, cur, figure_mode(cur, fig))[0])
            return prj, col, fig, False, mode, None, pins
        return prj, col, fig, slots, mode, carry_offsets(prj, cur, col, load_offsets(self.dir, mode), mode), None

    def hw_preview(self, data: dict) -> bytes:
        """데이터 수집 구성 창의 미리 보기: 저장하지 않은 구성으로 2.1 HW 구성도를 그린다(PNG, 너비 1600, 파일은 바꾸지 않는다).
        입력이 틀리면 CollectionError. 창은 그림과 상자를 함께 받는 hw_preview_pack 을 쓴다."""
        from hw_diagram import draw_hw, render
        prj, col, fig, slots, mode, offsets, pins = self._hw_draft(data)
        buf = io.BytesIO()
        if pins is not None:                             # '수정2' 창: 좌표 배치 그대로
            from PIL import Image
            from hw_canvas import layout
            from hw_diagram import W
            im = draw_hw(prj, col, layout(prj, col, mode, pins))
            im.resize((max(1, round(im.width * 1600 / W)), max(1, round(im.height * 1600 / W))), Image.LANCZOS).save(buf, "PNG")
            return buf.getvalue()
        render(prj, col, width=1600, slots=slots, mode=fig, offsets=offsets).save(buf, "PNG")
        return buf.getvalue()

    def hw_preview_pack(self, data: dict) -> dict:
        """미리 보기 그림과 상자를 배치 한 번으로 함께 돌려준다: {"ok", "w", "h", "boxes", "png": base64}(2026-12-02 전사 점검 4단계:
        창이 그림(/api/hw/preview)과 상자(/api/hw/preview/geo)를 따로 물어 같은 배치를 두세 번 계산했고, 그린 그림을 너비 1600 으로
        다시 줄이는 데만 0.2초가 들었다). 그림은 줄이지 않는다(창이 칸에 맞춰 줄인다. 줄인 것보다 PNG 도 작다). 상자는 preview_geometry 와 같다."""
        import base64
        from hw_diagram import draw_hw, geometry_for_screen, layout_hw
        prj, col, fig, slots, mode, offsets, pins = self._hw_draft(data)
        if pins is not None:                             # '수정2' 창: 좌표 배치 그대로(작업판 그림과 같은 상자 자리)
            from hw_canvas import layout, screen
            geo = layout(prj, col, mode, pins)
            out = self._preview_boxes(screen(prj, col, mode, pins, geo=geo), False)
        else:
            geo = layout_hw(prj, col, 1.0, offsets, slots, mode)
            out = self._preview_boxes(geometry_for_screen(prj, col, slots, fig, offsets, geo=geo), slots)
        buf = io.BytesIO()
        draw_hw(prj, col, geo).save(buf, "PNG")
        out["png"] = base64.b64encode(buf.getvalue()).decode("ascii")
        return out

    def _pinned_layout(self, pins) -> dict:
        """지금 도면의 배치에 저장하지 않은 집계 장치 선택(_area_pins: {표시 번호: 그룹 id, "" 는 지움})을 얹은 사본.
        데이터 수집 구성 창에서 집계 장치를 미리 보기의 후보 중 고를 때 쓴다(2026-11-26 사용자 요청). 파일은 바꾸지 않는다."""
        lay = self.load()
        if not pins or not isinstance(pins, dict):
            return lay
        lay = copy.deepcopy(lay)
        items = lay.get("items", [])
        for k, gid in pins.items():
            if str(k).isdigit() and int(k) < len(items) and isinstance(gid, str) and len(gid) <= 40:
                if gid:
                    items[int(k)]["area"] = gid
                else:
                    items[int(k)].pop("area", None)
        return lay

    def _zoned(self, lay: dict, draft) -> tuple[dict, object]:
        """저장하지 않은 집계 원(_zones: {"zones": [...], "items": {표시 번호: 원 id}})을 배치 사본에 얹는다(2026-11-26 사용자 요청:
        원은 '수정' 창에서 고치고 "저장"을 눌러야 파일에 적는다). 돌려주는 값: (배치, 원 목록). 없으면 (배치 그대로, 파일의 값을 쓰라는 ZONES_FILE).
        틀린 값이면 CollectionError."""
        from collect_diagram import ZONE_MARK, ZONES_FILE, check_zones
        if draft is None:
            return lay, ZONES_FILE
        if not isinstance(draft, dict) or not isinstance(draft.get("items"), dict):
            raise CollectionError("집계 포인트 값이 올바르지 않습니다.")
        try:
            zones = check_zones(draft.get("zones"))
        except ValueError as e:
            raise CollectionError(str(e)) from None
        ids = {z["id"] for z in zones}
        lay = copy.deepcopy(lay)
        items = lay.get("items", [])
        for it in items:
            if isinstance(it.get("area"), str) and it["area"].startswith(ZONE_MARK):
                it.pop("area")
        for k, zid in draft["items"].items():
            if str(k).isdigit() and int(k) < len(items) and zid in ids:
                items[int(k)]["area"] = ZONE_MARK + zid
        return lay, zones

    def preview_geometry(self, which: str, data: dict) -> dict:
        """데이터 수집 구성 창의 미리 보기 상자(저장하지 않은 구성): {"w", "h", "boxes": [{id, kind, x, y, w, h, sig}]}.
        화면이 저장된 구성과 고치는 그룹을 넣은 구성의 상자를 견주어 바뀌는 상자를 미리 보기에서 강조한다(2026-11-26 사용자 요청).
        좌표는 그림 좌표(미리 보기 PNG 는 이 그림을 줄인 것)다. which: hw | collect. 입력이 틀리면 CollectionError."""
        if which == "hw":
            from hw_diagram import geometry_for_screen
            prj, col, fig, slots, mode, offsets, pins = self._hw_draft(data)   # 미리 보기 그림과 같은 위치 조정(hw_preview)
            if pins is not None:                         # '수정2' 창: 좌표 배치
                from hw_canvas import screen
                return self._preview_boxes(screen(prj, col, mode, pins), False)
            return self._preview_boxes(geometry_for_screen(prj, col, slots, fig, offsets), slots)
        from collection import check_input
        cur = load_collection(self.dir)
        data = dict(data)
        pins = data.pop("_area_pins", None)
        draft = data.pop("_zones", None)                   # 저장하지 않은 집계 원(_zoned)
        data.pop("_slots", None)
        data.pop("_figure", None)
        for key in ("pictures", "headings", "renamed"):
            if key not in data and key in cur:
                data[key] = cur[key]
        prj = self.project()
        col = check_input(data, prj)
        from collect_diagram import geometry_for_screen, groups_elsewhere
        meta, lay = self.meta(), self._pinned_layout(pins)
        f = self.drawing_file(lay)
        if meta is None or f is None or not f.exists():
            raise CollectionError("도면 그림이 없어 데이터 집계 포인트를 그릴 수 없습니다.")
        others = [ly for m, ly in layouts(self.dir) if m["id"] != meta["id"]]
        skip = groups_elsewhere(prj, col, lay, others)
        lay, zones = self._zoned(lay, draft)
        geo = geometry_for_screen(prj, col, lay, self.dir, meta["id"], skip, zones)
        out = self._preview_boxes(geo, False)
        # 미리 보기에 설비·원 손잡이를 겹치는 데 쓴다(도면 좌표 -> 그림 좌표, 표시마다 든 그룹·원)
        out["map"], out["item_group"] = geo["map"], geo["item_group"]
        out["zones"], out["auto_zones"] = geo["zones"], geo["auto_zones"]
        return out

    @staticmethod
    def _preview_boxes(geo: dict, slots: bool) -> dict:
        """미리 보기 상자: {"ok", "w", "h", "boxes": [{id, kind, x, y, w, h, sig, label, process}]}. 빈 자리는 slots 일 때만, 받는 것·속한 그룹과 함께."""
        boxes = [{k: b.get(k) for k in ("id", "kind", "x", "y", "w", "h", "sig", "label", "process")} for b in geo["boxes"]
                 if b["kind"] != "part" and (b["kind"] != "slot" or slots)]
        for b, src in ((b, s) for b in boxes for s in geo["boxes"] if b["kind"] == "slot" and s["id"] == b["id"]):
            b.update(accept=src.get("accept"), group=src.get("group"))   # 빈 자리: 받는 것과 속한 그룹(창이 누르기에 쓴다)
        return {"ok": True, "w": geo["w"], "h": geo["h"], "boxes": boxes}

    def collect_preview(self, data: dict) -> bytes:
        """데이터 수집 구성 창(데이터 집계 포인트 모양)의 미리 보기: 저장하지 않은 구성으로 지금 도면의 2.7.1 그림(PNG, 너비 1600).
        도면 그림이 없거나 입력이 틀리면 CollectionError."""
        from collect_diagram import groups_elsewhere, render as render_collect
        from collection import check_input
        cur = load_collection(self.dir)
        data = dict(data)
        pins = data.pop("_area_pins", None)                # 저장하지 않은 집계 장치 선택(_pinned_layout)
        draft = data.pop("_zones", None)                   # 저장하지 않은 집계 원(_zoned)
        for key in ("pictures", "headings", "renamed"):
            if key not in data and key in cur:
                data[key] = cur[key]
        prj = self.project()
        col = check_input(data, prj)
        meta, lay = self.meta(), self._pinned_layout(pins)
        f = self.drawing_file(lay)
        if meta is None or f is None or not f.exists():
            raise CollectionError("도면 그림이 없어 데이터 집계 포인트를 그릴 수 없습니다.")
        others = [ly for m, ly in layouts(self.dir) if m["id"] != meta["id"]]
        skip = groups_elsewhere(prj, col, lay, others)
        lay, zones = self._zoned(lay, draft)
        im = render_collect(prj, col, lay, self.dir, None, None, meta["id"], skip, zones=zones)
        im = im.resize((1600, max(1, round(im.height * 1600 / im.width))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()

    def collection_picture(self, name: str, filename: str, body: bytes) -> dict:
        try:
            return {"ok": True, "file": set_picture(self.dir, name, filename, body)}
        except CollectionError as e:
            return {"ok": False, "errors": [str(e)]}

    # ---- 2.1 HW 구성도 작업판: 자동 배치 + 상자 위치 조정(hw_layout.json)
    def hw_geometry(self, slots: bool = False, fig: str | None = None, legacy: bool = False) -> dict:
        """slots: 작업판 "구성" 모드(빈 자리도 준다, docs/diagram_editor_design.md).
        fig: group(그룹별 그림) | process(공정별 그림). 없으면 사업계획서에 넣는 그림(2026-11-30 두 그림 분리)."""
        from hw_diagram import active_pins, figure_mode, geometry_for_screen
        prj, col = self.project(), self.collection()
        # legacy: 기존 '수정' 창. 수정2 배치를 쓰는 그림이어도 위치 조정(hw_layout.json) 그림을 준다(그 창에서 저장하면 기존 방식으로 돌아간다)
        on = None if slots else active_pins(self.dir, figure_mode(col, fig))
        pins = None if legacy else on
        if pins is not None:                            # 좌표 방식('수정2') 배치를 쓰는 그림(docs/hw_canvas_plan.md): 그 좌표의 상자 자리
            from hw_canvas import screen
            return {"ok": True, "has_groups": bool(col["groups"]), "slots": False, **screen(prj, col, figure_mode(col, fig), pins)}
        out = {"ok": True, "has_groups": bool(col["groups"]), "slots": slots, **geometry_for_screen(prj, col, slots, fig)}
        if legacy:                                      # 수정2 배치를 켠 그림인가(기존 창의 '저장'이 끌 그림을 알게, 다시 묻지 않게)
            out["canvas_on"] = on is not None
        return out

    def edit_collection(self, data: dict) -> dict:
        """작업판 "구성" 모드의 고치기 하나(collection.apply_edit)를 저장하고, 순번으로 가리키던 위치 조정을 새 순번으로 옮긴다.
        돌려주는 값: {"ok", "collection": 고친 구성} 또는 {"ok": False, "errors"}."""
        from collection import apply_edit, check_input
        from hw_diagram import carry_offsets, load_offsets, save_offsets
        prj, old = self.project(), self.collection()
        try:
            new = check_input(apply_edit(old, prj, data), prj)
            save_input(self.dir, new, prj)
        except CollectionError as e:
            return {"ok": False, "errors": [str(e)]}
        from hw_diagram import keep_frame_places
        for mode in ("group", "process"):             # 두 그림의 위치 조정 모두(그림마다 따로, 2026-11-30)
            offsets = load_offsets(self.dir, mode)
            moved = carry_offsets(prj, old, new, offsets, mode)   # 순번 옮기기, 다른 틀로 간 상자는 버린다(2026-11-30)
            if data.get("op") in ("merge_groups", "unmerge_line") and mode == "group":   # 열 순서가 바뀌어도 틀은 제자리에
                moved = keep_frame_places(prj, old, self.collection(), offsets, moved, mode)
            if moved != offsets:
                save_offsets(self.dir, moved, mode)
        self._canvas_sync(old, new)
        return {"ok": True, "collection": self.collection()}

    def _canvas_sync(self, old: dict, new: dict) -> None:
        """구성을 고쳐 저장한 뒤 좌표 방식('수정2') 배치를 맞춘다: 새 요소의 첫 자리, 없어진 요소의 좌표, 글이 바뀐 상자의 크기
        (hw_canvas.sync_after_edit). 좌표 배치가 없는 그림은 건드리지 않는다. 어느 창에서 구성을 고쳤든 같다."""
        from hw_canvas import sync_after_edit
        sync_after_edit(self.dir, self.project(), old, new)

    def hw_canvas(self, data: dict) -> dict:
        """'수정2'(좌표 방식 배치, 2026-12-02 사용자 결정, docs/hw_canvas_plan.md)의 일 하나를 하고 그 그림의 상자 자리를 돌려준다.
        data: {"figure": group | process, "do": ...}
        - open: 그 그림의 좌표 배치를 연다. 없으면 지금 그림(기존 방식)을 보이는 모양 그대로 굳혀 만든다(아직 쓰는 중은 아니다).
        - move: 화면에서 옮긴 것을 더한다. {"move": {상자: {dx, dy}}, "size": {...}, "part": {"<상자>#<조각>": {...}}, "wire": {손잡이·표기: {...}}}
        - set: 배치를 통째로 바꾼다(실행 취소, 원복, 닫을 때 되돌리기). {"canvas": 배치 또는 null(지운다)}
        - use: 그 그림이 이 배치를 쓸지 정한다. {"on": true | false}. 켜면 작업판·문서·PPT 가 이 배치로 그린다.
        - route: 끄는 동안 선의 예상 경로(파일은 바꾸지 않는다). move 와 같은 값에 "ids": 끄는 상자. "tol" 을 주면 "straight"(선을 곧게 하는 옮김)도 준다.
        - drop: 상자 하나를 끌어 놓는다. {"id", "dx", "dy"}. 가운데가 다른 틀 안에 놓였으면 소속(공정, 붙일 곳)도 바꾼다(hw_canvas.drop_ops).
          "ids"(함께 끈 것 가운데 연결 기기)와 move 의 값(끈 것 전체의 옮긴 양)을 주면 그룹째 끌어 놓기다: 끈 것을 모두 옮기고
          그 연결 기기를 놓인 틀에 붙인다(2026-12-07).
        - copy: 복제. {"keys": [연결 기기·메모의 열쇠], "dx", "dy"}. 같은 것을 하나 더 만들어 그만큼 옮긴 자리에 둔다(collection 의 copy_objs).
        - auto: 자동 정렬. {"ids": [상자]}(없으면 그림 전체를 초안 배치로). fit: 내용에 맞춤. {"id": 틀}
        - order: 앞뒤 순서. {"ids": [상자], "how": front | back | forward | backward}
        - home: 원래 위치로. {"ids": [상자·통신 표기·선 손잡이]}를 기본 자리(자동 배치 자리)로 돌린다. 크기는 그대로다(hw_canvas.home).
        돌려주는 값: {"ok", "canvas": 배치, "on", 상자 자리(hw_geometry 와 같은 모양)} 또는 {"ok": False, "errors"}."""
        import hw_canvas as hc
        from hw_diagram import figure_mode
        prj, col = self.project(), self.collection()
        mode = figure_mode(col, data.get("figure") if data.get("figure") in ("group", "process") else None)
        do = data.get("do")
        try:
            if do == "set":
                raw = data.get("canvas")
                fig = None if raw is None else hc.fill(prj, col, mode, hc.clean_fig(raw))
                hc.save_fig(self.dir, mode, fig)
                if fig is None:
                    return {"ok": True, "canvas": None, "on": False, **self.hw_geometry(False, mode)}
            elif do == "use" and not data.get("on") and hc.load_fig(self.dir, mode) is None:
                return {"ok": True, "canvas": None, "on": False}     # 끌 배치가 없다(만들지 않는다)
            else:
                fig, changed = hc.ensure(prj, col, mode)
                if do == "move":
                    fig, changed = hc.move(prj, col, mode, fig, data), True
                elif do == "use":
                    fig, changed = {**fig, "on": bool(data.get("on"))}, True
                elif do == "route":
                    return self._canvas_route(prj, col, mode, fig, data)
                elif do == "auto":
                    ids = [i for i in data.get("ids") or [] if isinstance(i, str)]
                    fig, changed = hc.auto_place(prj, col, mode, fig, ids), True
                elif do == "fit":
                    fig, changed = hc.fit_frame(prj, col, mode, fig, str(data.get("id") or "")), True
                elif do == "order":                      # 앞뒤 순서 {ids, how: front|back|forward|backward}(2026-12-03)
                    fig, changed = hc.order(prj, col, mode, fig, data.get("ids") or [], str(data.get("how") or "")), True
                elif do == "home":                       # 원래 위치로 {ids}(2026-12-04 사용자 요청: 모든 요소에)
                    fig, changed = hc.home(prj, col, mode, fig, data.get("ids") or []), True
                elif do == "drop":
                    return self._canvas_drop(prj, col, mode, fig, data)
                elif do == "copy":
                    return self._canvas_copy(prj, col, mode, fig, data)
                elif do != "open":
                    return {"ok": False, "errors": ["알 수 없는 요청입니다."]}
                if changed:
                    hc.save_fig(self.dir, mode, fig)
        except hc.CanvasError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True, "has_groups": bool(col["groups"]), "slots": False, "canvas": fig, "on": fig["on"], **hc.screen(prj, col, mode, fig)}

    def _canvas_drop(self, prj, col: dict, mode: str, fig: dict, data: dict) -> dict:
        """좌표 방식에서 상자 하나를 끌어 놓기: 다른 틀 안에 놓았으면 소속을 바꾸고(구성 저장, 기존 위치 조정도 hw_drop 처럼 맞춘다), 놓은 자리로 옮긴다."""
        import hw_canvas as hc
        from collection import apply_edit, check_input
        from hw_diagram import carry_offsets, load_offsets, save_offsets
        bid = str(data.get("id") or "")
        dx, dy = hc._delta(data, "끈 거리")
        many = [i for i in dict.fromkeys(data.get("ids") or []) if isinstance(i, str) and "#" not in i]
        whole = isinstance(data.get("move"), dict)    # 함께 끈 것 전체의 옮긴 양(상자·조각·선 손잡이, hw_canvas.move 의 값)을 함께 보냈다
        if many and whole:
            # 함께 끈 상자들(그룹, 2026-12-07 사용자 목표: 외곽선·메모·그룹으로 꾸민 기기를 그룹째 틀 안에 놓는다. 전에는 자리만 옮겨져 틀에 붙지
            # 않았고, 하나씩 끌어 붙인 것과 선·소속이 달랐다). 연결 기기마다 제 가운데가 놓인 틀에 붙이고(틀 밖이면 뗀다), 모두 같은 거리만큼 옮긴다
            import re as _re
            boxes = hc.layout(prj, col, mode, fig)["boxes"]
            ops, msgs, together = [], [], {}
            for i in many:
                if _re.fullmatch(r"office:\d+", i):
                    o, _, m = hc.drop_ops(mode, boxes, i, dx, dy)
                    ops += o
                    msgs += [m] if o and m else []
            msg = msgs[0] if msgs else ""
        else:
            ops, together, msg = hc.drop_ops(mode, hc.layout(prj, col, mode, fig)["boxes"], bid, dx, dy)
        if ops:
            try:
                new = col
                for op in ops:
                    new = apply_edit(new, prj, op)
                save_input(self.dir, check_input(new, prj), prj)
            except CollectionError as e:
                return {"ok": False, "errors": [str(e)]}
            new = self.collection()
            for m in ("group", "process"):
                offs = load_offsets(self.dir, m)
                moved = carry_offsets(prj, col, new, offs, m)
                if moved != offs:
                    save_offsets(self.dir, moved, m)
            fig = hc.after_edit(prj, col, new, mode, fig)
            # 붙일 곳이 바뀐 연결 기기는 틀에 실려 옮겨진 거리(hb)를 지운다(붙이면 틀에 딸린 상자가 되고, 떼면 그 자리가 새 기준이다)
            keys = hc.canvas_keys(hc.layout(prj, new, mode, fig)["boxes"])
            for op in ops:
                if op.get("op") == "set_office_at":
                    (fig["boxes"].get(keys.get(f"office:{op['index']}")) or {}).pop("hb", None)
            for m in ("group", "process"):                # 다른 그림의 좌표 배치도 맞춘다
                other = hc.load_fig(self.dir, m) if m != mode else None
                if other is not None:
                    hc.save_fig(self.dir, m, hc.after_edit(prj, col, new, m, other))
            col = new
        geo_ids = {b["id"] for b in hc.layout(prj, col, mode, fig)["boxes"]}
        if many and whole:
            fig = hc.move(prj, col, mode, fig, data)
        else:
            fig = hc.move(prj, col, mode, fig, {"move": {i: {"dx": d[0], "dy": d[1]} for i, d in together.items() if i in geo_ids}})
        hc.save_fig(self.dir, mode, fig)
        return {"ok": True, "changed": bool(ops), "message": msg, "has_groups": bool(col["groups"]), "slots": False, "canvas": fig, "on": fig["on"],
                **({"collection": col} if ops else {}), **hc.screen(prj, col, mode, fig)}

    def _canvas_copy(self, prj, col: dict, mode: str, fig: dict, data: dict) -> dict:
        """복제(2026-12-07 사용자 목표: 꾸민 태블릿 상자를 공정 틀마다 놓는다): 고른 연결 기기·메모를 하나씩 더 만들고(collection 의 copy_objs:
        외곽선·붙일 곳·글·형태·그룹을 옮겨 적는다) 좌표 배치도 원래 것에서 dx·dy 옮긴 자리·같은 크기로 둔다. 돌려주는 값에 새 상자 id("made")."""
        import hw_canvas as hc
        from collection import apply_edit, check_input
        keys = [k for k in data.get("keys") or [] if isinstance(k, str)]
        dx, dy = hc._delta(data, "옮길 거리")
        try:
            save_input(self.dir, check_input(apply_edit(col, prj, {"op": "copy_objs", "fig": mode, "keys": keys, "dx": dx, "dy": dy}), prj), prj)
        except CollectionError as e:
            return {"ok": False, "errors": [str(e)]}
        new = self.collection()
        pairs = hc.copy_keys(col, new, keys)
        fig = hc.after_edit(prj, col, new, mode, hc.copy_pins(fig, pairs, dx, dy))
        hc.save_fig(self.dir, mode, fig)
        other = "group" if mode == "process" else "process"   # 다른 그림의 좌표 배치도 새 연결 기기에 맞춘다
        cur = hc.load_fig(self.dir, other)
        if cur is not None:
            hc.save_fig(self.dir, other, hc.after_edit(prj, col, new, other, cur))
        out = hc.screen(prj, new, mode, fig)
        made = {k for _, k in pairs}
        return {"ok": True, "changed": True, "message": "복제했습니다", "has_groups": bool(new["groups"]), "slots": False, "canvas": fig,
                "on": fig["on"], "collection": new, "made": [b["id"] for b in out["boxes"] if b.get("ckey") in made], **out}

    @staticmethod
    def _canvas_route(prj, col, mode: str, fig: dict, data: dict) -> dict:
        """좌표 방식에서 끄는 동안 선의 예상 경로: 옮긴 뒤의 선 가운데 지금과 다르고 끄는 상자(그 틀에 든 상자 포함)에 닿는 선(hw_route 와 같은 기준)."""
        import hw_canvas as hc
        base = hc.layout(prj, col, mode, fig)
        geo = hc.layout(prj, col, mode, hc.move(prj, col, mode, fig, data))
        dx, dy = (base["shift"][0] - geo["shift"][0], base["shift"][1] - geo["shift"][1])   # 지금 화면의 좌표로(그림 맞춤이 민 거리의 차이)
        key = lambda ln, ox=0.0, oy=0.0: tuple((round(x + ox, 1), round(y + oy, 1)) for x, y in ln["pts"])   # noqa: E731
        seen = {key(ln) for ln in base["lines"]}
        ids = {i for i in data.get("ids") or [] if isinstance(i, str)}
        pad = 20
        rects = [(b["x"] - pad, b["y"] - pad, b["x"] + b["w"] + pad, b["y"] + b["h"] + pad) for b in geo["boxes"] + geo.get("handles", [])
                 if b["id"] in ids or b.get("frame") in ids]
        holders = {b.get("frame") for b in geo["boxes"]} & ids
        inner = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in geo["boxes"] if b["id"] in holders]

        def touches(ln) -> bool:
            pts = ln["pts"]
            if any(all(r[0] <= x <= r[2] and r[1] <= y <= r[3] for x, y in pts) for r in inner):
                return False
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
                if any(x0 <= r[2] and x1 >= r[0] and y0 <= r[3] and y1 >= r[1] for r in rects):
                    return True
            return False
        out = {"ok": True, "lines": [{"pts": [list(p) for p in key(ln, dx, dy)], "dash": bool(ln.get("dash"))}
                                     for ln in geo["lines"] if key(ln, dx, dy) not in seen and (not ids or touches(ln))]}
        tol = data.get("tol")
        if isinstance(tol, (int, float)) and 0 < tol <= 2000 and ids:   # 누른 채 멈춘 자리: 이어진 선을 곧게 하는 옮김(2026-12-03 사용자 요청)
            from hw_diagram import straight_snap
            out["straight"] = straight_snap(geo, ids, float(tol))
        return out

    def hw_drop(self, data: dict) -> dict:
        """위치 탭에서 상자 하나를 끌어 놓았을 때 구성도 바꾼다(2026-11-30 사용자 요청). id: 끈 상자, dx·dy: 끈 거리, figure: group | process.
        - 공정별 그림: 수집 그룹의 집계 장치·PLC·대상 설비·사람 입력 그룹 상자를 다른 공정 공간 틀에 놓으면 그 그룹의 공정을 바꾼다.
          연결 기기는 놓은 공간에 붙인다.
        - 그룹별 그림: 사람 입력 그룹·연결 기기를 다른 수집 그룹 틀에 놓으면 그 그룹에 붙인다.
        - 붙인 기기의 배치할 자리(틀 안·틀 아래)는 끌어 놓아도 바꾸지 않는다(2026-12-01 사용자 지시. 전에는 제 틀 안·아래에 놓으면 바꿨다).
          '틀 안' 기기는 어디에 놓아도 틀이 감싼다(hw_diagram.layout_hw). '틀 아래' 기기를 틀 아래 BELOW_NEAR 밖이나 틀 옆에 놓으면 붙일 곳을
          떼고 놓은 자리에 둔다. 화면의 hwDropMay 와 같은 기준이다.
        바꿀 것이 없으면 {"ok", "changed": False}(화면이 위치만 저장한다). 바꾸면 구성을 저장하고(백업을 남긴다) {"ok", "changed": True, "message"}."""
        import re as _re
        from collection import apply_edit, check_input
        from hw_diagram import carry_offsets, figure_mode, layout_hw, load_offsets, save_offsets
        bid = data.get("id")
        try:
            dx, dy = float(data.get("dx")), float(data.get("dy"))
        except (TypeError, ValueError):
            return {"ok": False, "errors": ["끈 거리가 올바르지 않습니다."]}
        prj, col = self.project(), self.collection()
        mode = figure_mode(col, data.get("figure") if data.get("figure") in ("group", "process") else None)
        offsets = load_offsets(self.dir, mode)
        boxes = layout_hw(prj, col, 1.0, offsets, False, mode)["boxes"]
        box = next((b for b in boxes if b["id"] == bid), None)
        if box is None:
            return {"ok": True, "changed": False}
        cx, cy = box["x"] + box["w"] / 2 + dx, box["y"] + box["h"] / 2 + dy
        frames = [b for b in boxes if b["kind"] == "frame"]
        hits = [f for f in frames if f["x"] <= cx <= f["x"] + f["w"] and f["y"] <= cy <= f["y"] + f["h"]]
        hit = min(hits, key=lambda f: f["w"] * f["h"]) if hits else None
        own = next((f for f in frames if f["id"] == box.get("frame")), None)
        # 묶음 틀 안의 그룹 틀(그리지 않는 안쪽 틀)이면 보이는 묶음 틀을 기준으로 안·아래를 판단한다(2026-11-30 검토)
        vis = next((f for f in frames if own is not None and own.get("inner") and f["id"] == own.get("frame")), own)
        gm = _re.fullmatch(r"group:([^/]+)/(collector|plc|target:\d+|input:(\d+))", bid or "")
        mm = _re.fullmatch(r"manual:(.+)", bid or "")
        om = _re.fullmatch(r"office:(\d+)", bid or "")
        ops, keep, msg = [], False, ""
        moved_frame = hit is not None and (own is None or hit["id"] != own["id"])
        if moved_frame and mode == "process" and hit["id"].startswith("pframe:"):
            p = hit["id"][len("pframe:"):]
            if om:
                ops.append({"op": "set_office_at", "index": int(om.group(1)), "space": p})
            elif mm or (gm and not gm.group(3)):
                gid = (mm or gm).group(1)
                ops.append({"op": "set_process", "id": gid, "process": p})
            msg = f"'{p}' 공정으로 옮겼습니다"
        elif moved_frame and mode != "process" and hit["id"].startswith("frame:"):
            host = hit["id"][len("frame:"):]
            if om:
                ops.append({"op": "set_office_at", "index": int(om.group(1)), "host": host})
            elif mm:
                ops.append({"op": "set_host", "id": mm.group(1), "host": host})
            msg = "끌어 놓은 그룹에 붙였습니다"
        elif own is not None and (mm or om) and box.get("outside"):   # 제 틀 아래에 둔 기기
            # 배치할 자리(틀 안·틀 아래)는 끌어 놓아도 바꾸지 않는다(2026-12-01 사용자 지시: '틀 안'이면 멀리 둬도 틀이 그만큼 커지고(layout_hw),
            # '틀 아래'면 가까워도 틀이 넓어지지 않는다. 바꾸려면 붙일 곳 창·도구줄의 '틀 안으로/틀 아래로'). 다만 '틀 아래' 기기를 틀 아래
            # BELOW_NEAR 밖이나 틀 옆에 놓으면 붙일 곳을 떼고 놓은 자리에 둔다(같은 날 사용자 지적: 멀리 옮겨도 '그룹 2(틀 아래)'로 남았다)
            within, bottom = vis["x"] <= cx <= vis["x"] + vis["w"], vis["y"] + vis["h"]
            near = within and cy > bottom and box["y"] + dy - bottom <= BELOW_NEAR
            if hit is None and not near and (om or mode != "process"):
                if om:
                    ops.append({"op": "set_office_at", "index": int(om.group(1))})
                else:
                    ops.append({"op": "set_host", "id": mm.group(1), "host": ""})
                keep, msg = True, "붙일 곳을 해제하고 끌어 놓은 자리에 두었습니다"
        if not ops:
            return {"ok": True, "changed": False}
        try:
            new = col
            for op in ops:
                new = apply_edit(new, prj, op)
            new = check_input(new, prj)
            save_input(self.dir, new, prj)
        except CollectionError as e:
            return {"ok": False, "errors": [str(e)]}
        new = self.collection()
        for m in ("group", "process"):                   # 순번 옮기기, 다른 틀로 간 상자는 버린다
            offs = load_offsets(self.dir, m)
            moved = carry_offsets(prj, col, new, offs, m)
            if keep and m == mode:                       # 틀 안 / 아래만 바꾼 것은 놓은 자리에 둔다(새 배치에서 그 자리까지의 거리)
                base = {k: v for k, v in moved.items() if k != bid}
                nb = next((b for b in layout_hw(prj, new, 1.0, base, False, mode)["boxes"] if b["id"] == bid), None)
                if nb is not None:                       # 틀 안이면 틀이 그 자리까지 늘어난다(layout_hw 의 틀 맞춤)
                    off = {"dx": round(box["x"] + dx - nb["x"]), "dy": round(box["y"] + dy - nb["y"])}
                    if off["dx"] or off["dy"]:
                        moved[bid] = off
            if moved != offs:
                save_offsets(self.dir, moved, m)
        self._canvas_sync(col, new)
        return {"ok": True, "changed": True, "message": msg}

    def hw_route(self, data: dict) -> dict:
        """끄는 동안 선의 예상 경로(2026-11-30 사용자 요청: 맞출 때 긴 안내선 대신 이어지는 선을 미리 보인다).
        boxes: 끄는 중의 위치 조정 전체 {식별자: {dx, dy}}, figure: group | process, ids: 끄는 상자, tol: (선택) 선을 곧게 하는 옮김을 찾을
        거리(그림 좌표). tol 을 주면 "straight": {"x", "y"}(hw_diagram.straight_snap)도 돌려준다. 저장한 위치로 그린 선과 다르고
        끄는 상자(그 틀에 든 상자 포함)에 닿는 선만 돌려준다 {"ok", "lines": [{"pts": [[x, y], ...], "dash"}]}(그림 좌표). 파일은 바꾸지 않는다.
        닿는 선만 주는 까닭(2026-11-30 사용자 지적 "선 미리보기가 이상하다"): 상자 하나를 옮겨도 TCP-IP 묶음선 등 여러 선의 좌표가 함께 바뀌어,
        바뀐 선을 모두 그리면 그림 전체에 파란 선이 깔렸다."""
        from hw_diagram import figure_mode, layout_hw, load_offsets
        boxes = data.get("boxes")
        if not isinstance(boxes, dict) or not all(isinstance(v, dict) and all(isinstance(v.get(a), (int, float)) and abs(v[a]) <= 20000
                                                                              for a in ("dx", "dy")) for v in boxes.values()):
            return {"ok": False, "errors": ["상자 위치 값이 올바르지 않습니다."]}
        prj, col = self.project(), self.collection()
        mode = figure_mode(col, data.get("figure") if data.get("figure") in ("group", "process") else None)
        key = lambda ln: tuple((round(x, 1), round(y, 1)) for x, y in ln["pts"])   # noqa: E731
        base = {key(ln) for ln in layout_hw(prj, col, 1.0, load_offsets(self.dir, mode), False, mode)["lines"]}
        geo = layout_hw(prj, col, 1.0, {k: {"dx": v["dx"], "dy": v["dy"]} for k, v in boxes.items()}, False, mode)
        ids = {i for i in data.get("ids") or [] if isinstance(i, str)}
        pad = 20                                           # 선 끝은 상자 가장자리에서 조금 떨어져 끝나기도 한다(점·화살촉 자리)
        rects = [(b["x"] - pad, b["y"] - pad, b["x"] + b["w"] + pad, b["y"] + b["h"] + pad) for b in geo["boxes"] + geo.get("handles", [])
                 if b["id"] in ids or b.get("frame") in ids]       # 선 손잡이(wire:)를 끌면 그 선이 예상 경로로 보인다
        holders = {b.get("frame") for b in geo["boxes"]} & ids     # 다른 상자를 품고 함께 옮기는 틀
        inner = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in geo["boxes"] if b["id"] in holders]

        def touches(ln) -> bool:                           # 선의 어느 토막이 끄는 상자(둘레 8)에 닿고, 바깥과 이어지는가
            pts = ln["pts"]
            if any(all(r[0] <= x <= r[2] and r[1] <= y <= r[3] for x, y in pts) for r in inner):
                return False                               # 틀 안에서 함께 움직이는 선(바깥과 잇지 않는다)은 그리지 않는다
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
                if any(x0 <= r[2] and x1 >= r[0] and y0 <= r[3] and y1 >= r[1] for r in rects):
                    return True
            return False
        out = {"ok": True, "lines": [{"pts": [[round(x, 1), round(y, 1)] for x, y in ln["pts"]], "dash": bool(ln.get("dash"))}
                                     for ln in geo["lines"] if key(ln) not in base and (not ids or touches(ln))]}
        tol = data.get("tol")
        if isinstance(tol, (int, float)) and 0 < tol <= 2000 and ids:   # 누른 채 멈춘 자리: 선을 곧게 하는 옮김(2026-11-30)
            from hw_diagram import straight_snap
            out["straight"] = straight_snap(geo, ids, float(tol))
        return out

    def save_hw_layout(self, data: dict) -> dict:
        """상자 위치 조정을 통째로 저장한다. boxes: {식별자: {dx, dy}}. 지금 구성에 없는 식별자는 버린다."""
        from hw_diagram import geometry_for_screen, save_offsets
        boxes = data.get("boxes")
        if not isinstance(boxes, dict) or not all(isinstance(v, dict) and all(isinstance(v.get(a), (int, float)) and abs(v[a]) <= 20000
                                                                              for a in ("dx", "dy")) for v in boxes.values()):
            return {"ok": False, "errors": ["상자 위치 값이 올바르지 않습니다."]}
        fig = data.get("figure") if data.get("figure") in ("group", "process") else None   # 그 그림의 위치 조정(그림마다 따로)
        from hw_diagram import figure_mode
        mode = figure_mode(self.collection(), fig)
        geo_boxes = geometry_for_screen(self.project(), self.collection(), False, mode)["boxes"]
        from hw_diagram import SIZE_KINDS
        known = {b["id"] for b in geo_boxes} | {"size:" + b["id"] for b in geo_boxes if b["kind"] in SIZE_KINDS}   # 틀·구역·설비 상자 크기
        save_offsets(self.dir, {k: v for k, v in boxes.items() if k in known}, mode)
        # 기존 '수정' 창의 그림(legacy). 그 창의 '저장'을 누르면 화면이 수정2 배치를 끈다(do: use, on: false. 마지막으로 저장한 방식을 따른다)
        return self.hw_geometry(bool(data.get("slots")), mode, legacy=True)

    def render_hw_file(self) -> dict:
        """2.1 HW 구성도 그림(hw.png)을 업체 폴더에 만든다."""
        col = self.collection()
        if not col["groups"]:
            return {"ok": False, "errors": ["수집 그룹이 없습니다. '수정' 창에서 먼저 정하십시오."]}
        out = self.dir / "hw.png"
        render_hw(self.project(), col).save(out)
        return {"ok": True, "file": str(out)}

    # ---- 2.8 표준연계(2026-11-30 사용자 요청: 사용자가 고친다. standard_diagram.layout_std, docs/collection.md 6.1)
    def std_state(self) -> dict:
        """표준연계 창의 처음 값: 저장한 표준연계(std), 없으면 자동 구성(default_std). saved 는 저장한 값이 있는가."""
        from standard_diagram import default_std, target_choices
        col = self.collection()
        return {"ok": True, "std": col.get("std") or default_std(self.project(), col), "saved": col.get("std") is not None,
                "auto": default_std(self.project(), col), "choices": target_choices(self.project(), col)}   # choices: 자동 구성의 체크 목록

    def std_png(self, std=None) -> bytes:
        """표준연계 그림(PNG). std 를 주면 저장하지 않은 값으로 그린다(창 미리 보기). 그릴 것이 없으면 빈 흰 그림."""
        from collection import normalize_std
        from standard_diagram import render
        col = dict(self.collection())
        if std is not None:
            col["std"] = normalize_std(std)
        im = render(self.project(), col) or Image.new("RGB", (400, 120), "white")
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()

    def save_std(self, data: dict) -> dict:
        """표준연계를 저장한다. {"std": 값} 또는 {"std": null}(자동으로 되돌리기). 다른 수집 구성 값은 그대로."""
        if "std" not in data:
            return {"ok": False, "errors": ["표준연계 값이 필요합니다."]}
        col = {k: v for k, v in self.collection().items() if k not in ("pictures", "headings", "renamed")}
        col["std"] = data["std"]
        try:
            save_input(self.dir, col, self.project())
        except CollectionError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True}

    def hw_png(self, slots: bool = False, fig: str | None = None, canvas: bool = False, legacy: bool = False) -> bytes:
        """2.1 HW 구성도 미리 보기(PNG). slots: 구성 모드(빈 자리만큼 비운 그림). fig: 그릴 그림(없으면 사업계획서에 넣는 그림).
        canvas: '수정2' 창의 그림(그 그림의 좌표 방식 배치로 그린다. 아직 쓰는 중이 아니어도. 배치가 없으면 지금 그림을 굳힌 것)"""
        from hw_diagram import render
        buf = io.BytesIO()
        if canvas:
            import hw_canvas as hc
            from hw_diagram import draw_hw, figure_mode
            prj, col = self.project(), self.collection()
            mode = figure_mode(col, fig)
            draw_hw(prj, col, hc.layout(prj, col, mode, hc.ensure(prj, col, mode)[0])).save(buf, "PNG")
            return buf.getvalue()
        if legacy:                                      # 기존 '수정' 창: 수정2 배치를 쓰는 그림이어도 위치 조정 그림
            from hw_diagram import figure_mode, load_offsets
            col = self.collection()
            mode = figure_mode(col, fig)
            render(self.project(), col, slots=slots, mode=mode, offsets=load_offsets(self.dir, mode)).save(buf, "PNG")
            return buf.getvalue()
        render(self.project(), self.collection(), slots=slots, mode=fig).save(buf, "PNG")
        return buf.getvalue()

    # ---- 데이터 집계 포인트 작업판(도면 작업판의 탭): 설치 위치도 + 집계 영역·상위 시스템·통신 방식(collect_diagram.py)
    def _collect_args(self):
        """지금 도면의 (기준정보, 수집 구성, 배치, 도면 id, 다른 도면에 놓인 그룹). 도면 그림이 없으면 배치가 None."""
        from collect_diagram import groups_elsewhere
        prj, col, meta, lay = self.project(), self.collection(), self.meta(), self.load()
        f = self.drawing_file(lay)
        if meta is None or f is None or not f.exists():
            return prj, col, None, None, set()
        others = [ly for m, ly in layouts(self.dir) if m["id"] != meta["id"]]
        return prj, col, lay, meta["id"], groups_elsewhere(prj, col, lay, others)

    def collect_geometry(self) -> dict:
        """작업판 값: 그림 크기, 옮길 수 있는 상자(상위 시스템 묶음, 집계 영역, 도면에 없는 그룹), 도면에 없는·다른 도면의 그룹."""
        from collect_diagram import geometry_for_screen
        prj, col, lay, did, skip = self._collect_args()
        if lay is None:
            return {"ok": True, "has_groups": bool(col["groups"]), "has_drawing": False, "w": 1, "h": 1, "boxes": [], "unused": [],
                    "areas": 0, "unplaced": [], "skipped": []}
        return {"ok": True, "has_groups": bool(col["groups"]), "has_drawing": True, **geometry_for_screen(prj, col, lay, self.dir, did, skip)}

    def save_collect_layout(self, data: dict) -> dict:
        """지금 도면의 위치 조정을 통째로 저장한다. boxes: {식별자: {dx, dy}}. 지금 그림에 없는 식별자는 버린다."""
        from collect_diagram import geometry_for_screen, save_offsets
        boxes = data.get("boxes")
        if not isinstance(boxes, dict) or not all(isinstance(v, dict) and all(isinstance(v.get(a), (int, float)) and abs(v[a]) <= 20000
                                                                              for a in ("dx", "dy")) for v in boxes.values()):
            return {"ok": False, "errors": ["상자 위치 값이 올바르지 않습니다."]}
        prj, col, lay, did, skip = self._collect_args()
        if lay is None:
            return {"ok": False, "errors": ["도면 그림이 없습니다."]}
        known = {b["id"] for b in geometry_for_screen(prj, col, lay, self.dir, did, skip)["boxes"] if b["kind"] != "link"}   # 표기 띠는 옮기지 않는다
        save_offsets(self.dir, did, {k: v for k, v in boxes.items() if k in known})
        return self.collect_geometry()

    def save_collect_zones(self, data: dict) -> dict:
        """지금 도면의 집계 원 목록을 통째로 저장한다. zones: [{id, to, rx?, ry?}] 또는 null(원을 지우고 수집 그룹의 자동 영역으로).
        원에 든 설비는 설치 위치도 배치 items[].area("@<id>")이므로 화면이 배치를 먼저 저장한다. 작업판 값을 돌려준다."""
        from collect_diagram import save_zones
        if not isinstance(data, dict) or "zones" not in data:
            return {"ok": False, "errors": ["집계 포인트 목록이 없습니다."]}
        prj, col, lay, did, skip = self._collect_args()
        if lay is None:
            return {"ok": False, "errors": ["도면 그림이 없습니다."]}
        try:
            save_zones(self.dir, did, data["zones"])
        except ValueError as e:
            return {"ok": False, "errors": [str(e)]}
        return self.collect_geometry()

    def collect_png(self, draw_items: bool = True) -> bytes | None:
        """지금 도면의 데이터 집계 포인트 그림(PNG, 파일로 저장하지 않는다). 도면 그림이 없으면 None.
        draw_items 가 거짓이면 설비 표시를 뺀다(작업판은 설비를 화면에서 그려 끄는 동안 바로 움직인다)."""
        from collect_diagram import render as render_collect
        prj, col, lay, did, skip = self._collect_args()
        if lay is None:
            return None
        buf = io.BytesIO()
        render_collect(prj, col, lay, self.dir, None, None, did, skip, draw_items).save(buf, "PNG")
        return buf.getvalue()

    def collect_out_name(self) -> str:
        """만든 데이터 집계 포인트 그림의 파일 이름: 첫 도면은 collect.png, 그 밖에는 collect_<id>.png."""
        m = self.meta()
        return "collect.png" if not m or m["layout"] == "layout.json" else f"collect_{m['id']}.png"

    def element_image(self, sig: str) -> bytes | None:
        """꾸밈 요소 그림(PNG, 투명 바탕). sig 는 state 의 element_boxes 가 알려 준 값이다. 없으면 None."""
        prj, lay = self.project(), self.load()
        drawing = self.drawing_file(lay)
        width = None
        if drawing is not None and drawing.exists():
            with Image.open(drawing) as im:
                width = im.width
        new_hex, existing_hex = project_colors(prj)
        for el, box in zip(elements_of(lay, width), element_boxes(prj, lay, width)):
            if box["sig"] == sig:
                buf = io.BytesIO()
                draw_element(prj, el, new_hex, existing_hex, ELEMENT_SCALE, style_of(lay)).save(buf, "PNG")
                return buf.getvalue()
        return None

    # ---- 도면에서 장소 찾기와 자동 배치(room_find.py, 2026-11-25 사용자 결정 docs/location_table.md)
    # 오래 걸리는 작업의 진행률(2026-11-26 사용자 요청, job_progress.py): 시작할 때 시각과 보통 걸리는 시간을 두고, 상태를 물을 때 % 를 붙인다
    def _job_start(self, kind: str) -> dict:
        from job_progress import expected_seconds
        return {"kind": kind, "t0": time.monotonic(), "expect": expected_seconds(self.dir, kind)}

    def _job_done(self, job: dict) -> None:
        from job_progress import record
        if job.get("t0"):
            record(self.dir, job["kind"], time.monotonic() - job["t0"])

    @staticmethod
    def _job_view(job: dict) -> dict:
        """화면에 줄 작업 상태: 실행 중이면 경과 초(elapsed)와 진행률(pct), 끝났으면 pct 100."""
        from job_progress import estimate
        out = {k: v for k, v in job.items() if k not in ("t0", "expect")}
        if job.get("state") == "running" and job.get("t0"):
            el = time.monotonic() - job["t0"]
            out["elapsed"] = int(el)
            out["pct"] = estimate(job.get("kind", ""), el, job.get("expect", 120), job.get("step", ""))
        elif job.get("state") == "done":
            out["pct"] = 100
        return out

    def rooms_status(self) -> dict:
        """진행 상태와, 지금 도면에서 찾아 둔 장소·설치 위치 맞춤. {"state", "step", "error", "found", "names", "mapping"}"""
        from room_find import cached_rooms, match_rooms
        drawing = self.drawing_file()
        found = cached_rooms(self.dir, drawing) if drawing is not None and drawing.exists() else None
        if found:                                   # 도면에서 고른 자리(spots)는 2026-12-02 사용자 지시로 쓰지 않는다(rooms.json 에 남아도 무시)
            found = {**found, "rooms": list(found.get("rooms") or []), "read": bool(found.get("at"))}
            found.pop("spots", None)
            if not found["rooms"]:
                found = None
        names = self.project().columns
        return {"ok": True, **self._job_view(self._rooms), "has_drawing": drawing is not None and drawing.exists(), "found": found,
                "names": names, "mapping": match_rooms(names, found["rooms"]) if found else {}}

    def frame_info(self, meta: dict, lay: dict, prj) -> dict:
        """작업판에 도면 여러 장을 한 화면에 띄울 때 쓰는 값(2026-12-02 사용자 요청): 도면 그림 크기 w·h, 틀 자리 pos(없으면 화면이
        차례로 놓는다), 그림 영역 bounds(도면 좌표, 미리 보기 그림이 덮는 곳), 미리 보기 그림을 다시 받을지 가르는 sig."""
        f = self.dir / lay["drawing"] if lay.get("drawing") else None
        if f is None or not f.exists():
            return {}
        with Image.open(f) as im:
            w, h = im.size
        stamps = [p.stat().st_mtime_ns for p in (f, self.dir / meta["layout"], self.dir / "project.json", self.dir / "overrides.json")
                  if p.exists()]
        return {"w": w, "h": h, "pos": meta.get("pos"), "bounds": canvas_bounds(prj, lay, (w, h)), "sig": format(hash(tuple(stamps)) & 0xFFFFFFFF, "x")}

    def drawing_view(self, did: str) -> bytes | None:
        """도면 did 의 설치 위치도 미리 보기(작업판에서 고르지 않은 도면 틀에 보인다, 2026-12-02). 배치·도면이 바뀌지 않으면 다시 그리지 않는다."""
        meta = find_drawing(self.dir, did)
        if meta is None:
            return None
        lay = load_layout(self.dir, meta["layout"])
        prj = self.project()
        info = self.frame_info(meta, lay, prj)
        if not info:
            return None
        cache = self.__dict__.setdefault("_views", {})
        if cache.get(did, (None,))[0] != info["sig"]:
            im = render_layout(prj, lay, self.dir, None, scale=1)
            buf = io.BytesIO()
            im.save(buf, "PNG")
            cache[did] = (info["sig"], buf.getvalue())
        return cache[did][1]

    def rooms_regions(self, did: str | None = None) -> dict:
        """설비 정보 창의 도면에 그릴 설치 위치 경계(2026-12-02 사용자 요청: 설치 위치가 표로만 있어 도면의 어디인지 모호했다).
        도면 did(없으면 지금 도면)에서 Claude 로 찾아 둔 장소(rooms.json)를 설치 위치에 맞추고, 그 장소의 방 모양을 돌려준다.
        {"drawing_id", "name", "size", "read", "regions": {설치 위치: [x0, y0, x1, y1]}, "outlines": {설치 위치: [[x, y], ...]},
        "drawings": [{id, name}]}. 도면을 읽지 않았으면 regions·outlines 는 비고 read 는 False.
        outlines 는 방 모양 다각형이다(room_find.room_shape, 2026-12-02 사용자 지시: 방은 사각형이 아니라 대각선 벽·다각형일 수 있다.
        경계 상자로 그려 ㄱ자 방이 안쪽의 다른 방까지 덮었다). regions 는 그 다각형의 경계 상자다."""
        from PIL import Image
        from room_find import cached_rooms, match_rooms, room_shape
        drawings = [{"id": d["id"], "name": d["name"]} for d in list_drawings(self.dir)]
        meta = find_drawing(self.dir, did) if did else self.meta()
        if meta is None:
            return {"ok": True, "drawing_id": None, "drawings": drawings, "regions": {}, "read": False}
        lay = load_layout(self.dir, meta["layout"])
        drawing = self.dir / lay["drawing"] if lay.get("drawing") else None
        out = {"ok": True, "drawing_id": meta["id"], "name": meta["name"], "drawings": drawings, "regions": {}, "outlines": {}, "read": False}
        if drawing is None or not drawing.exists():
            return out
        with Image.open(drawing) as im:
            out["size"] = list(im.size)
            entry = cached_rooms(self.dir, drawing)
            rooms = list(entry.get("rooms") or []) if entry else []
            if not rooms:
                return out
            out["read"] = True
            names = self.project().columns           # 설치 위치 이름을 바꾸면 다시 맞춘다(2026-12-02 점검: 옛 이름의 경계가 남았다)
            key = (str(drawing), drawing.stat().st_mtime, json.dumps(rooms, sort_keys=True, ensure_ascii=False), json.dumps(names, ensure_ascii=False))
            cache = getattr(self, "_regions_cache", {})
            if key not in cache:
                outlines = {loc: room_shape(im, rooms[i]["box"], rooms[i].get("outline")) for loc, i in match_rooms(names, rooms).items()}
                regions = {loc: [min(x for x, _ in sh), min(y for _, y in sh), max(x for x, _ in sh), max(y for _, y in sh)]
                           for loc, sh in outlines.items()}
                cache = {key: (regions, outlines)}      # 도면·장소가 바뀌지 않으면 다시 채우지 않는다(채우기는 장소마다 수십 ms)
                self._regions_cache = cache
            out["regions"], out["outlines"] = cache[key]
        return out

    def rooms_preview(self, did: str | None = None, eq: str | None = None, qty=None, items=None) -> dict:
        """설비 정보 창의 도면에 보일 이 설비의 자리(2026-12-03 사용자 요청, room_find.preview_points). 배치는 고치지 않는다.
        did: 도면(없으면 지금 도면). eq: 설비 식별자(새 설비면 없음). qty: {"new": {설치 위치: 수}, "existing": {...}}(창에 넣은 값).
        items: 화면에 있는 그 도면의 배치(주면 저장된 배치 대신 쓴다. 화면은 지금 도면일 때 보낸다).
        {"ok", "points": [{"kind", "x", "y", "location", "placed"}], "removed": 저장하면 지울 표시 수, "r": 표시 반지름(도면 화소)}.
        줄인 위치에 넘치게 놓인 표시는 points 에 넣지 않는다(저장하면 지운다, 2026-12-03). 장소를 읽지 않은 도면이면 놓인 표시만."""
        from layout import CARD, DOT_R
        from room_find import cached_rooms, match_rooms, preview_points
        meta = find_drawing(self.dir, did) if did else self.meta()
        lay = load_layout(self.dir, meta["layout"]) if meta else {}
        if isinstance(items, list):                 # 화면의 배치(저장 전일 수 있다, 2026-12-03 화면 점검: 저장 직후 옛 배치로 셌다)
            lay = {**lay, "items": [it for it in items if isinstance(it, dict)]}
        drawing = self.dir / lay["drawing"] if lay.get("drawing") else None
        if drawing is None or not drawing.exists():
            return {"ok": True, "points": [], "r": 0}
        clean = {k: {str(loc): n for loc, n in ((qty or {}).get(k) or {}).items() if isinstance(n, int) and not isinstance(n, bool) and n > 0}
                 for k in ("new", "existing")} if isinstance(qty, dict) else {}
        prj = self.project()
        rooms = list((cached_rooms(self.dir, drawing) or {}).get("rooms") or [])
        shapes = self.rooms_regions(meta["id"]).get("outlines") if rooms else None   # 방 모양은 경계 그리기와 같은 것(기억해 둔 값)
        with Image.open(drawing) as im:
            card = card_size(lay, im.width)
            r = preview_points(prj, lay, rooms, match_rooms(prj.columns, rooms) if rooms else {}, im, card, str(eq) if eq else None, clean, shapes)
        return {"ok": True, "points": r["points"], "removed": len(r["excess"]), "r": round(DOT_R * card / CARD, 1)}

    def rooms_find(self, auto: bool = False) -> dict:
        """지금 도면 그림을 Claude 로 읽는다(따로 실행하고 화면은 상태를 묻는다). 설치 위치 창의 "도면 읽기"를 누르거나, 도면을 올린 뒤
        화면이 auto=True 로 부른다(2026-12-02 사용자 결정: 도면을 올리면 장소를 읽어 두어 '도면 읽기'를 먼저 누르지 않아도 고를 수 있게 한다).
        auto 는 도면이 없거나, 이미 읽은 도면이거나, 읽는 중이거나, Claude 에 로그인되어 있지 않으면 묻지 않고 넘어간다({"ok": True, "started": False})."""
        drawing = self.drawing_file()
        skip = {"ok": True, "started": False}
        if drawing is None or not drawing.exists():
            return skip if auto else {"ok": False, "errors": ["도면 그림이 없습니다. 도면 그림을 업로드하십시오."]}
        if auto:
            from room_find import cached_rooms
            if (cached_rooms(self.dir, drawing) or {}).get("rooms"):
                return skip
        names = self.project().columns
        with self._rooms_lock:
            if self._rooms["state"] == "running":
                return skip if auto else {"ok": False, "errors": ["도면을 읽는 중입니다. 끝난 뒤 다시 하십시오."]}
            self._rooms = {"state": "running", "step": "시작하는 중", "error": "", **self._job_start("rooms")}

        def work() -> None:
            from room_find import RoomError, find_rooms
            try:
                if auto and self.rooms_runner is None:
                    from plan_review import auth_status   # 로그인 창은 띄우지 않는다(설치 위치 창의 '도면 읽기'가 띄운다)
                    if auth_status().get("logged_in") is False:
                        self._rooms = {"state": "idle", "step": "", "error": ""}
                        return
                find_rooms(self.dir, drawing, names, runner=self.rooms_runner, progress=lambda t: self._rooms.update(step=t))
                self._job_done(self._rooms)
                self._rooms = {"state": "done", "step": "", "error": ""}
            except RoomError as e:
                self._rooms = {"state": "error", "step": "", "error": str(e)}
            except Exception as e:                  # noqa: BLE001  (화면에 실패를 알린다)
                self._rooms = {"state": "error", "step": "", "error": f"{type(e).__name__}: {e}"}

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "started": True}

    def _place_only(self, prj, lay, rooms, maps, drawing, others, only, meta) -> dict:
        """설비 정보에서 저장한 설비의 위치별 수량을 지금 도면에 맞춘다(rooms_place 의 only). 설비 정보 창의 도면과 같은 계산
        (room_find.preview_points)으로, 모자란 수는 방 안에 새로 놓고(placements), 그 방의 수량보다 많이 놓인 표시는 지운다(removes,
        2026-12-03 사용자 요청: 전처리실 2대를 더해 저장한 뒤 0으로 줄여 저장해도 도면에 2대가 남았다). 놓인 표시는 옮기지 않고 표시 크기도
        그대로다. 새로 놓는 수는 설비 전체 수량에서 다른 도면과 이 도면에 남는 표시를 뺀 수를 넘지 않는다.
        meta: 자동으로 맞춘 장소면 그 도면(방 모양은 rooms_regions 의 것을 쓴다), 사람이 맞춤을 준 경우 None."""
        from legend import legend_items
        from room_find import preview_points
        placeable = {e.id for e in legend_items(prj) if e.cost_type == "HW"}
        shapes = self.rooms_regions(meta["id"]).get("outlines") if meta else None
        items = lay.get("items") or []
        placements, removes, notes = [], [], []
        with Image.open(drawing) as im:
            card = card_size(lay, im.width)
            for e in prj.hw_items:
                if e.id not in only or e.id not in placeable:
                    continue
                r = preview_points(prj, lay, rooms, maps, im, card, e.id, {"new": e.qty_new, "existing": e.qty_existing}, shapes)
                removes += [{"index": i, "eq": e.id, "x": items[i]["x"], "y": items[i]["y"]} for i in r["excess"]]
                notes += r["notes"]
                for kind, total in (("new", e.new_total), ("existing", e.existing_total)):
                    left = total - sum(1 for it in others if it.get("eq") == e.id and it.get("kind") == kind)                         - sum(1 for p in r["points"] if p["placed"] and p["kind"] == kind)
                    plan = [p for p in r["points"] if not p["placed"] and p["kind"] == kind][:max(0, left)]
                    placements += [{"eq": e.id, "kind": kind, "x": p["x"], "y": p["y"], "location": p["location"]} for p in plan]
        counts: dict = {}
        for p in placements:
            counts[p["location"]] = counts.get(p["location"], 0) + 1
        return {"placements": placements, "removes": removes, "moves": [], "notes": notes, "counts": counts, "card": card}

    def rooms_place(self, mapping, only=None, keep=False) -> dict:
        """찾아 둔 장소에 설치 위치별 수량을 다시 놓을 자리(room_find.replace_placements: 이미 놓인 표시는 옮기고 모자라면 새로 놓는다,
        2026-11-26 사용자 요청). 배치는 화면이 고친다(실행 취소 한 번).
        mapping: {설치 위치: 장소 번호 또는 null}. 없으면 자동으로 맞춘 것을 쓴다.
        only: [설비 식별자] 를 주면 그 설비만 남은 수량을 놓는다(놓인 표시는 옮기지 않고 표시 크기도 그대로, 2026-11-30 사용자 요청: 설비 정보에서
        설치 위치 수량을 정하고 저장하면 도면에도 놓는다). 줄인 위치의 넘치는 표시는 removes 로 지운다(2026-12-03, _place_only). 찾아 둔 장소가 없으면 {"ok": True, "norooms": True}(화면은 조용히 넘어간다).
        keep: 놓인 표시는 옮기지 않고 남은 수량만 놓는다(표시 크기도 그대로, room_find.plan_placements). 자세히 창 '자동 배치'의 기본
        (2026-12-04 기능 점검: 확인 없이 손으로 놓은 표시 20개를 모두 옮겼다). keep 이 아니면 놓인 표시도 방 안으로 다시 놓는다."""
        from room_find import cached_rooms, match_rooms, plan_placements, room_fit
        prj, lay, meta = self.project(), self.load(), self.meta()
        drawing = self.drawing_file(lay)
        found = cached_rooms(self.dir, drawing) if drawing is not None and drawing.exists() else None
        rooms = list((found or {}).get("rooms") or [])
        if not rooms and only:
            return {"ok": True, "norooms": True, "placements": [], "moves": [], "notes": []}
        if not rooms:
            return {"ok": False, "errors": ["'설치 위치' 창의 '도면 읽기'로 도면의 장소를 먼저 찾으십시오."]}
        if isinstance(mapping, dict):
            maps = {str(k): (int(v) if isinstance(v, int) or (isinstance(v, str) and v.isdigit()) else None) for k, v in mapping.items()}
        else:
            maps = match_rooms(prj.columns, rooms)
        others = [it for m, ly in layouts(self.dir) if not meta or m["id"] != meta["id"] for it in ly.get("items", [])]
        if only:
            return {"ok": True, **self._place_only(prj, lay, rooms, maps, drawing, others, [str(x) for x in only],
                                                   None if isinstance(mapping, dict) else meta), "only": True}
        with Image.open(drawing) as im:
            if keep:                                   # 남은 수량만: 표시 크기는 지금 것
                card = card_size(lay, im.width)
                return {"ok": True, **plan_placements(prj, lay, rooms, maps, im, card, others), "card": card, "keep": True}
            # 방 크기에 맞춘 표시 지름(fit)을 정하고 표시 크기를 그 '자동' 크기로 되돌린 뒤 놓는다(2026-11-27 사용자 요청).
            # 화면은 받은 fit 을 배치에 넣고 지정한 크기(card)를 지운다. 사용자가 크기를 바꿔도 '자동'이 이 크기로 돌아온다
            fit = room_fit(prj, lay, rooms, maps, im)
            auto = {k: v for k, v in lay.items() if k != "card"}
            if fit:
                auto["fit"] = fit
            else:
                auto.pop("fit", None)
            card = card_size(auto, im.width)
            r = plan_placements(prj, auto, rooms, maps, im, card, others, replace=True)
        return {"ok": True, **r, "fit": fit, "card": card}

    def set_locations(self, names, renamed) -> dict:
        """설치 위치(설비 표의 열, 2.2 설치 수량 열)를 정한다(master_edit.set_locations). 입력 오류는 화면 문장으로 돌려준다."""
        from master_edit import set_locations
        moved: dict[str, int] = {}
        renames: dict[str, dict] = {}
        try:
            prj = set_locations(self.dir, names, renamed if isinstance(renamed, dict) else None, moved, renames)
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}
        # unassigned: 뺀 위치에 있던 수량을 '미정'으로 돌린 대수 {위치: 대수}(2026-11-26). renamed: 이름을 바꿔 수량을 옮긴 것
        # {이전 이름: {"to", "qty", "merged"}}(2026-12-02). 화면이 알린다
        return {"ok": True, "locations": prj.locations, "unassigned": moved, "renamed": renames}

    def edit_equipment(self, action: str, eq_id: str | None, data: dict | None = None,
                       filename: str = "", body: bytes = b"") -> dict:
        """설비 추가(add)·수정(update)·삭제(delete)·그림 올리기(image)·라이브러리 사진 고르기(library, data={"path"}).
        입력 오류는 화면에 보여 줄 문장으로 돌려준다."""
        try:
            if action == "add":
                return {"ok": True, "id": add_equipment(self.dir, data or {}).id}
            if action == "update":
                from master_edit import drop_zero_placements
                eid = update_equipment(self.dir, eq_id, data or {}).id
                return {"ok": True, "id": eid, "removed_items": drop_zero_placements(self.dir, eid)}
            if action == "delete":
                return {"ok": True, "removed_items": delete_equipment(self.dir, eq_id)}
            if action == "image":
                return {"ok": True, "file": set_equipment_image(self.dir, eq_id, filename, body).name}
            if action == "image_clear":             # 이미지 빼기(2026-11-30)
                from master_edit import clear_equipment_image
                return {"ok": True, "removed": clear_equipment_image(self.dir, eq_id)}
            if action == "library":                 # 라이브러리 사진을 골라 고객사 폴더로 복사(그림 올리기와 같다)
                from library import LibraryError, read_library
                rel = str((data or {}).get("path", ""))
                try:
                    picture = read_library(rel, pdir=self.dir)          # 다른 고객사 설비 그림("고객사/...")도 고른다(2026-12-02)
                except LibraryError as e:
                    return {"ok": False, "errors": [str(e)]}
                return {"ok": True, "file": set_equipment_image(self.dir, eq_id, Path(rel).name, picture).name}
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": False, "errors": ["없는 주소입니다"]}

    # ---- 라이브러리 사진(library.py). NAS 아이콘 폴더에는 새 파일만 더한다(add_icon)
    def library_list(self, name: str, find: str = "") -> dict:
        """name: 설비 이름(같은·비슷한 것 먼저). find: 찾기 칸의 글자(주면 그 글자와 비슷한 것만, 비슷한 순서). source: "icons"(아이콘 폴더) 또는 "library"."""
        from library import LibraryError, icon_dir, list_library
        try:
            # 같은 작업 폴더의 다른 고객사 설비 그림도 함께(2026-12-02 사용자 요청, 항목의 company 에 업체명)
            items = list_library(find, close_only=True, pdir=self.dir) if find.strip() else list_library(name, pdir=self.dir)
        except LibraryError as e:
            return {"ok": False, "errors": [str(e)]}
        folder = icon_dir()
        return {"ok": True, "items": items, "icon_dir": str(folder) if folder else "",
                "source": "icons" if items and items[0]["path"].startswith("아이콘/") else "library"}

    def library_add(self, name: str, filename: str, body: bytes) -> dict:
        """아이콘 폴더에 명칭과 그림을 더한다(library.add_icon, 같은 명칭은 "명칭 (2)")."""
        from library import LibraryError, add_icon
        try:
            return {"ok": True, **add_icon(name, filename, body)}
        except LibraryError as e:
            return {"ok": False, "errors": [str(e)]}

    def equipment_presets(self) -> dict:
        """설비 추가 창의 명칭 ▼ 목록(library.equipment_presets). 라이브러리에 닿지 못해도 다른 고객사에서 쓴 설비는 돌려준다."""
        from library import equipment_presets
        return {"ok": True, **equipment_presets(self.dir)}

    def library_file(self, rel: str) -> bytes | None:
        from library import LibraryError, read_library
        try:
            return read_library(rel, pdir=self.dir)
        except (LibraryError, OSError):
            return None

    def save_funding(self, funding) -> dict:
        """4.1 설비 행의 재원 금액(master_edit.set_funding, {"hw"|"nw": {"gov", "cash", "kind"}} 원). 비우면 문서의 현금·현물을
        그대로 두는 방식으로 돌아간다."""
        from master_edit import set_funding
        try:
            prj = set_funding(self.dir, funding)
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True, "funding": prj.funding}

    # ---- 범례: 번호 순서, 범례 포함, 모양
    def save_legend(self, data: dict) -> dict:
        try:
            set_legend(self.dir, data)
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True}

    def legend_png(self, data: dict | None = None) -> bytes:
        """범례 미리 보기(PNG). data 를 주면 저장하지 않은 설정(numbering, in_legend, legend)으로 그린다."""
        import tempfile
        from legend import default_in_legend, normalize_legend_style
        prj = self.project()
        if data:
            by_id = {e.id: e for e in prj.equipment}
            prj.numbering = [x for x in data.get("numbering", prj.numbering) if x in by_id]
            for k, v in (data.get("in_legend") or {}).items():
                if k in by_id and isinstance(v, bool):
                    by_id[k].in_legend = None if v == default_in_legend(by_id[k]) else v
            try:
                prj.legend = normalize_legend_style(data.get("legend", prj.legend))
            except ValueError:
                pass
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "legend.png"
            render_legend(prj, str(out))
            return out.read_bytes()

    def plan_legend(self, pid: str) -> dict:
        """사업계획서 버전의 범례 그림 위치와 그 그림에서 짐작한 모양(머리줄 색, 단 수). 등록할 때 저장해 둔 것을 읽는다
        (legend.read_plan_legend, 2026-12-04 사용자 요청: 범례 창이 열 때마다 문서를 열어 오래 걸렸다)."""
        from legend import read_plan_legend
        return read_plan_legend(self.dir, pid)

    def plan_bin(self, pid: str, href: str) -> bytes | None:
        """사업계획서 안의 그림 파일(BinData) 내용. 문서 반영 창과 범례 창에서 문서의 그림을 보여 줄 때 쓴다."""
        from hwpx_doc import HwpxDoc
        from legend import plan_legend_image
        src = plan_hwpx(self.dir, pid)
        if src is None or not href.startswith("BinData/"):
            return None
        saved = plan_legend_image(self.dir, pid, href)          # 범례 그림은 저장해 둔 사본(문서를 열지 않는다)
        return saved if saved is not None else HwpxDoc(str(src)).data.get(href)

    def set_colors(self, new: str | None, existing: str | None) -> dict:
        """신규·기존 장비 색(#RRGGBB 또는 미리 정한 색 이름)을 project.json 과 overrides.json 에 저장한다."""
        prj = self.project()
        try:
            new_hex, existing_hex = project_colors(prj, new, existing)
        except ValueError as e:
            return {"ok": False, "errors": [str(e)]}
        prj.new_color, prj.existing_color = new_hex, existing_hex
        save_master(self.dir, prj, "색 변경")
        return {"ok": True, "new_color": new_hex, "existing_color": existing_hex}

    # ---- 관리: 삭제한 설비, 마스터 사본, 설비 그림 모으기
    def manage(self) -> dict:
        prj = self.project()
        hist = [{**h, "who": who(h)} for h in read_history(self.dir)]    # 변경 기록(history.py, 2026-12-03)
        return {"ok": True, "removed": list_removed(self.dir), "backups": list_backups(self.dir), "history": hist,
                "external_images": [e.name for e in external_images(prj)]}

    def manage_action(self, action: str, data: dict) -> dict:
        try:
            if action == "restore-equipment":
                return {"ok": True, "id": restore_equipment(self.dir, str(data.get("trash_id", ""))).id}
            if action == "restore-backup":
                return {"ok": True, "files": restore_backup(self.dir, str(data.get("name", "")))}
            if action == "collect-images":
                return {"ok": True, **collect_images(self.dir)}
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": False, "errors": ["없는 주소입니다"]}

    # ---- 견적서와 기준정보 다시 만들기(docs/web_only.md 4장, master_edit)
    def quotes(self) -> dict:
        try:
            return {"ok": True, "quotes": list_quotes(self.dir), "catalog": str(catalog_file())}
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}

    def quote_action(self, action: str, file: str = "", data: dict | None = None, body: bytes = b"", replace: bool = False) -> dict:
        """견적서 올리기(add)·시트 바꾸기(sheet)·목록에서 빼기(remove). 같은 이름이 있으면 exists 를 붙여 돌려준다."""
        try:
            if action == "add":
                r = add_quote(self.dir, file, body, replace)
            elif action == "sheet":
                r = set_quote_sheet(self.dir, file, str((data or {}).get("sheet", "")))
            elif action == "remove":
                r = remove_quote(self.dir, file)
            else:
                return {"ok": False, "errors": ["없는 주소입니다"]}
        except QuoteExists as e:
            return {"ok": False, "exists": True, "errors": [str(e)]}
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}
        self._quote_qty = None                     # 견적 수량을 다시 읽게 한다
        return {"ok": True, **(r or {})}

    def company_copy(self, source: str, parts: list, apply: bool) -> dict:
        """다른 고객사(source: 같은 작업 폴더의 고객사 폴더 이름)에서 복사한다. apply 가 거짓이면 바뀔 내용만(docs/company_copy.md)."""
        from company_copy import CopyError, copy_company, plan
        src = self.dir.parent / source
        if not source or Path(source).name != source:          # 폴더 이름만 받는다(경로 거부)
            return {"ok": False, "errors": ["원본 고객사를 고르십시오."]}
        try:
            if not apply:
                return {"ok": True, **plan(src, self.dir, parts)}
            r = copy_company(src, self.dir, parts)
        except CopyError as e:
            return {"ok": False, "errors": [str(e)]}
        self._quote_qty, self._check = None, {}              # 기준정보가 바뀌었으므로 다시 만든다
        if find_drawing(self.dir, self.drawing_id) is None:
            self.drawing_id = None
        return {"ok": True, **r}

    def rebuild_master(self, apply: bool) -> dict:
        try:
            r = rebuild_master(self.dir, apply)
        except MasterError as e:
            return {"ok": False, "errors": [str(e)]}
        if r["applied"]:
            self._quote_qty, self._check = None, {}    # 기준정보가 바뀌었으므로 견적 수량과 도구 대조를 다시 만든다
        return {"ok": True, **r}

    # ---- 사업계획서 값 가져오기(docs/doc_import.md): 문서에서 고친 설비 값을 기준정보로
    def plan_import(self, doc: str, picks: list | None = None) -> dict:
        """picks 가 None 이면 후보만(저장하지 않는다), 목록이면 그 후보를 가져온다. doc: 사업계획서 버전 id."""
        from doc_import import DocImportError, apply, candidates
        from form_config import open_doc
        src = plan_hwpx(self.dir, doc)
        if src is None:
            return {"ok": False, "errors": ["한글 변환을 마친 사업계획서 버전을 선택하십시오."]}
        d = open_doc(src, self.dir)
        if picks is None:
            return {"ok": True, **candidates(d, self.project(), self.dir)}
        if self._sync["state"] == "running":
            return {"ok": False, "errors": ["문서 반영이 끝난 뒤 가져오십시오."]}
        try:
            r = apply(self.dir, d, [p for p in picks if isinstance(p, dict)])
        except DocImportError as e:
            return {"ok": False, "errors": [str(e)]}
        self._quote_qty, self._check = None, {}        # 기준정보가 바뀌었으므로 견적 수량과 도구 대조를 다시 만든다
        return {"ok": True, **r}

    # ---- 문서 반영: 오래 걸릴 수 있어 따로 돌리고, 화면이 진행 상태를 물어본다
    def sync_plan(self, doc: str) -> dict:
        """문서 반영 창의 항목 목록(sync_plan.plan). doc: 사업계획서 버전 id.
        반영 전 점검은 빼고 돌려준다(오래 걸려 창이 늦게 떴다). 화면이 이어서 sync_check 로 묻는다."""
        from sync_plan import plan
        src = plan_hwpx(self.dir, doc)
        if src is None:
            return {"ok": False, "errors": ["반영할 사업계획서 버전을 선택하십시오(한글 변환을 마친 버전만 선택할 수 있습니다)."]}
        return {"ok": True, **plan(self.dir, src, doc, check=False)}

    def sync_preview(self, doc: str, key: str, picked: list | None = None) -> dict:
        """반영 창의 미리 보기(2026-12-04 사용자 요청): 항목 key 하나를 반영했을 때의 기존 문서 내용과 수정안(sync_preview.py).
        문서·기준정보는 바꾸지 않는다. picked: 창에서 고른 항목(양식 초안을 함께 골랐는지 본다)."""
        from sync_preview import preview
        src = plan_hwpx(self.dir, doc)
        if src is None:
            return {"ok": False, "errors": ["반영할 사업계획서 버전을 선택하십시오(한글 변환을 마친 버전만 선택할 수 있습니다)."]}
        if not key:
            return {"ok": False, "errors": ["미리 볼 항목을 선택하십시오."]}
        p = find_plan(self.dir, doc) or {}
        name = str(p.get("version") or "") + (f"({p['source']})" if p.get("source") and p.get("source") != p.get("version") else "")
        try:     # source: "기존 문서"를 읽은 파일(반영 창에서 고른 버전)
            return {"ok": True, "source": name or src.name, **preview(self.dir, src, key, [str(x) for x in picked or []])}
        except Exception as e:     # 미리 보기를 못 만들어도 반영은 할 수 있다. 원인을 화면에 보인다
            return {"ok": False, "errors": [f"미리 보기를 만들지 못했습니다: {type(e).__name__}: {e}"]}

    def sync_check(self, doc: str) -> dict:
        """문서 반영 창의 반영 전 점검(sync_plan.plan_check). 항목 목록을 보인 뒤 화면이 따로 묻는다."""
        from sync_plan import plan_check
        src = plan_hwpx(self.dir, doc)
        if src is None:
            return {"ok": False, "errors": ["반영할 사업계획서 버전을 선택하십시오(한글 변환을 마친 버전만 선택할 수 있습니다)."]}
        return {"ok": True, **plan_check(self.dir, src)}

    def start_sync(self, doc: str, pdf: bool, change_table: bool, only: list[str] | None = None) -> dict:
        """doc: 사업계획서 버전 id(plans.json). 그 버전의 .hwpx 를 원본으로 문서 반영을 따로 실행한다.

        only: 반영할 항목(문서 반영 창에서 고른 것). None 이면 모두. 빈 목록이면 거부한다."""
        src, plan = plan_hwpx(self.dir, doc), find_plan(self.dir, doc)
        if src is None:
            return {"ok": False, "errors": ["반영할 사업계획서 버전을 선택하십시오(한글 변환을 마친 버전만 선택할 수 있습니다)."]}
        if only is not None and not only:
            return {"ok": False, "errors": ["반영할 항목을 하나 이상 선택하십시오."]}
        template = self.template() if change_table else None
        if change_table and template is None:
            return {"ok": False, "errors": [f"수정전후 대비표 양식({TEMPLATE_NAME})이 없습니다."]}
        with self._sync_lock:
            if self._sync["state"] == "running":
                return {"ok": False, "errors": ["문서 반영이 이미 실행 중입니다."]}
            self._sync = {"state": "running", "step": "시작하는 중", "result": None, "error": "", **self._job_start("sync")}

        def work() -> None:
            from sync_run import run_sync
            try:
                stem = src.stem if not plan["file"].startswith("plans/") else re.sub(r'[<>:"/\\|?*\s]+', "_", plan["version"])
                out = self.dir / OUT_DIR / f"{stem}_synced.hwpx"
                r = run_sync(self.dir, src, out, change_table=template, pdf=pdf, pdf_required=False,
                             progress=lambda text: self._sync.update(step=text), only=only, state_key=doc,
                             fill_pictures=True)
                # doc·version·at: 반영 창을 다시 열었을 때 어느 문서를 언제 반영한 결과인지 보인다(2026-11-25)
                result = {"changes": r["changes"], "notes": r["notes"], "applied": r["applied"], "budget": r["budget"],
                          "files": {k: (v.name if v else None) for k, v in r["files"].items()},
                          "doc": doc, "version": plan["version"], "at": time.strftime("%m-%d %H:%M")}
                self._job_done(self._sync)
                self._sync.update(state="done", step="끝났습니다", result=result)
            except Exception as e:     # 화면에 원인을 보여 준다
                self._sync.update(state="error", step="", error=f"{type(e).__name__}: {e}")

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def sync_status(self) -> dict:
        return {"ok": True, **self._job_view(self._sync)}

    def out_file(self, name: str) -> Path | None:
        p = self.dir / OUT_DIR / name
        return p if Path(name).name == name and p.is_file() else None

    # ---- NAS 에 넣기(nas_store.py, docs/nas_store.md): 미리 보기를 보이고, 확인을 받은 그 목록만 복사한다
    def nas_plan(self, cats: list[str], result: str | None = None) -> dict:
        """cats: 넣을 분류. result: 반영 결과 문서 이름(out/ 아래, 없으면 가장 최근). 목록은 기억해 두고 nas_put 이 id 로 고른다."""
        import nas_store
        if self._sync["state"] == "running":
            return {"ok": False, "errors": ["문서 반영이 끝난 뒤 넣으십시오."]}
        if not cats:
            return {"ok": False, "errors": ["넣을 자료를 하나 이상 선택하십시오."]}
        r = nas_store.plan(self.dir, self.project(), cats, result)
        if not r["ok"]:
            return r
        # 최근 목록 몇 개를 id 별로 둔다: 화면이 분류를 연달아 바꾸면 요청이 겹치고, 서버가 처리하는 순서가 보낸 순서와 다를 수 있다
        # (2026-11-30 Edge 화면 점검). 화면은 마지막으로 보낸 요청의 id 로 넣는다
        import uuid
        pid = "n" + uuid.uuid4().hex[:12]
        self._nas_plans[pid] = r["items"]
        while len(self._nas_plans) > 8:
            self._nas_plans.pop(next(iter(self._nas_plans)))
        return {**r, "id": pid}

    def nas_put(self, pid: str, picks: list[int] | None = None, target: str = "nas") -> dict:
        """미리 보기(pid)에서 보인 목록 중 고른 것(picks: id)을 넣는다. target: "nas"(NAS 의 업체 폴더) 또는 "pc"(이 PC 의
        내려받을 폴더\\업체명). 미리 보기가 바뀌었으면 거부한다. NAS 에 넣은 뒤에는 미리 보기를 버린다(같은 목록을 두 번 넣지 않는다)."""
        import nas_store
        items = self._nas_plans.get(pid)
        if items is None:
            return {"ok": False, "errors": ["미리 보기가 바뀌었습니다. 목록을 다시 만든 뒤 하십시오."]}
        if picks is not None and not picks:
            return {"ok": False, "errors": ["저장할 파일을 하나 이상 선택하십시오."]}
        if target == "pc":
            return nas_store.download(self.dir, self.project(), items, picks)
        self._nas_plans.clear()                        # NAS 가 바뀌었으므로 앞서 만든 목록(넣을 곳·처리)은 모두 버린다
        return nas_store.put(self.dir, items, picks=picks)

    def nas_pc_list(self, pid: str, picks: list[int] | None = None) -> dict:
        """미리 보기(pid)에서 고른 여러 파일을 브라우저에서 고른 폴더로 받을 목록(nas_store.pc_list). 화면은 이 목록대로
        nas_download 로 하나씩 받아 폴더에 쓴다(2026-11-30 사용자 결정: zip 으로 묶지 않고 폴더로).
        {"ok", "folder", "files": [{"id", "path"}], "errors"}"""
        import nas_store
        items = self._nas_plans.get(pid)
        if items is None:
            return {"ok": False, "errors": ["미리 보기가 바뀌었습니다. 목록을 다시 만든 뒤 하십시오."]}
        if picks is not None and not picks:
            return {"ok": False, "errors": ["다운로드할 파일을 하나 이상 선택하십시오."]}
        try:
            return {"ok": True, **nas_store.pc_list(self.project(), items, picks)}
        except nas_store.NasError as e:
            return {"ok": False, "errors": [str(e)]}

    def nas_download(self, pid: str, fid: int, dest: str | None = None) -> dict:
        """미리 보기(pid)의 한 파일(fid)을 브라우저로 보낸다(nas_store.pc_file). {"ok": True, "name", "body"} 또는
        {"ok": False, "errors"}. 화면의 "이 PC 에 내려받기"가 쓴다: 하나면 브라우저 내려받기(최근 다운로드 기록에 나온다,
        2026-11-30 사용자 요청), 여럿이면 nas_pc_list 의 목록대로 고른 폴더에 쓴다. dest: 기록에 남길 넣을 곳."""
        import nas_store
        items = self._nas_plans.get(pid)
        if items is None:
            return {"ok": False, "errors": ["미리 보기가 바뀌었습니다. 목록을 다시 만든 뒤 하십시오."]}
        try:
            name, body = nas_store.pc_file(self.dir, items, fid, dest)
        except (nas_store.NasError, OSError) as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True, "name": name, "body": body}

    # ---- 설비 부분 찾기(Claude API, plan_review.py)
    def review_get(self, doc: str, check: bool = False) -> dict:
        """저장한 찾기 결과와 진행 상태. 찾은 곳마다 고칠 수 있는지(fixable)와 캡처 주소를 붙인다.
        도구 대조(check, 몇 초)는 창을 열 때(check=True)와 찾기가 끝났을 때만 다시 하고, 진행 상태를 묻는 동안에는 보관한 것을 쓴다.
        대조 항목마다 Claude 도 짚었는지(claude)를 붙인다."""
        from plan_review import ReviewError, capture_dir, check_items, fixable, load_review, mark_claude
        try:
            rev = load_review(self.dir, doc)
        except ReviewError as e:                     # 버전 id 가 아닌 값(2026-12-02 전사 점검)
            return {"ok": False, "errors": [str(e)]}
        stamp = rev.get("at") if rev else None
        cached = self._check.get(doc)
        if check or cached is None or cached[0] != stamp:
            cached = self._check[doc] = (stamp, check_items(self.dir, doc))
        view = None
        if rev is not None:
            base = f"/review/{doc}/"
            view = {k: rev.get(k) for k in ("at", "model", "summary", "usage", "backend", "cost_usd", "seconds", "source")}
            # 캡처는 PDF 로 찾은 경우에만 있다. 한글이 없는 PC 는 캡처 없이 절·인용 글로 보인다(docs/no_office.md)
            shots = capture_dir(self.dir, doc)
            img = lambda name: base + name if (shots / name).is_file() else None   # noqa: E731
            view["findings"] = [{**f, "fixable": fixable(f), "image": img(f"b_{f['id']}.png")} for f in rev["findings"]]
            pv = rev.get("preview")
            if pv:
                view["preview"] = {**pv, "pairs": [{**p, "before": img(f"b_{p['id']}.png"), "after": img(f"a_{p['id']}.png")}
                                                   for p in pv["pairs"]]}
        job = dict(self._review) if self._review.get("doc") == doc else {"state": "idle", "step": "", "error": ""}
        job = self._job_view(job)                                      # 화면에 경과 시간과 진행률을 보인다
        chk = cached[1]
        return {"ok": True, "review": view, "job": job,
                "check": {"items": mark_claude(chk["items"], rev["findings"] if rev else []), "note": chk["note"],
                          "form": chk.get("form")}}

    def review_start(self, doc: str, action: str, ids: list[str] | None = None) -> dict:
        """찾기(analyze) 또는 고친 결과 미리 보기(preview)를 따로 실행한다. 진행 상태는 review_get 의 job."""
        from plan_review import ReviewError, analyze, preview
        if action not in ("analyze", "preview"):
            return {"ok": False, "errors": ["모르는 작업입니다."]}
        if plan_hwpx(self.dir, doc) is None:
            return {"ok": False, "errors": ["한글 변환을 마친 사업계획서 버전을 선택하십시오."]}
        with self._review_lock:
            if self._review["state"] == "running":
                return {"ok": False, "errors": ["설비 부분 찾기가 이미 실행 중입니다."]}
            self._review = {"state": "running", "step": "시작하는 중", "doc": doc, "action": action, "error": "",
                            **self._job_start(action)}

        def work() -> None:
            step = lambda text: self._review.update(step=text)     # noqa: E731
            try:
                if action == "analyze":
                    analyze(self.dir, doc, progress=step)
                else:
                    preview(self.dir, doc, ids or [], progress=step)
                self._job_done(self._review)
                self._review.update(state="done", step="끝났습니다")
            except ReviewError as e:
                self._review.update(state="error", step="", error=str(e))
            except Exception as e:     # 화면에 원인을 보여 준다
                self._review.update(state="error", step="", error=f"{type(e).__name__}: {e}")

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def review_adopt(self, doc: str, version: str) -> dict:
        from plan_review import ReviewError, adopt
        try:
            plan = adopt(self.dir, doc, version)
        except (ReviewError, WorkspaceError) as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True, "plan": plan}

    def review_image(self, doc: str, name: str) -> bytes | None:
        from plan_review import capture_dir
        if not re.fullmatch(r"[ab]_f\d+\.png", name) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", doc):   # plan_review._pid 와 같은 규칙
            return None
        p = capture_dir(self.dir, doc) / name
        return p.read_bytes() if p.is_file() else None

    def export_ppt(self, key: str | None = None) -> dict:
        """그림을 PPT 로 만든다. 도형은 PowerPoint에서 하나씩 고칠 수 있다.
        key: 그림 키("layout:<도면 id>", "collect:<도면 id>", "hw"). 화면은 지금 보는 그림 하나만 보낸다(2026-11-27 사용자 요청: 고객사
        전체를 한 파일로 하지 않고 그림마다 따로). 파일 이름은 그림 이름(out/<그림 이름>.pptx). key 가 없으면 전체(out/도면.pptx)."""
        from diagram_ppt import export_pptx
        from diagram_versions import VersionError, figure_label
        name = "도면"
        if key:
            try:
                name = re.sub(r'[<>:"/\\|?*\s.]+', "_", figure_label(self.dir, key)).strip("_")
            except VersionError as e:
                return {"ok": False, "errors": [str(e)]}
        try:
            r = export_pptx(self.dir, self.dir / OUT_DIR / f"{name}.pptx", keys=[key] if key else None)
        except ValueError as e:
            return {"ok": False, "errors": [str(e)]}
        except PermissionError:
            return {"ok": False, "errors": [f"{name}.pptx가 PowerPoint에서 열려 있어 저장하지 못했습니다. 닫은 뒤 다시 하십시오."]}
        return {"ok": True, "file": Path(r["file"]).name, "slides": r["slides"]}

    # ---- 그림을 이미지 파일로 주고받기(figure_upload.py, 2026-12-04 사용자 요청, docs/figure_image.md)
    def figure_png(self, key: str) -> dict:
        """그림 하나를 PNG(out/<그림 이름>.png)로 만든다. 사업계획서에 넣는 그림과 같다: 올린 그림이 있으면 그 그림, 없으면 도구가 그린 그림."""
        from diagram_versions import VersionError, _check_key, figure_label
        try:
            kind, did = _check_key(self.dir, key)
            name = re.sub(r'[<>:"/\\|?*\s.]+', "_", figure_label(self.dir, key)).strip("_")
        except VersionError as e:
            return {"ok": False, "errors": [str(e)]}
        im = figure_upload.image(self.dir, key)
        if im is None:
            prj, col = self.project(), self.collection()
            if kind == "hw":
                from diagrams import render_hw_fit
                if not col["groups"] and not col.get("office"):
                    return {"ok": False, "errors": ["HW 구성도에 그릴 수집 그룹이 없습니다."]}
                im = render_hw_fit(prj, col, None)
            else:
                lays = layouts(self.dir)
                meta, lay = next((m, ly) for m, ly in lays if m["id"] == did)
                f = self.drawing_file(lay)
                if f is None or not f.exists():
                    return {"ok": False, "errors": ["도면 그림이 없습니다."]}
                if kind == "layout":
                    im = render_layout(prj, lay, self.dir)
                else:
                    from collect_diagram import groups_elsewhere, render as render_collect
                    skip = groups_elsewhere(prj, col, lay, [ly for m, ly in lays if m["id"] != did])
                    im = render_collect(prj, col, lay, self.dir, None, None, did, skip)
        out = self.dir / OUT_DIR / f"{name}.png"
        out.parent.mkdir(exist_ok=True)
        try:
            im.save(out, "PNG")
        except PermissionError:
            return {"ok": False, "errors": [f"{name}.png가 다른 프로그램에서 열려 있어 저장하지 못했습니다. 닫은 뒤 다시 하십시오."]}
        return {"ok": True, "file": out.name, "uploaded": figure_upload.image(self.dir, key) is not None}

    def upload_figure(self, key: str, filename: str, body: bytes) -> dict:
        """올린 그림 파일을 그 그림의 사업계획서 그림으로 둔다. uploads: 올린 그림 목록(화면의 S.figure_uploads)."""
        from diagram_versions import save_version
        try:
            item = figure_upload.save(self.dir, key, filename, body)
        except figure_upload.UploadError as e:
            return {"ok": False, "errors": [str(e)]}
        # 올린 그림은 버전으로도 남긴다(2026-12-04 사용자 요청: 버전에서 다시 불러온다). 같은 그림·같은 자료면 새로 만들지 않는다
        ver = save_version(self.dir, key, "이미지 올림", item["name"])
        return {"ok": True, "item": item, "uploads": figure_upload.listing(self.dir), "version": ver}

    def figure_image(self, key: str) -> bytes | None:
        """작업판에 띄울 올린 그림(PNG). 없거나 모르는 그림이면 None."""
        try:
            figure_upload._check_key(self.dir, key)
        except figure_upload.UploadError:
            return None
        return figure_upload.png_bytes(self.dir, key)

    def figure_revert(self, key: str) -> dict:
        """올린 그림을 지운다(화면의 "올린 그림 지우기"). 사업계획서에는 자동 그림을 넣는다."""
        return {"ok": True, "removed": figure_upload.remove(self.dir, key), "uploads": figure_upload.listing(self.dir)}

    def figure_use(self, key: str, use: bool) -> dict:
        """사업계획서에 넣을 그림을 고른다(use: True 올린 그림, False 자동 그림, 2026-12-07 사용자 요청). 올린 그림은 지우지 않는다."""
        try:
            item = figure_upload.set_use(self.dir, key, use)
        except figure_upload.UploadError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True, "item": item, "uploads": figure_upload.listing(self.dir)}

    # ---- 고친 PPT 다시 올리기와 그림 버전(ppt_import.py, diagram_versions.py, 2026-11-26 사용자 결정 docs/ppt_roundtrip.md)
    def pptx_read(self, filename: str, body: bytes, key: str = "") -> dict:
        """올린 PPT 를 내보낸 기록과 비교한다. 파일은 ppt_imports/ 에 두고(Claude로 읽기에 쓴다) 결과를 기억한다.
        key: 지금 보는 그림. 주면 그 그림만 반영 대상으로 둔다(2026-11-27 사용자 요청: 그림마다 따로 올린다). 그 그림이 PPT 에 없으면 거부한다."""
        from ppt_import import MAX_PPTX, ImportError_, compare
        if not body:
            return {"ok": False, "errors": ["올린 파일이 비어 있습니다."]}
        if len(body) > MAX_PPTX:
            return {"ok": False, "errors": ["PPT 파일이 너무 큽니다(60MB까지)."]}
        if not filename.lower().endswith(".pptx"):
            return {"ok": False, "errors": ["PowerPoint(.pptx) 파일을 올리십시오."]}
        folder = self.dir / "ppt_imports"
        folder.mkdir(exist_ok=True)
        iid = "i" + time.strftime("%Y%m%d%H%M%S") + f"{int(time.time() * 1000) % 1000:03d}"
        path = folder / f"{iid}.pptx"
        path.write_bytes(body)
        for old in sorted(folder.glob("i*.pptx"))[:-10]:          # 최근 10개만 둔다
            old.unlink(missing_ok=True)
        try:
            result = compare(self.dir, path)
        except ImportError_ as e:
            return {"ok": False, "errors": [str(e)]}
        if key:
            others = [f["label"] for f in result["figures"] if f["key"] != key]
            result["figures"] = [f for f in result["figures"] if f["key"] == key]
            if not result["figures"]:
                return {"ok": False, "errors": ["이 PPT 에는 지금 보는 그림이 없습니다"
                                                + (f"(들어 있는 그림: {', '.join(others)}). 그 그림을 열고 올리십시오." if others else ".")]}
            if others:
                result["skipped"] = others                  # 함께 들어 있지만 반영하지 않는 그림(화면이 알린다)
        self._imports[iid] = {"path": path, "result": result, "filename": Path(filename).name, "claude": {}}
        return {"ok": True, "import_id": iid, **result}

    def pptx_claude(self, iid: str, key: str) -> dict:
        """새 도형의 뜻을 Claude 로 읽는다(누를 때만, 따로 실행하고 화면은 상태를 묻는다)."""
        imp = self._imports.get(iid)
        fig = next((f for f in (imp or {}).get("result", {}).get("figures", []) if f["key"] == key), None)
        if fig is None:
            return {"ok": False, "errors": ["업로드한 PPT를 찾지 못했습니다. 다시 업로드하십시오."]}
        if not fig["new_shapes"]:
            return {"ok": False, "errors": ["새로 그린 도형이 없습니다."]}
        with self._pptx_lock:
            if self._pptx["state"] == "running":
                return {"ok": False, "errors": ["Claude가 읽는 중입니다. 끝난 뒤 다시 하십시오."]}
            self._pptx = {"state": "running", "step": "시작하는 중", "error": "", "import_id": iid, "key": key, **self._job_start("pptx")}

        def work() -> None:
            from ppt_import import ImportError_, claude_proposals
            try:
                run = self.pptx_runner or claude_proposals
                imp["claude"][key] = run(imp["path"], fig, progress=lambda t: self._pptx.update(step=t))
                self._job_done(self._pptx)
                self._pptx = {**self._pptx, "state": "done", "step": ""}
            except ImportError_ as e:
                self._pptx = {**self._pptx, "state": "error", "step": "", "error": str(e)}
            except Exception as e:                  # noqa: BLE001  (화면에 실패를 알린다)
                self._pptx = {**self._pptx, "state": "error", "step": "", "error": f"{type(e).__name__}: {e}"}

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def pptx_status(self, iid: str) -> dict:
        imp = self._imports.get(iid)
        return {"ok": True, **self._job_view(self._pptx), "proposals": (imp or {}).get("claude", {})}

    def pptx_apply(self, iid: str, picks, extra) -> dict:
        """고른 바꿀 것과 Claude 제안(extra: 제안 id 목록)을 반영하고 그림마다 새 버전을 만든다."""
        from ppt_import import ImportError_, apply
        imp = self._imports.get(iid)
        if imp is None:
            return {"ok": False, "errors": ["업로드한 PPT를 찾지 못했습니다. 다시 업로드하십시오."]}
        picks = [str(x) for x in picks] if isinstance(picks, list) else []
        chosen = {str(x) for x in extra} if isinstance(extra, list) else set()
        extra_ops = {key: [p["op"] for p in props if p["id"] in chosen and p.get("op")] for key, props in imp["claude"].items()}
        try:
            made = apply(self.dir, imp["result"], picks, imp["filename"], extra_ops)
        except ImportError_ as e:
            return {"ok": False, "errors": [str(e)]}
        self._imports.pop(iid, None)
        return {"ok": True, "versions": made}

    def versions(self, key: str) -> dict:
        from diagram_versions import VersionError, figure_label, list_versions, same_version
        try:
            # current: 지금 상태와 내용이 같은 버전 번호. 없으면 None(저장하지 않은 변경이 있다, 화면이 되돌리기 전에 확인을 받는다)
            same = same_version(self.dir, key)
            return {"ok": True, "key": key, "label": figure_label(self.dir, key), "versions": list_versions(self.dir, key),
                    "current": same["v"] if same else None}
        except VersionError as e:
            return {"ok": False, "errors": [str(e)]}

    def version_action(self, action: str, data: dict) -> dict:
        """save {key, note}: 지금 상태를 버전으로 남긴다. restore {key, v}: 그 버전으로 되돌린다(버전은 만들지 않는다)."""
        from diagram_versions import VersionError, restore_version, save_version
        key = str(data.get("key", ""))
        try:
            if action == "save":
                v = save_version(self.dir, key, "수동", str(data.get("note", "")))
            elif action == "restore":
                v = restore_version(self.dir, key, int(data.get("v", 0)))
            else:
                return {"ok": False, "errors": [f"알 수 없는 요청입니다: {action}"]}
        except (VersionError, ValueError) as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True, "version": v, **self.versions(key)}

    def render(self) -> dict:
        """지금 도면의 설치 위치도 그림(layout.png 또는 layout_<id>.png)을 만든다. 수집 그룹이 있으면 데이터 집계 포인트 그림
        (collect.png 또는 collect_<id>.png)도 함께 만든다(두 탭의 "이미지 생성"이 같다). files: 만든 파일 이름들."""
        prj, lay = self.project(), self.load()
        if self.drawing_file(lay) is None or not self.drawing_file(lay).exists():
            return {"ok": False, "errors": ["도면 그림이 없습니다."]}
        out = self.dir / self.out_name()
        render_layout(prj, lay, self.dir, out)
        files = [out.name]
        if self.collection()["groups"]:
            (self.dir / self.collect_out_name()).write_bytes(self.collect_png())
            files.append(self.collect_out_name())
        return {"ok": True, "file": str(out), "files": files}

    def upload_drawing(self, filename: str, body: bytes) -> dict:
        """지금 보는 도면의 그림을 바꾼다. 도면이 없으면 "도면1"을 만든다(기본 이름 "도면N", 2026-12-02)."""
        meta = self.meta()
        if meta is None:
            try:
                self.drawing_id = add_drawing(self.dir, "도면1", filename, body)
            except WorkspaceError as e:
                return {"ok": False, "errors": [str(e)]}
            lay = self.load()
            with Image.open(self.dir / lay["drawing"]) as im:
                return {"ok": True, "old": None, "new": {"w": im.width, "h": im.height}}
        before = None                                # 덮어쓰기 전에 이전 도면의 크기를 읽어 둔다
        cur = self.drawing_file()
        if cur is not None and cur.exists():
            with Image.open(cur) as im:
                before = {"w": im.width, "h": im.height}
        try:
            name = save_drawing_image(self.dir, meta, filename, body)
        except WorkspaceError as e:
            return {"ok": False, "errors": [str(e)]}
        lay = self.load()
        lay["drawing"] = name
        save_layout(self.dir, lay, meta["layout"])
        with Image.open(self.dir / name) as im:
            new = {"w": im.width, "h": im.height}
        # old·new: 이전·새 도면 크기. 크기가 다르면 화면이 배치를 새 크기에 맞출지 묻는다.
        return {"ok": True, "old": before, "new": new}

    def image_path(self, kind: str, key: str) -> Path | None:
        if kind == "drawing":                    # /img/drawing/<도면 id>: 그 도면 그림(설비 정보 창, 2026-12-02). id 가 없으면 지금 도면
            meta = find_drawing(self.dir, key) if key else None
            if key and meta is None:
                return None
            return self.drawing_file(load_layout(self.dir, meta["layout"]) if meta else None)
        if kind == "layout":
            return self.dir / self.out_name()
        if kind == "free":                       # 자유 글자 설비의 그림(collection.json 의 pictures)
            from diagrams import picture_of
            return picture_of(self.project(), self.collection(), key)
        if kind == "eq":
            e = next((e for e in self.project().equipment if e.id == key), None)
            return self.project().image_path(e) if e else None
        return None


class Studio:
    """작업 폴더 하나. 업체 목록, 지금 보는 업체(current), 업체별 App 을 둔다. 화면이 한 번에 한 업체·한 도면을 다룬다."""

    def __init__(self, root: str | Path, initial: str | None = None):
        self.root = Path(root).resolve()
        self.lock = threading.RLock()        # 요청을 한 번에 하나씩 처리한다(저장과 조회가 겹치지 않게)
        self.apps: dict[str, App] = {}
        ids = [c["id"] for c in companies(self.root)]
        self.current = initial if initial in ids else (ids[0] if ids else None)
        self.last_seen = time.monotonic()    # 마지막 요청 시각. 실행 파일로 띄운 서버는 화면 알림이 오래 없으면 끝난다(start_idle_exit)
        self.rooms_runner = None             # 업체별 App 의 장소 찾기 함수(App.rooms_runner). 화면 점검이 실제 Claude 대신 끼운다

    def app(self, company: str | None = None) -> App | None:
        """그 업체(주지 않으면 current)의 App. 업체 폴더가 없으면 None."""
        cid = company or self.current
        if not cid or not (self.root / cid / "project.json").exists():
            return None
        if cid not in self.apps:
            self.apps[cid] = App(self.root / cid)
            self.apps[cid].rooms_runner = self.rooms_runner
        return self.apps[cid]

    def bind(self, company: str, drawing: str, write: bool) -> tuple[App | None, str]:
        """요청이 보낸 고객사·도면(머리글 X-Company·X-Drawing, 머리글을 못 붙이는 그림·내려받기 주소는 co·dr)으로 그 요청을 처리할
        App 을 고른다. (App, 거부 이유). 거부 이유가 ""이 아니면 처리하지 않는다.

        서버의 current 는 하나뿐이라, 창 두 개가 서로 다른 고객사를 열면 한 창의 저장이 거부되거나 다른 고객사 자료를 받았다
        (2026-11-24 티니호박 배치가 담꽃에 저장된 일, 2026-12-02 사용자 점검). 그래서 요청마다 고객사를 받아 그 고객사에 처리한다.
        요청은 studio.lock 으로 하나씩 처리하므로 도면도 요청이 보낸 것으로 바꿔 둔다(App.drawing_id). 고객사를 보내지 않은
        요청(명령줄, 시험, 첫 화면의 /api/state)은 current 를 쓴다."""
        if not company:
            return self.app(), ""
        app = self.app(company)
        if app is None:
            return None, "이 창이 보던 고객사가 없습니다(다른 창에서 삭제했습니다). 화면을 새로 고치십시오."
        if drawing and drawing != app.drawing_id:
            if drawing in [d["id"] for d in list_drawings(app.dir)]:
                app.drawing_id = drawing
            elif write:                                # 읽기는 첫 도면으로 보여 준다(App.meta)
                return app, "이 창이 보던 도면이 없습니다(다른 창에서 삭제했습니다). 화면을 새로 고치십시오."
        return app, ""

    def workspace(self) -> dict:
        from hwp_auto import office_apps
        return {"ok": True, "api_version": API_VERSION, "companies": companies(self.root), "current": self.current,
                "groups": company_groups(self.root), "office": office_apps()}   # 한글·PowerPoint 가 없으면 그 기능을 끄고 안내한다(docs/no_office.md)

    # 프로그램 끝내기(docs/local_exe.md 5.3절): 연 고객사에서 오래 걸리는 작업이 실행 중이면 끝내지 않는다
    JOBS = (("_sync", "사업계획서 반영"), ("_review", "설비 관련 부분 찾기"), ("_rooms", "도면에서 장소 찾기"), ("_pptx", "PPT 새 도형 읽기"))

    def busy(self) -> list[str]:
        """실행 중인 작업의 이름들(고객사 이름과 함께). 없으면 빈 목록."""
        out = []
        for cid, app in list(self.apps.items()):
            for attr, label in self.JOBS:
                if (getattr(app, attr, None) or {}).get("state") == "running":
                    out.append(f"{cid}: {label}")
            try:
                if any(p.get("status") == "converting" for p in list_plans(app.dir)):
                    out.append(f"{cid}: 사업계획서 한글 변환")
            except (OSError, ValueError):
                pass
        return out

    def shutdown_check(self) -> dict:
        jobs = self.busy()
        if jobs:
            return {"ok": False, "busy": jobs,
                    "errors": [f"실행 중인 작업이 있어 끝내지 않았습니다({', '.join(jobs)}). 끝난 뒤 다시 누르십시오."]}
        return {"ok": True}

    def company_group(self, data: dict) -> dict:
        """고객사 그룹(workspace.company_groups): assign(company, group: 빈 값이면 그룹에서 뺌) | members(group, companies) |
        rename(group, name) | ungroup(group)."""
        try:
            action = data.get("action")
            if action == "assign":
                set_company_group(self.root, str(data.get("company") or ""), str(data.get("group") or ""))
            elif action == "create":                   # 그룹 만들기(고객사 머리글의 등록, 고객사 없이도)
                create_group(self.root, str(data.get("group") or ""), list(data.get("companies") or []))
            elif action == "members":                  # 그룹의 고객사를 한 번에 정한다(체크 상자 창)
                set_group_members(self.root, str(data.get("group") or ""), list(data.get("companies") or []))
            elif action == "rename":
                rename_company_group(self.root, str(data.get("group") or ""), str(data.get("name") or ""))
            elif action == "ungroup":
                ungroup_companies(self.root, str(data.get("group") or ""))
            else:
                return {"ok": False, "errors": ["없는 작업입니다"]}
        except WorkspaceError as e:
            return {"ok": False, "errors": [str(e)]}
        return {"ok": True, "groups": company_groups(self.root)}

    def select(self, company: str | None, drawing: str | None) -> dict:
        """보는 업체·도면을 바꾼다. company 만 주면 그 업체의 첫 도면(이전에 보던 도면이 있으면 그것)을 연다."""
        if company is not None:
            if company not in [c["id"] for c in companies(self.root)]:
                return {"ok": False, "errors": [f"없는 고객사입니다: {company}"]}
            self.current = company
        app = self.app()
        if app is not None and drawing is not None:
            if drawing not in [d["id"] for d in list_drawings(app.dir)]:
                return {"ok": False, "errors": [f"없는 도면입니다: {drawing}"]}
            app.drawing_id = drawing
        return {"ok": True}

    def create_company(self, data: dict) -> dict:
        cid = create_company(self.root, data)
        self.current = cid
        return {"ok": True, "id": cid}

    def update_company(self, cid: str, data: dict) -> dict:
        if cid not in [c["id"] for c in companies(self.root)]:
            return {"ok": False, "errors": [f"없는 고객사입니다: {cid}"]}
        update_company(self.root / cid, data)
        return {"ok": True}

    def delete_company(self, cid: str) -> dict:
        """업체 폴더를 작업 폴더의 trash/ 로 옮긴다. 그 업체의 문서 반영·설비 찾기·장소 찾기가 도는 중이면 거부한다.
        지운 업체를 보고 있었으면 남은 첫 업체(없으면 없음)로 바꾼다."""
        app = self.apps.get(cid)
        if app is not None and "running" in (app._sync["state"], app._review["state"], app._rooms["state"]):
            return {"ok": False, "errors": ["이 고객사에서 실행 중인 작업(문서 반영, 설비 찾기, 도면 읽기)이 있습니다. 끝난 뒤 다시 하십시오."]}
        trash = delete_company(self.root, cid)
        record(self.root, "고객사 삭제", f"{cid}(휴지통 {trash.name})")     # 작업 폴더의 history.jsonl
        self.apps.pop(cid, None)
        if self.current == cid:
            ids = [c["id"] for c in companies(self.root)]
            self.current = ids[0] if ids else None
        return {"ok": True, "trash": str(trash.relative_to(self.root))}

    # ---- 지금 보는 업체의 도면
    def drawing_action(self, app: App, did: str | None, action: str, data: dict, filename: str = "", body: bytes = b"") -> dict:
        if action == "add":
            app.drawing_id = add_drawing(app.dir, data.get("name", ""), filename, body)
            return {"ok": True, "id": app.drawing_id}
        if action == "rename":
            rename_drawing(app.dir, did, data.get("name", ""))
        elif action == "move":
            move_drawing(app.dir, did, int(data.get("delta", 0)))
        elif action == "pos":                    # 작업판의 도면 틀 자리(2026-12-02)
            set_drawing_pos(app.dir, did, data.get("x"), data.get("y"))
        elif action == "delete":
            name = next((d["name"] for d in list_drawings(app.dir) if d["id"] == did), did)
            trash = delete_drawing(app.dir, did)
            record(app.dir, "도면 삭제", f"{name}(휴지통 {trash.name})")
            if app.drawing_id == did:
                app.drawing_id = None
        else:
            return {"ok": False, "errors": ["없는 주소입니다"]}
        return {"ok": True}

    # ---- 지금 보는 업체의 사업계획서 버전
    def add_plan(self, app: App, version: str, note: str, filename: str, body: bytes) -> dict:
        plan = add_plan(app.dir, version, filename, body, note)
        # .hwp 는 한글로 따로 바꾼다(1~2분). 화면이 목록을 다시 물어 상태를 본다. 쓸 수 있게 되면 범례 그림과 모양을 찾아 저장해 둔다
        threading.Thread(target=prepare_plan, args=(app.dir, plan["id"], plan["status"] == "converting", self.lock), daemon=True).start()
        return {"ok": True, "id": plan["id"], "status": plan["status"]}

    def plan_action(self, app: App, pid: str, action: str, data: dict) -> dict:
        if action == "update":
            update_plan(app.dir, pid, data)
        elif action == "delete":
            trash = delete_plan(app.dir, pid)
            record(app.dir, "사업계획서 삭제", f"휴지통 {trash.name}")
        else:
            return {"ok": False, "errors": ["없는 주소입니다"]}
        return {"ok": True}

    def plan_file(self, app: App, pid: str) -> tuple[Path, str] | None:
        """내려받을 사업계획서 파일과 내려받기 이름(등록할 때의 파일 이름, .hwp 를 바꾼 것이면 .hwpx)."""
        plan = find_plan(app.dir, pid)
        if plan is None or not (app.dir / plan["file"]).is_file():
            return None
        f = app.dir / plan["file"]
        return f, Path(plan.get("source") or f.name).with_suffix(f.suffix).name


def prepare_plan(pdir: Path, pid: str, convert: bool, lock=None) -> None:
    """등록한 사업계획서 버전을 쓸 준비를 한다(뒤에서): .hwp 면 한글로 바꾸고, 범례 그림과 모양을 찾아 저장해 둔다(범례 창이 읽기만 하게).
    범례를 저장하지 못해도(그림이 없거나 파일이 열려 있는 등) 범례 창을 처음 열 때 다시 만든다."""
    if convert:
        convert_plan(pdir, pid, lock=lock)
    try:
        from legend import store_plan_legend
        store_plan_legend(pdir, pid)
    except Exception:                    # noqa: BLE001 범례 창을 열 때 다시 만든다
        pass


NO_COMPANY = {"ok": False, "no_company": True, "errors": ["고객사가 없습니다. 왼쪽 '고객사'에서 고객사를 등록하십시오."]}


# 브라우저가 끊은 연결에 읽고 쓸 때 나는 오류(윈도 WinError 10053·10054). 서버 오류가 아니므로 응답하거나 기록하지 않는다.
CLIENT_GONE = (BrokenPipeError, ConnectionAbortedError, ConnectionResetError)


def make_handler(studio: Studio):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str, download_as: str | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if download_as:      # 내려받기: 한글 파일 이름은 RFC 5987 형식으로 보낸다
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(download_as))
            try:
                self.end_headers()
                self.wfile.write(body)
            except CLIENT_GONE:
                # 브라우저가 응답을 받기 전에 요청을 끊었다(그림을 새로 부르면 앞 요청을 끊는다, 새로 고침, 창 닫기).
                # 받을 곳이 없으므로 더 쓰지 않고 연결을 닫는다. 오류 응답을 다시 쓰면 같은 오류가 또 난다(2026-11-30 WinError 10053).
                self.close_connection = True

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        # 요청은 한 번에 하나씩 처리한다(studio.lock). 자동 저장과 조회가 같은 순간에 겹치지 않게 한다.
        def _refuse(self, write: bool) -> str:
            """다른 웹 페이지가 이 서버를 부르지 못하게 한다(2026-12-02 전사 점검: 주소·출처를 보지 않아, 도구를 켠 채 다른 사이트를 열면
            그 사이트가 문서 삭제·수집 구성 덮어쓰기·Claude 호출을 요청할 수 있었고, DNS 재바인딩이면 응답도 읽혔다).
            요청 주소(Host)는 이 PC 의 주소와 포트만(서버에 올릴 때는 BPA_ALLOWED_HOSTS 로 더한다), 쓰기 요청(POST)은 출처(Origin)가
            같은 주소일 때만 받는다. 출처가 없는 요청(브라우저 밖의 도구·시험)은 주소만 본다. 막을 때 그 이유, 아니면 ""."""
            port = self.server.server_address[1]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
            hosts |= {h.strip().lower() for h in os.environ.get("BPA_ALLOWED_HOSTS", "").split(",") if h.strip()}
            if (self.headers.get("Host") or "").strip().lower() not in hosts:
                return "이 주소로는 열 수 없습니다. 화면은 http://127.0.0.1:" + str(port) + " 로 여십시오."
            if write:
                origin = (self.headers.get("Origin") or "").strip().lower()
                if origin and origin.partition("://")[2] not in hosts:          # http·https 모두, "null" 은 막는다
                    return "다른 페이지에서 보낸 요청은 받지 않습니다."
                if (self.headers.get("Sec-Fetch-Site") or "").lower() == "cross-site":
                    return "다른 사이트에서 보낸 요청은 받지 않습니다."
            return ""

        def do_GET(self):  # noqa: N802 (표준 라이브러리 규약 이름)
            why = self._refuse(False)
            if why:
                self._json({"ok": False, "errors": [why]}, 403)
                return
            if self._bizforms():
                return
            with studio.lock:
                studio.last_seen = time.monotonic()
                set_window(self.headers.get("X-Client", ""))    # 변경 기록에 적을 창(history.py)
                self._get()

        def _bizforms(self) -> bool:
            """NAS 사업 목록과 양식 내려받기(biz_forms.py). 고객사 자료를 쓰지 않으므로 서버 잠금(studio.lock) 밖에서 처리한다.
            NAS 를 읽는 데 몇 분이 걸린 적이 있고, 잠금 안에서 읽으면 그동안 다른 창의 저장·조회가 모두 멈췄다(2026-12-04 기능 점검:
            '고객사 등록' 창을 열자 /api/alive 가 109초 응답하지 않음). 처리했으면 True."""
            url = urlparse(self.path)
            path = url.path
            if path != "/api/bizforms" and not path.startswith("/bizforms/"):
                return False
            try:
                if path == "/api/bizforms":
                    from biz_forms import businesses
                    self._json(businesses(refresh=(parse_qs(url.query).get("refresh") or [""])[0] == "1"))
                else:                                      # 양식 내려받기: 목록에 있는 파일만(id)
                    from biz_forms import form_file
                    f = form_file(unquote(path)[len("/bizforms/"):])
                    if f is None:
                        self._json({"ok": False, "errors": ["양식 파일이 없습니다. 목록을 다시 읽으십시오."]}, 404)
                    else:
                        self._send(200, f.read_bytes(), "application/octet-stream", f.name)
            except OSError as e:
                self._json({"ok": False, "errors": [f"NAS 사업 목록을 읽지 못했습니다: {e}"]}, 200)
            return True

        def do_POST(self):  # noqa: N802
            why = self._refuse(True)
            if why:
                self._json({"ok": False, "errors": [why]}, 403)
                return
            with studio.lock:
                studio.last_seen = time.monotonic()
                set_window(self.headers.get("X-Client", ""))
                self._post()

        def _view(self, url) -> tuple[str, str]:
            """이 요청을 보낸 창이 보는 (고객사, 도면). 머리글 X-Company·X-Drawing, 없으면 주소의 co·dr(그림·내려받기 주소). 없으면 빈 값."""
            q = parse_qs(url.query)
            pick = lambda h, k: unquote(self.headers.get(h, "")) or (q.get(k) or [""])[0]   # noqa: E731
            return pick("X-Company", "co"), pick("X-Drawing", "dr")

        def _get(self) -> None:
            url = urlparse(self.path)
            path = url.path
            app, why = studio.bind(*self._view(url), write=False)
            if why:                                        # 이 창이 보던 고객사가 없어졌다
                app = None
            try:
                if path == "/":                            # 화면(poc/ui 빌드 결과). 원본이 바뀌었으면 먼저 빌드한다(ui_build.py)
                    try:
                        dist = ui_build.ensure_built()
                    except ui_build.UiBuildError as e:
                        from html import escape
                        page = f'<!doctype html><meta charset="utf-8"><title>화면 빌드 오류</title><pre>{escape(str(e))}</pre>'
                        self._send(500, page.encode("utf-8"), "text/html; charset=utf-8")
                    else:
                        self._send(200, (dist / "index.html").read_bytes(), "text/html; charset=utf-8")
                elif path.startswith("/ui/"):              # 화면의 스크립트·양식(빌드 결과의 ui/ 폴더)
                    hit = ui_build.asset(unquote(path[len("/ui/"):]))
                    if hit is None:
                        self._json({"ok": False, "errors": ["화면 파일이 없습니다."]}, 404)
                    else:
                        self._send(200, hit[0].read_bytes(), hit[1])
                elif path == "/api/workspace":
                    self._json(studio.workspace())
                elif path == "/api/alive":                 # 화면이 열려 있다는 알림(1분마다). 시각은 do_GET 이 적는다
                    # 이 창이 보던 고객사가 없어졌으면(다른 창에서 삭제) 그 이유(gone), 판(api_version)이 바뀌었으면 화면이 알리고 편집을 막는다
                    # (2026-12-04 기능 점검: 응답이 {"ok": true} 뿐이라 지워진 고객사 화면의 단추가 모두 눌렸다)
                    self._json({"ok": True, "api_version": API_VERSION, **({"gone": why} if why else {})})
                elif path == "/api/claude":                # Claude 로그인 상태(화면이 Claude 기능을 실행하기 전에 묻는다, plan_review.auth_status)
                    from plan_review import auth_status
                    self._json(auth_status())
                elif path == "/api/nas/settings":          # 결과물 저장 경로(NAS 기본 경로, 내려받을 폴더)
                    import nas_store
                    self._json(nas_store.paths())
                # /api/bizforms·/bizforms/ 는 잠금 밖에서 처리한다(do_GET → _bizforms)
                elif app is None and (path.startswith("/api/") or path.startswith("/img/") or path.startswith("/out/")
                                      or path.startswith("/plans/") or path.startswith("/review/")):
                    self._json(NO_COMPANY, 404 if not path.startswith("/api/") else 200)
                elif path.startswith("/plans/") and "/bin/" in path:   # 사업계획서 안의 그림(BinData)
                    pid, _, href = unquote(path)[len("/plans/"):].partition("/bin/")
                    data = app.plan_bin(pid, href)
                    if data is None:
                        self._json({"ok": False, "errors": ["그림이 없습니다"]}, 404)
                    else:
                        self._send(200, data, mimetypes.guess_type(href)[0] or "application/octet-stream")
                elif path.startswith("/api/plans/") and path.endswith("/legend"):   # 문서의 범례 그림과 짐작한 모양
                    self._json(app.plan_legend(unquote(path)[len("/api/plans/"):-len("/legend")]))
                elif path == "/img/legend":                # 범례 미리 보기(저장한 설정)
                    self._send(200, app.legend_png(), "image/png")
                elif path.startswith("/plans/"):           # 사업계획서 내려받기
                    found = studio.plan_file(app, unquote(path)[len("/plans/"):])
                    if found is None:
                        self._json({"ok": False, "errors": ["파일이 없습니다"]}, 404)
                    else:
                        self._send(200, found[0].read_bytes(), "application/octet-stream", found[1])
                elif path == "/api/review":                # 설비 부분 찾기 결과와 진행 상태
                    q = parse_qs(url.query)
                    self._json(app.review_get((q.get("doc") or [""])[0], (q.get("check") or [""])[0] == "1"))
                elif path.startswith("/review/"):           # 찾은 곳의 캡처(고치기 전 b_, 고친 뒤 a_)
                    doc, _, name = unquote(path)[len("/review/"):].partition("/")
                    png = app.review_image(doc, name)
                    if png is None:
                        self._json({"ok": False, "errors": ["그림이 없습니다"]}, 404)
                    else:
                        self._send(200, png, "image/png")
                elif path == "/api/state":
                    self._json(app.state())
                elif path == "/api/quote-qty":
                    self._json(app.quote_quantities())
                elif path == "/api/manage":
                    self._json(app.manage())
                elif path == "/api/company-copy":          # 다른 고객사에서 복사: 미리 보기(docs/company_copy.md)
                    q = parse_qs(url.query)
                    self._json(app.company_copy((q.get("from") or [""])[0], (q.get("parts") or [""])[0].split(","), False))
                elif path == "/api/quotes":               # 등록한 견적서 목록과 설비규격 위치
                    self._json(app.quotes())
                elif path == "/api/sync":
                    self._json(app.sync_status())
                elif path == "/api/rooms":                # 도면에서 장소 찾기의 상태와 찾아 둔 장소(room_find.py)
                    self._json(app.rooms_status())
                elif path == "/api/rooms/regions":        # 설비 정보 창의 도면: 설치 위치별 방 경계 ?drawing=<id>(2026-12-02)
                    self._json(app.rooms_regions((parse_qs(url.query).get("drawing") or [""])[0] or None))
                elif path == "/api/pptx/status":          # 새 도형 Claude 로 읽기의 상태와 제안(ppt_import.py)
                    self._json(app.pptx_status((parse_qs(url.query).get("import") or [""])[0]))
                elif path == "/api/figure/image":         # 올린 그림 ?key=그림 키(작업판에 띄운다, 2026-12-04)
                    png = app.figure_image((parse_qs(url.query).get("key") or [""])[0])
                    if png is None:
                        self._json({"ok": False, "errors": ["올린 그림이 없습니다"]}, 404)
                    else:
                        self._send(200, png, "image/png")
                elif path == "/api/versions":             # 그림 버전 목록 ?key=layout:<도면 id>|collect:<도면 id>|hw
                    self._json(app.versions((parse_qs(url.query).get("key") or [""])[0]))
                elif path == "/api/sync/plan":           # 반영할 항목(바뀐 항목 미리 고름, 처음 바꾸는 그림)
                    self._json(app.sync_plan((parse_qs(url.query).get("doc") or [""])[0]))
                elif path == "/api/sync/check":          # 반영 전 점검(항목 목록과 따로, 몇 초 걸린다)
                    self._json(app.sync_check((parse_qs(url.query).get("doc") or [""])[0]))
                elif path == "/api/equipment/presets":   # 설비 추가 창의 자주 쓰는 설비(다른 고객사에서 쓴 값, 라이브러리 사진)
                    self._json(app.equipment_presets())
                elif path == "/api/library":             # 라이브러리 사진 목록(설비 이름과 맞는 것 먼저)
                    q = parse_qs(url.query)
                    self._json(app.library_list((q.get("name") or [""])[0], (q.get("q") or [""])[0]))
                elif path.startswith("/library/"):          # 라이브러리 사진(읽기만)
                    body = app.library_file(unquote(path)[len("/library/"):])
                    if body is None:
                        self._json({"ok": False, "errors": ["라이브러리 이미지가 없습니다"]}, 404)
                    else:
                        self._send(200, body, mimetypes.guess_type(path)[0] or "application/octet-stream")
                elif path == "/api/plan/import":         # 사업계획서에서 고친 설비 값 후보(저장하지 않는다)
                    self._json(app.plan_import((parse_qs(url.query).get("doc") or [""])[0]))
                elif path == "/api/collection/import":   # 사업계획서의 수집 표에서 수집 그룹 초안(저장하지 않는다)
                    self._json(app.collection_import((parse_qs(url.query).get("doc") or [""])[0]))
                elif path.startswith("/out/"):
                    f = app.out_file(unquote(path)[len("/out/"):])
                    if f is None:
                        self._json({"ok": False, "errors": ["파일이 없습니다"]}, 404)
                    else:
                        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                        self._send(200, f.read_bytes(), ctype, f.name if parse_qs(url.query).get("download") else None)
                elif path.startswith("/img/drawview/"):     # 고르지 않은 도면 틀의 설치 위치도 미리 보기(2026-12-02)
                    png = app.drawing_view(unquote(path)[len("/img/drawview/"):])
                    if png is None:
                        self._json({"ok": False, "errors": ["그림이 없습니다"]}, 404)
                    else:
                        self._send(200, png, "image/png")
                elif path.startswith("/img/element/"):
                    png = app.element_image(unquote(path)[len("/img/element/"):])
                    if png is None:
                        self._json({"ok": False, "errors": ["그림이 없습니다"]}, 404)
                    else:
                        self._send(200, png, "image/png")
                elif path == "/api/hw":                   # HW 구성도 작업판의 상자 자리(?slots=1: 구성 모드의 빈 자리도)
                    q = parse_qs(url.query)
                    self._json(app.hw_geometry(q.get("slots") == ["1"], (q.get("fig") or [None])[0], q.get("legacy") == ["1"]))
                elif path == "/img/hw":                  # 2.1 HW 구성도 미리 보기(파일로 저장하지 않는다, ?slots=1: 구성 모드)
                    q = parse_qs(url.query)
                    self._send(200, app.hw_png(q.get("slots") == ["1"], (q.get("fig") or [None])[0], q.get("canvas") == ["1"], q.get("legacy") == ["1"]),
                               "image/png")
                elif path == "/api/std":                 # 2.8 표준연계 창의 처음 값(2026-11-30)
                    self._json(app.std_state())
                elif path == "/img/std":                 # 2.8 표준연계 그림(저장한 값, 새 창으로 띄우기)
                    self._send(200, app.std_png(), "image/png")
                elif path == "/api/collect":             # 데이터 집계 포인트 작업판의 상자 자리(지금 도면)
                    self._json(app.collect_geometry())
                elif path == "/img/collect":             # 데이터 집계 포인트 미리 보기(지금 도면, 파일로 저장하지 않는다)
                    png = app.collect_png((parse_qs(url.query).get("items") or ["1"])[0] != "0")   # items=0: 설비 표시 없이
                    if png is None:
                        self._json({"ok": False, "errors": ["도면 그림이 없습니다"]}, 404)
                    else:
                        self._send(200, png, "image/png")
                elif path.startswith("/img/"):
                    parts = unquote(path).split("/")[2:]
                    f = app.image_path(parts[0], "/".join(parts[1:]))
                    if f is None or not f.exists():
                        self._json({"ok": False, "errors": ["그림이 없습니다"]}, 404)
                    else:
                        name = None
                        if parts[0] == "eq" and parse_qs(url.query).get("download"):
                            e = next(e for e in app.project().equipment if e.id == parts[1])
                            name = e.name + f.suffix.lower()
                        self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream", name)
                else:
                    self._json({"ok": False, "errors": ["없는 주소입니다"]}, 404)
            except Exception as e:  # 화면에 원인을 보여 주기 위해 모든 오류를 응답으로 돌려준다
                self._json({"ok": False, "errors": [f"{type(e).__name__}: {e}"]}, 500)

        def _post(self) -> None:
            url = urlparse(self.path)
            path = url.path
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_UPLOAD:
                self._json({"ok": False, "errors": [f"파일이 너무 큽니다({MAX_UPLOAD // 2**20}MB 이하)"]}, 413)
                return
            body = self.rfile.read(n)
            try:
                data = json.loads(body.decode("utf-8")) if body and self.headers.get("Content-Type", "").startswith("application/json") else {}
                header = lambda k: unquote(self.headers.get(k, ""))     # noqa: E731  (한글은 encodeURIComponent 로 보낸다)
                if path == "/api/select":
                    self._json(studio.select(data.get("company") or self._view(url)[0] or None, data.get("drawing")))
                    return
                if path == "/api/shutdown":                 # 프로그램 끝내기: 답을 보낸 뒤 서버를 멈춘다(serve_forever 가 끝나 프로그램이 끝난다)
                    r = studio.shutdown_check()
                    self._json(r)
                    if r["ok"]:
                        threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                if path == "/api/claude/login":             # Claude 로그인 창 띄우기(claude auth login, 브라우저에서 승인)
                    from plan_review import start_login
                    self._json(start_login())
                    return
                if path == "/api/companies":
                    self._json(studio.create_company(data))
                    return
                if path == "/api/company-groups":           # 고객사 그룹(고객사가 없어도 받는다)
                    self._json(studio.company_group(data))
                    return
                if path == "/api/nas/settings":             # 결과물 저장 경로 {root, download}(빈 값이면 기본값, 고객사가 없어도 받는다)
                    import nas_store
                    try:
                        self._json(nas_store.save_settings(data.get("root"), data.get("download")))
                    except nas_store.NasError as e:
                        self._json({"ok": False, "errors": [str(e)]})
                    return
                if path.startswith("/api/companies/"):
                    cid, _, action = unquote(path)[len("/api/companies/"):].partition("/")
                    if action == "delete":
                        self._json(studio.delete_company(cid))
                    elif not action:
                        self._json(studio.update_company(cid, data))
                    else:
                        self._json({"ok": False, "errors": ["없는 주소입니다"]}, 404)
                    return
                app, stale = studio.bind(*self._view(url), write=True)   # 이 창이 보는 고객사·도면에 쓴다(Studio.bind)
                if stale:                                   # 이 창이 보던 고객사·도면이 다른 창에서 삭제됐다
                    self._json({"ok": False, "stale": True, "errors": [stale]}, 409)
                elif app is None:
                    self._json(NO_COMPANY)
                elif path == "/api/drawings":
                    self._json(studio.drawing_action(app, None, "add", {"name": header("X-Name")}, header("X-Filename"), body))
                elif path.startswith("/api/drawings/"):
                    did, _, action = unquote(path)[len("/api/drawings/"):].partition("/")
                    self._json(studio.drawing_action(app, did, action, data))
                elif path == "/api/plans":
                    self._json(studio.add_plan(app, header("X-Version"), header("X-Note"), header("X-Filename"), body))
                elif path.startswith("/api/plans/"):
                    pid, _, action = unquote(path)[len("/api/plans/"):].partition("/")
                    self._json(studio.plan_action(app, pid, action or "update", data))
                elif path == "/api/layout":
                    self._json(app.save_layout(json.loads(body.decode("utf-8"))))
                elif path == "/api/hw/drop":             # 위치 탭에서 끌어 놓은 상자로 구성도 바꾼다(공정, 붙일 곳, 틀 안·아래. 2026-11-30)
                    self._json(app.hw_drop(data))
                elif path == "/api/hw/route":            # 끄는 동안 선의 예상 경로(파일은 바꾸지 않는다, 2026-11-30)
                    self._json(app.hw_route(data))
                elif path == "/api/hw/layout":
                    self._json(app.save_hw_layout(data))
                elif path == "/api/hw/canvas":           # '수정2': 좌표 방식 배치(2026-12-02, docs/hw_canvas_plan.md)
                    self._json(app.hw_canvas(data))
                elif path == "/api/std":                 # 2.8 표준연계 저장(2026-11-30)
                    self._json(app.save_std(data))
                elif path == "/api/std/preview":         # 2.8 표준연계 창의 미리 보기(저장하지 않은 값)
                    self._send(200, app.std_png(data.get("std") or {}), "image/png")
                elif path in ("/api/hw/preview", "/api/collect/preview"):   # 데이터 수집 구성 창의 미리 보기(저장하지 않은 구성)
                    try:
                        self._send(200, app.hw_preview(data) if path == "/api/hw/preview" else app.collect_preview(data), "image/png")
                    except CollectionError as e:
                        self._json({"ok": False, "errors": [str(e)]}, 400)
                elif path == "/api/hw/preview/pack":      # 미리 보기 그림과 상자를 함께(배치 한 번, 2026-12-02 전사 점검 4단계)
                    try:
                        self._json(app.hw_preview_pack(data))
                    except CollectionError as e:
                        self._json({"ok": False, "errors": [str(e)]}, 400)
                elif path in ("/api/hw/preview/geo", "/api/collect/preview/geo"):   # 미리 보기의 상자(바뀌는 곳 강조)
                    try:
                        self._json(app.preview_geometry("hw" if path.startswith("/api/hw/") else "collect", data))
                    except CollectionError as e:
                        self._json({"ok": False, "errors": [str(e)]}, 400)
                elif path == "/api/hw/render":
                    self._json(app.render_hw_file())
                elif path == "/api/collect/layout":       # 데이터 집계 포인트 위치 조정(지금 도면, collect_layout.json)
                    self._json(app.save_collect_layout(data))
                elif path == "/api/collect/zones":        # 집계 원 목록(지금 도면, collect_layout.json 의 zones)
                    self._json(app.save_collect_zones(data))
                elif path == "/api/legend":
                    self._json(app.save_legend(data))
                elif path == "/api/funding":             # 4.1 설비 행의 재원 금액 {"funding": {"hw"|"nw": {"gov", "cash", "kind"}}(원) 또는 null}
                    self._json(app.save_funding(data.get("funding")))
                elif path == "/api/legend/preview":         # 저장하지 않은 범례 설정의 미리 보기(PNG)
                    self._send(200, app.legend_png(data), "image/png")
                elif path == "/api/color":
                    req = json.loads(body.decode("utf-8"))
                    self._json(app.set_colors(req.get("new"), req.get("existing")))
                elif path == "/api/render":
                    self._json(app.render())
                elif path == "/api/export/pptx":          # {"key": 그림 키} 지금 보는 그림 하나만(없으면 전체)
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.export_ppt(str(req.get("key") or "") or None))
                elif path == "/api/review":
                    req = json.loads(body.decode("utf-8"))
                    ids = req.get("ids")
                    self._json(app.review_start(str(req.get("doc", "")), str(req.get("action", "")),
                                                [str(x) for x in ids] if isinstance(ids, list) else None))
                elif path == "/api/review/adopt":
                    req = json.loads(body.decode("utf-8"))
                    self._json(app.review_adopt(str(req.get("doc", "")), str(req.get("version", ""))))
                elif path == "/api/plan/import":         # {"doc", "picks": [{"key", "value"}]} 고른 값을 기준정보로 가져온다
                    req = json.loads(body.decode("utf-8"))
                    picks = req.get("picks")
                    self._json(app.plan_import(str(req.get("doc", "")), picks if isinstance(picks, list) else []))
                elif path == "/api/collection":
                    self._json(app.save_collection(json.loads(body.decode("utf-8"))))
                elif path == "/api/collection/draft":    # '수정' 창 미리 보기의 고치기 하나(저장하지 않음) {"collection", "op"}
                    req = json.loads(body.decode("utf-8"))
                    self._json(app.draft_edit(req if isinstance(req, dict) else {}))
                elif path == "/api/collection/edit":     # 작업판 "구성" 모드의 고치기 하나 {"op", ...}
                    req = json.loads(body.decode("utf-8"))
                    self._json(app.edit_collection(req if isinstance(req, dict) else {}))
                elif path == "/api/collection/picture/delete":   # 자유 글자 설비의 이미지 빼기 {"name"}(2026-11-30)
                    from collection import remove_picture
                    self._json({"ok": True, "removed": remove_picture(app.dir, str(data.get("name") or ""))})
                elif path == "/api/collection/picture":
                    self._json(app.collection_picture(unquote(self.headers.get("X-Name", "")),
                                                      unquote(self.headers.get("X-Filename", "")), body))
                elif path == "/api/drawing":
                    self._json(app.upload_drawing(unquote(self.headers.get("X-Filename", "")), body))
                elif path == "/api/library/add":           # 아이콘 폴더에 명칭과 그림 더하기(본문은 그림, X-Name, X-Filename)
                    self._json(app.library_add(header("X-Name"), header("X-Filename"), body))
                elif path == "/api/sync":
                    req = json.loads(body.decode("utf-8"))
                    only = req.get("only")
                    self._json(app.start_sync(str(req.get("doc", "")), bool(req.get("pdf")), bool(req.get("change_table")),
                                              [str(x) for x in only] if isinstance(only, list) else None))
                elif path == "/api/nas/plan":              # NAS 에 넣기 미리 보기 {cats, result}(NAS 에 쓰지 않는다)
                    cats = data.get("cats")
                    self._json(app.nas_plan([str(c) for c in cats] if isinstance(cats, list) else [],
                                            str(data.get("result") or "") or None))
                elif path == "/api/nas/put":               # 미리 본 목록 중 고른 것을 복사 {id, picks, target: nas|pc}
                    picks = data.get("picks")
                    self._json(app.nas_put(str(data.get("id", "")),
                                           [int(x) for x in picks] if isinstance(picks, list) else None,
                                           "pc" if data.get("target") == "pc" else "nas"))
                elif path == "/api/nas/pcfiles":           # 여러 파일을 고른 폴더로 받을 목록 {id, picks}
                    picks = data.get("picks")
                    self._json(app.nas_pc_list(str(data.get("id", "")), [int(x) for x in picks] if isinstance(picks, list) else None))
                elif path == "/api/nas/download":          # 한 파일을 브라우저로 {id, file, dest}
                    r = app.nas_download(str(data.get("id", "")), int(data.get("file", -1)), str(data.get("dest") or "") or None)
                    if r["ok"]:
                        self._send(200, r["body"], mimetypes.guess_type(r["name"])[0] or "application/octet-stream", r["name"])
                    else:
                        self._json(r)
                elif path == "/api/company-copy":          # 다른 고객사에서 복사 {from, parts}
                    self._json(app.company_copy(str(data.get("from", "")), data.get("parts") or [], True))
                elif path.startswith("/api/manage/"):
                    self._json(app.manage_action(path[len("/api/manage/"):], json.loads(body.decode("utf-8")) if body else {}))
                elif path == "/api/quotes":                # 견적서 올리기(X-Replace: 1 이면 같은 이름을 바꿔 쓴다)
                    self._json(app.quote_action("add", header("X-Filename"), body=body, replace=header("X-Replace") == "1"))
                elif path.startswith("/api/quotes/"):      # /api/quotes/<파일>/sheet {sheet}, /api/quotes/<파일>/remove
                    file, _, action = unquote(path)[len("/api/quotes/"):].rpartition("/")
                    self._json(app.quote_action(action, file, data))
                elif path == "/api/master/rebuild":        # {"apply": false} 바뀔 내용만, true 면 다시 만들어 저장
                    self._json(app.rebuild_master(bool(data.get("apply"))))
                elif path == "/api/sync/preview":          # {"doc", "key", "picked"} 반영 창의 항목 미리 보기(기존 문서와 수정안, 2026-12-04)
                    self._json(app.sync_preview(str(data.get("doc", "")), str(data.get("key", "")), data.get("picked") or []))
                elif path == "/api/figure/png":           # {"key": 그림 키} 그림 하나를 PNG 로(out/<그림 이름>.png)
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.figure_png(str(req.get("key", ""))))
                elif path == "/api/figure/upload":        # 올린 그림 파일(본문, X-Filename, X-Figure: 그림 키)
                    self._json(app.upload_figure(header("X-Figure"), header("X-Filename"), body))
                elif path == "/api/figure/revert":        # {"key"} 올린 그림을 지운다(자동 그림을 넣는다)
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.figure_revert(str(req.get("key", ""))))
                elif path == "/api/figure/use":           # {"key", "use"} 넣을 그림 고르기(올린 그림·자동 그림, 2026-12-07)
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.figure_use(str(req.get("key", "")), bool(req.get("use"))))
                elif path == "/api/pptx/read":            # 고친 PPT 올리기(본문은 파일, X-Filename): 바뀐 것 목록
                    self._json(app.pptx_read(header("X-Filename"), body, header("X-Figure")))
                elif path == "/api/pptx/claude":          # {"import_id", "key"} 새 도형을 Claude 로 읽는다(누를 때만, 따로 실행)
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.pptx_claude(str(req.get("import_id", "")), str(req.get("key", ""))))
                elif path == "/api/pptx/apply":           # {"import_id", "picks": [바꿀 것 id], "extra": [Claude 제안 id]}
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.pptx_apply(str(req.get("import_id", "")), req.get("picks"), req.get("extra")))
                elif path in ("/api/versions/save", "/api/versions/restore"):   # {"key", "note"} / {"key", "v"}
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.version_action(path.rsplit("/", 1)[-1], req))
                elif path == "/api/rooms/find":           # 지금 도면을 Claude 로 읽는다(누를 때, 또는 도면을 올린 뒤 {"auto": true}, 따로 실행)
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.rooms_find(auto=bool(req.get("auto"))))
                elif path == "/api/rooms/preview":        # 설비 정보 창의 도면에 보일 이 설비의 자리 {"drawing", "eq", "qty"}(배치는 그대로, 2026-12-03)
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.rooms_preview(req.get("drawing") or None, req.get("eq") or None, req.get("qty"), req.get("items")))
                elif path == "/api/rooms/place":          # {"mapping": {설치 위치: 장소 번호}} 남은 수량을 놓을 자리
                    req = json.loads(body.decode("utf-8")) if body else {}
                    # only: [설비 식별자](그 설비만, 2026-11-30). keep: 놓인 표시는 두고 남은 수량만(2026-12-04)
                    self._json(app.rooms_place(req.get("mapping"), req.get("only"), bool(req.get("keep"))))
                elif path == "/api/locations":          # 설치 위치(설비 표의 열) {"locations": [...], "renamed": {이전: 새}}
                    req = json.loads(body.decode("utf-8")) if body else {}
                    self._json(app.set_locations(req.get("locations"), req.get("renamed")))
                elif path == "/api/equipment":
                    self._json(app.edit_equipment("add", None, json.loads(body.decode("utf-8"))))
                elif path.startswith("/api/equipment/"):
                    parts = unquote(path).split("/")[3:]          # <식별자>[/delete|/image]
                    action = parts[1] if len(parts) > 1 else "update"
                    if action == "image":
                        self._json(app.edit_equipment("image", parts[0], filename=unquote(self.headers.get("X-Filename", "")), body=body))
                    else:
                        self._json(app.edit_equipment(action, parts[0], json.loads(body.decode("utf-8")) if body else None))
                else:
                    self._json({"ok": False, "errors": ["없는 주소입니다"]}, 404)
            except (WorkspaceError, MasterError) as e:      # 입력 오류는 화면에 보여 줄 문장으로 돌려준다
                self._json({"ok": False, "errors": [str(e)]})
            except Exception as e:
                self._json({"ok": False, "errors": [f"{type(e).__name__}: {e}"]}, 500)

        def log_message(self, fmt, *args):  # 요청 기록은 남기지 않는다(경로에 업체명이 들어갈 수 있음)
            pass

    return Handler


def make_studio(folder: str | Path) -> Studio:
    """작업 폴더면 그대로, 업체 폴더(project.json 이 있음)면 그 상위 폴더를 작업 폴더로 하고 그 업체를 먼저 연다."""
    folder = Path(folder).resolve()
    if (folder / "project.json").exists():
        return Studio(folder.parent, folder.name)
    if not folder.is_dir():
        raise FileNotFoundError(f"작업 폴더가 없습니다: {folder}")
    return Studio(folder)


class _Server(ThreadingHTTPServer):
    # 윈도에서 SO_REUSEADDR 를 켜면 이미 쓰는 포트에도 오류 없이 붙어, 먼저 띄운 서버(이전 코드)가 계속 응답했다(2026-11-27 시험에서
    # 코드를 고친 뒤 다시 띄운 서버가 쓰이지 않았다). 윈도에서는 끄고 같은 포트면 시작하지 않는다(다른 체제는 표준 라이브러리 그대로).
    allow_reuse_address = sys.platform != "win32"
    # 받기를 기다리는 연결 칸. 표준 라이브러리 기본값 5 로는, 서버가 그림을 그리느라 바쁜 사이 브라우저가 한꺼번에 보낸 요청(상자 자리·그림·
    # 상태 다시 읽기) 가운데 칸을 넘은 것을 윈도가 바로 거절해 화면에 "서버에 연결하지 못했습니다"가 떴다(2026-12-07 화면 점검 office_attach 가
    # 바쁜 PC 에서 되풀이해 실패, 12-04 의 Edge '연결 기기 수량 되돌리기 저장' 실패도 같은 문장이었다). 요청은 받아 두고 차례로 처리한다
    request_queue_size = 128

    def handle_error(self, request, client_address):
        # 요청 줄을 읽기 전에 브라우저가 끊으면 표준 라이브러리(handle_one_request)에서 오류가 난다. 끊긴 연결만 기록하지 않는다.
        if isinstance(sys.exc_info()[1], CLIENT_GONE):
            return
        super().handle_error(request, client_address)


def serve(folder: str, port: int = 8765) -> ThreadingHTTPServer:
    """port 를 이미 다른 프로그램(먼저 띄운 이 서버 등)이 쓰면 OSError 를 낸다."""
    studio = make_studio(folder)
    srv = _Server(("127.0.0.1", port), make_handler(studio))
    srv.studio = studio
    return srv


def idle_due(studio: Studio, minutes: float, now: float) -> bool:
    """화면 알림(요청)이 minutes 분 넘게 없고 실행 중인 작업도 없으면 True."""
    return now - studio.last_seen > minutes * 60 and not studio.busy()


def start_idle_exit(srv, minutes: float, interval: float = 30, clock=time.monotonic, wait=time.sleep):
    """실행 파일로 띄운 서버(환경변수 BPA_IDLE_EXIT_MIN)는 브라우저를 닫은 채 minutes 분이 지나면 스스로 끝난다(docs/local_exe.md 5.3절).
    PC 가 잠들었다 깨면 그사이 알림이 없었으므로, 감시 간격이 크게 벌어지면 그때부터 다시 센다(열어 둔 화면이 다시 알릴 틈을 준다)."""
    def loop() -> None:
        prev = clock()
        while True:
            wait(interval)
            now = clock()
            with srv.studio.lock:
                if now - prev > interval * 3:
                    srv.studio.last_seen = max(srv.studio.last_seen, now)
                prev = now
                due = idle_due(srv.studio, minutes, now)
            if due:
                print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 화면 알림이 {minutes:g}분 넘게 없어 끝냅니다")
                srv.shutdown()
                return

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
    srv = serve(sys.argv[1], port)
    print(f"설치 위치도 배치 도구: http://127.0.0.1:{port}  (끝내려면 Ctrl+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
