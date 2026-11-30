"""PowerPoint 에서 고친 도면 PPT 를 다시 읽어 도구 자료에 반영한다(2026-11-26 사용자 요청, docs/ppt_roundtrip.md).

흐름: read_pptx(슬라이드의 도형과 표시) -> compare(내보낸 기록과 비교해 그림마다 바뀐 것) -> apply(고른 것을 자료에 쓰고 새 버전).
표시는 diagram_ppt.export_pptx 가 도형의 대체 텍스트(descr)에 붙인 "bpa:<내보내기 id>:<슬라이드 키>:<도형 키>"이다.
좌표: 내보낸 기록의 슬라이드 변환(k, ox, oy)으로 EMU 를 그림 단위로 되돌린다. 묶음(grpSp)은 묶음 변환을 풀어 계산하고,
묶음을 옮긴 거리는 내보낸 묶음 가운데에 묶음 변환을 적용해 잰다(묶음 안의 도형을 옮겨 묶음 범위가 바뀌어도 맞다).
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from lxml import etree

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
TAG_RE = re.compile(r"^bpa:(e\d{17}):(hw|(?:layout|collect):[^:]+):(.+)$")
MOVE_TOL = 1.0              # 그림 단위: 이보다 작게 옮긴 것은 반올림 차이로 본다
MAX_PPTX = 60 * 1024 * 1024


class ImportError_(ValueError):
    pass


# ---------- 읽기 ----------
def _text_of(el) -> str | None:
    tx = el.find("p:txBody", NS)
    if tx is None:
        return None
    return "\n".join("".join(t.text or "" for t in p.findall(".//a:t", NS)) for p in tx.findall("a:p", NS)).strip("\n")


def _slide_shapes(xml: bytes) -> list[dict]:
    """한 슬라이드의 도형(묶음 안의 것도). 값: {"tag", "kind": sp|pic|grpSp|cxnSp, "name", "box": [x0,y0,x1,y1](EMU, 슬라이드 기준),
    "tf": 그 도형에 적용된 변환(a,b,c,d: x' = a*x + b), "own": 묶음이면 자기 변환까지 더한 변환, "pts": 꺾인 선의 점, "text", "top"}."""
    root = etree.fromstring(xml)
    out: list[dict] = []

    def walk(el, tf, top):
        a, b, c, d = tf
        for ch in el:
            tag = etree.QName(ch).localname
            if tag not in ("sp", "pic", "grpSp", "cxnSp"):
                continue
            nv = ch.find(".//p:cNvPr", NS)
            descr = (nv.get("descr") or "") if nv is not None else ""
            name = (nv.get("name") or "") if nv is not None else ""
            if tag == "grpSp":
                x = ch.find("p:grpSpPr/a:xfrm", NS)
                if x is None or any(x.find(f"a:{k}", NS) is None for k in ("off", "ext", "chOff", "chExt")):
                    walk(ch, tf, False)
                    continue
                off, ext, cho, che = (x.find(f"a:{k}", NS) for k in ("off", "ext", "chOff", "chExt"))
                ox, oy, ew, eh = (int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy")))
                sx = ew / max(1, int(che.get("cx")))
                sy = eh / max(1, int(che.get("cy")))
                own = (a * sx, a * (ox - int(cho.get("x")) * sx) + b, c * sy, c * (oy - int(cho.get("y")) * sy) + d)
                out.append({"tag": descr, "kind": tag, "name": name, "top": top, "tf": tf, "own": own,
                            "box": [a * ox + b, c * oy + d, a * (ox + ew) + b, c * (oy + eh) + d], "text": None})
                walk(ch, own, False)
                continue
            x = ch.find("p:spPr/a:xfrm", NS)
            if x is None or x.find("a:off", NS) is None or x.find("a:ext", NS) is None:
                continue
            off, ext = x.find("a:off", NS), x.find("a:ext", NS)
            ox, oy, ew, eh = int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))
            item = {"tag": descr, "kind": tag, "name": name, "top": top, "tf": tf, "own": tf,
                    "box": [a * ox + b, c * oy + d, a * (ox + ew) + b, c * (oy + eh) + d], "text": _text_of(ch)}
            path = ch.find("p:spPr/a:custGeom/a:pathLst/a:path", NS)
            if path is not None:
                pw, ph = int(path.get("w") or ew or 1), int(path.get("h") or eh or 1)
                pts = []
                for p in path.iter(f"{{{NS['a']}}}pt"):
                    px = ox + int(p.get("x")) * ew / max(1, pw)
                    py = oy + int(p.get("y")) * eh / max(1, ph)
                    pts.append([a * px + b, c * py + d])
                item["pts"] = pts
            out.append(item)

    walk(root.find("p:cSld/p:spTree", NS), (1, 0, 1, 0), True)
    return out


def read_pptx(path) -> list[dict]:
    """슬라이드 목록 [{"index", "shapes"}](슬라이드 순서)."""
    path = Path(path)
    if path.stat().st_size > MAX_PPTX:
        raise ImportError_("PPT 파일이 너무 큽니다(60MB까지)")
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise ImportError_("PPT(.pptx) 파일이 아닙니다") from e
    with z:
        names = z.namelist()
        order = _slide_order(z)
        slides = []
        for i, n in enumerate(order, start=1):
            if n in names:
                slides.append({"index": i, "shapes": _slide_shapes(z.read(n))})
    return slides


def _slide_order(z: zipfile.ZipFile) -> list[str]:
    """프레젠테이션의 슬라이드 순서(사람이 순서를 바꿨을 수 있다)."""
    try:
        pres = etree.fromstring(z.read("ppt/presentation.xml"))
        rels = etree.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
    except KeyError:
        return sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                      key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[-1]).group()))
    target = {r.get("Id"): r.get("Target") for r in rels}
    out = []
    for s in pres.iter(f"{{{NS['p']}}}sldId"):
        t = target.get(s.get(f"{{{NS['r']}}}id"), "")
        out.append("ppt/" + t.lstrip("/").replace("../", "") if not t.startswith("ppt/") else t)
    return out


