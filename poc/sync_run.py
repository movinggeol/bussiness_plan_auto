"""문서 반영 실행: 마스터 기준으로 문서를 고치고 결과 파일(문서, PDF, 수정전후 대비표 초안, 변경 내역)을 만든다.
그림(범례, 2.3, 2.1, 데이터 집계 포인트, 표준연계)은 다시 그려 바꾸고, 전과 달라졌으면 변경 목록과 대비표에도 남긴다.

명령줄(bpa.py sync)과 배치 화면의 "문서 반영"이 같은 함수를 쓴다. 원본 문서는 바꾸지 않고 결과를 다른 파일로 저장한다.
"""
from __future__ import annotations

import re
from pathlib import Path

from draft import DRAFT_KEY, is_blank_form, prepare_form
from equipment import Project, project_colors
from form_config import heading, open_doc
from sync_plan import LABELS


def _without_layout_section(notes: list[str], keys: tuple[str, ...] = ("설치 위치도",)) -> list[str]:
    """방금 다시 그린 그림의 절을 '그림을 확인할 절' 알림(text_sync.PICTURE_NOTE)에서 뺀다. keys: 뺄 절 제목에 든 글자."""
    from text_sync import PICTURE_NOTE
    out = []
    for n in notes:
        if n.startswith(PICTURE_NOTE + ": "):
            head, _, body = n.partition(": ")
            secs = [s for s in body.split("; ") if not any(k in s for k in keys)]
            if not secs:
                continue
            n = head + ": " + "; ".join(secs)
        out.append(n)
    return out


def _deletable_16(pdir: Path) -> set[str]:
    """1.6 표에서 지워도 되는 행: 이 도구가 다루다 마스터에서 지운 설비(overrides.json 의 removed, removed_detail)."""
    import json
    from hwpx_doc import norm
    p = pdir / "overrides.json"
    if not p.exists():
        return set()
    ov = json.loads(p.read_text(encoding="utf-8"))
    names = list(ov.get("removed", [])) + [d.get("equipment", {}).get("name", "") for d in ov.get("removed_detail", [])]
    return {norm(n) for n in names if n}


def _apply_collection(doc, prj: Project, pdir: Path, color: str | None, notes: list[str], say, redraw_hw: bool = True,
                      hit=None, grow: bool = False, exclude: set | None = None) -> tuple[str, ...]:
    """수집 구성(collection.json)으로 2.1 HW 구성도를 다시 그리고(redraw_hw) 2.7.3·1.4·2.8 을 대조한다.

    2.7.1 데이터 집계 포인트 그림은 여기서 그리지 않는다(반영 항목 collect, _apply_collect_picture). hit: 미리 정한 2.1 그림 자리.
    다시 그린 절의 제목 글자를 돌려준다('그림을 고쳐야 하는 절' 알림에서 뺀다). 그룹이 없으면 아무것도 하지 않는다.
    """
    from collection import check_collection, check_collection_doc, headings, load_collection, renamed_notes
    from diagrams import apply_hw

    col = load_collection(pdir)
    if not col["groups"]:
        return ()
    h = headings(col, doc)
    redrawn = []
    for msg in check_collection(prj, col):
        notes.append(f"[확인 필요] 데이터 수집 구성: {msg}")
    if redraw_hw:
        say("HW 구성도를 다시 그리는 중")
        try:
            notes.append("HW 구성도 그림을 다시 그렸습니다(" + apply_hw(doc, prj, col, color, heading=h["hw"], hit=hit, grow=grow,
                                                                        exclude=exclude) + ")")
            redrawn.append(h["hw"])
            notes.extend(renamed_notes(prj, col))       # 표기 통일(collection.json 의 renamed)로 바뀐 이름을 알린다
        except ValueError as e:
            notes.append(f"[확인 필요] HW 구성도 그림을 바꾸지 못했습니다: {e}")
    for msg in check_collection_doc(doc, prj, col):
        notes.append(f"[확인 필요] {msg}")
    return tuple(redrawn)


