"""HWPX 문서를 읽고 고치는 최소 모듈 (P0 기술 검증용).

HWPX는 zip 안에 OWPML XML이 들어 있는 형식이다.
- 본문: Contents/section*.xml (문단 hp:p > 글자 묶음 hp:run > 글자 hp:t)
- 표: hp:tbl > hp:tr > hp:tc (셀 위치 hp:cellAddr, 병합 hp:cellSpan)
- 그림: hp:pic 의 binaryItemIDRef 가 Contents/content.hpf 목록의 id 를 가리키고, 실제 파일은 BinData/ 아래에 있다.
"""
from __future__ import annotations

import copy
import io
import re
import time
import zipfile
from dataclasses import dataclass, field

from lxml import etree

NS = {
    "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    "opf": "http://www.idpf.org/2007/opf/",
    "hh": "http://www.hancom.co.kr/hwpml/2011/head",
}
HEADER = "Contents/header.xml"
HP = "{%s}" % NS["hp"]
HC = "{%s}" % NS["hc"]
XML_DECL = b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
SECTION_RE = re.compile(r"Contents/section\d+\.xml")


def norm(s: str | None) -> str:
    """띄어쓰기(공백 전체)를 없앤 비교용 문자열. 설비 명칭 대조 규칙과 같다."""
    return re.sub(r"\s+", "", s or "")


_NUMBERED = re.compile(r"^\s*\d+\.\d+(\.\d+)*\.?\s+\S")      # 번호 제목: "2.4 …", "2.7.1 …"
_TOP_NUMBERED = re.compile(r"^\s*\d+\.\s+\S")                 # 장 제목: "5. 추진조직 및 업무분장"
TOP_HEADING_MAX = 40          # 장 제목으로 볼 문단의 최대 글자 수(번호로 시작하는 긴 문장은 제목이 아니다)
_TOC_LINE = re.compile(r"^\s*\d+(\.\d+)*\.?\s+\S.*\D\s*\d{1,3}\s*$")   # 차례 줄: 번호 제목 뒤에 쪽 번호("2.3. 시설·장비 구축·도입계획 00")
TOC_RUN = 4                   # 차례 줄이 이만큼 이어지면 차례(목차)로 본다
BULLETS = "□■○●◦❍▢◇◆▶▷"      # 제목 앞의 글머리표(양식의 소제목)
BULLET_RANK = {**dict.fromkeys("□■▢◇◆", 1), **dict.fromkeys("○●◦❍", 2), **dict.fromkeys("▶▷", 3)}   # 작을수록 큰 제목
PRINT_DPI = 300               # 문서에 넣는 그림 파일에 적는 해상도 정보(print_ready)
# 그림 메뉴에서 올린 그림에 적는 해상도 정보(2026-12-07 사용자 요청: 올린 그림의 화질 유지). 한글 PDF 는 놓인 크기 × 이 값까지만
# 화소를 남기므로, 300dpi 로 적으면 17cm 틀에 놓인 3200화소 그림이 PDF 에서 2000화소로 줄었다. 1200dpi 는 긴 변 4000화소
# (layout.UPLOAD_MAX)가 8.5cm 틀에 놓여도 줄지 않는 값이다. 한글은 원래 화소보다 늘리지 않으므로 PDF 가 커지지 않는다
UPLOAD_DPI = 1200
# 그림 파일을 바꿀 때 그림 틀 맞추기(HwpxDoc.fit_frames). 틀 안에 비율대로 넣은 너비가 원래 틀 너비의 FIT_MIN 배보다 작으면
# 너무 작다고 보고 너비를 둔 채 높이를 늘린다(자리가 모자라면 한글이 다음 쪽으로 넘긴다). FIT_TOL: 같다고 보는 차이(비율·잘라 보이기)
FIT_MIN = 0.8
FIT_TOL = 0.005


def print_ready(payload: bytes, dpi: int = PRINT_DPI) -> bytes:
    """그림 파일(PNG, BMP, JPEG)에 해상도 정보(dpi)를 적어 돌려준다. 화소는 그대로이고 형식을 모르면 그대로 돌려준다.

    한글의 PDF 저장은 그림을 "문서에 놓인 크기 × 그림 파일에 적힌 해상도"의 화소로 다시 만든다(원래 화소보다 늘리지는 않는다).
    해상도 정보가 없는 PNG·BMP 는 96dpi(JPEG 는 72dpi)로 보아, 도구가 2000px 로 그린 HW 구성도가 PDF 에서 563px 로 줄어
    그림 안 글자를 읽을 수 없었다(2026-11-25 2027 양식 PDF 확인: 양식 원본 그림은 144dpi 가 적혀 있어 줄지 않았다).
    300dpi 로 적으면 놓인 크기에서 300dpi 까지 원래 화소가 남는다. 문서에서의 그림 크기는 XML(hp:sz 등)이 정하므로 바뀌지 않는다.
    """
    import struct
    import zlib
    ppm = round(dpi / 0.0254)                       # 1m 당 화소 수
    try:
        if payload[:8] == b"\x89PNG\r\n\x1a\n":    # PNG: IHDR 바로 뒤에 pHYs 를 넣는다(이미 있으면 바꾼다)
            out, pos, done = [payload[:8]], 8, False
            while pos + 8 <= len(payload):
                size = struct.unpack(">I", payload[pos:pos + 4])[0]
                kind, chunk = payload[pos + 4:pos + 8], payload[pos:pos + 12 + size]
                pos += 12 + size
                if kind == b"pHYs":
                    continue
                out.append(chunk)
                if kind == b"IHDR" and not done:
                    data = struct.pack(">IIB", ppm, ppm, 1)
                    out.append(struct.pack(">I", len(data)) + b"pHYs" + data + struct.pack(">I", zlib.crc32(b"pHYs" + data) & 0xFFFFFFFF))
                    done = True
            return b"".join(out) if done else payload
        if payload[:2] == b"BM" and len(payload) > 46 and struct.unpack("<I", payload[14:18])[0] >= 40:   # BMP: 정보 머리의 가로·세로 해상도
            return payload[:38] + struct.pack("<ii", ppm, ppm) + payload[46:]
        if payload[:4] == b"\xff\xd8\xff\xe0" and payload[6:11] == b"JFIF\x00":                         # JPEG(JFIF): 밀도 단위와 값
            return payload[:13] + struct.pack(">BHH", 1, dpi, dpi) + payload[18:]
    except (struct.error, IndexError):
        pass
    return payload


def is_section_break(text: str) -> bool:
    """절이 바뀌는 제목 문단의 글자인가: "2.4 …" 같은 번호 제목이거나 짧은 장 제목("5. 추진조직 및 업무분장")."""
    return bool(_NUMBERED.match(text) or (_TOP_NUMBERED.match(text) and len(text.strip()) <= TOP_HEADING_MAX))


def para_text(p) -> str:
    """문단의 글자만 이어 붙인다. 문단 안에 든 표·그림의 글자는 넣지 않는다."""
    out = []
    for run in p.findall("hp:run", NS):
        for el in run:
            if el.tag == HP + "t":
                out.append("".join(el.itertext()))
    return "".join(out)


@dataclass
class Cell:
    row: int
    col: int
    rowspan: int
    colspan: int
    tc: etree._Element = field(repr=False)

    @property
    def paragraphs(self):
        return self.tc.find("hp:subList", NS).findall("hp:p", NS)

    @property
    def text(self) -> str:
        return "\n".join(para_text(p) for p in self.paragraphs)

    @property
    def formula(self):
        """셀 안의 계산식 필드(hp:fieldBegin type=FORMULA). 없으면 None."""
        return self.tc.find(".//hp:fieldBegin[@type='FORMULA']", NS)


class Table:
    def __init__(self, tbl):
        self.tbl = tbl

    @property
    def rows(self) -> int:
        return int(self.tbl.get("rowCnt"))

    @property
    def cols(self) -> int:
        return int(self.tbl.get("colCnt"))

    def cells(self) -> list[Cell]:
        out = []
        for tr in self.tbl.findall("hp:tr", NS):
            for tc in tr.findall("hp:tc", NS):
                a = tc.find("hp:cellAddr", NS)
                s = tc.find("hp:cellSpan", NS)
                out.append(Cell(int(a.get("rowAddr")), int(a.get("colAddr")),
                                int(s.get("rowSpan")), int(s.get("colSpan")), tc))
        return out

    def cell(self, row: int, col: int) -> Cell | None:
        """(row, col) 을 덮는 셀. 병합 셀이면 병합의 시작 셀을 돌려준다."""
        for c in self.cells():
            if c.row <= row < c.row + c.rowspan and c.col <= col < c.col + c.colspan:
                return c
        return None

    def grid_text(self) -> list[list[str]]:
        g = [["" for _ in range(self.cols)] for _ in range(self.rows)]
        for c in self.cells():
            if c.row < self.rows and c.col < self.cols:
                g[c.row][c.col] = c.text
        return g

    def insert_row_after(self, row: int) -> list[Cell]:
        """row 행을 복제해 바로 아래에 넣는다.

        - 복제한 행 아래의 셀은 rowAddr 을 1씩 내린다.
        - 위쪽에서 내려와 row 행을 덮는 병합 셀은 rowSpan 을 1 늘린다(새 행도 같은 병합에 포함).
        - row 행에서 시작하는 병합 셀(rowSpan>1)은 아직 지원하지 않는다.
        """
        trs = self.tbl.findall("hp:tr", NS)
        src_tr = None
        for tr in trs:
            tcs = tr.findall("hp:tc", NS)
            if tcs and int(tcs[0].find("hp:cellAddr", NS).get("rowAddr")) == row:
                src_tr = tr
                break
        if src_tr is None:
            raise ValueError(f"{row} 행에서 시작하는 셀이 없습니다")
        for c in self.cells():
            if c.row == row and c.rowspan > 1:
                raise NotImplementedError("복제할 행에서 시작하는 세로 병합 셀은 지원하지 않습니다")
        for c in self.cells():
            if c.row > row:
                c.tc.find("hp:cellAddr", NS).set("rowAddr", str(c.row + 1))
            elif c.row < row < c.row + c.rowspan:
                c.tc.find("hp:cellSpan", NS).set("rowSpan", str(c.rowspan + 1))
        new_tr = copy.deepcopy(src_tr)
        for tc in new_tr.findall("hp:tc", NS):
            tc.find("hp:cellAddr", NS).set("rowAddr", str(row + 1))
        src_tr.addnext(new_tr)
        self.tbl.set("rowCnt", str(self.rows + 1))
        return [c for c in self.cells() if c.row == row + 1]


