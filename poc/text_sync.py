"""본문 문장 속 설비 값 감지·수정(표 밖 영역).

합의한 규칙:
- 값만 바뀐 경우(모델 표기, 문장 속 수량, 설비 목록 줄)는 다른 담당의 문장이라도 자동으로 고친다.
- 설비가 추가·삭제된 경우 문장은 고치지 않고 '확인 필요'로 알린다(문장 흐름이 바뀌므로 사람이 판단).
설비명은 띄어쓰기를 무시하고 찾는다. 수정전후 대비표 구역과 이미 동기화한 표는 건드리지 않는다.
"""
from __future__ import annotations

import re

from checker import MODEL_TOKEN_RE, _heading_of
from equipment import Project
from form_config import find_table
from hwpx_doc import HP, HwpxDoc, norm, para_text, replace_in_paragraph

OWNED_TABLE_KEYS = ("t16", "t22", "t43", "t44", "t41")   # 설비 담당 표(양식 설정 form_config 의 이름)
# 설비 구성이 바뀌면 고쳐야 하는 그림이 있는 절. 뒤의 셋은 다른 담당(양재혁 님) 절로 알리기만 한다
# (2.5 AI 통합시스템 구성도·기존 시스템과의 통합 계획에 수집장치·Edge PC·PLC, 2.9 기능구성도에 "설비 데이터" 모듈이 나온다).
# 설비 구성이 바뀌었을 때 그림을 확인할 절 알림의 머리(sync_run._without_layout_section 이 이 글자로 찾는다)
PICTURE_NOTE = "[확인 필요] 설비 구성이 바뀌었습니다. 이번에 다시 그리지 않은 아래 절의 그림에 설비가 있으면 함께 고치십시오"
PICTURE_SECTIONS = ("HW 구성도", "주요 장비 설치 위치도", "데이터 집계 포인트", "표준연계",
                    "AI 통합시스템 구성도", "기존 시스템과의 통합 계획", "솔루션 기능 구성도")
QTY_UNITS = r"(?:대|개|set|SET|EA|ea|식)"
MAX_NOTES_PER_ITEM = 8


_WORD = "0-9A-Za-z가-힣"


def name_pattern(name: str, tail: bool = True) -> str:
    """설비명을 띄어쓰기와 관계없이 찾는 정규식 조각. 앞에 글자가 붙은 일치('관제모니터'의 '모니터')와, 영문·숫자로 끝나는 명칭에
    영문·숫자가 이어 붙은 일치('PCB'의 'PC')는 뺀다(2026-12-02 전사 점검). 한글로 끝나면 조사가 붙으므로 뒤는 보지 않는다.
    tail 이 거짓이면 뒤는 보지 않는다(수량 표기는 뒤에 붙는 글자를 qty_pattern 이 따로 정한다)."""
    n = norm(name)
    core = r"\s*".join(re.escape(ch) for ch in n)
    tail = r"(?![0-9A-Za-z])" if tail and n and re.match(r"[0-9A-Za-z]", n[-1]) else ""
    return f"(?<![{_WORD}]){core}{tail}"


def model_pattern(token: str) -> re.Pattern:
    """모델 표기 하나. 더 긴 표기 안의 일치('XGB-10' 안의 'XGB-1')는 뺀다(2026-12-02 전사 점검)."""
    return re.compile(rf"(?<![0-9A-Za-z\-]){re.escape(token)}(?![0-9A-Za-z\-])")


def longer_names(name: str, names) -> list[re.Pattern]:
    """이 설비명을 품은 다른(더 긴) 설비명들의 정규식. '태블릿 PC' 안의 'PC' 처럼 다른 설비를 가리키는 일치를 가려낸다."""
    k = norm(name)
    return [re.compile(name_pattern(n)) for n in dict.fromkeys(names) if k and k in norm(n) and norm(n) != k]


def inside_other(text: str, start: int, end: int, longer: list[re.Pattern]) -> bool:
    """text[start:end] 가 더 긴 다른 설비명의 일치 안에 들어 있는가."""
    return any(m.start() <= start and end <= m.end() for pat in longer for m in pat.finditer(text))


def mentions(name: str, text: str, longer: list[re.Pattern]) -> re.Match | None:
    """다른 설비명 안이 아닌 첫 언급."""
    return next((m for m in re.finditer(name_pattern(name), text) if not inside_other(text, m.start(), m.end(), longer)), None)


QTY_SEP = r"(?:\(|:|：|총|x|X|×)?"     # 설비명과 수량 사이 표기: "설비(2대)", "설비 총 2대", "설비: 2식", "설비 x 2EA"


