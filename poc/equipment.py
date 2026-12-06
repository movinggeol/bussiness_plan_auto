"""설비 마스터: 사업계획서의 설비 정보가 나오는 단일 원천.

P1 단계에서는 프로젝트별 JSON 파일로 저장한다(판끼리 비교가 쉽고 의존성이 없다).
금액은 원 단위 정수로 저장하고, 문서에 쓸 때 장마다 단위를 바꾼다(2.2 만원, 4.3 천원, 1.6 백만원).
"""
from __future__ import annotations

import colorsys
import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import openpyxl

from hwpx_doc import norm

# ---------- 표시 색 (사용자 결정: 빨간색 금지, 신규=보라·주황·노랑 계열, 기존=파랑 계열) ----------
NEW_COLORS = {"보라": "#7030A0", "주황": "#ED7D31", "노랑": "#FFC000"}   # 신규 장비용 미리 정한 색
EXISTING_COLOR = "#2E75B6"
EXISTING_COLORS = {"파랑": EXISTING_COLOR}                                 # 기존 장비용 미리 정한 색
DEFAULT_NEW_COLOR = "보라"
MANUAL_SOURCE = "화면 입력"   # 배치 화면에서 추가한 설비의 출처 표시(견적서에서 온 설비와 구분한다)
_HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}")

# 설비규격.xlsx 의 '구분' 중 4.3 표에서 'IT 시스템' 아래에 들어가는 세부 구분
IT_SUBGROUPS = {"통신장비", "키오스크", "디스플레이", "서버", "IT시스템", "식별시스템"}


def atomic_write(path: str | Path, text: str) -> None:
    """파일을 통째로 바꿔 쓴다(임시 파일에 쓴 뒤 이름을 바꾼다).

    쓰는 도중에 다른 곳(서버의 다른 요청, 문서 반영 작업)이 읽어도 반쯤 쓴 내용을 보지 않게 한다.
    """
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    for _ in range(40):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:      # 윈도우: 다른 곳에서 읽는 중이면 잠깐 뒤에 다시 한다
            time.sleep(0.05)
    os.replace(tmp, path)


@dataclass
class Equipment:
    id: str                      # 영문 식별자(누름틀 필드 이름 등에 쓴다)
    name: str                    # 문서에 쓰는 정식 명칭
    group: str = "자동화 설비"     # 4.3 구분 1단
    subgroup: str = ""           # 4.3 구분 2단(IT 시스템 아래)
    model: str = ""              # 모델 코드(공급설비 관리대장 기준)
    spec: str = ""               # 규격(여러 줄)
    unit_price: int = 0          # 원
    qty_new: dict[str, int] = field(default_factory=dict)       # 공정별 신규 수량
    qty_existing: dict[str, int] = field(default_factory=dict)  # 공정별 기존 수량
    image: str = ""              # 범례·도면용 그림 경로
    source: str = ""             # 값의 출처(견적서 파일·시트)
    maker: str = ""              # 제조사·제작공급사(비우면 Q- 모델 코드는 주식회사 큐이노텍으로 본다)
    cost_type: str = "HW"        # HW: 4.3 H/W 구입비 / NW: 4.4 N/W 구축비(2.2·1.6·범례에는 넣지 않는다)
    quote_qty: int | None = None  # 견적서의 수량(견적서에서 온 설비만). 공정별 신규 수량의 합과 같아야 한다
    in_legend: bool | None = None  # 범례(번호)에 넣는지. None 이면 기본값: H/W 설비는 넣고 N/W 항목은 넣지 않는다
    quote_name: str = ""         # 견적서의 명칭. 화면에서 명칭(문서 표기)을 바꾼 견적서 설비만 적는다(비어 있으면 name 과 같다)
    # 설비 표 합계 칸에 정한 수량({"new"|"existing": n}). 위치별 수량의 합이 이보다 많을 때만 남긴다(넘친 만큼을 화면에 알린다,
    # 2026-11-27 사용자 결정). 문서에는 지금처럼 위치별 수량의 합을 쓴다
    qty_plan: dict[str, int] = field(default_factory=dict)

    @property
    def quote_label(self) -> str:
        """견적서·overrides.json 과 맞출 때 쓰는 명칭(견적서의 표기)."""
        return self.quote_name or self.name

    @property
    def new_total(self) -> int:
        return sum(self.qty_new.values())

    @property
    def existing_total(self) -> int:
        return sum(self.qty_existing.values())

    @property
    def amount(self) -> int:
        """도입 금액(원). 기존 장비는 금액에서 제외한다."""
        return self.unit_price * self.new_total

    def qty_label(self, space: bool = False) -> str:
        """범례 수량 표기: 신규 2·기존 1 -> '2(1)'(space 이면 '2 (1)'), 기존만 1 -> '(1)'."""
        n, e = self.new_total, self.existing_total
        if n and e:
            return f"{n} ({e})" if space else f"{n}({e})"
        return str(n) if n else f"({e})"