# ---------- 비교 ----------
def _center(box) -> tuple[float, float]:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def _displacement(shape: dict, exported_box) -> tuple[float, float]:
    """내보낸 뒤 옮긴 거리(EMU). 묶음은 내보낸 가운데에 묶음 변환을 적용한 차이, 그 밖에는 가운데의 차이."""
    px, py = _center(exported_box)
    if shape["kind"] == "grpSp":
        a, b, c, d = shape["own"]
        return a * px + b - px, c * py + d - py
    nx, ny = _center(shape["box"])
    return nx - px, ny - py


def _match(slides: list[dict]) -> tuple[str | None, dict]:
    """표시로 슬라이드를 고른다. 값: (내보내기 id, {슬라이드 키: {"tags": {도형 키: 도형}, "new": [표시 없는 맨 위 도형], "extra": [겹친 표시]}})."""
    eid, figs = None, {}
    for sl in slides:
        for sh in sl["shapes"]:
            m = TAG_RE.match(sh["tag"])
            if not m:
                continue
            eid = eid or m.group(1)
            fig = figs.setdefault(m.group(2), {"slide": sl["index"], "tags": {}, "new": [], "extra": []})
            key = m.group(3)
            if key == "_":
                continue
            if key in fig["tags"]:
                fig["extra"].append(sh)          # 복사해 붙인 도형(표시가 같다): 새 도형으로 본다
            else:
                fig["tags"][key] = sh
        keys = {TAG_RE.match(sh["tag"]).group(2) for sh in sl["shapes"] if TAG_RE.match(sh["tag"])}
        if len(keys) == 1:
            fig = figs[keys.pop()]
            fig["new"] += [sh for sh in sl["shapes"] if sh["top"] and not TAG_RE.match(sh["tag"])]
    for fig in figs.values():
        fig["new"] += fig.pop("extra")
    return eid, figs


