"""동기화 변경 목록으로 '사업계획서 수정전후 대비표' 초안(HWPX)을 만든다.

양식: 기획팀 라이브러리 '0. 사업계획서 수정전후 대비표_업체명.hwp' 를 HWPX 로 바꾼 파일.
표는 '페이지 | 수정 전 | 수정 후' 3열이며, 변경이 있는 절마다 한 행을 쪽 번호 순으로 쓴다.
쪽 번호는 결과 PDF 에서 절 제목(표의 절과 본문 문장을 고친 절)을 찾아 읽고, 찾지 못하면 'OOp'로 남긴다.
변경 사유는 사람이 써야 하므로 작성법 규칙대로 빨간 글씨 '나중에 작성'으로 남긴다.
"""
from __future__ import annotations

import copy
import re

from hwpx_doc import HP, NS, HwpxDoc, Table, delete_row, norm, para_text, set_para_text, set_tc_lines

LAYOUT_FIELDS = ("쪽 경계 나눔",)          # 내용 변경이 아니므로 대비표에 넣지 않는다
TODO_TEXT = "(변경 사유: 나중에 작성)"
BODY_ROW_HEIGHT = 6000                   # 최소 높이(내용에 따라 한글이 늘린다)


def _line_diff(before: str, after: str) -> tuple[list[str], list[str]]:
    """여러 줄 글자에서 서로 다른 줄만 남긴다(띄어쓰기 무시)."""
    b, a = before.split("\n"), after.split("\n")
    nb, na = {norm(x) for x in b}, {norm(x) for x in a}
    return [x for x in b if norm(x) not in na and x.strip()], [x for x in a if norm(x) not in nb and x.strip()]


def summarize(changes) -> list[tuple[str, list[str], list[str]]]:
    """[(절, 수정 전 줄 목록, 수정 후 줄 목록)] 을 절이 처음 나온 순서로 만든다."""
    out: dict[str, tuple[list[str], list[str]]] = {}
    for c in changes:
        if c.field in LAYOUT_FIELDS:
            continue
        before, after = out.setdefault(c.section, ([], []))
        if c.field == "행 추가":
            before.append(f"- {c.item}: 없음")
            after.append(f"- {c.item} 추가 ({c.after})")
        elif c.field == "행 삭제":
            before.append(f"- {c.item} ({c.before})")
            after.append(f"- {c.item} 삭제")
        elif "\n" in c.before or "\n" in c.after:
            b, a = _line_diff(c.before, c.after)
            before.append(f"- {c.item} {c.field}:")
            before += [f"   {x}" for x in b] or ["   (해당 줄 없음)"]
            after.append(f"- {c.item} {c.field}:")
            after += [f"   {x}" for x in a] or ["   (해당 줄 삭제)"]
        else:
            before.append(f"- {c.item} {c.field}: {c.before or '(빈칸)'}")
            after.append(f"- {c.item} {c.field}: {c.after or '(빈칸)'}")
    return [(sec, b, a) for sec, (b, a) in out.items()]


def by_page(rows, pages: dict[str, str] | None):
    """행을 쪽 번호 순으로 놓는다(쪽을 모르는 절은 뒤로, 같은 쪽은 원래 순서). 쪽 번호가 없으면 그대로 둔다."""
    if not pages:
        return rows

    def key(row):
        m = re.search(r"\d+", pages.get(row[0]) or "")
        return int(m.group()) if m else float("inf")
    return sorted(rows, key=key)


def _red_char_id(doc: HwpxDoc, like_height: str = "1100") -> str | None:
    hdr = doc.data["Contents/header.xml"].decode("utf-8")
    found = re.findall(r'<hh:charPr id="(\d+)" height="(\d+)" textColor="#FF0000"', hdr)
    for cid, h in found:
        if h == like_height:
            return cid
    return found[0][0] if found else None


def _black_like(doc: HwpxDoc, char_id: str) -> str | None:
    """char_id 가 빨간 글씨면 같은 크기의 검정 글자 모양 id 를 돌려준다(없으면 None)."""
    hdr = doc.data["Contents/header.xml"].decode("utf-8")
    props = {cid: (h, color.upper()) for cid, h, color in
             re.findall(r'<hh:charPr id="(\d+)" height="(\d+)" textColor="(#[0-9A-Fa-f]{6})"', hdr)}
    if props.get(char_id, ("", ""))[1] != "#FF0000":
        return None
    same = [cid for cid, (h, color) in props.items() if h == props[char_id][0] and color == "#000000"]
    return same[0] if same else None


def build_change_table(template: str, out_path: str, changes, company: str, business: str,
                       pages: dict[str, str] | None = None, supplier: str = "주식회사 큐이노텍") -> int:
    """대비표 초안을 저장하고 표에 쓴 행(절) 수를 돌려준다."""
    rows = by_page(summarize(changes), pages)
    doc = HwpxDoc(template)
    root = next(iter(doc.sections.values()))
    for p in root.iter(HP + "p"):
        if next(p.iterancestors(HP + "tc"), None) is not None:
            continue
        txt = norm(para_text(p))
        if txt.endswith("수정전후대비표"):
            set_para_text(p, f"{business} 사업계획서 수정전후 대비표")
            for run in p.findall("hp:run", NS):          # 양식 제목의 안내용 빨간 글씨를 같은 크기의 검정으로
                black = _black_like(doc, run.get("charPrIDRef"))
                if black:
                    run.set("charPrIDRef", black)
        elif txt.startswith("○도입기업명"):
            set_para_text(p, f"○ 도입기업명 : {company}")
        elif txt.startswith("○공급기업명"):
            set_para_text(p, f"○ 공급기업명 : {supplier}")
    t = Table(next(root.iter(HP + "tbl")))
    body_first = 1
    while t.rows - body_first > max(len(rows), 1):
        delete_row(t, t.rows - 1)
    while t.rows - body_first < len(rows):
        t.insert_row_after(t.rows - 1)
    red = _red_char_id(doc)
    normal = t.cell(body_first, 1).paragraphs[0].find("hp:run", NS).get("charPrIDRef")
    for i, (sec, before, after) in enumerate(rows or [("변경 없음", ["-"], ["-"])]):
        r = body_first + i
        page = (pages or {}).get(sec)
        cells = {c: t.cell(r, c) for c in range(3)}
        set_tc_lines(cells[0].tc, [f"{page}p" if page else "OOp", sec])
        set_tc_lines(cells[1].tc, before)
        set_tc_lines(cells[2].tc, after + ["", TODO_TEXT])
        for c in range(3):
            for p in cells[c].paragraphs:               # 양식의 예시 글자색(빨강)을 본문 색으로 되돌린다
                for run in p.findall("hp:run", NS):
                    run.set("charPrIDRef", normal)
            cells[c].tc.find("hp:cellSz", NS).set("height", str(BODY_ROW_HEIGHT))
        if red:
            for run in cells[2].paragraphs[-1].findall("hp:run", NS):
                run.set("charPrIDRef", red)
    doc.save(out_path)
    return len(rows)