@dataclass
class Project:
    company: str
    business: str
    processes: list[str]          # 업무 공정(제조공정도 순서). 1.4 대조·수집 그룹·공정 목록 주고받기. 설치 위치가 없으면 2.2 열도 이것
    equipment: list[Equipment]
    new_color: str = DEFAULT_NEW_COLOR       # 신규 장비 색: 미리 정한 색 이름 또는 #RRGGBB
    existing_color: str = EXISTING_COLOR     # 기존 장비 색: 미리 정한 색 이름 또는 #RRGGBB
    numbering: list[str] = field(default_factory=list)   # 범례 번호 순서(설비 식별자). 없는 설비는 기본 순서로 뒤에 붙는다
    legend: dict = field(default_factory=dict)           # 범례 모양(legend.LEGEND_DEFAULTS 의 키). 없는 값은 기본값
    # 설치 위치(2.2 설치 수량 열 순서, 설비 수량의 키, 2026-11-25 사용자 결정 docs/location_table.md). None 이면 아직 정하지 않은
    # 고객사로 보고 공정 목록을 2.2 열로 쓴다(이전과 같다). 화면의 설비 표에서 위치를 고치면 목록이 생긴다
    locations: list[str] | None = None
    # 4.1 총괄의 설비 행 재원 {"hw": {"gov", "cash", "kind"}, "nw": {...}}(원, 2026-11-27 시연 회의: 현금·현물·정부지원금을 정할 수
    # 있게. 2026-11-30 사용자 요청으로 비율 대신 반영 창에서 금액을 직접 적는다, master_edit.set_funding). 없는 행은 지금처럼 문서의
    # 현금·현물을 두고 나머지를 정부지원금으로 쓴다(sync.sync_41)
    funding: dict = field(default_factory=dict)
    base_dir: Path | None = None             # 프로젝트 폴더(load 때 정해진다. 파일에는 저장하지 않는다)

    @property
    def columns(self) -> list[str]:
        """2.2 설치 수량 열이자 설비 수량(qty_new·qty_existing)의 키: 설치 위치, 정하지 않았으면 공정."""
        return self.processes if self.locations is None else self.locations

    def image_path(self, e: Equipment) -> Path | None:
        """설비 그림의 실제 경로. 상대 경로(예: images/col.png)는 프로젝트 폴더 기준으로 본다."""
        if not e.image:
            return None
        p = Path(e.image)
        return p if p.is_absolute() or self.base_dir is None else self.base_dir / p

    def find(self, name: str) -> Equipment | None:
        key = norm(name)
        return next((e for e in self.equipment if norm(e.name) == key), None)

    @property
    def hw_items(self) -> list[Equipment]:
        return [e for e in self.equipment if e.cost_type == "HW"]

    @property
    def listed_hw(self) -> list[Equipment]:
        """표(2.2)에 행으로 넣는 H/W 설비: 신규나 기존 수량이 있는 것. 수량이 모두 0 인 설비는 범례·4.3 처럼 넣지 않는다
        (설비 표에서 수량을 0 으로 줄인 설비가 2.2 에 빈 행으로 남았다, 2026-11-26 화면 시연)."""
        return [e for e in self.hw_items if e.new_total or e.existing_total]

    @property
    def nw_items(self) -> list[Equipment]:
        return [e for e in self.equipment if e.cost_type == "NW"]

    @property
    def hw_total(self) -> int:
        return sum(e.amount for e in self.hw_items)

    @property
    def nw_total(self) -> int:
        return sum(e.amount for e in self.nw_items)

    def save(self, path: str | Path) -> None:
        raw = asdict(self)
        raw.pop("base_dir")
        atomic_write(path, json.dumps(raw, ensure_ascii=False, indent=2))

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        raw["equipment"] = [Equipment(**e) for e in raw["equipment"]]
        raw.pop("base_dir", None)
        return cls(**raw, base_dir=Path(path).resolve().parent)


def is_red(hex_color: str) -> bool:
    """빨간색 계열인지 본다(도면·범례에 빨간색을 쓰지 않는 규칙). 주황(색상 약 25도)과 분홍은 해당하지 않는다."""
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return (h * 360 <= 15 or h * 360 >= 345) and s >= 0.5 and v >= 0.3


def color_hex(value: str | None, default: str = DEFAULT_NEW_COLOR) -> str:
    """색 지정(미리 정한 색 이름 또는 #RRGGBB)을 #RRGGBB 로 바꾼다. 비어 있으면 default 를 쓴다.

    형식이 틀린 값은 ValueError. 빨간색 계열은 받는다(2026-12-02 사용자 결정: 사용자가 직접 고른 빨간색은 막지 않고 화면에서 옆에 작은 알림만. 도구가 스스로 빨간색을 쓰지는 않는다).
    """
    value = (value or default).strip()
    hex_color = {**NEW_COLORS, **EXISTING_COLORS}.get(value, value)
    if not _HEX_RE.fullmatch(hex_color):
        raise ValueError(f"색은 {list(NEW_COLORS) + list(EXISTING_COLORS)} 중 하나이거나 #RRGGBB 형식이어야 합니다: {value}")
    return hex_color.upper()