def compare(pdir, path) -> dict:
    """고친 PPT 와 내보낸 기록을 비교한다. 값: {"export_id", "figures": [{"key", "label", "changes": [바꿀 것], "notes": [알림],
    "new_shapes": [표시 없는 도형]}], "errors": []}. 바꿀 것: {"id", "kind": move|delete|text, "label", "before", "after", "op"}."""
    from diagram_ppt import load_export_record
    from diagram_versions import figure_label
    pdir = Path(pdir)
    slides = read_pptx(path)
    eid, figs = _match(slides)
    if eid is None:
        raise ImportError_("이 PPT에서 도구가 내보낸 표시를 찾지 못했습니다. 이 기능 전에 내보낸 PPT이거나 다른 파일입니다. "
                           "'PPT 다운로드'로 다시 받은 파일을 수정해 업로드하십시오.")
    rec = load_export_record(pdir, eid)
    if rec is None:
        raise ImportError_("이 PPT를 내보낸 기록을 찾지 못했습니다(다른 고객사의 PPT이거나 오래되어 삭제한 기록입니다). "
                           "'PPT 다운로드'로 다시 받은 파일을 수정해 업로드하십시오.")
    out = []
    for key, srec in rec["slides"].items():
        fig = figs.get(key, {"tags": {}, "new": []})
        try:
            label = figure_label(pdir, key)
        except ValueError:
            out.append({"key": key, "label": srec.get("title", key), "changes": [], "new_shapes": [],
                        "notes": ["이 그림의 도면이 지금 없어 반영하지 않습니다"]})
            continue
        kind = key.split(":", 1)[0]
        f = _compare_layout if kind == "layout" else _compare_offsets
        changes, notes = f(pdir, key, srec, fig)
        new = [_describe_new(sh, srec) for sh in fig["new"]]
        out.append({"key": key, "label": label, "changes": changes, "notes": notes, "new_shapes": new, "slide": fig.get("slide")})
    return {"export_id": eid, "figures": out, "exported": rec.get("time")}


def _units(srec: dict, x: float, y: float) -> tuple[float, float]:
    info = srec.get("info") or {}
    return (x - srec["ox"]) / srec["k"] + info.get("bx0", 0), (y - srec["oy"]) / srec["k"] + info.get("by0", 0)


def _describe_new(sh: dict, srec: dict) -> dict:
    x0, y0 = _units(srec, sh["box"][0], sh["box"][1])
    x1, y1 = _units(srec, sh["box"][2], sh["box"][3])
    kind = {"sp": "도형", "pic": "그림", "grpSp": "묶음", "cxnSp": "연결선"}.get(sh["kind"], sh["kind"])
    if sh["kind"] == "sp" and sh.get("pts"):
        kind = "선"
    return {"type": kind, "name": re.sub(r"\s+\d+$", "", sh["name"]), "text": sh.get("text") or "",
            "box": [round(x0), round(y0), round(x1), round(y1)]}


def _r(v: float) -> int:
    return int(round(v))