def qty_pattern(name: str, old_q: str) -> re.Pattern:
    """문장 속 수량: 설비명 뒤에 (띄어쓰기, 괄호·'총'·콜론·곱셈 표기 하나) 이전 수량과 단위가 붙은 곳. 그룹 1은 수량 앞, 2는 단위.
    설비명 뒤의 경계는 보지 않는다: 뒤에 올 수 있는 것은 구분 표기와 수량뿐이다('CCTV2대', 'PLCx1EA'도 고친다, 2026-12-02 점검)."""
    return re.compile(f"({name_pattern(name, tail=False)}\\s*{QTY_SEP}\\s*){re.escape(old_q)}(\\s*{QTY_UNITS})")


def scan_paragraphs(doc: HwpxDoc):
    """감지·수정 대상 문단: 대비표 구역과 설비 담당 표 안의 문단을 뺀 나머지."""
    skip = set()
    for root in doc.sections.values():
        if any("수정전후대비표" in norm(para_text(p)) for p in root.iter(HP + "p")):
            skip.update(root.iter(HP + "p"))
    for key in OWNED_TABLE_KEYS:
        t = find_table(doc, key)
        if t is not None:
            skip.update(t.tbl.iter(HP + "p"))
    return [p for _, p in doc.iter_paragraphs() if p not in skip]


def mention_index(doc: HwpxDoc, names: list[str]) -> dict[str, dict[str, int]]:
    """설비명 -> {제목: 언급 횟수}. 표 밖 본문에서 설비가 어디에 나오는지 보여 준다."""
    heads = _heading_of(doc)
    out: dict[str, dict[str, int]] = {n: {} for n in names}
    pats = {n: re.compile(name_pattern(n)) for n in names}
    for p in scan_paragraphs(doc):
        txt = para_text(p)
        for n, pat in pats.items():
            k = len(pat.findall(txt))
            if k:
                h = heads.get(p) or "문서 앞부분"
                out[n][h] = out[n].get(h, 0) + k
    return out


def build_delta(old22: dict, new22: dict, total_new_col, old43: dict, new43: dict) -> dict:
    """표 동기화의 이전·이후 행으로 '무엇이 바뀌었는지'를 뽑는다.
    지운 설비는 같은 명칭의 행이 반영 뒤 표에 하나도 남지 않은 것만 본다. 같은 명칭 설비 둘 중 하나를 지우면 지운 행의 열쇠("명칭#+1")만
    없어지는데, 이를 지운 설비로 보아 남아 있는 설비를 본문 목록에서 빼고 '삭제된 설비'로 알렸다(2026-12-02 점검)."""
    kept = {norm(v["_name"]) for v in new22.values()}
    delta = {"removed": [old22[k]["_name"] for k in old22 if k not in new22 and norm(old22[k]["_name"]) not in kept],
             "added": [new22[k]["_name"] for k in new22 if k not in old22],
             "qty": {}, "tokens": {}}
    for k in new22:
        if k in old22 and total_new_col is not None:
            a, b = str(old22[k].get(total_new_col, "")).strip(), str(new22[k].get(total_new_col, "")).strip()
            if a != b and a.isdigit() and b.isdigit():
                delta["qty"][new22[k]["_name"]] = (a, b)
    for k in new43:
        if k in old43:
            a = set(MODEL_TOKEN_RE.findall(old43[k]["규격"])) - set(MODEL_TOKEN_RE.findall(new43[k]["규격"]))
            b = set(MODEL_TOKEN_RE.findall(new43[k]["규격"])) - set(MODEL_TOKEN_RE.findall(old43[k]["규격"]))
            if len(a) == 1 and len(b) == 1:
                delta["tokens"][a.pop()] = (b.pop(), new43[k]["_name"])
    return delta