def project_colors(prj: "Project", new: str | None = None, existing: str | None = None) -> tuple[str, str]:
    """(신규 장비 색, 기존 장비 색)을 #RRGGBB 로 돌려준다. new·existing 을 주면 마스터 값 대신 쓴다."""
    new_hex = color_hex(new or prj.new_color, DEFAULT_NEW_COLOR)
    existing_hex = color_hex(existing or prj.existing_color, EXISTING_COLOR)
    if new_hex == existing_hex:
        raise ValueError(f"신규 장비와 기존 장비의 색이 같습니다: {new_hex}")
    return new_hex, existing_hex


def zero_price_notes(prj: "Project") -> list[str]:
    """신규 수량이 있는데 단가가 0원인 설비를 알린다(표의 금액이 0원으로 들어간다). 기존 수량만 있는 설비는 금액에 넣지 않으므로 뺀다.
    문구는 단가와 대수까지만 적는다(2026-12-04 사용자 지시: 뒤의 "이대로 반영하면 … 0원으로 들어갑니다"가 길다)."""
    return [f"'{e.name}' 단가가 0원입니다(신규 {e.new_total}대)"
            for e in prj.equipment if e.new_total and not e.unit_price]


def plan_excess(e: Equipment) -> dict[str, int]:
    """위치별 수량의 합이 합계 칸에 정한 수량(qty_plan)보다 많은 만큼. 넘친 구분만 {"new"|"existing": n} 으로 돌려준다."""
    out = {}
    for kind, total in (("new", e.new_total), ("existing", e.existing_total)):
        plan = e.qty_plan.get(kind)
        if plan is not None and total > plan:
            out[kind] = total - plan
    return out


def plan_notes(prj: "Project") -> list[str]:
    """위치에 나눈 수량이 합계 칸에 정한 수량보다 많은 설비를 알린다(막지 않고 알리기만 한다, 2026-11-27 사용자 결정).
    문구는 사실만 적고 고칠 방법은 붙이지 않는다(2026-12-04 사용자 지시: 알림이 길다. 항목을 누르면 고칠 곳으로 간다)."""
    label = {"new": "신규", "existing": "기존"}
    return [f"'{e.name}' 위치별 {label[k]} 수량 {e.qty_plan[k] + n}대가 합계 칸에 정한 {e.qty_plan[k]}대보다 {n}대 많습니다"
            for e in prj.hw_items for k, n in plan_excess(e).items()]


def unassigned_notes(prj: "Project") -> list[str]:
    """설치 위치(정하지 않은 고객사는 공정)에 나누지 않은 수량이 있는 설비를 한 줄로 알린다. 없으면 [].
    2.2 설치 수량은 열(Project.columns)마다의 수량만 칸에 쓰고 합계 칸에는 설비 전체 수량을 쓴다(sync.sync_22). 그래서 '미정'(키 "-",
    master_edit.NO_PROCESS)이나 열에 없는 키의 수량은 어느 칸에도 들어가지 않고 합계에만 든다(docs/location_table.md 8.2, 정해진 동작).
    회귀(2026-12-04 풀잎라인 테스트1 반영 점검): 관제 모니터 신규 1대가 미정이라 2.2 의 위치별 신규 합은 5인데 합계 칸은 6이었고,
    반영 전에도 결과에도 알림이 없었다. 수량과 합계는 바꾸지 않고 알리기만 한다(기준정보가 기준이다).
    문구는 사실만 적는다(2026-12-04 사용자 지시)."""
    cols = set(prj.columns)
    parts = [f"{e.name} {label} {n}대" for e in prj.hw_items
             for label, qty in (("신규", e.qty_new), ("기존", e.qty_existing))
             if (n := sum(v for k, v in qty.items() if k not in cols))]
    if not parts:
        return []
    kind, each = ("공정을", "공정별") if prj.locations is None else ("설치 위치를", "위치별")
    return [f"{kind} 정하지 않은 수량이 있어 2.2 설치 수량의 {each} 칸 합과 합계가 다릅니다: {', '.join(parts)}"]


SUPPLIER = "주식회사 큐이노텍"
_SUPPLIER_VARIANTS = re.compile(r"(\(주\)|㈜)\s*큐이노텍|큐이노텍\s*(\(주\)|㈜)")


_META_LINE = re.compile(r"^\s*-?\s*(모델명|제조사|제작공급사)\s*:")


def spec_core(spec: str) -> str:
    """규격에서 모델명·제조사 줄과 기호만 있는 줄을 뺀 본문(같은 내용인지 비교할 때 쓴다)."""
    return "\n".join(ln for ln in spec.splitlines() if ln.strip(" -") and not _META_LINE.match(ln))