def delete_row(table: "Table", row: int) -> None:
    """row 행을 지운다.

    - 지울 행에서 시작하는 세로 병합 셀은 다음 행으로 옮기고 rowSpan 을 1 줄인다.
    - 위에서 내려와 row 행을 덮는 병합 셀은 rowSpan 을 1 줄인다.
    - 아래 행들의 rowAddr 을 1씩 올린다.
    """
    trs = {int(tr.findall("hp:tc", NS)[0].find("hp:cellAddr", NS).get("rowAddr")): tr
           for tr in table.tbl.findall("hp:tr", NS) if tr.findall("hp:tc", NS)}
    tr_del, tr_next = trs[row], trs.get(row + 1)
    for c in table.cells():
        if c.row == row and c.rowspan > 1:
            if tr_next is None:
                raise ValueError("다음 행이 없어 병합 셀을 옮길 수 없습니다")
            after = [tc for tc in tr_next.findall("hp:tc", NS)
                     if int(tc.find("hp:cellAddr", NS).get("colAddr")) > c.col]
            if after:
                after[0].addprevious(c.tc)
            else:
                tr_next.append(c.tc)
            c.tc.find("hp:cellAddr", NS).set("rowAddr", str(row + 1))
            c.tc.find("hp:cellSpan", NS).set("rowSpan", str(c.rowspan - 1))
        elif c.row < row < c.row + c.rowspan:
            c.tc.find("hp:cellSpan", NS).set("rowSpan", str(c.rowspan - 1))
    table.tbl.remove(tr_del)
    for c in table.cells():
        if c.row > row:
            c.tc.find("hp:cellAddr", NS).set("rowAddr", str(c.row - 1))
    table.tbl.set("rowCnt", str(table.rows - 1))


def col_widths(table: "Table") -> list[int]:
    """열마다 너비(HWPUNIT). 가로 병합이 없는 셀에서 읽고, 단독 셀이 없는 열은 병합 셀 너비를 나눠 정한다."""
    w: list[int | None] = [None] * table.cols
    cells = table.cells()
    for c in cells:
        if c.colspan == 1 and c.col < table.cols and w[c.col] is None:
            w[c.col] = int(c.tc.find("hp:cellSz", NS).get("width"))
    for c in cells:
        span = range(c.col, min(c.col + c.colspan, table.cols))
        missing = [k for k in span if w[k] is None]
        if missing:
            known = sum(w[k] for k in span if w[k] is not None)
            share = (int(c.tc.find("hp:cellSz", NS).get("width")) - known) // len(missing)
            for k in missing:
                w[k] = share
    return [x or 0 for x in w]


def set_col_widths(table: "Table", widths: list[int]) -> None:
    """열 너비를 바꾼다. 셀 너비는 덮는 열 너비의 합, 표 너비는 전체 합이 된다. 너비가 바뀐 셀의 줄 배치 정보는 지운다."""
    for c in table.cells():
        z = c.tc.find("hp:cellSz", NS)
        new = sum(widths[c.col:c.col + c.colspan])
        if int(z.get("width")) != new:
            z.set("width", str(new))
            for p in c.tc.iter(HP + "p"):
                drop_lineseg(p)
    sz = table.tbl.find("hp:sz", NS)
    if sz is not None:
        sz.set("width", str(sum(widths)))


def _col_overlap(table: "Table", col: int, end: int, extend_ok: bool) -> None:
    """[col, end) 열과 일부만 겹치는 병합 셀이 있으면 ValueError. extend_ok: 범위 왼쪽 끝에서 시작해 오른쪽으로 넘는 셀도 허용."""
    for c in table.cells():
        s, e = c.col, c.col + c.colspan
        inside = col <= s and e <= end
        covers = s < col and e >= end or (extend_ok and s == col and e > end)
        if e > col and s < end and not inside and not covers:
            raise ValueError(f"{col}~{end - 1} 열과 일부만 겹치는 병합 셀이 있어 열을 바꿀 수 없습니다({c.row}행 {c.col}열)")


def delete_cols(table: "Table", col: int, n: int = 1) -> None:
    """col 부터 n 개 열을 지운다.

    - 지울 열 안에만 있는 셀은 지우고, 지울 열을 모두 덮는 가로 병합 셀은 colSpan 을 n 줄인다.
    - 지울 열과 일부만 겹치는 병합 셀이 있으면 ValueError(그대로 두면 표 모양이 깨진다).
    - 오른쪽 셀의 colAddr 을 n 당긴다. 표는 지운 열 너비만큼 좁아진다(set_col_widths 로 다시 나눌 수 있다).
    계산식 안의 칸 주소는 고치지 않는다.
    """
    end = col + n
    widths = col_widths(table)
    _col_overlap(table, col, end, extend_ok=False)
    for c in table.cells():
        s, e = c.col, c.col + c.colspan
        if col <= s and e <= end:
            c.tc.getparent().remove(c.tc)
        elif s < col and e >= end:
            c.tc.find("hp:cellSpan", NS).set("colSpan", str(c.colspan - n))
        elif s >= end:
            c.tc.find("hp:cellAddr", NS).set("colAddr", str(s - n))
    table.tbl.set("colCnt", str(table.cols - n))
    set_col_widths(table, widths[:col] + widths[end:])


def duplicate_cols(table: "Table", col: int, n: int = 1) -> None:
    """col 부터 n 개 열을 복제해 바로 오른쪽에 넣는다(예: 공정 열 한 쌍을 늘린다).

    - 그 열 안에만 있는 셀은 복제해 같은 행의 원래 셀 뒤에 넣는다. 그 열을 모두 덮는 병합 셀은 colSpan 을 n 늘린다.
    - 일부만 겹치는 병합 셀이 있으면 ValueError. 오른쪽 셀의 colAddr 을 n 밀고, 새 열은 원래 열과 너비가 같다(표가 넓어진다).
    계산식 안의 칸 주소는 고치지 않는다.
    """
    end = col + n
    widths = col_widths(table)
    _col_overlap(table, col, end, extend_ok=True)
    for tr in table.tbl.findall("hp:tr", NS):
        last = None
        copies = []
        for tc in tr.findall("hp:tc", NS):
            s = int(tc.find("hp:cellAddr", NS).get("colAddr"))
            e = s + int(tc.find("hp:cellSpan", NS).get("colSpan"))
            if col <= s and e <= end:
                new = copy.deepcopy(tc)
                new.find("hp:cellAddr", NS).set("colAddr", str(s + n))
                copies.append(new)
                last = tc
            elif s < col and e >= end or s == col and e > end:
                tc.find("hp:cellSpan", NS).set("colSpan", str(e - s + n))
            elif s >= end:
                tc.find("hp:cellAddr", NS).set("colAddr", str(s + n))
        for new in reversed(copies):
            last.addnext(new)
    table.tbl.set("colCnt", str(table.cols + n))
    set_col_widths(table, widths[:end] + widths[col:end] + widths[end:])


def set_tc_lines(tc, lines: list[str]) -> None:
    """셀(hp:tc)의 글자를 여러 줄로 바꾼다. 첫 문단의 서식을 복제해 줄마다 문단 하나씩 만든다."""
    sub = tc.find("hp:subList", NS)
    ps = sub.findall("hp:p", NS)
    proto = ps[0]
    for p in ps:
        sub.remove(p)
    for line in (lines or [""]):
        p = copy.deepcopy(proto)
        for ctrl in p.findall(".//hp:ctrl", NS):
            ctrl.getparent().remove(ctrl)
        set_para_text(p, line)
        sub.append(p)


SLOT_MIN_AREA = 0.25          # 그림 자리로 쓰는 최소 넓이: 절에서 가장 큰 그림 넓이에 대한 비(HwpxDoc.slot_picture)


def _pic_area(pic) -> int:
    """그림이 문서에 놓인 넓이(hp:sz, 없으면 hp:curSz 의 가로x세로, HWPUNIT). 크기 정보가 없으면 0."""
    for name in ("hp:sz", "hp:curSz"):
        el = pic.find(name, NS)
        if el is not None:
            try:
                return int(el.get("width", 0)) * int(el.get("height", 0))
            except ValueError:
                return 0
    return 0


