"""사업계획서 값 가져오기: 사업계획서 버전에서 고친 설비 값(2.2, 4.3)을 골라 기준정보로 가져온다.

반영은 도구가 다루는 설비 항목을 매번 기준정보로 맞추므로(2026-11-18 결정), 한글에서 표를 고친 뒤 반영하면 기준정보 값으로
되돌아간다. 이 모듈은 문서에서 고친 값을 기준정보로 가져오는 입력 경로이다. 설계: docs/doc_import.md

세 값 비교(3장): 반영할 때 결과 문서에 반영 표시(책갈피 bpa_sync_<시각>)를 넣고, 그 결과 문서에서 읽은 설비 값(기준 값)을
sync_state.json 의 written 에 남긴다. 가져올 때 문서의 반영 표시로 기준 값을 찾아 문서·기준정보·기준 값을 견준다.
- 문서만 기준 값과 다르면 "문서에서 고침"(미리 고름), 기준정보만 다르면 넣지 않음(반영하면 문서가 바뀐다),
  둘 다 다르면 "양쪽에서 고침"(고르지 않음). 기준 값이 없으면 차이를 모두 보이고 고르지 않는다(결정 12-3).
- 값은 문서에 적힌 꼴(2.2 만원, 4.3 양식 단위)로 견준다. 기준정보 값은 반영이 쓰는 값(checker._written)으로 바꿔 견준다.

가져오는 규칙(5장): 공정별 수량은 2.2 에서만, 단가는 4.3 을 먼저(단위가 작다), 금액은 가져오지 않는다. 견적서에서 온 설비의
단가·구분·규격은 가져오지 않고 견적서를 고치라고 알린다(결정 12-1). 문서에서 지운 설비는 미리 고르지 않는다(결정 12-2).
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from equipment import UNIT_DIV, Equipment, Project, spec_core
from form_config import find_table, form_of
from hwpx_doc import add_bookmark, cell_number, norm

MARK_PREFIX = "bpa_sync_"           # 반영 표시(책갈피 이름) 앞부분
KEEP_WRITTEN = 20                   # 고객사마다 남기는 기준 값 수
REASON = "사업계획서 값 가져오기"
_MODEL_LINE = re.compile(r"^\s*-?\s*모델명\s*[:：]\s*(.+?)\s*$")
_MAKER_LINE = re.compile(r"^\s*-?\s*(?:제조사|제작공급사)\s*[:：]\s*(.+?)\s*$")


class DocImportError(ValueError):
    """가져올 수 없을 때(화면에 그대로 보일 문장)."""


# ---------- 반영 표시 ----------

def new_mark() -> str:
    now = datetime.now()
    return f"{MARK_PREFIX}{now:%Y%m%d-%H%M%S}-{now.microsecond // 1000:03d}"


def stamp_doc(doc) -> str | None:
    """이전 반영 표시를 지우고 2.2(없으면 4.3) 제목 문단에 새 표시를 넣는다. 넣은 표시 이름, 자리가 없으면 None."""
    doc.remove_bookmarks(MARK_PREFIX)
    heads = form_of(doc)["headings"]
    for key in ("t22", "t43"):
        v = heads.get(key) or []
        for h in v if isinstance(v, list) else [v]:
            if find_table(doc, key) is None:
                continue
            _, p = doc.find_paragraph(h)
            if p is not None:
                mark = new_mark()
                add_bookmark(p, mark)
                return mark
    return None


def doc_mark(doc) -> str | None:
    marks = doc.bookmarks(MARK_PREFIX)
    return max(marks) if marks else None


# ---------- 문서 값 읽기 ----------

def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _table22(doc, prj: Project, notes: list[str]):
    """2.2 표: (표, 이름 열, 설비 행 목록, 단가 열, 금액 열, {기준정보 공정: 열}, 수량 읽기 함수). 읽지 못하면 None."""
    from checker import _header_cols, process_cols
    from table_layout import PAIR, parse_qty, read_22
    t = find_table(doc, "t22")
    if t is None:
        return None
    lay = read_22(t)
    if not lay.ok:
        notes.append(f"2.2 표를 읽지 못해 2.2 값은 가져오지 않습니다({lay.reason})")
        return None
    if lay.qty_style == PAIR:
        top = _header_cols(t, 0)
        price = next((c for k, c in top.items() if "단가" in k), None)
        amount = next((c for k, c in top.items() if "추정금액" in k), None)
        cols = {k: c for k, c in process_cols(t).items() if k != norm("합계")}
        by_path, name_col = {}, 0

        def qty(r, c):
            return int(cell_number(t.cell(r, c).text)), int(cell_number(t.cell(r, c + 1).text))
    else:
        price, amount, name_col = lay.price_col, lay.amount_col, lay.name_col
        cols = {k: c for k, c in lay.process_cols.items()}
        by_path = {norm(v): k for k, v in lay.process_paths.items()}

        def qty(r, c):
            return parse_qty(t.cell(r, c).text) or (0, 0)
    mapped = {}
    for p in prj.columns:
        k = norm(p) if norm(p) in cols else by_path.get(norm(p))
        if k is not None:
            mapped[p] = cols[k]
    extra = [k for k, c in cols.items() if c not in mapped.values()]
    if extra:
        names = {c.col: _clean(c.text) for c in t.cells() if c.row < (lay.data_rows[0] if lay.data_rows else 1)}
        shown = [names.get(cols[k], k) for k in extra]
        notes.append(f"2.2 표에 공정 목록에 없는 공정 열이 있어 그 열의 수량은 가져오지 않습니다: {', '.join(shown)}"
                     "(공정 목록은 양재혁 님이 정합니다)")
    rows = [r for r in lay.data_rows if norm(t.cell(r, name_col).text) not in ("계", "")]
    return t, name_col, rows, price, amount, mapped, qty


def _table43(doc, notes: list[str]):
    """4.3 표: (표, {역할: 열}, 단위, 구분 열 수, 설비 행 목록). 읽지 못하면 None."""
    from checker import _header_cols
    t = find_table(doc, "t43")
    if t is None:
        return None
    from table_layout import read_cost
    why = read_cost(t)
    if why:                              # 반영이 쓰지 못하는 표 구성(2027 자율형공장의 연차별 표): 자리 글자("OOOO")와 되풀이된 머리글("품 명")을
        notes.append(f"4.3 표의 구성이 달라 4.3 값은 가져오지 않습니다({'; '.join(why)})")      # 추가된 설비로 읽어 기준정보에 넣었다(2026-11-25)
        return None
    h = _header_cols(t, 0)
    try:
        col = {k: next(c for kk, c in h.items() if kk.startswith(k)) for k in ("품명", "규격", "단가", "수량", "소계")}
    except StopIteration:
        notes.append("4.3 표의 머리글(품명·규격·단가·수량·소계)을 찾지 못해 4.3 값은 가져오지 않습니다")
        return None
    unit = form_of(doc).get("units", {}).get("t43", "천원")
    rows = sorted({c.row for c in t.cells() if c.col == col["품명"] and c.row >= 1 and c.text.strip()
                   and not norm(c.text).startswith("합계") and norm(c.text) not in ("-", "해당없음")})
    return t, col, unit, col["품명"], rows


def _match(texts: dict[int, str], items: list[Equipment], base: dict, amap: dict, same,
           hints: dict[int, str] | None = None) -> tuple[dict, dict, dict]:
    """문서 행과 기준정보 설비 맞추기(4.1). 반환: ({설비 id: 행}, {설비 id: 맞춘 방법}, {남은 행: 글자}).
    1) 기준정보 이름·별칭(띄어쓰기 무시) 2) 기준 값의 명칭(그 뒤 기준정보에서 이름을 바꾼 경우) 3) 한 글자 차이 또는 단가·금액이 같은 행.
    hints({행: 글자}, 4.3 규격 칸)를 주면 같은 명칭 행은 반영과 같이 그 글자의 모델명으로 짝짓는다(equipment.RowKeys)."""
    from equipment import RowKeys
    from name_match import one_edit_apart
    left = dict(texts)
    matched, how = {}, {}
    if hints is not None:
        # 4.3: 반영(sync_43)과 같은 짝짓기(2026-12-02 전사 점검: 같은 명칭 설비의 4.3 행 순서가 기준정보와 다르면 행 순서로 짝지어
        # 서로 다른 설비의 단가·규격을 가져왔다)
        rk = RowKeys(items)
        keyer, by_key = rk.doc_keyer(), {rk.of(e): e for e in items}
        for r in sorted(left):
            e = by_key.get(keyer(amap.get(norm(left[r]), norm(left[r])), hints.get(r, "")))
            if e is not None and e.id not in matched:
                matched[e.id] = r
        for r in matched.values():
            left.pop(r, None)
    by_name: dict[str, list[int]] = {}       # 같은 명칭 행이 여럿이면(같은 명칭 설비, 2026-11-26) 행 순서대로 하나씩 짝짓는다
    for r, text in left.items():
        k = amap.get(norm(text), norm(text))
        by_name.setdefault(k, []).append(r)
    for e in items:
        if e.id in matched:
            continue
        r = next((r for r in by_name.get(norm(e.name), []) if r in left), None)
        if r is not None:
            matched[e.id] = r
            left.pop(r)
    for e in items:
        if e.id in matched:
            continue
        old = (base.get(e.id) or {}).get("name")
        r = next((r for r, text in left.items() if old and norm(text) == norm(old)), None)
        if r is not None:
            matched[e.id], how[e.id] = r, "기준"
            left.pop(r)
    for e in items:
        if e.id in matched:
            continue
        r = next((r for r, text in left.items() if one_edit_apart(e.name, text) or same(e, r)), None)
        if r is not None:
            matched[e.id], how[e.id] = r, "후보"
            left.pop(r)
    return matched, how, left


def read_values(doc, prj: Project, base: dict | None = None) -> dict:
    """문서의 설비 값(문서에 적힌 꼴). {"rows": {설비 id 또는 "doc:<명칭>": {항목: 값}}, "how": {설비 id: 맞춘 방법},
    "notes": [문장], "t22": 읽었는가, "t43": 읽었는가, "unit43": 4.3 단위, "group_cols": 4.3 구분 열 수}.

    항목: name22, qty_new:<공정>, qty_existing:<공정>, p22(만원), name43, p43(4.3 단위), q43, group43("구분/세부 구분"), spec43.
    base(기준 값 rows)를 주면 기준정보에서 이름을 바꾼 설비도 이전 명칭으로 맞춘다."""
    from checker import _num_eq, _written
    from name_match import alias_map
    base = {k: {"name": v.get("name22") or v.get("name43")} for k, v in (base or {}).items()}
    amap = alias_map(form_of(doc), prj)
    notes: list[str] = []
    rows: dict[str, dict] = {}
    how: dict[str, str] = {}
    out = {"rows": rows, "how": how, "notes": notes, "t22": False, "t43": False, "unit43": "천원", "group_cols": 2}
    items = prj.hw_items
    t22 = _table22(doc, prj, notes)
    if t22 is not None:
        t, name_col, data_rows, price, amount, mapped, qty = t22
        out["t22"] = True

        def same22(e, r):
            if price is None or amount is None or not e.amount:
                return False
            return _num_eq(cell_number(t.cell(r, price).text), _written(e.unit_price, "만원")) and \
                _num_eq(cell_number(t.cell(r, amount).text), _written(e.amount, "만원"))
        texts = {r: t.cell(r, name_col).text for r in data_rows}
        matched, how22, left = _match(texts, items, base, amap, same22)
        how.update(how22)
        for key, r in [*matched.items(), *((f"doc:{norm(text)}", r) for r, text in left.items())]:
            v = rows.setdefault(key, {})
            v["name22"] = _clean(t.cell(r, name_col).text)
            for p, c in mapped.items():
                v[f"qty_new:{p}"], v[f"qty_existing:{p}"] = qty(r, c)
            if price is not None:
                v["p22"] = cell_number(t.cell(r, price).text)
    t43 = _table43(doc, notes)
    if t43 is not None:
        t, col, unit, group_cols, data_rows = t43
        out.update(t43=True, unit43=unit, group_cols=group_cols)

        def same43(e, r):
            return bool(e.amount) and _num_eq(cell_number(t.cell(r, col["단가"]).text), _written(e.unit_price, unit)) and \
                _num_eq(cell_number(t.cell(r, col["소계"]).text), _written(e.amount, unit))
        texts = {r: t.cell(r, col["품명"]).text for r in data_rows}
        matched, how43, left = _match(texts, items, base, amap, same43, {r: t.cell(r, col["규격"]).text for r in data_rows})
        for k, m in how43.items():
            how.setdefault(k, m)
        for key, r in [*matched.items(), *((f"doc:{norm(text)}", r) for r, text in left.items())]:
            v = rows.setdefault(key, {})
            v["name43"] = _clean(t.cell(r, col["품명"]).text)
            v["p43"] = cell_number(t.cell(r, col["단가"]).text)
            v["q43"] = int(cell_number(t.cell(r, col["수량"]).text))
            if group_cols > 1:
                g0, g1 = t.cell(r, 0), t.cell(r, 1)
                v["group43"] = f"{_clean(g0.text)}/{'' if g1.tc is g0.tc else _clean(g1.text)}"
            v["spec43"] = t.cell(r, col["규격"]).text.strip()
    return out


def master_values(prj: Project, unit43: str = "천원") -> dict[str, dict]:
    """기준정보 값을 문서에 적히는 꼴로(read_values 와 같은 항목)."""
    from checker import _written
    out = {}
    for e in prj.hw_items:
        v = {"name22": e.name, "name43": e.name, "q43": e.new_total,
             "p22": _written(e.unit_price if e.new_total else 0, "만원"), "p43": _written(e.unit_price, unit43),
             "group43": f"{e.group}/{e.subgroup}", "spec43": e.spec}
        for p in prj.columns:
            v[f"qty_new:{p}"], v[f"qty_existing:{p}"] = e.qty_new.get(p, 0), e.qty_existing.get(p, 0)
        out[e.id] = v
    return out


def snapshot(doc, prj: Project) -> dict:
    """반영 직후 결과 문서에서 읽은 기준 값(설비 id 로 맞춘 행만). sync_state.json 의 written 에 남긴다."""
    vals = read_values(doc, prj)
    return {"rows": {k: v for k, v in vals["rows"].items() if not k.startswith("doc:")},
            "names": {e.id: e.name for e in prj.hw_items}, "processes": list(prj.columns)}


# ---------- 비교 ----------

def _same(field: str, a, b) -> bool:
    from checker import _num_eq, same_spec
    from name_match import same_label
    if a is None or b is None:
        return a is None and b is None
    if field.startswith("qty_") or field == "q43":
        return int(a) == int(b)
    if field in ("p22", "p43"):
        return _num_eq(float(a), float(b))
    if field.startswith("name"):
        return same_label(str(a), str(b))
    if field == "group43":
        return norm(a) == norm(b)
    if field == "spec43":
        return not str(b).strip() or not str(a).strip() or same_spec(str(a), str(b))
    return a == b


def _state(field: str, d, m, b, has_base: bool) -> str | None:
    """None(목록에 넣지 않음), "doc"(문서에서 고침), "both"(양쪽에서 고침), "nobase"(비교 기준 없음)."""
    if _same(field, d, m):
        return None
    if not has_base or b is None:
        return "nobase"
    if _same(field, d, b):
        return None                     # 기준정보에서 고쳤다(반영하면 문서가 바뀐다)
    return "doc" if _same(field, m, b) else "both"


def _won(n) -> str:
    return f"{int(round(n)):,}원"


def _split_spec(text: str) -> dict:
    """4.3 규격 칸 글자 -> 기준정보 입력(spec, model, maker). 모델명·제조사 줄은 따로 읽고 규격 본문에서 뺀다(반영이 다시 붙인다)."""
    model = maker = ""
    for ln in text.splitlines():
        m = _MODEL_LINE.match(ln)
        if m and not model:
            model = m.group(1)
        m = _MAKER_LINE.match(ln)
        if m and not maker:
            maker = m.group(1)
    return {"spec": spec_core(text), "model": model, "maker": maker}


def _split_group(text: str) -> dict:
    g, _, s = text.partition("/")
    return {"group": g.strip(), "subgroup": s.strip()}


def load_base(pdir: Path, doc) -> dict | None:
    """문서의 반영 표시에 맞는 기준 값({"mark", "at", "doc", "rows", ...}). 없으면 None."""
    from sync_plan import load_state
    mark = doc_mark(doc)
    if not mark:
        return None
    hit = (load_state(pdir).get("written") or {}).get(mark)
    return {"mark": mark, **hit} if hit else None


def candidates(doc, prj: Project, pdir: Path) -> dict:
    """가져올 후보. {"base": {"mark", "at", "doc"} 또는 None, "items": [후보], "notes": [문장], "count": 문서에서 고친 값 수}.

    후보: {"key", "eq"(설비 id, 추가는 None), "label"(설비 명칭), "title"(항목), "doc", "master", "base"(보이는 글자),
           "state"(doc·both·nobase·inner), "value"(가져올 값), "check"(미리 고름), "blocked"(가져올 수 없는 이유), "note"}
    inner: 문서 안에서 2.2 와 4.3 이 서로 다르다."""
    from draft import is_blank_form
    from master_edit import is_manual, placed_counts
    pdir = Path(pdir)
    base = load_base(pdir, doc)
    # 작성 전 양식은 가져올 값이 없다. 다만 이 도구가 만든 양식 초안(반영 표시와 기준 값이 있다)은 총사업비가 비어 있어 여전히
    # 작성 전 양식으로 보이므로 따로 본다: 초안의 표를 한글에서 고친 값을 알리지 못하고 다음 반영이 되돌렸다(2026-11-25 왕복 시험)
    if is_blank_form(doc) and base is None:
        return {"base": None, "items": [], "notes": ["작성 전 양식이므로 가져올 값이 없습니다."], "count": 0}
    has_base = base is not None
    brows = (base or {}).get("rows") or {}
    vals = read_values(doc, prj, brows)
    notes = list(vals["notes"])
    if not vals["t22"] and not vals["t43"]:
        notes.append("2.2·4.3 표를 찾지 못했습니다.")
    unit = vals["unit43"]
    mvals = master_values(prj, unit)
    by_id = {e.id: e for e in prj.hw_items}
    items: list[dict] = []

    def add(**kw):
        it = {"eq": None, "base": None, "value": None, "check": False, "blocked": "", "note": "", **kw}
        if it["blocked"]:
            it["check"] = False
        items.append(it)

    for eq_id, d in vals["rows"].items():
        if eq_id.startswith("doc:"):
            continue
        e, m, b = by_id[eq_id], mvals[eq_id], brows.get(eq_id) or {}
        manual = is_manual(e)
        st = {f: _state(f, d.get(f), m.get(f), b.get(f), has_base) for f in d}
        st = {f: s for f, s in st.items() if s}
        if not st:
            continue
        found = ("명칭이 달라 한 글자 차이나 같은 단가·금액으로 같은 설비로 보았습니다. 다른 설비이면 선택하지 마십시오"
                 if vals["how"].get(eq_id) == "후보" else "")
        # 수량(2.2 공정별)
        q22 = [f for f in st if f.startswith("qty_")]
        doc_new22 = None
        if any(f.startswith("qty_new:") for f in d):
            doc_new22 = sum(d.get(f"qty_new:{p}", e.qty_new.get(p, 0)) for p in {*prj.columns, *e.qty_new})
        inner_q = ""
        # 2.2 만 고쳤으면(4.3 은 기준 값 그대로) 반영이 4.3 을 맞추므로 충돌이 아니다. 둘 다 고쳤는데 다를 때만 알린다
        if "q43" in st and doc_new22 is not None and d["q43"] != doc_new22 and any(f.startswith("qty_new:") for f in q22):
            inner_q = f"4.3 수량 {d['q43']}이 2.2 신규 합계 {doc_new22}와 다릅니다"
        for f in q22:
            kind, p = f.split(":", 1)
            add(key=f"{eq_id}|{f}", eq=eq_id, label=e.name, title=f"{p} {'신규' if kind == 'qty_new' else '기존'} 수량",
                doc=str(d[f]), master=str(m[f]), base=None if b.get(f) is None else str(b[f]),
                state="inner" if inner_q and kind == "qty_new" else st[f], value=int(d[f]),
                check=st[f] == "doc" and not (inner_q and kind == "qty_new"), note=inner_q if kind == "qty_new" else "")
        if "q43" in st and not any(f.startswith("qty_new:") for f in q22):
            procs = [p for p, n in e.qty_new.items() if n] or (list(prj.columns) if len(prj.columns) == 1 else [])
            common = dict(eq=eq_id, label=e.name, doc=str(d["q43"]), master=str(e.new_total),
                          base=None if b.get("q43") is None else str(b["q43"]), state=st["q43"])
            if len(procs) == 1:
                p = procs[0]
                add(key=f"{eq_id}|qty_new:{p}", title=f"{p} 신규 수량(4.3 수량에서)", value=int(d["q43"]),
                    check=st["q43"] == "doc", **common)
            else:
                add(key=f"{eq_id}|q43", title="신규 수량(4.3)", blocked="신규 수량이 여러 공정에 있어 4.3 수량만으로는 "
                    "공정별 수량을 정할 수 없습니다. 2.2 공정별 수량을 고친 뒤 가져오십시오", **common)
        # 단가(4.3 먼저, 4.3 이 그대로면 2.2)
        price = None
        if "p43" in st:
            won = round(d["p43"] * UNIT_DIV[unit])
            inner = ""
            if "p22" in st and d.get("p22") and not _same("p22", d["p22"], _written_won(won, "만원")):
                inner = f"2.2 추정단가 {d['p22']:g}만원과 다릅니다"
            price = (won, st["p43"], inner, f"{d['p43']:g}{unit}", b.get("p43"), unit)
        elif "p22" in st and d.get("p22"):
            won = round(d["p22"] * UNIT_DIV["만원"])
            price = (won, st["p22"], "", f"{d['p22']:g}만원", b.get("p22"), "만원")
        if price and price[0] == e.unit_price and not price[2]:
            price = None                # 원으로 바꾸면 같은 단가(기존 수량만 있던 설비의 2.2 단가 "0" 등)
        if price:
            won, s, inner, shown, bv, u = price
            blocked = "" if manual else (f"견적서에서 온 설비입니다. 견적서({e.source or '견적서'})의 단가를 {_won(won)}으로 고친 뒤 "
                                         "견적서 창에서 '기준정보 다시 만들기'를 하십시오")
            add(key=f"{eq_id}|unit_price", eq=eq_id, label=e.name, title="단가", doc=f"{_won(won)} ({shown})",
                master=_won(e.unit_price), base=None if bv is None else f"{bv:g}{u}", state="inner" if inner else s,
                value=won, check=s == "doc" and not inner, blocked=blocked, note=inner)
        # 명칭
        names = [(f, d[f]) for f in ("name22", "name43") if f in st]
        if names:
            f, text = names[0]
            other = d.get("name43") if f == "name22" else d.get("name22")
            inner = "" if other is None or _same("name22", text, other) else f"표마다 표기가 다릅니다(4.3: {other})"
            add(key=f"{eq_id}|name", eq=eq_id, label=e.name, title="명칭", doc=text, master=e.name,
                base=(b.get(f) if b else None), state="inner" if inner else st[f], value=text,
                check=st[f] == "doc" and not inner, note=inner or found)
        # 구분·규격: 화면에서 추가한 설비만 가져온다. 견적서 설비는 문서에서 고쳤을 때만 알린다
        for f, title in (("group43", "구분(4.3)"), ("spec43", "규격(4.3)")):
            if f not in st or (not manual and st[f] != "doc"):
                continue
            blocked = "" if manual else "견적서에서 온 설비입니다. 견적서를 고친 뒤 견적서 창에서 '기준정보 다시 만들기'를 하십시오"
            add(key=f"{eq_id}|{f}", eq=eq_id, label=e.name, title=title, doc=_clean(d[f]), master=_clean(m[f]),
                base=None if b.get(f) is None else _clean(b[f]), state=st[f], value=d[f], check=st[f] == "doc", blocked=blocked)
    # 문서에만 있는 행(추가)
    gone_names = {norm(v.get("name22") or v.get("name43") or ""): k for k, v in brows.items() if k not in by_id}
    for key, d in vals["rows"].items():
        if not key.startswith("doc:"):
            continue
        name = d.get("name22") or d.get("name43")
        old = gone_names.get(norm(name))
        if old is not None and all(_same(f, d.get(f), brows[old].get(f)) for f in d):
            continue                    # 기준정보에서 지운 설비(반영하면 문서에서도 빠진다)
        state = ("both" if old is not None else "doc") if has_base else "nobase"
        data, note = _add_data(d, prj, unit, vals["group_cols"])
        add(key=f"{key}|add", label=name, title="설비 추가", doc=_add_summary(data), master="(없음)", state=state,
            value=data, check=state == "doc", note=note)
    # 문서에서 지운 설비(삭제 후보, 미리 고르지 않는다)
    if vals["t22"]:
        placed = placed_counts(pdir)
        for e in prj.hw_items:
            if e.id in vals["rows"]:
                continue
            if has_base and e.id not in brows:
                continue                # 그 반영 뒤 기준정보에 넣은 설비
            n = placed.get(e.id, 0)
            add(key=f"{e.id}|delete", eq=e.id, label=e.name, title="설비 삭제", doc="(행 없음)", master=e.qty_label() or "0",
                state="doc" if has_base else "nobase", value=True, check=False,
                note=(f"도면에 놓인 {n}개도 삭제합니다. " if n else "") + "관리 창에서 되살릴 수 있습니다")
    count = sum(1 for it in items if it["state"] == "doc")
    info = {k: base[k] for k in ("mark", "at", "doc")} if base else None
    return {"base": info, "items": items, "notes": notes, "count": count}


def _written_won(won: int, unit: str) -> float:
    from checker import _written
    return _written(won, unit)


def _add_data(d: dict, prj: Project, unit: str, group_cols: int) -> tuple[dict, str]:
    """문서에만 있는 행 -> 설비 추가 입력(master_edit._apply)과 안내."""
    from master_edit import NO_PROCESS
    data: dict = {"name": d.get("name22") or d.get("name43")}
    note = ""
    qn = {f.split(":", 1)[1]: n for f, n in d.items() if f.startswith("qty_new:") and n}
    qe = {f.split(":", 1)[1]: n for f, n in d.items() if f.startswith("qty_existing:") and n}
    if "name22" not in d and d.get("q43"):
        if len(prj.columns) == 1:
            qn = {prj.columns[0]: d["q43"]}
        else:
            qn = {NO_PROCESS: d["q43"]}
            note = "2.2에 행이 없어 공정을 알 수 없으므로 '공정 없음'으로 넣습니다. 설비 정보 창에서 공정을 수정하십시오"
    data["qty_new"], data["qty_existing"] = qn, qe
    if d.get("p43"):
        data["unit_price"] = round(d["p43"] * UNIT_DIV[unit])
    elif d.get("p22"):
        data["unit_price"] = round(d["p22"] * UNIT_DIV["만원"])
    if group_cols > 1 and d.get("group43"):
        data.update(_split_group(d["group43"]))
    if d.get("spec43"):
        data.update(_split_spec(d["spec43"]))
    return data, note


def _add_summary(data: dict) -> str:
    qty = ", ".join([f"{p} 신규 {n}" for p, n in data.get("qty_new", {}).items()] +
                    [f"{p} 기존 {n}" for p, n in data.get("qty_existing", {}).items()]) or "수량 없음"
    price = f", 단가 {_won(data['unit_price'])}" if data.get("unit_price") else ""
    return qty + price


# ---------- 적용 ----------

def apply(pdir: Path, doc, picks: list[dict]) -> dict:
    """고른 후보를 기준정보에 넣는다. picks: [{"key", "value"}]. 후보를 다시 계산해 값이 같을 때만 넣는다(9장).
    하나라도 받을 수 없으면 아무것도 저장하지 않는다. 돌려주는 값: {"changes": [문장], "added": [식별자], "placed_removed": 수}"""
    from master_edit import MasterError, apply_edits
    pdir = Path(pdir)
    prj = Project.load(pdir / "project.json")
    cands = {it["key"]: it for it in candidates(doc, prj, pdir)["items"]}
    if not picks:
        raise DocImportError("가져올 항목을 선택하십시오.")
    by_id = {e.id: e for e in prj.equipment}
    edits: dict[str, dict] = {}
    adds, deletes, changes = [], [], []
    for pick in picks:
        it = cands.get(pick.get("key"))
        if it is None or it["value"] != pick.get("value"):
            raise DocImportError("문서나 기준정보가 그 사이에 바뀌었습니다. 창을 다시 열어 확인하십시오.")
        if it["blocked"]:
            raise DocImportError(f"{it['label']} {it['title']}: {it['blocked']}")
        field = it["key"].split("|", 1)[1]
        changes.append(f"{it['label']}: {it['title']} {it['master']} → {it['doc']}")
        if field == "add":
            adds.append(dict(it["value"]))
            continue
        if field == "delete":
            deletes.append(it["eq"])
            continue
        e = by_id[it["eq"]]
        data = edits.setdefault(e.id, {})
        if field.startswith("qty_"):
            kind, p = field.split(":", 1)
            q = data.setdefault(kind, dict(getattr(e, kind)))
            q[p] = it["value"]
        elif field == "unit_price":
            data["unit_price"] = it["value"]
        elif field == "name":
            data["name"] = it["value"]
        elif field == "group43":
            data.update(_split_group(it["value"]))
        elif field == "spec43":
            data.update(_split_spec(it["value"]))
    if set(deletes) & set(edits):
        raise DocImportError("삭제할 설비의 값은 함께 선택할 수 없습니다. 삭제나 값 가져오기 중 하나만 선택하십시오.")
    try:
        r = apply_edits(pdir, edits, adds, deletes, REASON)
    except MasterError as e:
        raise DocImportError(str(e)) from None
    return {"changes": changes, **r}