def spec_for_doc(e: "Equipment", base: str | None = None) -> list[str]:
    """4.3 규격 칸에 쓸 줄 목록. base 를 주면 그 문구(문서의 기존 규격)를 바탕으로 고친다.
    작성법 규칙 반영:
    - 규격에 모델명·제조사 포함 必: 없으면 '- 모델명:', '- 제조사:' 줄을 붙인다.
    - 공급기업 표기는 '주식회사 큐이노텍'.
    """
    src = e.spec if base is None else base
    if base is None:
        # 견적서 칸의 연속 공백(줄을 맞추려고 넣은 빈칸)은 한 칸으로 줄인다. 그대로 쓰면 규격 칸 가운데에 큰 빈 공간이 생긴다
        # (2026-11-24 토백이젓갈 스마트 캡핑기 "질소 치환 모듈 : 질소" 뒤 공백 50여 칸, 한글 PDF 로 확인). 문서 문구(base)는 그대로 둔다
        src = "\n".join(re.sub(r"[ \t ]{2,}", " ", ln) for ln in src.splitlines())
    lines = [_SUPPLIER_VARIANTS.sub(SUPPLIER, ln.strip()) for ln in src.splitlines() if ln.strip(" -")]
    body = "".join(lines).replace(" ", "")
    if e.model and e.model.replace(" ", "") not in body:
        lines.append(f"- 모델명: {e.model}")
    maker = e.maker or (SUPPLIER if e.model.upper().startswith("Q-") else "")
    if maker and maker.replace(" ", "") not in body:
        lines.append(f"- 제조사: {maker}")
    return lines


def spec_gap_notes(prj: "Project") -> list[str]:
    """4.3 H/W 구입비에 들어가는 설비(신규 수량이 있는 H/W) 가운데 규격 칸(머리글 '모델명·제조사 포함 必')에 쓸 값이 기준정보에
    비어 있는 것을 한 줄로 알린다. 없으면 []. 양식 초안은 규격 칸을 기준정보로만 채우므로(spec_for_doc) 빈 값은 그대로 문서의 빈 곳이 된다.
    회귀(2026-12-04 풀잎라인 테스트1 반영 점검): 침지기는 규격 칸이 빈칸으로, 관제 모니터·태블릿 PC 는 제조사 줄 없이 들어갔는데 알림이
    없었다(작성 전 양식은 반영 전 점검을 건너뛰었고, checker.check_43 의 규칙은 기준정보에 모델명·제조사가 있을 때만 문서와 견준다).
    제조사는 spec_for_doc 과 같이 본다(Q- 모델 코드는 주식회사 큐이노텍). 모델명·제조사를 규격 본문에 적었는지는 가려내지 못한다.
    기존 수량만 있는 설비는 4.3 에 넣지 않으므로 알리지 않는다. 문구는 사실만 적는다(2026-12-04 사용자 지시)."""
    parts = []
    for e in prj.hw_items:
        if not e.new_total:
            continue
        maker = e.maker or (SUPPLIER if e.model.upper().startswith("Q-") else "")
        gaps = [label for label, value in (("규격", "".join(ln.strip(" -") for ln in e.spec.splitlines())), ("모델명", e.model.strip()),
                                           ("제조사", maker.strip())) if not value]
        if gaps:
            parts.append(f"{e.name}({'·'.join(gaps)})")
    return [f"4.3 규격(모델명·제조사 포함 必)에 쓸 값이 비어 있습니다: {', '.join(parts)}"] if parts else []


# ---------- 단위 ----------
UNIT_DIV = {"원": 1, "천원": 1_000, "만원": 10_000, "백만원": 1_000_000}


def _model_in(model: str, text: str) -> bool:
    """text 에 model 이 앞뒤로 영문·숫자가 붙지 않은 채 들어 있는가(대소문자·띄어쓰기 무시). 'XGB-1' 은 'XGB-10' 안에서 맞지 않는다.
    경계는 띄어쓰기를 지우기 전 글자에서 본다: 'LG 32MP60' 의 '32MP60' 은 맞는다(2026-12-02 점검: 공백을 지운 'LG32MP60' 에서 보아 놓쳤다)."""
    core = r"\s*".join(re.escape(ch) for ch in norm(model))
    return bool(core) and re.search(rf"(?<![0-9A-Za-z]){core}(?![0-9A-Za-z])", text, re.I) is not None