def _labels(keys: list[str], lays) -> list[str]:
    """반영 항목 키(t16, layout:d1 …)를 화면과 같은 이름으로 바꾼다(변경 내역 파일에 쓴다)."""
    names = {f"layout:{m['id']}": m["name"] for m, _ in lays}
    return [LABELS.get(k) or (f"설치 위치도 그림: {names[k]}" if k in names else k) for k in keys]   # 반영 창과 같은 이름(장 번호 없음, 2026-11-30)


def _before_pdf(doc_path: Path, out: Path, pdf_convert, say) -> Path:
    """수정 전 사업계획서의 PDF(대비표의 수정 전 그림). 원본 옆에 원본보다 새 PDF 가 있으면 그것을, 없으면 결과 폴더에 만든다."""
    near = doc_path.with_suffix(".pdf")
    if near.exists() and near.stat().st_mtime >= doc_path.stat().st_mtime:
        return near
    target = out.with_name(out.stem + "_수정전.pdf")
    say("수정 전 문서를 한글로 PDF로 만드는 중(수정 전후 그림, 1~2분)")
    if pdf_convert is not None:
        pdf_convert(doc_path, target)
    else:
        from hwp_auto import hwp_convert
        hwp_convert(doc_path, target, "PDF")
    return target


def _apply_collect_picture(doc, prj: Project, col: dict, pdir: Path, color, drawn_lays, hit, notes, applied, say,
                           draft: bool) -> list[str]:
    """데이터 집계 포인트 그림을 그린다(docs/collect_point_plan.md). 도면이 여럿이면 수집 장치가 가장 많이 놓인 도면을
    그 도면 작업판의 "데이터 집계 포인트" 탭에서 옮긴 위치(collect_layout.json)로 그린다. 수집 장치를 어느 도면에도 놓지 않은 그룹은
    그림 위쪽에 글자로 모으고, 다른 도면에 놓인 그룹은 넣지 않고 알린다. 바뀐 알림 목록을 돌려준다.
    draft(양식 초안)면 그린 그대로 넣고 틀을 본문 너비로 키우고, 작성된 사업계획서면 기존 그림 틀 비율에 맞춰 넣는다
    (2026-11-25 사용자 요청으로 작성된 사업계획서에도 반영한다)."""
    from collect_diagram import collect_points, groups_elsewhere, load_zones, zone_count
    from collection import group_label
    from diagrams import apply_collect
    if hit is None:
        notes.append(f"[확인 필요] '{heading(doc, 'collect')}' 절에서 그림 자리를 찾지 못해 데이터 집계 포인트 그림을 그리지 않았습니다")
        return notes
    if not drawn_lays:
        notes.append("[확인 필요] 설비를 놓은 도면이 없어 데이터 집계 포인트 그림을 그리지 않았습니다")
        return notes
    # 집계 원을 만든 도면은 원의 수로, 아니면 수집 장치가 놓인 그룹 수로 고른다(같으면 원을 만든 도면)
    meta, lay = max(drawn_lays, key=lambda ml: (zone_count(prj, pdir, ml[0]["id"], ml[1]), len(collect_points(prj, col, ml[1])[0])))
    skip = groups_elsewhere(prj, col, lay, [ly for m, ly in drawn_lays if m["id"] != meta["id"]])
    say("데이터 집계 포인트 그림을 그리는 중")
    notes.append(f"데이터 집계 포인트 그림을 그렸습니다({'양식 초안, ' if draft else ''}'{meta['name']}' 도면, "
                 + apply_collect(doc, prj, col, lay, pdir, color, hit=hit, drawing_id=meta["id"], skip=skip, grow=draft) + ")")
    _, unplaced = collect_points(prj, col, lay)
    if load_zones(pdir, meta["id"]) is not None:    # 집계 원 도면: 수집 그룹은 그리지 않으므로 글자로 모은 그룹이 없다
        unplaced = []
    left = [group_label(prj, g) for g in unplaced if g["id"] not in skip]
    away = [group_label(prj, g) for g in unplaced if g["id"] in skip]
    if left:
        notes.append("[확인 필요] 데이터 집계 포인트: 수집 장치를 도면에 놓지 않은 그룹을 그림 위쪽에 글자로 모아 두었습니다(" + "; ".join(left) + ")")
    if away:
        notes.append(f"[확인 필요] 데이터 집계 포인트: 수집 장치가 다른 도면에 있는 그룹은 '{meta['name']}' 도면 그림에 넣지 않았습니다("
                     + "; ".join(away) + ")")
    applied.append("collect")
    return _without_layout_section(notes, (heading(doc, "collect"),))


