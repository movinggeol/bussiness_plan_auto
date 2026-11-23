"""설비 마스터와 사업계획서(HWPX)를 대조해 반영되지 않은 곳을 찾는다.

대상(설비 담당 영역): 1.6 SW·HW 보유현황의 HW 칸, 2.2 도입예정 장비 세부내역, 4.3 H/W 구입비.
작성법 규칙(4.3 규격에 모델명 포함, 공급기업은 '주식회사 큐이노텍')도 함께 본다.
설비명은 띄어쓰기를 무시하고 대조하며, 띄어쓰기만 다른 표기는 보고하지 않는다.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from equipment import SUPPLIER, Project, money, spec_core
from form_config import find_table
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
    두 단이면 아래 단(실제 공정)을 읽는다. '신규' 머리글이 없는 표는 둘째 줄(1행)의 글자로 찾는다."""
    cells = table.cells()
    new_cells = [c for c in cells if norm(c.text) == "신규"]
    if not new_cells:
        return _header_cols(table, 1)
    k = min(c.row for c in new_cells)
    out = {}
    for c in (c for c in new_cells if c.row == k):
        above = [h for h in cells if h.row <= k - 1 < h.row + h.rowspan and h.col <= c.col < h.col + h.colspan]
        if above:
            out[norm(max(above, key=lambda h: h.row).text)] = c.col
    return out


def _row_by_name(table: Table, name_col: int, first_row: int) -> dict[str, int]:
    out = {}
    for c in table.cells():
        if c.col == name_col and c.row >= first_row and c.text.strip():
            out[norm(c.text)] = c.row
    return out


def _spec_norm(s: str) -> str:
    """규격 문구 비교용: 띄어쓰기와 줄머리 기호(-)를 무시한다. 모델 코드는 따로 비교한다."""
    return norm(s).replace("-", "")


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


def _formula_findings(section: str, table: Table) -> list[Finding]:
    out = []
    for r in recalc_table(table, apply=False):
        name = table.cell(r["row"], 0).text.strip()
        out.append(Finding(section, name, f"계산식 {r['formula']} (r{r['row']}c{r['col']})",
                           r["shown"], r["new"], "계산식"))
    return out


