"""사업계획서 반영 창의 미리 보기(2026-12-04 사용자 요청, docs/layout_tool.md 4.11).

반영 항목(sync_plan 의 키)을 누르면 그 항목만 반영했을 때의 결과를 저장하지 않고 만들어(run_sync dry), 기존 문서의 내용과 수정안을
나란히 보인다.

- 그림 항목(범례, 설치 위치도, HW 구성도, 데이터 집계 포인트, 표준연계): 문서의 그 자리 그림(반영 전)과 넣을 그림(반영 후).
- 표·문장 항목(양식 초안, 장비 세부내역·사업비 표와 본문 문장, SW·HW 보유현황 표): 그 항목의 표(ITEM_TABLES)는 바뀌지 않아도,
  그 밖의 표는 내용이 달라질 때 반영 전·후 HTML 로 보이고, 바뀌는 칸은 표시한다. 표 밖 문장 등 바뀌는 것은 변경 목록(절, 항목, 칸, 전, 후)으로 보인다.

"기존 문서"는 반영 창에서 고른 사업계획서 파일(바꿀 문서)에서 읽는다. 지난 반영 결과나 작업 기록은 쓰지 않는다
(2026-12-04 사용자 확인: "바꿀 사업계획서 문서에서 읽어서 띄우라").

양식 초안(draft)을 함께 고른 작성 전 양식이면 미리 보기도 양식 초안을 함께 만든다(초안이 표 모양을 바꾸므로).
문서·기준정보·기록 파일은 바꾸지 않는다.
"""
from __future__ import annotations

import base64
import html
import io
from pathlib import Path

from PIL import Image

from hwpx_doc import HP, Table

PICTURE_KEYS = ("legend", "hw", "collect", "standard")    # 그 밖에 layout:<도면 id>
PREVIEW_W = 1600              # 미리 보기 그림의 가장 큰 너비(화면에 보내는 크기)
TABLE_NAMES = {"t16": "SW·HW 보유현황", "t22": "도입예정 장비 세부내역", "t43": "H/W 구입비", "t44": "N/W 구축비",
               "t41": "사업비 총괄", "t42": "S/W 구입·개발비", "plan_table": "AI 제조데이터 수집", "goal_table": "주요 공정별 추진 목표"}


ITEM_TABLES = {"tables": ("t22", "t41", "t43", "t44"), "t16": ("t16",)}   # 항목마다 늘 보이는 문서의 표(바뀌지 않아도)


def is_picture(key: str) -> bool:
    return key in PICTURE_KEYS or key.startswith("layout:")


def _png_url(data: bytes | None) -> str | None:
    """그림 바이트를 화면에 보낼 PNG data URL 로(너비 PREVIEW_W 까지 줄인다). 읽지 못하면 None."""
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as src:
            im = Image.new("RGB", src.size, "white")      # 투명한 곳은 흰 바탕(그냥 RGB 로 바꾸면 검게 나온다, 문서 바탕은 흰색)
            im.paste(src.convert("RGBA"), mask=src.convert("RGBA"))
            if im.width > PREVIEW_W:
                im = im.resize((PREVIEW_W, max(1, round(im.height * PREVIEW_W / im.width))), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "PNG")
    except (OSError, ValueError):
        return None
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _tables(doc) -> list:
    """문서의 표(hp:tbl, 표 안의 표 포함) 문서 순서대로."""
    out = []
    for name in sorted(doc.sections, key=lambda n: int("".join(c for c in n if c.isdigit()) or 0)):
        out += list(doc.sections[name].iter(HP + "tbl"))
    return out


def _texts(tbl) -> dict:
    return {(c.row, c.col): c.text for c in Table(tbl).cells()}