PICTURE_ITEMS = {"legend": "범례", "hw": "HW 구성도", "collect": "데이터 집계 포인트", "standard": "표준연계"}


def _same_picture(a: bytes | None, b: bytes | None) -> bool:
    """두 그림 파일이 같은 그림인지(파일이 달라도 화소가 같으면 같다). 열 수 없으면 다르다고 본다."""
    import io
    from PIL import Image
    if a is None or b is None:
        return a is b
    if a == b:
        return True
    try:
        with Image.open(io.BytesIO(a)) as x, Image.open(io.BytesIO(b)) as y:
            return x.size == y.size and x.convert("RGB").tobytes() == y.convert("RGB").tobytes()
    except Exception:              # noqa: BLE001  (그림을 열지 못하면 바뀐 것으로 알린다)
        return False


def picture_changes(doc, slots: dict, applied: list[str], before: dict[str, bytes], lays, col: dict) -> list:
    """다시 그린 그림 가운데 반영 전과 달라진 것을 변경(Change)으로 돌려준다. 변경 목록과 수정전후 대비표에 그 절이 나온다
    (2026-11-25 사용자 요청: 2.1·2.7.1 그림을 반영했는지 결과에서 확인할 수 없었다. 대비표에는 글자를 고친 절만 나왔다).
    절 이름은 문서의 제목 글자다(대비표가 PDF 에서 그 쪽을 찾는다). before: 반영 전 그림 파일 {항목 키: 내용}."""
    from collection import headings
    from hwpx_doc import para_text
    from sync import Change
    names = {f"layout:{m['id']}": m["name"] for m, _ in lays}
    keys = headings(col, doc)
    out = []
    for k in applied:
        hit = slots.get(k)
        if hit is None or (k not in PICTURE_ITEMS and not k.startswith("layout:")):
            continue
        if _same_picture(before.get(k), doc.data.get(hit[2])):
            continue
        h = keys[k] if k in ("hw", "collect", "standard") else heading(doc, "layout")     # 범례는 2.3 절에 있다
        _, p = doc.find_paragraph(h)
        section = " ".join(para_text(p).split()) if p is not None else h
        item = PICTURE_ITEMS.get(k) or f"설치 위치도({names.get(k, k)})"
        out.append(Change(section, item, "그림", "이전 그림", "다시 그린 그림"))
    return out


def _fill_pictures(pdir: Path, say) -> list[str]:
    """양식 초안: 그림이 없는 설비에 라이브러리에서 이름이 같은 그림을 넣고 무엇을 넣었는지 알림으로 돌려준다.
    라이브러리에 연결할 수 없으면 멈추지 않고 알린다."""
    from library import LibraryError, fill_pictures
    say("그림 없는 설비에 라이브러리 그림을 넣는 중")
    try:
        filled, left = fill_pictures(pdir)
    except LibraryError as e:
        return [f"[확인 필요] 그림 없는 설비에 라이브러리 그림을 넣지 못했습니다: {e}"]
    notes = []
    if filled:
        notes.append("그림이 없는 설비에 라이브러리 그림을 넣었습니다(기준정보에 저장): "
                     + ", ".join(f"{name}({rel})" for name, rel in filled))
    if left:
        notes.append("[확인 필요] 라이브러리에 같은 이름의 그림이 없어 그림 없이 그린 설비: " + ", ".join(left))
    return notes


