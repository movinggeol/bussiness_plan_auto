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
    """기준정보 설비명의 낱말(두 글자 이상)이 문서 행 이름에 들어 있는가. 예: "무선 바코드 스캐너"와 "RFID(바코드, QR코드)"."""
    row = norm(row_name)
    return any(norm(w) in row for w in _words(master_name))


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
