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
    # 수집 표(plan_table)의 열 머리글: 대상 설비 열, 수집 장치 열. 양식에 없는 열은 ""로 둔다
    "plan_columns": {"equipment": "설비", "device": "디바이스"},
}
_KEY = "_bpa_form"          # 문서 객체에 붙이는 속성 이름


class FormError(ValueError):
    """양식 설정 파일이 잘못되었다."""


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if k in ("headings", "plan_columns"):
            if not isinstance(v, dict):
                raise FormError(f"양식 설정의 '{k}'는 {{이름: 값}} 꼴이어야 합니다")
            unknown = set(v) - set(DEFAULT_FORM[k])
            if unknown:
                raise FormError(f"양식 설정의 '{k}'에 모르는 이름이 있습니다: {sorted(unknown)}")
            out[k].update(v)
        elif k in ("name", "discount_label"):
            out[k] = v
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
            raise FormError(f"양식 설정 '{base}'이(가) 없습니다. 고를 수 있는 것: {preset_names()}")
        form = _merge(form, json.loads(bp.read_text(encoding="utf-8")))
    return _merge(form, own)


def attach(doc: HwpxDoc, form: dict) -> HwpxDoc:
    setattr(doc, _KEY, form)
    return doc


def open_doc(path: str | Path, project_dir: str | Path | None) -> HwpxDoc:
    """문서를 열고 고객사의 양식 설정을 붙인다."""
    return attach(HwpxDoc(str(path)), load_form(project_dir))


def form_of(doc) -> dict:
    """문서에 붙은 양식 설정. 붙지 않았으면 기본값."""
    return getattr(doc, _KEY, None) or DEFAULT_FORM


def heading(doc, key: str) -> str:
    """절 제목에서 찾는 글자(목록이면 첫째)."""
    v = form_of(doc)["headings"][key]
    return v[0] if isinstance(v, list) else v


def find_table(doc, key: str) -> Table | None:
    """양식 설정의 제목(key) 다음에 처음 나오는 표. 제목이 목록이면 앞에서부터 찾는다."""
    v = form_of(doc)["headings"][key]
    for h in v if isinstance(v, list) else [v]:
        t = doc.table_after(h)
        if t is not None:
            return t
    return None