def _apply_standard_picture(doc, prj: Project, col: dict, color, hit, notes, applied, say, draft: bool) -> list[str]:
    """2.8 표준연계 그림을 그린다(standard_diagram.py, 양식: 기획팀 라이브러리 표준연계.pptx). draft(양식 초안)면 그린 그대로
    넣고 틀을 키우고, 작성된 사업계획서면 기존 그림 틀 비율에 맞춘다(2026-11-25 사용자 요청으로 작성된 사업계획서에도 반영한다).
    OPC-UA 표준연계 그룹이 없으면 아무것도 하지 않는다(절을 빼라는 알림은 check_collection_doc 이 한다).
    사용자가 고친 표준연계(std, 2026-11-30)가 있으면 그 값으로 판단한다(standard_diagram.has_standard)."""
    from diagrams import apply_standard
    from standard_diagram import has_standard
    if not has_standard(col):
        return notes
    if hit is None:
        notes.append(f"[확인 필요] '{heading(doc, 'standard')}' 절에서 그림 자리를 찾지 못해 표준연계 그림을 그리지 않았습니다")
        return notes
    say("표준연계 그림을 그리는 중")
    notes.append("표준연계 그림을 그렸습니다(" + ("양식 초안, " if draft else "") + apply_standard(doc, prj, col, color, hit=hit, grow=draft) + ")")
    applied.append("standard")
    return _without_layout_section(notes, (heading(doc, "standard"),))