def set_picture_tag(pic, tag: str, note: str = "") -> None:
    """그림 설명문(개체 속성의 설명) 첫 줄에 표시를 남긴다. 한글에서 다시 저장해도 유지된다."""
    com = pic.find("hp:shapeComment", NS)
    if com is None:
        com = etree.SubElement(pic, HP + "shapeComment")
    com.text = tag + ("\n" + note if note else "")


def add_bookmark(p, name: str) -> None:
    """문단 p 의 끝(줄 배치 정보 앞)에 책갈피 name 을 넣는다. 화면에는 보이지 않는다.
    한글 2024 에서 열어 .hwpx 로 저장해도, .hwp 를 거쳐 다시 .hwpx 로 바꿔도 남는 것을 확인했다(2026-11-25, docs/doc_import.md 3.1)."""
    first = p.find(HP + "run")
    run = etree.Element(HP + "run", charPrIDRef=first.get("charPrIDRef", "0") if first is not None else "0")
    etree.SubElement(etree.SubElement(run, HP + "ctrl"), HP + "bookmark", name=name)
    ls = p.find(HP + "linesegarray")
    if ls is not None:
        ls.addprevious(run)
    else:
        p.append(run)


def drop_lineseg(p) -> None:
    """한글이 계산해 둔 줄 배치 정보를 지워, 열 때 다시 계산하게 한다."""
    for ls in p.findall("hp:linesegarray", NS):
        p.remove(ls)


def set_para_text(p, text: str) -> None:
    """문단 글자를 바꾼다. 첫 글자 묶음(run)의 서식을 유지하고 나머지 글자는 지운다.

    계산식·누름틀 같은 필드가 든 문단은 다루지 않는다(set_formula_result, set_field_text 를 쓴다).
    구역·단 설정 같은 다른 컨트롤은 그대로 두고 글자만 바꾼다.
    """
    if p.find(".//hp:fieldBegin", NS) is not None:
        raise ValueError("필드가 든 문단은 set_para_text 로 바꾸지 않습니다")
    runs = p.findall("hp:run", NS)
    first_t = None
    for run in runs:
        for t in run.findall("hp:t", NS):
            if first_t is None:
                first_t = t
            else:
                run.remove(t)
    if first_t is None:
        run = runs[0] if runs else etree.SubElement(p, HP + "run")
        first_t = etree.SubElement(run, HP + "t")
    for child in list(first_t):
        first_t.remove(child)
    first_t.text = text
    drop_lineseg(p)


def set_cell_text(cell: Cell, text: str) -> None:
    """셀 글자를 바꾼다. 첫 문단만 남기고 나머지 문단은 지운다."""
    ps = cell.paragraphs
    set_para_text(ps[0], text)
    sub = cell.tc.find("hp:subList", NS)
    for p in ps[1:]:
        sub.remove(p)


NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def cell_number(text: str) -> float:
    """셀 글자에서 첫 숫자를 읽는다(쉼표·단위 무시). 숫자가 없으면 0. 한글 계산식과 같은 방식."""
    m = NUM_RE.search(text.replace(" ", ""))
    return float(m.group().replace(",", "")) if m else 0.0


NUMBER_CELL_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?[^\d]{0,3}")


def is_number_cell(text: str) -> bool:
    """칸 전체가 숫자(뒤에 '개', '천원', '%' 같은 짧은 단위 허용)인가. 방향 인자(LEFT·ABOVE 등)는 이런 칸만 계산에 넣는다.

    한글은 방향 인자에서 글자 칸을 건너뛴다. 광스틸 V5.0 의 4.3 소계 "=PRODUCT(LEFT)"는 왼쪽의 구분·품명·규격 칸을 빼고
    단가 × 수량("2개")만 곱한 91,320 인데, 글자 칸을 0 으로 넣으면 0 이 된다(2026-11-23)."""
    return bool(NUMBER_CELL_RE.fullmatch("".join(text.split())))


def col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


class FormulaError(ValueError):
    pass


DIRECTIONS = ("ABOVE", "BELOW", "LEFT", "RIGHT")


def eval_formula(expr: str, value_at, cur_row: int, cur_col: int, size: tuple[int, int] | None = None) -> float:
    """한글 표 계산식을 계산한다.

    지원: 셀 참조(A1, ?3 처럼 ?는 현재 열/행), 범위(A1:B3), 함수 SUM·AVG·AVERAGE·PRODUCT·MIN·MAX,
    함수 인자의 방향(ABOVE·BELOW·LEFT·RIGHT: 같은 열의 위·아래 또는 같은 행의 왼쪽·오른쪽 칸 전부, 정부일반형 양식이 쓴다),
    사칙연산과 괄호. value_at(row, col) 은 0부터 세는 위치의 숫자를 돌려준다. size(행 수, 열 수)는 방향 인자에 필요하다.
    value_at 이 None 을 돌려준 칸(숫자가 아닌 칸, is_number_cell)은 방향 인자에서는 빼고 셀 참조·범위에서는 0 으로 본다.
    """
    raw_at = value_at
    value_at = lambda r, c: raw_at(r, c) or 0.0      # noqa: E731
    src = expr.strip().lstrip("=")
    toks = re.findall(r"ABOVE|BELOW|LEFT|RIGHT|[A-Z]+\(|[A-Z?]+[0-9?]+(?::[A-Z?]+[0-9?]+)?|\d+(?:\.\d+)?|[-+*/(),]",
                      src.upper())
    if "".join(toks) != src.upper().replace(" ", ""):
        raise FormulaError(f"해석할 수 없는 계산식: {expr}")
    pos = 0

    def ref(tok):
        m = re.fullmatch(r"([A-Z]+|\?)([0-9]+|\?)", tok)
        c = cur_col if m.group(1) == "?" else col_index(m.group(1))
        r = cur_row if m.group(2) == "?" else int(m.group(2)) - 1
        return r, c

    def values(tok):
        if ":" in tok:
            (r1, c1), (r2, c2) = (ref(x) for x in tok.split(":"))
            return [value_at(r, c) for r in range(min(r1, r2), max(r1, r2) + 1)
                    for c in range(min(c1, c2), max(c1, c2) + 1)]
        return [value_at(*ref(tok))]

    def direction(tok):
        if size is None:
            raise FormulaError(f"표 크기를 모르고 방향 인자를 계산할 수 없습니다: {expr}")
        rows, cols = size
        cells = {"ABOVE": [(r, cur_col) for r in range(cur_row)],
                 "BELOW": [(r, cur_col) for r in range(cur_row + 1, rows)],
                 "LEFT": [(cur_row, c) for c in range(cur_col)],
                 "RIGHT": [(cur_row, c) for c in range(cur_col + 1, cols)]}[tok]
        return [v for v in (raw_at(r, c) for r, c in cells) if v is not None]

    def peek():
        return toks[pos] if pos < len(toks) else None

    def take():
        nonlocal pos
        pos += 1
        return toks[pos - 1]

    def expr_():
        v = term()
        while peek() in ("+", "-"):
            v = v + term() if take() == "+" else v - term()
        return v

    def term():
        v = factor()
        while peek() in ("*", "/"):
            v = v * factor() if take() == "*" else v / factor()
        return v

    def factor():
        t = take()
        if t == "-":
            return -factor()
        if t == "(":
            v = expr_()
            take()
            return v
        if t.endswith("("):
            fn, args = t[:-1], []
            while peek() != ")":
                a = peek()
                if a in DIRECTIONS:
                    take()
                    args += direction(a)
                elif re.fullmatch(r"[A-Z?]+[0-9?]+(:[A-Z?]+[0-9?]+)?", a or ""):
                    take()
                    args += values(a)
                else:
                    args.append(expr_())
                if peek() == ",":
                    take()
            take()
            if fn == "SUM":
                return sum(args)
            if fn in ("AVG", "AVERAGE"):
                return sum(args) / len(args) if args else 0.0
            if fn == "PRODUCT":
                out = 1.0
                for a in args:
                    out *= a
                return out
            if fn == "MIN":
                return min(args)
            if fn == "MAX":
                return max(args)
            raise FormulaError(f"지원하지 않는 함수: {fn}")
        if re.fullmatch(r"\d+(\.\d+)?", t):
            return float(t)
        return values(t)[0]

    return expr_()


def format_result(value: float, fmt: str | None) -> str:
    """ResultFormat(예: '%g,')에 맞춰 결과를 글자로 만든다. ','는 천 단위 쉼표."""
    fmt = fmt or "%g"
    m = re.search(r"\.(\d+)f", fmt)
    if m:
        s = f"{value:.{int(m.group(1))}f}"
    elif abs(value - round(value)) < 1e-9:
        s = str(int(round(value)))
    else:
        s = f"{value:.6f}".rstrip("0").rstrip(".")
    if "," in fmt:
        whole, _, frac = s.partition(".")
        sign = "-" if whole.startswith("-") else ""
        whole = f"{int(whole.lstrip('-')):,}"
        s = sign + whole + ("." + frac if frac else "")
    return s


