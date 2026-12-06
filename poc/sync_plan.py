"""사업계획서 반영 계획: 반영할 수 있는 항목과 바꿀 그림을 미리 정한다.

원칙(사용자 결정, 2026-11-18 재확인): 반영은 이 도구가 다루는 설비 항목을 매번 최신 기준정보로 맞춘다. 지난 반영과
무엇이 달라졌는지 따로 찾지 않는다. 도구가 다루지 않는 원본 내용은 없애거나 대체하지 않는다. 그래서
- 반영할 수 있는 항목은 모두 미리 고른다. 사용자가 사업계획서 반영 창에서 뺄 수 있다.
- 표시(bpa:…)가 없는 그림을 처음 바꿀 때는 미리 고르지 않고, 창에 그 그림을 보여 주어 사용자가 확인하고 고르게 한다.
  같은 원본에서 확인한 그림(같은 그림 파일)은 다음부터 확인한 것으로 본다.
- 그림 자리(범례, 도면별 2.3, 2.1)는 한꺼번에 정한다(picture_slots). 고르지 않은 항목의 그림이 다른 항목의 자리로 잘못
  잡히지 않게 하기 위해서다.
- 문서가 작성 전 공고 양식(4.1 총사업비가 비어 있음)이면 "양식 초안"(draft) 항목을 맨 앞에 두고 미리 고른다(docs/form_draft.md).

sync_state.json (고객사 폴더): {"sources": {"<버전 키>": {"pictures": {항목: 확인한 그림 파일}, "at": "시각", "doc": "문서 이름"}},
                                "written": {"<반영 표시>": {"at", "source", "doc", "rows", "names", "processes"}}}
버전 키: 화면은 사업계획서 버전 id(p1 …), 명령줄은 "file:<문서 파일 이름>".
written: 표를 반영할 때 결과 문서에서 읽은 설비 값(기준 값). 사업계획서 값 가져오기가 세 값 비교에 쓴다(docs/doc_import.md 6.1).
설계: docs/hw_diagram_legend_plan.md 7.3.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from equipment import Project, atomic_write
from form_config import absent, find_table, heading, open_doc

STATE_FILE = "sync_state.json"
# 반영 창의 항목 이름. 장 번호는 붙이지 않는다(2026-11-30 사용자 요청: 사업계획서 양식마다 구성·순서가 다르다). 그림 항목은 "… 그림"으로 맞춘다
LABELS = {
    "draft": "양식 초안(장비 세부내역 공정 열, 보유현황 기존 설비 행)",
    "tables": "장비 세부내역·사업비 표와 본문 문장",
    "t16": "SW·HW 보유현황 표",
    "legend": "범례 그림",
    "hw": "HW 구성도 그림",
    "collect": "데이터 집계 포인트 그림",
    "standard": "표준연계 그림",
    "text": "검토한 문장(설비 값)",
}


def drawn(pdir: Path, lay: dict) -> bool:
    """그림으로 그릴 수 있는 도면인지: 도면 그림이 있고 놓인 설비가 있다."""
    return bool(lay.get("items")) and bool(lay.get("drawing")) and (Path(pdir) / lay["drawing"]).exists()


def item_keys(lays: list[tuple[dict, dict]], col: dict, doc=None, pdir=None) -> list[str]:
    """반영 항목 키(표시 순서): 표, 1.6 표, 범례, 도면별 2.3, 수집 구성이 있으면 2.1 과 데이터 집계 포인트 그림(collect),
    OPC-UA 표준연계 그룹이 있으면 표준연계 그림(standard, docs/collection.md 6.1).
    doc 이 작성 전 공고 양식(draft.is_blank_form)이면 맨 앞에 양식 초안(draft)을 둔다.
    데이터 집계 포인트·표준연계 그림은 2026-11-25 사용자 요청으로 작성된 사업계획서에도 반영한다(전에는 양식 초안에서만 그렸다.
    사용자가 데이터 집계 포인트 탭과 수집 구성에서 작업한 것이 반영되지 않았다, docs/collect_point_plan.md).
    수집 그룹이 없어도 도면에 집계 원을 만들었으면(pdir, collect_diagram.has_zones) 데이터 집계 포인트를 넣는다(2026-11-26)."""
    from collect_diagram import has_zones
    from draft import DRAFT_KEY, is_blank_form
    from standard_diagram import has_standard
    blank = doc is not None and is_blank_form(doc)
    head = [DRAFT_KEY] if blank else []
    groups = bool(col.get("groups"))
    collect = groups or (pdir is not None and has_zones(pdir))
    return (head + ["tables", "t16", "legend", *[f"layout:{m['id']}" for m, _ in lays]] + (["hw"] if groups else [])
            + (["collect"] if collect else []) + (["standard"] if has_standard(col) else []))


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
    from collect_diagram import has_zones
    if col.get("groups") or has_zones(pdir):
        if col.get("groups"):
            out["hw"] = doc.slot_picture(HW_TAG, headings(col, doc)["hw"], 0, exclude=used)
            if out["hw"]:
                used.add(out["hw"][2])
        from diagrams import COLLECT_TAG, STANDARD_TAG
        from standard_diagram import has_standard
        out["collect"] = doc.slot_picture(COLLECT_TAG, headings(col, doc)["collect"], 0, exclude=used)
        if out["collect"]:
            used.add(out["collect"][2])
        if has_standard(col):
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
    state["sources"] = srcs
    state.pop("last", None)
    atomic_write(Path(pdir) / STATE_FILE, json.dumps(state, ensure_ascii=False, indent=2))


def record_written(pdir: Path, mark: str, key: str, doc_name: str, values: dict) -> None:
    """반영 표시 mark 의 기준 값(doc_import.snapshot)을 남긴다. 고객사마다 최근 KEEP_WRITTEN 개만 둔다."""
    from doc_import import KEEP_WRITTEN
    state = load_state(pdir)
    written = state.get("written") or {}
    written[mark] = {"at": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "source": key, "doc": doc_name, **values}
    state["written"] = {k: written[k] for k in sorted(written)[-KEEP_WRITTEN:]}
    atomic_write(Path(pdir) / STATE_FILE, json.dumps(state, ensure_ascii=False, indent=2))


def plan(pdir: Path, doc_path: str | Path, key: str, check: bool = True) -> dict:
    """사업계획서 반영 창에 보여 줄 항목 목록.

    {"items": [{"key", "label", "available", "reason", "check", "picture": {"href", "how", "tagged", "confirmed"} 또는 None}],
     "findings": 반영 전 점검 결과, "findings_note": 점검하지 않은 이유(precheck)}
    check=False 이면 반영 전 점검을 빼고 돌려준다(findings 키 없음). 점검은 그림 글자 읽기와 견적서 읽기로 몇 초에서 십수 초가
    걸려, 화면은 항목을 먼저 보이고 점검은 따로 묻는다(plan_check, 2026-11-26 반영 창 첫 열기 지연).
    check(미리 고름) = 쓸 수 있고, 그림이면 표시가 있거나 이 원본에서 확인한 그림.
    고객사에 양식 설정(form.json)이 없으면 문서에 더 맞는 설정을 정해 적는다(form_probe.auto_base, 양식 한 줄에 알린다).
    작성 전 공고 양식이면 반영할 때처럼 그림 자리를 먼저 정한다(draft.prepare_form, 열어 둔 문서만): 양식의 예시 그림은
    처음 바꾸는 그림 확인 없이 미리 고르고, 범례 자리가 없으면 설치 위치도 뒤에 만든다(2026-11-25 사용자 요청).
    """
    from collection import load_collection
    from draft import is_blank_form, prepare_form
    from form_probe import auto_base
    from workspace import layouts

    pdir = Path(pdir)
    prj = Project.load(pdir / "project.json")
    lays = layouts(pdir)
    col = load_collection(pdir)
    src = (load_state(pdir).get("sources") or {}).get(key) or {}
    doc = open_doc(doc_path, pdir)
    probed, chosen = None, ""
    try:
        probed, chosen = auto_base(doc, pdir)
    except Exception:               # noqa: BLE001  (판별은 안내일 뿐이다. 못 해도 반영 창은 연다)
        pass
    if chosen:
        doc, probed = open_doc(doc_path, pdir), None        # 새 설정으로 다시 연다
    fixed = []
    try:                            # 고른 설정으로도 찾지 못하는 필수 항목의 제목을 문서에서 찾아 form.json 에 적는다(새 공고 양식)
        from form_setup import complete
        fixed = complete(doc, pdir)
    except Exception:               # noqa: BLE001  (찾지 못해도 반영 창은 연다)
        pass
    if fixed:
        doc, probed = open_doc(doc_path, pdir), None
    if is_blank_form(doc):
        prepare_form(doc)
    slots = picture_slots(doc, prj, pdir, lays, col)
    gone = absent(doc)
    names = {f"layout:{m['id']}": m["name"] for m, _ in lays}
    keys = item_keys(lays, col, doc, pdir)
    items = []
    for k in [*keys, *([] if "hw" in keys else ["hw"])]:
        label = LABELS.get(k) or f"설치 위치도 그림: {names[k]}"
        it = {"key": k, "label": label, "available": True, "reason": "", "picture": None}
        if ("layout" if k == "legend" or k.startswith("layout:") else k) in gone:      # 양식 설정의 absent(2027 자율형공장의 1.6·HW 구성도)
            it.update(available=False, reason="이 양식에는 없는 항목입니다")
        elif k == "hw" and k not in keys:
            it.update(available=False, reason="데이터 수집 구성이 없습니다")
        elif k == "tables" and unreadable_22(doc, prj):
            it.update(available=False, reason=unreadable_22(doc, prj))
        elif k == "tables" and not any(find_table(doc, t) is not None for t in ("t22", "t43", "t44", "t41")):
            it.update(available=False, reason="문서에서 설비 표(2.2, 4.1, 4.3, 4.4)를 찾지 못했습니다(양식 설정의 절 제목을 확인하십시오)")
        elif k == "t16" and unreadable_16(doc):
            it.update(available=False, reason=unreadable_16(doc))
        elif k == "t16" and find_table(doc, "t16") is None:      # 1.6 표가 없는 양식(2027 자율형공장): 고를 수 없게 하고 이유를 보인다
            it.update(available=False, reason=f"이 문서에는 '{heading(doc, 't16')}' 표가 없습니다")
        elif k.startswith("layout:") and k not in slots:
            it.update(available=False, reason="도면 그림이나 놓인 설비가 없습니다")
        elif k == "collect" and not any(drawn(pdir, ly) for _, ly in lays):
            it.update(available=False, reason="설비를 놓은 도면이 없습니다")
        elif k in ("legend", "hw", "collect", "standard") or k.startswith("layout:"):
            hit = slots.get(k)
            if hit is None:
                it.update(available=False, reason=slot_reason(doc, k, col))
            else:
                how = hit[-1]
                it["picture"] = {"href": hit[2], "how": how, "tagged": how == "표시",
                                 "confirmed": (src.get("pictures") or {}).get(k) == hit[2]}
        pic = it["picture"]
        it["check"] = it["available"] and (pic is None or pic["tagged"] or pic["confirmed"])
        items.append(it)
    from sync import funding_view
    # funding: 3단계 4.1 재원 칸(지금 H/W·N/W 금액, 문서 4.1 표의 이전 값, 저장한 금액. 2026-11-30 사용자 요청)
    return {"items": items, **(precheck(doc, prj, pdir) if check else {}), "form": form_line(doc, pdir, probed, chosen, fixed),
            **import_count(doc, prj, pdir), "funding": funding_view(doc, prj)}


def plan_check(pdir: Path, doc_path: str | Path) -> dict:
    """반영 창의 반영 전 점검만(precheck): {"findings", "findings_note"}. 화면이 항목 목록(plan(check=False))을 보인 뒤 따로 묻는다.
    양식 설정은 plan 이 먼저 정해 두므로 여기서는 정하지 않는다."""
    pdir = Path(pdir)
    return precheck(open_doc(doc_path, pdir), Project.load(pdir / "project.json"), pdir)


def slot_reason(doc, key: str, col: dict) -> str:
    """그림 자리를 찾지 못한 이유(반영 창에 보인다): 절 제목이 문서에 없는지, 제목은 있는데 절에 그림이 없는지를 가른다.
    전에는 둘 다 "문서에서 바꿀 그림 자리를 찾지 못했습니다"여서 무엇을 고쳐야 하는지 알 수 없었다(2026-11-25 새 양식 시험)."""
    from collection import headings
    from hwpx_doc import para_text
    h = headings(col, doc)[key] if key in ("hw", "collect", "standard") else heading(doc, "layout")
    _, p = doc.find_paragraph(h)
    if p is None:
        return f"문서에서 '{h}' 제목을 찾지 못했습니다(양식 설정의 절 제목을 확인하십시오)"
    title = " ".join(para_text(p).split())[:30]
    if key == "legend":
        return f"'{title}' 절에서 범례 그림 자리를 찾지 못했습니다"
    if key == "standard":
        return f"'{title}' 절에 구성도 그림 자리가 없습니다"
    return f"'{title}' 절에 바꿀 그림이 없습니다"


def import_count(doc, prj: Project, pdir: Path) -> dict:
    """사업계획서 값 가져오기 후보 수(반영 창 알림, docs/doc_import.md 7.1). {"import_count": 문서에서 고친 값 수,
    "import_diff": 후보 수, "import_base": 비교 기준이 있는가}. 읽지 못해도 반영 창은 연다."""
    from doc_import import candidates
    try:
        c = candidates(doc, prj, pdir)
    except Exception:                # noqa: BLE001  (가져오기 후보를 못 만들어도 반영은 할 수 있어야 한다)
        return {"import_count": 0, "import_diff": 0, "import_base": False}
    return {"import_count": c["count"], "import_diff": len(c["items"]), "import_base": c["base"] is not None}


def form_line(doc, pdir, probed: dict | None = None, chosen: str = "", fixed: list[str] | None = None) -> dict | None:
    """반영 창·찾기 창 위쪽의 양식 한 줄(form_probe.summary). 판별하지 못해도 창은 연다.
    probed: 이미 한 판별 결과(다시 하지 않는다). chosen: 방금 form.json 에 정한 설정 이름(한 줄 아래에 알린다).
    fixed: 방금 문서에서 찾아 form.json 에 적은 제목(form_setup.complete 의 문장들)."""
    from form_probe import probe, summary
    try:
        line = summary(probed or probe(doc, pdir))
    except Exception:          # 판별은 안내일 뿐이다
        return None
    if fixed:
        line["advice"] = ("이 문서에서 제목을 찾아 양식 설정에 적었습니다(" + "; ".join(fixed) + ")."
                          + (" " + line["advice"] if line["advice"] else ""))
    if chosen:
        line["advice"] = f"문서에 맞춰 양식 설정을 '{chosen}'(으)로 정했습니다." + (" " + line["advice"] if line["advice"] else "")
    return line


def unreadable_22(doc, prj: Project | None = None) -> str:
    """표 반영을 지원하지 않는 양식이면 그 이유(반영 창에 보인다), 지원하거나 표가 없으면 "". 2.2 를 읽지 못하면 막는다
    (한 칸 + 괄호 표기 양식은 5단계부터 반영한다). docs/form_generalization.md 결정 4
    prj 를 주면 2.2 설치 수량 열이 기준정보 열과 다를 때도 막는다(table_layout.column_gap, 2026-12-02 전사 점검: 반영하면 문서에만 있는
    열의 수량이 알림 없이 지워졌다. 반영(sync.sync_all)도 같은 검사로 표를 쓰지 않는다).

    작성 전 공고 양식(양식 초안)은 막지 않는다. 초안은 2.2 를 읽지 못해도 다른 표(4.3·4.4·4.1)를 채우고, 쓰지 못한 표는 표마다
    알린다(sync._sync_tables). 전에는 반영 창이 예시 행의 합계가 맞지 않는 양식(2027 구축지원사업 계열 11종)의 표 항목을 막아,
    화면으로 반영하면 표가 하나도 채워지지 않았다(명령줄 반영은 막지 않아 서로 달랐다, 2026-11-25)."""
    from draft import is_blank_form
    from table_layout import column_gap, unsupported
    if is_blank_form(doc):
        return ""
    why = unsupported(doc)
    if not why and prj is not None:
        why = column_gap(doc, prj.columns, "공정" if prj.locations is None else "설치 위치")
    return f"반영할 수 없습니다: {why}" if why else ""


def unreadable_16(doc) -> str:
    """1.6 표를 반영할 수 없으면 그 이유(반영 창에 보인다). 표 반영을 지원하지 않는 양식(2.2 를 읽지 못함)이거나 1.6 머리글이 다르다.
    작성 전 공고 양식은 1.6 표의 머리글만 본다(unreadable_22 와 같은 이유)."""
    from draft import is_blank_form
    from sync import _t16_blocked
    why = _t16_blocked(doc, draft=is_blank_form(doc))
    return f"이 양식의 1.6 표는 반영할 수 없습니다({why})" if why else ""


def precheck(doc, prj: Project, pdir: Path) -> dict:
    """반영 전 점검(명령줄 check 와 같은 점검): {"findings": [문장], "findings_note": 안내}.
    작성 전 공고 양식은 설비 행이 아직 없어 모두 '문서에 없음'으로 나오므로 문서와는 대조하지 않는다. 기준정보만으로 알 수 있는 것
    (checker.master_findings: 단가 0원, 설치 위치를 정하지 않은 수량, 4.3 규격에 쓸 값이 빈 설비)은 알린다(2026-12-04 풀잎라인 테스트1·
    초안생성 테스트 반영 점검: 양식 초안은 점검을 통째로 건너뛰어 반영 전에 알 수 없었다). 알릴 것이 없으면 전처럼 안내만 보인다."""
    from checker import doc_findings, master_findings
    from draft import is_blank_form
    if is_blank_form(doc):
        found = master_findings(prj)
        return {"findings": found,
                "findings_note": "" if found else "작성 전 양식이므로 점검하지 않습니다. 반영하면 양식 초안으로 채웁니다."}
    try:
        return {"findings": doc_findings(doc, prj, pdir), "findings_note": ""}
    except Exception as e:      # 점검을 못 해도 반영 창은 연다
        return {"findings": [], "findings_note": f"점검하지 못했습니다: {type(e).__name__}: {e}"}
