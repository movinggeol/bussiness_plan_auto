"""설비명 대조(양식 일반화 3단계, docs/form_generalization.md 4.4).

문서와 기준정보의 설비명은 띄어쓰기만 무시하고 대조한다(저장소 규칙). 그 밖의 차이는 다음 순서로 다룬다.
1. 별칭(고객사 form.json 의 "aliases": {"문서 표기": "설비 식별자 또는 기준정보 이름"}): 같은 설비로 대조한다.
   반영은 기준정보 이름으로 고친다(기준정보가 기준). 문서 표기를 살리려면 기준정보 이름을 문서와 같게 바꾼다.
2. 묶은 행("grouped_rows": {"문서 행 이름": [설비 식별자 또는 이름, ...]}): 1.6 에서 한 행에 여러 설비를 적은 경우.
   묶은 설비의 금액 합으로 대조하고, 반영은 그 행의 금액만 고친다.
3. 별칭이 없을 때의 후보(candidate): 오타 수준(한 글자)의 이름 차이, 또는 분류 행(RFID 등)과 설비명이 낱말을 함께 쓰는 경우.
   같은 설비일 수 있으므로 대조는 한 건으로 알리고, 1.6 반영은 새 행을 넣지 않고 알린다(담꽃 "테블릿 PC", "RFID(바코드, QR코드)").
checker(대조)와 sync(반영)가 함께 쓴다.
"""
from __future__ import annotations

import re

from hwpx_doc import norm

GENERIC_16 = ("제어시스템", "센서류", "RFID", "머신비전", "로봇")     # 1.6 양식의 분류 행(설비 행이 아니다)


def same_label(a: str, b: str) -> bool:
    """두 설비명의 표기가 같은가(낱말 사이 띄어쓰기까지 같다). 칸 안에서 줄을 바꾼 것("바코드\\n스캐너")은 띄어쓰기로 본다.

    표와 범례에서는 같은 설비의 명칭을 기준정보 표기로 통일한다(2026-11-24 사용자 결정). 본문 문장은 표기가 달라도 되므로
    띄어쓰기만 무시해 같은 설비로 보고 알리거나 고치지 않는다."""
    return " ".join(a.split()) == " ".join(b.split())


def table_label(doc_text: str | None, master_name: str) -> str:
    """표에 쓸 설비명: 문서 표기가 기준정보와 같으면 문서 글자(줄바꿈 유지), 다르면 기준정보 이름."""
    return doc_text if doc_text is not None and same_label(doc_text, master_name) else master_name


def is_category(name: str) -> bool:
    return any(norm(name).startswith(norm(g)) for g in GENERIC_16)


def _equipment(prj, ref: str):
    """설비 식별자 또는 기준정보 이름(띄어쓰기 무시)으로 설비를 찾는다."""
    return next((e for e in prj.equipment if e.id == ref), None) or \
        next((e for e in prj.equipment if norm(e.name) == norm(ref)), None)


def alias_map(form: dict, prj) -> dict[str, str]:
    """norm(문서 표기) -> norm(기준정보 이름). 기준정보에 없는 설비를 가리키면 뺀다."""
    out = {}
    for text, ref in (form.get("aliases") or {}).items():
        e = _equipment(prj, ref)
        if e is not None:
            out[norm(text)] = norm(e.name)
    return out


def group_map(form: dict, prj) -> dict[str, list]:
    """norm(문서 행 이름) -> [설비]. 기준정보에 없는 것은 뺀다."""
    out = {}
    for text, refs in (form.get("grouped_rows") or {}).items():
        es = [e for e in (_equipment(prj, r) for r in refs) if e is not None]
        if es:
            out[norm(text)] = es
    return out


def remap(rows: dict, amap: dict[str, str]) -> dict:
    """{norm(문서 이름): 값}을 별칭으로 기준정보 이름 열쇠로 바꾼다. 이미 기준정보 이름 행이 있으면 그 행을 둔다."""
    out = dict(rows)
    for k, v in rows.items():
        to = amap.get(k)
        if to and to not in rows:
            out.pop(k)
            out[to] = v
    return out


def one_edit_apart(a: str, b: str) -> bool:
    """띄어쓰기를 뺀 두 이름이 한 글자만 다른가(바꾸기·더하기·빼기). 세 글자 미만은 보지 않는다."""
    a, b = norm(a), norm(b)
    if a == b or min(len(a), len(b)) < 3 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def _words(name: str) -> set[str]:
    return {w for w in re.split(r"[\s(),/·]+", name) if len(w) >= 2}


def shares_word(master_name: str, row_name: str) -> bool:
    """기준정보 설비명의 낱말(두 글자 이상)이 문서 행 이름에 들어 있는가. 예: "무선 바코드 스캐너"와 "RFID(바코드, QR코드)".
    설비명을 붙여 쓴 경우("바코드스캐너", 광스틸 견적서)는 낱말로 나뉘지 않으므로, 행 이름의 낱말이 설비명에 들어 있는지도 본다.
    분류 이름 자체(RFID, 센서류 등)는 낱말로 치지 않는다."""
    row, name = norm(row_name), norm(master_name)
    if any(norm(w) in row for w in _words(master_name)):
        return True
    return any(norm(w) in name for w in _words(row_name) if not is_category(w))


def group_from_doc(doc_group: str, master_group: str) -> bool:
    """4.3 구분을 문서 것으로 둘지. 문서와 기준정보의 구분(띄어쓰기 무시, "구분/세부 구분")이 오타 수준(한 글자)으로 다르면 기준정보로
    고치고(메딕 "식별시스템 (RFID, 바코드" 닫는 괄호 빠짐), 분류 자체가 다르면 문서를 따른다.

    기준정보의 구분은 설비규격 분류표에서 자동으로 붙인 값이라(없으면 "자동화 설비") 사람이 쓴 문서의 구분보다 믿기 어렵다.
    2026-11-23 다른 업체 시험: 대성정공 "센서" -> "자동화 설비", 토백이젓갈·광스틸·해성메탈 "식별시스템 (RFID, 바코드)" ->
    "IT 시스템/식별시스템", 광스틸 관제모니터 "IT 시스템/디스플레이" -> "자동화 설비"로 바꿨다."""
    a, b = norm(doc_group), norm(master_group)
    return bool(a) and a != b and not one_edit_apart(a, b)


def candidate_for(master_name: str, doc_rows: list[str], category_rows: list[str] = ()) -> str | None:
    """기준정보 설비와 같은 설비일 수 있는 문서 행 이름(없으면 None). doc_rows: 기준정보에 없는 문서 행(금액이 있는 행),
    category_rows: 그중 분류 행(RFID 등). 오타 수준이거나, 분류 행이면 낱말을 함께 쓸 때."""
    for name in doc_rows:
        if one_edit_apart(master_name, name):
            return name
    for name in category_rows:
        if shares_word(master_name, name):
            return name
    return None