def recalc_table(table: "Table", apply: bool = True, cols: set[int] | None = None) -> list[dict]:
    """표의 계산식을 모두 다시 계산한다. 값이 바뀐(또는 표시값과 다른) 셀 목록을 돌려준다.

    계산식끼리 서로 참조할 수 있으므로 값이 더 바뀌지 않을 때까지 반복한다.
    apply=False 이면 문서는 그대로 두고 결과만 돌려준다(감지용).
    cols 를 주면 그 열의 계산식 칸만 고치고 돌려준다(다른 담당자 표에서 고친 열만 다시 계산할 때).
    자기 칸을 참조하는 계산식(순환 참조)은 계산하지 않고 저장된 값을 둔다. apply=False 일 때만 {"self_ref": True}로 알린다.
    반복 계산이 자기 값을 계속 더해 엉뚱한 값이 되었다(2026-11-23, 경기도형 2.2 "=SUM(D?:K?)"가 자기 합계 열을 포함).
    """
    cells = table.cells()
    vals: dict[tuple[int, int], float] = {}
    for c in cells:
        vals[(c.row, c.col)] = cell_number(c.text)
    fcells = [c for c in cells if c.formula is not None]
    # 숫자가 아닌 칸(글자, 빈 칸): 방향 인자(LEFT·ABOVE 등)에서 뺀다. 계산식 칸은 결과가 숫자이므로 넣는다
    not_number = {(c.row, c.col) for c in cells if c.formula is None and not is_number_cell(c.text)}
    results: dict[tuple[int, int], float] = {}
    self_ref: set[tuple[int, int]] = set()
    for _ in range(10):
        changed = False
        for c in fcells:
            key = (c.row, c.col)
            if key in self_ref:
                continue
            prm = formula_params(c.formula)
            hit = []

            def at(r, k, key=key, hit=hit):
                if (r, k) == key:
                    hit.append(True)
                if (r, k) in not_number or (r, k) not in vals:     # 글자 칸, 병합된 칸이 덮은 자리
                    return None
                return vals.get((r, k), 0.0)
            v = eval_formula(prm.get("Formula") or "", at, c.row, c.col, (table.rows, table.cols))
            if hit:                                  # 자기 칸을 참조: 저장된 값을 그대로 둔다
                self_ref.add(key)
                results[key] = vals[key]
                continue
            if results.get((c.row, c.col)) != v:
                results[(c.row, c.col)] = v
                vals[(c.row, c.col)] = v
                changed = True
        if not changed:
            break
    report = []
    for c in fcells:
        if cols is not None and c.col not in cols:
            continue
        prm = formula_params(c.formula)
        if (c.row, c.col) in self_ref:
            if not apply:
                shown = _formula_display(c)
                report.append({"row": c.row, "col": c.col, "formula": prm.get("Formula"), "shown": shown,
                               "last": prm.get("LastResult"), "new": shown, "self_ref": True})
            continue
        new = format_result(results[(c.row, c.col)], prm.get("ResultFormat"))
        shown = _formula_display(c)
        if new != shown or new != (prm.get("LastResult") or ""):
            report.append({"row": c.row, "col": c.col, "formula": prm.get("Formula"),
                           "shown": shown, "last": prm.get("LastResult"), "new": new})
            if apply:
                set_formula_result(c, new, mark_dirty=False)
                c.formula.set("dirty", "0")
    return report


def _formula_display(cell: Cell) -> str:
    ctrl = cell.formula.getparent()
    nxt = ctrl.getnext()
    return "".join(nxt.itertext()) if nxt is not None and nxt.tag == HP + "t" else ""


def formula_params(fb) -> dict:
    return {sp.get("name"): sp.text for sp in fb.iter(HP + "stringParam")}


def mark_formulas_dirty(table: Table) -> int:
    """표 안 계산식 필드를 모두 '다시 계산 필요'(dirty=1)로 표시한다. 표시한 개수를 돌려준다."""
    n = 0
    for fb in table.tbl.iter(HP + "fieldBegin"):
        if fb.get("type") == "FORMULA":
            fb.set("dirty", "1")
            n += 1
    return n


def set_formula_expr(cell: Cell, formula: str) -> None:
    """계산식 셀의 식(예: =SUM(?2:?7))을 바꾼다. Command 문자열(식??형식;;결과)도 맞춘다."""
    fb = cell.formula
    if fb is None:
        raise ValueError("계산식 셀이 아닙니다")
    for sp in fb.iter(HP + "stringParam"):
        if sp.get("name") == "Formula":
            sp.text = formula
        elif sp.get("name") == "Command" and sp.text and "??" in sp.text:
            sp.text = formula + "??" + sp.text.split("??", 1)[1]
    fb.set("dirty", "1")


def set_formula_result(cell: Cell, text: str, mark_dirty: bool = True) -> None:
    """계산식 셀의 표시값과 저장된 마지막 결과를 함께 바꾼다."""
    fb = cell.formula
    if fb is None:
        raise ValueError("계산식 셀이 아닙니다")
    for sp in fb.iter(HP + "stringParam"):
        if sp.get("name") == "LastResult":
            sp.text = text
        elif sp.get("name") == "Command" and sp.text and ";;" in sp.text:
            sp.text = sp.text.rsplit(";;", 1)[0] + ";;" + text
    if mark_dirty:
        fb.set("dirty", "1")
    # fieldBegin 이 든 ctrl 바로 뒤의 hp:t 가 표시값이다.
    ctrl = fb.getparent()
    nxt = ctrl.getnext()
    if nxt is None or nxt.tag != HP + "t":
        raise ValueError("계산식 표시값 위치를 찾지 못했습니다")
    nxt.text = text
    p = ctrl.getparent().getparent()
    drop_lineseg(p)


# ---------- 문단 안 글자 바꾸기(글자 묶음 경계를 넘는 경우 포함) ----------
_SENTINEL = "￼"   # 글자가 아닌 요소(줄바꿈·탭·컨트롤) 자리 표시. 이 자리를 넘는 일치는 만들지 않는다.


def _text_slots(p):
    """문단의 글자 조각을 순서대로 [(요소, 'text'|'tail'|None)] 로 돌려준다. None 은 글자가 아닌 요소."""
    slots = []
    for run in p.findall("hp:run", NS):
        for el in run:
            if el.tag == HP + "t":
                slots.append((el, "text"))
                for ch in el:
                    slots.append((None, None))
                    slots.append((ch, "tail"))
            else:
                slots.append((None, None))
    return slots


def replace_in_paragraph(p, pattern, repl) -> list[tuple[str, str]]:
    """문단에서 pattern(정규식)에 맞는 글자를 바꾼다. 한 단어가 여러 글자 묶음으로 나뉘어 있어도 찾는다.

    repl 은 글자 또는 match 를 받는 함수. 바뀐 (이전, 이후) 목록을 돌려준다. 서식은 일치 시작 위치의 것을 따른다.
    """
    slots = _text_slots(p)
    parts = [_SENTINEL if el is None else (getattr(el, attr) or "") for el, attr in slots]
    text = "".join(parts)
    starts, pos = [], 0
    for part in parts:
        starts.append(pos)
        pos += len(part)
    done = []
    for m in reversed(list(pattern.finditer(text))):
        if _SENTINEL in m.group() or m.start() == m.end():
            continue
        new = repl(m) if callable(repl) else repl
        if new == m.group():
            continue
        first = True
        for i in range(len(slots) - 1, -1, -1):          # 뒤 조각부터 잘라 내야 위치가 흔들리지 않는다
            s0, s1 = starts[i], starts[i] + len(parts[i])
            if slots[i][0] is None or s1 <= m.start() or s0 >= m.end():
                continue
            a, b = max(m.start(), s0) - s0, min(m.end(), s1) - s0
            parts[i] = parts[i][:a] + parts[i][b:]
        for i in range(len(slots)):                      # 일치가 시작된 조각에 새 글자를 넣는다
            s0 = starts[i]
            if slots[i][0] is not None and s0 <= m.start() <= s0 + len(parts[i]) and first:
                a = m.start() - s0
                parts[i] = parts[i][:a] + new + parts[i][a:]
                first = False
        done.append((m.group(), new))
        starts, pos = [], 0
        for part in parts:
            starts.append(pos)
            pos += len(part)
    if done:
        for (el, attr), part in zip(slots, parts):
            if el is not None:
                setattr(el, attr, part)
        drop_lineseg(p)
    return list(reversed(done))


# ---------- 누름틀(CLICK_HERE) 필드 ----------
def _field_span(fb):
    """fieldBegin 부터 짝이 되는 fieldEnd 사이의 hp:t 목록(같은 문단 안)."""
    fid = fb.get("id")
    p = next(fb.iterancestors(HP + "p"))
    ts, inside = [], False
    for el in p.iter(HP + "fieldBegin", HP + "fieldEnd", HP + "t"):
        if el is fb:
            inside = True
        elif inside and el.tag == HP + "fieldEnd" and el.get("beginIDRef") == fid:
            return ts
        elif inside and el.tag == HP + "t":
            ts.append(el)
    raise ValueError("fieldEnd 를 찾지 못했습니다")


def field_text(fb) -> str:
    return "".join("".join(t.itertext()) for t in _field_span(fb))


def set_field_text(fb, text: str) -> None:
    ts = _field_span(fb)
    if not ts:
        raise ValueError("필드 안에 글자 자리가 없습니다")
    for child in list(ts[0]):
        ts[0].remove(child)
    ts[0].text = text
    for t in ts[1:]:
        t.text = ""
        for child in list(t):
            t.remove(child)
    drop_lineseg(next(fb.iterancestors(HP + "p")))


def _new_id() -> str:
    import random
    return str(random.randint(1_000_000_000, 2_147_483_647))


