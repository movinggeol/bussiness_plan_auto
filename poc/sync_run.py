"""문서 반영 실행: 마스터 기준으로 문서를 고치고 결과 파일(문서, PDF, 수정전후 대비표 초안, 변경 내역)을 만든다.

명령줄(bpa.py sync)과 배치 화면의 "문서 반영"이 같은 함수를 쓴다. 원본 문서는 바꾸지 않고 결과를 다른 파일로 저장한다.
"""
from __future__ import annotations

from pathlib import Path

from draft import DRAFT_KEY, is_blank_form
from equipment import Project, project_colors
from hwpx_doc import HwpxDoc
from sync_plan import LABELS, LAYOUT_HEADING


def _without_layout_section(notes: list[str], keys: tuple[str, ...] = ("설치 위치도",)) -> list[str]:
    """방금 다시 그린 그림의 절을 '그림을 고쳐야 하는 절' 알림에서 뺀다. keys: 뺄 절 제목에 든 글자."""
    out = []
    for n in notes:
        if "그림을 고쳐야 하는 절" in n:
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
                      hit=None) -> tuple[str, ...]:
    """수집 구성(collection.json)으로 2.1 HW 구성도를 다시 그리고(redraw_hw) 2.7.3·1.4·2.8 을 대조한다.

    2.7.1 데이터 집계 포인트 그림은 바꾸지 않는다(2026-11-18 사용자 결정). hit: 미리 정한 2.1 그림 자리.
    다시 그린 절의 제목 글자를 돌려준다('그림을 고쳐야 하는 절' 알림에서 뺀다). 그룹이 없으면 아무것도 하지 않는다.
    """
    from collection import check_collection, check_collection_doc, headings, load_collection, renamed_notes
    from diagrams import apply_hw

    col = load_collection(pdir)
    if not col["groups"]:
        return ()
    h = headings(col)
    redrawn = []
    for msg in check_collection(prj, col):
        notes.append(f"[확인 필요] 데이터 수집 구성: {msg}")
    if redraw_hw:
        say("HW 구성도를 다시 그리는 중")
        try:
            notes.append("HW 구성도 그림을 다시 그렸습니다(" + apply_hw(doc, prj, col, color, heading=h["hw"], hit=hit) + ")")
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
    return [LABELS.get(k) or (f"2.3 설치 위치도: {names[k]}" if k in names else k) for k in keys]


