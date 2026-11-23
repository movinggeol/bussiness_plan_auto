"""설비 마스터와 사업계획서(HWPX)를 대조해 반영되지 않은 곳을 찾는다.

대상(설비 담당 영역): 1.6 SW·HW 보유현황의 HW 칸, 2.2 도입예정 장비 세부내역, 4.3 H/W 구입비.
작성법 규칙(4.3 규격에 모델명 포함, 공급기업은 '주식회사 큐이노텍')도 함께 본다.
설비명은 띄어쓰기를 무시하고 대조하며, 띄어쓰기만 다른 표기는 보고하지 않는다.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from equipment import SUPPLIER, Project, spec_core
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


def _num_eq(a: float, b: float) -> bool:
    return abs(a - b) < 0.005


def _fmt(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def _header_cols(table: Table, row: int) -> dict[str, int]:
    return {norm(c.text): c.col for c in table.cells() if c.row == row}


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
    t = doc.table_after("도입예정 장비 세부내역")
    if t is None:
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    top = _header_cols(t, 0)
    proc_row = _header_cols(t, 1)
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
        checks = [("추정단가(만원)", price_col, e.unit_price / 10_000),
                  ("추정금액(만원)", amount_col, e.amount / 10_000)]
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
    t = doc.table_after("H/W 구입비(B)")
    if t is None:
        return [Finding(sec, "-", "표", "없음", "있어야 함", "문서에 없음")]
    h = _header_cols(t, 0)
    col = {k: next(c for kk, c in h.items() if kk.startswith(k)) for k in ("품명", "규격", "단가", "수량", "소계")}
    rows = _row_by_name(t, col["품명"], 1)
    out = []
    for e in prj.hw_items:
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
        diff = _spec_diff(spec_core(spec), spec_core(e.spec))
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
        out.append(Finding(sec, t.cell(r, col["품명"]).text.strip(), "행", "있음", "마스터에 없음", "문서에만 있음"))
    total = next((c for c in t.cells() if norm(c.text).startswith("합계")), None)
    if total is not None:
        got = t.cell(total.row, col["소계"]).text.strip()
        if not _num_eq(cell_number(got), prj.hw_total / 1_000):
            out.append(Finding(sec, "합계", "합계(천원)", got, _fmt(prj.hw_total / 1_000), "불일치"))
    return out + _formula_findings(sec, t)


def check_44(doc: HwpxDoc, prj: Project) -> list[Finding]:
    sec = "4.4 N/W 구축비"
    t = doc.table_after("N/W 구축비")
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
    t = doc.table_after("SW, HW 보유현황")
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
        if not _num_eq(cell_number(got), e.amount / 1_000_000):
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