def run_sync(project_dir: str | Path, doc_path: str | Path, out_path: str | Path, color: str | None = None,
             existing_color: str | None = None, no_layout: bool = False, change_table: str | Path | None = None,
             pdf: bool = False, pdf_required: bool = True, progress=None, no_collect: bool = False,
             only=None, state_key: str | None = None, text_fixes: list[dict] | None = None, pdf_convert=None,
             fill_pictures: bool = False, dry: bool = False) -> dict:
    """마스터 기준으로 문서를 고친다.

    only: 반영할 항목(sync_plan 의 키: draft, tables, t16, legend, layout:<도면 id>, hw, collect, standard). None 이면 모두(명령줄의 기본).
      화면은 sync_plan.plan 이 미리 고른 항목(반영할 수 있는 항목 전부, 처음 바꾸는 그림은 확인 후)을 사용자가 확인해 보낸다.
      draft(양식 초안)는 문서가 작성 전 공고 양식일 때만 한다(docs/form_draft.md). 범례 자리가 없으면 멈추지 않고 알린다.
      작성 전 공고 양식이면 먼저 그림 자리를 정한다(draft.prepare_form: 예시 그림 표시, 범례를 고르면 설치 위치도 뒤에 범례 자리).
      다시 그려 달라진 그림은 변경(picture_changes)으로도 남는다(변경 목록, 수정전후 대비표).
    state_key: 반영 기록(sync_state.json)의 버전 키. 없으면 "file:<문서 파일 이름>". 바꾼 그림을 남긴다.
    color·existing_color: 이번 실행에만 쓸 색(없으면 마스터 값). no_layout: 설치 위치도 그림을 바꾸지 않는다.
    no_collect: 수집 구성(collection.json)으로 그리는 그림(2.1 HW 구성도, 데이터 집계 포인트, 표준연계)을 바꾸지 않는다.
    change_table: 수정전후 대비표 양식(.hwpx). 주면 초안을 만든다(쪽 번호를 읽기 위해 PDF 도 만든다).
    pdf: 결과를 한글로 PDF 로도 저장한다. pdf_required 가 False 이면 PDF 를 만들지 못해도 멈추지 않고 알림에 남긴다.
    progress(문장): 진행 단계를 알릴 때 부른다.
    text_fixes: 설비 부분 찾기(plan_review)에서 고른, 설비 값만 바꾸는 문장 [{"section", "topic", "before", "after"}].
    pdf_convert(원본, 결과): PDF 를 만드는 함수(시험에서 바꿔 끼운다). 없으면 한글로 만든다.
    fill_pictures: 양식 초안일 때 그림이 없는 설비에 라이브러리에서 이름이 같은 그림을 넣는다(library.fill_pictures, 기준정보의
      그림이 바뀐다). 화면과 명령줄이 켠다. 작성된 사업계획서에는 쓰지 않는다.
    dry: 미리 보기(2026-12-04 사용자 요청: 반영 창에서 항목마다 기존 문서와 수정안을 본다, sync_preview.py). 메모리의 문서만 고치고
      저장·기록·보고서·PDF 는 하지 않으며 기준정보도 바꾸지 않는다(fill_pictures 를 하지 않는다). 돌려주는 값은
      {"doc": 고친 HwpxDoc, "changes": [Change], "notes", "applied", "slots", "before_pics"}.

    돌려주는 값: {"changes": [문장], "notes": [문장], "lines": 변경 내역 파일의 줄들, "applied": [반영한 항목],
                 "files": {"hwpx", "pdf", "change_table", "report"} (만들지 않은 것은 None, 대비표 그림을 넣었으면 "before_pdf"),
                 "budget": [{"item", "before", "after"}] (사업비 요약 sync.budget_summary 의 반영 전후)}
    "tables"를 반영하면 H/W 견적서(엑셀)에서 고칠 곳(equipment.quote_fixes)을 알림에 넣는다.
    색이 잘못됐거나 마스터가 없으면 ValueError.
    """
    from collect_diagram import has_zones
    from collection import load_collection
    from layout import apply_layout, check_layout
    from equipment import quote_fixes
    from sync import budget_summary, section_headings, sync_all
    from sync_plan import drawn, item_keys, picture_slots, record
    from workspace import layouts

    say = progress or (lambda text: None)
    pdir, out = Path(project_dir), Path(out_path)
    master = pdir / "project.json"
    if not master.exists():
        raise ValueError(f"설비 기준정보가 없습니다: {master}")
    prj = Project.load(master)
    if existing_color:
        prj.existing_color = existing_color          # 이번 실행에만 쓴다(마스터 파일은 바꾸지 않는다)
    project_colors(prj, color)                       # 색을 먼저 확인한다(잘못되면 ValueError)

    say("문서를 읽는 중")
    doc = open_doc(doc_path, pdir)
    budget_before = budget_summary(doc)
    lays = layouts(pdir)                            # 모든 도면(도면 순서). 수량은 합쳐서 비교하고 그림은 도면마다 하나씩 넣는다
    col = load_collection(pdir)
    sel = set(item_keys(lays, col, doc, pdir)) if only is None else set(only)
    if no_layout:
        sel = {k for k in sel if not k.startswith("layout:")}
    if no_collect:
        sel -= {"hw", "collect", "standard"}
    blank = is_blank_form(doc)
    draft = DRAFT_KEY in sel and blank               # 작성된 문서에 draft 를 보내도 초안 처리를 하지 않는다
    prep_notes = []
    if blank:                                        # 공고 양식의 그림 자리(예시 그림 표시, 범례 자리)를 먼저 정한다(반영 계획과 같게)
        prep_notes = [n for n in prepare_form(doc, legend="legend" in sel) if "만들지 못했습니다" in n]
    slots = picture_slots(doc, prj, pdir, lays, col)  # 그림 자리를 한꺼번에 정한다(고르지 않은 항목의 그림을 건너뛰도록)
    before_pics = {k: doc.data.get(v[2]) for k, v in slots.items() if v}   # 반영 전 그림(바뀐 그림만 변경으로 남긴다)
    applied = [DRAFT_KEY] if draft else []
    fill_notes: list[str] = []
    if draft and fill_pictures and not dry:          # 그림 없는 설비에 라이브러리 그림(2026-11-24, 범례·2.1·2.3·2.7.1·2.8 에 쓰인다)
        fill_notes = _fill_pictures(pdir, say)
        prj = Project.load(master)
        # 수집 구성의 자유 글자 장치(Edge PC, PLC 등)에 넣은 그림도 이번 반영의 2.7.1·2.8 그림에 쓴다. 전에는 기준정보만 다시 읽어
        # 첫 초안의 데이터 집계 포인트 그림에만 그림이 빠지고, 다시 반영하면 그림이 바뀌었다(2026-11-27 2027 양식 시험)
        col = load_collection(pdir)
        if existing_color:
            prj.existing_color = existing_color
    say("양식 초안을 만드는 중" if draft else "표와 문장을 고치는 중")
    parts = [k for k in ("t16", "tables", "legend") if k in sel]
    legend_missing = "legend" in parts and slots.get("legend") is None
    if legend_missing:
        parts.remove("legend")
        if only is None and not draft:
            raise ValueError("범례 그림을 찾지 못했습니다")
    pre_changes, pre_notes = [], []
    if text_fixes:                                   # 검토한 문장은 원문에서 옮긴 것이므로 도구의 문장 규칙보다 먼저 고친다
        from plan_review import apply_text_fixes
        from sync import Change
        pre_changes, pre_notes = apply_text_fixes(doc, text_fixes, Change)
        if pre_changes:
            applied.append("text")
    changes, notes = sync_all(doc, prj, color, parts, slots.get("legend"), _deletable_16(pdir), draft=draft)
    if draft and slots.get("legend") is None:        # 화면에서는 범례 항목을 고를 수 없게 나오므로 고르지 않았어도 알린다
        notes.append(f"[확인 필요] 범례 그림 자리가 없어 범례를 넣지 못했습니다. 한글에서 '{heading(doc, "layout")}' 절의 설치 위치도 "
                     "아래에 그림을 하나 넣은 뒤 다시 반영하십시오")
    if draft:
        keep_pic = "" if (col.get("groups") or has_zones(pdir)) and "collect" in sel else f" '{heading(doc, 'collect')}' 그림도 바꾸지 않았습니다"
        notes.append(f"[확인 필요] 양식 초안: 수집 표('{heading(doc, 'plan_table')}' 등)의 예시 행은 바꾸지 않았습니다.{keep_pic}")
    if "tables" in parts:                           # 4.3 을 고쳤으면 H/W 견적서(엑셀)에서 고칠 곳도 알린다(엑셀은 고치지 않는다)
        notes += [f"[확인 필요] HW 견적서(엑셀): {m}" for m in quote_fixes(pdir, prj)]
    applied += parts
    changes, notes = pre_changes + changes, pre_notes + fill_notes + [f"[확인 필요] {n}" for n in prep_notes] + notes
    drawn_lays = [(meta, lay) for meta, lay in lays if drawn(pdir, lay)]
    if drawn_lays:
        for msg in check_layout(prj, [lay for _, lay in lays]):
            notes.append(f"[확인 필요] 설치 위치도 배치 수량: {msg}")
    picked = [(k, meta, lay) for k, (meta, lay) in enumerate(drawn_lays) if f"layout:{meta['id']}" in sel]
    if picked:
        say("설치 위치도를 다시 그리는 중")
        for k, meta, lay in picked:
            key = f"layout:{meta['id']}"
            hit = slots.get(key)
            if hit is None:
                if k == 0 and only is None:
                    raise ValueError("설치 위치도 그림을 찾지 못했습니다")
                notes.append(f"[확인 필요] '{meta['name']}' 도면의 설치 위치도를 넣지 못했습니다: '{heading(doc, "layout")}' 절에 "
                             f"{k + 1}번째 도면을 넣을 그림이 없습니다. 도면마다 그림 하나씩 쓰므로, 한글에서 2.3 절에 그림을 하나 더 넣은 뒤 다시 반영하십시오")
                continue
            done = apply_layout(doc, prj, lay, pdir, color, slot=k, hit=hit, grow=draft, drawing_id=meta["id"])
            notes.append(f"설치 위치도 그림을 다시 그렸습니다('{meta['name']}' 도면, {done})")
            applied.append(key)
        notes = _without_layout_section(notes)
    if "legend" in applied and not any(k.startswith("layout:") for k in applied):
        # 범례만 다시 그리면 번호가 기준정보 순서로 바뀌어, 그대로 둔 설치 위치도 그림의 번호와 어긋날 수 있다(2026-11-23 상진 시험)
        notes.append("[확인 필요] 범례 그림만 다시 그렸습니다. 설치 위치도 그림은 그대로이므로 범례의 번호가 설치 위치도의 번호와 "
                     "같은지 확인하십시오(다르면 범례 창에서 번호 순서를 맞추거나, 도면에 설비를 놓아 설치 위치도도 다시 그립니다)")
    others = {v[2] for k, v in slots.items() if v and k != "hw"}      # HW 구성도 둘째 장부터의 자리로 잡지 않는다
    redrawn = _apply_collection(doc, prj, pdir, color, notes, say, redraw_hw="hw" in sel, hit=slots.get("hw"), grow=draft,
                                exclude=others)
    if redrawn:
        applied.append("hw")
        notes = _without_layout_section(notes, redrawn)
    if "collect" in sel and (col.get("groups") or has_zones(pdir)):   # 데이터 집계 포인트: 작성된 사업계획서에도 그린다(2026-11-25, 집계 원 2026-11-26)
        notes = _apply_collect_picture(doc, prj, col, pdir, color, drawn_lays, slots.get("collect"), notes, applied, say, draft)
    if "standard" in sel:                         # 표준연계 그림: 작성된 사업계획서에도 그린다(2026-11-25 사용자 요청)
        notes = _apply_standard_picture(doc, prj, col, color, slots.get("standard"), notes, applied, say, draft)
    changes += picture_changes(doc, slots, applied, before_pics, lays, col)   # 다시 그려 달라진 그림도 변경으로 보인다
    if dry:                                          # 미리 보기: 저장하지 않고 고친 문서를 돌려준다
        return {"doc": doc, "changes": changes, "notes": notes, "applied": applied, "slots": slots, "before_pics": before_pics}
    mark = written = None
    if "tables" in applied:                          # 반영 표시와 기준 값: 사업계획서 값 가져오기의 세 값 비교(docs/doc_import.md 3.1)
        from doc_import import snapshot, stamp_doc
        mark = stamp_doc(doc)
        written = snapshot(doc, prj) if mark else None
    say("결과 문서를 저장하는 중")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    pictures = {k: slots[k][2] for k in applied if slots.get(k)}      # 바꾼 그림(같은 원본에서 다시 반영할 때 확인한 것으로 본다)
    key = state_key or f"file:{Path(doc_path).name}"
    record(pdir, key, pictures, Path(doc_path).name)
    if mark:
        from sync_plan import record_written
        record_written(pdir, mark, key, out.name, written)
    files = {"hwpx": out, "pdf": None, "change_table": None, "report": None}
    after = dict(budget_summary(doc))
    budget = [{"item": k, "before": v, "after": after.get(k, "")} for k, v in budget_before]
    lines = [f"문서: {doc_path} -> {out}", "반영한 항목: " + (", ".join(_labels(applied, lays)) or "없음"),
             "사업비(반영 전 -> 후)"] + [f"  {b['item']}: {b['before'] or '-'} -> {b['after'] or '-'}" for b in budget] + \
            [f"변경 {len(changes)}건"] + [f"  {c}" for c in changes]
    extra = []
    from hwp_auto import NO_HANGUL_PDF, has_hangul, hwp_convert
    if (pdf or change_table) and pdf_convert is None and not has_hangul():
        # 한글이 없는 PC(서버 등, 2026-12-03 사용자 결정): PDF 와 대비표의 그림·쪽 번호는 빼고 글자 대비표는 만든다
        if pdf_required:
            raise RuntimeError(NO_HANGUL_PDF)
        notes.append(f"{NO_HANGUL_PDF}" + ("(수정전후 대비표는 그림과 쪽 번호 없이 만듭니다)" if change_table else ""))
    elif pdf or change_table:
        say("한글로 PDF를 만드는 중(1~2분 걸릴 수 있습니다)")
        target = out.with_suffix(".pdf")
        try:
            if pdf_convert is not None:
                pdf_convert(out, target)
            else:
                hwp_convert(out, target, "PDF")
            files["pdf"] = target
            extra.append(f"PDF: {target}")
        except Exception as e:
            if pdf_required:
                raise
            notes.append(f"[확인 필요] PDF를 만들지 못했습니다(한글 자동화 확인 필요): {type(e).__name__}: {e}")
    if change_table and draft:
        notes.append("양식 초안은 고치기 전 판이 없어 수정전후 대비표를 만들지 않았습니다")
    elif change_table and changes:
        from change_table import build_change_table, change_marks, section_capture
        from hwp_auto import printed_pages
        heads = section_headings(doc, changes)
        pages = printed_pages(files["pdf"], heads) if files["pdf"] else None
        pictures, proto = None, None
        if files["pdf"]:                              # 수정 전후 그림(2026-11-23 결정): 원본도 PDF 가 있어야 한다
            try:
                before_pdf = _before_pdf(Path(doc_path), out, pdf_convert, say)
                # 바뀐 값은 주황 상자로 표시한다(2026-11-27 시연 회의, change_table.change_marks)
                pictures = {}
                for sec, h in heads.items():
                    mb, ma = change_marks(changes, sec)
                    pictures[sec] = (section_capture(before_pdf, h, mb), section_capture(files["pdf"], h, ma))
                proto = next((pic for pic, *_ in doc.pictures()), None)
                files["before_pdf"] = before_pdf
            except Exception as e:                    # 그림을 못 넣어도 글자 대비표는 만든다
                notes.append(f"[확인 필요] 수정 전후 그림을 넣지 못했습니다: {type(e).__name__}: {e}")
        say("수정전후 대비표 초안을 만드는 중")
        ct = out.with_name(out.stem + "_대비표.hwpx")
        n = build_change_table(str(change_table), str(ct), changes, prj.company, prj.business, pages,
                               pictures=pictures, proto_pic=proto)
        files["change_table"] = ct
        extra.append(f"수정전후 대비표 초안: {ct} (절 {n}개)" + ("" if pages else ", 쪽 번호 없음"))
    lines += ["알림"] + [f"  {n}" for n in notes] + extra
    report = out.with_name(out.stem + "_변경내역.txt")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files["report"] = report
    return {"changes": [str(c) for c in changes], "notes": [_plain_note(n) for n in notes], "lines": lines, "files": files,
            "applied": applied, "budget": budget}


_PIC_DETAIL = re.compile(r"^(?:image\d+ BinData/\S+ \d+x\d+|찾은 방법: .+)$")


def _plain_note(note: str) -> str:
    """화면에 보이는 알림에서 그림 자리의 세부(문서 안 그림 이름·파일·크기, 찾은 방법)를 뺀다. 변경 내역 파일에는 그대로 남긴다.
    2026-12-02 알림 점검: '범례 그림을 다시 그렸습니다(image47 BinData/image47.png 750x646, 찾은 방법: 원본 이름)'는 사람이 읽을 정보가 아니다."""
    m = re.fullmatch(r"(.*그림을 (?:다시 )?그렸습니다)\((.*)\)", note)
    if not m:
        return note
    keep = [p for p in m.group(2).split(", ") if not _PIC_DETAIL.match(p)]
    return m.group(1) + (f"({', '.join(keep)})" if keep else "")
