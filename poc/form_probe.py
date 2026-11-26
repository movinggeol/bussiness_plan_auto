"""양식 판별(양식 일반화 4단계, docs/form_generalization.md 4.6).

새 고객사의 사업계획서가 어떤 사업별 설정(poc/forms/*.json)에 맞는지 사람이 알기 어렵다. 기본값과 사업별 설정을 하나씩 문서에 붙여
설비 표(1.6, 2.2, 4.1, 4.3, 4.4)를 찾고 읽어 본 뒤, 가장 잘 맞는 설정을 고른다. 결과는 명령(bpa.py form)과 화면(반영 창, 찾기 창)에 보인다.

점수(설정마다): 표를 찾으면 +1, 읽을 수 있으면 +1(2.2 는 구조 판정과 자기 검증, 1.6·4.3·4.4 는 대조에 쓰는 머리글),
4.3·4.4 금액 단위가 표의 합계 칸 글자("62,280천원", "12,050,000원")와 맞으면 +1 다르면 -1, 수집 표의 열 이름이 머리글에 있으면 열마다 +1
없으면 -1. 같은 점수면 고객사의 지금 설정, 그다음 기본값을 고른다. 판정은 결정적이며 Claude 를 부르지 않는다.
"""
from __future__ import annotations

import re
from pathlib import Path

from form_config import attach, find_table, form_of, own_settings, preset_form, preset_names
from hwpx_doc import HP, HwpxDoc, norm, para_text

TABLES = [("t16", "1.6 SW·HW 보유현황"), ("t22", "2.2 도입예정 장비 세부내역"), ("t41", "4.1 총괄"), ("t43", "4.3 H/W 구입비"),
          ("t44", "4.4 N/W 구축비")]
UNIT_RE = re.compile(r"(백만원|천원|만원|원)\s*$")
# 찾지 못한 표의 제목 후보를 찾을 낱말(모두 들어 있어야 한다)
HINTS = {"t16": ("보유현황",), "t22": ("도입", "장비"), "t41": ("사업비",), "t43": ("H/W", "구입비"), "t44": ("N/W", "구축비")}


def _heading_text(doc, key: str) -> str:
    """표를 찾는 데 쓴 제목 문단의 글자(설정의 제목이 목록이면 처음 찾은 것)."""
    v = form_of(doc)["headings"][key]
    for h in (v if isinstance(v, list) else [v]):
        _, p = doc.find_paragraph(h)
        if p is not None:
            return " ".join(para_text(p).split())
    return ""


def guess_unit(t) -> str:
    """표의 금액 단위를 합계 칸 글자로 추정한다("62,280천원" -> 천원). 모르면 ""."""
    for c in t.cells():
        if norm(c.text).startswith("합계"):
            row = [x for x in t.cells() if x.row == c.row and x is not c]
            for x in sorted(row, key=lambda x: -x.col):
                m = UNIT_RE.search(x.text.strip())
                if m and re.search(r"\d", x.text):
                    return m.group(1)
    return ""


def _probe_table(doc, key: str, form: dict, blank: bool = False) -> dict:
    """blank: 작성 전 공고 양식이면 2.2 예시 행의 합계를 따지지 않는다(table_layout.read_22 의 verify)."""
    from table_layout import PAIR, read_16, read_22, read_cost
    t = find_table(doc, key)
    out = {"key": key, "found": t is not None, "heading": _heading_text(doc, key) if t is not None else "",
           "ok": False, "writable": False, "detail": ""}
    if t is None:
        out["detail"] = "표를 찾지 못했습니다"
        return out
    if key == "t22":
        lay = read_22(t, verify=not blank)
        out["ok"] = lay.ok
        out["writable"] = lay.ok             # 5단계부터 한 칸 + 괄호 표기도 반영한다(table_layout.unsupported 와 같은 기준)
        style = "신규·기존 두 칸" if lay.qty_style == PAIR else "한 칸 + 괄호"
        out["detail"] = (f"{style} 표기, 공정 {len([k for k in lay.process_cols if k != norm('합계')])}개"
                         if lay.ok else f"읽지 못함: {lay.reason}")
        out["processes"] = [k for k in lay.process_cols if k != norm("합계")] if lay.ok else []
    elif key == "t16":
        head = [norm(c.text) for c in t.cells() if c.row == 1]
        need = [k for k in ("신규", "추정금액") if not any(h.startswith(k) for h in head)]
        out["ok"] = not need
        problems = read_16(t)
        out["writable"] = not need and not problems
        out["detail"] = (f"머리글에 {', '.join(need)} 열이 없습니다" if need
                         else "읽음" + (f"(반영 불가: {'; '.join(problems)})" if problems else ""))
    elif key in ("t43", "t44"):
        head = [norm(c.text) for c in t.cells() if c.row == 0]
        need = [k for k in ("품명", "단가", "수량", "소계") if not any(h.startswith(k) for h in head)]
        unit, want = guess_unit(t), form.get("units", {}).get(key, "천원")
        blocked = [] if need else read_cost(t)       # 머리글은 맞지만 반영이 쓰는 구성이 아님(연차별 표, 합계 행 없음)
        out["ok"] = not need
        out["writable"] = out["ok"] and not blocked
        out["unit"], out["unit_setting"] = unit, want
        out["detail"] = (f"머리글에 {', '.join(need)} 열이 없습니다" if need else
                         "읽음" + (f"(반영 불가: {'; '.join(blocked)})" if blocked else "")
                         + (f", 금액 단위 {unit}(설정 {want})" if unit else ""))
    else:                                     # t41: 반영(sync_41)이 쓰는 열
        head = [norm(c.text) for c in t.cells() if c.row == 0]
        out["ok"] = "합계" in head
        out["writable"] = out["ok"] and "정부지원금" in head
        out["detail"] = "읽음" if out["writable"] else ("읽음(반영 불가: '정부지원금' 열 없음)" if out["ok"]
                                                       else "표 구성이 다릅니다('합계' 열 없음, 반영 대상 아님)")
    return out