def check_22(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "2.2 도입예정 장비 세부내역"
    t = find_table(doc, "t22")
    if t is None:
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    from table_layout import read_22
    lay = read_22(t)                     # 표 구조를 확실히 읽지 못하면 칸 단위 대조를 하지 않는다(거짓 차이 방지)
    if not lay.ok:
        return [Finding(sec, "-", "표 구조", "읽지 못함", lay.reason, "구조")]
    top = _header_cols(t, 0)
    proc_row = process_cols(t)
    price_col = next(c for k, c in top.items() if "단가" in k)
    amount_col = next(c for k, c in top.items() if "추정금액" in k)
    out = []
    for p in prj.processes:
        if norm(p) not in proc_row:
            out.append(Finding(sec, "머리글", "공정 열", "없음", p, "불일치"))
    rows = _row_by_name(t, 0, 3)
    rows.pop(norm("계"), None)
    for e in prj.hw_items:
        r = rows.pop(norm(e.name), None)
        if r is None:
            out.append(Finding(sec, e.name, "행", "없음", "있어야 함", "문서에 없음"))
            continue
        price = e.unit_price if e.new_total else 0    # 기존 수량만 있는 설비는 단가 0(sync_22, 2026-11-23 결정)
        checks = [("추정단가(만원)", price_col, _written(price, "만원")),
                  ("추정금액(만원)", amount_col, _written(e.amount, "만원"))]
        for p in prj.processes + ["합계"]:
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
        out.append(Finding(sec, t.cell(r, 0).text.strip(), "행", "있음", "마스터에 없음", "문서에만 있음"))
    return out + _formula_findings(sec, t)


def check_43(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "4.3 H/W 구입비"
    t = find_table(doc, "t43")
    if t is None:
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    h = _header_cols(t, 0)
    col = {k: next(c for kk, c in h.items() if kk.startswith(k)) for k in ("품명", "규격", "단가", "수량", "소계")}
    rows = _row_by_name(t, col["품명"], 1)
    out = []
    owned = {norm(e.name) for e in prj.hw_items if not e.new_total}     # 기존 수량만 있는 설비: 구입비가 아니므로 넣지 않는다(sync_43)
    for e in (e for e in prj.hw_items if e.new_total):
        r = rows.pop(norm(e.name), None)
        if r is None:
            out.append(Finding(sec, e.name, "행", "없음", "있어야 함", "문서에 없음"))
            continue
        for label, key, want in (("단가(천원)", "단가", e.unit_price / 1_000), ("수량", "수량", e.new_total),
                                 ("소계(천원)", "소계", e.amount / 1_000)):
            got = t.cell(r, col[key]).text.strip()
            if not _num_eq(cell_number(got), want):
                out.append(Finding(sec, e.name, label, got, _fmt(want), "불일치"))
        g0, g1 = t.cell(r, 0), t.cell(r, 1)
        doc_group = norm(g0.text)
        doc_sub = "" if g1.tc is g0.tc else norm(g1.text)
        if doc_group != norm(e.group) or doc_sub != norm(e.subgroup):
            out.append(Finding(sec, e.name, "구분", f"{g0.text.strip()}/{doc_sub}", f"{e.group}/{e.subgroup}", "불일치"))
        spec = t.cell(r, col["규격"]).text
        diff = _spec_diff(spec_core(spec), spec_core(e.spec)) if e.spec.strip() else None   # 기준정보 규격이 비면 문서 규격을 둔다(sync_43)
        if diff:
            out.append(Finding(sec, e.name, "규격", diff, e.source, "불일치"))
        if e.model and norm(e.model) not in norm(spec):
            out.append(Finding(sec, e.name, "규격(모델명 포함 必)", "모델명 없음", e.model, "규칙"))
        maker = e.maker or (SUPPLIER if e.model.upper().startswith("Q-") else "")
        if maker and norm(maker) not in norm(spec):
            out.append(Finding(sec, e.name, "규격(제조사 포함 必)", "제조사 없음", maker, "규칙"))
    for k, r in rows.items():
        if k.startswith("합계"):
            continue
        why = "기존 설비(신규 수량 없음)" if k in owned else "마스터에 없음"
        out.append(Finding(sec, t.cell(r, col["품명"]).text.strip(), "행", "있음", why, "문서에만 있음"))
    total = next((c for c in t.cells() if norm(c.text).startswith("합계")), None)
    if total is not None:
        got = t.cell(total.row, col["소계"]).text.strip()
        if not _num_eq(cell_number(got), prj.hw_total / 1_000):
            out.append(Finding(sec, "합계", "합계(천원)", got, _fmt(prj.hw_total / 1_000), "불일치"))
    return out + _formula_findings(sec, t)


def check_44(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "4.4 N/W 구축비"
    t = find_table(doc, "t44")
    if t is None:
        return [] if not prj.nw_items else [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    out = []
    rows = _row_by_name(t, 1, 1)
    for e in prj.nw_items:
        r = rows.pop(norm(e.name), None)
        if r is None:
            out.append(Finding(sec, e.name, "행", "없음", "있어야 함", "문서에 없음"))
            continue
        for label, col, want in (("단가(천원)", 3, e.unit_price / 1_000), ("수량", 4, e.new_total),
                                 ("소계(천원)", 5, e.amount / 1_000)):
            got = t.cell(r, col).text.strip()
            if not _num_eq(cell_number(got), want):
                out.append(Finding(sec, e.name, label, got, _fmt(want), "불일치"))
    for k, r in rows.items():
        if norm(t.cell(r, 0).text) in ("해당없음", "") or k == "-":
            continue
        out.append(Finding(sec, t.cell(r, 1).text.strip(), "행", "있음", "마스터에 없음", "문서에만 있음"))
    total = next((c for c in t.cells() if norm(c.text).startswith("합계")), None)
    if total is not None:
        got = t.cell(total.row, t.cols - 1).text.strip()
        if not _num_eq(cell_number(got), prj.nw_total / 1_000):
            out.append(Finding(sec, "합계", "합계(천원)", got, _fmt(prj.nw_total / 1_000), "불일치"))
    return out


def check_16(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "1.6 SW·HW 보유현황 (HW 칸)"
    t = find_table(doc, "t16")
    if t is None:
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    h = _header_cols(t, 1)
    new_col = next(c for k, c in h.items() if k.startswith("신규"))
    amt_col = next(c for k, c in h.items() if k.startswith("추정금액"))
    rows = _row_by_name(t, 1, 2)
    out = []
    for e in prj.hw_items:
        r = rows.get(norm(e.name))
        if r is None:
            out.append(Finding(sec, e.name, "행", "없음", "있어야 함", "문서에 없음"))
            continue
        mark = t.cell(r, new_col).text.strip()
        if (e.new_total > 0) != (mark == "√"):
            out.append(Finding(sec, e.name, "신규 도입", mark, "√" if e.new_total else "", "불일치"))
        got = t.cell(r, amt_col).text.strip()
        if not _num_eq(cell_number(got), _written(e.amount, "백만원")):
            out.append(Finding(sec, e.name, "추정금액(백만원)", got, _fmt(e.amount / 1_000_000), "불일치"))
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


def check_all(doc: HwpxDoc, prj: Project) -> list[Finding]:
    """띄어쓰기만 다른 설비명은 같은 설비로 보며 보고하지 않는다(사용자 결정)."""
    return (check_16(doc, prj) + check_22(doc, prj) + check_43(doc, prj) + check_44(doc, prj)
            + check_rules(doc))


def doc_check(doc: HwpxDoc, prj: Project, project_dir) -> tuple[list[Finding], list[str]]:
    """점검 결과를 (표·작성법 규칙의 Finding, 그 밖의 알림 문장)으로 나눠 돌려준다. 설비 찾기 창이 표 차이를 따로 다룬다.
    알림: 수집 구성이 있으면 구성 자체와 2.7.3·1.4·2.8 대조, 단가 0원 설비, H/W 견적서(엑셀)와 다른 곳."""
    from collection import check_collection, check_collection_doc, load_collection
    from equipment import quote_fixes, zero_price_notes
    col = load_collection(project_dir)
    return (check_all(doc, prj),
            [f"[수집 구성] {m}" for m in check_collection(prj, col)]
            + [f"[수집 구성] {m}" for m in check_collection_doc(doc, prj, col)]
            + [f"[기준정보] {m}" for m in zero_price_notes(prj)]
            + [f"[견적서] {m}" for m in quote_fixes(project_dir, prj)])


def doc_findings(doc: HwpxDoc, prj: Project, project_dir) -> list[str]:
    """명령줄 check 와 화면의 '반영 전 점검'이 함께 쓰는 점검 결과(문장). 내용은 doc_check 와 같다."""
    found, notes = doc_check(doc, prj, project_dir)
    return [str(f) for f in found] + notes
