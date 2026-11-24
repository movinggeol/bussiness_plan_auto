"""2.8 표준연계 그림: OPC-UA 표준연계 그룹(collection.json 의 standard 가 "OPC-UA")마다 설비에서 상위 시스템까지의 사슬.

양식: 기획팀 라이브러리 "표준연계(완)/표준연계.pptx"(Figma "표준연계_모음" 섹션의 원본, 2026-11-24).
위에서 아래로 상위 시스템(둥근 상자) <- HUB <- OPC-UA 게이트웨이(집계 장치 사진) <- 대상 설비와 집계 장치 사진·이름.
화살표는 양식의 초록 실선이고 데이터가 올라가는 쪽(위)을 가리킨다. 그룹이 여럿이면 열을 나란히 두고 HUB 아래에서 합친다.
문서에는 양식 초안에서만 넣는다(diagrams.apply_standard, 데이터 집계 포인트와 같은 기준). 설계는 docs/collection.md 6.1.

- 상위 시스템: collection.json 의 upper 중 이름에 "MES"가 든 것, 없으면 첫째. 사진·로고가 있으면 HW 구성도와 같은 모양으로 넣는다.
- HUB: 도구에 든 아이콘(assets/hub.png, 양식에서 잘라 빨간 표시등만 노랑으로 바꿨다). 파일이 없으면 글자 상자로 그린다.
- 이름: 대상 설비와 집계 장치는 기준정보 표기를 쓴다. "OPC-UA 게이트웨이"는 양식의 역할 이름이다.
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
    """2.8 표준연계 그림. 표준연계 그룹이 없으면 None."""
    geo = layout_standard(prj, col)
    return None if geo is None else draw_standard(prj, col, geo, color)