class RowKeys:
    """설비와 사업계획서 표 행을 짝짓는 열쇠(2026-11-26 사용자 결정: 명칭이 같아도 모델명·규격·제조사·단가가 다른 설비를 여러 개 둔다).

    - 명칭(띄어쓰기 무시)이 기준정보에 하나뿐인 설비: 열쇠는 지금까지처럼 norm(명칭)이다(이전 문서·자료와 같다).
    - 같은 명칭이 여럿인 설비: "norm(명칭)#순번"(기준정보 순서). 문서의 같은 명칭 행은 doc_key 로 짝짓는다:
      행의 글자(4.3 규격 칸 등, hint)에 설비의 모델명이 들어 있으면 그 설비, 아니면 아직 짝이 없는 설비를 기준정보 순서대로.
      기준정보보다 행이 많으면 남는 행은 "norm(명칭)#+순번"(기준정보에 없는 행)으로 둔다.
    - 기준정보에 하나뿐인 명칭의 행이 문서에 여럿이면 둘째 행부터 같은 "norm(명칭)#+순번"이다(2026-12-02 전사 점검: 두 행이 한 열쇠로
      겹쳐 1.6 에 금액이 두 번 들어갔다).
    표마다 doc_keyer() 로 새 짝짓기를 시작한다(행을 위에서 아래로 넣는다)."""

    def __init__(self, items):
        self.items = list(items)
        count: dict[str, int] = {}
        for e in self.items:
            count[norm(e.name)] = count.get(norm(e.name), 0) + 1
        self.dups = {k for k, n in count.items() if n > 1}
        seen: dict[str, int] = {}
        self.by_id: dict[str, str] = {}
        for e in self.items:
            k = norm(e.name)
            if k in self.dups:
                seen[k] = seen.get(k, 0) + 1
                k = f"{k}#{seen[k]}"
            self.by_id[e.id] = k

    def of(self, e) -> str:
        return self.by_id.get(e.id, norm(e.name))

    def doc_keyer(self):
        used: set[str] = set()
        extra: dict[str, int] = {}

        def key(k: str, hint: str = "") -> str:
            if k not in self.dups:
                # 기준정보에 하나뿐인 명칭의 행이 문서에 둘 이상이면 둘째부터는 기준정보에 없는 행으로 둔다(2026-12-02 전사 점검:
                # 같은 명칭 설비 둘 중 하나를 지우고 반영하면 두 문서 행이 한 열쇠로 겹쳐 1.6 에 남은 설비 금액이 두 번 들어갔다)
                if k in used:
                    extra[k] = extra.get(k, 0) + 1
                    return f"{k}#+{extra[k]}"
                used.add(k)
                return k
            same = [e for e in self.items if norm(e.name) == k and self.by_id[e.id] not in used]
            h = norm(hint)
            # 모델명은 앞뒤에 영문·숫자가 붙지 않은 곳만 보고, 여럿이 맞으면 긴 것을 고른다(2026-12-02 전사 점검: 부분 문자열로 견주어
            # 'XGB-10' 행이 'XGB-1' 설비와 짝지어졌다)
            hit = [e for e in same if h and e.model.strip() and _model_in(e.model, hint)]
            if not hit:          # 앞뒤가 붙어 경계로 맞는 것이 없으면('LG32MP60') 이전처럼 포함 여부로 본다(긴 모델명을 고른다)
                hit = [e for e in same if h and norm(e.model) and norm(e.model).lower() in h.lower()]
            pick = max(hit, key=lambda e: len(norm(e.model)), default=None) or (same[0] if same else None)
            if pick is None:
                extra[k] = extra.get(k, 0) + 1
                return f"{k}#+{extra[k]}"
            used.add(self.by_id[pick.id])
            return self.by_id[pick.id]
        return key


def money(won: int, unit: str, decimals: int = 0) -> str:
    """원 단위 금액을 장별 단위 글자로. 예) money(2_500_000, '만원') -> '250'."""
    v = won / UNIT_DIV[unit]
    if decimals == 0 and abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}"
    s = f"{v:,.{max(decimals, 2)}f}".rstrip("0").rstrip(".")
    return s


# ---------- 견적서 가져오기 ----------
NAME_MODEL_RE = re.compile(r"^(.*?)\s*\(([A-Za-z0-9][A-Za-z0-9_\-]*)\)?\s*$")   # 닫는 괄호가 빠진 견적서도 받는다


def _cell_str(v) -> str:
    return "" if v is None else str(v).strip()


def import_quote(xlsx: str | Path, sheet: str | None = None) -> list[dict]:
    """큐이노텍 H/W 본견적 양식에서 품목을 읽는다.

    머리글 행: '순 번 | 모 델 명 (품명) | 내용(사양) | 단 가 | 수량 | 단위 | 금액' (띄어쓰기 무시로 찾음)
    '합계' 로 시작하는 행에서 멈춘다. 품명 끝의 괄호 안 코드는 모델 코드로 분리한다.
    PDF 견적서(2026-11-30 사용자 요청)는 같은 양식의 표를 읽는다(_pdf_quotes). 시트 대신 표가 시작하는 쪽("2쪽")으로 고른다.
    """
    if Path(xlsx).suffix.lower() == ".pdf":
        tables = _pdf_quotes(xlsx)
        if not tables:
            raise ValueError(f"견적 머리글을 찾지 못했습니다: {xlsx}")
        return tables[sheet] if sheet else next(iter(tables.values()))
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    return _quote_items(wb[sheet] if sheet else wb.worksheets[0], xlsx)