def run_sync(project_dir: str | Path, doc_path: str | Path, out_path: str | Path, color: str | None = None,
             existing_color: str | None = None, no_layout: bool = False, change_table: str | Path | None = None,
             pdf: bool = False, pdf_required: bool = True, progress=None, no_collect: bool = False,
             only=None, state_key: str | None = None, text_fixes: list[dict] | None = None, pdf_convert=None) -> dict:
    """마스터 기준으로 문서를 고친다.

    only: 반영할 항목(sync_plan 의 키: draft, tables, t16, legend, layout:<도면 id>, hw). None 이면 모두(명령줄의 기본).
      화면은 sync_plan.plan 이 미리 고른 항목(반영할 수 있는 항목 전부, 처음 바꾸는 그림은 확인 후)을 사용자가 확인해 보낸다.
      draft(양식 초안)는 문서가 작성 전 공고 양식일 때만 한다(docs/form_draft.md). 범례 자리가 없으면 멈추지 않고 알린다.
    state_key: 반영 기록(sync_state.json)의 버전 키. 없으면 "file:<문서 파일 이름>". 바꾼 그림을 남긴다.
    color·existing_color: 이번 실행에만 쓸 색(없으면 마스터 값). no_layout: 설치 위치도 그림을 바꾸지 않는다.
    no_collect: 수집 구성(collection.json)으로 그리는 2.1 HW 구성도를 바꾸지 않는다.
    change_table: 수정전후 대비표 양식(.hwpx). 주면 초안을 만든다(쪽 번호를 읽기 위해 PDF 도 만든다).
    pdf: 결과를 한글로 PDF 로도 저장한다. pdf_required 가 False 이면 PDF 를 만들지 못해도 멈추지 않고 알림에 남긴다.
    progress(문장): 진행 단계를 알릴 때 부른다.
    text_fixes: 설비 부분 찾기(plan_review)에서 고른, 설비 값만 바꾸는 문장 [{"section", "topic", "before", "after"}].
    pdf_convert(원본, 결과): PDF 를 만드는 함수(시험에서 바꿔 끼운다). 없으면 한글로 만든다.

    돌려주는 값: {"changes": [문장], "notes": [문장], "lines": 변경 내역 파일의 줄들, "applied": [반영한 항목],
                 "files": {"hwpx", "pdf", "change_table", "report"} (만들지 않은 것은 None)}
    색이 잘못됐거나 마스터가 없으면 ValueError.
    """
    from collection import load_collection
    from layout import apply_layout, check_layout
    from sync import section_headings, sync_all
    from sync_plan import drawn, item_keys, picture_slots, record
    from workspace import layouts

    say = progress or (lambda text: None)
    pdir, out = Path(project_dir), Path(out_path)
    master = pdir / "project.json"
    if not master.exists():
        raise ValueError(f"설비 마스터가 없습니다: {master}")
    prj = Project.load(master)
    if existing_color:
        prj.existing_color = existing_color          # 이번 실행에만 쓴다(마스터 파일은 바꾸지 않는다)
    project_colors(prj, color)                       # 색을 먼저 확인한다(잘못되면 ValueError)

    say("문서를 읽는 중")
    doc = HwpxDoc(str(doc_path))
    lays = layouts(pdir)                             # 모든 도면(도면 순서). 수량은 합쳐서 비교하고 그림은 도면마다 하나씩 넣는다
    col = load_collection(pdir)
    slots = picture_slots(doc, prj, pdir, lays, col)  # 그림 자리를 한꺼번에 정한다(고르지 않은 항목의 그림을 건너뛰도록)
    sel = set(item_keys(lays, col, doc)) if only is None else set(only)
    if no_layout:
        sel = {k for k in sel if not k.startswith("layout:")}
    if no_collect:
        sel.discard("hw")
    draft = DRAFT_KEY in sel and is_blank_form(doc)  # 작성된 문서에 draft 를 보내도 초안 처리를 하지 않는다
    applied = [DRAFT_KEY] if draft else []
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
        notes.append(f"[확인 필요] 범례 그림 자리가 없어 범례를 넣지 못했습니다. 한글에서 '{LAYOUT_HEADING}' 절의 설치 위치도 "
                     "아래에 그림을 하나 넣은 뒤 다시 반영하십시오")
    if draft:
        notes.append("[확인 필요] 양식 초안: 2.7.1 데이터 집계 포인트 그림과 2.7.2·2.7.3 표의 예시 행은 바꾸지 않았습니다")
    applied += parts
    changes, notes = pre_changes + changes, pre_notes + notes
    drawn_lays = [(meta, lay) for meta, lay in lays if drawn(pdir, lay)]
    if drawn_lays:
        for msg in check_layout(prj, [lay for _, lay in lays]):
            notes.append(f"[확인 필요] 배치와 마스터 수량이 다릅니다: {msg}")
    picked = [(k, meta, lay) for k, (meta, lay) in enumerate(drawn_lays) if f"layout:{meta['id']}" in sel]
    if picked:
        say("설치 위치도를 다시 그리는 중")
        for k, meta, lay in picked:
            key = f"layout:{meta['id']}"
            hit = slots.get(key)
            if hit is None:
                if k == 0 and only is None:
                    raise ValueError("설치 위치도 그림을 찾지 못했습니다")
                notes.append(f"[확인 필요] '{meta['name']}' 도면의 설치 위치도를 넣지 못했습니다: '{LAYOUT_HEADING}' 절에 "
                             f"{k + 1}번째 도면을 넣을 그림이 없습니다. 도면마다 그림 하나씩 쓰므로, 한글에서 2.3 절에 그림을 하나 더 넣은 뒤 다시 반영하십시오")
                continue
            notes.append(f"설치 위치도 그림을 다시 그렸습니다('{meta['name']}' 도면, " + apply_layout(doc, prj, lay, pdir, color, slot=k, hit=hit) + ")")
            applied.append(key)
        notes = _without_layout_section(notes)
    redrawn = _apply_collection(doc, prj, pdir, color, notes, say, redraw_hw="hw" in sel, hit=slots.get("hw"))
    if redrawn:
        applied.append("hw")
        notes = _without_layout_section(notes, redrawn)
    say("결과 문서를 저장하는 중")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    pictures = {k: slots[k][2] for k in applied if slots.get(k)}      # 바꾼 그림(같은 원본에서 다시 반영할 때 확인한 것으로 본다)
    record(pdir, state_key or f"file:{Path(doc_path).name}", pictures, Path(doc_path).name)
    files = {"hwpx": out, "pdf": None, "change_table": None, "report": None}
    lines = [f"문서: {doc_path} -> {out}", "반영한 항목: " + (", ".join(_labels(applied, lays)) or "없음"),
             f"변경 {len(changes)}건"] + [f"  {c}" for c in changes]
    extra = []
    if pdf or change_table:
        from hwp_auto import hwp_convert
        say("한글로 PDF 를 만드는 중(1~2분 걸릴 수 있습니다)")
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
            notes.append(f"[확인 필요] PDF 를 만들지 못했습니다(한글 자동화 확인 필요): {type(e).__name__}: {e}")
    if change_table and draft:
        notes.append("양식 초안은 고치기 전 판이 없어 수정전후 대비표를 만들지 않았습니다")
    elif change_table and changes:
        from change_table import build_change_table
        from hwp_auto import printed_pages
        say("수정전후 대비표 초안을 만드는 중")
        ct = out.with_name(out.stem + "_대비표.hwpx")
        pages = printed_pages(files["pdf"], section_headings(doc, changes)) if files["pdf"] else None
        n = build_change_table(str(change_table), str(ct), changes, prj.company, prj.business, pages)
        files["change_table"] = ct
        extra.append(f"수정전후 대비표 초안: {ct} (절 {n}개)" + ("" if pages else ", 쪽 번호 없음"))
    lines += ["알림"] + [f"  {n}" for n in notes] + extra
    report = out.with_name(out.stem + "_변경내역.txt")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files["report"] = report
    return {"changes": [str(c) for c in changes], "notes": notes, "lines": lines, "files": files, "applied": applied}