def _compare_layout(pdir: Path, key: str, srec: dict, fig: dict) -> tuple[list[dict], list[str]]:
    from layout import elements_of, load_layout, style_of
    from workspace import find_drawing
    did = key.split(":", 1)[1]
    meta = find_drawing(pdir, did)
    lay = load_layout(pdir, meta["layout"])
    from PIL import Image
    with Image.open(pdir / lay["drawing"]) as im:
        width = im.size[0]
    items, els = lay.get("items", []), elements_of(lay, width)
    style = style_of(lay)
    k = srec["k"]
    tol = MOVE_TOL * k
    exported = srec.get("tags", {})
    changes, notes = [], []
    rec_items = srec.get("items") or []

    def item_ok(i: int) -> bool:
        if i >= len(items) or i >= len(rec_items) or [items[i].get("eq"), items[i].get("kind")] != rec_items[i]:
            return False
        return True

    from legend import legend_items
    from equipment import Project
    prj = Project.load(pdir / "project.json")
    names = {e.id: e.name for e in legend_items(prj)}

    def ilabel(i: int) -> str:
        it = rec_items[i] if i < len(rec_items) else ["?", "?"]
        return f"{names.get(it[0], it[0])}({'신규' if it[1] == 'new' else '기존'}) {i + 1}번째 배치"

    skipped = set()
    for tag, ex in exported.items():
        m = re.fullmatch(r"it(\d+):(dot|pt|card|lead)", tag)
        e = re.fullmatch(r"el(\d+)", tag)
        sh = fig["tags"].get(tag)
        if m:
            i, part = int(m.group(1)), m.group(2)
            if not item_ok(i):
                if i not in skipped:
                    skipped.add(i)
                    notes.append(f"{ilabel(i)}: 내보낸 뒤 화면에서 배치가 바뀌어 반영하지 않았습니다")
                continue
            it = items[i]
            if sh is None:
                if part in ("dot", "pt") or (part == "card" and style == "photo"):
                    changes.append({"id": f"{key}|{tag}|del", "kind": "delete", "label": ilabel(i), "before": "배치됨",
                                    "after": "배치 삭제(미배치 수량으로)", "op": {"t": "del_item", "i": i}})
                else:
                    notes.append(f"{ilabel(i)}: PPT에서 {'카드' if part == 'card' else '지시선'}을 삭제했지만 반영하지 않습니다"
                                 "(카드·지시선은 화면의 '이미지 숨김'으로 수정합니다)")
                continue
            if part == "lead":
                pts = sh.get("pts") or []
                if len(pts) < 2:
                    continue
                inner = [list(map(_r, _units(srec, *p))) for p in pts[1:-1]]
                old = [list(map(_r, _units(srec, *p))) for p in (ex.get("pts") or [])[1:-1]]
                if len(inner) != len(old) or any(abs(a - b) >= MOVE_TOL for p, q in zip(inner, old) for a, b in zip(p, q)):
                    changes.append({"id": f"{key}|{tag}", "kind": "move", "label": f"{ilabel(i)} 지시선 꺾이는 점",
                                    "before": f"{len(old)}개", "after": f"{len(inner)}개", "op": {"t": "bends", "i": i, "bends": inner}})
                continue
            dx, dy = _displacement(sh, ex["box"])
            if abs(dx) < tol and abs(dy) < tol:
                continue
            cx, cy = _center(ex["box"])
            nx, ny = _units(srec, cx + dx, cy + dy)
            if part == "card" and style != "photo":
                before = (it.get("cx", it["x"]), it.get("cy", it["y"]))
                op = {"t": "card", "i": i, "cx": _r(nx), "cy": _r(ny)}
                what = "카드"
            else:
                before = (it["x"], it["y"])
                op = {"t": "point", "i": i, "x": _r(nx), "y": _r(ny)}
                what = "설치 위치"
            changes.append({"id": f"{key}|{tag}", "kind": "move", "label": f"{ilabel(i)} {what}",
                            "before": f"({_r(before[0])}, {_r(before[1])})", "after": f"({_r(nx)}, {_r(ny)})", "op": op})
        elif e:
            j = int(e.group(1))
            if j >= len(els):
                continue
            el = els[j]
            what = {"text": "제목", "key": "색 설명 상자", "list": "설치 장비 목록"}.get(el.get("type"), "요소")
            if sh is None:
                changes.append({"id": f"{key}|{tag}|del", "kind": "delete", "label": what, "before": "있음", "after": "삭제",
                                "op": {"t": "del_el", "j": j}})
                continue
            dx, dy = _displacement(sh, ex["box"])
            if abs(dx) >= tol or abs(dy) >= tol:
                nx, ny = _units(srec, ex["box"][0] + dx, ex["box"][1] + dy)
                changes.append({"id": f"{key}|{tag}", "kind": "move", "label": what, "before": f"({_r(el['x'])}, {_r(el['y'])})",
                                "after": f"({_r(nx)}, {_r(ny)})", "op": {"t": "el_move", "j": j, "x": _r(nx), "y": _r(ny)}})
            if el.get("type") == "text" and sh.get("text") is not None and ex.get("text") is not None \
                    and sh["text"].strip() != ex["text"].strip():
                changes.append({"id": f"{key}|{tag}|text", "kind": "text", "label": what, "before": ex["text"], "after": sh["text"],
                                "op": {"t": "el_text", "j": j, "text": sh["text"].strip()}})
    return changes, notes