def quote_sheets(xlsx: str | Path) -> list[dict]:
    """본견적 양식 머리글이 있는 시트 [{"sheet": 이름, "items": 품목 수}] (통합 문서의 시트 순서).
    화면에서 견적서를 올릴 때 읽을 시트를 고르는 데 쓴다(비교견적 시트도 같은 양식이면 함께 나온다).
    PDF 는 양식 표마다 하나(표가 시작하는 쪽 이름)."""
    if Path(xlsx).suffix.lower() == ".pdf":
        return [{"sheet": k, "items": len(v)} for k, v in _pdf_quotes(xlsx).items()]
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    out = []
    for ws in wb.worksheets:
        try:
            out.append({"sheet": ws.title, "items": len(_quote_items(ws, xlsx))})
        except (ValueError, KeyError, IndexError):          # 머리글이 없거나 열이 모자란 시트
            continue
    return out


def _quote_cols(r: list[str]) -> dict | None:
    """견적 머리글 행이면 열 자리 {"name", "spec", "price", "qty"}, 아니면 None."""
    keys = [norm(c) for c in r]
    if not (any(k.startswith("모델명") for k in keys) and "단가" in keys):
        return None
    cols = {}
    for j, k in enumerate(keys):
        if k.startswith("모델명"):
            cols["name"] = j
        elif k.startswith("내용"):
            cols["spec"] = j
        elif k == "단가":
            cols["price"] = j
        elif k == "수량":
            cols["qty"] = j
    return cols


_QUOTE_END = object()                    # 합계 행: 품목이 끝났다


def _quote_row(r: list[str], cols: dict):
    """머리글 아래 한 행의 품목. 빈 행은 None, 합계 행은 _QUOTE_END."""
    name_cell = r[cols["name"]] if cols["name"] < len(r) else ""
    if not name_cell:
        return _QUOTE_END if any(norm(c).startswith("ⓐ") or norm(c).startswith("합계") for c in r) else None
    if norm(name_cell).startswith("합계"):
        return _QUOTE_END
    m = NAME_MODEL_RE.match(name_cell)
    name, model = (m.group(1), m.group(2)) if m else (name_cell, "")
    price = r[cols["price"]].replace(",", "")
    qty = r[cols["qty"]].replace(",", "")
    return {"name": name.strip(), "model": model, "spec": r[cols["spec"]],
            "unit_price": int(float(price)) if price else 0, "qty": int(float(qty)) if qty else 0}


def _quote_items(ws, xlsx: str | Path) -> list[dict]:
    """시트 하나에서 견적 품목을 읽는다(import_quote, quote_sheets). 머리글이 없으면 ValueError."""
    rows = [[_cell_str(v) for v in r] for r in ws.iter_rows(values_only=True)]
    hdr_i, cols = next(((i, c) for i, r in enumerate(rows) if (c := _quote_cols(r))), (None, None))
    if hdr_i is None:
        raise ValueError(f"견적 머리글을 찾지 못했습니다: {xlsx} / {ws.title}")
    items = []
    for i, r in enumerate(rows[hdr_i + 1:], start=hdr_i + 1):
        it = _quote_row(r, cols)
        if it is _QUOTE_END:
            break
        if it is not None:
            items.append({**it, "source": f"{Path(xlsx).name} / {ws.title}", "row": ws.min_row + i})
    return items


_PDF_CACHE: dict[tuple, dict[str, list[dict]]] = {}


_NL = chr(10)
_SPEC_BULLET = re.compile(r"^([-•·*※○●▶■□◆◇>]|\d+[.)]|[①-⑳]|[가-힣][.)])")   # 규격 칸에서 새 줄을 여는 머리표
_HANGUL = re.compile(r"[가-힣]")


def _pdf_cell(v, kind: str = "") -> str:
    """PDF 표 칸의 글자. 품명은 줄바꿈(칸 폭에 맞춘 줄넘김)을 띄어쓰기로 잇고, 단가·수량은 숫자만 남긴다(₩, 원, 쉼표).
    규격은 머리표("-", "•", "1." 등)로 시작하는 줄만 줄바꿈으로 두고 나머지 줄은 잇는다. 한글끼리 끊긴 자리는 붙이고(엑셀은 한글을
    글자 단위로 넘겨 "디멘↵시티"처럼 끊는다), 그 밖에는 띄어 잇는다(2026-11-30 표본 견적서를 엑셀로 PDF 저장해 확인)."""
    t = "" if v is None else str(v).strip()
    if kind == "name":
        return re.sub(r"\s*\n\s*", " ", t)
    if kind == "num":
        return re.sub(r"[^0-9.]", "", t)
    if kind == "spec":
        out = ""
        for line in (x.strip() for x in t.split(_NL)):
            if not line:
                continue
            if not out:
                out = line
            elif _SPEC_BULLET.match(line):
                out += _NL + line
            elif _HANGUL.match(out[-1]) and _HANGUL.match(line[0]):
                out += line
            else:
                out += " " + line
        return out
    return t


