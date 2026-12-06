"""사업계획서 양식 설정: 표·그림을 찾는 절 제목과 표의 열 이름을 사업(공고 양식)마다 바꾼다.

설정을 찾는 순서(뒤가 앞을 덮는다):
  1) 기본값 DEFAULT_FORM(제조AI특화 2026, 풀잎라인 문서와 같음)
  2) 저장소의 사업별 설정 forms/<base>.json (고객사 설정의 "base"로 고른다)
  3) 고객사 폴더의 form.json 에 적은 값
고객사 폴더에 form.json 이 없으면 기본값으로 동작한다(풀잎라인은 설정 없이 지금과 같다).

form.json 예: {"base": "정부일반형_2026"}  또는  {"base": "정부일반형_2026", "headings": {"t44": "N/W 구축비(D)"}}

설정은 문서에 붙여 쓴다(open_doc). 표를 찾는 함수는 문서만 받는 곳이 많으므로, 문서를 연 쪽이 그 고객사의 설정을 붙이고
찾는 쪽은 form_of(doc)로 읽는다. 설정이 붙지 않은 문서는 기본값을 쓴다. 설계: docs/form_config.md.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from hwpx_doc import HwpxDoc, Table

FORM_FILE = "form.json"                                  # 고객사 폴더
FORMS_DIR = Path(__file__).resolve().parent / "forms"    # 저장소에 두는 사업별 설정

DEFAULT_FORM = {
    "name": "제조AI특화 2026",
    # 표지(문서 앞쪽)에 이 낱말 가운데 하나가 있으면 이 사업의 양식으로 본다(양식 판별의 표지 점수, form_probe.score_form).
    # 비우면 이름에서 연도를 뺀 글자만 본다. 사업 이름이 표지에 그대로 나오지 않는 양식에 쓴다(2027 업종특화·지역성장 양식)
    "cover": [],
    # 이 양식에 원래 없는 항목(headings 의 이름). 없는 것을 문제로 알리지 않는다: 반영 창은 "이 양식에는 없는 항목입니다"로 보이고,
    # 대조는 그 표를 보지 않는다(2027 자율형공장: 1.6 표, HW 구성도, 표준연계가 없다)
    "absent": [],
    # 절 제목에서 찾는 글자(띄어쓰기 무시). 목록이면 앞에서부터 찾는다
    "headings": {
        "t16": "SW, HW 보유현황",                 # 1.6 SW·HW 보유현황(표)
        "t22": "도입예정 장비 세부내역",            # 2.2(표)
        "t43": "H/W 구입비(B)",                   # 4.3(표)
        "t44": "N/W 구축비",                      # 4.4(표)
        "t41": "4.1 총괄",                        # 4.1(표)
        "t42": ["S/W 구입·개발비", "S/W 개발비"],   # 4.2(표, 할인 행)
        "layout": "주요 장비 설치 위치도",          # 2.3 설치 위치도와 범례(그림)
        "hw": "HW 구성도",                        # 2.1 HW 구성도(그림)
        "collect": "데이터 집계 포인트",            # 2.7.1 데이터 집계 포인트(그림, 바꾸지 않는다)
        "plan_table": "AI 제조데이터 수집",         # 2.7.3 (계획) AI 제조데이터 수집·가공·처리·구축 방안(표)
        "goal_table": "주요 공정별 스마트",         # 1.4 주요 공정별 스마트化 추진 목표(표)
        "standard": "표준연계",                    # 2.8 표준연계
    },
    "discount_label": "할인",                     # 4.2 표에서 S/W 개발비를 조정하는 행의 첫 칸
    # 수집 표(plan_table)의 열 머리글: 대상 설비, 수집 장치, 공정, 데이터 항목, 데이터 유형, 수집 주기. 양식에 없는 열은 ""로 둔다.
    # 대조(check_collection_doc)는 equipment·device 만 쓰고, 가져오기(import_from_doc)는 location 을 뺀 나머지를 쓴다.
    # 제조AI특화 2.7.3 의 "수집기간"은 주기가 아니라 기간("사업기간 내 상시 수집")이므로 주기 열은 비운다.
    # location(설치 위치, 실 이름)은 전북지역특화형 2.5 표의 "위치" 열처럼 있는 양식에서만 적는다(2026-11-23). 2026-12-04 사용자 요청으로
    # 수집 그룹의 설치 위치를 없애 가져오기는 이 열을 읽지 않는다. 양식 판별(form_probe)과 설정 초안(form_setup)이 열을 알아보는 데만 쓴다.
    "plan_columns": {"equipment": "설비", "device": "디바이스", "process": "공정", "data": "데이터 개요",
                     "data_type": "데이터 유형", "cycle": "", "location": ""},
    # 1.6 보유현황에 기존 장비(기존 수량만 있는 설비) 행을 기대하는지. 기본은 기대하지 않는다(2026-11-24 사용자 결정):
    # 제조AI특화(상진, 대성정공, 서광테크)·정부일반형(광스틸) 문서에도 그 행이 없어 대조가 업체마다 3~7건을 잘못 알렸다.
    # 문서에 그 행이 있으면 값은 지금처럼 대조한다. 행을 기대하는 고객사만 form.json 에 true 로 적는다
    "t16_existing_rows": False,
    # 표별 금액 단위(원·천원·만원·백만원). 경기도형 H/W 구입비(7.1)·N/W 구축비(7.3)는 "원"이다(2026-11-23). 대조가 쓴다
    "units": {"t16": "백만원", "t22": "만원", "t43": "천원", "t44": "천원"},
    # 고객사 form.json 에 적는 설비명 대조(name_match.py, 3단계). aliases: {"문서 표기": "설비 식별자 또는 기준정보 이름"},
    # grouped_rows: {"1.6 문서 행 이름": ["설비 식별자 또는 이름", ...]}(한 행에 여러 설비를 적은 경우)
    "aliases": {},
    "grouped_rows": {},
}
_KEY = "_bpa_form"          # 문서 객체에 붙이는 속성 이름


class FormError(ValueError):
    """양식 설정 파일이 잘못되었다."""


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if k in ("headings", "plan_columns", "units"):
            if not isinstance(v, dict):
                raise FormError(f"양식 설정의 '{k}'는 {{이름: 값}} 꼴이어야 합니다")
            unknown = set(v) - set(DEFAULT_FORM[k])
            if unknown:
                raise FormError(f"양식 설정의 '{k}'에 모르는 이름이 있습니다: {sorted(unknown)}")
            out[k].update(v)
        elif k in ("name", "discount_label"):
            out[k] = v
        elif k in ("aliases", "grouped_rows"):
            ok = isinstance(v, dict) and all(isinstance(x, str) for x in v) and all(
                isinstance(y, str) if k == "aliases" else (isinstance(y, list) and all(isinstance(z, str) for z in y))
                for y in v.values())
            if not ok:
                raise FormError(f"양식 설정의 '{k}'는 " + ('{"문서 표기": "설비"}' if k == "aliases" else '{"문서 행": ["설비", ...]}')
                                + " 꼴이어야 합니다")
            out[k] = {**out.get(k, {}), **v}
        elif k == "t16_existing_rows":
            if not isinstance(v, bool):
                raise FormError("양식 설정의 't16_existing_rows'는 true 또는 false 여야 합니다")
            out[k] = v
        elif k == "cover":
            if not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                raise FormError("양식 설정의 'cover'는 글자 목록이어야 합니다")
            out[k] = list(v)
        elif k == "absent":
            if not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                raise FormError("양식 설정의 'absent'는 항목 이름 목록이어야 합니다")
            unknown = set(v) - set(DEFAULT_FORM["headings"])
            if unknown:
                raise FormError(f"양식 설정의 'absent'에 모르는 이름이 있습니다: {sorted(unknown)}")
            out[k] = list(v)
    return out


def preset_names() -> list[str]:
    """저장소에 둔 사업별 설정 이름(forms/*.json)."""
    return sorted(p.stem for p in FORMS_DIR.glob("*.json"))


def load_form(project_dir: str | Path | None) -> dict:
    """고객사 폴더의 양식 설정(없으면 기본값). 파일이 잘못되었으면 FormError."""
    form = copy.deepcopy(DEFAULT_FORM)
    if project_dir is None:
        return form
    p = Path(project_dir) / FORM_FILE
    if not p.exists():
        return form
    try:
        own = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise FormError(f"양식 설정 파일을 읽지 못했습니다({p}): {e}") from None
    base = own.get("base")
    if base:
        bp = FORMS_DIR / f"{base}.json"
        if not bp.exists():
            raise FormError(f"양식 설정 '{base}'이(가) 없습니다. 선택할 수 있는 것: {preset_names()}")
        form = _merge(form, json.loads(bp.read_text(encoding="utf-8")))
    return _merge(form, own)


def preset_form(name: str) -> dict:
    """저장소의 사업별 설정 하나(기본값 위에 덮어쓴 것). name 이 ""이면 기본값. 양식 판별(form_probe)이 하나씩 대어 본다."""
    form = copy.deepcopy(DEFAULT_FORM)
    if not name:
        return form
    bp = FORMS_DIR / f"{name}.json"
    if not bp.exists():
        raise FormError(f"양식 설정 '{name}'이(가) 없습니다. 선택할 수 있는 것: {preset_names()}")
    return _merge(form, json.loads(bp.read_text(encoding="utf-8")))


def own_settings(project_dir: str | Path | None) -> dict:
    """고객사 form.json 에 적은 값 그대로(없으면 {})."""
    p = Path(project_dir) / FORM_FILE if project_dir is not None else None
    if p is None or not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise FormError(f"양식 설정 파일을 읽지 못했습니다({p}): {e}") from None


def attach(doc: HwpxDoc, form: dict) -> HwpxDoc:
    setattr(doc, _KEY, form)
    return doc


def open_doc(path: str | Path, project_dir: str | Path | None) -> HwpxDoc:
    """문서를 열고 고객사의 양식 설정을 붙인다."""
    return attach(HwpxDoc(str(path)), load_form(project_dir))


def form_of(doc) -> dict:
    """문서에 붙은 양식 설정. 붙지 않았으면 기본값."""
    return getattr(doc, _KEY, None) or DEFAULT_FORM


def absent(doc) -> set[str]:
    """이 문서의 양식에 원래 없는 항목(양식 설정의 absent)."""
    return set(form_of(doc).get("absent") or [])


def heading(doc, key: str) -> str:
    """절 제목에서 찾는 글자. 목록이면 문서에 있는 첫 제목을, 하나도 없으면 목록의 첫째를 돌려준다
    (같은 사업 양식인데 문서마다 제목이 다른 경우: 2027 정부일반형 계열의 "H/W 구입비(C)"와 "H/W 구입비(B)")."""
    v = form_of(doc)["headings"][key]
    if not isinstance(v, list):
        return v
    for h in v:
        if doc.find_paragraph(h)[1] is not None:
            return h
    return v[0]


def find_table(doc, key: str) -> Table | None:
    """양식 설정의 제목(key) 다음에 처음 나오는 표. 제목이 목록이면 앞에서부터 찾는다."""
    v = form_of(doc)["headings"][key]
    for h in v if isinstance(v, list) else [v]:
        t = doc.table_after(h)
        if t is not None:
            return t
    return None