def clickhere_command(direction: str, help_text: str) -> str:
    inner = f"Direction:wstring:{len(direction)}:{direction} HelpState:wstring:{len(help_text)}:{help_text} "
    return f"Clickhere:set:{len(inner)}:{inner} "  # 한글은 길이에 넣지 않는 공백을 하나 더 붙인다


def wrap_in_field(p, target: str, name: str, direction: str = "", help_text: str = "") -> bool:
    """문단 안 target 글자를 누름틀 필드(name)로 감싼다. target 이 한 hp:t 안에 통째로 있어야 한다."""
    for run in p.findall("hp:run", NS):
        for t in run.findall("hp:t", NS):
            if len(t) or not t.text or target not in t.text:
                continue
            before, _, after = t.text.partition(target)
            fid, fieldid = _new_id(), _new_id()
            idx = list(run).index(t)
            t.text = before
            begin_ctrl = etree.Element(HP + "ctrl")
            fb = etree.SubElement(begin_ctrl, HP + "fieldBegin", id=fid, type="CLICK_HERE", name=name,
                                  editable="1", dirty="0", zorder="-1", fieldid=fieldid)
            prm = etree.SubElement(fb, HP + "parameters", cnt="4", name="")
            etree.SubElement(prm, HP + "integerParam", name="Prop").text = "9"
            cmd = etree.SubElement(prm, HP + "stringParam", name="Command")
            cmd.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            cmd.text = clickhere_command(direction, help_text)
            etree.SubElement(prm, HP + "stringParam", name="Direction").text = direction
            etree.SubElement(prm, HP + "stringParam", name="HelpState").text = help_text
            val = etree.Element(HP + "t")
            val.text = target
            end_ctrl = etree.Element(HP + "ctrl")
            etree.SubElement(end_ctrl, HP + "fieldEnd", beginIDRef=fid, fieldid=fieldid)
            tail = etree.Element(HP + "t")
            tail.text = after
            for k, el in enumerate((begin_ctrl, val, end_ctrl, tail), start=1):
                run.insert(idx + k, el)
            drop_lineseg(p)
            return True
    return False