def _plan_columns(doc, form: dict) -> tuple[int, str]:
    """수집 표의 열 이름이 머리글(첫 두 줄)에 있는가: (점수, 설명)."""
    t = find_table(doc, "plan_table")
    cols = [v for v in form.get("plan_columns", {}).values() if v]
    if t is None:
        return (-1 if cols else 0), "수집 표를 찾지 못했습니다"
    head = "".join(norm(c.text) for c in t.cells() if c.row <= 1)
    hit = [v for v in cols if norm(v) in head]
    return len(hit) - (len(cols) - len(hit)), f"수집 표 열 {len(hit)}/{len(cols)}개"


TITLE_PARAS = 300                  # 표지·제목을 볼 앞쪽 문단 수
TITLE_SCORE = 3                    # 표지에 사업 이름이 있으면 더하는 점수(표 구조만으로는 같은 점수가 나는 설정을 가른다)


def title_text(doc) -> str:
    """문서 앞쪽 문단 글자(띄어쓰기 없이). 표지의 사업 이름을 찾는다."""
    out = []
    for i, (_, p) in enumerate(doc.iter_paragraphs()):
        if i >= TITLE_PARAS:
            break
        out.append(norm(para_text(p)))
    return "".join(out)


def score_form(doc, form: dict, title: str | None = None) -> dict:
    from draft import is_blank_form
    attach(doc, form)
    blank = is_blank_form(doc)
    tables = [_probe_table(doc, k, form, blank) for k, _ in TABLES]
    score = sum(t["found"] + t["ok"] for t in tables)
    key = re.sub(r"\d{4}", "", norm(form.get("name", "")))      # "정부일반형 2026" -> "정부일반형"
    title = title if title is not None else title_text(doc)
    # 표지에 사업 이름이 있거나, 설정의 cover 낱말 가운데 하나가 있다(2027 업종특화·지역성장 양식은 표지에 "정부일반형"이 없다)
    cover_hits = sum(1 for w in form.get("cover") or [] if norm(w) and norm(w) in title)
    on_cover = (bool(key) and key in title) or cover_hits > 0
    score += TITLE_SCORE if on_cover else 0
    for t in tables:
        if t.get("unit"):
            score += 1 if t["unit"] == t["unit_setting"] else -1
    plan_score, plan_text = _plan_columns(doc, form)
    return {"name": form.get("name", ""), "score": score + plan_score, "tables": tables, "plan": plan_text, "cover": on_cover,
            "cover_hits": cover_hits, "absent": list(form.get("absent") or [])}


def heading_candidates(doc, key: str, limit: int = 3) -> list[str]:
    """찾지 못한 표의 제목 후보: 표 밖 문단 중 HINTS 낱말이 모두 든 짧은 문단."""
    out = []
    for _, p in doc.iter_paragraphs():
        if next(p.iterancestors(HP + "tc"), None) is not None:
            continue
        text = " ".join(para_text(p).split())
        if 2 <= len(text) <= 60 and all(norm(w) in norm(text) for w in HINTS[key]) and text not in out:
            out.append(text)
            if len(out) >= limit:
                break
    return out