def _pdf_quotes(pdf: str | Path) -> dict[str, list[dict]]:
    """PDF 견적서의 양식 표 {"2쪽": 품목들}(2026-11-30 사용자 요청: 견적서 올리기에서 PDF 도 받는다).

    엑셀 견적서를 PDF 로 저장한 것처럼 글자가 든 PDF 의 표를 PyMuPDF(find_tables)로 읽는다. 선이 있는 표를 먼저 찾고, 그 쪽에
    표가 없으면 글자 배치로 찾는다. 머리글('모델명(품명)'·'단가')이 나오면 새 표를 시작하고, 합계 행에서 끝낸다. 다음 쪽으로 이어지는
    표는 그 쪽에 다시 나온 머리글을 건너뛰고 이어 읽는다(열 자리는 그 쪽 머리글을 따른다). 행 번호는 표 안의 품목 순서다.
    스캔한 그림 PDF(글자가 없음)는 읽지 못한다. 같은 파일(경로·크기·고친 시각)은 다시 읽지 않는다."""
    import pymupdf
    if hasattr(pymupdf, "no_recommend_layout"):        # 설치 안내(pymupdf_layout) 문구를 서버 출력에 내지 않는다
        pymupdf.no_recommend_layout()
    path = Path(pdf)
    st = path.stat()
    key = (str(path.resolve()), st.st_size, st.st_mtime_ns)
    if key in _PDF_CACHE:
        return _PDF_CACHE[key]
    out: dict[str, list[dict]] = {}
    cur, cols, n = None, None, 0
    with pymupdf.open(path) as doc:
        for pno, page in enumerate(doc, start=1):
            tables = page.find_tables().tables or page.find_tables(strategy="text").tables
            for t in tables:
                for raw in t.extract():
                    r = [_pdf_cell(v) for v in raw]
                    hc = _quote_cols(r)
                    if hc:                               # 머리글: 열린 표가 없으면 새 표, 있으면 다음 쪽으로 이어진 표
                        cols = hc
                        if cur is None:
                            name = f"{pno}쪽"
                            k = 2
                            while name in out:
                                name, k = f"{pno}쪽 {k}", k + 1
                            cur, n = name, 0
                            out[cur] = []
                        continue
                    if cur is None or cols is None:
                        continue
                    r = [_pdf_cell(v, "name" if j == cols["name"] else "spec" if j == cols.get("spec") else "num" if j in (cols.get("price"), cols.get("qty")) else "")
                         for j, v in enumerate(raw)]
                    try:
                        it = _quote_row(r, cols)
                    except (KeyError, IndexError, ValueError):   # 열이 모자라거나 숫자가 아닌 행(쪽 머리말 등)
                        continue
                    if it is _QUOTE_END:
                        cur, cols = None, None
                        continue
                    if it is not None:
                        n += 1
                        out[cur].append({**it, "source": f"{path.name} / {cur}", "row": n})
    out = {k: v for k, v in out.items() if v}
    if len(_PDF_CACHE) > 20:
        _PDF_CACHE.clear()
    _PDF_CACHE[key] = out
    return out


def quote_label_key(label: str, model: str = "", spec: str = "", dup: bool = False) -> str:
    """견적서 설비를 overrides.json(화면 입력)·삭제 기록과 맞추는 열쇠(사람이 읽는 형태). 보통은 견적서의 명칭이고, 같은 견적서에
    같은 명칭이 여럿이면(2026-11-26 사용자 결정: 명칭이 같아도 모델명이 다르면 다른 설비) 모델명, 없으면 규격 첫 줄을 괄호로 붙인다."""
    if not dup:
        return label
    tag = (model or "").strip() or next((x.strip() for x in (spec or "").splitlines() if x.strip()), "")
    return f"{label} ({tag[:40]})" if tag else label


def quote_dups(items) -> set[str]:
    """견적서에서 온 설비 가운데 견적서의 명칭(띄어쓰기 무시)이 둘 이상인 명칭."""
    count: dict[str, int] = {}
    for e in items:
        if e.source != MANUAL_SOURCE:
            count[norm(e.quote_label)] = count.get(norm(e.quote_label), 0) + 1
    return {k for k, n in count.items() if n > 1}


def quote_key(e: "Equipment", dups: set[str]) -> str:
    """설비의 견적서 열쇠(비교용, 띄어쓰기 무시). dups: 같은 명칭이 여럿인 명칭(merge_quotes 또는 quote_dups)."""
    return norm(quote_label_key(e.quote_label, e.model, e.spec, norm(e.quote_label) in dups))


