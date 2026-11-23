"""2.2 도입예정 장비 세부내역 표의 구조 판정과 자기 검증(양식 일반화 2단계의 1단계, docs/form_generalization.md).

대조(checker.check_22)와 반영(sync.sync_22)은 공정마다 '신규·기존' 두 칸이 있는 표(제조AI특화, 정부일반형)를 전제로 읽고 쓴다.
경기도형·충남 소기업형처럼 공정마다 한 칸이고 기존 수량을 "(1)"로 적는 표를 그대로 읽으면 한 칸씩 밀려 거짓 차이를 내고,
반영하면 문서를 망가뜨린다(2026-11-23 시험). 그래서 표를 읽기 전에 구조를 판정하고, 문서 자신의 합계로 읽은 결과를 검증한다.
확실히 읽지 못하면 ok=False 와 이유를 돌려주고, 쓰는 쪽은 칸 단위 대조·반영을 하지 않는다.

2단계(2026-11-23): 한 칸 + 괄호 표기도 읽는다(대조만). 머리글 줄 수는 "구분" 칸의 세로 병합으로, 열의 역할은 가장 아래 머리글
글자(단가·금액·합계·신규·기존, 나머지는 공정)로 정한다. 공정 머리글이 여러 단이면 위 단 글자는 경로로 남긴다. 반영(쓰기)은
두 칸 방식만 한다(unsupported, 결정 4).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from hwpx_doc import Table, cell_number, norm

PAIR = "pair"                    # 공정마다 신규·기존 두 칸(지원)
SINGLE = "single_paren"          # 공정마다 한 칸, 기존 수량은 괄호(대조만 지원, 반영은 5단계)
SINGLE_WRITE_REASON = "공정마다 한 칸이고 기존 수량을 괄호로 적는 양식은 아직 반영하지 않습니다(대조만 합니다)"
QTY_RE = re.compile(r"^(\d+)?\((\d+)\)$|^(\d+)$")


@dataclass
class Layout22:
    qty_style: str
    process_cols: dict[str, int] = field(default_factory=dict)   # 공정(띄어쓰기 무시) -> 열(두 칸 방식은 신규 열, "합계" 포함)
    data_rows: list[int] = field(default_factory=list)           # 설비 행(머리글과 "계" 행 사이)
    problems: list[str] = field(default_factory=list)
    # 한 칸 방식에서 채운다
    name_col: int = 0
    price_col: int | None = None
    amount_col: int | None = None
    total_cols: dict[str, int] = field(default_factory=dict)     # "sum"(신규+기존), "new", "old" 중 문서에 있는 것
    process_paths: dict[str, str] = field(default_factory=dict)  # 공정 -> 머리글 경로("2공장 (기존 구축지) > 압출동 (2공장)")

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def reason(self) -> str:
        return "; ".join(self.problems)


def qty_style(t: Table) -> str:
    """수량 표기 방식. 머리글에 '신규' 칸과 바로 오른쪽 '기존' 칸의 짝이 있으면 PAIR, 없으면 SINGLE."""
    cells = t.cells()
    at = {(c.row, c.col): norm(c.text) for c in cells}
    pairs = [c for c in cells if norm(c.text) == "신규" and at.get((c.row, c.col + 1)) == "기존"]
    return PAIR if pairs else SINGLE


def read_22(t: Table) -> Layout22:
    """2.2 표의 구조를 판정하고 검증한다. 검증: 설비 행마다 공정 칸의 신규·기존 합이 '합계' 신규·기존 칸과 같은가.
    어긋난 행이 설비 행의 절반 이상이면 구조를 잘못 읽은 것으로 본다(몇 행만 어긋나면 문서의 계산 문제로 보고 대조는 한다)."""
    from checker import process_cols
    style = qty_style(t)
    if style != PAIR:
        return _read_single(t)
    cells = t.cells()
    proc = process_cols(t)
    lay = Layout22(style, proc)
    total = proc.get(norm("합계"))
    if total is None:
        lay.problems.append("'합계' 신규·기존 열을 찾지 못했습니다")
        return lay
    first = max((c.row + c.rowspan for c in cells if norm(c.text) == "신규"), default=1)
    end = next((c.row for c in cells if c.col == 0 and norm(c.text) == "계"), max(c.row + c.rowspan for c in cells))
    names = {c.row: c.text.strip() for c in cells if c.col == 0}
    lay.data_rows = [r for r in range(first, end) if names.get(r)]
    procs = [c for k, c in proc.items() if k != norm("합계")]
    bad = []
    for r in lay.data_rows:
        if not (t.cell(r, total).text.strip() or t.cell(r, total + 1).text.strip()):
            continue                     # 합계 칸이 빈 행(공고 양식의 예시 행)은 검증할 수 없다
        num = lambda col: cell_number(t.cell(r, col).text)     # noqa: E731
        if (sum(num(c) for c in procs), sum(num(c + 1) for c in procs)) != (num(total), num(total + 1)):
            bad.append(names[r])
    if bad and len(bad) * 2 >= len(lay.data_rows):
        lay.problems.append(f"설비 행의 공정별 수량 합이 합계 칸과 맞지 않습니다({len(bad)}/{len(lay.data_rows)}행: "
                            f"{', '.join(bad[:3])}{' 외' if len(bad) > 3 else ''}). 표 구조를 잘못 읽었을 수 있습니다")
    return lay


T16_COLUMNS = ("보유", "신규", "기능", "미도입", "추정금액")      # sync_16 이 쓰는 머리글(둘째 줄, 글자 앞부분)


def read_16(t: Table) -> list[str]:
    """1.6 SW·HW 보유현황 표를 반영(sync_16)이 쓸 수 있는지. 문제가 없으면 [], 있으면 이유 목록.
    충남 소기업형은 "보유여부" 대신 "도입여부"라 반영이 오류로 멈췄다(2026-11-23)."""
    head = [norm(c.text) for c in t.cells() if c.row == 1]
    missing = [k for k in T16_COLUMNS if not any(h.startswith(k) for h in head)]
    return [f"1.6 표 머리글에 {', '.join(repr(k) for k in missing)} 열이 없습니다"] if missing else []


def unsupported(doc) -> str:
    """이 문서의 양식이 아직 표 반영을 지원하지 않으면 그 이유(2.2 표 구조를 읽지 못함), 아니면 "".
    지원하지 않는 양식은 1.6·2.2·4.x 표를 쓰지 않는다(docs/form_generalization.md 결정 4)."""
    from form_config import find_table
    t = find_table(doc, "t22")
    if t is None:
        return ""
    lay = read_22(t)
    if not lay.ok:
        return f"이 양식의 2.2 표를 읽지 못합니다({lay.reason})"
    return SINGLE_WRITE_REASON if lay.qty_style != PAIR else ""


def parse_qty(text: str) -> tuple[int, int] | None:
    """한 칸 표기의 (신규, 기존). "" -> (0, 0), "2" -> (2, 0), "(1)" -> (0, 1), "7(3)" -> (7, 3). 읽지 못하면 None."""
    s = "".join((text or "").split())
    if not s:
        return 0, 0
    m = QTY_RE.match(s)
    if not m:
        return None
    if m.group(3) is not None:
        return int(m.group(3)), 0
    return int(m.group(1) or 0), int(m.group(2))


def _covering(cells, row: int, col: int):
    return next((c for c in cells if c.row <= row < c.row + c.rowspan and c.col <= col < c.col + c.colspan), None)


def _read_single(t: Table) -> Layout22:
    """한 칸 + 괄호 표기의 2.2 표(충남 소기업형, 경기도형). 검증: 설비 행마다 공정 칸 신규·기존의 합이 '신규'·'기존' 열과 같고,
    '합계' 열이 있으면 신규+기존과 같은가. 숫자로 읽지 못하는 수량 칸이 있으면 읽지 못한 것으로 본다."""
    cells = t.cells()
    lay = Layout22(SINGLE)
    head = next((c for c in cells if c.row == 0 and c.col == 0 and norm(c.text) == "구분"), None)
    if head is None:
        lay.problems.append("머리글의 '구분' 칸을 찾지 못했습니다")
        return lay
    depth = head.rowspan
    ncols = max(c.col + c.colspan for c in cells)
    for col in range(1, ncols):
        leaf = _covering(cells, depth - 1, col)
        if leaf is None:
            continue
        name = norm(leaf.text)
        path = []
        for r in range(depth):
            h = _covering(cells, r, col)
            if h is not None and (not path or path[-1] is not h):
                path.append(h)
        if "단가" in name:
            lay.price_col = col
        elif "금액" in name:
            lay.amount_col = col
        elif name == "합계":
            lay.total_cols["sum"] = col
        elif name.startswith("신규"):
            lay.total_cols["new"] = col
        elif name.startswith("기존"):
            lay.total_cols["old"] = col
        elif name:
            lay.process_cols[name] = col
            lay.process_paths[name] = " > ".join(" ".join(h.text.split()) for h in path[1:]) or " ".join(leaf.text.split())
    if lay.price_col is None or lay.amount_col is None or not lay.process_cols or not ({"new", "sum"} & set(lay.total_cols)):
        lay.problems.append("단가·금액·공정·신규(또는 합계) 열을 모두 찾지 못했습니다")
        return lay
    end = next((c.row for c in cells if c.col == 0 and norm(c.text) == "계"), max(c.row + c.rowspan for c in cells))
    names = {c.row: c.text.strip() for c in cells if c.col == 0}
    lay.data_rows = [r for r in range(depth, end) if names.get(r)]
    bad, unreadable = [], []
    for r in lay.data_rows:
        qty = [parse_qty(t.cell(r, c).text) for c in lay.process_cols.values()]
        if any(q is None for q in qty):
            unreadable.append(names[r])
            continue
        new, old = sum(q[0] for q in qty), sum(q[1] for q in qty)
        tot = {k: parse_qty(t.cell(r, c).text) for k, c in lay.total_cols.items()}
        want = {"sum": new + old, "new": new, "old": old}
        # 합계·신규·기존 칸: 괄호로 적어도 그 수로 본다("(1)" = 1)
        got = {k: (v[0] + v[1]) if v else None for k, v in tot.items()}
        if any(got[k] is None or (got[k] != want[k] and t.cell(r, lay.total_cols[k]).text.strip()) for k in got) \
                or any(not t.cell(r, lay.total_cols[k]).text.strip() and want[k] for k in got):
            bad.append(names[r])
    if unreadable:
        lay.problems.append(f"수량 칸을 숫자로 읽지 못한 행이 있습니다({', '.join(unreadable[:3])})")
    elif bad and len(bad) * 2 >= len(lay.data_rows):
        lay.problems.append(f"설비 행의 공정별 수량 합이 신규·기존(합계) 칸과 맞지 않습니다({len(bad)}/{len(lay.data_rows)}행: "
                            f"{', '.join(bad[:3])}{' 외' if len(bad) > 3 else ''}). 표 구조를 잘못 읽었을 수 있습니다")
    return lay