def _compare_offsets(pdir: Path, key: str, srec: dict, fig: dict) -> tuple[list[dict], list[str]]:
    """HW 구성도·데이터 집계 포인트: 표시(box:<식별자>)가 붙은 도형을 옮긴 거리로 위치 조정(dx, dy)을 고친다.
    HW 구성도는 틀(frame)을 옮기면 화면에서 그 안 상자가 함께 옮겨지므로, PPT 에서 틀만 옮긴 경우 안 상자는 제자리에 두도록 뺀다.
    상자 안 요소(#name 등)는 상자 묶음과 함께 옮겨지므로 묶음을 옮긴 거리를 뺀 만큼만 요소 옮김으로 본다."""
    k = srec["k"]
    exported, base = srec.get("tags", {}), dict(srec.get("offsets") or {})
    frames = _hw_frames(pdir) if key == "hw" else {}
    disp: dict[str, tuple[float, float]] = {}
    changes, notes = [], []
    for tag, ex in exported.items():
        if not tag.startswith("box:"):
            continue
        sh = fig["tags"].get(tag)
        if sh is None:
            notes.append(f"{_box_label(tag)}: PPT에서 삭제했지만 반영하지 않습니다(구성은 HW 구성도 수정 창에서 수정합니다)")
            continue
        dx, dy = _displacement(sh, ex["box"])
        disp[tag[4:]] = (dx / k, dy / k)
        if sh.get("text") is not None and ex.get("text") is not None and sh["text"].strip() != ex["text"].strip():
            notes.append(f"{_box_label(tag)}: 글자를 '{ex['text']}' -> '{sh['text']}'(으)로 고쳤지만 반영하지 않습니다"
                         "(명칭·데이터 항목은 설비 정보 창·데이터 수집 구성 창에서 고칩니다)")
    for bid, (dx, dy) in disp.items():
        own_dx, own_dy = dx, dy
        if "#" in bid:                                    # 상자 안 요소: 상자를 옮긴 만큼 뺀다
            parent = disp.get(bid.split("#", 1)[0], (0.0, 0.0))
            own_dx, own_dy = dx - parent[0], dy - parent[1]
        elif frames.get(bid):                             # 틀 안 상자: 틀을 옮긴 만큼 뺀다(라인 틀 안 그룹 틀은 PPT 에 없어 라인 틀을 본다)
            fid = frames[bid]
            fr = disp.get(fid) or disp.get(frames.get(fid, ""), (0.0, 0.0))
            own_dx, own_dy = dx - fr[0], dy - fr[1]
        if abs(own_dx) < MOVE_TOL and abs(own_dy) < MOVE_TOL:
            continue
        o = base.get(bid) or {"dx": 0, "dy": 0}
        new = {"dx": _r(o["dx"] + own_dx), "dy": _r(o["dy"] + own_dy)}
        changes.append({"id": f"{key}|box:{bid}", "kind": "move", "label": _box_label("box:" + bid),
                        "before": f"옮김 ({_r(o['dx'])}, {_r(o['dy'])})", "after": f"옮김 ({new['dx']}, {new['dy']})",
                        "op": {"t": "offset", "id": bid, **new}})
    return changes, notes


def _hw_frames(pdir: Path) -> dict[str, str]:
    """HW 구성도 상자 -> 그 상자를 감싸는 틀 식별자(틀을 옮기면 함께 옮겨지는 상자)."""
    from collection import load_collection
    from equipment import Project
    from hw_diagram import layout_hw, load_offsets
    try:
        prj = Project.load(pdir / "project.json")
        geo = layout_hw(prj, load_collection(pdir), 1.0, load_offsets(pdir))
    except Exception:        # noqa: BLE001  (틀을 모르면 틀 보정 없이 비교한다)
        return {}
    return {b["id"]: b["frame"] for b in geo["boxes"] if b.get("frame")}


def _box_label(tag: str) -> str:
    bid = tag[4:] if tag.startswith("box:") else tag
    base, _, part = bid.partition("#")
    words = [("upper", "상위 시스템"), ("frame:", "그룹 영역"), ("pframe:", "공정 영역"), ("line:", "라인명"), ("area:", "집계 영역"),
             ("note:", "도면에 없는 그룹"), ("link:", "통신 표기"), ("legend", "범례"), ("office:", "사무실 기기"), ("manual:", "직접 입력")]
    name = next((w for p, w in words if base.startswith(p)), "")
    if not name and base.startswith("group:"):
        sub = base.split("/", 1)[-1]
        name = {"collector": "집계 장치", "plc": "PLC", "unit": "묶음"}.get(sub.split(":")[0], "대상 설비" if "target" in sub else "입력 장치")
    part_name = {"name": " 명칭", "pic": " 이미지", "text": " 데이터 항목"}.get(part, "")
    return f"{name or '상자'}{part_name} [{base}]"


