"""사업계획서 HWPX 를 글(문단·표)과 그림 파일로 옮긴다: 한글이 없어 PDF 를 만들 수 없는 PC(Q-MES 운영 서버 등)에서
설비 부분 찾기(plan_review.analyze)가 PDF 대신 Claude 로 보낸다(2026-12-03 사용자 결정, docs/no_office.md).

HwpxDoc 은 문단·표 칸 하나씩의 글자만 돌려주므로(para_text, Table.grid_text) 문서 순서대로 문단·표·그림을 잇는 일은 여기서 한다.
- 문단은 한 줄. 쪽 나눔이 있는 문단 앞에는 "[쪽 나눔]" 줄을 둔다(쪽 번호는 알 수 없다).
- 표는 "[표 n] r행 c열" 다음에 행마다 "| 칸 | 칸 |". 칸 안의 줄바꿈은 " / ", 병합으로 가려진 칸은 빈 칸이다.
  칸 하나짜리 표(글 상자처럼 쓰는 표)는 표로 적지 않고 안의 문단을 그대로 잇는다. 칸 안에 든 표·그림은 그 표 뒤에 따로 적는다.
- 그림은 "[그림 n: img_00n.png, 설명: …]". 그림 파일은 작은 그림(아이콘 등)을 빼고 MAX_IMAGES 장까지 같은 폴더에 둔다.
  같은 그림 파일을 여러 번 쓰면 한 번만 둔다. 둘 수 없는 그림은 "[그림 n: 보내지 않음(이유)]".
- 글 상자·도형 묶음 안의 글은 "[글 상자] …", 그 안의 그림도 그림으로 적는다.
"""
from __future__ import annotations

import io
from pathlib import Path

from hwpx_doc import HP, NS, HwpxDoc, Table, para_text

MAX_IMAGES = 120                # 보내는 그림 수 한도(문서 순서로 앞에서부터). 표본 사업계획서는 30~66장(2026-12-03)
MIN_IMAGE_PX = 100              # 가로·세로가 모두 이보다 작은 그림(아이콘 등)은 보내지 않는다
MAX_SIDE = 1568                 # 긴 변이 이보다 큰 그림은 줄여 보낸다(Claude 가 그림을 보는 최대 크기, API 요청 32MB 한도 안에 들게)
MAX_BYTES = 300_000             # 줄인 뒤에도 이보다 큰 그림은 JPEG 로 다시 쓴다(표본 문서 그림 68장이 PNG 로 34MB, 2026-12-03)
PART_LINES = 1200               # 글 파일 하나의 줄 수(Claude Code 의 Read 도구가 한 번에 읽는 범위 안)
IMAGE_EXT = {".png": ".png", ".jpg": ".jpg", ".jpeg": ".jpg", ".gif": ".gif"}   # 그대로 보내는 형식. 그 밖(bmp 등)은 PNG 로 바꾼다