def probe(doc_or_path, project_dir=None) -> dict:
    """문서에 맞는 양식 설정을 고른다. {"current", "best", "forms": {설정 이름: score_form 결과}, "missing": {표: [제목 후보]}}.
    설정 이름 ""은 기본값(제조AI특화 2026). 판별이 끝나면 문서에는 고객사의 지금 설정을 다시 붙인다."""
    from form_config import load_form
    doc = doc_or_path if isinstance(doc_or_path, HwpxDoc) else HwpxDoc(str(doc_or_path))
    current = own_settings(project_dir).get("base", "") if project_dir is not None else ""
    title = title_text(doc)
    doc._find_cache = {}                       # 여러 설정이 같은 제목을 거듭 찾으므로 판별하는 동안만 기억한다
    try:
        forms = {name: score_form(doc, preset_form(name), title) for name in ["", *preset_names()]}
    finally:
        doc._find_cache = None
    # 동점이면 표지 제목이 맞는 양식을 고른다(2026-11-24: 충남 소기업형 공고 양식에서 경기도형과 동점이라 이름 순서로 경기도형을 추천했다).
    # 그래도 같으면 표지 낱말(cover)이 더 많이 맞는 설정(2027 정부일반형(지역전략) 양식: 정부일반형 2026 과 2027 이 같은 점수)
    best = max(forms, key=lambda n: (forms[n]["score"], forms[n]["cover"], forms[n]["cover_hits"], n == current, n == ""))
    attach(doc, load_form(project_dir))
    missing = {k: heading_candidates(doc, k) for k, _ in TABLES
               if not next(t for t in forms[best]["tables"] if t["key"] == k)["found"]}
    return {"current": current, "best": best, "forms": forms, "missing": missing}


def summary(result: dict) -> dict:
    """화면 한 줄: 지금 설정의 이름과 읽은 표 수, 반영할 수 없는 표, 더 맞는 설정이 있으면 추천."""
    cur = result["forms"][result["current"]] if result["current"] in result["forms"] else result["forms"][""]
    tabs = cur["tables"]
    label = dict(TABLES)
    t22 = next(t for t in tabs if t["key"] == "t22")
    have = [t for t in tabs if t["key"] not in (cur.get("absent") or [])]      # 이 양식에 원래 없는 표(absent)는 세지 않는다
    read = sum(t["ok"] for t in have)
    text = f"양식: {cur['name']} · 설비 표 {len(have)}개 중 {read}개 읽음"
    if t22["found"] and not t22["writable"]:     # 2.2 를 읽지 못하는 양식(table_layout.unsupported): 표를 반영하지 않는다
        text += " · 2.2 표를 읽지 못해 표를 반영하지 않습니다"
    else:
        blocked = [label[t["key"]] for t in tabs if t["ok"] and not t["writable"]]
        if blocked:
            text += f" · 반영하지 않는 표: {', '.join(blocked)}"
    advice = ""
    if result["best"] != result["current"]:
        best = result["forms"][result["best"]]
        base = result["best"]
        advice = (f"이 문서에는 '{best['name']}' 설정이 더 맞습니다(점수 {best['score']}, 지금 {cur['score']}). "
                  + (f'고객사 폴더의 form.json 에 {{"base": "{base}"}}를 넣으십시오.' if base else "form.json 의 base 를 지우십시오."))
    details = [f"{label[t['key']]}: {t['detail']}" + (f" (제목: {t['heading']})" if t["heading"] else "") for t in tabs]
    return {"text": text, "advice": advice, "details": details}


def auto_base(doc: HwpxDoc, project_dir) -> tuple[dict, str]:
    """고객사 폴더에 양식 설정(form.json)이 없으면, 판별에서 기본 설정보다 점수가 높은 설정을 form.json 에 적는다.
    (판별 결과, 적은 설정의 화면 이름 또는 "")를 돌려준다. 적었으면 문서에 붙은 설정은 이전 것이므로 문서를 다시 열어야 한다.

    2026-11-25 사용자 요청: 공고 양식만 올려 작업하면 기본 설정(제조AI특화)으로 4.1·4.3·2.7.3 을 찾지 못해 초안이 되지 않았다
    (충남 소기업형 양식). 판별은 더 맞는 설정을 알려 주기만 했고 form.json 은 손으로 넣어야 해서, 화면만 쓰는 사용자는 바꿀 수 없었다.
    form.json 이 이미 있으면(사용자나 이전 판별이 정한 것) 바꾸지 않는다."""
    result = probe(doc, project_dir)
    if project_dir is None or (Path(project_dir) / "form.json").exists():
        return result, ""
    best = result["best"]
    if not best or result["forms"][best]["score"] <= result["forms"][""]["score"]:
        return result, ""
    write_base(project_dir, best)
    return result, result["forms"][best]["name"]


def write_base(project_dir, base: str) -> Path:
    """고객사 form.json 의 base 를 바꾼다(다른 값은 둔다). base 가 ""이면 base 를 뺀다."""
    import json
    own = own_settings(project_dir)
    if base:
        own["base"] = base
    else:
        own.pop("base", None)
    p = Path(project_dir) / "form.json"
    p.write_text(json.dumps(own, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return p
