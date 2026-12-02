"""2.8 표준연계 그림: OPC-UA 표준연계 그룹(collection.json 의 standard 가 "OPC-UA")마다 설비에서 상위 시스템까지의 사슬.

양식: 기획팀 라이브러리 "표준연계(완)/표준연계.pptx"(Figma "표준연계_모음" 섹션의 원본, 2026-11-24).
위에서 아래로 상위 시스템(둥근 상자) <- HUB <- OPC-UA 게이트웨이(집계 장치 사진) <- 대상 설비와 집계 장치 사진·이름.
화살표는 양식의 초록 실선이고 데이터가 올라가는 쪽(위)을 가리킨다. 그룹이 여럿이면 열을 나란히 두고 HUB 아래에서 합친다.
문서에는 양식 초안에서만 넣는다(diagrams.apply_standard, 데이터 집계 포인트와 같은 기준). 설계는 docs/collection.md 6.1.

- 상위 시스템: collection.json 의 upper 중 이름에 "MES"가 든 것, 없으면 첫째. 사진·로고가 있으면 HW 구성도와 같은 모양으로 넣는다.
- HUB: 도구에 든 아이콘(assets/hub.png, 양식에서 잘라 빨간 표시등만 노랑으로 바꿨다). 파일이 없으면 글자 상자로 그린다.
- 이름: 대상 설비와 집계 장치는 기준정보 표기를 쓴다. "OPC-UA 게이트웨이"는 양식의 역할 이름이다.

사용자가 고친 표준연계(collection.json 의 std, 2026-11-30 사용자 요청: 완전 자동이 아니라 고칠 수 있게)가 있으면 그것으로 그린다
(layout_std). 위에서 아래로 시스템(chain: 명칭과 표시 pic 사진·pill 둥근 띠 글자·pill_pic 띠에 글자와 사진)을 한 줄로 쌓고, 맨 아래에
고른 설비(targets)의 사진을 나란히 두고 저마다 이름을 단다(Figma 담꽃 V3.1 2.6). 화살표는 같은 초록 실선이다. 기본값은 default_std.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from collection import display_name
from equipment import Project
from hw_diagram import INK, _pic, paint, upper_boxes

HUB_ICON = Path(__file__).resolve().parent / "assets" / "hub.png"
ARROW = "#3B7D23"              # 양식의 초록 화살표
BOX_LINE = "#7F7F7F"
PAD, GAP = 60, 110             # 바깥 여백, 단 사이(화살표 길이)
COL_W = 760                    # 그룹 한 열의 최소 너비
HUB_S = 200                    # HUB 아이콘 한 변
GW_W, GW_H = 150, 200          # OPC-UA 게이트웨이 사진 상자
PIC_W, PIC_H = 250, 260        # 대상 설비·집계 장치 사진 칸
LABEL_GAP = 30                 # 아이콘과 오른쪽 이름 사이
HUB_LABEL, GATEWAY_LABEL = "HUB", ["OPC-UA", "게이트웨이"]


def standard_groups(col: dict) -> list[dict]:
    """표준연계 대상 그룹(standard 가 "OPC-UA")."""
    return [g for g in col.get("groups", []) if g.get("standard") == "OPC-UA"]


def has_standard(col: dict) -> bool:
    """2.8 표준연계 그림을 넣는가: 사용자가 고친 표준연계(std)에 시스템이나 설비가 있거나, 없으면 OPC-UA 표준연계 그룹이 있다."""
    std = col.get("std")
    if std is not None:
        return bool(std.get("chain") or std.get("targets"))
    return bool(standard_groups(col))


def standard_upper(col: dict) -> str | None:
    """사슬 맨 위에 둘 상위 시스템: 이름에 MES 가 든 것, 없으면 첫째."""
    upper = col.get("upper") or []
    return next((u for u in upper if "MES" in u.upper()), upper[0] if upper else None)


def caption(prj: Project, g: dict) -> str:
    """사진 아래 이름: "대상 설비, 대상 설비 및 집계 장치"(양식의 "스마트 병 자동 공급기 및 정보 수집 장치")."""
    targets = ", ".join(display_name(prj, t) for t in g["targets"])
    collector = display_name(prj, g["collector"])
    return f"{targets} 및 {collector}" if targets else collector


def layout_standard(prj: Project, col: dict) -> dict | None:
    """그림 좌표. 표준연계 그룹이 없으면 None.
    {"w", "h", "upper": 상자|None, "hub": 상자, "columns": [{"id", "cx", "gateway": 상자, "pics": [{"ref", 상자}], "caption", "caption_y"}],
     "lines": [{"pts", "color", "dash", "arrow"}]}"""
    from diagrams import FONT_B, _font

    groups = standard_groups(col)
    if not groups:
        return None
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f_cap = _font(FONT_B, 36)
    widths = []
    for g in groups:
        n = len(g["targets"]) + 1
        widths.append(max(COL_W, probe.textlength(caption(prj, g), font=f_cap) + 60, n * PIC_W + (n - 1) * 20 + 60))
    w = int(sum(widths) + 2 * PAD)
    cx = w / 2
    y = PAD
    name = standard_upper(col)
    upper = None
    if name is not None:
        upper = upper_boxes(prj, {**col, "upper": [name]}, cx, y)[0]
        upper["id"] = "upper"
        y += upper["h"] + GAP
    hub = {"x": cx - HUB_S / 2, "y": y, "w": HUB_S, "h": HUB_S}
    y += HUB_S + GAP
    join_y = y - GAP / 2                                   # 그룹이 여럿일 때 가로로 합치는 높이
    lines = []
    arrow = lambda pts: {"pts": pts, "color": ARROW, "dash": False, "arrow": "end"}   # noqa: E731
    if upper is not None:
        lines.append(arrow([(cx, hub["y"]), (cx, upper["y"] + upper["h"])]))
    columns = []
    x = PAD
    for g, cw in zip(groups, widths):
        gx = x + cw / 2
        gateway = {"x": gx - GW_W / 2, "y": y, "w": GW_W, "h": GW_H}
        py = y + GW_H + GAP
        refs = list(g["targets"]) + [g["collector"]]
        px = gx - (len(refs) * PIC_W + (len(refs) - 1) * 20) / 2
        pics = [{"ref": r, "x": px + i * (PIC_W + 20), "y": py, "w": PIC_W, "h": PIC_H} for i, r in enumerate(refs)]
        columns.append({"id": g["id"], "cx": gx, "gateway": gateway, "pics": pics, "caption": caption(prj, g),
                        "caption_y": py + PIC_H + 14, "collector": g["collector"]})
        lines.append(arrow([(gx, py), (gx, y + GW_H)]))                       # 설비 -> 게이트웨이
        if len(groups) == 1:
            lines.append(arrow([(gx, y), (gx, hub["y"] + HUB_S)]))            # 게이트웨이 -> HUB
        else:
            lines.append({"pts": [(gx, y), (gx, join_y), (cx, join_y)], "color": ARROW, "dash": False})
        x += cw
    if len(groups) > 1:
        lines.append(arrow([(cx, join_y), (cx, hub["y"] + HUB_S)]))
    h = int(y + GW_H + GAP + PIC_H + 14 + 60 + PAD)
    return {"w": w, "h": h, "upper": upper, "hub": hub, "columns": columns, "lines": lines}


# ---------- 사용자가 고친 표준연계(std) ----------
STD_PIC = 200                  # 사진 표시 시스템의 사진 칸 높이(HUB 아이콘 한 변)
STD_LABEL_W = 300              # 사진 옆 명칭 한 줄의 최대 너비


def default_std(prj: Project, col: dict) -> dict:
    """화면의 처음 값: 자동 그림과 같은 구성(상위 시스템 MES 또는 첫째, HUB, OPC-UA 게이트웨이, 표준연계 그룹의 대상 설비).
    표준연계 그룹이 없으면 모든 그룹의 대상 설비."""
    chain = []
    name = standard_upper(col)
    if name:
        chain.append({"name": name, "style": "pill_pic" if _pic(prj, col, name) is not None else "pill"})
    chain += [{"name": HUB_LABEL, "style": "pic"}, {"name": " ".join(GATEWAY_LABEL), "style": "pic"}]
    groups = standard_groups(col) or [g for g in col.get("groups", []) if not g.get("manual")]
    targets = list(dict.fromkeys(t for g in groups for t in g.get("targets", [])))
    return {"chain": chain, "targets": targets}


def target_choices(prj: Project, col: dict) -> list[dict]:
    """자동 구성 때 고를 설비 목록(2026-12-02 사용자 결정: 자동 구성이 모든 대상 설비를 넣어 일부만 쓰려면 하나씩 빼야 했다. 체크 목록으로 고른다).
    수집 그룹(사람 입력 그룹 제외)의 대상 설비를 그룹 순서대로 한 번씩. on 은 처음에 고른 것(자동 구성의 설비, default_std).
    [{"ref", "name", "groups": ["그룹 1", ...], "on"}]"""
    auto = [g for g in col.get("groups", []) if not g.get("manual")]
    on = set(default_std(prj, col)["targets"])
    out: dict = {}
    for i, g in enumerate(col.get("groups", []), 1):
        if g not in auto:
            continue
        for t in g.get("targets", []):
            it = out.setdefault(t, {"ref": t, "name": display_name(prj, t), "groups": [], "on": t in on})
            it["groups"].append(f"그룹 {i}")
    for t in (col.get("std") or {}).get("targets") or []:   # 표준연계 창에서 직접 더한 설비(그룹에 없는 것)도 고를 수 있게
        out.setdefault(t, {"ref": t, "name": display_name(prj, t), "groups": [], "on": False})
    return list(out.values())


def chain_pic(prj: Project, col: dict, name: str):
    """시스템의 사진: 기준정보 설비면 그 그림, 올린 그림(pictures), HUB 는 도구의 아이콘, 게이트웨이는 표준연계 그룹(없으면 첫 그룹)의 집계 장치."""
    pic = _pic(prj, col, name)
    if pic is not None:
        return pic
    key = name.replace(" ", "").upper()
    if key == "HUB" and HUB_ICON.exists():
        return HUB_ICON
    if "게이트웨이" in key or "GATEWAY" in key:
        groups = standard_groups(col) or [g for g in col.get("groups", []) if g.get("collector")]
        return _pic(prj, col, groups[0]["collector"]) if groups else None
    return None


def _wrap(probe, text: str, font, width: float) -> list[str]:
    """글자를 낱말 단위로 width 안에 줄 바꿈한다(한 낱말이 넓으면 그대로 한 줄)."""
    lines: list[str] = []
    for word in text.split():
        if lines and probe.textlength(lines[-1] + " " + word, font=font) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines or [text]


def layout_std(prj: Project, col: dict, std: dict) -> dict | None:
    """std 의 그림 좌표. 시스템과 설비가 모두 없으면 None.
    {"w", "h", "boxes": 둥근 띠(hw_diagram.paint 의 upper 상자), "pics": [사진 표시 시스템 {"x","y","w","h","pic","lines"}],
     "targets": [{"ref","x","y","w","h","pic","lines"}], "lines": 화살표}"""
    from diagrams import FONT_B, _font
    from hw_diagram import UPPER_PIC_W

    chain, refs = std.get("chain") or [], std.get("targets") or []
    if not chain and not refs:
        return None
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f_box, f_label, f_cap = _font(FONT_B, 40), _font(FONT_B, 40), _font(FONT_B, 32)
    items, half = [], 0.0                       # half: 가운데 축에서 가장 먼 쪽까지
    for i, c in enumerate(chain):
        pic = chain_pic(prj, col, c["name"])
        style = c["style"] if pic is not None or c["style"] == "pill" else "pill"     # 사진이 없으면 글자 띠로
        if style == "pic":
            try:
                with Image.open(pic) as im:
                    ratio = im.width / max(1, im.height)
            except OSError:
                ratio = 1.0
            ph = STD_PIC
            pw = min(max(ph * ratio, 120), 360)
            lines = _wrap(probe, c["name"], f_label, STD_LABEL_W)
            lw = max(probe.textlength(t, font=f_label) for t in lines)
            items.append({"kind": "pic", "id": f"std:{i}", "w": pw, "h": ph, "pic": pic, "lines": lines, "name": c["name"]})
            half = max(half, pw / 2 + LABEL_GAP + lw)
        else:
            withpic = style == "pill_pic"
            tw = probe.textlength(c["name"], font=f_box)
            w = max(tw + UPPER_PIC_W + 120, 400) if withpic else max(tw + 140, 320)
            b = {"kind": "upper", "id": f"std:{i}", "w": w, "h": 110 if withpic else 90, "name": c["name"]}
            if withpic:
                b["pic"] = pic
            items.append(b)
            half = max(half, w / 2)
    n = len(refs)
    row_w = n * PIC_W + max(0, n - 1) * 30
    half = max(half, row_w / 2, 200)
    w = int(2 * (half + PAD))
    cx = w / 2
    y = PAD
    boxes, pics, lines = [], [], []
    arrow = lambda pts: {"pts": pts, "color": ARROW, "dash": False, "arrow": "end"}   # noqa: E731
    prev = None
    for it in items:
        it["x"], it["y"] = cx - it["w"] / 2, y
        if prev is not None:
            lines.append(arrow([(cx, y), (cx, prev["y"] + prev["h"])]))
        (pics if it["kind"] == "pic" else boxes).append(it)
        prev = it
        y += it["h"] + GAP
    targets = []
    if n:
        if prev is None:
            y = PAD
        x = cx - row_w / 2
        cap_h = 0
        for k, ref in enumerate(refs):
            cap = _wrap(probe, display_name(prj, ref), f_cap, PIC_W)
            cap_h = max(cap_h, len(cap))
            targets.append({"ref": ref, "x": x + k * (PIC_W + 30), "y": y, "w": PIC_W, "h": PIC_H,
                            "pic": _pic(prj, col, ref), "lines": cap, "name": display_name(prj, ref)})
        if prev is not None:
            lines.append(arrow([(cx, y), (cx, prev["y"] + prev["h"])]))
        h = int(y + PIC_H + 14 + cap_h * 44 + PAD)
    else:
        h = int(prev["y"] + prev["h"] + PAD)
    return {"w": w, "h": h, "boxes": boxes, "pics": pics, "targets": targets, "lines": lines}


def draw_std(prj: Project, col: dict, geo: dict, color: str | None = None) -> Image.Image:
    """layout_std 의 좌표로 그린다(흰 바탕 RGB)."""
    from diagrams import FONT_B, _font, _paste_fit

    im = Image.new("RGBA", (geo["w"], geo["h"]), (255, 255, 255, 255))
    paint(im, prj, col, {"boxes": geo["boxes"], "lines": geo["lines"], "labels": []}, color)
    d = ImageDraw.Draw(im)
    f_label, f_cap, f_small = _font(FONT_B, 40), _font(FONT_B, 32), _font(FONT_B, 26)
    for p in geo["pics"]:
        box = [p["x"], p["y"], p["x"] + p["w"], p["y"] + p["h"]]
        if not _paste_fit(im, p["pic"], box):
            _name_box(d, box, p["name"], f_small)
        for i, t in enumerate(p["lines"]):
            d.text((box[2] + LABEL_GAP, p["y"] + p["h"] / 2 + (i - (len(p["lines"]) - 1) / 2) * 52), t, font=f_label, fill=INK, anchor="lm")
    for t in geo["targets"]:
        box = [t["x"], t["y"], t["x"] + t["w"], t["y"] + t["h"]]
        d.rectangle(box, fill="#FFFFFF", outline=BOX_LINE, width=2)          # 담꽃 V3.1 2.6: 설비 사진마다 옅은 테두리
        if not _paste_fit(im, t["pic"], [box[0] + 8, box[1] + 8, box[2] - 8, box[3] - 8]):
            _name_box(d, box, t["name"], f_small)
        for i, s in enumerate(t["lines"]):
            d.text((t["x"] + t["w"] / 2, t["y"] + t["h"] + 14 + i * 44), s, font=f_cap, fill=INK, anchor="mt")
    return im.convert("RGB")


def _name_box(d, box, text: str, font) -> None:
    """사진이 없는 설비: 이름을 적은 상자."""
    from diagrams import _center_text
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0 + 10, y0 + 60, x1 - 10, y1 - 60], radius=16, fill="#FFFFFF", outline=BOX_LINE, width=3)
    _center_text(d, [x0 + 10, y0 + 60, x1 - 10, y1 - 60], text if d.textlength(text, font=font) < x1 - x0 - 30 else text[:6] + "…", font, INK)


def draw_standard(prj: Project, col: dict, geo: dict, color: str | None = None) -> Image.Image:
    """layout_standard 의 좌표로 그린다(흰 바탕 RGB)."""
    from diagrams import FONT_B, _center_text, _font, _paste_fit

    im = Image.new("RGBA", (geo["w"], geo["h"]), (255, 255, 255, 255))
    paint(im, prj, col, {"boxes": [geo["upper"]] if geo["upper"] else [], "lines": geo["lines"], "labels": []}, color)
    d = ImageDraw.Draw(im)
    f_label, f_cap, f_small = _font(FONT_B, 40), _font(FONT_B, 36), _font(FONT_B, 26)
    hub = geo["hub"]
    hub_box = [hub["x"], hub["y"], hub["x"] + hub["w"], hub["y"] + hub["h"]]
    if not _paste_fit(im, HUB_ICON if HUB_ICON.exists() else None, hub_box):
        d.rectangle(hub_box, fill="#FFFFFF", outline=BOX_LINE, width=3)
    d.text((hub["x"] + hub["w"] + LABEL_GAP, hub["y"] + hub["h"] / 2), HUB_LABEL, font=f_label, fill=INK, anchor="lm")
    for c in geo["columns"]:
        g = c["gateway"]
        box = [g["x"], g["y"], g["x"] + g["w"], g["y"] + g["h"]]
        d.rectangle(box, fill="#FFFFFF", outline=BOX_LINE, width=2)
        _paste_fit(im, _pic(prj, col, c["collector"]), [box[0] + 8, box[1] + 8, box[2] - 8, box[3] - 8])
        for i, line in enumerate(GATEWAY_LABEL):
            d.text((g["x"] + g["w"] + LABEL_GAP, g["y"] + g["h"] / 2 + (i - (len(GATEWAY_LABEL) - 1) / 2) * 52), line,
                   font=f_label, fill=INK, anchor="lm")
        for p in c["pics"]:
            pbox = [p["x"], p["y"], p["x"] + p["w"], p["y"] + p["h"]]
            if not _paste_fit(im, _pic(prj, col, p["ref"]), pbox):
                _name_box(d, pbox, display_name(prj, p["ref"]), f_small)
        _center_text(d, [c["cx"] - 10, c["caption_y"], c["cx"] + 10, c["caption_y"] + 50], c["caption"], f_cap, INK)
    return im.convert("RGB")


def render(prj: Project, col: dict, color: str | None = None) -> Image.Image | None:
    """2.8 표준연계 그림. 사용자가 고친 표준연계(std)가 있으면 그것으로, 없으면 표준연계 그룹으로(없으면 None)."""
    if col.get("std") is not None:
        geo = layout_std(prj, col, col["std"])
        return None if geo is None else draw_std(prj, col, geo, color)
    geo = layout_standard(prj, col)
    return None if geo is None else draw_standard(prj, col, geo, color)