def merge_quotes(project_dir: str | Path, quotes: list[dict]) -> tuple[dict[str, dict], set[str]]:
    """견적서 목록(overrides.json 의 quotes)의 품목을 합친다: ({비교용 열쇠: 품목}, 같은 명칭이 여럿인 명칭 집합).

    뒤 견적서에 같은 명칭이 다시 나오면 그 명칭의 앞 품목을 모두 뒤 것으로 바꾼다(협약변경 견적서가 모델을 바꾼 경우 등, 전과 같다).
    한 견적서 안에 같은 명칭이 여럿이면 모두 남기고 모델명(없으면 규격 첫 줄)으로 가른다(quote_label_key). 전에는 마지막 행만 남아
    앞 행의 설비가 기준정보에서 알림 없이 빠졌다(2026-11-27 2027 양식 시험)."""
    groups: dict[str, list[dict]] = {}
    for q in quotes:
        mine: dict[str, list[dict]] = {}
        for it in import_quote(Path(project_dir) / q["file"], q.get("sheet")):
            mine.setdefault(norm(it["name"]), []).append(it)
        groups.update(mine)
    dups = {k for k, v in groups.items() if len(v) > 1}
    merged: dict[str, dict] = {}
    for k, items in groups.items():
        for it in items:
            merged[norm(quote_label_key(it["name"], it["model"], it["spec"], k in dups))] = it
    return merged, dups


def quote_fixes(project_dir: str | Path, prj: "Project") -> list[str]:
    """H/W 견적서(엑셀)에서 기준정보와 다른 곳을 찾아 고칠 위치를 알린다. 견적서는 고치지 않는다.

    견적서 목록은 overrides.json 의 quotes 이고, 같은 설비가 뒤 견적서에 또 나오면 뒤 것을 본다(마스터를 만들 때와 같다).
    견적 수량은 신규 수량과 비교한다(기존 수량은 구입하지 않는다). N/W 항목은 견적서에서 오지 않으므로 보지 않는다.
    화면에서 명칭을 바꾼 설비(quote_name)는 견적서의 명칭으로 찾고, 띄어쓰기 말고도 다르면 명칭을 고치라고 알린다.
    """
    pdir = Path(project_dir)
    try:
        quotes = json.loads((pdir / "overrides.json").read_text(encoding="utf-8")).get("quotes", [])
    except (OSError, ValueError):
        return []
    if not quotes:      # 견적서를 등록하지 않은 고객사(화면에서 설비를 직접 넣음)는 대조할 것이 없다. 전에는 설비마다 "견적서에 없습니다"를 냈다(2026-11-27)
        return []
    try:
        found, dups = merge_quotes(pdir, quotes)
    except Exception as e:          # 견적서를 읽지 못해도 반영은 계속한다
        return [f"견적서를 읽지 못해 견적서와 대조하지 못했습니다: {type(e).__name__}: {e}"]
    out = []

    def row_name(it: dict) -> str:                   # 같은 명칭 행이 여럿이면 모델명을 붙여 어느 행인지 보인다
        return quote_label_key(it["name"], it["model"], it["spec"], norm(it["name"]) in dups)

    for e in prj.hw_items:
        it = found.pop(quote_key(e, dups), None)
        if it is None and e.quote_name:              # 견적서의 명칭을 화면 표기로 이미 고친 경우
            it = found.pop(norm(quote_label_key(e.name, e.model, e.spec, norm(e.name) in dups)), None)
        if it is None:
            if e.new_total:
                out.append(f"'{e.name}'이(가) 견적서에 없습니다. 견적서에 행을 추가해야 합니다"
                           f"(신규 {e.new_total}대, 단가 {e.unit_price:,}원)")
            continue
        where = f"{it['source']} {it['row']}행 '{row_name(it)}'"
        if norm(it["name"]) != norm(e.name):
            out.append(f"{where}: 명칭 -> '{e.name}'")
        if it["qty"] != e.new_total:
            tail = ". 신규 수량이 없으므로 행을 삭제해야 합니다" if not e.new_total else ""
            out.append(f"{where}: 수량 {it['qty']} -> {e.new_total}{tail}")
        if e.new_total and it["unit_price"] != e.unit_price:
            out.append(f"{where}: 단가 {it['unit_price']:,}원 -> {e.unit_price:,}원")
    for it in found.values():
        out.append(f"{it['source']} {it['row']}행 '{row_name(it)}': 기준정보에 없는 설비입니다(삭제한 설비). 견적서에서 행을 삭제해야 합니다")
    return out


# ---------- 설비 규격 카탈로그(기획팀 라이브러리 설비규격.xlsx) ----------
def load_catalog(xlsx: str | Path) -> dict[str, str]:
    """설비명(띄어쓰기 무시) -> 구분. 구분 칸이 비면 위 행의 구분을 이어 쓴다."""
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    ws = wb.worksheets[0]
    out, cur = {}, ""
    for r in ws.iter_rows(min_row=2, values_only=True):
        cat, name = _cell_str(r[0]), _cell_str(r[1])
        cur = cat or cur
        if name and name != "설비명":
            out.setdefault(norm(name), cur)
    return out


def classify(name: str, catalog: dict[str, str]) -> tuple[str, str]:
    """4.3 구분(1단, 2단). 카탈로그에 IT 세부 구분이 있으면 'IT 시스템' 아래로, 없으면 자동화 설비."""
    cat = catalog.get(norm(name), "")
    if cat in IT_SUBGROUPS:
        return "IT 시스템", cat
    if cat:
        return cat, ""
    return "자동화 설비", ""