# ---------- 반영 ----------
def apply(pdir, result: dict, picks: list[str], filename: str = "", extra_ops: dict | None = None) -> list[dict]:
    """compare 의 결과에서 고른 바꿀 것(picks: id 목록)을 자료에 쓰고 그림마다 새 버전을 만든다.
    extra_ops: {그림 키: [op]}(Claude 제안 중 고른 것). 바꾼 그림의 새 버전 목록을 돌려준다."""
    from diagram_versions import save_version
    pdir = Path(pdir)
    chosen = set(picks)
    made = []
    for fig in result["figures"]:
        ops = [c["op"] for c in fig["changes"] if c["id"] in chosen] + list((extra_ops or {}).get(fig["key"], []))
        if not ops:
            continue
        save_version(pdir, fig["key"], "PPT 반영 전", filename)
        kind, _, did = fig["key"].partition(":")
        if kind == "layout":
            _apply_layout(pdir, did, ops)
        elif kind == "collect":
            from collect_diagram import load_offsets, save_offsets
            offs = load_offsets(pdir, did)
            for op in ops:
                if op["t"] == "offset":
                    offs[op["id"]] = {"dx": op["dx"], "dy": op["dy"]}
            save_offsets(pdir, did, offs)
        else:
            from hw_diagram import load_offsets, save_offsets
            offs = load_offsets(pdir)
            for op in ops:
                if op["t"] == "offset":
                    offs[op["id"]] = {"dx": op["dx"], "dy": op["dy"]}
            save_offsets(pdir, offs)
        v = save_version(pdir, fig["key"], "PPT 반영", filename)
        made.append({"key": fig["key"], "label": fig["label"], **v})
    return made


def _apply_layout(pdir: Path, did: str, ops: list[dict]) -> None:
    from equipment import Project
    from layout import elements_of, load_layout, save_layout, validate_layout
    from workspace import find_drawing
    from PIL import Image
    meta = find_drawing(pdir, did)
    lay = load_layout(pdir, meta["layout"])
    with Image.open(pdir / lay["drawing"]) as im:
        width = im.size[0]
    items = lay.setdefault("items", [])
    els = [dict(e) for e in elements_of(lay, width)]
    drop_items, drop_els = set(), set()
    for op in ops:
        t = op["t"]
        if t == "point":
            items[op["i"]].update(x=op["x"], y=op["y"])
        elif t == "card":
            items[op["i"]].update(cx=op["cx"], cy=op["cy"])
        elif t == "bends":
            if op["bends"]:
                items[op["i"]]["bends"] = op["bends"][:20]
            else:
                items[op["i"]].pop("bends", None)
        elif t == "del_item":
            drop_items.add(op["i"])
        elif t == "el_move":
            els[op["j"]].update(x=op["x"], y=op["y"])
        elif t == "el_text":
            els[op["j"]]["text"] = op["text"]
        elif t == "del_el":
            drop_els.add(op["j"])
        elif t == "add_text":                                   # Claude 제안: 글자 요소 더하기
            els.append({"type": "text", "x": op["x"], "y": op["y"], "size": op.get("size", 14), "text": op["text"]})
    lay["items"] = [it for i, it in enumerate(items) if i not in drop_items]
    lay["elements"] = [e for j, e in enumerate(els) if j not in drop_els]
    errs = validate_layout(lay, Project.load(pdir / "project.json"))
    if errs:
        raise ImportError_("반영하면 배치가 올바르지 않습니다: " + "; ".join(errs[:3]))
    save_layout(pdir, lay, meta["layout"])


# ---------- Claude 로 새 도형 읽기(화면에서 "Claude로 읽기"를 누를 때만, 결정 2) ----------
SCRIPT = Path(__file__).with_name("ppt_auto.ps1")
CLAUDE_SCHEMA = {"type": "object", "required": ["proposals"], "properties": {"proposals": {"type": "array", "items": {
    "type": "object", "required": ["shape", "action", "reason"],
    "properties": {"shape": {"type": "integer"}, "action": {"type": "string", "enum": ["add_text", "none"]},
                   "text": {"type": "string"}, "reason": {"type": "string"}}}}}}


def slide_png(pptx, index: int, out_png) -> bool:
    """PowerPoint 로 슬라이드 한 장을 그림으로 만든다. PowerPoint 가 없거나 실패하면 False(도형 목록만 보낸다)."""
    import subprocess
    cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-In", str(Path(pptx).resolve()),
           "-Index", str(int(index)), "-Out", str(Path(out_png).resolve())]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "OK=1" in r.stdout and Path(out_png).exists()


