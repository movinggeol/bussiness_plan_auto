"""PPTX 파일을 직접 쓰는 최소 모듈(패키지 설치 없이, 2026-11-20 사용자 결정).

도형(사각형·둥근 사각형·원), 글자 상자, 꺾인 선(점선 포함), 그림, 묶음을 슬라이드에 넣는다. 도형은 모두 PowerPoint에서
하나씩 고르고 고칠 수 있는 개별 요소이다. 좌표는 슬라이드마다 정한 단위(예: 도면 픽셀)로 받아 EMU로 바꾼다.

    deck = Deck()
    s = deck.slide(width=1200, height=800, title="설치 위치도")   # 단위 영역을 슬라이드에 맞춘다
    s.rect(10, 10, 100, 40, fill="#FFFFFF", line="#7F7F7F", text="상자", size=14)
    s.polyline([(0, 0), (50, 0), (50, 80)], color="#7030A0", width=2, dash=True)
    deck.save("out.pptx")

글자 크기(size)는 같은 단위의 글자 높이(PIL 글꼴 크기와 같은 뜻)이고 pt 로 바꿔 쓴다. 글꼴은 맑은 고딕이다.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

EMU_IN = 914400
SLIDE_W, SLIDE_H = 12192000, 6858000          # 16:9 (13.333 x 7.5 in)
MARGIN = int(0.25 * EMU_IN)
FONT = "맑은 고딕"
NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "application/vnd.openxmlformats-officedocument.presentationml"


def _hex(c: str | None) -> str | None:
    return None if not c else c.lstrip("#").upper()


def _fill(c: str | None, alpha: float | None = None) -> str:
    """채우기. alpha: 불투명도(0~1, 없으면 불투명)."""
    if not c:
        return "<a:noFill/>"
    a = f'<a:alpha val="{int(alpha * 100000)}"/>' if alpha is not None else ""
    return f'<a:solidFill><a:srgbClr val="{_hex(c)}">{a}</a:srgbClr></a:solidFill>'


class Slide:
    def __init__(self, deck: "Deck", index: int, width: float, height: float, title: str = ""):
        self.deck, self.index, self.title = deck, index, title
        avail_w, avail_h = SLIDE_W - 2 * MARGIN, SLIDE_H - 2 * MARGIN
        self.k = min(avail_w / max(width, 1), avail_h / max(height, 1))      # 단위 -> EMU
        self.ox = MARGIN + (avail_w - width * self.k) / 2
        self.oy = MARGIN + (avail_h - height * self.k) / 2
        self.shapes: list[tuple[str, tuple]] = []
        self.rels: list[tuple[str, str]] = []                                # (rId, 대상)
        self._groups: list[list[tuple[str, tuple]]] = []
        # 다시 읽을 도형의 표시(docs/ppt_roundtrip.md 3장): 대체 텍스트(descr)에 "<tag_prefix>:<tag>"를 적고,
        # 내보낸 범위(EMU)를 tags 에 남긴다. tag_prefix 가 비어 있으면 표시를 붙이지 않는다
        self.tag_prefix = ""
        self.tags: dict[str, dict] = {}
        self.info: dict = {}                     # 다시 읽을 때 쓰는 슬라이드 값(설치 위치도의 그림 영역 원점 등)

    # ---------- 단위 바꾸기 ----------
    def _x(self, v: float) -> int:
        return int(round(self.ox + v * self.k))

    def _y(self, v: float) -> int:
        return int(round(self.oy + v * self.k))

    def _l(self, v: float) -> int:
        return max(1, int(round(v * self.k)))

    def _pt(self, size: float) -> int:
        """단위 글자 크기 -> 1/100 pt. PIL 글꼴 크기(em)가 글자 높이이므로 그대로 pt 로 옮긴다."""
        return max(100, int(round(size * self.k / 12700 * 100)))

    def _id(self) -> int:
        self.deck.next_id += 1
        return self.deck.next_id

    def _nv(self, sid: int, name: str, tag: str | None, box, pts=None) -> str:
        """도형 이름(cNvPr). tag 가 있고 표시를 붙이는 슬라이드면 대체 텍스트에 표시를 적고 범위를 남긴다."""
        descr = ""
        if self.tag_prefix and not tag:          # 내보낸 꾸밈 도형: 다시 읽지 않지만 사람이 새로 그린 도형과 가른다
            descr = f' descr="{escape(self.tag_prefix + ":_")}"'
        if tag and self.tag_prefix:
            descr = f' descr="{escape(self.tag_prefix + ":" + tag)}"'
            self.tags[tag] = {"box": list(box), **({"pts": [list(q) for q in pts]} if pts else {})}
        return f'<p:cNvPr id="{sid}" name="{escape(name)} {sid}"{descr}/>'

    def _add(self, xml: str, box: tuple[int, int, int, int]) -> None:
        """도형 XML 과 범위(EMU x0, y0, x1, y1)를 넣는다. 묶는 중이면 묶음에 넣는다."""
        (self._groups[-1] if self._groups else self.shapes).append((xml, box))

    def _box(self, x, y, w, h) -> tuple[int, int, int, int]:
        x0, y0 = self._x(x), self._y(y)
        return x0, y0, x0 + self._l(w), y0 + self._l(h)

    def _xfrm(self, x, y, w, h) -> str:
        return (f'<a:xfrm><a:off x="{self._x(x)}" y="{self._y(y)}"/>'
                f'<a:ext cx="{self._l(w)}" cy="{self._l(h)}"/></a:xfrm>')

    def _ln(self, color, width, dash, arrow=None) -> str:
        """선 모양. arrow: "start"(첫 점) 또는 "end"(끝 점)에 삼각 화살촉(그림의 arrow_head 와 같은 자리), "both" 는 양쪽(2026-12-07)."""
        if not color:
            return "<a:ln><a:noFill/></a:ln>"
        d = '<a:prstDash val="dash"/>' if dash else ""
        head, tail = '<a:headEnd type="triangle" w="lg" len="lg"/>', '<a:tailEnd type="triangle" w="lg" len="lg"/>'
        tip = {"start": head, "end": tail, "both": head + tail}.get(arrow, "")
        return f'<a:ln w="{self._l(width)}">{_fill(color)}{d}{tip}</a:ln>'

    def _text(self, text, size, bold, color, align, anchor, wrap) -> str:
        """text: 글자(줄은 "\\n") 또는 줄마다 조각 목록 [[(글, 색 또는 None, 굵게 또는 None), ...], ...](메모 글 일부의 색·굵게, 2026-12-02).
        조각의 색·굵게가 None 이면 도형의 color·bold 를 쓴다"""
        if text is None:
            return ""
        lines = text if isinstance(text, list) else [[(ln, None, None)] for ln in str(text).split("\n")]
        paras = []
        for runs in lines:
            run = "".join(f'<a:r><a:rPr lang="ko-KR" sz="{self._pt(size)}" b="{1 if (bold if b_ is None else b_) else 0}" dirty="0">'
                          f'{_fill(c_ or color or "#000000")}<a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/></a:rPr>'
                          f'<a:t>{escape(t)}</a:t></a:r>' for t, c_, b_ in runs if t)
            paras.append(f'<a:p><a:pPr algn="{align}"/>{run}<a:endParaRPr lang="ko-KR" sz="{self._pt(size)}"/></a:p>')
        return (f'<p:txBody><a:bodyPr wrap="{"square" if wrap else "none"}" lIns="0" tIns="0" rIns="0" bIns="0" '
                f'anchor="{anchor}" rtlCol="0"><a:noAutofit/></a:bodyPr><a:lstStyle/>{"".join(paras)}</p:txBody>')

    # ---------- 도형 ----------
    def shape(self, kind: str, x, y, w, h, fill=None, line=None, line_w=1.0, dash=False, radius=None,
              text=None, size=12, bold=False, color="#000000", align="ctr", anchor="ctr", wrap=False, name="", tag=None,
              alpha=None, shadow=False) -> None:
        """kind: rect | roundRect | round2DiagRect(왼쪽 위·오른쪽 아래만 둥근 사각형) | ellipse. radius: 둥근 모서리 반지름(단위).
        alpha: 채우기 불투명도(0~1). shadow: 오른쪽 아래 그림자(HW 구성도 공간 틀, 양식 원본과 같은 효과)."""
        av = "<a:avLst/>"
        if kind in ("roundRect", "round2DiagRect") and radius is not None:
            adj = int(min(50000, max(0, radius / max(min(w, h), 1e-6) * 100000)))
            av = (f'<a:avLst><a:gd name="adj" fmla="val {adj}"/></a:avLst>' if kind == "roundRect" else
                  f'<a:avLst><a:gd name="adj1" fmla="val {adj}"/><a:gd name="adj2" fmla="val 0"/></a:avLst>')
        eff = ('<a:effectLst><a:outerShdw blurRad="50800" dist="38100" dir="2700000" algn="tl" rotWithShape="0">'
               '<a:srgbClr val="000000"><a:alpha val="40000"/></a:srgbClr></a:outerShdw></a:effectLst>') if shadow else ""
        sid = self._id()
        self._add(f'<p:sp><p:nvSpPr>{self._nv(sid, name or kind, tag, self._box(x, y, w, h))}<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                  f'<p:spPr>{self._xfrm(x, y, w, h)}<a:prstGeom prst="{kind}">{av}</a:prstGeom>{_fill(fill, alpha)}'
                  f'{self._ln(line, line_w, dash)}{eff}</p:spPr>'
                  f'{self._text(text if text is not None else "", size, bold, color, align, anchor, wrap)}</p:sp>',
                  self._box(x, y, w, h))
        if tag and tag in self.tags and text is not None:
            self.tags[tag]["text"] = ("\n".join("".join(r[0] for r in runs) for runs in text) if isinstance(text, list) else str(text))

    def rect(self, x, y, w, h, **kw) -> None:
        self.shape("rect", x, y, w, h, **kw)

    def round_rect(self, x, y, w, h, **kw) -> None:
        self.shape("roundRect", x, y, w, h, **kw)

    def ellipse(self, x, y, w, h, **kw) -> None:
        self.shape("ellipse", x, y, w, h, **kw)

    def text(self, x, y, w, h, text, size=12, bold=False, color="#000000", align="ctr", anchor="ctr", name="글자", tag=None) -> None:
        """테두리·바탕 없는 글자 상자."""
        self.shape("rect", x, y, w, h, text=text, size=size, bold=bold, color=color, align=align, anchor=anchor, name=name, tag=tag)

    def polyline(self, pts, color, width=1.0, dash=False, name="선", tag=None, arrow=None) -> None:
        """꺾인 선(점 2개 이상). PowerPoint의 '점 편집'으로 꺾이는 점을 옮길 수 있다. arrow: "start"·"end" 끝의 화살촉, "both" 양쪽."""
        if len(pts) < 2:
            return
        xs, ys = [self._x(p[0]) for p in pts], [self._y(p[1]) for p in pts]
        x0, y0 = min(xs), min(ys)
        w, h = max(1, max(xs) - x0), max(1, max(ys) - y0)
        path = "".join(f'<a:{"moveTo" if i == 0 else "lnTo"}><a:pt x="{px - x0}" y="{py - y0}"/></a:{"moveTo" if i == 0 else "lnTo"}>'
                       for i, (px, py) in enumerate(zip(xs, ys)))
        sid = self._id()
        nv = self._nv(sid, name, tag, (x0, y0, x0 + w, y0 + h), list(zip(xs, ys)))
        self._add(f'<p:sp><p:nvSpPr>{nv}<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                  f'<p:spPr><a:xfrm><a:off x="{x0}" y="{y0}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
                  f'<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/>'
                  f'<a:pathLst><a:path w="{w}" h="{h}">{path}</a:path></a:pathLst></a:custGeom><a:noFill/>'
                  f'{self._ln(color, width, dash, arrow)}</p:spPr></p:sp>', (x0, y0, x0 + w, y0 + h))

    def picture(self, src, x, y, w, h, fit=True, name="그림", tag=None) -> bool:
        """그림(파일 경로·PIL 그림·바이트)을 상자에 넣는다. fit 이면 비율을 지켜 가운데 맞춘다. 열지 못하면 False."""
        try:
            png, size = self.deck.media(src)
        except (OSError, ValueError):
            return False
        if fit:
            kk = min(w / size[0], h / size[1])
            nw, nh = size[0] * kk, size[1] * kk
            x, y, w, h = x + (w - nw) / 2, y + (h - nh) / 2, nw, nh
        rid = f"rId{len(self.rels) + 2}"
        self.rels.append((rid, f"../media/{png}"))
        sid = self._id()
        self._add(f'<p:pic><p:nvPicPr>{self._nv(sid, name, tag, self._box(x, y, w, h))}'
                  f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
                  f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
                  f'<p:spPr>{self._xfrm(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>',
                  self._box(x, y, w, h))
        return True

    # ---------- 묶음 ----------
    def begin_group(self) -> None:
        """이후 넣는 도형을 한 묶음으로 만든다(end_group 까지). 묶음 안의 도형도 PowerPoint에서 하나씩 고칠 수 있다."""
        self._groups.append([])

    def end_group(self, name: str = "묶음", tag=None) -> None:
        items = self._groups.pop()
        if not items:
            return
        sid = self._id()
        x0, y0 = min(b[0] for _, b in items), min(b[1] for _, b in items)
        x1, y1 = max(b[2] for _, b in items), max(b[3] for _, b in items)
        w, h = max(1, x1 - x0), max(1, y1 - y0)
        # 묶음 좌표를 자식과 같게 두면(chOff=off, chExt=ext) 자식은 슬라이드 좌표를 그대로 쓴다
        self._add(f'<p:grpSp><p:nvGrpSpPr>{self._nv(sid, name, tag, (x0, y0, x1, y1))}<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                  f'<p:grpSpPr><a:xfrm><a:off x="{x0}" y="{y0}"/><a:ext cx="{w}" cy="{h}"/>'
                  f'<a:chOff x="{x0}" y="{y0}"/><a:chExt cx="{w}" cy="{h}"/></a:xfrm></p:grpSpPr>'
                  f'{"".join(x for x, _ in items)}</p:grpSp>', (x0, y0, x1, y1))

    def xml(self) -> str:
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld {NS}><p:cSld name="{escape(self.title)}"><p:spTree>'
                '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                f'{"".join(x for x, _ in self.shapes)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')

    def rels_xml(self) -> str:
        rows = [f'<Relationship Id="rId1" Type="{REL}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>']
        rows += [f'<Relationship Id="{rid}" Type="{REL}/image" Target="{t}"/>' for rid, t in self.rels]
        return _rels(rows)


def _rels(rows: list[str]) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(rows)}</Relationships>')


class Deck:
    def __init__(self):
        self.slides: list[Slide] = []
        self.next_id = 1
        self.tag_prefix = ""                  # 새 슬라이드에 줄 표시 머리(docs/ppt_roundtrip.md 3장)
        self._media: dict[str, tuple[str, tuple[int, int]]] = {}
        self._data: dict[str, bytes] = {}

    def slide(self, width: float, height: float, title: str = "") -> Slide:
        s = Slide(self, len(self.slides) + 1, width, height, title)
        s.tag_prefix = self.tag_prefix
        self.slides.append(s)
        return s

    def media(self, src) -> tuple[str, tuple[int, int]]:
        """그림을 PNG 로 넣고 (파일 이름, 크기)를 돌려준다. 같은 파일은 한 번만 넣는다."""
        key = str(src) if isinstance(src, (str, Path)) else str(id(src))
        if key in self._media:
            return self._media[key]
        if isinstance(src, Image.Image):
            im = src
        elif isinstance(src, (bytes, bytearray)):
            im = Image.open(io.BytesIO(src))
        elif src is None:
            raise ValueError("그림이 없습니다")
        else:
            im = Image.open(src)
        im.load()
        im = im.convert("RGBA") if im.mode not in ("RGB", "RGBA") else im
        buf = io.BytesIO()
        im.save(buf, "PNG")
        name = f"image{len(self._media) + 1}.png"
        self._data[name] = buf.getvalue()
        self._media[key] = (name, im.size)
        return self._media[key]

    def save(self, path) -> None:
        n = len(self.slides)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", _content_types(n))
            z.writestr("_rels/.rels", _rels([
                f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="ppt/presentation.xml"/>',
                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>',
                f'<Relationship Id="rId3" Type="{REL}/extended-properties" Target="docProps/app.xml"/>']))
            z.writestr("docProps/core.xml", CORE)
            z.writestr("docProps/app.xml", APP.format(n=n))
            ids = "".join(f'<p:sldId id="{256 + i}" r:id="rId{i + 2}"/>' for i in range(n))
            z.writestr("ppt/presentation.xml", PRESENTATION.format(ids=ids, w=SLIDE_W, h=SLIDE_H))
            rows = [f'<Relationship Id="rId1" Type="{REL}/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
            rows += [f'<Relationship Id="rId{i + 2}" Type="{REL}/slide" Target="slides/slide{i + 1}.xml"/>' for i in range(n)]
            rows += [f'<Relationship Id="rId{n + 2}" Type="{REL}/presProps" Target="presProps.xml"/>',
                     f'<Relationship Id="rId{n + 3}" Type="{REL}/viewProps" Target="viewProps.xml"/>',
                     f'<Relationship Id="rId{n + 4}" Type="{REL}/theme" Target="theme/theme1.xml"/>',
                     f'<Relationship Id="rId{n + 5}" Type="{REL}/tableStyles" Target="tableStyles.xml"/>']
            z.writestr("ppt/_rels/presentation.xml.rels", _rels(rows))
            z.writestr("ppt/presProps.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentationPr {NS}/>')
            z.writestr("ppt/viewProps.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:viewPr {NS}/>')
            z.writestr("ppt/tableStyles.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>')
            z.writestr("ppt/theme/theme1.xml", THEME)
            z.writestr("ppt/slideMasters/slideMaster1.xml", MASTER)
            z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", _rels([
                f'<Relationship Id="rId1" Type="{REL}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>',
                f'<Relationship Id="rId2" Type="{REL}/theme" Target="../theme/theme1.xml"/>']))
            z.writestr("ppt/slideLayouts/slideLayout1.xml", LAYOUT)
            z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", _rels([
                f'<Relationship Id="rId1" Type="{REL}/slideMaster" Target="../slideMasters/slideMaster1.xml"/>']))
            for s in self.slides:
                z.writestr(f"ppt/slides/slide{s.index}.xml", s.xml())
                z.writestr(f"ppt/slides/_rels/slide{s.index}.xml.rels", s.rels_xml())
            for name, data in self._data.items():
                z.writestr(f"ppt/media/{name}", data)


def _content_types(n: int) -> str:
    over = [("/ppt/presentation.xml", f"{CT}.presentation.main+xml"),
            ("/ppt/slideMasters/slideMaster1.xml", f"{CT}.slideMaster+xml"),
            ("/ppt/slideLayouts/slideLayout1.xml", f"{CT}.slideLayout+xml"),
            ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
            ("/ppt/presProps.xml", f"{CT}.presProps+xml"), ("/ppt/viewProps.xml", f"{CT}.viewProps+xml"),
            ("/ppt/tableStyles.xml", f"{CT}.tableStyles+xml"),
            ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
            ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml")]
    over += [(f"/ppt/slides/slide{i + 1}.xml", f"{CT}.slide+xml") for i in range(n)]
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
            + "".join(f'<Override PartName="{p}" ContentType="{t}"/>' for p, t in over) + "</Types>")


CORE = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        '<dc:title>설비 도면</dc:title><dc:creator>bpa</dc:creator></cp:coreProperties>')
APP = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties '
       'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>bpa</Application>'
       '<Slides>{n}</Slides></Properties>')
PRESENTATION = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation ' + NS + ' saveSubsetFonts="1">'
                '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                '<p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="{w}" cy="{h}"/><p:notesSz cx="6858000" cy="9144000"/>'
                '</p:presentation>')
_EMPTY_TREE = ('<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>'
               '<a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree>')
_LVL = '<a:lvl1pPr><a:defRPr sz="{sz}"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/></a:defRPr></a:lvl1pPr>'
MASTER = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldMaster ' + NS + '><p:cSld>'
          '<p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>' + _EMPTY_TREE + '</p:cSld>'
          '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
          'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
          '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
          '<p:txStyles><p:titleStyle>' + _LVL.format(sz=3200) + '</p:titleStyle><p:bodyStyle>' + _LVL.format(sz=1800)
          + '</p:bodyStyle><p:otherStyle>' + _LVL.format(sz=1800) + '</p:otherStyle></p:txStyles></p:sldMaster>')
LAYOUT = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldLayout ' + NS + ' type="blank" preserve="1">'
          '<p:cSld name="빈 화면">' + _EMPTY_TREE + '</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
_FILL3 = ('<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3)
_LN3 = ''.join(f'<a:ln w="{w}"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>' for w in (6350, 12700, 19050))
THEME = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="bpa">'
         '<a:themeElements><a:clrScheme name="bpa">'
         '<a:dk1><a:srgbClr val="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
         '<a:dk2><a:srgbClr val="1F1F1F"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>'
         '<a:accent1><a:srgbClr val="4472C4"/></a:accent1><a:accent2><a:srgbClr val="ED7D31"/></a:accent2>'
         '<a:accent3><a:srgbClr val="A5A5A5"/></a:accent3><a:accent4><a:srgbClr val="FFC000"/></a:accent4>'
         '<a:accent5><a:srgbClr val="5B9BD5"/></a:accent5><a:accent6><a:srgbClr val="70AD47"/></a:accent6>'
         '<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>'
         f'<a:fontScheme name="bpa"><a:majorFont><a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/><a:cs typeface=""/></a:majorFont>'
         f'<a:minorFont><a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
         '<a:fmtScheme name="bpa"><a:fillStyleLst>' + _FILL3 + '</a:fillStyleLst><a:lnStyleLst>' + _LN3 + '</a:lnStyleLst>'
         '<a:effectStyleLst>' + '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3 + '</a:effectStyleLst>'
         '<a:bgFillStyleLst>' + _FILL3 + '</a:bgFillStyleLst></a:fmtScheme></a:themeElements>'
         '<a:objectDefaults/><a:extraClrSchemeLst/></a:theme>')