def sync_text(doc: HwpxDoc, prj: Project, delta: dict, changes: list, notes: list[str], Change) -> None:
    heads = _heading_of(doc)
    paras = scan_paragraphs(doc)

    def where(p):
        return heads.get(p) or "문서 앞부분"

    all_names = [e.name for e in prj.equipment] + delta["removed"] + delta["added"]

    # 1) 모델 표기: 이전 모델 코드가 본문에 남아 있으면 새 코드로 바꾼다
    for old_tok, (new_tok, item) in delta["tokens"].items():
        pat = model_pattern(old_tok)
        for p in paras:
            for before, after in replace_in_paragraph(p, pat, new_tok):
                changes.append(Change(where(p), item, "모델 표기(본문)", before, after))

    # 2) 문장 속 수량: '설비명 2대', '설비명(2대)', '설비명 총 2대' 처럼 이전 수량이 붙어 있으면 새 수량으로 바꾼다
    for name, (old_q, new_q) in delta["qty"].items():
        pat = qty_pattern(name, old_q)
        longer = longer_names(name, all_names)

        def repl(m):                              # 다른(더 긴) 설비명 안의 일치는 그대로 둔다('태블릿 PC 1대'의 'PC')
            end = m.start() + re.match(name_pattern(name, tail=False), m.group(1)).end()
            return m.group() if inside_other(m.string, m.start(), end, longer) else f"{m.group(1)}{new_q}{m.group(2)}"
        for p in paras:
            for before, after in replace_in_paragraph(p, pat, repl):
                changes.append(Change(where(p), name, "수량(본문)", before, after))

    # 3) 설비 목록 줄: '설치 하드웨어 : A, B 외' 는 자동화 설비 목록에서 나오는 값이므로 맞춘다
    auto = [e.name for e in prj.hw_items if e.new_total and norm(e.group) == norm("자동화 설비")]
    others = [e for e in prj.hw_items if e.new_total and e.name not in auto]
    listed = auto or [e.name for e in others[:1]]
    # 이번 반영에서 뺀 설비는 문장에서 빼고, 넣은 자동화 설비는 끝에 붙인다. 나머지(순서, 띄어쓰기, 사람이 적은 다른 설비, "외")는
    # 그대로 둔다. 넣고 뺀 설비가 없으면 문장을 고치지 않는다. 전에는 목록을 통째로 다시 써서, 설비 변경이 없는 상진 V6.0 의
    # "압출기 및 AI 비전 검사기 외"를 "비전 검사기 외"로 바꾸고, 광스틸은 순서와 설비가 함께 바뀌었다(2026-11-23 시험)
    auto_keys = {norm(n) for n in auto}
    added_auto = [n for n in delta["added"] if norm(n) in auto_keys]
    if listed and (delta["removed"] or added_auto):
        pat = re.compile(r"(설치\s*하드웨어\s*:\s*)(.+?)\s*$")
        for p in paras:
            m = pat.search(para_text(p))
            if not m:
                continue
            line = m.group(2)
            tail = re.search(r"\s*외$", line)
            parts = [x.strip() for x in re.split(r"\s*,\s*|\s+및\s+", line[:tail.start()] if tail else line) if x.strip()]
            kept = [x for x in parts if not any(mentions(n, x, longer_names(n, all_names)) for n in delta["removed"])]
            more = [n for n in added_auto if not any(re.search(name_pattern(n), x) for x in kept)]
            if len(kept) == len(parts):           # 뺀 것이 없으면 사람이 쓴 문장("A 및 B")을 그대로 두고 뒤에만 붙인다
                want = (line[:tail.start()] if tail else line) + "".join(f", {n}" for n in more) + (" 외" if tail else "")
            elif kept + more:
                want = ", ".join(kept + more) + (" 외" if tail else "")
            else:                                 # 문장의 설비가 모두 빠졌다: 지금의 자동화 설비 목록으로 쓴다
                want = ", ".join(listed) + (" 외" if len(listed) < len(auto) + len(others) else "")
            if norm(line) != norm(want):
                for before, after in replace_in_paragraph(p, pat, lambda mm: mm.group(1) + want):
                    changes.append(Change(where(p), "설치 하드웨어", "설비 목록(본문)", before.strip(), after.strip()))

    # 4) 삭제된 설비가 본문에 남아 있는 곳: 고치지 않고 알린다
    for name in delta["removed"]:
        longer = longer_names(name, all_names)
        hits = [(where(p), para_text(p).strip()) for p in paras if mentions(name, para_text(p), longer)]
        for sec, txt in hits[:MAX_NOTES_PER_ITEM]:
            m = mentions(name, txt, longer)
            a = max(0, m.start() - 18)
            notes.append(f"[확인 필요] 삭제된 설비 '{name}' 언급: {sec} / …{txt[a:m.end() + 18]}…")
        if len(hits) > MAX_NOTES_PER_ITEM:
            notes.append(f"[확인 필요] 삭제된 설비 '{name}' 언급이 {len(hits) - MAX_NOTES_PER_ITEM}곳 더 있습니다")

    # 5) 추가된 설비가 본문에 한 번도 나오지 않으면 알린다
    idx = mention_index(doc, delta["added"])
    for name in delta["added"]:
        if not idx[name]:
            notes.append(f"[확인 필요] 추가된 설비 '{name}'이(가) 본문 문장에 없습니다(서술 추가 여부 확인)")

    # 6) 그림은 글자를 읽을 수 없으므로, 설비 구성이 바뀌면 설비 그림이 있는 절을 알린다
    if delta["removed"] or delta["added"] or delta["qty"]:
        secs = []
        for key in PICTURE_SECTIONS:
            _, p = doc.find_paragraph(key)
            if p is not None:
                secs.append(para_text(p).strip())
        if secs:
            notes.append(PICTURE_NOTE + ": " + "; ".join(secs))
