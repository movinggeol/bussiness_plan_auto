"""설비 마스터 기준으로 사업계획서의 설비 영역을 고친다(동기화).

- 2.2 도입예정 장비 세부내역, 4.3 H/W 구입비: 본문 행을 마스터로 다시 만든다(값 변경·추가·삭제를 한 번에 처리).
  4.3 은 구분 병합(자동화 설비 / IT 시스템 > 세부 구분)을 다시 계산한다.
- 1.6 SW·HW 보유현황: 설비 행만 고치거나 추가·삭제한다. 일반 항목 행(제어시스템, 센서류 등)은 건드리지 않는다.
- 4.1 총괄: H/W·N/W 행을 4.3·4.4 합계에 맞추고 계산식을 다시 계산한다. 총사업비 행(현금·현물·정부지원금·합계)은 고정한다
  (2026-11-26 사용자 결정): H/W·N/W 행의 칸(현금·현물·정부지원금)이 바뀐 만큼 S/W 개발비(A) 행의 같은 칸을 반대로 고치고,
  A 의 합계도 그만큼 바꾼다(칸들의 합과 같다). 4.2 할인과 기타(할인)비용(E)은 고치지 않는다. A 의 칸이 0보다 작아져야 하면 0 으로 두고
  총사업비가 바뀐다고 알린다. 총사업비가 비어 있으면(공고 양식에 처음 쓰는 경우) H/W·N/W 행만 채우고 A 는 고치지 않는다.
- 범례 그림을 마스터로 다시 그린다.
- 양식 초안(draft): 2.2 공정 열을 기준정보 공정으로 맞추고(draft.set_processes_22), 1.6 에 기존 설비 행도 넣으며,
  양식 예시 문장은 고치지 않고 알림 하나로 정리한다.
문서에 이미 쓰인 설비명 표기(띄어쓰기)와 같은 내용의 규격 문구는 그대로 둔다. 바꾼 내용은 Change 목록으로 돌려준다.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass

from lxml import etree

from checker import _heading_of, _spec_diff, process_cols, same_spec, unmanaged_nw_rows  # noqa: F401
from equipment import SUPPLIER, _SUPPLIER_VARIANTS, Project, RowKeys, money, spec_core, spec_for_doc, zero_price_notes
from form_config import find_table, form_of, heading
from hwpx_doc import (HP, NS, HwpxDoc, Table, cell_number, delete_row, norm, para_text, recalc_table,
                      set_formula_expr, set_tc_lines)
from legend import apply_legend
from text_sync import build_delta, sync_text

from name_match import (GENERIC_16, alias_map, candidate_for, group_from_doc, group_map, is_category,  # noqa: E402,F401
                        one_edit_apart, same_label, table_label)

# 변경 목록의 절 이름 -> 양식 설정(form_config)에서 그 절 제목을 찾는 이름
SECTION_KEYS = {"1.6 SW·HW 보유현황": "t16", "2.2 도입예정 장비 세부내역": "t22", "4.3 H/W 구입비": "t43",
                "4.4 N/W 구축비": "t44", "4.1 총괄": "t41", "4.2 S/W 개발비": "t42"}


def section_headings(doc: HwpxDoc, changes: list | None = None) -> dict[str, str]:
    """절 이름 -> 문서의 실제 제목 글자(쪽 번호를 찾을 때 쓴다).

    changes 를 주면 본문 문장을 고친 절(절 이름이 곧 제목 앞부분, 예: '□ 유지관리 및 하자보수 대상')도 넣는다.
    """
    out = {}
    for label, key in SECTION_KEYS.items():
        _, p = doc.find_paragraph(heading(doc, key))
        if p is not None:
            out[label] = para_text(p).strip()
    for c in changes or []:
        if c.section not in out and c.section != "문서 앞부분":
            out[c.section] = c.section
    return out


@dataclass
class Change:
    section: str
    item: str
    field: str
    before: str
    after: str

    def __str__(self):
        return f"{self.section} | {self.item} | {self.field}: {self.before!r} -> {self.after!r}"


# ---------- 표 셀 도우미 ----------
def _tc_text(tc) -> str:
    return "\n".join(para_text(p) for p in tc.find("hp:subList", NS).findall("hp:p", NS))


def _set_addr(tc, row: int, col: int | None = None) -> None:
    a = tc.find("hp:cellAddr", NS)
    a.set("rowAddr", str(row))
    if col is not None:
        a.set("colAddr", str(col))


def _set_span(tc, rowspan: int, colspan: int | None = None) -> None:
    s = tc.find("hp:cellSpan", NS)
    s.set("rowSpan", str(rowspan))
    if colspan is not None:
        s.set("colSpan", str(colspan))


def _size(tc) -> tuple[int, int]:
    z = tc.find("hp:cellSz", NS)
    return int(z.get("width")), int(z.get("height"))


def _set_size(tc, width: int | None = None, height: int | None = None) -> None:
    z = tc.find("hp:cellSz", NS)
    if width is not None:
        z.set("width", str(width))
    if height is not None:
        z.set("height", str(height))


def _tr_map(table: Table) -> dict[int, etree._Element]:
    out = {}
    for tr in table.tbl.findall("hp:tr", NS):
        tcs = tr.findall("hp:tc", NS)
        if tcs:
            out[int(tcs[0].find("hp:cellAddr", NS).get("rowAddr"))] = tr
    return out


def _set_tc(tc, lines: list[str] | str) -> None:
    set_tc_lines(tc, [lines] if isinstance(lines, str) else lines)


def _shift_rows_after(table: Table, after_row: int, delta: int) -> None:
    for c in table.cells():
        if c.row > after_row:
            _set_addr(c.tc, c.row + delta)


def _row_summary(row: dict, labels: dict) -> str:
    """추가·삭제된 행의 값 요약(규격·구분 제외). 대비표에 그대로 쓴다."""
    parts = [f"{label} {row[col]}" for col, label in labels.items()
             if label not in ("규격", "구분") and str(row.get(col, "")).strip()]
    return ", ".join(parts) or "있음"


def _diff_rows(section: str, old: dict, new: dict, labels: dict, out: list[Change]) -> None:
    # 변경의 설비 이름은 한 줄로 쓴다. 문서 칸의 줄바꿈("바코드\n스캐너")이 남으면 변경 내역·대비표에서 이름이 두 줄로 갈렸다
    # (화면 반영 확인에서 발견, 2026-11-23). 문서에 쓰는 이름(_name)은 그대로 둔다
    label_of = lambda row: " ".join(row["_name"].split())     # noqa: E731
    for k in old:                                # 문서 순서대로: 삭제 -> 추가 -> 값 변경
        if k not in new:
            out.append(Change(section, label_of(old[k]), "행 삭제", _row_summary(old[k], labels), "없음"))
    for k in new:
        if k not in old:
            out.append(Change(section, label_of(new[k]), "행 추가", "없음", _row_summary(new[k], labels)))
    for k in new:
        if k not in old:
            continue
        if not same_label(old[k]["_name"], new[k]["_name"]):   # 별칭 행, 띄어쓰기가 다른 행을 기준정보 이름으로 고침(name_match)
            out.append(Change(section, label_of(new[k]), "명칭", old[k]["_name"], new[k]["_name"]))
        for col, label in labels.items():
            a, b = old[k].get(col, ""), new[k].get(col, "")
            if norm(a) != norm(b):
                out.append(Change(section, label_of(new[k]), label, a, b))


def _count(n: int) -> str:
    return str(n) if n else ""


def _doc_order(items: list, old: dict, rk: RowKeys | None = None) -> list:
    """표의 행 순서: 문서에 이미 있는 설비는 문서의 행 순서대로, 새 설비는 그 뒤에 기준정보 순서로 둔다. old: {설비 이름 열쇠: 행}(문서 순서).

    행을 기준정보(견적서) 순서로 다시 만들면 값이 그대로인 행도 자리가 바뀌는데 변경 내역에는 나오지 않는다. 상진 V6.0 에 게이트웨이
    모델만 바꿔 반영했더니 2.2·4.3 의 행 순서가 실제 V7.0 과 달라졌다(2026-11-23 재현 시험). 도구가 다루지 않는 것은 바꾸지 않는다."""
    pos = {k: i for i, k in enumerate(old)}
    key = rk.of if rk is not None else (lambda e: norm(e.name))      # noqa: E731  같은 명칭 설비는 RowKeys 의 열쇠(2026-11-26)
    return sorted(items, key=lambda e: pos.get(key(e), len(pos)))      # sorted 는 같은 값끼리의 순서를 지킨다


def _border_sides(doc, tc) -> int:
    """칸의 테두리 모양(borderFill)에서 선이 있는 변의 수(0~4). 모양을 찾지 못하면 4(온전한 것으로 본다)."""
    try:
        hh = NS["hh"]
        bf = next((b for b in doc.header.iter("{%s}borderFill" % hh) if b.get("id") == tc.get("borderFillIDRef")), None)
    except Exception:                          # 문서가 아닌 대역(시험)에서는 머리 정보가 없다
        return 4
    if bf is None:
        return 4
    sides = [bf.find("{%s}%sBorder" % (hh, s)) for s in ("left", "right", "top", "bottom")]
    return sum(1 for s in sides if s is not None and (s.get("type") or "NONE") != "NONE")


def _draft_order(prj: Project) -> list:
    """양식 초안의 2.2 행 순서: 범례 번호 순서(legend.legend_items: 번호를 정한 설비가 먼저, 나머지는 기준정보 순서), 범례에 넣지
    않는 설비는 그 뒤. 실제 사업계획서의 2.2 는 범례 번호 순서로 적는다(상진 V7.0, 2026-11-24 사용자 결정). 번호를 정하지 않았으면
    기준정보 순서와 같다."""
    from legend import legend_items
    first = [e for e in legend_items(prj) if e.cost_type == "HW"]
    ids = {e.id for e in first}
    return first + [e for e in prj.listed_hw if e.id not in ids]


_MAKER_LINE = re.compile(r"^\s*-?\s*(제조사|제작공급사)\s*:")


def _kept_maker(old_spec: str, new_lines: list[str]) -> list[str]:
    """4.3 규격을 견적서 문구로 바꿀 때 이어 쓸 줄: 문서에 있던 제조사·제작공급사 줄(새 문구에 그런 줄이 없을 때만).

    협약변경 견적서에는 제작공급사 줄이 빠진 것이 있어, 그대로 바꾸면 "모델명·제조사 포함 必" 규칙을 지키던 문서가 어기게 된다
    (2026-11-23 상진 게이트웨이 변경: 실제 V7.0 은 "제작공급사 : (주)큐이노텍" 줄을 남겼다). 공급기업 표기는 규칙대로 고친다."""
    if any(_MAKER_LINE.match(ln) for ln in new_lines):
        return []
    return [_SUPPLIER_VARIANTS.sub(SUPPLIER, ln.strip()) for ln in old_spec.splitlines() if _MAKER_LINE.match(ln)]


def _fill_sum_row(t: Table, first: int, n: int) -> None:
    """본문 행(first 부터 n 행) 바로 아래 합계 행에서 계산식이 없는 칸(첫 칸 제외)에 열 합계를 쓴다.

    공고 양식의 합계 행에는 계산식이 없어 비어 있다. 계산식이 있는 칸은 recalc_table 이 채우므로 건드리지 않는다.
    """
    for c in t.cells():
        if c.row != first + n or c.col == 0 or c.colspan != 1 or c.formula is not None:
            continue
        v = sum(cell_number(t.cell(r, c.col).text) for r in range(first, first + n))
        text = f"{v:,.0f}" if v == int(v) else f"{v:,.1f}"
        if c.text.strip() != text:
            _set_tc(c.tc, text)


def _table_size(t: Table) -> tuple[int, int]:
    """표 크기 (행 수, 글 줄 수). 글 줄 수는 행마다 가장 많은 문단 수를 더한 값(행 높이의 어림)."""
    lines: dict[int, int] = {}
    for c in t.cells():
        lines[c.row] = max(lines.get(c.row, 1), len(c.tc.findall(".//hp:p", NS)))
    return t.rows, sum(lines.values())


def _repeat_header(t: Table) -> None:
    """나뉜 표의 다음 쪽에 머리글 줄이 다시 나오게 한다: 첫 줄 칸이 덮는 줄(세로 병합 포함)을 제목 줄(header=1)로 정한다.
    공고 양식의 머리글 칸은 제목 줄 지정이 없어(header=0), 쪽에서 나뉜 2.2 표의 다음 쪽에 머리글 없이 숫자만 나왔다
    (2026-11-25 2027 양식 한글 PDF 확인). 표 속성 repeatHeader 도 켠다. 변경 기록에는 넣지 않는다(내용이 아니다)."""
    cells = t.cells()
    depth = max((c.row + c.rowspan for c in cells if c.row == 0), default=0)
    if not depth or depth >= t.rows:
        return
    t.tbl.set("repeatHeader", "1")
    for c in cells:
        if c.row < depth:
            c.tc.set("header", "1")


def _allow_split(t: Table, sec: str, old: tuple[int, int], changes: list[Change], force: bool = False) -> None:
    """행이나 글 줄이 늘어난 표를 쪽 경계에서 나눌 수 있게 바꾼다. old: 고치기 전 _table_size.

    공고 양식처럼 예시 행이 많은 표는 행 수가 줄어도 규격 글이 길어 표가 더 높아질 수 있다(2026-11-23 담꽃 초안의 4.3 이
    쪽 끝에서 잘렸다). 그래서 행 수와 글 줄 수 가운데 하나라도 늘면 바꾼다.

    '글자처럼 취급'(treatAsChar=1)인 표는 쪽 나눔 설정과 관계없이 나뉘지 않아, 커지면 통째로 다음 쪽으로
    넘어가고 제목만 남은 쪽이 생긴다(풀잎라인 4.3 시험에서 확인). 같은 문서에서 실제로 나뉘는 표의 설정
    (treatAsChar=0, pageBreak=CELL)으로 맞추고, 가로 위치는 가운데로 둔다. 머리글 반복은 문서 설정을 따른다.

    force(양식 초안): 크기와 관계없이 바꾼다. 초안은 예시 행이 많은 양식에서 시작해 행·글 줄 수가 줄어든 것으로 세어지고,
    글 줄 수는 문단 수라 좁은 칸에서 접히는 줄을 세지 못하며, 앞의 예시 그림을 본문 너비로 키워(grow_picture) 표가 아래로
    밀린다. 회귀(2026-11-30 전 영역 기능 시험, 2026·2027 제조AI특화 초안 한글 PDF): 4.3 은 제목만 남은 빈 쪽 다음 쪽에
    쪽 본문을 넘어 그려졌고, 2.2 는 제목만 앞 쪽 끝에 남았다.
    """
    _repeat_header(t)                    # 표가 작아져도 한다(다른 내용이 늘어 표가 쪽 끝에 걸릴 수 있다)
    rows, lines = _table_size(t)
    if not force and rows <= old[0] and lines <= old[1]:
        return
    pos = t.tbl.find("hp:pos", NS)
    before = f"글자처럼 취급={pos.get('treatAsChar')}, 쪽 나눔={t.tbl.get('pageBreak')}"
    if pos.get("treatAsChar") == "1" or t.tbl.get("pageBreak") != "CELL":
        t.tbl.set("pageBreak", "CELL")
        if pos.get("treatAsChar") == "1":
            pos.set("treatAsChar", "0")
            pos.set("horzRelTo", "COLUMN")
            pos.set("horzAlign", "CENTER")
            # 개체와 조판부호(표가 든 문단)를 같은 쪽에 둔다. 끄면 표가 통째로 다음 쪽으로 넘어갈 때 표 뒤의 문단(2.2 의
            # "* 기존장비는 …" 주석)이 앞 쪽에 남아 표보다 먼저 나왔다(2026-11-26 한글 PDF 확인)
            pos.set("holdAnchorAndSO", "1")
        changes.append(Change(sec, "표 속성", "쪽 경계 나눔", before, "글자처럼 취급=0, 쪽 나눔=CELL(셀 단위)"))


# ---------- 2.2 ----------
def _sync_22_single(doc: HwpxDoc, prj: Project, changes: list[Change], t: Table, lay, draft: bool = False):
    """한 칸 + 괄호 표기 2.2 표(충남 소기업형, 경기도형) 반영(양식 일반화 5단계). 공정 칸 신규 2 -> "2", 기존 1 -> "(1)", 둘 다 -> "2(1)".
    "합계"(신규+기존)·"신규 도입"·"기존 활용" 열과 "계" 행도 채운다. 기존 활용 열은 문서의 표기를 따른다(메딕 "(1)", 지디알 "1").
    행은 두 칸 방식처럼 첫 설비 행을 원형으로 다시 만든다. 공정은 이름으로, 없으면 머리글 경로로 맞춘다."""
    from table_layout import qty_label
    sec = "2.2 도입예정 장비 세부내역"
    old_size = _table_size(t)
    cells = t.cells()
    first = lay.header_rows
    # "계" 행과 단가·금액 열은 없을 수 있다(경기도형 유형1 공고 양식, 해성메탈 V4.1). 없으면 설비 행만 다시 만든다
    total_row = next((c.row for c in cells if c.col == 0 and norm(c.text) == "계"), None)
    has_total = total_row is not None
    if not has_total:
        total_row = max(c.row + c.rowspan for c in cells)
    by_path = {norm(v): k for k, v in lay.process_paths.items()}
    proc = {}
    for p in prj.columns:
        k = norm(p) if norm(p) in lay.process_cols else by_path.get(norm(p))
        if k is not None:
            proc[p] = lay.process_cols[k]
    tot = lay.total_cols
    money_cols = {c: label for c, label in ((lay.price_col, "추정단가(만원)"), (lay.amount_col, "추정금액(만원)")) if c is not None}
    labels = {**money_cols,
              **{c: f"{p} 수량" for p, c in proc.items()},
              **{c: {"sum": "합계 수량", "new": "신규 수량", "old": "기존 수량"}[k] for k, c in tot.items()}}
    trs = _tr_map(t)
    old, spelled = {}, {}
    amap = alias_map(form_of(doc), prj)
    rk = RowKeys(prj.hw_items)                       # 같은 명칭 설비는 행 순서대로 짝짓는다(2026-11-26)
    keyer = rk.doc_keyer()
    for r in range(first, total_row):
        row = {c.col: c.text.strip() for c in cells if c.row == r}
        row["_name"] = row.get(0, "")
        k = norm(row["_name"])
        old[keyer(amap.get(k, k))] = row
        if k not in amap:
            spelled[k] = row["_name"]
    paren_old = "old" in tot and any(r.get(tot["old"], "").startswith("(") for r in old.values())
    proto = copy.deepcopy(trs[first])
    for r in range(first, total_row):
        t.tbl.remove(trs[r])
    total_tr = trs[total_row] if has_total else None
    n = len(prj.listed_hw)
    _shift_rows_after(t, total_row - 1, n - (total_row - first))
    new, sums = {}, {c: [0, 0] for c in [*proc.values()]}
    if draft:                                   # 양식 초안: 예시 행의 순서·표기를 따르지 않는다(sync_22)
        spelled = {}
    for i, e in enumerate(_draft_order(prj) if draft else _doc_order(prj.listed_hw, old, rk)):
        tr = copy.deepcopy(proto)
        nt, ot = e.new_total, e.existing_total
        vals = {0: table_label(spelled.get(norm(e.name)), e.name)}
        if lay.price_col is not None:
            vals[lay.price_col] = money(e.unit_price, "만원", 1) if nt else "0"
        if lay.amount_col is not None:
            vals[lay.amount_col] = money(e.amount, "만원", 1)
        for p, c in proc.items():
            q = (e.qty_new.get(p, 0), e.qty_existing.get(p, 0))
            vals[c] = qty_label(*q)
            sums[c][0] += q[0]
            sums[c][1] += q[1]
        if "sum" in tot:
            vals[tot["sum"]] = _count(nt + ot)
        if "new" in tot:
            vals[tot["new"]] = _count(nt)
        if "old" in tot:
            vals[tot["old"]] = (f"({ot})" if paren_old else str(ot)) if ot else ""
        for tc in tr.findall("hp:tc", NS):
            col = int(tc.find("hp:cellAddr", NS).get("colAddr"))
            _set_addr(tc, first + i)
            _set_tc(tc, vals.get(col, ""))
        if total_tr is not None:
            total_tr.addprevious(tr)
        else:
            t.tbl.append(tr)
        new[rk.of(e)] = {**vals, "_name": vals[0]}
    t.tbl.set("rowCnt", str(max(c.row + c.rowspan for c in t.cells())))
    pcols = sorted(proc.values())
    for c in t.cells():
        if has_total and c.row == first + n and c.formula is not None:
            set_formula_expr(c, _sum_above(first, n))
        elif draft and c.formula is not None and c.col == tot.get("sum") and first <= c.row < first + n and pcols \
                and pcols == list(range(pcols[0], pcols[0] + len(pcols))) and pcols[-1] < 26:
            # 양식 초안: 공정 열 수가 바뀌면 양식의 합계 계산식("=SUM(B?:H?)", 공정 7개 기준)이 맞지 않는다. 공정 열 범위로 다시 쓴다
            set_formula_expr(c, f"=SUM({chr(65 + pcols[0])}?:{chr(65 + pcols[-1])}?)")
    recalc_table(t)
    # "계" 행에서 계산식이 없는 칸: 공정 칸은 한 칸 표기로, 합계·신규·기존·단가·금액은 숫자 합으로
    nt_all, ot_all = sum(e.new_total for e in prj.hw_items), sum(e.existing_total for e in prj.hw_items)
    want = {c: qty_label(*s) for c, s in sums.items()}
    if lay.price_col is not None:
        want[lay.price_col] = money(sum(e.unit_price for e in prj.hw_items if e.new_total), "만원", 1)
    if lay.amount_col is not None:
        want[lay.amount_col] = money(sum(e.amount for e in prj.hw_items), "만원", 1)
    if "sum" in tot:
        want[tot["sum"]] = str(nt_all + ot_all)
    if "new" in tot:
        want[tot["new"]] = str(nt_all)
    if "old" in tot:
        want[tot["old"]] = f"({ot_all})" if paren_old and ot_all else str(ot_all)
    for c in t.cells():
        if has_total and c.row == first + n and c.formula is None and c.col in want:
            _set_tc(c.tc, want[c.col])
    _diff_rows(sec, old, new, labels, changes)
    _allow_split(t, sec, old_size, changes, force=draft)
    return old, new, tot.get("new", tot.get("sum"))


def sync_22(doc: HwpxDoc, prj: Project, changes: list[Change], draft: bool = False):
    """draft(양식 초안): 양식의 예시 행은 기준으로 삼지 않는다. 행 순서와 설비명 표기는 기준정보를 따른다(예시 행 "바코드스캐너"가
    기준정보 설비와 이름이 같아 맨 앞에 오고 붙여 쓴 표기가 남았다, 2026-11-23 상진 초안)."""
    sec = "2.2 도입예정 장비 세부내역"
    t = find_table(doc, "t22")
    from table_layout import PAIR, read_22
    lay = read_22(t)
    # 한 칸 + 괄호 표기 양식(5단계). 표기 방식만 보고 고른다: 양식 초안은 공정 열을 바꾼 직후라 예시 행의 합계가 맞지 않아
    # 자기 검증(lay.ok)이 실패하는데, 그때 두 칸 방식으로 쓰면 값이 한 칸씩 밀린다(2026-11-23 충남 양식 초안).
    # 작성된 문서는 읽지 못하면 여기까지 오지 않는다(table_layout.unsupported), 초안은 _sync_tables 가 열 구성을 먼저 확인한다
    if lay.qty_style != PAIR:
        return _sync_22_single(doc, prj, changes, t, lay, draft)
    old_size = _table_size(t)
    cells = t.cells()
    first = max(c.row + c.rowspan for c in cells if c.row == 0)          # 머리글 다음 행
    top = {norm(c.text): c.col for c in cells if c.row == 0}
    proc = process_cols(t)                                              # 공정 이름 -> 신규 열(공정 머리글이 두 단이어도)
    price_col = next(c for k, c in top.items() if "단가" in k)
    amount_col = next(c for k, c in top.items() if "추정금액" in k)
    total_row = next(c.row for c in cells if c.col == 0 and norm(c.text) == "계")
    labels = {price_col: "추정단가(만원)", amount_col: "추정금액(만원)"}
    for p in prj.columns + ["합계"]:
        if norm(p) in proc:
            labels[proc[norm(p)]] = f"{p} 신규"
            labels[proc[norm(p)] + 1] = f"{p} 기존"

    trs = _tr_map(t)
    old, spelled = {}, {}
    amap = alias_map(form_of(doc), prj)
    rk = RowKeys(prj.hw_items)                       # 같은 명칭 설비는 행 순서대로 짝짓는다(2026-11-26)
    keyer = rk.doc_keyer()
    for r in range(first, total_row):
        row = {c.col: c.text.strip() for c in cells if c.row == r}
        row["_name"] = row.get(0, "")
        k = norm(row["_name"])
        old[keyer(amap.get(k, k))] = row
        if k not in amap:                     # 별칭 행은 기준정보 이름으로 고친다(띄어쓰기만 다르면 문서 표기를 둔다)
            spelled[k] = row["_name"]

    proto = copy.deepcopy(trs[first])
    for r in range(first, total_row):
        t.tbl.remove(trs[r])
    total_tr = trs[total_row]
    _shift_rows_after(t, total_row - 1, len(prj.listed_hw) - (total_row - first))

    # 수량이 없는 칸의 표기는 문서를 따른다. 빈 칸으로 두는 문서가 많지만 "0"을 적는 문서도 있다(광스틸 V5.0: 설비를 하나 바꿨는데
    # '0' -> '' 변경이 240건 나왔다, 2026-11-23)
    qty_cols = {c for c0 in proc.values() for c in (c0, c0 + 1)}
    marks = [v for row in old.values() for c, v in row.items() if c in qty_cols and v in ("", "0")]
    zero = "0" if marks and marks.count("0") * 2 > len(marks) else ""
    count = lambda n: str(n) if n else zero      # noqa: E731
    if draft:
        spelled = {}

    new = {}
    for i, e in enumerate(_draft_order(prj) if draft else _doc_order(prj.listed_hw, old, rk)):
        tr = copy.deepcopy(proto)
        has_new = e.new_total > 0
        vals = {0: table_label(spelled.get(norm(e.name)), e.name),
                price_col: money(e.unit_price, "만원", 1) if has_new else "0",
                amount_col: money(e.amount, "만원", 1)}
        for p in prj.columns:
            c0 = proc.get(norm(p))
            if c0 is not None:
                vals[c0], vals[c0 + 1] = count(e.qty_new.get(p, 0)), count(e.qty_existing.get(p, 0))
        c0 = proc.get(norm("합계"))
        if c0 is not None:
            vals[c0], vals[c0 + 1] = count(e.new_total), count(e.existing_total)
        for tc in tr.findall("hp:tc", NS):
            col = int(tc.find("hp:cellAddr", NS).get("colAddr"))
            _set_addr(tc, first + i)
            _set_tc(tc, vals.get(col, ""))
        total_tr.addprevious(tr)
        new[rk.of(e)] = {**vals, "_name": vals[0]}
    n = len(prj.listed_hw)
    t.tbl.set("rowCnt", str(max(c.row + c.rowspan for c in t.cells())))
    for c in t.cells():
        if c.row == first + n and c.formula is not None:
            set_formula_expr(c, _sum_above(first, n))
    recalc_table(t)
    _fill_sum_row(t, first, n)
    _diff_rows(sec, old, new, labels, changes)
    _allow_split(t, sec, old_size, changes, force=draft)
    return old, new, proc.get(norm("합계"))


# ---------- 4.3 ----------
def sync_43(doc: HwpxDoc, prj: Project, changes: list[Change], draft: bool = False):
    """draft(양식 초안): 양식의 예시 행에서 순서·설비명 표기·구분을 가져오지 않는다(sync_22 와 같다)."""
    sec = "4.3 H/W 구입비"
    t = find_table(doc, "t43")
    old_size = _table_size(t)
    cells = t.cells()
    hdr = {norm(c.text): c.col for c in cells if c.row == 0}
    col = {k: next(c for kk, c in hdr.items() if kk.startswith(k)) for k in ("품명", "규격", "단가", "수량", "소계")}
    group_cols = col["품명"]                 # 구분 열 수: 제조AI특화 2(구분 > 세부 구분), 충남·경기도형 1(5단계)
    unit = form_of(doc).get("units", {}).get("t43", "천원")
    first = 1
    total_row = next(c.row for c in cells if norm(c.text).startswith("합계"))
    body = [c for c in cells if first <= c.row < total_row]

    # 원형(서식) 셀: 데이터 열, 2칸 구분(세부 구분 없음), 1칸 구분, 세부 구분
    # 열마다 본뜰 칸: 테두리 선이 가장 온전한 칸(같으면 위 행). 첫 행 칸을 그대로 쓰면, 첫 행의 규격 칸만 테두리 없는 모양인 문서에서
    # (선은 옆·아래 칸의 것) 모든 행의 규격 칸이 테두리 없이 만들어져 행 사이 선이 사라진다(2026-11-24 후암석재 V2.0, 한글 PDF 확인)
    data_proto = {}
    for c in sorted(body, key=lambda c: c.row):
        if c.col >= group_cols and (c.col not in data_proto or _border_sides(doc, c.tc) > _border_sides(doc, data_proto[c.col])):
            data_proto[c.col] = c.tc
    g2 = next((c.tc for c in body if c.col == 0 and c.colspan == 2), None)
    g1 = next((c.tc for c in body if c.col == 0 and c.colspan == 1), None)
    sp = next((c.tc for c in body if c.col == 1), None)
    if g2 is None and g1 is not None:
        g2 = copy.deepcopy(g1)
        _set_size(g2, width=_size(g1)[0] + (_size(sp)[0] if sp is not None else _size(g1)[0]))
    if g1 is None and g2 is not None:
        g1 = copy.deepcopy(g2)
        _set_size(g1, width=_size(g2)[0] // 2)
    if sp is None:
        sp = copy.deepcopy(g1)
        _set_size(sp, width=_size(g2)[0] - _size(g1)[0])
    row_h = _size(data_proto[col["품명"]])[1]

    group_text = {norm(c.text): [ln for ln in c.text.split("\n")] for c in body if c.col == 0}
    sub_text = {norm(c.text): [c.text] for c in body if c.col == 1}
    old, spelled = {}, {}
    amap = alias_map(form_of(doc), prj)
    rk = RowKeys(prj.hw_items)                       # 같은 명칭 설비는 규격 칸의 모델명으로, 없으면 행 순서로 짝짓는다(2026-11-26)
    keyer = rk.doc_keyer()
    for r in range(first, total_row):
        name = t.cell(r, col["품명"]).text.strip()
        g0, g1c = t.cell(r, 0), t.cell(r, 1)
        no_sub = g1c.tc is g0.tc or group_cols == 1
        old[keyer(amap.get(norm(name), norm(name)), t.cell(r, col["규격"]).text)] = {"_name": name, "구분": norm(g0.text) + ("" if no_sub else "/" + norm(g1c.text)),
                                                 "_g": g0.text.strip(), "_s": "" if no_sub else g1c.text.strip(),
                                                 **{k: t.cell(r, c).text for k, c in col.items()}}
        if norm(name) not in amap:
            spelled[norm(name)] = name

    trs = _tr_map(t)
    for r in range(first, total_row):
        t.tbl.remove(trs[r])
    total_tr = trs[total_row]
    items = [e for e in prj.hw_items if e.new_total > 0]
    if draft:
        spelled = {}
    else:
        items = _doc_order(items, old, rk)
    _shift_rows_after(t, total_row - 1, len(items) - (total_row - first))

    # 소계(와 단가) 칸 끝에 단위 글자를 붙인 문서(경기도형 "890,000원")는 그 표기를 따른다
    def tail(key):
        vals = [v[key].strip() for v in old.values() if v.get(key, "").strip()]
        m = [re.search(r"\d\s*(천원|원)$", v) for v in vals]
        return m[0].group(1) if vals and all(m) else ""
    price_tail, sub_tail = tail("단가"), tail("소계")

    # 설비마다 (구분, 세부 구분). 기본은 기준정보이고(구분이 한 칸인 양식은 세부 구분이 있으면 그것을 구분으로 쓴다), 문서에 이미
    # 행이 있고 분류 자체가 다르면 문서의 구분을 따른다(오타 수준의 차이만 기준정보로 고친다, name_match.group_from_doc)
    place = {}
    for e in items:
        mg, ms = (e.group if group_cols > 1 or not e.subgroup else e.subgroup), (e.subgroup if group_cols > 1 else "")
        prev = None if draft else old.get(rk.of(e))
        if prev is not None and group_from_doc(f"{prev['_g']}/{prev['_s']}", f"{mg}/{ms}"):
            mg, ms = prev["_g"], prev["_s"]
        place[e.id] = (mg, ms)
    sub_of = lambda e: norm(place[e.id][1])      # noqa: E731
    # 구분 -> 세부 구분 순서로 묶는다(처음 나온 순서 유지)
    groups: dict[str, list] = {}
    for e in items:
        groups.setdefault(norm(place[e.id][0]), []).append(e)
    for g, es in groups.items():
        order = list(dict.fromkeys(sub_of(e) for e in es))
        groups[g] = sorted(es, key=lambda e: order.index(sub_of(e)))

    new, row = {}, first
    for g, es in groups.items():
        has_sub = group_cols > 1 and any(sub_of(e) for e in es)
        # 문서(양식)에 같은 구분이 설명을 붙여 적혀 있으면("식별시스템 (RFID, 바코드)") 그 표기를 쓴다
        g_lines = group_text.get(g) or next((v for k, v in group_text.items() if k.startswith(g + "(")), [place[es[0].id][0]])
        g_written = norm("".join(g_lines))      # 변경 비교는 실제로 쓴 표기로 한다(아래 new 의 "구분")
        for k, e in enumerate(es):
            tr = etree.Element(HP + "tr")
            if k == 0 and group_cols == 1:
                gtc = copy.deepcopy(g1)
                _set_addr(gtc, row, 0)
                _set_span(gtc, len(es), 1)
                _set_size(gtc, height=row_h * len(es))
                _set_tc(gtc, g_lines)
                tr.append(gtc)
            elif k == 0:
                gtc = copy.deepcopy(g1 if has_sub else g2)
                _set_addr(gtc, row, 0)
                _set_span(gtc, len(es), 1 if has_sub else 2)
                _set_size(gtc, height=row_h * len(es))
                _set_tc(gtc, g_lines)
                tr.append(gtc)
            if has_sub and (k == 0 or sub_of(es[k - 1]) != sub_of(e)):
                run = 1
                while k + run < len(es) and sub_of(es[k + run]) == sub_of(e):
                    run += 1
                stc = copy.deepcopy(sp)
                _set_addr(stc, row, 1)
                _set_span(stc, run, 1)
                _set_size(stc, height=row_h * run)
                _set_tc(stc, sub_text.get(sub_of(e), [place[e.id][1]]))
                tr.append(stc)
            # 핵심 규격이 마스터와 같으면 문서 문구를 살리고 규칙(모델명·제조사·공급기업 표기)만 고친다.
            # 마스터 규격이 비어 있으면(화면에서 규격 없이 넣은 설비) 문서 규격을 지우지 않는다(2026-11-23 담꽃 반영 시험에서 지워짐)
            prev = old.get(rk.of(e))
            if prev is not None and (not e.spec.strip() or same_spec(prev["규격"], e.spec)):
                spec_lines = spec_for_doc(e, base=prev["규격"])
            else:
                spec_lines = spec_for_doc(e)
                if prev is not None:
                    spec_lines = spec_lines + _kept_maker(prev["규격"], spec_lines)
            vals = {col["품명"]: table_label(spelled.get(norm(e.name)), e.name),
                    col["규격"]: spec_lines,
                    col["단가"]: money(e.unit_price, unit, 1) + price_tail,
                    col["수량"]: f"{e.new_total}개",
                    col["소계"]: money(e.amount, unit, 1) + sub_tail}
            for c in sorted(data_proto):
                dtc = copy.deepcopy(data_proto[c])
                _set_addr(dtc, row, c)
                _set_tc(dtc, vals.get(c, ""))
                tr.append(dtc)
            total_tr.addprevious(tr)
            # 구분은 쓴 표기 그대로 적는다. 기준정보 구분(g)으로 적으면, 양식의 설명 붙은 표기("식별시스템 (RFID, 바코드)")를 살려 쓴
            # 행이 다시 반영할 때마다 "구분이 바뀜"으로 나왔다(문서는 그대로인데 변경 2건, 2026-11-25 2027 양식 시험)
            s_written = norm("".join(sub_text.get(sub_of(e), [place[e.id][1]])))
            new[rk.of(e)] = {"_name": vals[col["품명"]],
                                 "구분": g_written + ("/" + s_written if has_sub else ""),
                                 **{k2: "\n".join(v) if isinstance(v := vals[c2], list) else v
                                    for k2, c2 in col.items()}}
            row += 1
    n = len(items)
    t.tbl.set("rowCnt", str(max(c.row + c.rowspan for c in t.cells())))
    for c in t.cells():
        if c.row == first + n and c.formula is not None:
            set_formula_expr(c, _sum_above(first, n))
    recalc_table(t)
    total_cell = t.cell(first + n, t.cols - 1)
    if total_cell is not None and total_cell.formula is None:     # 공고 양식: 합계 칸에 계산식이 없다
        want = money(sum(e.amount for e in items), unit) + unit
        if norm(total_cell.text) != norm(want):
            _set_tc(total_cell.tc, want)
    _diff_rows(sec, old, new, {"구분": "구분", "규격": "규격", "단가": f"단가({unit})", "수량": "수량",
                               "소계": f"소계({unit})"}, changes)
    _allow_split(t, sec, old_size, changes, force=draft)
    return old, new


def _sum_above(first: int, n: int) -> str:
    """합계 행의 계산식: 바로 위 n 행(데이터 행 first..first+n-1, 0부터)의 합. 행이 없으면 0(2026-12-02 전사 점검: 행이 0개면
    "=SUM(?k:?k-1)"이 합계 칸 자신을 더해 이전 합계가 남았고, 한글에서는 순환 계산식이 되었다)."""
    return f"=SUM(?{first + 1}:?{first + n})" if n > 0 else "=0"


# ---------- 1.6 ----------
def _mark_chars(t: Table, cols) -> dict[int, str]:
    """열마다 표에 이미 쓰인 √ 표시의 글자 모양 {열: charPrIDRef}(위에서 처음 만난 것). 그 열에 √ 가 없으면 다른 열의 것을 쓴다.
    회귀(2026-11-30 전 영역 기능 시험, 풀잎라인 1.6 한글 PDF): 도구가 빈 칸에 쓴 √ 는 칸의 보통 글자 모양을 따라, 굵게 쓴 문서의 √ 와
    같은 열 안에서 굵기가 달랐다(새 행, 미도입 -> 신규 도입, 신규 도입 -> 미도입)."""
    found: dict[int, str] = {}
    for c in sorted(t.cells(), key=lambda c: (c.row, c.col)):
        if c.col in cols and c.col not in found and c.text.strip() == "√":
            run = next((r for r in c.tc.iter(HP + "run") if "√" in "".join(x.text or "" for x in r.iter(HP + "t"))), None)
            if run is not None and run.get("charPrIDRef"):
                found[c.col] = run.get("charPrIDRef")
    first = next(iter(found.values()), None)
    return {col: found.get(col, first) for col in cols if found.get(col, first)}


def _set_mark(tc, v: str, marks: dict[int, str], col: int) -> None:
    """칸에 v 를 쓰고, √ 이면 그 열의 √ 글자 모양(_mark_chars)을 쓴다."""
    _set_tc(tc, v)
    if v == "√" and marks.get(col):
        for run in tc.iter(HP + "run"):
            run.set("charPrIDRef", marks[col])


def sync_16(doc: HwpxDoc, prj: Project, changes: list[Change], notes: list[str] | None = None,
            deletable: set[str] | None = None, draft: bool = False) -> None:
    """1.6 SW·HW 보유현황의 설비 행을 마스터에 맞춘다.

    deletable: 지워도 되는 행의 설비명(norm). 주면 그 설비(이 도구가 다루다 마스터에서 지운 설비)의 행만 지우고, 마스터에 없는
    다른 신규 도입 행은 지우지 않고 알린다(도구가 다루지 않는 내용을 없애지 않는다). None 이면 이전처럼 모두 지운다.
    기준정보에 기존 수량만 있는 설비의 신규 도입 행은 보유 O·미도입으로 바꾼다(기준정보에 있으므로 지우거나 알리지 않는다).
    draft(양식 초안): 기존 수량만 있는 설비도 행을 넣고(보유 O, 미도입 √), 새 행은 설비 칸 끝의 '기타' 행 앞에 넣는다.
    양식에 표가 없으면 만들지 않고 알린다.
    """
    sec = "1.6 SW·HW 보유현황"
    notes = notes if notes is not None else []
    t = find_table(doc, "t16")
    if t is None:
        notes.append("[확인 필요] 이 양식에는 1.6 SW·HW 보유현황 표가 없어 고치지 않았습니다")
        return
    old_size = _table_size(t)
    cells = t.cells()
    h = {norm(c.text): c.col for c in cells if c.row == 1}
    from table_layout import col16
    own_col, new_col, imp_col, no_col, amt_col = (col16(h, i) for i in range(5))   # 보유(충남: 도입여부)·신규·기능·미도입·추정금액
    blk = next(c for c in cells if c.col == 0 and norm(c.text).startswith("설비(H/W)"))
    b0, b1 = blk.row, blk.row + blk.rowspan - 1
    marks = _mark_chars(t, (new_col, imp_col, no_col))   # 도구가 쓰는 √ 는 문서의 √ 와 같은 글자 모양으로

    def setv(r, c, v, item, label):
        cell = t.cell(r, c)
        old_v = cell.text.strip()
        if c == amt_col and old_v and v and abs(cell_number(old_v) - cell_number(v)) < 1e-9:
            return            # 값은 같고 표기만 다르면("0.70"과 "0.7") 문서 표기를 둔다(2026-11-23 충남 반영 시험)
        if old_v != v:
            changes.append(Change(sec, item, label, old_v, v))
            _set_mark(cell.tc, v, marks, c)

    form = form_of(doc)
    amap = alias_map(form, prj)                # 별칭: 문서 표기 -> 기준정보 설비(행을 기준정보 이름으로 고친다)
    groups = group_map(form, prj)              # 묶은 행: 한 행에 여러 설비(금액 합만 고친다)
    grouped = {e.id for es in groups.values() for e in es}
    rk = RowKeys(prj.hw_items)                 # 같은 명칭 설비는 행 순서대로 짝짓는다(2026-11-26)
    want = {rk.of(e): e for e in prj.hw_items if e.new_total > 0 and e.id not in grouped}
    owned = {rk.of(e) for e in prj.hw_items if not e.new_total and e.existing_total}   # 기존 수량만 있는 설비
    by_key = {rk.of(e): e for e in prj.hw_items if e.id not in grouped}
    seen = set()
    loose = {}                                 # 기준정보에 없지만 남는 행 중 신규 도입·금액이 있는 행: 이름 -> 금액
    keyer = rk.doc_keyer()
    row_key = {r: keyer(amap.get(norm(t.cell(r, 1).text), norm(t.cell(r, 1).text))) for r in range(b0, b1 + 1)}   # 위에서 아래로
    present = set(row_key.values())
    unmatched = [e for k, e in want.items() if k not in present]       # 문서에 이름이 같은 행이 없는 설비
    for r in range(b1, b0 - 1, -1):            # 아래부터 지워야 행 번호가 흔들리지 않는다
        name = t.cell(r, 1).text.strip()
        k = norm(name)
        if k in groups:
            es = groups[k]
            new = any(e.new_total for e in es)
            setv(r, new_col, "√" if new else "", name, "신규 도입")
            setv(r, amt_col, money(sum(e.amount for e in es), "백만원", 2) if new else "", name, "추정금액(백만원)")
            continue
        if any(k.startswith(norm(g)) for g in GENERIC_16):
            if t.cell(r, new_col).text.strip() == "√" or cell_number(t.cell(r, amt_col).text):
                loose[name] = cell_number(t.cell(r, amt_col).text)
            continue
        k = row_key[r]
        if k not in want and k not in owned and any(one_edit_apart(name, e.name) for e in unmatched):
            loose[name] = cell_number(t.cell(r, amt_col).text)   # 오타 수준으로 같은 이름: 고치지 않고 후보로 둔다
            continue
        m = by_key.get(k)
        if m is not None and not m.new_total and not m.existing_total:
            # 기준정보 설비인데 수량이 모두 0 이 되었다: 이 도구가 넣은 행이므로 지운다(범례·2.2·4.3 과 맞춘다). 전에는 보유 O 나
            # 신규 도입 √ 가 남은 채 "마스터에 없지만 지우지 않았습니다"로 알렸다(2026-11-26 화면 시연)
            delete_row(t, r)
            b1 -= 1
            changes.append(Change(sec, name, "행 삭제", "있음", "없음"))
            continue
        if m is not None and k not in want and not same_label(name, m.name):   # 기존 설비 행도 기준정보 표기로 통일한다
            setv(r, 1, m.name, m.name, "명칭")
            name = m.name
        if k in want:
            e = want[k]
            seen.add(k)
            if not same_label(name, e.name):   # 별칭으로 맞춘 행, 띄어쓰기가 다른 행: 표의 설비명은 기준정보 표기로 통일한다
                setv(r, 1, e.name, e.name, "명칭")
                name = e.name
            setv(r, new_col, "√", name, "신규 도입")
            setv(r, imp_col, "", name, "기능 개선")
            setv(r, no_col, "", name, "미도입")
            setv(r, amt_col, money(e.amount, "백만원", 2), name, "추정금액(백만원)")
        elif t.cell(r, new_col).text.strip() == "√":
            if k in owned and t.cell(r, own_col).text.strip() not in ("O", "○"):
                setv(r, own_col, "O", name, "보유여부")      # 새 행과 같이 보유여부는 기준정보의 기존 수량을 따른다
            if k in owned or t.cell(r, own_col).text.strip() in ("O", "○"):
                setv(r, new_col, "", name, "신규 도입")
                setv(r, no_col, "√", name, "미도입")
                setv(r, amt_col, "", name, "추정금액(백만원)")
            elif deletable is not None and amap.get(norm(name), norm(name)) not in deletable:
                # 지운 설비인지는 설비명으로 본다. 열쇠(k)는 같은 명칭의 둘째 행부터 "명칭#+순번"이라 지운 설비 목록(설비명)과
                # 맞지 않아, 같은 명칭 설비 둘 중 하나를 지우면 그 행이 남았다(2026-12-02 점검)
                notes.append(f"[확인 필요] 1.6 표의 '{name}' 행은 기준정보에 없지만 이 도구가 넣은 행인지 알 수 없어 삭제하지 않았습니다")
                loose[name] = cell_number(t.cell(r, amt_col).text)
            else:
                delete_row(t, r)
                b1 -= 1
                changes.append(Change(sec, name, "행 삭제", "있음", "없음"))
    add = []
    for k, e in want.items():
        if k in seen:
            continue
        # 남은 행이 같은 설비일 수 있으면(오타 수준의 이름, 분류 행과 낱말 공유, 같은 금액) 행을 넣지 않는다. 넣으면 같은 설비가
        # 두 번 계산된다(2026-11-23 담꽃: "테블릿 PC", "RFID(바코드, QR코드)" 행이 있는데 "태블릿 PC", "무선 바코드 스캐너" 행을 넣음)
        cand = candidate_for(e.name, [n for n in loose if not is_category(n)], [n for n in loose if is_category(n)])
        if cand is None and e.amount:
            cand = next((n for n, v in loose.items() if not is_category(n) and abs(v - e.amount / 1_000_000) < 0.005), None)
        if cand is not None:
            notes.append(f"[확인 필요] 1.6 표의 '{cand}' 행이 '{e.name}'과(와) 같은 설비일 수 있어 행을 넣지 않았습니다. 같은 설비라면 "
                         f"양식 설정(form.json)의 aliases 에, 여러 설비를 묶은 행이면 grouped_rows 에 적고 다시 반영하십시오")
            continue
        add.append((e, ("O" if e.existing_total else "X", "√", "", money(e.amount, "백만원", 2))))
    if draft:
        keyer = rk.doc_keyer()
        present = {keyer(norm(t.cell(r, 1).text)) for r in range(b0, b1 + 1)}
        add += [(e, ("O", "", "√", "")) for e in prj.hw_items
                if not e.new_total and e.existing_total and rk.of(e) not in present]
    at = b1 - 1 if draft and b1 > b0 and norm(t.cell(b1, 1).text) == "기타" else b1    # 초안: '기타' 행 앞에 넣는다
    for e, (own, new, no, amt) in add:
        new_cells = {c.col: c for c in t.insert_row_after(at)}
        at += 1
        b1 += 1
        for c, v in ((1, e.name), (own_col, own), (new_col, new), (imp_col, ""), (no_col, no), (amt_col, amt)):
            if c in new_cells:
                _set_mark(new_cells[c].tc, v, marks, c)
        for c, cell in new_cells.items():
            if c not in (0, 1, own_col, new_col, imp_col, no_col, amt_col):
                _set_tc(cell.tc, "")
        changes.append(Change(sec, e.name, "행 추가", "없음", "있음"))
    _allow_split(t, sec, old_size, changes, force=draft)


# ---------- 4.4 ----------
NW_EMPTY = ("해당없음", "-", "-", "-", "0개", "0")


def sync_44(doc: HwpxDoc, prj: Project, changes: list[Change]) -> None:
    """4.4 N/W 구축비: 마스터의 N/W 항목(cost_type='NW')으로 행을 다시 만든다. 없으면 '해당없음' 한 줄.

    원형 행의 구분 칸이 여러 행에 걸친 병합이면(공고 양식의 'N/W 공사') 한 행 크기로 풀고, 같은 구분이 이어지는 행만 다시 합친다.
    """
    sec = "4.4 N/W 구축비"
    t = find_table(doc, "t44")
    if t is None:
        return
    if not prj.nw_items and any(norm(c.text) == "해당없음" for c in t.cells()):
        tot = next((c for c in t.cells() if norm(c.text).startswith("합계")), None)
        last = t.cell(tot.row, t.cols - 1) if tot is not None else None
        if last is not None and not cell_number(last.text):
            return       # 이미 "해당 없음"이고 합계 0: 양식의 행(충남 "N/W 공사 | 해당 없음")을 바꾸지 않는다(5단계)
    old_size = _table_size(t)
    cells = t.cells()
    total_row = next(c.row for c in cells if norm(c.text).startswith("합계"))
    # 금액 단위는 양식 설정을 따른다(2026-12-02 전사 점검: 경기도형처럼 4.4 가 "원" 단위인 양식에 천원으로 써 1000분의 1이 되었다. 4.3 과 같다)
    unit = form_of(doc).get("units", {}).get("t44", "천원")
    labels = {1: "규격", 3: f"단가({unit})", 4: "수량", 5: f"소계({unit})"}
    old = {}
    for r in range(1, total_row):
        row = {c.col: c.text.strip() for c in cells if c.row == r}
        row[1], row[2] = row.get(2, ""), None                   # labels 의 1번 자리에 규격을 둔다
        row["_name"] = t.cell(r, 1).text.strip()
        if norm(t.cell(r, 0).text) != norm(NW_EMPTY[0]):
            old[norm(row["_name"])] = row
    # 단가·소계 칸 끝에 단위 글자를 붙인 문서("890,000원")는 그 표기를 따른다(4.3 의 tail 과 같다)
    def tail(key):
        vals = [v.get(key, "").strip() for v in old.values() if v.get(key, "").strip()]
        m = [re.search(r"\d\s*(천원|원)$", v) for v in vals]
        return m[0].group(1) if vals and all(m) else ""
    price_tail, sub_tail = tail(3), tail(5)
    trs = _tr_map(t)
    proto = copy.deepcopy(trs[1])
    row_h = min(_size(tc)[1] for tc in proto.findall("hp:tc", NS) if tc.find("hp:cellSpan", NS).get("rowSpan") == "1")
    for tc in proto.findall("hp:tc", NS):          # 병합 칸을 한 행 크기로 푼다(그대로 복제하면 칸이 겹쳐 한글이 열지 못한다)
        _set_span(tc, 1)
        _set_size(tc, height=row_h)
    for r in range(1, total_row):
        t.tbl.remove(trs[r])
    items = prj.nw_items
    n = max(len(items), 1)
    _shift_rows_after(t, total_row - 1, n - (total_row - 1))
    new = {}
    rows = [(e.group, e.name, spec_for_doc(e), money(e.unit_price, unit, 1) + price_tail, f"{e.new_total}개",
             money(e.amount, unit, 1) + sub_tail) for e in items] or [NW_EMPTY]
    for i, vals in enumerate(rows):
        tr = copy.deepcopy(proto)
        run = 1                                     # 같은 구분이 이어지는 행 수(첫 행의 구분 칸을 합친다)
        while i + run < len(rows) and norm(rows[i + run][0]) == norm(vals[0]):
            run += 1
        same_as_prev = i > 0 and norm(rows[i - 1][0]) == norm(vals[0])
        for tc in tr.findall("hp:tc", NS):
            col = int(tc.find("hp:cellAddr", NS).get("colAddr"))
            if col == 0 and same_as_prev:
                tr.remove(tc)
                continue
            _set_addr(tc, 1 + i)
            if col == 0 and run > 1:
                _set_span(tc, run)
                _set_size(tc, height=row_h * run)
            _set_tc(tc, vals[col])
        trs[total_row].addprevious(tr)
        if items:
            new[norm(vals[1])] = {"_name": vals[1], 1: "\n".join(vals[2]), 3: vals[3], 4: vals[4], 5: vals[5]}
    t.tbl.set("rowCnt", str(max(c.row + c.rowspan for c in t.cells())))
    total_cell = t.cell(1 + n, t.cols - 1)
    want = money(prj.nw_total, unit) + unit
    _diff_rows(sec, old, new, labels, changes)
    if norm(total_cell.text) != norm(want):
        changes.append(Change(sec, "합계", f"합계({unit})", total_cell.text.strip(), want))
        if total_cell.formula is None:
            _set_tc(total_cell.tc, want)
    for c in t.cells():
        if c.row == 1 + n and c.formula is not None:
            set_formula_expr(c, f"=SUM(?2:?{1 + n})")
    recalc_table(t)
    _allow_split(t, sec, old_size, changes)


# ---------- 4.2 할인 ----------
def _discount_row(doc: HwpxDoc):
    """4.2 표와 할인 행 번호. 양식에 없으면 (None, None). 표 제목(t42)과 할인 행 이름은 양식 설정(form_config)에서 읽는다.
    사업비 요약(budget_summary)에서 읽기만 한다. 할인은 고치지 않는다(2026-11-26 사용자 결정)."""
    form = form_of(doc)
    heads = form["headings"]["t42"]
    for h in heads if isinstance(heads, list) else [heads]:
        t = doc.table_after(h)
        if t is None:
            continue
        row = next((c.row for c in t.cells() if c.col == 0 and norm(c.text) == norm(form["discount_label"])), None)
        if row is not None:
            return t, row
    return None, None




# ---------- 4.1 ----------
FUNDING_ROWS = ("hw", "nw")          # Project.funding 의 행 키: H/W 구입비, N/W 구축비 행
T41_ROWS = {"hw": "H/W구입비", "nw": "N/W구축비"}


def _t41_cols(t) -> tuple:
    """4.1 표의 (정부지원금, 합계, 현금, 현물) 열 번호. 현금·현물 열이 없는 양식은 None."""
    cells = t.cells()
    top = {norm(c.text): c.col for c in cells if c.row == 0}
    sub = {norm(c.text): c.col for c in cells if c.row == 1}
    return top["정부지원금"], top["합계"], sub.get("현금"), sub.get("현물")


def funding_view(doc: HwpxDoc, prj: Project) -> dict:
    """반영 창 3단계의 4.1 재원 칸에 보일 값(2026-11-30 사용자 요청: 지금 H/W 금액과 각 항목의 이전 값을 보이고 금액을 직접 적는다).
    {"hw_total", "nw_total": 지금 기준정보의 합계(원), "saved": prj.funding,
     "before": {"hw"|"nw": {"gov", "cash", "kind", "sum"}}: 문서 4.1 표의 그 행 값(천원, 빈칸은 None. 표나 행이 없으면 키가 없다),
     "cols": 현금·현물 열이 있는지}"""
    out = {"hw_total": prj.hw_total, "nw_total": prj.nw_total, "saved": prj.funding or {}, "before": {}, "cols": False}
    t = find_table(doc, "t41")
    if t is None:
        return out
    try:
        gov_col, sum_col, cash_col, kind_col = _t41_cols(t)
    except KeyError:                       # 정부지원금·합계 머리글이 없는 양식
        return out
    out["cols"] = cash_col is not None and kind_col is not None
    for key, label in T41_ROWS.items():
        row = next((c.row for c in t.cells() if c.col == 0 and norm(c.text).startswith(label)), None)
        if row is None:
            continue
        val = lambda col: (cell_number(t.cell(row, col).text) if col is not None and t.cell(row, col).text.strip() else None)  # noqa: E731
        out["before"][key] = {"gov": val(gov_col), "cash": val(cash_col), "kind": val(kind_col), "sum": val(sum_col)}
    return out


def sync_41(doc: HwpxDoc, prj: Project, changes: list[Change], notes: list[str], keep_nw: bool = False) -> None:
    """keep_nw: N/W 구축비 행을 문서 값 그대로 둔다(기준정보에 N/W 항목이 없어 4.4 를 고치지 않은 경우, checker.unmanaged_nw_rows)."""
    sec = "4.1 총괄"
    t = find_table(doc, "t41")
    cells = t.cells()
    gov_col, sum_col, cash_col, kind_col = _t41_cols(t)
    col_name = {gov_col: "정부지원금", sum_col: "합계", cash_col: "도입기업부담금(현금)", kind_col: "도입기업부담금(현물)"}
    tot_row = next(c.row for c in cells if c.col == 0 and norm(c.text).startswith("총사업비"))
    old_total = t.cell(tot_row, sum_col).text.strip()
    want = money(prj.hw_total, "천원")
    def row_of(key):
        return next((c.row for c in cells if c.col == 0 and norm(c.text).startswith(key)), None)

    fund = {k: v for k, v in (prj.funding or {}).items() if k in FUNDING_ROWS and isinstance(v, dict)}
    if fund and (cash_col is None or kind_col is None):
        notes.append("[확인 필요] 4.1 표에 현금·현물 열이 없어 반영 창에서 적은 재원을 쓰지 못했습니다. 문서의 값을 두고 나머지를 정부지원금으로 썼습니다")
        fund = {}

    def set_row(row, total, f=None):
        """비목 행의 합계를 total(원)로 하고, 정부지원금 = 합계 - 현금 - 현물(문서의 민간부담 값은 그대로 둔다).
        반영 창에서 재원을 적었으면(f: prj.funding 의 그 행, 원) 현금·현물을 적은 값으로 쓰고 나머지를 정부지원금으로 쓴다
        (2026-11-27 시연 회의, 2026-11-30 사용자 요청으로 비율 대신 금액). 설비가 바뀌어 적은 값의 합이 지금 합계와 다르면 알린다."""
        name = t.cell(row, 0).text.strip()
        sets = []
        if f:
            cash, kind = int(f.get("cash", 0)), int(f.get("kind", 0))
            sets += [(cash_col, money(cash, "천원")), (kind_col, money(kind, "천원"))]
            gov = (total - cash - kind) / 1000        # 천원
            from master_edit import funding_total
            if cash + kind + int(f.get("gov", 0)) != funding_total(total):   # 저장 때와 같은 기준(천원 사사오입)으로 견준다
                notes.append(f"[확인 필요] 4.1 {name}: 반영 창에서 적은 재원의 합({money(cash + kind + int(f.get('gov', 0)), '천원')}천원)이 "
                             f"지금 합계({money(total, '천원')}천원)와 달라, 현금·현물은 적은 값으로 두고 나머지를 정부지원금으로 썼습니다")
            if gov < 0:
                notes.append(f"[확인 필요] {name}: 합계 {money(total, '천원')}천원이 반영 창에서 적은 현금·현물보다 작습니다")
                gov = 0
        else:
            private = sum(cell_number(t.cell(row, c).text) for c in (cash_col, kind_col) if c is not None)
            gov = total / 1000 - private
            if gov < 0:
                notes.append(f"[확인 필요] {name}: 합계 {money(total, '천원')}천원이 문서의 도입기업부담금보다 작습니다")
                gov = 0
        for c, v in sets + [(gov_col, money(int(round(gov * 1000)), "천원")), (sum_col, money(total, "천원"))]:
            cell = t.cell(row, c)
            if not (cell.text.strip() or cell_number(v)):
                continue                        # 빈칸이고 값도 0이면 그대로 둔다
            if cell_number(cell.text) != cell_number(v) or not cell.text.strip():
                changes.append(Change(sec, name, col_name[c], cell.text.strip(), v))
                _set_tc(cell.tc, v)

    parts = [c for c in (cash_col, kind_col, gov_col) if c is not None]     # 금액 칸(합계 열 제외)
    def won(row, col):
        return int(round(cell_number(t.cell(row, col).text) * 1000))

    old_totals = {c: t.cell(tot_row, c).text.strip() for c in parts}
    delta = 0                                   # H/W·N/W 합계가 늘어난 금액(원)
    moved = dict.fromkeys(parts, 0)             # H/W·N/W 행의 칸별 변화(원)
    for (key, total), fkey in zip((("H/W구입비", prj.hw_total), ("N/W구축비", prj.nw_total)), FUNDING_ROWS):
        row = row_of(key)
        if row is None or (keep_nw and key == "N/W구축비"):
            continue
        before = {c: won(row, c) for c in parts}
        delta += total - won(row, sum_col)
        set_row(row, total, fund.get(fkey))
        for c in parts:
            moved[c] += won(row, c) - before[c]
    # 총사업비 고정(2026-11-26 사용자 결정, 2026-11-18 결정을 바꿈): 총사업비 행의 현금·현물·정부지원금·합계를 모두 지킨다.
    # H/W·N/W 행의 칸이 바뀐 만큼 S/W 개발비(A) 행의 같은 칸을 반대로 고치고, A 의 합계도 그만큼 바꾼다.
    # 전에는 4.2 할인을 고쳐 A 를 줄였으나 할인(기타(할인)비용)은 고치면 안 된다.
    # 총사업비가 아직 비어 있으면(공고 양식에 처음 쓰는 경우) 지킬 총사업비가 없으므로 조정하지 않는다.
    first_fill = not cell_number(old_total)
    sw_row = row_of("S/W개발비")
    if first_fill:
        pass
    elif any(moved.values()) and sw_row is not None:
        name = t.cell(sw_row, 0).text.strip()
        old_sw = t.cell(sw_row, sum_col).text.strip()
        done, applied = [], 0
        for c in parts:
            if not moved[c]:
                continue
            cell = t.cell(sw_row, c)
            old = won(sw_row, c)
            new = old - moved[c]
            if new < 0:
                notes.append(f"[확인 필요] {name}의 {col_name[c]}이 0보다 작아져야 합니다({money(new, '천원')}천원). "
                             f"0으로 두었으므로 총사업비가 바뀝니다")
                new = 0
            applied += old - new
            v = money(new, "천원")
            if cell_number(cell.text) != cell_number(v):
                changes.append(Change(sec, name, col_name[c], cell.text.strip(), v))
                done.append(f"{col_name[c]} {cell.text.strip() or '0'} -> {v}")
                _set_tc(cell.tc, v)
        # A 합계는 고친 칸의 변화만큼 바꾼다(칸들의 합과 같다). 문서의 칸이 합계와 맞지 않는 경우(칸은 비우고 합계만 적은 문서)에
        # 칸들의 합으로 다시 쓰면 다른 담당자가 적은 합계가 사라진다
        total_cell = t.cell(sw_row, sum_col)
        v = money(won(sw_row, sum_col) - applied, "천원")
        if cell_number(total_cell.text) != cell_number(v):
            changes.append(Change(sec, name, col_name[sum_col], total_cell.text.strip(), v))
            _set_tc(total_cell.tc, v)
        if done:
            notes.append(f"[확인 필요] 총사업비를 유지하려고 4.1 {name} 행을 고쳤습니다({', '.join(done)}, 천원). "
                         f"4.2 S/W 개발비 표와 SW개발비 산출내역서(엑셀)를 합계 {v}천원에 맞춰야 합니다(S/W 담당). "
                         f"4.2 할인과 기타(할인)비용은 고치지 않았습니다")
            _notify_old_amount(doc, t, old_sw, "S/W 개발비", notes)
    elif delta:
        notes.append("[확인 필요] 4.1 표에서 S/W 개발비 행을 찾지 못해 총사업비를 유지하지 못했습니다")
    for r in recalc_table(t):
        changes.append(Change(sec, t.cell(r["row"], 0).text.strip(), col_name.get(r["col"], f"{r['col']}열"),
                              r["shown"], r["new"]))
    new_total = t.cell(tot_row, sum_col).text.strip()
    total_k = cell_number(new_total)
    if not total_k:
        notes.append("[확인 필요] 4.1 총사업비가 비어 있어 H/W 구입비가 총사업비의 절반을 넘는지 확인하지 못했습니다. "
                     "S/W 개발비가 들어간 뒤 다시 반영하면 확인합니다")
    elif prj.hw_total / 1000 > total_k / 2:
        # '[규칙]' 머리말은 화면에서 '그 밖의 알림'으로 묶여 눈에 띄지 않았다(2026-12-02 알림 점검). 작성 규칙 위반이므로 확인 필요로 올린다
        notes.append(f"[확인 필요] 4.1 H/W 구입비 {want}천원이 총사업비 {total_k:,.0f}천원의 절반을 넘습니다"
                     "(작성 규칙: H/W 구입비는 총사업비의 절반 이하)")
    if not first_fill and norm(old_total) != norm(new_total):
        notes.append(f"[확인 필요] 4.1 총사업비가 바뀌었습니다({old_total} → {new_total}). 정부지원금·민간부담 배분은 "
                     "작성 담당과 확인하십시오")
        _notify_old_amount(doc, t, old_total, "총사업비", notes)
    elif not first_fill:                        # 합계는 같아도 칸(현금·현물·정부지원금)이 바뀌었으면 알린다
        moved_tot = [f"{col_name[c]} {old_totals[c]} → {t.cell(tot_row, c).text.strip()}" for c in parts
                     if norm(old_totals[c]) != norm(t.cell(tot_row, c).text.strip())]
        if moved_tot:
            notes.append(f"[확인 필요] 4.1 총사업비의 재원이 바뀌었습니다({', '.join(moved_tot)}). 배분은 작성 담당과 확인하십시오")
    # 총사업비 칸에 계산식이 없는 문서(2027 공고 양식의 4.1 에는 계산식이 없다)는 H/W·N/W 를 고쳐도 총사업비가 다시 계산되지 않는다.
    # 비목 행((A)~(G))의 합과 총사업비가 다르면 알린다. 총사업비 칸은 다른 담당자 영역이라 고치지 않는다(2026-11-25 2027 양식 시험:
    # 할인 행도 없는 문서에서 H/W 가 줄었는데 총사업비가 그대로 남고 "할인 행을 찾지 못했다"는 알림만 나왔다)
    total_cell = t.cell(tot_row, sum_col)
    if total_k and total_cell.formula is None:
        rows = {c.row for c in t.cells() if c.col == 0 and c.row != tot_row and re.search(r"\([A-Z]\)$", norm(c.text))}
        parts = sum(cell_number(t.cell(r, sum_col).text) for r in rows)
        if rows and abs(parts - total_k) >= 1:
            notes.append(f"[확인 필요] 4.1 총괄: 총사업비 칸에 계산식이 없어 다시 계산하지 못했습니다. 비목 합계 {parts:,.0f}천원과 "
                         f"총사업비 {total_k:,.0f}천원이 다릅니다. 총사업비와 S/W 개발비를 확인하십시오")


BUDGET_ROWS = (("H/W구입비", "4.1 H/W 구입비(천원)"), ("N/W구축비", "4.1 N/W 구축비(천원)"), ("S/W개발비", "4.1 S/W 개발비(천원)"),
               ("총사업비", "4.1 총사업비(천원)"))


def budget_summary(doc: HwpxDoc) -> list[tuple[str, str]]:
    """사업비 요약 [(항목, 문서 값)]: 4.1 표의 H/W·N/W·S/W·총사업비 합계 칸과 4.2 할인 금액. 반영 전후 비교에 쓴다.
    표나 행이 없으면 그 항목을 뺀다(작성 전 양식은 빈 값으로 나온다)."""
    out = []
    t = find_table(doc, "t41")
    if t is not None:
        cells = t.cells()
        sum_col = next((c.col for c in cells if c.row == 0 and norm(c.text) == "합계"), None)
        for key, label in BUDGET_ROWS if sum_col is not None else ():
            row = next((c.row for c in cells if c.col == 0 and norm(c.text).startswith(key)), None)
            if row is not None:
                val = t.cell(row, sum_col).text.strip()
                # 값 없이 단위만 적힌 칸("천원", 작성 전 양식의 총사업비)은 빈 값으로 본다. 화면의 사업비 표에 "천원 -> 천원"으로 나왔다
                out.append((label, val if any(ch.isdigit() for ch in val) else ""))
    t, row = _discount_row(doc)
    if t is not None:
        cell = next((c for c in t.cells() if c.row == row and c.col > 0 and cell_number(c.text)), None)
        out.append(("4.2 할인(원)", cell.text.strip() if cell else "0"))
    return out


def _notify_old_amount(doc: HwpxDoc, t41: Table, old: str, label: str, notes: list[str]) -> None:
    """4.1 표 밖에 이전 금액 글자가 남아 있으면 알린다(다른 담당자 영역이므로 고치지 않는다)."""
    old_num = old.replace("천원", "").strip()
    if not cell_number(old_num):
        return
    in_41 = set(t41.tbl.iter(HP + "p"))
    heads = _heading_of(doc)
    hits: dict[str, list[str]] = {}               # 절마다 한 줄로 모은다(2026-12-02 알림 점검: 같은 절의 금액 칸마다 한 줄씩 나왔다)
    for _, p in doc.iter_paragraphs():
        if p not in in_41 and old_num in para_text(p):
            hits.setdefault(heads.get(p) or "문서 앞부분", []).append(para_text(p).strip()[:40])
    for where, texts in hits.items():
        more = f" 외 {len(texts) - 1}곳" if len(texts) > 1 else ""
        notes.append(f"[확인 필요] 이전 {label} '{old_num}'이 남아 있습니다(다른 담당 영역이라 고치지 않았습니다): {where} / "
                     f"{texts[0]!r}{more}")


def _merge_example_rows(changes: list[Change]) -> None:
    """양식 초안: 2.2·4.3·4.4 에서 지운 행(양식 예시 행)을 절마다 한 줄로 묶는다(행마다 적으면 변경 내역이 길어진다).
    다시 반영하는 초안에서는 지운 설비 행일 수 있으므로 지운 행의 이름을 그대로 적는다."""
    names: dict[str, list[str]] = {}
    keep = []
    for c in changes:
        if c.field == "행 삭제" and c.section in ("2.2 도입예정 장비 세부내역", "4.3 H/W 구입비", "4.4 N/W 구축비"):
            names.setdefault(c.section, []).append(c.item or "(빈 행)")
        else:
            keep.append(c)
    changes[:] = keep + [Change(sec, f"{len(v)}행", "행 삭제", ", ".join(v), "없음") for sec, v in names.items()]


PARTS = ("t16", "tables", "legend")     # 문서 반영 항목 가운데 sync_all 이 하는 것(sync_plan.ITEMS 참고)


def _t16_blocked(doc: HwpxDoc, draft: bool = False) -> str:
    """1.6 표를 반영하지 못하는 이유(없으면 ""): 표 반영을 지원하지 않는 양식이거나, 1.6 머리글에 필요한 열이나 설비(H/W) 칸이 없음.
    draft(양식 초안): 2.2 표의 구조는 따지지 않는다(초안은 2.2 를 읽지 못해도 다른 표를 채운다)."""
    from table_layout import read_16, unsupported
    why = "" if draft else unsupported(doc)
    if why:
        return why
    t = find_table(doc, "t16")
    if t is None:
        return ""
    why = read_16(t)
    if not why and not any(c.col == 0 and norm(c.text).startswith("설비(H/W)") for c in t.cells()):
        why = ["1.6 표에 '설비(H/W)' 칸이 없습니다"]
    return "; ".join(why)


_GUARDED = (StopIteration, KeyError, IndexError, AttributeError, TypeError, ValueError)


def _snapshot(doc: HwpxDoc, key: str, changes: list[Change]):
    """표 하나의 지금 모양과 변경 목록의 길이를 남긴다(_guard 가 되돌릴 때 쓴다). 표가 없으면 None."""
    t = find_table(doc, key)
    return None if t is None else (copy.deepcopy(t.tbl), len(changes))


def _guard(doc: HwpxDoc, key: str, label: str, changes: list[Change], notes: list[str], fn, default, snap=None):
    """표 하나를 고친다(fn). 예상하지 못한 표 구성으로 멈추면 그 표를 고치기 전 모양으로 되돌리고, 그 표의 변경 기록을 지우고,
    알린 뒤 default 를 돌려준다. 다른 표는 계속 반영한다.

    새 공고 양식은 표 하나의 구성이 달라 반영 전체가 오류로 멈췄다(2026-11-25 2027 자율형공장 양식: 4.3 에 '합계' 행이 없어
    StopIteration). 반쯤 고친 표가 남지 않게 표를 통째로 되돌린다. snap: 미리 남겨 둔 모양(_snapshot). 없으면 지금 모양을 남긴다."""
    snap = snap or _snapshot(doc, key, changes)
    if snap is None:
        return default
    try:
        return fn()
    except _GUARDED as e:
        t = find_table(doc, key)
        if t is not None:
            t.tbl.getparent().replace(t.tbl, snap[0])
        del changes[snap[1]:]
        why = type(e).__name__ + (f": {e}" if str(e) else "")
        notes.append(f"[확인 필요] {label}: 이 양식의 표 구성을 읽지 못해 반영하지 않았습니다({why}). 표를 고치기 전 모양으로 두었습니다")
        return default


def _sync_tables(doc: HwpxDoc, prj: Project, changes: list[Change], notes: list[str], draft: bool) -> None:
    """2.2·4.3·4.4·4.1 표와 본문 문장. 표를 찾지 못하거나 표 구성이 다르면 멈추지 않고 그 표만 건너뛰고 알린다
    (2026-11-23 다른 양식에서 오류로 멈춤, 2026-11-25 새 공고 양식: 표마다 구성을 먼저 확인하고 _guard 로 감싼다)."""
    from table_layout import read_cost
    s22, s43, s44, s41 = "2.2 도입예정 장비 세부내역", "4.3 H/W 구입비", "4.4 N/W 구축비", "4.1 총괄"
    snap22 = _snapshot(doc, "t22", changes)      # 초안은 공정 열부터 바꾸므로 그 전 모양을 남긴다
    columns_ok = True
    if draft:
        from draft import set_processes_22
        if snap22 is None:
            set_processes_22(doc, prj, changes, notes)           # 표가 없다고 알린다
        else:
            columns_ok = _guard(doc, "t22", s22, changes, notes,
                                lambda: (set_processes_22(doc, prj, changes, notes), True)[1], False, snap22)
    missing = {k: s for k, s in (("t22", s22), ("t43", s43), ("t44", s44), ("t41", s41)) if find_table(doc, k) is None}
    for s in missing.values():
        notes.append(f"[확인 필요] {s}: 문서에서 표를 찾지 못해 반영하지 않았습니다(양식 설정의 절 제목을 확인하십시오)")
    if not columns_ok:                           # 공정 열을 바꾸다 멈춰 표를 되돌렸다: 2.2 는 쓰지 않는다(알림은 _guard 가 남겼다)
        missing.setdefault("t22", s22)
    if draft and "t22" not in missing:          # 초안: 공정·합계 열을 찾지 못하면 2.2 를 쓰지 않는다(예시 행의 합계는 따지지 않는다)
        from table_layout import read_22
        lay = read_22(find_table(doc, "t22"), verify=False)
        if not lay.ok:
            notes.append(f"[확인 필요] {s22}: 이 양식의 표 구조를 읽지 못해 반영하지 않았습니다({lay.reason})")
            missing["t22"] = s22
    for k, s in (("t43", s43), ("t44", s44)):   # 4.3·4.4: 머리글과 합계 행이 반영이 쓰는 구성인지 먼저 본다
        why = read_cost(find_table(doc, k)) if k not in missing else []
        if why:
            notes.append(f"[확인 필요] {s}: 이 양식의 표 구성이 달라 반영하지 않았습니다({'; '.join(why)})")
            missing[k] = s
    old22, new22, total_col = (_guard(doc, "t22", s22, changes, notes, lambda: sync_22(doc, prj, changes, draft), ({}, {}, None), snap22)
                               if "t22" not in missing else ({}, {}, None))
    old43, new43 = (_guard(doc, "t43", s43, changes, notes, lambda: sync_43(doc, prj, changes, draft), ({}, {}))
                    if "t43" not in missing else ({}, {}))
    keep_nw = False
    if "t44" not in missing:
        rows = [] if draft else unmanaged_nw_rows(doc, prj)
        if rows:
            # 기준정보에 N/W 항목이 없는데 문서에는 있다: 도구가 다루지 않는 내용이므로 지우지 않는다. 전에는 행을 지우고 4.1 N/W 를 0 으로
            # 써서 사업비 배분까지 바뀌었다(2026-11-23 광스틸 "OPC UA 랜공사" 3,600천원). 화면에는 아직 N/W 입력이 없다
            keep_nw = True
            notes.append(f"[확인 필요] 4.4 N/W 구축비: 기준정보에 N/W 항목이 없어 문서의 행({', '.join(rows)})과 4.1 N/W 구축비를 "
                         "그대로 두었습니다. 고치려면 기준정보에 N/W 항목을 넣거나(overrides.json 의 network) 한글에서 직접 고치십시오")
        else:
            _guard(doc, "t44", s44, changes, notes, lambda: sync_44(doc, prj, changes), None)
    if "t41" not in missing:
        head41 = {norm(c.text) for c in find_table(doc, "t41").cells() if c.row == 0}
        if {"정부지원금", "합계"} <= head41:
            _guard(doc, "t41", s41, changes, notes, lambda: sync_41(doc, prj, changes, notes, keep_nw=keep_nw), None)
        else:            # 충남·경기도형의 사업비 총괄은 구분·금액·비율 표다(5단계): 총사업비 유지 조정을 하지 않는다
            notes.append(f"[확인 필요] 4.1 총괄(사업비): 이 양식의 표 구성이 달라 반영하지 않았습니다. H/W 구입비 "
                         f"{money(prj.hw_total, '원')}원에 맞춰 사업비 총괄·비율·S/W 개발비를 직접 확인하십시오")
    if draft:
        from draft import plain_written
        plain_written(doc)
        _merge_example_rows(changes)
        notes.append("[확인 필요] 양식 초안: 본문 문장은 양식 예시 그대로 두었습니다. 설비 서술은 작성 담당과 확인하십시오")
    else:
        sync_text(doc, prj, build_delta(old22, new22, total_col, old43, new43), changes, notes, Change)
        from checker import table_name_notes      # 다른 담당자 표의 설비명 표기: 고치지 않고 알린다
        notes += ["[확인 필요] " + m.removeprefix("[명칭] ") for m in table_name_notes(doc, prj)]


def sync_all(doc: HwpxDoc, prj: Project, color: str | None = None, parts=PARTS, legend_found=None,
             deletable_16: set[str] | None = None, draft: bool = False) -> tuple[list[Change], list[str]]:
    """마스터 기준으로 표·문장·범례를 고친다. parts: 할 항목(t16: 1.6 표, tables: 2.2·4.3·4.4·4.1 표와 본문 문장,
    legend: 범례 그림). 문서 반영은 사용자가 작업한 것과 관련된 항목만 고른다(sync_plan).
    legend_found: 미리 정한 범례 그림 자리. deletable_16: sync_16 참고.
    draft: 공고 양식에서 초안을 만든다(2.2 공정 열, 1.6 기존 설비 행). 양식의 본문 문장은 예시이므로 고치지 않는다."""
    changes: list[Change] = []
    notes: list[str] = []
    if "t16" in parts or "tables" in parts:
        notes += [f"[확인 필요] 기준정보: {m}" for m in zero_price_notes(prj)]
    if "t16" in parts:
        why = _t16_blocked(doc, draft)
        if why:
            notes.append(f"[확인 필요] 1.6 SW·HW 보유현황: {why}. 반영하지 않았습니다")
        elif find_table(doc, "t16") is None:
            sync_16(doc, prj, changes, notes, deletable_16, draft=draft)      # 표가 없다고 알린다
        else:
            _guard(doc, "t16", "1.6 SW·HW 보유현황", changes, notes,
                   lambda: sync_16(doc, prj, changes, notes, deletable_16, draft=draft), None)
    if "tables" in parts:
        from table_layout import column_gap, unsupported
        why = "" if draft else unsupported(doc)
        # 작성된 문서의 2.2 수량 열이 기준정보 열과 다르면 쓰지 않는다: 쓰면 문서에만 있는 열의 수량이 알림 없이 지워졌다(2026-12-02 전사 점검,
        # docs/location_table.md 8.5). 초안은 공정 열부터 기준정보로 맞추므로 보지 않는다
        gap = "" if draft or why else column_gap(doc, prj.columns, "공정" if prj.locations is None else "설치 위치")
        if why:
            # 표 반영을 지원하지 않는 양식(2.2 를 읽지 못하거나, 공정마다 한 칸 + 괄호 표기)은 표·본문 문장을 쓰지 않는다. 4.x 표도 같은
            # 양식이라 열 구성이 달라(충남 소기업형 4.1 에 "정부지원금" 열 없음) 쓰면 멈추거나 문서를 망가뜨린다(docs/form_generalization.md, 결정 4)
            notes.append(f"[확인 필요] 2.2 도입예정 장비 세부내역: {why}. 2.2·4.x 표와 본문 문장을 반영하지 않았습니다")
        elif gap:
            notes.append(f"[확인 필요] 2.2 도입예정 장비 세부내역: 2.2·4.x 표와 본문 문장을 반영하지 않았습니다. {gap}")
        else:
            _sync_tables(doc, prj, changes, notes, draft)
    if "legend" in parts:
        ref = apply_legend(doc, prj, color, legend_found, grow=draft)
        notes.append(f"범례 그림을 다시 그렸습니다({ref})")
    return changes, notes
