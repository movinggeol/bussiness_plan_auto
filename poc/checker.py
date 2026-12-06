"""설비 마스터와 사업계획서(HWPX)를 대조해 반영되지 않은 곳을 찾는다.

대상(설비 담당 영역): 1.6 SW·HW 보유현황의 HW 칸, 2.2 도입예정 장비 세부내역, 4.3 H/W 구입비.
작성법 규칙(4.3 규격에 모델명 포함, 공급기업은 '주식회사 큐이노텍')도 함께 본다.
설비명은 띄어쓰기를 무시하고 대조하며, 띄어쓰기만 다른 표기는 보고하지 않는다.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from equipment import SUPPLIER, Project, RowKeys, money, spec_core
from form_config import find_table, form_of
from hwpx_doc import HP, HwpxDoc, Table, cell_number, norm, para_text, recalc_table

MODEL_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*-[A-Za-z0-9][A-Za-z0-9\-]*")


@dataclass
class Finding:
    section: str     # 예: '4.3 H/W 구입비'
    item: str        # 설비명 또는 행 이름
    field: str       # 단가, 수량, 규격 ...
    doc: str         # 문서 값
    expected: str    # 마스터 기준 값
    kind: str        # 불일치 / 문서에 없음 / 문서에만 있음 / 규칙 / 계산식 / 표기(참고)

    def __str__(self):
        return f"[{self.kind}] {self.section} | {self.item} | {self.field}: 문서={self.doc!r} 기준={self.expected!r}"


def _written(won: float, unit: str) -> float:
    """반영(sync)이 문서에 쓰는 값(소수 둘째 자리 반올림)을 숫자로. 대조는 이 값과 비교한다.
    반올림 전 값과 비교하면 경계 값에서 거짓 차이가 났다(2026-11-23, 1.6 135,000원: 문서 '0.14', 기준 0.135)."""
    return cell_number(money(int(round(won)), unit, 2))


def _num_eq(a: float, b: float) -> bool:
    return abs(a - b) < 0.005


def _fmt(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def _header_cols(table: Table, row: int) -> dict[str, int]:
    return {norm(c.text): c.col for c in table.cells() if c.row == row}


def process_cols(table: Table) -> dict[str, int]:
    """2.2 표의 공정 이름(띄어쓰기 무시) -> 그 공정의 '신규' 열. 공정 이름은 '신규·기존' 줄 바로 위 칸(병합 칸 포함)에서 읽는다.

    풀잎라인(제조AI특화)은 공정 머리글이 한 단이고, 정부일반형은 '2F 식용란 공정 > 입고·세척…'처럼 두 단이다.
    두 단이면 아래 단(실제 공정)을 읽는다. '신규' 머리글이 없는 표는 둘째 줄(1행)의 글자로 찾는다.
    아래 단의 공정 이름이 겹치면(광스틸 V5.0: A동과 C동에 "포장기") 그 공정들만 '위 단 > 공정'으로 읽는다. 이름만으로 읽으면
    한 열이 가려져 그 열의 수량을 읽지 못하고, 반영하면 지워진다(2026-11-23). 기준정보의 공정도 "A동 > 포장기"로 적는다."""
    cells = table.cells()
    new_cells = [c for c in cells if norm(c.text) == "신규"]
    if not new_cells:
        return _header_cols(table, 1)
    k = min(c.row for c in new_cells)
    heads = []
    for c in (c for c in new_cells if c.row == k):
        above = [h for h in cells if h.row <= k - 1 < h.row + h.rowspan and h.col <= c.col < h.col + h.colspan]
        if above:
            heads.append((max(above, key=lambda h: h.row), c.col))
    names = [norm(h.text) for h, _ in heads]
    out = {}
    for (h, col), name in zip(heads, names):
        if names.count(name) > 1:
            up = [p for p in cells if p.row + p.rowspan == h.row and p.col <= h.col < p.col + p.colspan]
            if up:
                name = norm(f"{up[0].text}>{h.text}")
        out[name] = col
    return out


def _match_rows(doc, prj: Project, t: Table, rows: dict[str, int], items, name_col: int, sec: str, same=None):
    """기준정보 설비(items)와 문서 행을 맞춘다(name_match.py). 반환: ({설비 식별자: 행}, 차이 목록, 남은 문서 행).
    별칭으로 맞춘 행은 문서 표기가 다르면 "명칭" 차이(반영하면 기준정보 이름으로 고친다). 맞는 행이 없는 설비는
    남은 문서 행 중 오타 수준이거나 same(설비, 행)이 참인 행이 있으면 "명칭 후보" 한 건으로, 없으면 "행 없음"."""
    from name_match import alias_map, one_edit_apart, remap, same_label
    rows = remap(rows, alias_map(form_of(doc), prj))
    out, matched, missing = [], {}, []
    rk = RowKeys(prj.hw_items)                       # 같은 명칭 설비는 행 열쇠(_row_by_name)와 같은 규칙으로 짝짓는다(2026-11-26)
    for e in items:
        r = rows.pop(rk.of(e) if e.cost_type == "HW" else norm(e.name), None)
        if r is None:
            missing.append(e)
            continue
        text = t.cell(r, name_col).text.strip()
        if not same_label(text, e.name):          # 표의 설비명은 기준정보 표기로 통일한다(띄어쓰기 차이도 알린다, 2026-11-24)
            out.append(Finding(sec, e.name, "명칭", text, e.name, "불일치"))
        matched[e.id] = r
    for e in missing:
        k = next((k for k, r in rows.items()
                  if one_edit_apart(e.name, t.cell(r, name_col).text) or (same is not None and same(e, r))), None)
        if k is None:
            out.append(Finding(sec, e.name, "행", "없음", "있어야 함", "문서에 없음"))
            continue
        text = t.cell(rows.pop(k), name_col).text.strip()
        out.append(Finding(sec, e.name, "명칭", text, f"{e.name}(같은 설비라면 양식 설정 aliases 에 적으십시오)", "명칭 후보"))
    return matched, out, rows


def _row_by_name(table: Table, name_col: int, first_row: int, prj: Project | None = None, hint_col: int | None = None) -> dict[str, int]:
    """{행 열쇠: 행}. prj 를 주면 기준정보에 같은 명칭이 여럿인 설비의 행은 RowKeys 열쇠("명칭#순번")로 둔다(위에서 아래로,
    hint_col 칸(4.3 규격)에 모델명이 있으면 그 설비로, 2026-11-26). 주지 않으면 지금까지처럼 norm(명칭)."""
    keyer = RowKeys(prj.hw_items).doc_keyer() if prj is not None else None
    out = {}
    for c in sorted(table.cells(), key=lambda c: c.row):
        if c.col == name_col and c.row >= first_row and c.text.strip():
            k = norm(c.text)
            if keyer is not None:
                k = keyer(k, table.cell(c.row, hint_col).text if hint_col is not None else "")
            out[k] = c.row
    return out


def _spec_norm(s: str) -> str:
    """규격 문구 비교용: 띄어쓰기, 줄머리 기호(-), 줄 구분 기호(/)를 무시한다. 모델 코드는 따로 비교한다.
    견적서는 줄바꿈으로, 문서는 " / "로 줄을 나눈다(반영도 " / "로 잇는다, 2026-11-23 경기도형 태블릿 PC)."""
    return norm(s).replace("-", "").replace("/", "")


def _spec_diff(doc_spec: str, master_spec: str) -> str | None:
    if _spec_norm(doc_spec) == _spec_norm(master_spec) and \
            set(MODEL_TOKEN_RE.findall(doc_spec)) == set(MODEL_TOKEN_RE.findall(master_spec)):
        return None
    a, b = set(MODEL_TOKEN_RE.findall(doc_spec)), set(MODEL_TOKEN_RE.findall(master_spec))
    if a != b:
        return f"모델 표기 차이: 문서에만 {sorted(a - b)}, 기준에만 {sorted(b - a)}"
    x, y = _spec_norm(doc_spec), _spec_norm(master_spec)
    parts = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if op != "equal":
            parts.append(f"문서 '{x[i1:i2][:25]}' / 기준 '{y[j1:j2][:25]}'")
    return "규격 문구 차이(띄어쓰기 무시): " + "; ".join(parts[:3]) + (" …" if len(parts) > 3 else "")


_MAKER_LINE_RE = re.compile(r"^\s*-?\s*(제조사|제작공급사)\s*[:：]")
_SPEC_LEAD_RE = re.compile(r"^\s*(?:[-·•*]\s*|\d{1,2}[).]\s*)?(?:(?:모델명|사양|규격|제조사|제작공급사)\s*[:：]\s*)?")


def spec_plain(spec: str) -> str:
    """규격 비교용 글자: 줄머리의 기호·번호("-", "1)")와 항목 이름("모델명 :", "사양 :", "규격 :")을 뗀다."""
    return "\n".join(_SPEC_LEAD_RE.sub("", ln) for ln in spec.splitlines() if ln.strip(" -"))


def same_spec(doc_spec: str, master_spec: str) -> bool:
    """문서와 기준정보(견적서)의 규격이 같은 내용인가. 같으면 대조는 알리지 않고 반영은 문서 문구를 살린다.

    모델명·제조사 줄을 뺀 본문이 같거나(도구가 붙인 줄은 견적서에 없다), 줄머리 기호와 항목 이름만 다르면 같다. 견적서는
    "-모델명 : BizOne-5200 / - 사양 : 1D&2D(QR)", 문서는 "BizOne-5200 / 1D&2D(QR)"로 적은 것을 다른 규격으로 보고 문서 문구를
    견적서 문구로 바꿨다(2026-11-23 토백이젓갈·해성메탈·광스틸 바코드 스캐너, 광스틸 오토백게이지 "1) 정밀도" / "- 정밀도")."""
    from equipment import spec_core
    if _spec_diff(spec_core(doc_spec), spec_core(master_spec)) is None:
        return True
    plain = lambda s: _spec_norm(spec_plain(s))      # noqa: E731
    no_maker = lambda s: "\n".join(ln for ln in s.splitlines() if not _MAKER_LINE_RE.match(ln))      # noqa: E731
    # 셋 가운데 하나라도 같으면 같은 내용이다. 문서에 도구가 붙인 모델명·제조사 줄이 있어도(견적서에는 없다) 판정이 바뀌지 않아야 한다
    # (광스틸 오토백게이지: 처음 반영은 문서 문구를 살리고 다음 반영은 견적서 문구로 바꿔, 다시 반영할 때마다 달라졌다)
    return (plain(spec_core(doc_spec)) == plain(spec_core(master_spec))
            or plain(doc_spec) == plain(master_spec)
            or plain(no_maker(doc_spec)) == plain(no_maker(master_spec)))


def _formula_findings(section: str, table: Table) -> list[Finding]:
    out = []
    for r in recalc_table(table, apply=False):
        if not r.get("self_ref") and r["shown"] == r["new"]:
            continue          # 보이는 값은 맞고 저장된 이전 결과만 다르다: 문서를 읽는 사람에게는 차이가 아니다(광스틸 2.2 "계", 2026-11-23)
        name = table.cell(r["row"], 0).text.strip()
        want = "자기 칸을 포함한 계산식(순환 참조)" if r.get("self_ref") else r["new"]
        out.append(Finding(section, name, f"계산식 {r['formula']} (r{r['row']}c{r['col']})",
                           r["shown"], want, "계산식"))
    return out


def check_22(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "2.2 도입예정 장비 세부내역"
    t = find_table(doc, "t22")
    if t is None:
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    from table_layout import PAIR, read_22
    lay = read_22(t)                     # 표 구조를 확실히 읽지 못하면 칸 단위 대조를 하지 않는다(거짓 차이 방지)
    if not lay.ok:
        return [Finding(sec, "-", "표 구조", "읽지 못함", lay.reason, "구조")]
    if lay.qty_style != PAIR:
        return _check_22_single(t, lay, prj, doc) + _formula_findings(sec, t)
    top = _header_cols(t, 0)
    proc_row = process_cols(t)
    price_col = next(c for k, c in top.items() if "단가" in k)
    amount_col = next(c for k, c in top.items() if "추정금액" in k)
    out = []
    for p in prj.columns:
        if norm(p) not in proc_row:
            out.append(Finding(sec, "머리글", "공정 열", "없음", p, "불일치"))
    rows = _row_by_name(t, 0, 3, prj)
    rows.pop(norm("계"), None)

    def same(e, r):                       # 단가와 금액이 같으면 이름이 달라도 같은 설비일 수 있다
        price = e.unit_price if e.new_total else 0
        return _num_eq(cell_number(t.cell(r, price_col).text), _written(price, "만원")) and             _num_eq(cell_number(t.cell(r, amount_col).text), _written(e.amount, "만원")) and bool(e.amount)
    matched, found, rows = _match_rows(doc, prj, t, rows, prj.listed_hw, 0, sec, same)
    out += found
    for e in prj.listed_hw:
        r = matched.get(e.id)
        if r is None:
            continue
        price = e.unit_price if e.new_total else 0    # 기존 수량만 있는 설비는 단가 0(sync_22, 2026-11-23 결정)
        checks = [("추정단가(만원)", price_col, _written(price, "만원")),
                  ("추정금액(만원)", amount_col, _written(e.amount, "만원"))]
        for p in prj.columns + ["합계"]:
            c0 = proc_row.get(norm(p))
            if c0 is None:
                continue
            new = e.new_total if p == "합계" else e.qty_new.get(p, 0)
            old = e.existing_total if p == "합계" else e.qty_existing.get(p, 0)
            checks += [(f"{p} 신규", c0, new), (f"{p} 기존", c0 + 1, old)]
        for label, col, want in checks:
            got = t.cell(r, col).text.strip()
            if not _num_eq(cell_number(got), want):
                out.append(Finding(sec, e.name, label, got, _fmt(want), "불일치"))
    for k, r in rows.items():
        out.append(Finding(sec, t.cell(r, 0).text.strip(), "행", "있음", "기준정보에 없음", "문서에만 있음"))
    return out + _formula_findings(sec, t)


def _check_22_single(t, lay, prj: Project, doc=None) -> list[Finding]:
    """한 칸 + 괄호 표기 2.2 표(충남 소기업형, 경기도형) 대조. 공정 칸 "1"은 신규, "(1)"은 기존, "1(2)"는 둘 다.
    공정은 가장 아래 머리글 이름으로, 없으면 머리글 경로 전체로 기준정보 공정과 맞춘다. docs/form_generalization.md 4.1"""
    from table_layout import parse_qty
    sec = "2.2 도입예정 장비 세부내역"
    out = []
    by_path = {norm(v): k for k, v in lay.process_paths.items()}
    cols = {}
    for p in prj.columns:
        k = norm(p) if norm(p) in lay.process_cols else by_path.get(norm(p))
        if k is None:
            out.append(Finding(sec, "머리글", "공정 열", "없음", p, "불일치"))
        else:
            cols[p] = lay.process_cols[k]
    keyer = RowKeys(prj.hw_items).doc_keyer()          # 같은 명칭 설비는 행 순서대로(2026-11-26)
    rows = {keyer(norm(t.cell(r, lay.name_col).text)): r for r in lay.data_rows}

    def same(e, r):
        if lay.price_col is None or lay.amount_col is None:      # 단가·금액 열이 없는 표(경기도형 유형1 공고 양식)
            return False
        price = e.unit_price if e.new_total else 0
        return _num_eq(cell_number(t.cell(r, lay.price_col).text), _written(price, "만원")) and             _num_eq(cell_number(t.cell(r, lay.amount_col).text), _written(e.amount, "만원")) and bool(e.amount)
    matched, found, rows = _match_rows(doc, prj, t, rows, prj.listed_hw, lay.name_col, sec, same)
    out += found
    for e in prj.listed_hw:
        r = matched.get(e.id)
        if r is None:
            continue
        price = e.unit_price if e.new_total else 0
        for label, col, want in (("추정단가(만원)", lay.price_col, _written(price, "만원")),
                                 ("추정금액(만원)", lay.amount_col, _written(e.amount, "만원"))):
            if col is None:
                continue
            got = t.cell(r, col).text.strip()
            if not _num_eq(cell_number(got), want):
                out.append(Finding(sec, e.name, label, got, _fmt(want), "불일치"))
        for p, col in cols.items():
            got = t.cell(r, col).text.strip()
            want = (e.qty_new.get(p, 0), e.qty_existing.get(p, 0))
            if parse_qty(got) != want:
                out.append(Finding(sec, e.name, f"{p} 수량", got, _qty_label(*want), "불일치"))
        totals = {"sum": ("합계", e.new_total + e.existing_total), "new": ("신규", e.new_total),
                  "old": ("기존", e.existing_total)}
        for k, col in lay.total_cols.items():
            label, want = totals[k]
            got = t.cell(r, col).text.strip()
            q = parse_qty(got)
            if (q[0] + q[1] if q else None) != want:
                out.append(Finding(sec, e.name, f"{label} 수량", got, str(want) if want else "", "불일치"))
    for k, r in rows.items():
        out.append(Finding(sec, t.cell(r, lay.name_col).text.strip(), "행", "있음", "기준정보에 없음", "문서에만 있음"))
    return out


def _qty_label(new: int, old: int) -> str:
    from table_layout import qty_label
    return qty_label(new, old)


def check_43(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "4.3 H/W 구입비"
    t = find_table(doc, "t43")
    if t is None:
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    from table_layout import read_cost
    why = read_cost(t)                   # 반영이 쓰지 못하는 표 구성(연차별 표 등)은 행마다 대조하지 않고 한 건으로 알린다(check_22 와 같다)
    if why:
        return [Finding(sec, "-", "표 구조", "읽지 못함", "; ".join(why), "구조")]
    h = _header_cols(t, 0)
    col = {k: next(c for kk, c in h.items() if kk.startswith(k)) for k in ("품명", "규격", "단가", "수량", "소계")}
    group_cols = col["품명"]                         # 구분 열 수(품명 앞의 열)
    unit = form_of(doc).get("units", {}).get("t43", "천원")
    rows = _row_by_name(t, col["품명"], 1, prj, col["규격"])
    out = []
    rk = RowKeys(prj.hw_items)
    owned = {rk.of(e) for e in prj.hw_items if not e.new_total}     # 기존 수량만 있는 설비: 구입비가 아니므로 넣지 않는다(sync_43)
    buy = [e for e in prj.hw_items if e.new_total]

    def same(e, r):
        return _num_eq(cell_number(t.cell(r, col["단가"]).text), _written(e.unit_price, unit)) and             _num_eq(cell_number(t.cell(r, col["소계"]).text), _written(e.amount, unit)) and bool(e.amount)
    matched, found, rows = _match_rows(doc, prj, t, rows, buy, col["품명"], sec, same)
    out += found
    for e in buy:
        r = matched.get(e.id)
        if r is None:
            continue
        for label, key, want in ((f"단가({unit})", "단가", _written(e.unit_price, unit)), ("수량", "수량", e.new_total),
                                 (f"소계({unit})", "소계", _written(e.amount, unit))):
            got = t.cell(r, col[key]).text.strip()
            if not _num_eq(cell_number(got), want):
                out.append(Finding(sec, e.name, label, got, _fmt(want), "불일치"))
        g0, g1 = t.cell(r, 0), t.cell(r, 1)
        doc_group = norm(g0.text)
        # 구분이 두 칸(제조AI특화: "IT 시스템 > 디스플레이")이면 둘째 칸이 하위 구분, 한 칸(충남·경기도형)이면 하위 구분이 없다
        doc_sub = "" if g1.tc is g0.tc or group_cols == 1 else norm(g1.text)
        want_sub = norm(e.subgroup) if group_cols > 1 else ""
        want_group = norm(e.group) if group_cols > 1 or not e.subgroup else norm(e.subgroup)
        from name_match import group_from_doc
        # 구분이 오타 수준으로 다를 때만 알린다. 분류 자체가 다르면 문서의 구분을 따른다(반영도 같다, name_match.group_from_doc)
        if (doc_group != want_group or doc_sub != want_sub) and \
                not group_from_doc(f"{doc_group}/{doc_sub}", f"{want_group}/{want_sub}"):
            out.append(Finding(sec, e.name, "구분", f"{g0.text.strip()}/{doc_sub}", f"{e.group}/{e.subgroup}", "불일치"))
        spec = t.cell(r, col["규격"]).text
        # 기준정보 규격이 비면 문서 규격을 둔다(sync_43). 같은 내용이면(same_spec) 알리지 않는다
        diff = _spec_diff(spec_core(spec), spec_core(e.spec)) if e.spec.strip() and not same_spec(spec, e.spec) else None
        if diff:
            out.append(Finding(sec, e.name, "규격", diff, e.source, "불일치"))
        if e.model and norm(e.model) not in norm(spec):
            out.append(Finding(sec, e.name, "규격(모델명 포함 必)", "모델명 없음", e.model, "규칙"))
        maker = e.maker or (SUPPLIER if e.model.upper().startswith("Q-") else "")
        if maker and norm(maker) not in norm(spec):
            out.append(Finding(sec, e.name, "규격(제조사 포함 必)", "제조사 없음", maker, "규칙"))
        if not norm(spec).strip("-") and not e.model and not maker:
            # 규격 칸 자체가 빈 행: 기준정보에 모델명·제조사가 없으면 위의 두 규칙에 걸리지 않아 알림 없이 지나갔다
            # (2026-12-04 풀잎라인 테스트1 반영 점검의 침지기)
            out.append(Finding(sec, e.name, "규격(모델명·제조사 포함 必)", "빈칸", "규격 있어야 함", "규칙"))
    for k, r in rows.items():
        if k.startswith("합계"):
            continue
        why = "기존 설비(신규 수량 없음)" if k in owned else "기준정보에 없음"
        out.append(Finding(sec, t.cell(r, col["품명"]).text.strip(), "행", "있음", why, "문서에만 있음"))
    total = next((c for c in t.cells() if norm(c.text).startswith("합계")), None)
    if total is not None:
        got = t.cell(total.row, col["소계"]).text.strip()
        if not _num_eq(cell_number(got), _written(prj.hw_total, unit)):
            out.append(Finding(sec, "합계", f"합계({unit})", got, _fmt(_written(prj.hw_total, unit)), "불일치"))
    return out + _formula_findings(sec, t)


def unmanaged_nw_rows(doc: HwpxDoc, prj: Project) -> list[str]:
    """기준정보에 N/W 항목이 없는데 문서의 4.4 N/W 구축비에 있는 행의 품명(없으면 []). 이런 행은 도구가 다루지 않으므로
    반영이 지우지 않고(sync._sync_tables), 대조도 행마다 알리지 않고 한 건으로 알린다."""
    t = find_table(doc, "t44")
    if t is None or prj.nw_items:
        return []
    total = next((c.row for c in t.cells() if norm(c.text).startswith("합계")), t.rows)
    out = []
    for r in range(1, total):
        group, name = norm(t.cell(r, 0).text), t.cell(r, 1).text.strip()
        if group not in ("해당없음", "") and norm(name) not in ("-", "해당없음", ""):
            out.append(" ".join(name.split()))
    return out


def check_44(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "4.4 N/W 구축비"
    t = find_table(doc, "t44")
    if t is None:
        return [] if not prj.nw_items else [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    from table_layout import read_cost
    why = read_cost(t)                   # check_43 과 같다
    if why:
        return [Finding(sec, "-", "표 구조", "읽지 못함", "; ".join(why), "구조")]
    kept = unmanaged_nw_rows(doc, prj)
    if kept:
        return [Finding(sec, ", ".join(kept), "행", "있음", "기준정보에 N/W 항목 없음(반영해도 문서의 행을 그대로 둡니다)", "문서에만 있음")]
    out = []
    unit = form_of(doc).get("units", {}).get("t44", "천원")
    rows = _row_by_name(t, 1, 1)
    for e in prj.nw_items:
        r = rows.pop(norm(e.name), None)
        if r is None:
            out.append(Finding(sec, e.name, "행", "없음", "있어야 함", "문서에 없음"))
            continue
        from name_match import same_label
        if not same_label(t.cell(r, 1).text, e.name):
            out.append(Finding(sec, e.name, "명칭", t.cell(r, 1).text.strip(), e.name, "불일치"))
        for label, col, want in ((f"단가({unit})", 3, _written(e.unit_price, unit)), ("수량", 4, e.new_total),
                                 (f"소계({unit})", 5, _written(e.amount, unit))):
            got = t.cell(r, col).text.strip()
            if not _num_eq(cell_number(got), want):
                out.append(Finding(sec, e.name, label, got, _fmt(want), "불일치"))
    for k, r in rows.items():
        if norm(t.cell(r, 0).text) in ("해당없음", "") or k in ("-", "해당없음"):   # 충남: 구분 "N/W 공사", 품명 "해당 없음"
            continue
        out.append(Finding(sec, t.cell(r, 1).text.strip(), "행", "있음", "기준정보에 없음", "문서에만 있음"))
    total = next((c for c in t.cells() if norm(c.text).startswith("합계")), None)
    if total is not None:
        got = t.cell(total.row, t.cols - 1).text.strip()
        if not _num_eq(cell_number(got), _written(prj.nw_total, unit)):
            out.append(Finding(sec, "합계", f"합계({unit})", got, _fmt(_written(prj.nw_total, unit)), "불일치"))
    return out


def check_16(doc: HwpxDoc, prj: Project) -> list[Finding]:
    """1.6 HW 칸 대조. 별칭·묶은 행(양식 설정)과 이름 후보는 name_match.py. H/W 칸에서 기준정보에 없는데 신규 도입이나 금액이 있는
    행도 알린다(그대로 두면 같은 설비가 두 번 계산될 수 있다, 2026-11-23 담꽃 반영 시험)."""
    from name_match import alias_map, candidate_for, group_map, is_category, remap, same_label
    sec = "1.6 SW·HW 보유현황 (HW 칸)"
    t = find_table(doc, "t16")
    if t is None:
        if "t16" in (form_of(doc).get("absent") or []):      # 이 양식에는 1.6 표가 없다(양식 설정의 absent): 알리지 않는다
            return []
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    h = _header_cols(t, 1)
    new_col = next(c for k, c in h.items() if k.startswith("신규"))
    amt_col = next(c for k, c in h.items() if k.startswith("추정금액"))
    form = form_of(doc)
    rows = _row_by_name(t, 1, 2, prj)
    blk = next((c for c in t.cells() if c.col == 0 and norm(c.text).startswith("설비(H/W)")), None)
    hw_rows = {k: r for k, r in rows.items() if blk is None or blk.row <= r < blk.row + blk.rowspan}
    amap = alias_map(form, prj)
    groups = group_map(form, prj)
    out = []
    in_group = set()
    for g, es in groups.items():                     # 한 행에 여러 설비: 신규 도입 여부와 금액 합으로 대조
        r = hw_rows.get(g)
        if r is None:
            continue
        in_group |= {e.id for e in es}
        name = t.cell(r, 1).text.strip()
        new = any(e.new_total for e in es)
        mark = t.cell(r, new_col).text.strip()
        if new != (mark == "√"):
            out.append(Finding(sec, name, "신규 도입", mark, "√" if new else "", "불일치"))
        amount = sum(e.amount for e in es)
        got = t.cell(r, amt_col).text.strip()
        if not _num_eq(cell_number(got), _written(amount, "백만원")):
            out.append(Finding(sec, name, "추정금액(백만원)", got, _fmt(amount / 1_000_000), "불일치"))
    rk = RowKeys(prj.hw_items)
    masters = {rk.of(e) for e in prj.hw_items}
    loose = {k: r for k, r in hw_rows.items() if k not in masters and k not in amap and k not in groups
             and (t.cell(r, new_col).text.strip() == "√" or cell_number(t.cell(r, amt_col).text))}
    rows = remap(rows, amap)
    used_category = set()
    existing_rows = form.get("t16_existing_rows", True)
    for e in prj.hw_items:
        if e.id in in_group:
            continue
        r = rows.get(rk.of(e))
        if r is None:
            if not e.new_total and not existing_rows:      # 이 양식은 기존 장비 행을 두지 않는다(양식 설정)
                continue
            names = {t.cell(rr, 1).text.strip(): kk for kk, rr in loose.items()}
            cand = candidate_for(e.name, [n for n in names if not is_category(n)], [n for n in names if is_category(n)])
            if cand is None and e.amount:                # 금액이 같은 행(이름이 다른 같은 설비일 수 있다)
                cand = next((n for n, kk in names.items() if not is_category(n)
                             and _num_eq(cell_number(t.cell(loose[kk], amt_col).text), _written(e.amount, "백만원"))), None)
            if cand is not None:
                if is_category(cand):                    # 분류 행은 여러 설비의 후보가 될 수 있다(RFID: 스캐너·프린터)
                    used_category.add(names[cand])
                else:
                    loose.pop(names[cand])
                out.append(Finding(sec, e.name, "명칭", cand,
                                   f"{e.name}(같은 설비라면 양식 설정 aliases, 여러 설비를 묶은 행이면 grouped_rows 에 적으십시오)", "명칭 후보"))
                continue
            out.append(Finding(sec, e.name, "행", "없음", "있어야 함", "문서에 없음"))
            continue
        text = t.cell(r, 1).text.strip()
        if not same_label(text, e.name):
            out.append(Finding(sec, e.name, "명칭", text, e.name, "불일치"))
        mark = t.cell(r, new_col).text.strip()
        if (e.new_total > 0) != (mark == "√"):
            out.append(Finding(sec, e.name, "신규 도입", mark, "√" if e.new_total else "", "불일치"))
        got = t.cell(r, amt_col).text.strip()
        if not _num_eq(cell_number(got), _written(e.amount, "백만원")):
            out.append(Finding(sec, e.name, "추정금액(백만원)", got, _fmt(e.amount / 1_000_000), "불일치"))
    for k, r in loose.items():
        if k in used_category:
            continue
        got = t.cell(r, amt_col).text.strip()
        out.append(Finding(sec, t.cell(r, 1).text.strip(), "행", f"신규 도입·추정금액 {got or '-'}", "기준정보에 없음", "문서에만 있음"))
    return out


def _heading_of(doc: HwpxDoc):
    """문단 -> 바로 앞 제목(표 밖, 번호로 시작하는 문단)."""
    cur, out = "", {}
    head_re = re.compile(r"^\s*(\d+(\.\d+)*\.?\s|□|\[붙임\])")
    for _, p in doc.iter_paragraphs():
        inside = next(p.iterancestors(HP + "tc"), None) is not None
        txt = para_text(p).strip()
        if not inside and head_re.match(txt):
            cur = txt[:30]
        out[p] = cur
    return out


SUPPLIER_WRONG_RE = re.compile(r"(\(주\)|㈜)\s*큐이노텍|큐이노텍\s*(\(주\)|㈜)")


def check_rules(doc: HwpxDoc) -> list[Finding]:
    """작성법 규칙: 공급기업은 '주식회사 큐이노텍'으로 쓴다('(주)큐이노텍', '㈜큐이노텍' 금지)."""
    heads = _heading_of(doc)
    out = []
    for _, p in doc.iter_paragraphs():
        for m in SUPPLIER_WRONG_RE.finditer(para_text(p)):
            out.append(Finding(heads.get(p, "") or "문서 앞부분", "공급기업 표기", "주식회사 큐이노텍 규칙",
                               m.group(), "주식회사 큐이노텍", "규칙"))
    return out


def table_name_notes(doc: HwpxDoc, prj: Project, limit: int = 12) -> list[str]:
    """도구가 쓰지 않는 표(2.7.2·2.7.3 수집 표, 1.4 추진 목표 등)에서 설비명 표기가 기준정보와 다른 칸을 알린다(고치지 않는다).

    표와 범례에 들어간 설비는 같은 설비면 같은 명칭으로 통일한다(2026-11-24 사용자 결정). 도구가 쓰는 표(1.6, 2.2, 4.3, 4.4)는
    대조·반영이 기준정보 표기로 맞추고, 그 밖의 표는 다른 담당자 영역이므로 알리기만 한다. 칸 전체가 설비명인 칸만 본다.
    본문 문장은 표기가 달라도 되므로 보지 않는다."""
    from name_match import same_label
    names = {norm(e.name): e.name for e in prj.equipment}
    owned = [t.tbl for t in (find_table(doc, k) for k in ("t16", "t22", "t43", "t44")) if t is not None]
    heads = _heading_of(doc)
    seen, out = set(), []
    for root in doc.sections.values():
        if any("수정전후대비표" in norm(para_text(p)) for p in root.iter(HP + "p")):
            continue
        for tbl in root.iter(HP + "tbl"):
            if any(tbl is o for o in owned):
                continue
            host = next(tbl.iterancestors(HP + "p"), None)
            sec = heads.get(host) or "문서 앞부분"
            for c in Table(tbl).cells():
                master = names.get(norm(c.text))
                label = " ".join(c.text.split())
                if master is None or same_label(label, master) or (sec, label) in seen:
                    continue
                seen.add((sec, label))
                out.append(f"[명칭] {sec}: 표의 '{label}' 표기가 기준정보 '{master}'와 다릅니다(표와 범례의 설비명은 같은 표기로 통일합니다)")
    if len(out) > limit:
        out = out[:limit] + [f"[명칭] 표기가 다른 표 칸이 {len(out) - limit}곳 더 있습니다"]
    return out


def check_all(doc: HwpxDoc, prj: Project) -> list[Finding]:
    """띄어쓰기만 다른 설비명은 같은 설비로 보며 보고하지 않는다(사용자 결정)."""
    return (check_16(doc, prj) + check_22(doc, prj) + check_43(doc, prj) + check_44(doc, prj)
            + check_rules(doc))


def doc_check(doc: HwpxDoc, prj: Project, project_dir) -> tuple[list[Finding], list[str]]:
    """점검 결과를 (표·작성법 규칙의 Finding, 그 밖의 알림 문장)으로 나눠 돌려준다. 설비 찾기 창이 표 차이를 따로 다룬다.
    알림: 수집 구성이 있으면 구성 자체와 2.7.3·1.4·2.8 대조, 단가 0원 설비, H/W 견적서(엑셀)와 다른 곳,
    도구가 그리지 않은 2.1·범례 그림에 보이지 않는 설비(picture_text, 글자 인식), 문서에만 있는 공정(exchange.process_findings)."""
    from collection import check_collection, check_collection_doc, load_collection
    from equipment import quote_fixes, unassigned_notes, zero_price_notes
    from exchange import process_findings
    from picture_text import picture_findings
    col = load_collection(project_dir)
    return (check_all(doc, prj),
            [f"[수집 구성] {m}" for m in check_collection(prj, col)]
            + [f"[수집 구성] {m}" for m in check_collection_doc(doc, prj, col)]
            + [f"[기준정보] {m}" for m in zero_price_notes(prj) + unassigned_notes(prj)]
            + [f"[견적서] {m}" for m in quote_fixes(project_dir, prj)]
            + picture_findings(doc, prj, project_dir)
            + process_findings(doc, prj)
            + table_name_notes(doc, prj))


def master_findings(prj: Project) -> list[str]:
    """작성 전 양식(양식 초안)의 반영 전 점검: 문서에는 아직 설비 행이 없어 대조할 것이 없으므로, 기준정보만으로 알 수 있는 것을 알린다.
    단가 0원(doc_check 와 같은 알림), 설치 위치를 정하지 않은 수량, 4.3 규격에 쓸 값이 빈 설비(equipment.unassigned_notes·spec_gap_notes).
    회귀(2026-12-04 풀잎라인 테스트1·초안생성 테스트 반영 점검): 작성 전 양식은 점검을 통째로 건너뛰어, 2.2 의 위치 칸 합과 합계가
    어긋나는 설비와 4.3 규격이 빈 설비가 반영 전에 알려지지 않았다."""
    from equipment import spec_gap_notes, unassigned_notes, zero_price_notes
    return [f"[기준정보] {m}" for m in zero_price_notes(prj) + unassigned_notes(prj) + spec_gap_notes(prj)]


def doc_findings(doc: HwpxDoc, prj: Project, project_dir) -> list[str]:
    """명령줄 check 와 화면의 '반영 전 점검'이 함께 쓰는 점검 결과(문장). 내용은 doc_check 와 같다."""
    found, notes = doc_check(doc, prj, project_dir)
    return [str(f) for f in found] + notes