class _Writer:
    def __init__(self, doc: HwpxDoc, folder: Path | None, max_images: int):
        self.doc, self.folder, self.max_images = doc, folder, max_images
        self.lines: list[str] = []
        self.tables = 0
        self.pics = 0
        self.images: dict[str, str] = {}          # BinData 경로 -> 보낸 그림 파일 이름
        self.skipped = 0
        self.hrefs = {it.get("id"): it.get("href") for it in doc.manifest.iter("{%s}item" % NS["opf"])}

    # ---------- 문단 ----------
    def paras(self, paras, text: bool = True) -> None:
        """문단들을 문서 순서로 적는다. text 가 False 이면 글자는 빼고 안에 든 표·그림·글 상자만 적는다."""
        for p in paras:
            if text and p.get("pageBreak") == "1" and self.lines:
                self.lines.append("[쪽 나눔]")
            buf: list[str] = []

            def flush() -> None:
                s = "".join(buf).strip()
                if text and s:
                    self.lines.append(s)
                buf.clear()

            for run in p.findall("hp:run", NS):
                for el in run:
                    if el.tag == HP + "t":
                        buf.append("".join(el.itertext()))
                    elif el.tag == HP + "tbl":
                        flush()
                        self.table(el)
                    elif el.tag == HP + "pic":
                        flush()
                        self.picture(el)
                    else:                              # 글 상자·도형 묶음 등
                        found = [d for d in el.iter(HP + "pic", HP + "drawText")]
                        if found:
                            flush()
                        for d in found:
                            if d.tag == HP + "pic":
                                self.picture(d)
                            else:
                                sub = d.find("hp:subList", NS)
                                s = " / ".join(t for t in (para_text(q).strip() for q in
                                                           (sub.findall("hp:p", NS) if sub is not None else [])) if t)
                                if s:
                                    self.lines.append(f"[글 상자] {s}")
            flush()

    # ---------- 표 ----------
    def table(self, tbl) -> None:
        t = Table(tbl)
        cells = t.cells()
        if len(cells) == 1:                            # 글 상자처럼 쓰는 칸 하나짜리 표
            self.paras(cells[0].paragraphs)
            return
        self.tables += 1
        n = self.tables
        self.lines.append(f"[표 {n}] {t.rows}행 {t.cols}열")
        for row in t.grid_text():
            self.lines.append("| " + " | ".join(c.replace("\n", " / ").strip() for c in row) + " |")
        for c in cells:                                # 칸 안의 표·그림은 표 뒤에 따로
            if any(el.tag in (HP + "tbl", HP + "pic") or el.find(".//" + HP + "pic") is not None
                   for p in c.paragraphs for run in p.findall("hp:run", NS) for el in run if el.tag != HP + "t"):
                self.lines.append(f"[표 {n}의 {c.row + 1}행 {c.col + 1}열 안]")
                self.paras(c.paragraphs, text=False)
        self.lines.append(f"[표 {n} 끝]")

    # ---------- 그림 ----------
    def picture(self, pic) -> None:
        self.pics += 1
        img = pic.find(".//hc:img", NS)
        href = self.hrefs.get(img.get("binaryItemIDRef")) if img is not None else None
        com = pic.find("hp:shapeComment", NS)
        note = ((com.text or "") if com is not None else "").strip().split("\n", 1)[0]
        note = "" if note.startswith("bpa:") else note        # 도구가 붙인 표시는 문서 내용이 아니다
        tail = f", 설명: {note}" if note else ""
        name, why = self._image(href)
        self.lines.append(f"[그림 {self.pics}: {name}{tail}]" if name else f"[그림 {self.pics}: 보내지 않음({why}){tail}]")

    def _image(self, href: str | None) -> tuple[str, str]:
        if not href or href not in self.doc.data:
            return "", "그림 파일 없음"
        if href in self.images:
            return self.images[href], ""
        if len(self.images) >= self.max_images:
            self.skipped += 1
            return "", f"그림 수 한도 {self.max_images}장"
        from PIL import Image
        data = self.doc.data[href]
        try:
            with Image.open(io.BytesIO(data)) as im:
                size = im.size
                ext = IMAGE_EXT.get(Path(href).suffix.lower())
                if ext is None or max(size) > MAX_SIDE:   # bmp·tif 등과 큰 그림은 줄여 PNG·JPEG 로 다시 쓴다
                    alpha = "A" in im.getbands() or im.mode == "P"
                    small = im.convert("RGBA" if alpha else "RGB")
                    small.thumbnail((MAX_SIDE, MAX_SIDE))
                    buf = io.BytesIO()
                    small.save(buf, "PNG" if alpha else "JPEG", quality=85)
                    data, ext = buf.getvalue(), ".png" if alpha else ".jpg"
                if len(data) > MAX_BYTES:                 # 사진을 PNG 로 넣은 그림 등: 흰 바탕에 JPEG 로 다시 쓴다
                    flat = Image.new("RGB", im.size, "white")
                    rgba = im.convert("RGBA")
                    flat.paste(rgba, mask=rgba.getchannel("A"))
                    flat.thumbnail((MAX_SIDE, MAX_SIDE))
                    buf = io.BytesIO()
                    flat.save(buf, "JPEG", quality=85)
                    data, ext = buf.getvalue(), ".jpg"
        except Exception:                              # wmf·emf 등 읽을 수 없는 형식
            self.skipped += 1
            return "", "읽을 수 없는 그림 형식"
        if size[0] < MIN_IMAGE_PX and size[1] < MIN_IMAGE_PX:
            return "", "작은 그림"
        name = f"img_{len(self.images) + 1:03d}{ext}"
        if self.folder is not None:
            (self.folder / name).write_bytes(data)
        self.images[href] = name
        return name, ""


def plan_lines(doc: HwpxDoc, folder: Path | None = None, max_images: int = MAX_IMAGES) -> tuple[list[str], list[str]]:
    """문서 전체의 글 줄과 보낸 그림 파일 이름(문서 순서). folder 가 있으면 그림 파일을 거기에 쓴다."""
    w = _Writer(doc, Path(folder) if folder else None, max_images)
    import re
    for name in sorted(doc.sections, key=lambda n: int(re.findall(r"\d+", n)[0])):
        w.paras(doc.sections[name].findall("hp:p", NS))
    return w.lines, list(w.images.values())


def export_text(hwpx: str | Path, folder: str | Path, max_images: int = MAX_IMAGES,
                part_lines: int = PART_LINES) -> tuple[list[tuple[str, int, int]], list[str]]:
    """사업계획서 글을 folder 에 plan_001.md … 로 나눠 쓰고 그림 파일을 둔다.
    돌려주는 값: ([(글 파일 이름, 첫 줄, 끝 줄)], [그림 파일 이름]). 줄 번호는 전체 글에서 1부터."""
    folder = Path(folder)
    lines, images = plan_lines(HwpxDoc(str(hwpx)), folder, max_images)
    parts = []
    for k, a in enumerate(range(0, max(len(lines), 1), part_lines), start=1):
        chunk = lines[a:a + part_lines]
        name = f"plan_{k:03d}.md"
        (folder / name).write_text("\n".join(chunk) + "\n", encoding="utf-8")
        parts.append((name, a + 1, a + len(chunk)))
    return parts, images
