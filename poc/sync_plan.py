"""사업계획서 반영 계획: 반영할 수 있는 항목과 바꿀 그림을 미리 정한다.

원칙(사용자 결정, 2026-11-18 재확인): 반영은 이 도구가 다루는 설비 항목을 매번 최신 기준정보로 맞춘다. 지난 반영과
무엇이 달라졌는지 따로 찾지 않는다. 도구가 다루지 않는 원본 내용은 없애거나 대체하지 않는다. 그래서
- 반영할 수 있는 항목은 모두 미리 고른다. 사용자가 사업계획서 반영 창에서 뺄 수 있다.
- 표시(bpa:…)가 없는 그림을 처음 바꿀 때는 미리 고르지 않고, 창에 그 그림을 보여 주어 사용자가 확인하고 고르게 한다.
  같은 원본에서 확인한 그림(같은 그림 파일)은 다음부터 확인한 것으로 본다.
- 그림 자리(범례, 도면별 2.3, 2.1)는 한꺼번에 정한다(picture_slots). 고르지 않은 항목의 그림이 다른 항목의 자리로 잘못
  잡히지 않게 하기 위해서다.
- 문서가 작성 전 공고 양식(4.1 총사업비가 비어 있음)이면 "양식 초안"(draft) 항목을 맨 앞에 두고 미리 고른다(docs/form_draft.md).

sync_state.json (고객사 폴더): {"sources": {"<버전 키>": {"pictures": {항목: 확인한 그림 파일}, "at": "시각", "doc": "문서 이름"}}}
버전 키: 화면은 사업계획서 버전 id(p1 …), 명령줄은 "file:<문서 파일 이름>".
설계: docs/hw_diagram_legend_plan.md 7.3.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from equipment import Project, atomic_write
from form_config import heading, open_doc

STATE_FILE = "sync_state.json"
LABELS = {
    "draft": "양식 초안(2.2 공정 열, 1.6 기존 설비 행)",
    "tables": "2.2·4.1·4.3·4.4 표와 본문 문장",
    "t16": "1.6 SW·HW 보유현황 표",
    "legend": "범례 그림",
    "hw": "2.1 HW 구성도",
    "collect": "데이터 집계 포인트 그림(양식 초안)",
    "standard": "표준연계 그림(양식 초안)",
    "text": "검토한 문장(설비 값)",
}


def drawn(pdir: Path, lay: dict) -> bool:
    """그림으로 그릴 수 있는 도면인지: 도면 그림이 있고 놓인 설비가 있다."""
    return bool(lay.get("items")) and bool(lay.get("drawing")) and (Path(pdir) / lay["drawing"]).exists()


def item_keys(lays: list[tuple[dict, dict]], col: dict, doc=None) -> list[str]:
    """반영 항목 키(표시 순서): 표, 1.6 표, 범례, 도면별 2.3, 수집 구성이 있으면 2.1.
    doc 이 작성 전 공고 양식(draft.is_blank_form)이면 맨 앞에 양식 초안(draft)을 두고, 수집 구성이 있으면 맨 뒤에
    데이터 집계 포인트 그림(collect, 양식 초안에서만 그린다, docs/collect_point_plan.md)을, OPC-UA 표준연계 그룹이 있으면
    그 뒤에 표준연계 그림(standard, 양식 초안에서만 그린다, docs/collection.md 6.1)을 둔다."""
    from draft import DRAFT_KEY, is_blank_form
    from standard_diagram import standard_groups
    blank = doc is not None and is_blank_form(doc)
    head = [DRAFT_KEY] if blank else []
    groups = bool(col.get("groups"))
    return (head + ["tables", "t16", "legend", *[f"layout:{m['id']}" for m, _ in lays]] + (["hw"] if groups else [])
            + (["collect"] if blank and groups else []) + (["standard"] if blank and standard_groups(col) else []))


def picture_slots(doc, prj: Project, pdir: Path, lays: list[tuple[dict, dict]], col: dict) -> dict[str, tuple | None]:
    """바꿀 그림의 자리를 한꺼번에 정한다: {"legend": (pic, ref, href, 찾은 방법), "layout:<id>": (pic, ref, href, 표시, 찾은 방법),
    "hw": …}. 자리가 없으면 None. 앞에서 정한 그림은 뒤 항목의 자리로 다시 잡지 않는다."""
    from collection import headings
    from diagrams import HW_TAG
    from layout import LAYOUT_TAG
    from legend import find_legend_picture

    out: dict[str, tuple | None] = {}
    found = find_legend_picture(doc)
    out["legend"] = found
    used = {found[2]} if found else set()
    for k, (meta, lay) in enumerate([(m, ly) for m, ly in lays if drawn(pdir, ly)]):
        hit = doc.slot_picture(LAYOUT_TAG, heading(doc, "layout"), k, exclude=used)
        out[f"layout:{meta['id']}"] = hit
        if hit:
            used.add(hit[2])
    if col.get("groups"):
        out["hw"] = doc.slot_picture(HW_TAG, headings(col, doc)["hw"], 0, exclude=used)
        if out["hw"]:
            used.add(out["hw"][2])
        from diagrams import COLLECT_TAG
        from draft import is_blank_form
        if is_blank_form(doc):
            out["collect"] = doc.slot_picture(COLLECT_TAG, headings(col, doc)["collect"], 0, exclude=used)
            if out["collect"]:
                used.add(out["collect"][2])
            from diagrams import STANDARD_TAG
            from standard_diagram import standard_groups
            if standard_groups(col):
                out["standard"] = doc.slot_picture(STANDARD_TAG, headings(col, doc)["standard"], 0, exclude=used)
    return out


def load_state(pdir: Path) -> dict:
    p = Path(pdir) / STATE_FILE
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:
        return {}


def record(pdir: Path, key: str, pictures: dict[str, str], doc_name: str) -> None:
    """바꾼 그림을 남긴다(같은 원본으로 다시 반영할 때 확인한 그림으로 본다). 이전 판의 last·applied 기록은 버린다."""
    state = load_state(pdir)
    srcs = state.get("sources") or {}
    src = srcs.setdefault(key, {})
    src["pictures"] = {**(src.get("pictures") or {}), **pictures}
    src.update(at=f"{datetime.now():%Y-%m-%d %H:%M:%S}", doc=doc_name)
    for v in srcs.values():
        v.pop("applied", None)
    atomic_write(Path(pdir) / STATE_FILE, json.dumps({"sources": srcs}, ensure_ascii=False, indent=2))


def plan(pdir: Path, doc_path: str | Path, key: str) -> dict:
    """사업계획서 반영 창에 보여 줄 항목 목록.

    {"items": [{"key", "label", "available", "reason", "check", "picture": {"href", "how", "tagged", "confirmed"} 또는 None}],
     "findings": 반영 전 점검 결과, "findings_note": 점검하지 않은 이유(precheck)}
    check(미리 고름) = 쓸 수 있고, 그림이면 표시가 있거나 이 원본에서 확인한 그림.
    """
    from collection import load_collection
    from workspace import layouts

    pdir = Path(pdir)
    prj = Project.load(pdir / "project.json")
    lays = layouts(pdir)
    col = load_collection(pdir)
    src = (load_state(pdir).get("sources") or {}).get(key) or {}
    doc = open_doc(doc_path, pdir)
    slots = picture_slots(doc, prj, pdir, lays, col)
    names = {f"layout:{m['id']}": m["name"] for m, _ in lays}
    keys = item_keys(lays, col, doc)
    items = []
    for k in [*keys, *([] if "hw" in keys else ["hw"])]:
        label = LABELS.get(k) or f"2.3 설치 위치도: {names[k]}"
        it = {"key": k, "label": label, "available": True, "reason": "", "picture": None}
        if k == "hw" and k not in keys:
            it.update(available=False, reason="데이터 수집 구성이 없습니다")
        elif k == "tables" and unreadable_22(doc):
            it.update(available=False, reason=unreadable_22(doc))
        elif k == "t16" and unreadable_16(doc):
            it.update(available=False, reason=unreadable_16(doc))
        elif k.startswith("layout:") and k not in slots:
            it.update(available=False, reason="도면 그림이나 놓인 설비가 없습니다")
        elif k in ("legend", "hw", "collect", "standard") or k.startswith("layout:"):
            hit = slots.get(k)
            if hit is None:
                it.update(available=False, reason="문서에서 바꿀 그림 자리를 찾지 못했습니다")
            else:
                how = hit[-1]
                it["picture"] = {"href": hit[2], "how": how, "tagged": how == "표시",
                                 "confirmed": (src.get("pictures") or {}).get(k) == hit[2]}
        pic = it["picture"]
        it["check"] = it["available"] and (pic is None or pic["tagged"] or pic["confirmed"])
        items.append(it)
    return {"items": items, **precheck(doc, prj, pdir), "form": form_line(doc, pdir)}


def form_line(doc, pdir) -> dict | None:
    """반영 창·찾기 창 위쪽의 양식 한 줄(form_probe.summary). 판별하지 못해도 창은 연다."""
    from form_probe import probe, summary
    try:
        return summary(probe(doc, pdir))
    except Exception:          # 판별은 안내일 뿐이다
        return None


def unreadable_22(doc) -> str:
    """표 반영을 지원하지 않는 양식이면 그 이유(반영 창에 보인다), 지원하거나 표가 없으면 "". 2.2 를 읽지 못하면 막는다
    (한 칸 + 괄호 표기 양식은 5단계부터 반영한다). docs/form_generalization.md 결정 4"""
    from table_layout import unsupported
    why = unsupported(doc)
    return f"반영할 수 없습니다: {why}" if why else ""


def unreadable_16(doc) -> str:
    """1.6 표를 반영할 수 없으면 그 이유(반영 창에 보인다). 표 반영을 지원하지 않는 양식(2.2 를 읽지 못함)이거나 1.6 머리글이 다르다."""
    from sync import _t16_blocked
    why = _t16_blocked(doc)
    return f"이 양식의 1.6 표는 반영할 수 없습니다({why})" if why else ""


def precheck(doc, prj: Project, pdir: Path) -> dict:
    """반영 전 점검(명령줄 check 와 같은 점검): {"findings": [문장], "findings_note": 안내}.
    작성 전 공고 양식은 설비 행이 아직 없어 모두 '문서에 없음'으로 나오므로 점검하지 않는다."""
    from checker import doc_findings
    from draft import is_blank_form
    if is_blank_form(doc):
        return {"findings": [], "findings_note": "작성 전 양식이므로 점검하지 않습니다. 반영하면 양식 초안으로 채웁니다."}
    try:
        return {"findings": doc_findings(doc, prj, pdir), "findings_note": ""}
    except Exception as e:      # 점검을 못 해도 반영 창은 연다
        return {"findings": [], "findings_note": f"점검하지 못했습니다: {type(e).__name__}: {e}"}