class HwpxDoc:
    def __init__(self, path: str):
        self.path = path
        with zipfile.ZipFile(path) as z:
            self.infos = z.infolist()
            self.data = {i.filename: z.read(i.filename) for i in self.infos}
        parser = etree.XMLParser(huge_tree=True, remove_blank_text=False)
        self.sections = {n: etree.fromstring(self.data[n], parser)
                         for n in self.data if SECTION_RE.fullmatch(n)}
        self.manifest = etree.fromstring(self.data["Contents/content.hpf"], parser)
        self._header = None          # Contents/header.xml(글자 모양 등). 필요할 때 읽는다
        self._plain: dict[str, str] = {}
        self._toc: set | None = None  # 차례(목차) 문단. 필요할 때 찾는다(toc_paragraphs)

    # ---------- 읽기 ----------
    def iter_paragraphs(self):
        """문서 순서대로 (구역 파일명, 문단) 을 돌려준다. 표 셀 안 문단도 포함한다."""
        for name in sorted(self.sections, key=lambda n: int(re.findall(r"\d+", n)[0])):
            for p in self.sections[name].iter(HP + "p"):
                yield name, p

    def toc_paragraphs(self) -> set:
        """차례(목차)의 줄로 보이는 문단들: 표 밖에서 '번호 제목 + 쪽 번호' 문단이 TOC_RUN 개 이상 이어진 묶음(빈 문단은 건너뛴다).

        차례가 있는 양식(2027 자율형공장)은 차례의 "2.3. 시설·장비 구축·도입계획 00"이 본문 제목보다 먼저 나와, 제목을 찾으면
        차례 줄이 잡히고 그 뒤 첫 표(엉뚱한 표)를 그 절의 표로 읽었다. 제목 검색(find_paragraph 의 표 밖 검색)은 이 문단을 건너뛴다."""
        if self._toc is None:
            toc, run = set(), []
            for _, p in self.iter_paragraphs():
                if next(p.iterancestors(HP + "tc"), None) is not None:
                    continue
                text = para_text(p)
                if not text.strip():
                    continue
                if _TOC_LINE.match(text):
                    run.append(p)
                    continue
                if len(run) >= TOC_RUN:
                    toc.update(run)
                run = []
            if len(run) >= TOC_RUN:
                toc.update(run)
            self._toc = toc
        return self._toc

    def find_paragraph(self, heading: str, outside_table: bool = True):
        """heading 글자(띄어쓰기 무시)가 든 첫 문단. 기본값은 표 밖 문단만 본다(제목 검색용). 표 밖 검색은 차례 줄(toc_paragraphs)을 건너뛴다.
        _find_cache(dict)가 붙어 있으면 결과를 기억한다(양식 판별이 여러 설정으로 같은 제목을 거듭 찾을 때, 문서를 고치지 않는 동안만)."""
        cache = getattr(self, "_find_cache", None)
        if cache is not None:
            ck = (norm(heading), outside_table)
            if ck not in cache:
                self._find_cache = None
                try:
                    cache[ck] = self.find_paragraph(heading, outside_table)
                finally:
                    self._find_cache = cache
            return cache[ck]
        key = norm(heading)
        toc = self.toc_paragraphs() if outside_table else ()
        for name, p in self.iter_paragraphs():
            if outside_table and next(p.iterancestors(HP + "tc"), None) is not None:
                continue
            if key in norm(para_text(p)) and p not in toc:
                return name, p
        return None, None

    def table_after(self, heading: str) -> Table | None:
        """heading 글자가 든 제목 문단 다음에 처음 나오는 표. 표보다 다음 절의 제목(is_section_break)이 먼저 나오면 그 절에는 표가 없는
        것으로 본다(None). 전에는 절을 넘어 다음 표를 돌려줘, 표가 없는 절의 제목으로 찾으면 다른 절의 표를 읽고 고칠 수 있었다
        (2026-11-25 조사: 충남 소기업형 양식의 '데이터 집계 포인트' 제목이 2.6 절의 AS-IS·TO-BE 표를 잡았다. 작성된 문서와 그 문서의
        양식 설정 조합에서는 결과가 달라지지 않는 것을 확인했다, docs/form_setup.md).
        _find_cache 가 있으면 결과를 기억한다(find_paragraph 참고)."""
        cache = getattr(self, "_find_cache", None)
        if cache is not None:
            ck = ("table_after", norm(heading))
            if ck not in cache:
                self._find_cache = None
                try:
                    cache[ck] = self.table_after(heading)
                finally:
                    self._find_cache = cache
            return cache[ck]
        name, p = self.find_paragraph(heading)
        return None if p is None else self.table_after_para(name, p)

    def table_after_para(self, name: str, p) -> Table | None:
        """구역 name 의 문단 p 다음에 처음 나오는 표. 표보다 다음 절의 제목이 먼저 나오면 None(table_after 참고)."""
        found = False
        for el in self.sections[name].iter(HP + "p", HP + "tbl"):
            if el is p:
                found = True
            elif found and el.tag == HP + "tbl":
                return Table(el)
            elif found and next(el.iterancestors(HP + "tc"), None) is None and is_section_break(para_text(el)):
                return None
        return None

    def pictures_after(self, heading: str, limit: int = 3):
        """heading 다음에 나오는 그림(hp:pic)과 BinData 경로."""
        name, p = self.find_paragraph(heading)
        if p is None:
            return []
        items = {it.get("id"): it.get("href") for it in self.manifest.iter("{%s}item" % NS["opf"])}
        out, found = [], False
        for el in self.sections[name].iter(HP + "p", HP + "pic"):
            if el is p:
                found = True
            elif found and el.tag == HP + "pic":
                img = el.find(".//hc:img", NS)
                ref = img.get("binaryItemIDRef") if img is not None else None
                out.append((el, ref, items.get(ref)))
                if len(out) >= limit:
                    break
        return out

    def pictures_in_section(self, heading: str):
        """heading 제목의 절에 든 그림(hp:pic, binaryItemIDRef, BinData 경로, 설명문). 다음 번호 제목(예: 2.4) 앞에서 멈춘다.

        번호 제목은 표 밖 문단 가운데 "숫자.숫자 글자"로 시작하는 것이다. 제목이 글머리표(□ 등)로 시작하면 같은 글머리표로
        시작하는 다음 제목에서도 멈춘다(pictures_in_section_para).
        """
        name, p = self.find_paragraph(heading)
        return [] if p is None else self.pictures_in_section_para(name, p)

    def pictures_in_section_para(self, name: str, p):
        """구역 name 의 제목 문단 p 의 절에 든 그림(pictures_in_section 과 같은 값). 양식의 제목 후보를 문단으로 견줄 때 쓴다.

        제목이 글머리표로 시작하는 양식(경기도형 "□ H/W구성도", 2027 자율형공장 "□ 주요 장비 설치 위치")은 번호 제목이 드물어, 번호
        제목에서만 끊으면 뒤 절의 그림까지 이 절의 그림으로 읽는다(지디알 v5: H/W구성도 절의 그림 8개 가운데 6개가 다음 절의 것).
        그림이 없는 절에서 뒤 절의 그림을 자리로 잡지 않도록, 같거나 더 큰 글머리표(BULLET_RANK: □ 가 ○·◦ 보다 크다)로 시작하는
        다음 문단에서도 끊는다(2026-11-25)."""
        items = {it.get("id"): it.get("href") for it in self.manifest.iter("{%s}item" % NS["opf"])}
        rank = BULLET_RANK.get(para_text(p).strip()[:1])
        out, found = [], False
        for el in self.sections[name].iter(HP + "p", HP + "pic"):
            if el is p:
                found = True
            elif (found and el.tag == HP + "p" and next(el.iterancestors(HP + "tc"), None) is None
                  and el.find(".//hp:pic", NS) is None
                  and (_NUMBERED.match(para_text(el))
                       or (rank and BULLET_RANK.get(para_text(el).strip()[:1], 99) <= rank))):
                break
            elif found and el.tag == HP + "pic":
                img = el.find(".//hc:img", NS)
                ref = img.get("binaryItemIDRef") if img is not None else None
                com = el.find("hp:shapeComment", NS)
                out.append((el, ref, items.get(ref), (com.text or "") if com is not None else ""))
        return out

    def slot_picture(self, base_tag: str, heading: str, k: int, exclude: set | None = None):
        """k 번째(0부터) 자동 생성 그림의 자리. 도면이 여러 개일 때 도면마다 그림 하나씩 쓴다.

        표시 base_tag(k=0) 또는 "base_tag#k+1"인 그림이 있으면 그것을, 없으면 heading 절의 그림 가운데 자동 생성 표시(bpa:)가
        없는 첫 그림을 쓴다(범례처럼 다른 표시가 있는 그림은 건드리지 않는다). (그림, ref, 경로, 표시, 찾은 방법)을 돌려주고,
        자리가 없으면 None. exclude: 이미 다른 자리로 정한 그림 파일(BinData 경로). 표시가 없는 그림을 고를 때 건너뛴다.

        표시가 없는 그림 가운데 문서에 놓인 넓이가 절에서 가장 큰 것의 SLOT_MIN_AREA 배보다 작은 그림(색 안내 띠 등)은 자리로 쓰지 않는다.
        회귀(2026-12-04 담꽃 v3.1): 2.3 절의 도면 그림 앞에 "신규도입장비·기존 장비" 색 안내 띠(56x10mm)가 있어, 그 띠를 첫 그림으로
        골라 도면을 띠 크기로 줄여 넣었고 도면 그림은 그대로 남았다. 가장 큰 그림은 exclude 와 관계없이 정한다(두 번째 도면이 앞 도면의
        자리를 뺀 나머지 작은 그림을 잡지 않도록).
        """
        tag = base_tag if k == 0 else f"{base_tag}#{k + 1}"
        hit = self.find_picture(tag)
        if hit is not None:
            return (*hit, tag, "표시")
        # 다른 자동 생성 그림(범례 등)과 그림 파일을 함께 쓰는 그림도 건드리지 않는다(문서가 같은 그림을 두 곳에 넣은 경우).
        tagged = {href for _, _, href, comment in self.pictures() if comment.split(chr(10), 1)[0].strip().startswith("bpa:")}
        free = [x for x in self.pictures_in_section(heading)
                if not x[3].split(chr(10), 1)[0].strip().startswith("bpa:") and x[2] not in tagged]
        big = max((a for a in map(_pic_area, (x[0] for x in free)) if a), default=0)
        for pic, ref, href, comment in free:
            area = _pic_area(pic)
            if href not in (exclude or ()) and not (area and area < big * SLOT_MIN_AREA):
                return pic, ref, href, tag, "위치"
        return None

    def continued_pictures(self, base_tag: str, heading: str, first, exclude: set | None = None) -> list:
        """첫 자리(first, hp:pic) 뒤에 이어지는 같은 그림의 자리들. 한 그림을 여러 장으로 나눠 넣은 문서(2026-12-04 담꽃 v3.1: HW 구성도가
        길어 HW구성도1·HW구성도2 두 그림으로 두 쪽에 나눴다)에서 둘째 장부터의 자리를 [(그림, ref, 경로, 표시, 찾은 방법)]로 돌려준다.

        표시 "base_tag#2", "#3" …이 있으면 그것을 차례로 쓴다. 없으면 heading 절에서 first 뒤에 있는 그림 가운데 자동 생성 표시(bpa:)가
        없고 다른 표시 그림과 파일을 함께 쓰지 않으며 exclude(다른 자리로 정한 그림 파일)에 들지 않은 그림을 모두 쓴다."""
        out, k = [], 2
        while (hit := self.find_picture(f"{base_tag}#{k}")) is not None:
            out.append((*hit, f"{base_tag}#{k}", "표시"))
            k += 1
        if out:
            return out
        tagged = {href for _, _, href, comment in self.pictures() if comment.split(chr(10), 1)[0].strip().startswith("bpa:")}
        seen = False
        for pic, ref, href, comment in self.pictures_in_section(heading):
            if pic is first:
                seen = True
            elif (seen and not comment.split(chr(10), 1)[0].strip().startswith("bpa:") and href not in tagged
                  and href not in (exclude or ())):
                out.append((pic, ref, href, f"{base_tag}#{len(out) + 2}", "위치"))
        return out

    def pictures(self):
        """문서의 모든 그림: (hp:pic, binaryItemIDRef, BinData 경로, 설명문) 목록."""
        items = {it.get("id"): it.get("href") for it in self.manifest.iter("{%s}item" % NS["opf"])}
        out = []
        for name in sorted(self.sections, key=lambda n: int(re.findall(r"\d+", n)[0])):
            for pic in self.sections[name].iter(HP + "pic"):
                img = pic.find(".//hc:img", NS)
                ref = img.get("binaryItemIDRef") if img is not None else None
                com = pic.find("hp:shapeComment", NS)
                out.append((pic, ref, items.get(ref), (com.text or "") if com is not None else ""))
        return out

    def find_picture(self, tag: str):
        """설명문 첫 줄이 tag 인 그림(자동 생성 그림 표시). 없으면 None."""
        for pic, ref, href, comment in self.pictures():
            if comment.split("\n", 1)[0].strip() == tag:
                return pic, ref, href
        return None

    def bookmarks(self, prefix: str = "") -> list[str]:
        """문서의 책갈피 이름 중 prefix 로 시작하는 것(문서 순서)."""
        return [b.get("name", "") for root in self.sections.values() for b in root.iter(HP + "bookmark")
                if b.get("name", "").startswith(prefix)]

    def remove_bookmarks(self, prefix: str) -> int:
        """prefix 로 시작하는 책갈피를 지운다(책갈피만 든 글자 묶음은 묶음째). 지운 수."""
        n = 0
        for root in self.sections.values():
            for b in list(root.iter(HP + "bookmark")):
                if not b.get("name", "").startswith(prefix):
                    continue
                ctrl = b.getparent()
                ctrl.remove(b)
                n += 1
                if ctrl.tag == HP + "ctrl" and len(ctrl) == 0:
                    run = ctrl.getparent()
                    run.remove(ctrl)
                    if run.tag == HP + "run" and len(run) == 0 and not (run.text or "").strip():
                        run.getparent().remove(run)
        return n

    # ---------- 쓰기 ----------
    def _add_png(self, payload: bytes, dpi: int = PRINT_DPI) -> str:
        """PNG 를 BinData 에 넣고 목록(content.hpf)에 항목을 더한다. 새 binaryItemIDRef 를 돌려준다. dpi: 적을 해상도 정보(print_ready)."""
        opf = "{%s}" % NS["opf"]
        ids = {it.get("id") for it in self.manifest.iter(opf + "item")}
        n = 1
        while f"image{n}" in ids or f"BinData/image{n}.png" in self.data:
            n += 1
        ref, href = f"image{n}", f"BinData/image{n}.png"
        etree.SubElement(self.manifest.find(f".//{opf}manifest"), opf + "item",
                         {"id": ref, "href": href, "media-type": "image/png", "isEmbeded": "1"})
        self.data[href] = print_ready(payload, dpi)
        info = zipfile.ZipInfo(href, date_time=time.localtime()[:6])
        info.compress_type = zipfile.ZIP_DEFLATED
        self.infos.append(info)
        self.data["Contents/content.hpf"] = XML_DECL + etree.tostring(self.manifest, encoding="UTF-8")
        return ref

    @staticmethod
    def _shape_picture(new_pic, ref: str, payload: bytes, size: tuple[int, int], tag: str, note: str) -> None:
        """복제한 그림(hp:pic)의 그림 파일·크기를 바꾼다. 틀 모양(글자처럼 취급, 여백 등)은 그대로 둔다."""
        from PIL import Image
        with Image.open(io.BytesIO(payload)) as im:
            px_w, px_h = im.size
        dim_w, dim_h = px_w * 75, px_h * 75                    # 96 dpi 화소 -> HWPUNIT(1/7200 인치)
        uid = str(int(time.time() * 1000 + int(ref[5:])) % 2_000_000_000)
        new_pic.set("id", uid), new_pic.set("instid", str(int(uid) // 2 + 1))
        w, h = size
        new_pic.find("hp:offset", NS).attrib.update(dict(x="0", y="0"))
        for tag_name in ("hp:orgSz", "hp:curSz"):
            new_pic.find(tag_name, NS).attrib.update(dict(width=str(w), height=str(h)))
        new_pic.find("hp:sz", NS).attrib.update(dict(width=str(w), height=str(h)))
        for m in new_pic.find("hp:renderingInfo", NS):
            m.attrib.update(dict(e1="1", e2="0", e3="0", e4="0", e5="1", e6="0"))
        for k, (x, y) in enumerate(((0, 0), (w, 0), (w, h), (0, h))):
            new_pic.find(f"hp:imgRect/hc:pt{k}", NS).attrib.update(dict(x=str(x), y=str(y)))
        new_pic.find("hp:imgClip", NS).attrib.update(dict(left="0", top="0", right=str(dim_w), bottom=str(dim_h)))
        new_pic.find("hp:imgDim", NS).attrib.update(dict(dimwidth=str(dim_w), dimheight=str(dim_h)))
        new_pic.find(".//hc:img", NS).set("binaryItemIDRef", ref)
        set_picture_tag(new_pic, tag, note)

    def add_picture_after(self, pic, payload: bytes, size: tuple[int, int], tag: str, note: str = "", after=None,
                          dpi: int = PRINT_DPI):
        """pic 이 든 문단 바로 뒤에 새 문단을 만들어 그림(PNG payload)을 하나 더 넣는다. 새 hp:pic 을 돌려준다.

        표준 초안 양식에 그림 자리(예: 범례)를 미리 만들 때 쓴다. 그림 틀 모양(글자처럼 취급, 여백 등)은 pic 을 따르고,
        크기 size(HWPUNIT 가로, 세로)와 그림 파일만 바꾼다. 그림 설명문 첫 줄에 tag 를 남긴다.
        after: 새 문단을 넣을 자리(그 문단 바로 뒤). 주면 pic 은 틀 모양을 본뜨는 데만 쓴다(그림이 없는 절에 그림 자리를 만들 때).
        dpi: 그림 파일에 적을 해상도 정보(올린 그림은 UPLOAD_DPI).
        """
        ref = self._add_png(payload, dpi)
        p = next(pic.iterancestors(HP + "p"))
        new_p = copy.deepcopy(p)
        new_pic = new_p.find(".//hp:pic", NS)
        run = new_pic.getparent()
        for r in new_p.findall("hp:run", NS):                 # 그림만 남긴다(글자·다른 개체는 빼고)
            if r is not run:
                new_p.remove(r)
        for child in list(run):
            if child is not new_pic:
                run.remove(child)
        drop_lineseg(new_p)
        self._shape_picture(new_pic, ref, payload, size, tag, note)
        (after if after is not None else p).addnext(new_p)
        return new_pic

    def add_picture_in_cell(self, tc, proto_pic, payload: bytes, width: int, tag: str, note: str = ""):
        """표 칸(tc) 끝에 새 문단을 만들어 그림(PNG payload)을 넣는다. 새 hp:pic 을 돌려준다.

        그림 틀은 proto_pic(다른 문서의 그림이어도 된다)을 복제해 글자처럼 취급으로 두고, 가로 width(HWPUNIT)에 맞춰
        세로는 그림 비율로 정한다. 수정전후 대비표의 수정 전·후 칸에 쪽 그림을 넣을 때 쓴다.
        """
        from PIL import Image
        with Image.open(io.BytesIO(payload)) as im:
            ratio = im.height / im.width
        ref = self._add_png(payload)
        sub = tc.find("hp:subList", NS)
        last = sub.findall("hp:p", NS)[-1]
        new_p = copy.deepcopy(last)
        runs = new_p.findall("hp:run", NS)
        for r in runs[1:]:
            new_p.remove(r)
        run = runs[0] if runs else etree.SubElement(new_p, HP + "run")
        for child in list(run):
            run.remove(child)
        drop_lineseg(new_p)
        new_pic = copy.deepcopy(proto_pic)
        run.append(new_pic)
        new_pic.find("hp:pos", NS).attrib.update(dict(treatAsChar="1", vertRelTo="PARA", horzRelTo="PARA",
                                                      vertOffset="0", horzOffset="0"))
        self._shape_picture(new_pic, ref, payload, (width, int(width * ratio)), tag, note)
        sub.append(new_p)
        return new_pic

    def body_size(self, el=None) -> tuple[int, int] | None:
        """쪽 본문(글이 들어가는 자리)의 (너비, 높이), HWPUNIT. el 이 든 구역의 쪽 설정을 쓰고, 없으면 첫 구역의 것을 쓴다.

        높이는 위아래 여백과 머리말·꼬리말 자리를 뺀다(grow_picture 와 같은 계산). 가로 쪽(landscape="NARROWLY")은 width·height 가
        세로 기준으로 적혀 있어 서로 바꾼다(풀잎라인 v5.0 첫 구역과 수정전후 대비표 양식이 가로 쪽이다. 세로 쪽은 "WIDELY").
        쪽 설정을 찾지 못하면 None. 수정전후 대비표에서 행 높이가 한 쪽을 넘지 않게 그림 크기를 정할 때 쓴다."""
        root = el.getroottree().getroot() if el is not None else None
        page = root.find(".//hp:pagePr", NS) if root is not None else None
        if page is None:
            page = next((p for r in self.sections.values() for p in r.iter(HP + "pagePr")), None)
        margin = page.find("hp:margin", NS) if page is not None else None
        if margin is None:
            return None
        num = lambda el_, k: int(el_.get(k) or 0)    # noqa: E731
        pw, ph = num(page, "width"), num(page, "height")
        if page.get("landscape") == "NARROWLY":
            pw, ph = ph, pw
        w = pw - num(margin, "left") - num(margin, "right") - num(margin, "gutter")
        h = ph - sum(num(margin, k) for k in ("top", "bottom", "header", "footer"))
        return (w, h) if w > 0 and h > 0 else None

    def grow_picture(self, pic, px_size: tuple[int, int], max_height: float = 0.75, width_ratio: float = 1.0) -> tuple[int, int] | None:
        """그림 틀을 본문 너비에 맞춰 키운다(세로는 그림 비율, 본문 높이의 max_height 배까지). 바꾼 크기(HWPUNIT)를 돌려준다.

        width_ratio: 본문 너비에 대한 그림 너비(0~1). 내용이 좁은 그림(표준연계 한 열)을 본문 너비까지 키우면 양식 예시의 두 배가
        넘어 한 쪽을 다 차지했다(2026-11-25 한글 PDF 확인). 본문보다 좁게 들어간 그림은 문단을 가운데 정렬로 둔다.

        양식 초안에서 쓴다. 공고 양식의 예시 그림 틀은 작아서, 그 크기를 따르면 설치 위치도·HW 구성도가 실제 제출본보다 작고
        글자를 읽기 어렵다(2026-11-24 사용자 결정, docs/company_tests.md). px_size: 새 그림 파일의 화소 크기.
        표 칸 안의 그림이거나 쪽 설정을 찾지 못하면 바꾸지 않고 None."""
        if next(pic.iterancestors(HP + "tc"), None) is not None:
            return None
        page = pic.getroottree().getroot().find(".//hp:pagePr", NS)
        if page is None:
            page = next((p for root in self.sections.values() for p in root.iter(HP + "pagePr")), None)
        margin = page.find("hp:margin", NS) if page is not None else None
        if margin is None:
            return None
        num = lambda el, k: int(el.get(k) or 0)      # noqa: E731
        text_w = num(page, "width") - num(margin, "left") - num(margin, "right") - num(margin, "gutter")
        text_h = num(page, "height") - sum(num(margin, k) for k in ("top", "bottom", "header", "footer"))
        px_w, px_h = px_size
        if text_w <= 0 or text_h <= 0 or px_w <= 0 or px_h <= 0:
            return None
        w = int(text_w * min(1.0, max(0.1, width_ratio)))
        h = int(w * px_h / px_w)
        if h > text_h * max_height:
            h = int(text_h * max_height)
            w = int(h * px_w / px_h)
        self._set_frame(pic, w, h, px_w, px_h)
        p = next(pic.iterancestors(HP + "p"))
        if not para_text(p).strip() and len(p.findall(".//hp:pic", NS)) == 1 and p.get("paraPrIDRef") is not None:
            # 그림만 든 문단: 들여쓰기·여백을 없앤다. 본문보다 좁은 그림(세로가 길어 높이 한도에 걸린 그림 등)은 가운데에 둔다
            p.set("paraPrIDRef", self.flat_para_pr(p.get("paraPrIDRef"), center=w < text_w))
        drop_lineseg(p)
        return w, h

    @staticmethod
    def _set_frame(pic, w: int, h: int, px_w: int, px_h: int) -> None:
        """그림 틀 크기를 (w, h)(HWPUNIT)로 두고, 그림 파일(px_w x px_h 화소) 전체를 자르거나 옮기지 않고 틀에 채운다.

        틀 안에서 그림을 옮겨 둔 값(offset)도 없앤다. 양식의 작은 예시 그림에 가로 옮김이 있으면 본문 너비로 키운 그림이 그만큼
        오른쪽으로 밀려 쪽 밖에서 잘린다(2027 자율형공장 양식의 데이터 집계포인트 그림: offset x=7415, 2026-11-25 한글 PDF 확인)."""
        for tag_name in ("hp:orgSz", "hp:curSz", "hp:sz"):
            pic.find(tag_name, NS).attrib.update(dict(width=str(w), height=str(h)))
        off = pic.find("hp:offset", NS)
        if off is not None:
            off.attrib.update(dict(x="0", y="0"))
        rot = pic.find("hp:rotationInfo", NS)
        if rot is not None:
            rot.attrib.update(dict(centerX=str(w // 2), centerY=str(h // 2)))
        for m in pic.find("hp:renderingInfo", NS):
            m.attrib.update(dict(e1="1", e2="0", e3="0", e4="0", e5="1", e6="0"))
        for k, (x, y) in enumerate(((0, 0), (w, 0), (w, h), (0, h))):
            pic.find(f"hp:imgRect/hc:pt{k}", NS).attrib.update(dict(x=str(x), y=str(y)))
        pic.find("hp:imgClip", NS).attrib.update(dict(left="0", top="0", right=str(px_w * 75), bottom=str(px_h * 75)))
        pic.find("hp:imgDim", NS).attrib.update(dict(dimwidth=str(px_w * 75), dimheight=str(px_h * 75)))

    def fit_frames(self, href: str) -> list:
        """그림 파일(href)을 쓰는 그림 틀을 그 파일의 그림에 맞춘다. 맞춘 그림(hp:pic) 목록을 돌려준다(replace_bin 이 부른다).

        틀에 잘라 보이기(hp:imgClip)가 있거나 틀 비율이 그림과 다르면, 잘라 보이기를 없애고 그림 전체를 비율대로 원래 틀 안에 넣는다.
        그렇게 넣은 너비가 원래 틀 너비의 FIT_MIN 배보다 작으면(너무 작아지면), 글자처럼 취급한 본문 그림은 원래 너비를 두고
        높이를 늘린다. 그 쪽에 자리가 모자라면 한글이 그림을 다음 쪽으로 넘긴다. 표 칸 안이나 글 위에 놓인 그림은 틀 안에만 넣는다.
        잘라 보이기가 없고 비율도 그림과 같은(차이 FIT_TOL 이내) 틀은 건드리지 않는다.

        회귀(2026-11-30 풀잎라인 v5.0 한글 PDF 확인): 2.7.1 의 범례는 2.3 범례와 같은 그림 파일을 쓰고, 문서 작성자가 위쪽 여백을
        잘라 보이게(top 2592/48480) 해 두었다. 범례를 다시 그리면 제목이 그림 위쪽 끝에 붙어 있어 2.7.1 에서 제목 윗부분이 잘렸다."""
        from PIL import Image, UnidentifiedImageError
        if not getattr(self, "sections", None):          # 그림 파일만 다루는 객체(본문을 읽지 않음)
            return []
        try:
            with Image.open(io.BytesIO(self.data[href])) as im:
                px_w, px_h = im.size
        except (UnidentifiedImageError, OSError, ValueError):
            return []
        ratio = px_h / px_w
        num = lambda el, k: int(el.get(k) or 0)      # noqa: E731
        out = []
        for pic, _, h_ref, _ in self.pictures():
            if h_ref != href:
                continue
            sz, clip, dim = (pic.find(f"hp:{t}", NS) for t in ("sz", "imgClip", "imgDim"))
            if sz is None or clip is None or dim is None:
                continue
            fw, fh, dw, dh = num(sz, "width"), num(sz, "height"), num(dim, "dimwidth"), num(dim, "dimheight")
            if min(fw, fh, dw, dh) <= 0:
                continue
            whole = (num(clip, "left") <= dw * FIT_TOL and num(clip, "top") <= dh * FIT_TOL
                     and num(clip, "right") >= dw * (1 - FIT_TOL) and num(clip, "bottom") >= dh * (1 - FIT_TOL))
            if whole and abs(fh / fw - ratio) <= ratio * FIT_TOL:
                continue
            w = min(fw, int(fh / ratio))                 # 원래 틀 안에 비율대로
            pos = pic.find("hp:pos", NS)
            inline = pos is not None and pos.get("treatAsChar") == "1"
            if w < fw * FIT_MIN and inline and next(pic.iterancestors(HP + "tc"), None) is None:
                w = fw                                   # 너무 작다: 너비를 두고 높이를 늘린다(자리가 없으면 다음 쪽으로)
            self._set_frame(pic, w, round(w * ratio), px_w, px_h)
            drop_lineseg(next(pic.iterancestors(HP + "p")))
            out.append(pic)
        return out

    def flat_para_pr(self, pid: str, center: bool = False) -> str:
        """문단 모양 pid 에서 들여쓰기·내어쓰기와 왼쪽·오른쪽 여백을 0 으로 한 문단 모양의 id. 이미 0 이면 pid 를, 같은 정의가
        있으면 그 id 를, 없으면 header.xml 에 새로 더한 id 를 돌려준다. center: 가로 정렬도 가운데로 한다(양식의 그림 문단은
        양쪽·오른쪽 정렬이 섞여 있어, 본문보다 좁은 그림이 한쪽에 붙었다, 2026-11-25 한글 PDF 확인).

        본문 너비로 키운 그림의 문단에 쓴다(grow_picture). 양식의 그림 문단에 내어쓰기나 여백이 있으면 본문 너비의 그림이 그만큼
        밀려 쪽 밖으로 잘린다(2027 자율형공장 양식의 데이터 집계포인트 그림: 내어쓰기 문단이라 오른쪽이 잘렸다, 2026-11-25 한글 PDF)."""
        props = self.header.find(".//hh:paraProperties", NS)
        by_id = {c.get("id"): c for c in props.findall("hh:paraPr", NS)} if props is not None else {}
        src = by_id.get(pid)
        if src is None:
            return pid

        def margins(el):
            return [x for m in el.iter("{%s}margin" % NS["hh"]) for x in m
                    if etree.QName(x).localname in ("intent", "left", "right")]
        aligns = lambda el: list(el.iter("{%s}align" % NS["hh"]))      # noqa: E731
        if all(x.get("value") in (None, "0") for x in margins(src)) and (
                not center or all(a.get("horizontal") == "CENTER" for a in aligns(src))):
            return pid
        want = copy.deepcopy(src)
        for x in margins(want):
            x.set("value", "0")
        if center:
            for a in aligns(want):
                a.set("horizontal", "CENTER")

        def shape(el) -> bytes:
            el = copy.deepcopy(el)
            el.attrib.pop("id", None)
            return etree.tostring(el)
        key = shape(want)
        hit = next((i for i, c in by_id.items() if shape(c) == key), None)
        if hit is None:
            hit = str(max(int(i) for i in by_id) + 1)
            want.set("id", hit)
            props.append(want)
            props.set("itemCnt", str(len(props.findall("hh:paraPr", NS))))
        return hit

    def replace_bin(self, href: str, payload: bytes, dpi: int = PRINT_DPI) -> list:
        """그림 파일을 바꾼다. 인쇄·PDF 에서 화소가 줄지 않게 해상도 정보(dpi, 올린 그림은 UPLOAD_DPI)를 적는다(print_ready).
        그 파일을 쓰는 그림 틀(다른 절에서 같은 그림을 쓰는 틀 포함)은 새 그림에 맞추고(fit_frames), 맞춘 그림 목록을 돌려준다."""
        if href not in self.data:
            raise KeyError(href)
        self.data[href] = print_ready(payload, dpi)
        return self.fit_frames(href)

    @property
    def header(self):
        if self._header is None:
            parser = etree.XMLParser(huge_tree=True, remove_blank_text=False)
            self._header = etree.fromstring(self.data[HEADER], parser)
        return self._header

    def plain_char_pr(self, cid: str) -> str:
        """글자 모양 cid 에서 기울임을 빼고 글자색을 검정으로 한 글자 모양의 id.

        공고 양식은 예시 행·빈 칸을 기울임(회색·파랑)으로 둔다. 도구가 그 칸에 값을 쓰면 본문 글자로 보이게 바꿀 때 쓴다.
        이미 그런 모양이면 cid 를, 같은 정의가 있으면 그 id 를, 없으면 header.xml 에 새로 더한 id 를 돌려준다.
        """
        if cid in self._plain:
            return self._plain[cid]
        props = self.header.find(".//hh:charProperties", NS)
        by_id = {c.get("id"): c for c in props.findall("hh:charPr", NS)} if props is not None else {}
        src = by_id.get(cid)
        if src is None or (src.find("hh:italic", NS) is None and src.get("textColor") in (None, "#000000")):
            self._plain[cid] = cid
            return cid
        want = copy.deepcopy(src)
        for el in want.findall("hh:italic", NS):
            want.remove(el)
        want.set("textColor", "#000000")

        def shape(el) -> bytes:
            el = copy.deepcopy(el)
            el.attrib.pop("id", None)
            return etree.tostring(el)
        key = shape(want)
        hit = next((i for i, c in by_id.items() if shape(c) == key), None)
        if hit is None:
            hit = str(max(int(i) for i in by_id) + 1)
            want.set("id", hit)
            props.append(want)
            props.set("itemCnt", str(len(props.findall("hh:charPr", NS))))
        self._plain[cid] = hit
        return hit

    def plain_text_in(self, tc) -> None:
        """셀(또는 문단) 안 글자 묶음의 글자 모양을 plain_char_pr 로 바꾼다(양식의 예시 글자 모양을 본문 글자로)."""
        for run in tc.iter(HP + "run"):
            cid = run.get("charPrIDRef")
            if cid is not None:
                run.set("charPrIDRef", self.plain_char_pr(cid))

    def save(self, out_path: str) -> None:
        if self._header is not None:
            self.data[HEADER] = XML_DECL + etree.tostring(self._header, encoding="UTF-8")
        for n, root in self.sections.items():
            self.data[n] = XML_DECL + etree.tostring(root, encoding="UTF-8")
        with zipfile.ZipFile(out_path, "w") as z:
            for info in self.infos:  # 원래 순서·압축 방식 유지(mimetype 은 맨 앞, 무압축)
                z.writestr(info, self.data[info.filename], compress_type=info.compress_type)