def _claude_prompt(fig: dict, has_image: bool) -> str:
    kind = fig["key"].split(":", 1)[0]
    nl = chr(10)
    rows = nl.join(f"{i}. 종류 {s['type']}, 이름 '{s['name']}', 글자 '{s['text']}', 범위 {s['box']}"
                   for i, s in enumerate(fig["new_shapes"]))
    can = ("설치 위치도는 글자 요소를 더할 수 있다(action add_text, text 에 넣을 글자). 그 밖의 도형(화살표, 표시, 그림)은 도구가 나타낼 수 "
           "없으므로 action none 과 그 이유를 적는다." if kind == "layout" else
           "이 그림은 새 도형을 도구 자료로 나타낼 수 없다. 모두 action none 으로 두고, 사람이 무엇을 바꾸려 한 것인지와 도구의 어느 창에서 "
           "고치면 되는지(데이터 수집 구성 창, 설비 정보 창 등)를 reason 에 적는다.")
    return (f"스마트공장 사업계획서의 '{fig['label']}' 그림을 사람이 PowerPoint 에서 고쳤다. 도구가 내보내지 않은, 사람이 새로 그린 도형 목록이다"
            f"(범위는 그림 좌표 [x0, y0, x1, y1]).{nl}{rows}{nl}"
            + ("작업 폴더의 slide.png 가 그 슬라이드 그림이다. 먼저 읽어 도형이 무엇을 뜻하는지 본다." + nl if has_image else "")
            + f"{can}{nl}도형마다 하나씩, shape 에 위 번호를 적어 proposals 로 답한다. 한국어 업무 문어체로 짧게 쓴다.")


def claude_proposals(pptx, fig: dict, model: str | None = None, popen=None, progress=None) -> list[dict]:
    """새 도형(fig["new_shapes"])의 뜻을 Claude Code CLI 로 읽어 제안 목록을 돌려준다.
    [{"shape", "action", "text", "reason", "op"(반영할 수 있으면)}]. 슬라이드 그림과 도형 목록만 보낸다."""
    import json
    import shutil
    import tempfile
    from plan_review import ReviewError, _cli_error, cli_env, find_cli, model_name, run_cli
    if not fig.get("new_shapes"):
        return []
    say = progress or (lambda text: None)
    model = model or model_name()
    cmd = [find_cli(), "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--tools", "Read",
           "--allowedTools", "Read", "--no-session-persistence", "--json-schema", json.dumps(CLAUDE_SCHEMA)]
    with tempfile.TemporaryDirectory(prefix="bpa_ppt_") as tmp:
        say("슬라이드를 그림으로 만드는 중")
        has_image = bool(fig.get("slide")) and slide_png(pptx, fig["slide"], Path(tmp) / "slide.png")
        say("Claude Code를 시작하는 중")
        try:
            out, err = run_cli(cmd, _claude_prompt(fig, has_image), tmp, cli_env(), lambda ev: None, popen)
        except ReviewError as e:
            raise ImportError_(str(e)) from None
    if not isinstance(out, dict):
        raise ImportError_(f"Claude Code 실행이 실패했습니다({model}). {_cli_error(err)} {err}".strip())
    if out.get("is_error") or out.get("subtype") != "success":
        msg = str(out.get("result") or out.get("subtype") or "")[:300]
        raise ImportError_(f"Claude Code가 답하지 못했습니다({model}). {_cli_error(msg)} {msg}".strip())
    result = out.get("structured_output")
    if result is None:
        try:
            result = json.loads(out.get("result") or "")
        except ValueError:
            raise ImportError_("Claude Code의 답을 읽지 못했습니다(JSON 형식 아님).") from None
    return clean_proposals(fig, (result or {}).get("proposals") or [])


def clean_proposals(fig: dict, raw: list) -> list[dict]:
    """받은 제안을 확인한다: 없는 도형 번호는 버리고, 글자 요소 더하기는 설치 위치도에서만 반영할 수 있게 op 를 붙인다."""
    kind = fig["key"].split(":", 1)[0]
    out = []
    for p in raw:
        if not isinstance(p, dict) or not isinstance(p.get("shape"), int) or not 0 <= p["shape"] < len(fig["new_shapes"]):
            continue
        sh = fig["new_shapes"][p["shape"]]
        action = p.get("action") if p.get("action") in ("add_text", "none") else "none"
        text = " ".join(str(p.get("text") or sh["text"] or "").split())[:200]
        item = {"shape": p["shape"], "action": action, "text": text, "reason": str(p.get("reason") or "")[:300],
                "id": f"{fig['key']}|new{p['shape']}"}
        if action == "add_text" and kind == "layout" and text:
            x0, y0, x1, y1 = sh["box"]
            item["op"] = {"t": "add_text", "x": x0, "y": y0, "size": max(10, min(60, round((y1 - y0) / 1.6))), "text": text}
        else:
            item["action"] = "none"
        out.append(item)
    return out
