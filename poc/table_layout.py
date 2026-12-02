"""2.2 도입예정 장비 세부내역 표의 구조 판정과 자기 검증(양식 일반화 2단계의 1단계, docs/form_generalization.md).

대조(checker.check_22)와 반영(sync.sync_22)은 공정마다 '신규·기존' 두 칸이 있는 표(제조AI특화, 정부일반형)를 전제로 읽고 쓴다.
경기도형·충남 소기업형처럼 공정마다 한 칸이고 기존 수량을 "(1)"로 적는 표를 그대로 읽으면 한 칸씩 밀려 거짓 차이를 내고,
반영하면 문서를 망가뜨린다(2026-11-23 시험). 그래서 표를 읽기 전에 구조를 판정하고, 문서 자신의 합계로 읽은 결과를 검증한다.
확실히 읽지 못하면 ok=False 와 이유를 돌려주고, 쓰는 쪽은 칸 단위 대조·반영을 하지 않는다.

2단계(2026-11-23): 한 칸 + 괄호 표기도 읽는다(대조만). 머리글 줄 수는 "구분" 칸의 세로 병합으로, 열의 역할은 가장 아래 머리글
글자(단가·금액·합계·신규·기존, 나머지는 공정)로 정한다. 공정 머리글이 여러 단이면 위 단 글자는 경로로 남긴다.
5단계(2026-11-23): 한 칸 + 괄호 표기도 반영한다(sync._sync_22_single). 반영을 막는 것은 2.2 를 읽지 못할 때(unsupported)와
작성된 문서의 설치 수량 열이 기준정보 열과 다를 때(column_gap, 2026-12-02)다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from hwpx_doc import Table, cell_number, norm

PAIR = "pair"                    # 공정마다 신규·기존 두 칸(지원)
SINGLE = "single_paren"          # 공정마다 한 칸, 기존 수량은 괄호(대조·반영 지원, 반영은 5단계부터)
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
    header_rows: int = 0                                         # 머리글 줄 수(설비 행은 그 다음 줄부터)

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def reason(self) -> str:
        return "; ".join(self.problems)


def _grid(cells) -> dict[tuple[int, int], str]:
    """(행, 열) -> 그 자리를 덮는 칸의 글자. t.cell(행, 열)과 같지만 표 전체 칸을 한 번만 훑는다
    (t.cell 은 부를 때마다 표 전체를 훑어, 큰 문서에서 판정이 몇 초 걸렸다, 2026-11-23)."""
    out = {}
    for c in cells:
        for r in range(c.row, c.row + c.rowspan):
            for k in range(c.col, c.col + c.colspan):
                out[(r, k)] = c.text
    return out


def qty_style(t: Table) -> str:
    """수량 표기 방식. 머리글에 '신규' 칸과 바로 오른쪽 '기존' 칸의 짝이 있으면 PAIR, 없으면 SINGLE."""
    cells = t.cells()
    at = {(c.row, c.col): norm(c.text) for c in cells}
    pairs = [c for c in cells if norm(c.text) == "신규" and at.get((c.row, c.col + 1)) == "기존"]
    return PAIR if pairs else SINGLE


def read_22(t: Table, verify: bool = True) -> Layout22:
    """2.2 표의 구조를 판정하고 검증한다. 검증: 설비 행마다 공정 칸의 신규·기존 합이 '합계' 신규·기존 칸과 같은가.
    어긋난 행이 설비 행의 절반 이상이면 구조를 잘못 읽은 것으로 본다(몇 행만 어긋나면 문서의 계산 문제로 보고 대조는 한다).

    verify=False: 행의 합계 검증을 하지 않고 머리글 구조만 본다. 작성 전 공고 양식의 설비 행은 지울 예시 행이고 값이 서로 맞지 않는
    양식이 있다(2027 구축지원사업 계열: 합계 칸에 예전 표 모양의 계산식 "=SUM(B?:H?)"와 그 결과가 남아 9행 모두 어긋난다,
    2026-11-25). 그런 양식을 '읽지 못함'으로 보면 초안에서 표를 채우지 못한다."""
    from checker import process_cols
    style = qty_style(t)
    if style != PAIR:
        return _read_single(t, verify)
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
    if not procs:
        lay.problems.append("공정 열(신규·기존 두 칸)을 찾지 못했습니다")
        return lay
    if not verify:
        return lay
    grid = _grid(cells)
    bad = []
    for r in lay.data_rows:
        if not (grid.get((r, total), "").strip() or grid.get((r, total + 1), "").strip()):
            continue                     # 합계 칸이 빈 행(공고 양식의 예시 행)은 검증할 수 없다
        num = lambda col: cell_number(grid.get((r, col), ""))     # noqa: E731
        if (sum(num(c) for c in procs), sum(num(c + 1) for c in procs)) != (num(total), num(total + 1)):
            bad.append(names[r])
    if bad and len(bad) * 2 >= len(lay.data_rows):
        lay.problems.append(f"설비 행의 공정별 수량 합이 합계 칸과 맞지 않습니다({len(bad)}/{len(lay.data_rows)}행: "
                            f"{', '.join(bad[:3])}{' 외' if len(bad) > 3 else ''}). 표 구조를 잘못 읽었을 수 있습니다")
    return lay


# sync_16 이 쓰는 머리글(둘째 줄, 글자 앞부분). 충남 소기업형은 "보유여부" 대신 "도입여부"다(5단계에서 같은 열로 본다)
T16_COLUMNS = (("보유", "도입여부"), ("신규",), ("기능",), ("미도입",), ("추정금액",))


def col16(head: dict[str, int], role: int) -> int:
    """1.6 머리글({norm(글자): 열})에서 T16_COLUMNS[role] 열."""
    return next(c for k, c in head.items() if k.startswith(T16_COLUMNS[role]))


def read_16(t: Table) -> list[str]:
    """1.6 SW·HW 보유현황 표를 반영(sync_16)이 쓸 수 있는지. 문제가 없으면 [], 있으면 이유 목록.
    충남 소기업형은 "보유여부" 대신 "도입여부"라 반영이 오류로 멈췄다(2026-11-23)."""
    head = [norm(c.text) for c in t.cells() if c.row == 1]
    missing = [ks[0] for ks in T16_COLUMNS if not any(h.startswith(ks) for h in head)]
    return [f"1.6 표 머리글에 {', '.join(repr(k) for k in missing)} 열이 없습니다"] if missing else []


def read_cost(t: Table) -> list[str]:
    """4.3 H/W 구입비·4.4 N/W 구축비 표를 반영(sync_43, sync_44)이 쓸 수 있는지. 문제가 없으면 [], 있으면 이유 목록.
    반영은 첫 줄 머리글의 품명·규격·단가·수량·소계 열과, 첫 칸이 '합계'인 합계 행을 쓴다. 연차별 표(2027 자율형공장: 첫 열이 연차,
    "(1차년) 합계" 행)는 이 구성이 아니어서, 확인 없이 쓰면 오류로 멈췄다(2026-11-25)."""
    cells = t.cells()
    head = [norm(c.text) for c in cells if c.row == 0]
    out = []
    need = [k for k in ("품명", "규격", "단가", "수량", "소계") if not any(h.startswith(k) for h in head)]
    if need:
        out.append(f"머리글에 {', '.join(need)} 열이 없습니다")
    elif any(h.startswith("연차") for h in head):
        out.append("연차별 표입니다(첫 열이 연차)")
    if not any(c.col == 0 and norm(c.text).startswith("합계") for c in cells):
        out.append("첫 칸이 '합계'인 합계 행이 없습니다")
    return out


def unsupported(doc) -> str:
    """이 문서의 양식이 아직 표 반영을 지원하지 않으면 그 이유(2.2 표 구조를 읽지 못함), 아니면 "".
    지원하지 않는 양식은 1.6·2.2·4.x 표를 쓰지 않는다(docs/form_generalization.md 결정 4).
    작성 전 공고 양식은 설비 행(예시 행)의 합계를 검증하지 않고 머리글 구조만 본다(read_22 의 verify)."""
    from draft import is_blank_form
    from form_config import find_table
    t = find_table(doc, "t22")
    if t is None:
        return ""
    lay = read_22(t, verify=not is_blank_form(doc))
    if not lay.ok:
        return f"이 양식의 2.2 표를 읽지 못합니다({lay.reason})"
    return ""                                     # 5단계(2026-11-23): 한 칸 + 괄호 표기 양식도 반영한다


def column_gap(doc, columns: list[str], kind: str = "설치 위치") -> str:
    """작성된 문서의 2.2 설치 수량 열이 기준정보 열(columns, Project.columns)과 다르면 그 내용과 할 일, 같으면 "".
    kind: 열의 종류("설치 위치", 설치 위치를 정하지 않은 고객사는 "공정").

    반영은 기준정보 열만 쓴다. 그래서 문서에만 있는 열의 수량은 지워지고 기준정보에만 있는 열의 수량은 빠지는데, 반영 결과에도 나오지
    않았다(2026-12-02 전사 점검: 설치 위치를 정한 풀잎라인을 공정 열 문서 v5 에 반영하자 '침지' 열 수량이 알림 없이 지워졌다).
    열을 바꿔 쓰지 않고 표 반영을 막는다(docs/location_table.md 8.5). 열 맞추기는 반영과 같다: 이름(띄어쓰기 무시), 한 칸 방식은
    머리글 경로도 본다(sync.sync_22·_sync_22_single). 표 구조를 읽지 못하면 unsupported 가 막으므로 여기서는 "" 이다."""
    from form_config import find_table
    t = find_table(doc, "t22")
    if t is None:
        return ""
    lay = read_22(t, verify=False)
    if not lay.process_cols:
        return ""
    by_path = {norm(v): k for k, v in lay.process_paths.items()}
    used, only_master = set(), []
    for p in columns:
        k = norm(p) if norm(p) in lay.process_cols else by_path.get(norm(p))
        if k is None:
            only_master.append(p)
        else:
            used.add(k)
    top = min(lay.data_rows, default=None)
    shown = {norm(c.text): c.text.strip() for c in t.cells() if top is None or c.row < top}   # 머리글의 띄어쓰기대로 보인다
    only_doc = [shown.get(k, k) for k in lay.process_cols if k != norm("합계") and k not in used]
    if not only_doc and not only_master:
        return ""
    parts = ([f"문서에만 있음: {', '.join(only_doc)}"] if only_doc else []) + \
            ([f"기준정보에만 있음: {', '.join(only_master)}"] if only_master else [])
    wa, na = ("와", "나") if kind == "설치 위치" else ("과", "이나")
    return (f"2.2 설치 수량 열이 기준정보의 {kind}{wa} 다릅니다({' / '.join(parts)}). "
            f"기준정보의 {kind}{na} 문서의 2.2 머리글을 맞춘 뒤 반영하십시오")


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


def _read_single(t: Table, verify: bool = True) -> Layout22:
    """한 칸 + 괄호 표기의 2.2 표(충남 소기업형, 경기도형). 검증: 설비 행마다 공정 칸 신규·기존의 합이 '신규'·'기존' 열과 같고,
    '합계' 열이 있으면 신규+기존과 같은가. 숫자로 읽지 못하는 수량 칸이 있으면 읽지 못한 것으로 본다.
    verify=False 면 행 검증을 하지 않는다(작성 전 양식의 예시 행, read_22 참고)."""
    cells = t.cells()
    lay = Layout22(SINGLE)
    head = next((c for c in cells if c.row == 0 and c.col == 0 and norm(c.text) == "구분"), None)
    if head is None:
        lay.problems.append("머리글의 '구분' 칸을 찾지 못했습니다")
        return lay
    depth = head.rowspan
    lay.header_rows = depth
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
        elif name in ("합계", "소요량"):          # 경기도형 공고 양식: "합계" 아래 "소요량 | 기존 활용 | 신규 도입"
            lay.total_cols["sum"] = col
        elif name.startswith("신규"):
            lay.total_cols["new"] = col
        elif name.startswith("기존"):
            lay.total_cols["old"] = col
        elif name:
            lay.process_cols[name] = col
            lay.process_paths[name] = " > ".join(" ".join(h.text.split()) for h in path[1:]) or " ".join(leaf.text.split())
    # 단가·금액 열은 없어도 된다(경기도형 유형1 공고 양식과 해성메탈 V4.1 의 2.2 는 수량만 적는다, 2026-11-23). 있으면 대조·반영한다
    if not lay.process_cols or not ({"new", "sum"} & set(lay.total_cols)):
        lay.problems.append("공정·신규(또는 합계) 열을 찾지 못했습니다")
        return lay
    end = next((c.row for c in cells if c.col == 0 and norm(c.text) == "계"), max(c.row + c.rowspan for c in cells))
    names = {c.row: c.text.strip() for c in cells if c.col == 0}
    lay.data_rows = [r for r in range(depth, end) if names.get(r)]
    if not verify:
        return lay
    bad, unreadable = [], []
    grid = _grid(cells)
    for r in lay.data_rows:
        qty = [parse_qty(grid.get((r, c), "")) for c in lay.process_cols.values()]
        if any(q is None for q in qty):
            unreadable.append(names[r])
            continue
        new, old = sum(q[0] for q in qty), sum(q[1] for q in qty)
        want = {"sum": new + old, "new": new, "old": old}
        for k, c in lay.total_cols.items():
            q = parse_qty(grid.get((r, c), ""))
            # 합계·신규·기존 칸: 괄호로 적어도 그 수로 본다("(1)" = 1). 빈 칸은 0
            if q is None or q[0] + q[1] != want[k]:
                bad.append(names[r])
                break
    if unreadable:
        lay.problems.append(f"수량 칸을 숫자로 읽지 못한 행이 있습니다({', '.join(unreadable[:3])})")
    elif bad and len(bad) * 2 >= len(lay.data_rows):
        lay.problems.append(f"설비 행의 공정별 수량 합이 신규·기존(합계) 칸과 맞지 않습니다({len(bad)}/{len(lay.data_rows)}행: "
                            f"{', '.join(bad[:3])}{' 외' if len(bad) > 3 else ''}). 표 구조를 잘못 읽었을 수 있습니다")
    return lay


def qty_label(new: int, old: int) -> str:
    """한 칸 표기: 신규 2 -> "2", 기존 1 -> "(1)", 둘 다 -> "2(1)", 없으면 ""."""
    return (str(new) if new else "") + (f"({old})" if old else "")