def table_html(tbl, marks: set | None = None) -> str:
    """표를 HTML 표로(합친 칸은 rowspan·colspan). marks: 표시할 칸 {(행, 열)}(바뀌는 칸)."""
    rows: dict[int, list] = {}
    for c in Table(tbl).cells():
        rows.setdefault(c.row, []).append(c)
    out = ["<table class=\"pvTbl\">"]
    for r in sorted(rows):
        out.append("<tr>")
        for c in sorted(rows[r], key=lambda x: x.col):
            span = (f' rowspan="{c.rowspan}"' if c.rowspan > 1 else "") + (f' colspan="{c.colspan}"' if c.colspan > 1 else "")
            cls = ' class="chg"' if marks and (c.row, c.col) in marks else ""
            out.append(f"<td{span}{cls}>" + html.escape(c.text).replace("\n", "<br>") + "</td>")
        out.append("</tr>")
    out.append("</table>")
    return "".join(out)


def _table_names(doc) -> dict:
    """표 요소 → 이름(양식 설정의 제목으로 찾은 표만)."""
    from form_config import find_table
    names = {}
    for key, label in TABLE_NAMES.items():
        try:
            t = find_table(doc, key)
        except (KeyError, ValueError):
            t = None
        if t is not None and t.tbl not in names:
            names[t.tbl] = label
    return names


def _pair(b, a, name: str) -> dict:
    tb, ta = _texts(b), _texts(a)
    marks = {k for k in set(tb) | set(ta) if tb.get(k) != ta.get(k)}
    return {"name": name, "before": table_html(b, marks), "after": table_html(a, marks), "n": len(marks)}


def changed_tables(before, after, keep: tuple = ()) -> list[dict]:
    """반영 전·후 문서의 표 [{name, before, after, n}](n: 바뀌는 칸 수, 문서 순서). 표는 문서 순서로 짝짓는다.
    keep(양식 설정의 표 키, 예: "t22")의 표는 바뀌지 않아도 넣고, 그 밖의 표는 내용이 달라질 때만 넣는다."""
    from form_config import find_table
    names = _table_names(after)
    kept = set()
    for key in keep:
        try:
            t = find_table(before, key)
        except (KeyError, ValueError):
            t = None
        if t is not None:
            kept.add(t.tbl)
    out = []
    for i, (b, a) in enumerate(zip(_tables(before), _tables(after))):
        if b in kept or _texts(b) != _texts(a):
            out.append(_pair(b, a, names.get(a) or f"표 {i + 1}"))
    return out


def preview(pdir, src, key: str, picked: list[str] | None = None) -> dict:
    """항목 key 하나를 반영했을 때의 미리 보기.

    돌려주는 값: {"key", "kind": "picture"|"table", "pictures": [{before, after}](그림 항목, data URL),
                 "tables": [{name, before, after, n}](표 항목, HTML), "changes": [{section, item, field, before, after}],
                 "notes": [문장], "applied": bool(반영할 것이 있었는지)}"""
    from form_config import open_doc
    from sync_run import run_sync
    pdir, src = Path(pdir), Path(src)
    only = [key] + (["draft"] if key != "draft" and "draft" in (picked or []) else [])
    r = run_sync(pdir, src, pdir / "out" / "_preview.hwpx", only=only, dry=True)
    doc = r["doc"]
    changes = [{"section": c.section, "item": c.item, "field": c.field, "before": c.before, "after": c.after}
               for c in r["changes"]]
    out = {"key": key, "kind": "picture" if is_picture(key) else "table", "pictures": [], "tables": [],
           "changes": changes, "notes": r["notes"], "applied": key in r["applied"]}
    if is_picture(key):
        hit = r["slots"].get(key)
        if hit:
            out["pictures"].append({"before": _png_url(r["before_pics"].get(key)),
                                    "after": _png_url(doc.data.get(hit[2])) if key in r["applied"] else None})
        if hit and key == "hw" and key in r["applied"]:     # 여러 장으로 나눠 넣은 HW 구성도(bpa:hw#2 …, 2026-12-04 담꽃)
            from diagrams import HW_TAG
            src_doc, k = open_doc(src, pdir), 2
            while (more := doc.find_picture(f"{HW_TAG}#{k}")) is not None:
                out["pictures"].append({"before": _png_url(src_doc.data.get(more[2])), "after": _png_url(doc.data.get(more[2]))})
                k += 1
    else:
        out["tables"] = changed_tables(open_doc(src, pdir), doc, ITEM_TABLES.get(key, ()))
    return out
