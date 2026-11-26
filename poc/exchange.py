"""다른 모듈(양재혁 님 텍스트·AI 생성기)과 주고받는 파일(milestones M5, roadmap 5.7 방안 B).

2026-11-23 결정: 주고받을 파일 형식은 설비 쪽이 초안을 내고 함께 고친다. 형식 설명은 docs/exchange.md 가 기준이다.

- 설비 목록(설비 쪽 -> 텍스트·AI 쪽): export_equipment. 문장의 설비명·수량·수집 데이터가 처음부터 기준정보와 같아지게 한다.
- 공정 목록(텍스트·AI 쪽 -> 설비 쪽): import_processes. 공정은 양재혁 님이 정하고 설비 쪽은 참조한다(분담).
  이름이 바뀐 공정(renamed)은 설비 수량과 수집 그룹의 공정을 함께 옮긴다. 설비 수량에 쓰이는 공정은 뺄 수 없다(update_company).
- 공정 교차 점검(process_findings): 기준정보 공정과 문서 2.2 설치 수량 열, 수집 표 공정 칸이 같은지 본다(roadmap 5.7 표의 "전체" 행).
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from equipment import Project
from hwpx_doc import norm

EQUIPMENT_FORMAT = "bpa-equipment/1"
PROCESSES_FORMAT = "bpa-processes/1"


class ExchangeError(ValueError):
    """화면·명령줄에 그대로 보여 줄 수 있는 입력 오류."""


def export_equipment(project_dir: str | Path) -> dict:
    """설비 목록 파일 내용(docs/exchange.md 2장). 기준정보·수집 구성을 읽기만 한다."""
    from collection import display_name, load_collection
    from legend import legend_items
    pdir = Path(project_dir)
    prj = Project.load(pdir / "project.json")
    col = load_collection(pdir)
    number = {e.id: i for i, e in enumerate(legend_items(prj), start=1)}
    items = []
    for e in prj.equipment:
        items.append({
            "id": e.id, "name": e.name, "number": number.get(e.id), "cost_type": e.cost_type,
            "group": e.group, "subgroup": e.subgroup, "model": e.model, "maker": e.maker, "spec": e.spec,
            "kind": "new" if e.new_total and not e.existing_total else "existing" if not e.new_total else "both",
            "qty_new": dict(e.qty_new), "qty_existing": dict(e.qty_existing),
            "new_total": e.new_total, "existing_total": e.existing_total,
            "unit_price": e.unit_price, "amount": e.amount,
        })
    groups = [{"id": g["id"], "process": g["process"], "collector": display_name(prj, g["collector"]),
               "targets": [display_name(prj, t) for t in g["targets"]], "kind": g["kind"], "link": g["link"],
               "standard": g["standard"], "manual": g["manual"], "data": list(g["data"]),
               "data_type": g["data_type"], "cycle": g["cycle"]} for g in col["groups"]]
    return {"format": EQUIPMENT_FORMAT, "generated_at": datetime.now().isoformat(timespec="seconds"),
            "company": prj.company, "business": prj.business, "processes": list(prj.processes),
            "equipment": items, "collection": {"upper": list(col["upper"]), "groups": groups},
            "totals": {"hw": prj.hw_total, "nw": prj.nw_total}}


def write_equipment(project_dir: str | Path, out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(export_equipment(project_dir), ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def import_processes(project_dir: str | Path, data: dict) -> dict:
    """공정 목록 파일(docs/exchange.md 3장)을 기준정보에 넣는다. {"processes": 새 목록, "renamed": 옮긴 이름, "removed": 뺀 공정}.

    renamed({이전: 새}) 의 이전 이름이 쓰인 설비 수량·수집 그룹의 공정을 새 이름으로 옮긴 뒤 목록을 바꾼다.
    설비 수량에 쓰이는 공정을 빼려 하면 WorkspaceError(바꾸지 않는다). 형식이 틀리면 ExchangeError."""
    from collection import load_collection, save_collection
    from master_edit import save_master
    from workspace import update_company
    if not isinstance(data, dict) or data.get("format") != PROCESSES_FORMAT:
        raise ExchangeError(f"공정 목록 파일의 format 이 '{PROCESSES_FORMAT}'이 아닙니다")
    procs = data.get("processes")
    if not isinstance(procs, list) or not all(isinstance(p, str) and p.strip() for p in procs):
        raise ExchangeError("공정 목록 파일의 processes 는 공정 이름(글자) 목록이어야 합니다")
    procs = [p.strip() for p in procs]
    renamed = {str(a).strip(): str(b).strip() for a, b in (data.get("renamed") or {}).items() if str(a).strip() != str(b).strip()}
    if any(b not in procs for b in renamed.values()):
        raise ExchangeError("renamed 의 새 이름은 processes 에 있어야 합니다")
    pdir = Path(project_dir)
    prj = Project.load(pdir / "project.json")
    if renamed:
        if prj.locations is None:                 # 설치 위치를 정하지 않은 고객사만 수량 키가 공정이다(2026-11-25 설치 위치와 분리)
            for e in prj.equipment:
                for q in (e.qty_new, e.qty_existing):
                    for old, new in renamed.items():
                        if old in q:
                            q[new] = q.get(new, 0) + q.pop(old)
        prj.processes = [renamed.get(p, p) for p in prj.processes]
        save_master(pdir, prj, "공정 이름 바꿈(공정 목록 받기)")
        col = load_collection(pdir)
        if col["groups"]:
            for g in col["groups"]:
                g["process"] = renamed.get(g["process"], g["process"])
            save_collection(pdir, col)
    before = list(prj.processes)
    update_company(pdir, {"processes": procs})
    return {"processes": procs, "renamed": renamed, "removed": [p for p in before if p not in procs]}


def read_processes(project_dir: str | Path, path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ExchangeError(f"공정 목록 파일을 읽지 못했습니다({path}): {e}") from None
    return import_processes(project_dir, data)


def process_findings(doc, prj: Project) -> list[str]:
    """기준정보 공정과 문서의 공정이 같은지(띄어쓰기 무시). 2.2 설치 수량 열에만 있는 공정, 수집 표 공정 칸에만 있는 공정을 알린다.
    기준정보 공정이 2.2 에 없는 것은 check_22 가 알리므로 여기서는 문서 쪽에만 있는 것을 본다.
    2.2 는 구조를 읽은 표(table_layout.read_22)만 본다. 수집 표는 공정 값이 기준정보 공정과 하나 이상 맞을 때만 본다
    (하나도 맞지 않으면 2.2 열은 장소, 수집 표는 공정 단계처럼 이름 체계가 다른 양식으로 본다)."""
    from collection import _filled_grid, headings, load_collection
    from form_config import find_table, form_of
    from table_layout import read_22
    known = {norm(p) for p in prj.processes}
    out = []
    t22 = find_table(doc, "t22")
    lay = read_22(t22) if t22 is not None else None
    if lay is not None and lay.ok:                    # 2.2 구조를 읽은 표만(두 칸·한 칸 방식). 못 읽는 양식은 표 점검이 따로 알린다
        cols22 = {norm(p) for p in prj.columns}       # 2.2 열은 설치 위치(정하지 않았으면 공정, 2026-11-25)
        extra = [k for k in lay.process_cols if k and k != norm("합계") and k not in cols22]
        if extra:
            out.append(("[공정] 2.2 설치 수량 열에 기준정보에 없는 공정이 있습니다: " if prj.locations is None else
                        "[설치 위치] 2.2 설치 수량 열에 기준정보에 없는 설치 위치가 있습니다: ") + ", ".join(extra))
    col = load_collection(prj.base_dir) if prj.base_dir else {"groups": []}
    pc = form_of(doc)["plan_columns"]
    t = doc.table_after(headings(col, doc)["plan_table"]) if pc.get("process") else None
    if t is not None:
        grid = _filled_grid(t)
        head = next((i for i, row in enumerate(grid) if norm(pc["process"]) in {norm(c) for c in row}), None)
        if head is not None:
            k = next(i for i, c in enumerate(grid[head]) if norm(c) == norm(pc["process"]))
            seen, matched = [], False
            for row in grid[head + 1:]:
                v = " ".join(row[k].split())
                if not v.strip("-· ") or norm(v) == norm(pc["process"]):
                    continue
                if norm(v) in known:
                    matched = True
                elif v not in seen:
                    seen.append(v)
            # 하나도 맞지 않으면 다른 이름 체계로 본다(경기도형·충남: 2.2 열은 장소, 수집 표는 공정 단계). 일부만 맞을 때 알린다
            if seen and matched:
                out.append("[공정] 수집 표의 공정 칸에 기준정보에 없는 공정이 있습니다: " + ", ".join(seen))
    return out
