"""새 공고 양식에서 설비 표·그림 절의 자리 찾기(양식 설정 만들기).

사업별 설정(poc/forms/*.json)에 없는 양식은 절 제목 글자가 달라 표나 그림 절을 찾지 못한다. 이 모듈은 설정에 기대지 않고 문서
자체에서 자리를 찾는다.

- outline(doc): 문서의 차례(제목, 표, 그림)를 뽑는다. 사람이 양식을 훑어볼 때 쓴다(bpa.py form-setup --outline).
- propose(doc): 항목(1.6·2.2·4.x 표, 2.1·2.3·데이터 집계 포인트·표준연계 그림)마다 제목 후보를 낱말로 찾고, 그 제목 다음의
  표·그림이 맞는 모양인지 확인해 양식 설정(headings, units, plan_columns)의 초안과 항목별 결과를 만든다.
- complete(doc, 고객사 폴더): 지금 설정으로 찾지 못하는 항목만 propose 로 찾아 고객사 form.json 에 적는다. 반영 창을 열 때
  판별(form_probe.auto_base) 다음에 한다. 그래서 설정에 없는 새 양식도 양식만 올려 초안을 만들 수 있다.
- as_preset(결과, 이름): 저장소에 둘 사업별 설정(poc/forms/<이름>.json)의 내용.

모두 결정적이며 Claude 를 부르지 않는다(자료를 밖으로 보내지 않는다). 설계: docs/form_setup.md
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from form_config import DEFAULT_FORM, FORM_FILE, find_table, form_of, heading, own_settings
from hwpx_doc import BULLETS, HP, NS, TOP_HEADING_MAX, HwpxDoc, Table, norm, para_text

# 항목: (설정의 이름, 화면에 보일 이름, 종류)
ITEMS = [
    ("t16", "1.6 SW·HW 보유현황 표", "table"),
    ("hw", "2.1 HW 구성도 그림", "figure"),
    ("t22", "2.2 도입예정 장비 세부내역 표", "table"),
    ("layout", "2.3 설치 위치도 그림", "figure"),
    ("collect", "데이터 집계 포인트 그림", "figure"),
    ("plan_table", "데이터 수집 표", "table"),
    ("standard", "표준연계 그림", "figure"),
    ("goal_table", "1.4 주요 공정별 추진 목표 표", "table"),
    ("t41", "4.1 사업비 총괄 표", "table"),
    ("t42", "4.2 S/W 구입·개발비 표", "table"),
    ("t43", "4.3 H/W 구입비 표", "table"),
    ("t44", "4.4 N/W 구축비 표", "table"),
]
LABEL = {k: label for k, label, _ in ITEMS}
KIND = {k: kind for k, _, kind in ITEMS}
# 꼭 있어야 하는 항목(설비 담당 영역). 그 밖의 항목(다른 담당자 표, 선택 절)은 없어도 알리지 않는다
REQUIRED = ("t16", "hw", "t22", "layout", "collect", "t41", "t43", "t44")

# 제목에 모두 들어 있어야 하는 낱말 묶음(띄어쓰기·대소문자·"/" 무시). 앞 묶음부터 본다
HINTS = {
    "t16": [("보유현황",)],
    "hw": [("HW", "구성도")],
    "t22": [("도입예정", "장비"), ("장비", "세부내역"), ("장비", "도입계획")],
    "layout": [("설치", "위치")],
    "collect": [("집계", "포인트")],
    "plan_table": [("제조데이터", "수집"), ("데이터", "집계표"), ("집계", "포인트"), ("데이터", "수집", "계획")],
    "standard": [("표준연계",), ("표준", "연계")],
    "goal_table": [("공정별", "스마트"), ("공정별", "자율화"), ("공정별", "추진")],
    "t41": [("총괄",), ("사업비", "내역")],
    "t42": [("SW", "개발비"), ("SW", "구입")],
    "t43": [("HW", "구입비")],
    "t44": [("NW", "구축비")],
}
HEADING_MAX = 90              # 제목으로 볼 문단의 최대 글자 수
_NUM = re.compile(r"^\s*\d+(\.\d+)+\.?\s*\S")
_TOP = re.compile(r"^\s*\d+\.(?!\d)\s*\S")          # 장 제목 "4. 사업비 내역"("4.1 총괄"은 아니다)
_PREFIX = re.compile(r"^\s*(?:\d+(?:\.\d+)*\.?|[%s])\s*" % re.escape(BULLETS))
_TAIL = re.compile(r"\s*(?:\(\s*예\s*시\s*\)|\*|※).*$")
_UNIT = re.compile(r"(백만원|천원|만원|원)")
_UNIT_NOTE = re.compile(r"단위\s*[:：]?\s*(백만원|천원|만원|원)")


def _fold(s: str) -> str:
    """낱말 비교용: 띄어쓰기를 없애고 대문자로, "/"를 뺀다("H/W 구성도" = "HW구성도")."""
    return norm(s).upper().replace("/", "")


def _outside(el) -> bool:
    return next(el.iterancestors(HP + "tc"), None) is None


def _level(text: str) -> int:
    """제목다움: 3 번호 제목("2.2 …"), 2 장 제목("4. …")·글머리표 제목("□ …"), 1 그 밖의 짧은 문단, 0 제목이 아님(안내 문장)."""
    t = text.strip()
    if _NUM.match(t):
        return 3
    if (_TOP.match(t) and len(t) <= TOP_HEADING_MAX) or t[:1] in BULLETS:
        return 2
    if t[:1] in "※*-→·(\"'“‘<[":
        return 0
    return 1 if len(t) <= 40 else 0


# ---------- 차례 ----------
def outline(doc: HwpxDoc) -> list[dict]:
    """문서 순서대로 제목·표·그림: {"kind": "heading"|"table"|"picture", …}. 표 안의 문단과 표 안의 표는 넣지 않는다.
    heading: {"text", "level"}, table: {"rows", "cols", "head": 첫 줄 칸 글자}, picture: {"href", "tag": 자동 생성 표시, "in_table"}."""
    items = {it.get("id"): it.get("href") for it in doc.manifest.iter("{%s}item" % NS["opf"])}
    toc = doc.toc_paragraphs()
    out = []
    for name in sorted(doc.sections, key=lambda n: int(re.findall(r"\d+", n)[0])):
        for el in doc.sections[name].iter(HP + "p", HP + "tbl", HP + "pic"):
            if el.tag == HP + "p":
                text = " ".join(para_text(el).split())
                if text and _outside(el) and el not in toc and len(text) <= HEADING_MAX and _level(text) >= 2:
                    out.append({"kind": "heading", "text": text, "level": _level(text)})
            elif el.tag == HP + "tbl":
                if _outside(el):
                    t = Table(el)
                    head = [" ".join(c.text.split()) for c in sorted(t.cells(), key=lambda c: c.col) if c.row == 0]
                    out.append({"kind": "table", "rows": t.rows, "cols": t.cols, "head": head})
            else:
                img = el.find(".//hc:img", NS)
                com = el.find("hp:shapeComment", NS)
                first = ((com.text or "") if com is not None else "").split("\n", 1)[0].strip()
                out.append({"kind": "picture", "href": items.get(img.get("binaryItemIDRef")) if img is not None else None,
                            "tag": first if first.startswith("bpa:") else "", "in_table": not _outside(el)})
    return out


def outline_text(doc: HwpxDoc) -> str:
    """차례를 사람이 읽는 글로: 제목은 들여쓰기 없이, 표·그림은 들여 써서 한 줄씩."""
    lines = []
    for e in outline(doc):
        if e["kind"] == "heading":
            lines.append(("" if e["level"] == 3 or not e["text"][:1] in BULLETS else "  ") + e["text"])
        elif e["kind"] == "table":
            lines.append(f"      [표 {e['rows']}x{e['cols']}] " + " | ".join(h[:16] for h in e["head"][:12]))
        else:
            lines.append("      [그림" + (" 표 안" if e["in_table"] else "") + f"] {e['href']}" + (f" ({e['tag']})" if e["tag"] else ""))
    return "\n".join(lines)


# ---------- 표·그림 확인 ----------
def _check_table(key: str, t: Table) -> tuple[int, str]:
    """제목 다음의 표가 이 항목의 표인지: (2 반영할 수 있는 모양 | 1 이 항목의 표지만 구성이 다름 | 0 다른 표, 설명)."""
    from table_layout import PAIR, read_16, read_22, read_cost
    cells = t.cells()
    head = [norm(c.text) for c in cells if c.row == 0]
    top = "".join(norm(c.text) for c in cells if c.row <= 2)
    if key == "t16":
        problems = read_16(t)
        block = any(c.col == 0 and norm(c.text).startswith("설비(H/W)") for c in cells)
        if not problems and block:
            return 2, "읽음"
        return (1, "; ".join(problems) or "'설비(H/W)' 칸이 없습니다") if "보유" in top or block else (0, "")
    if key == "t22":
        lay = read_22(t, verify=False)
        if lay.ok and (lay.qty_style == PAIR or "수량" in top):
            n = len([k for k in lay.process_cols if k != norm("합계")])
            return 2, ("신규·기존 두 칸" if lay.qty_style == PAIR else "한 칸 + 괄호") + f" 표기, 공정 열 {n}개"
        return (1, lay.reason) if "수량" in top and "단가" in top else (0, "")
    if key == "t41":
        total = any(norm(c.text).startswith("총사업비") for c in cells)
        if total and {"정부지원금", "합계"} <= set(head):
            return 2, "읽음"
        return (1, "표 구성이 다릅니다('정부지원금'·'합계' 열 없음)") if total else (0, "")
    if key == "t42":
        return (2, "읽음") if any(w in top for w in ("기능점수", "S/W구입비", "모듈")) else (0, "")
    if key in ("t43", "t44"):
        problems = read_cost(t)
        if not problems:
            return 2, "읽음"
        return (1, "; ".join(problems)) if any(h.startswith("품명") for h in head) else (0, "")
    if key == "goal_table":
        return (2, "읽음") if "공정" in top and any(w in top for w in ("스마트", "적용", "자율화")) else (0, "")
    if key == "plan_table":
        return (2, "읽음") if any(w in top for w in ("설비", "장비")) and "데이터" in top else (0, "")
    return 0, ""


def _check_figure(doc: HwpxDoc, name: str, p) -> tuple[int, str]:
    pics = doc.pictures_in_section_para(name, p)
    return (2, f"그림 {len(pics)}개") if pics else (1, "절에 그림이 없습니다")


@dataclass
class Candidate:
    key: str
    name: str            # 구역 파일 이름
    p: object            # 제목 문단
    text: str            # 제목 글자
    level: int           # 제목다움(_level)
    grade: int           # 2 맞는 모양, 1 있지만 구성이 다름(그림은 절에 그림 없음), 0 아님
    detail: str
    order: int           # 문서 순서


def candidates(doc: HwpxDoc, keys=None) -> dict[str, list[Candidate]]:
    """항목마다 제목 후보(좋은 순서). 표 밖 문단 가운데 HINTS 의 낱말이 든 제목다운 문단이고, 차례(목차) 줄은 뺀다."""
    keys = [k for k, _, _ in ITEMS] if keys is None else list(keys)
    toc = doc.toc_paragraphs()
    paras = []
    for name, p in doc.iter_paragraphs():
        if not _outside(p) or p in toc:
            continue
        text = " ".join(para_text(p).split())
        if text and len(text) <= HEADING_MAX and _level(text) > 0:
            paras.append((name, p, text, _fold(text)))
    out: dict[str, list[Candidate]] = {}
    for key in keys:
        hits = []
        for order, (name, p, text, folded) in enumerate(paras):
            if not any(all(w in folded for w in words) for words in HINTS[key]):
                continue
            if KIND[key] == "table":
                t = doc.table_after_para(name, p)
                grade, detail = _check_table(key, t) if t is not None else (0, "제목 다음에 표가 없습니다")
            else:
                grade, detail = _check_figure(doc, name, p)
            hits.append(Candidate(key, name, p, text, _level(text), grade, detail, order))
        out[key] = sorted(hits, key=lambda c: (-c.grade, -c.level, c.order))
    return out


def _core(text: str) -> str:
    """제목에서 번호·글머리표와 뒤의 "(예시)"·주석을 뺀 글자. "2.6 (선택사항) 표준연계 * 표준가점…" -> "(선택사항) 표준연계"."""
    return _TAIL.sub("", _PREFIX.sub("", text, count=1)).strip()


def setting_text(doc: HwpxDoc, c: Candidate) -> str:
    """양식 설정에 적을 제목 글자: 이 문단을 처음으로 찾는 가장 짧은 글자. 기본 설정의 글자로 찾아지면 그것을 쓴다.
    번호는 되도록 빼지만(작성 중 절 번호가 바뀔 수 있다), 번호 없이는 다른 문단이 먼저 잡히면 번호를 넣는다("4.1 총괄")."""
    v = DEFAULT_FORM["headings"][c.key]
    core = _core(c.text)
    numbered = _TAIL.sub("", c.text).strip()
    for text in [*(v if isinstance(v, list) else [v]), re.sub(r"^\([^)]*\)\s*", "", core), core, numbered, c.text]:
        if text and doc.find_paragraph(text)[1] is c.p:
            return text
    return c.text


# ---------- 단위·열 이름 ----------
def _unit_of(doc: HwpxDoc, key: str, c: Candidate) -> str:
    """표의 금액 단위(모르면 ""): 머리글 칸의 괄호 글자("추정 단가 (만원)"), 표 제목의 글자, 앞쪽 장 제목의 "(단위 : 천원 …)"."""
    t = doc.table_after_para(c.name, c.p)
    if t is None:
        return ""
    cells = t.cells()
    word = {"t16": "추정금액", "t22": "단가"}.get(key)
    for cell in cells:
        text = norm(cell.text)
        if cell.row <= 2 and (word in text if word else text.startswith(("단가", "소계"))):
            m = re.search(r"\((백만원|천원|만원|원)\)", text)
            if m:
                return m.group(1)
    if key in ("t43", "t44"):
        row1 = [norm(x.text) for x in cells if x.row == 1]
        if "원" in row1 or "천원" in row1:                 # 자리 글자로 단위만 적은 표(2027 자율형공장: 단가 "원", 소계 "원")
            return "원" if "원" in row1 else "천원"
        m = _UNIT_NOTE.search(c.text)
        if m:
            return m.group(1)
        prev = None                                        # 앞쪽 장 제목("4. 사업비 내역 (단위 : 천원 / VAT 별도)")
        for _, p in doc.iter_paragraphs():
            if p is c.p:
                break
            if _outside(p):
                text = para_text(p)
                if _TOP.match(text) and len(text.strip()) <= HEADING_MAX:
                    prev = text
        m = _UNIT_NOTE.search(prev or "")
        if m:
            return m.group(1)
    return ""


ROLES = (("equipment", ("설비",), True), ("device", ("디바이스", "수집장치", "장비"), False), ("process", ("공정",), True),
         ("data", ("데이터개요", "데이터종류", "수집데이터", "데이터항목"), False), ("data_type", ("데이터유형",), False),
         ("cycle", ("수집주기", "전송주기"), False), ("location", ("위치", "설치위치"), True))


def _plan_columns(doc: HwpxDoc, c: Candidate) -> dict[str, str]:
    """수집 표의 열 머리글을 역할(대상 설비, 수집 장치, 공정, 데이터 항목, 데이터 유형, 수집 주기, 설치 위치)에 맞춘다. 없는 역할은 ""."""
    t = doc.table_after_para(c.name, c.p)
    heads = [" ".join(x.text.split()).rstrip("*").strip() for x in sorted(t.cells(), key=lambda x: x.col) if x.row == 0] if t else []
    out, used = {}, set()
    for role, words, exact in ROLES:
        hit = next((h for h in heads if h not in used and (norm(h) in words if exact else any(w in norm(h) for w in words))), "")
        out[role] = hit
        if hit:
            used.add(hit)
    return out


# ---------- 설정 초안 ----------
def propose(doc: HwpxDoc, keys=None) -> dict:
    """문서에서 항목마다 자리를 찾아 양식 설정 초안을 만든다.

    {"headings": {항목: 제목 글자}, "units": {표: 단위}, "plan_columns": {역할: 열 머리글} 또는 None,
     "items": [{"key", "label", "kind", "status": "ok"|"partial"|"none", "heading": 문서의 제목 문단 글자, "text": 설정에 적을 글자,
                "detail", "others": [다른 후보 제목]}]}
    status: ok 는 표·그림이 맞는 모양, partial 은 제목은 찾았지만 표 구성이 다르거나 절에 그림이 없음, none 은 찾지 못함."""
    cands = candidates(doc, keys)
    out = {"headings": {}, "units": {}, "plan_columns": None, "items": []}
    for key, _, kind in ITEMS:
        if key not in cands:
            continue
        good = [c for c in cands[key] if c.grade > 0]
        item = {"key": key, "label": LABEL[key], "kind": kind, "status": "none", "heading": "", "text": "", "detail": "",
                "others": [c.text for c in cands[key][:4]]}
        if good:
            best = good[0]
            text = setting_text(doc, best)
            item.update(status="ok" if best.grade == 2 else "partial", heading=best.text, text=text, detail=best.detail,
                        others=[c.text for c in cands[key] if c is not best][:3])
            out["headings"][key] = text
            if key in ("t16", "t22", "t43", "t44"):
                unit = _unit_of(doc, key, best)
                if unit:
                    out["units"][key] = unit
            if key == "plan_table":
                out["plan_columns"] = _plan_columns(doc, best)
        elif not cands[key]:
            item["detail"] = "제목 후보가 없습니다"
        else:
            item["detail"] = "제목 후보는 있지만 그 아래에 맞는 표가 없습니다"
        out["items"].append(item)
    return out


def missing_keys(doc: HwpxDoc) -> list[str]:
    """문서에 붙은 양식 설정으로 찾지 못하는 항목: 표는 제목 다음의 표가 없음, 그림은 절 제목이 없음."""
    out = []
    for key, _, kind in ITEMS:
        if kind == "table":
            if find_table(doc, key) is None:
                out.append(key)
        elif doc.find_paragraph(heading(doc, key))[1] is None:
            out.append(key)
    return out


def complete(doc: HwpxDoc, project_dir) -> list[str]:
    """지금 설정으로 찾지 못하는 항목의 제목을 문서에서 찾아 고객사 form.json 에 적는다. 적은 것을 문장으로 돌려준다(없으면 []).

    - 설비 담당 영역의 필수 항목(REQUIRED: 1.6, 2.1, 2.2, 2.3, 데이터 집계 포인트 그림, 4.1, 4.3, 4.4)만 적는다. 다른 담당자의
      표와 선택 절(수집 표, 1.4 표, 4.2, 표준연계)은 문서를 쓰면서 자리가 달라질 수 있어 자동으로 정하지 않는다(사업별 설정에서 정한다).
    - 이미 찾는 항목은 건드리지 않는다. 고객사 form.json 에 사람이 적어 둔 제목도 바꾸지 않는다.
    - 표를 새로 찾았고 금액 단위를 읽었으면 units 도 적는다(이미 적혀 있으면 둔다).
    적은 뒤에는 문서에 붙은 설정이 이전 것이므로 문서를 다시 열어야 한다(form_config.open_doc)."""
    if project_dir is None:
        return []
    miss = [k for k in missing_keys(doc) if k in REQUIRED]
    if not miss:
        return []
    found = propose(doc, miss)
    own = own_settings(project_dir)
    heads = dict(own.get("headings") or {})
    units = dict(own.get("units") or {})
    done = []
    current = form_of(doc)
    for it in found["items"]:
        key = it["key"]
        if it["status"] == "none" or key in heads:
            continue
        heads[key] = it["text"]
        done.append(f"{it['label']}: '{it['heading']}'" + ("" if it["status"] == "ok" else f"({it['detail']})"))
        unit = found["units"].get(key)
        if unit and key not in units and unit != current.get("units", {}).get(key):
            units[key] = unit
    if not done:
        return []
    own["headings"] = heads
    if units:
        own["units"] = units
    p = Path(project_dir) / FORM_FILE
    p.write_text(json.dumps(own, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return done


def as_preset(result: dict, name: str) -> dict:
    """propose 결과로 저장소의 사업별 설정(poc/forms/<이름>.json) 내용을 만든다. 기본 설정과 같은 값은 적지 않는다."""
    out: dict = {"name": name}
    heads = {k: v for k, v in result["headings"].items()
             if v not in (DEFAULT_FORM["headings"][k] if isinstance(DEFAULT_FORM["headings"][k], list) else [DEFAULT_FORM["headings"][k]])}
    if heads:
        out["headings"] = heads
    units = {k: v for k, v in result["units"].items() if DEFAULT_FORM["units"].get(k) != v}
    if units:
        out["units"] = units
    if result["plan_columns"] and result["plan_columns"] != DEFAULT_FORM["plan_columns"]:
        out["plan_columns"] = result["plan_columns"]
    return out


def report_lines(result: dict) -> list[str]:
    """propose 결과를 사람이 읽는 줄로(명령줄, 설정 절차의 확인 단계)."""
    mark = {"ok": "찾음", "partial": "확인 필요", "none": "없음"}
    lines = []
    for it in result["items"]:
        need = "" if it["key"] in REQUIRED else " (선택)"
        if it["status"] == "none":
            lines.append(f"[{mark['none']}] {it['label']}{need}: {it['detail']}"
                         + (f" / 후보: {', '.join(it['others'])}" if it["others"] else ""))
        else:
            lines.append(f"[{mark[it['status']]}] {it['label']}{need}: '{it['heading']}' -> 설정 \"{it['text']}\" ({it['detail']})")
    if result["units"]:
        lines.append("금액 단위: " + ", ".join(f"{LABEL[k].split(' ')[0]} {v}" for k, v in result["units"].items()))
    if result["plan_columns"]:
        lines.append("수집 표 열: " + ", ".join(f"{k}={v or '-'}" for k, v in result["plan_columns"].items()))
    return lines
