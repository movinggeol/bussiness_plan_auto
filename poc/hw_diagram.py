"""2.1 HW 구성도(라인 묶음 양식): 자동 배치와 상자별 위치 조정.

기준 양식(사용자 첨부 예시, 2026-11-18): 위에 상위 시스템 사슬(MES → VPN 라우터 → Edge PC), 그 아래 집계 버스(OPC-UA 등),
라인 묶음 머리 띠("두부라인_제조실" 등), 수집 그룹마다 한 열(데이터 수집장치 → PLC → 대상 설비)을 둥근 틀로 감싸고,
열 아래에 입력 장치(POP, 바코드 프린터·스캐너)를 TCP-IP 선으로 잇는다. 오른쪽 열은 사무실 기기(관제 모니터, PC, Mobile).

- 자동 배치(layout_hw): 수집 구성(collection.json)으로 상자 위치를 계산한다. 상자마다 고정 식별자가 있다.
- 위치 조정(hw_layout.json): 사용자가 화면에서 옮긴 상자만 {식별자: {"dx", "dy"}} (자동 배치에서 옮긴 거리)로 남긴다.
  열 틀(frame:<그룹>)을 옮기면 그 열의 상자(집계 장치, PLC, 대상, 입력 장치)가 함께 옮겨진다. 선은 상자 위치에서 다시 잇는다.
  구조가 바뀌어 없어진 식별자의 기록은 쓰지 않는다(unused_offsets 로 알린다).
- 그리기(draw_hw): 화면 미리 보기와 문서에 넣는 그림이 같은 함수로 그린다. 좌표 단위는 너비 2400 의 그림 픽셀이다.
색: 신규·기존 장비 색(빨간색 금지, 예시의 빨간 점선 대신 신규 장비 색). 설계는 docs/hw_diagram_legend_plan.md 5장.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from collection import display_name, kind_of, resolve
from equipment import Project, project_colors

W = 2400                      # 좌표 단위의 그림 너비
HW_LAYOUT_FILE = "hw_layout.json"
INK, SUB, FRAME = "#1F1F1F", "#595959", "#404040"
NET = "#1F4E79"               # 사무실·입력 장치 선(TCP-IP, 짙은 남색)


def load_offsets(pdir) -> dict:
    p = Path(pdir) / HW_LAYOUT_FILE if pdir else None
    if p is None or not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return {k: v for k, v in (data.get("boxes") or {}).items()
            if isinstance(v, dict) and all(isinstance(v.get(a), (int, float)) for a in ("dx", "dy"))}


def save_offsets(pdir, offsets: dict) -> None:
    from equipment import atomic_write
    clean = {k: {"dx": round(v["dx"]), "dy": round(v["dy"])} for k, v in offsets.items() if round(v["dx"]) or round(v["dy"])}
    atomic_write(Path(pdir) / HW_LAYOUT_FILE, json.dumps({"boxes": clean}, ensure_ascii=False, indent=2))


def _any(prj: Project, ref: str):
    """상위 시스템·입력 장치는 N/W 항목(VPN 라우터 등)도 마스터에서 찾는다."""
    from hwpx_doc import norm
    e = resolve(prj, ref)
    if e is not None:
        return e
    return next((x for x in prj.equipment if x.id == ref or norm(x.name) == norm(ref)), None)


def _pic(prj: Project, col: dict, ref: str):
    from diagrams import picture_of
    e = _any(prj, ref)
    if e is not None:
        return prj.image_path(e)
    return picture_of(prj, col, ref)


def _kind(prj: Project, ref: str) -> str:
    e = _any(prj, ref)
    return "new" if e is not None and e.new_total else ("existing" if e is not None else kind_of(prj, ref))


def _tint(hex_color: str, k: float = 0.78) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(int(v + (255 - v) * k) for v in (r, g, b))


def _orth(a, b) -> list:
    """a 에서 b 까지 세로-가로-세로로 꺾는 점들(같은 세로줄이면 곧은 선)."""
    (x0, y0), (x1, y1) = a, b
    if abs(x0 - x1) < 0.5:
        return [a, b]
    m = (y0 + y1) / 2
    return [a, (x0, m), (x1, m), b]


def layout_hw(prj: Project, col: dict, stretch: float = 1.0, offsets: dict | None = None) -> dict:
    """상자와 선의 좌표(너비 W 단위). {"w", "h", "boxes": [상자], "lines": [선], "labels": [글자], "unused": [쓰지 않은 위치 기록]}

    상자: {"id", "kind", "x", "y", "w", "h", "move": 옮길 수 있는지, …그릴 값}. 선: {"pts", "color", "dash": bool, "dot": 끝점 원}.
    """
    from diagrams import _font, _wrap, FONT_B, FONT_R

    s = stretch
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f_box, f_name, f_data = _font(FONT_B, 40), _font(FONT_B, 28), _font(FONT_R, 24)
    M = 50
    groups = col.get("groups") or []
    auto = [g for g in groups if not g.get("manual")]
    manual = [g for g in groups if g.get("manual")]
    office = col.get("office") or []
    ow = 260 if office else 0
    fx0, fx1 = M, W - M - (ow + 130 if office else 0)
    boxes: list[dict] = []

    def add(**b) -> dict:
        b.setdefault("move", True)
        boxes.append(b)
        return b

    # 열 순서: 라인 묶음의 그룹 순서, 그다음 라인에 들지 않은 그룹
    ids = [g["id"] for g in auto]
    order, spans = [], []
    for ln in col.get("lines") or []:
        members = [gid for gid in ln.get("groups", []) if gid in ids and gid not in order]
        if members:
            spans.append((ln["name"], len(order), len(order) + len(members) - 1))
            order += members
    order += [gid for gid in ids if gid not in order]
    by_id = {g["id"]: g for g in auto}
    n = max(1, len(order))
    gap = 24
    cw = min(640, (fx1 - fx0 - (n - 1) * gap) / n)              # 열이 적으면 너무 넓어지지 않게 하고 가운데로 모은다
    fx0 = fx0 + (fx1 - fx0 - (n * cw + (n - 1) * gap)) / 2

    # 색 설명(오른쪽 위)
    add(id="legend", kind="legend", x=W - M - 470, y=M - 10, w=470, h=64)
    # 상위 시스템 사슬
    cx = (fx0 + fx1) / 2
    y = M + 40
    uppers = []
    for i, u in enumerate(col.get("upper") or []):
        pic = _pic(prj, col, u)
        name = display_name(prj, u) if _any(prj, u) is None else _any(prj, u).name
        if pic is not None:
            w, h = 240, 150
            b = add(id=f"upper:{i}", kind="device", x=cx - w / 2, y=y, w=w, h=h, name=name, pic=pic,
                    color=None)
        else:
            w = max(probe.textlength(name, font=f_box) + 140, 320)
            b = add(id=f"upper:{i}", kind="upper", x=cx - w / 2, y=y, w=w, h=90, name=name)
        uppers.append(b)
        y += b["h"] + 50 * s
    top = (uppers[-1]["y"] + uppers[-1]["h"]) if uppers else M
    bus_y = top + 70 * s
    frame_top = bus_y + 40
    if spans:
        line_y = bus_y + 36
        for name, a, b_ in spans:
            x0 = fx0 + a * (cw + gap)
            add(id=f"line:{name}", kind="line", x=x0, y=line_y, w=(b_ - a + 1) * cw + (b_ - a) * gap, h=52, name=name)
        frame_top = line_y + 52 + 16

    # 열: 집계 장치 → PLC → 대상 설비
    inner = cw - 28
    lh = 30
    col_h = 0.0
    data_lines = {}
    for gid in order:
        g = by_id[gid]
        lines = []
        for d in g["data"]:
            lines += _wrap(probe, d, f_data, inner * 0.58 - 16)
        data_lines[gid] = lines
        col_h = max(col_h, len(lines) * lh + 70, 210)
    any_plc = any(by_id[gid]["plc"] for gid in order)
    y_coll = frame_top + 20
    y_plc = y_coll + col_h + 70 * s
    plc_h = 110
    y_tgt = (y_plc + plc_h + 70 * s) if any_plc else (y_coll + col_h + 70 * s)
    tgt_h = 230 * max(1.0, s)
    frame_bottom = (y_tgt + tgt_h + 24) if order else frame_top + 60
    inputs_y = frame_bottom + 100 * s
    in_bottom = inputs_y
    for k, gid in enumerate(order):
        g = by_id[gid]
        x0 = fx0 + k * (cw + gap)
        kc = g["kind"]
        add(id=f"frame:{gid}", kind="frame", x=x0, y=frame_top, w=cw, h=frame_bottom - frame_top, group=gid)
        add(id=f"group:{gid}/collector", kind="collector", x=x0 + 14, y=y_coll, w=inner, h=col_h, group=gid,
            ref=g["collector"], color=kc, lines=data_lines[gid])
        if g["plc"]:
            pw = min(inner * 0.8, 300)
            add(id=f"group:{gid}/plc", kind="plc", x=x0 + cw / 2 - pw / 2, y=y_plc, w=pw, h=plc_h, group=gid)
        tg = g["targets"]
        if tg:
            tw = (inner - (len(tg) - 1) * 12) / len(tg)
            for j, t in enumerate(tg):
                add(id=f"group:{gid}/target:{j}", kind="target", x=x0 + 14 + j * (tw + 12), y=y_tgt, w=tw, h=tgt_h,
                    group=gid, ref=t, color=_kind(prj, t))
        ins = g.get("inputs") or []
        if ins:
            first = ins[0]
            lines = []
            wide = inner * (0.56 if len(ins) > 1 else 1.0)
            for d in first.get("data") or []:
                lines += _wrap(probe, d, f_data, wide - 20)
            h0 = 150 + 40 + len(lines) * lh + 20
            add(id=f"group:{gid}/input:0", kind="input", x=x0 + 14, y=inputs_y, w=wide, h=h0, group=gid,
                ref=first["ref"], color=_kind(prj, first["ref"]), lines=lines)
            yy = inputs_y
            for j, it in enumerate(ins[1:], start=1):
                w2 = inner - wide - 12
                add(id=f"group:{gid}/input:{j}", kind="input", x=x0 + 14 + wide + 12, y=yy, w=w2, h=170, group=gid,
                    ref=it["ref"], color=_kind(prj, it["ref"]), lines=[])
                yy += 182
            in_bottom = max(in_bottom, inputs_y + h0, yy)
    # 사람 입력 그룹(열에 속하지 않는 입력 장치): 맨 아래 줄
    my = in_bottom + 60 * s if manual else in_bottom
    mx = fx0
    for g in manual:
        lines = []
        for d in g["data"]:
            lines += _wrap(probe, d, f_data, 360)
        h = 150 + 40 + len(lines) * lh + 20
        add(id=f"manual:{g["id"]}", kind="input", x=mx, y=my, w=380, h=h, group=g["id"], ref=g["collector"],
            color=g["kind"], lines=lines, title=", ".join(display_name(prj, t) for t in g["targets"]))
        mx += 400
        in_bottom = max(in_bottom, my + h)
    # 사무실 기기(오른쪽 열)
    link_box = next((b for b in uppers if b["kind"] == "device"), uppers[1] if len(uppers) > 1 else (uppers[0] if uppers else None))
    oy = (link_box["y"] + link_box["h"] / 2 + 90) if link_box else M
    for i, ref in enumerate(office):
        pic = _pic(prj, col, ref)
        h = 170 if pic is not None else 70
        e = _any(prj, ref)
        add(id=f"office:{i}", kind="office", x=W - M - ow, y=oy, w=ow, h=h, ref=ref, pic=pic,
            name=(e.name if e else ref), color=(_kind(prj, ref) if e else None))
        oy += h + 34

    # 위치 조정: 열 틀을 옮기면 그 열의 상자가 함께 옮겨진다
    offsets = offsets or {}
    known = {b["id"] for b in boxes}
    for b in boxes:
        dx = dy = 0.0
        own = offsets.get(b["id"])
        if own:
            dx, dy = own["dx"], own["dy"]
        if b["kind"] in ("collector", "plc", "target", "input") and b["id"].startswith("group:"):
            fr = offsets.get(f"frame:{b['group']}")
            if fr:
                dx, dy = dx + fr["dx"], dy + fr["dy"]
        b["x"] += dx
        b["y"] += dy
    unused = [k for k in offsets if k not in known]

    # 선
    new_hex, old_hex = project_colors(prj)
    kc = lambda k: new_hex if k == "new" else old_hex          # noqa: E731
    lines_out: list[dict] = []
    labels: list[dict] = []
    get = {b["id"]: b for b in boxes}

    def bc(b, side):            # 상자 위·아래 가운데
        return (b["x"] + b["w"] / 2, b["y"] if side == "top" else b["y"] + b["h"])

    for a, b in zip(uppers, uppers[1:]):
        lines_out.append({"pts": _orth(bc(a, "bottom"), bc(b, "top")), "color": SUB, "dash": False})
    heads = [get[f"group:{gid}/collector"] for gid in order]
    if heads:
        trunk = new_hex if any(by_id[gid]["kind"] == "new" for gid in order) else old_hex
        xs = [h["x"] + h["w"] / 2 for h in heads]
        ex = None
        if uppers:
            ex, ey = bc(uppers[-1], "bottom")
            lines_out.append({"pts": [(ex, ey), (ex, bus_y)], "color": trunk, "dash": True})
            xs.append(ex)
        lines_out.append({"pts": [(min(xs), bus_y), (max(xs), bus_y)], "color": trunk, "dash": True})
        if col.get("upper_link") and ex is not None:
            labels.append({"x": ex, "y": bus_y, "text": col["upper_link"], "color": NET, "boxed": True})
        for gid, h in zip(order, heads):
            g = by_id[gid]
            hx, hy = bc(h, "top")
            lines_out.append({"pts": _orth((hx, bus_y), (hx, hy)), "color": kc(g["kind"]), "dash": True,
                              "dot": (hx, bus_y)})
            if g["link"] == "무선":
                labels.append({"x": hx + 14, "y": bus_y + 22, "text": "무선", "color": kc(g["kind"])})
            prev = h
            plc = get.get(f"group:{gid}/plc")
            if plc is not None:
                a, b = bc(prev, "bottom"), bc(plc, "top")
                lines_out.append({"pts": _orth(a, b), "color": SUB, "dash": False})
                if g.get("port"):
                    labels.append({"x": a[0] + 14, "y": (a[1] + b[1]) / 2 - 14, "text": g["port"], "color": SUB})
                prev = plc
            tgs = [get[k] for k in get if k.startswith(f"group:{gid}/target:")]
            for j, t in enumerate(tgs):
                a, b = bc(prev, "bottom"), bc(t, "top")
                lines_out.append({"pts": _orth(a, b), "color": SUB, "dash": False})
                if j == 0 and plc is not None and g.get("port_down"):
                    labels.append({"x": a[0] + 14, "y": (a[1] + b[1]) / 2 - 14, "text": g["port_down"], "color": SUB})
    # 입력 장치·사무실 기기: TCP-IP 선
    inputs = [b for b in boxes if b["kind"] == "input"]
    offs = [b for b in boxes if b["kind"] == "office"]
    bus_x = (W - M - ow - 60) if offs else None
    if inputs:
        col_in = [b for b in inputs if not b["id"].startswith("manual:")]
        tops = [bc(b, "top") for b in col_in] or [bc(b, "top") for b in inputs]
        tcp_y = min(t[1] for t in tops) - 50 * s
        right = [bus_x] if bus_x is not None else []
        lx = fx0 - 25                                       # 열에 속하지 않는 입력 장치는 왼쪽 여백으로 돌아 잇는다
        left = [lx] if len(col_in) < len(inputs) else []
        lines_out.append({"pts": [(min([t[0] for t in tops] + left), tcp_y), (max([t[0] for t in tops] + right), tcp_y)], "color": NET, "dash": True})
        for t in ([bc(b, "top") for b in col_in] if col_in else tops):
            lines_out.append({"pts": _orth((t[0], tcp_y), t), "color": NET, "dash": True, "dot": (t[0], tcp_y)})
        for b in inputs:
            if b["id"].startswith("manual:") and col_in:
                cy = b["y"] + min(b["h"] / 2, 120)
                lines_out.append({"pts": [(lx, tcp_y), (lx, cy), (b["x"], cy)], "color": NET, "dash": True, "dot": (b["x"], cy)})
    else:
        tcp_y = None
    if offs:
        src = link_box
        ly = (src["y"] + src["h"] / 2) if src else offs[0]["y"]
        if src is not None:
            lines_out.append({"pts": [(src["x"] + src["w"], ly), (bus_x, ly)], "color": NET, "dash": True})
            if col.get("office_link"):
                labels.append({"x": (src["x"] + src["w"] + bus_x) / 2, "y": ly - 34, "text": col["office_link"], "color": NET, "boxed": True})
        ends = [ly] + [b["y"] + b["h"] / 2 for b in offs] + ([tcp_y] if tcp_y is not None else [])
        lines_out.append({"pts": [(bus_x, min(ends)), (bus_x, max(ends))], "color": NET, "dash": True})
        for b in offs:
            my_ = b["y"] + b["h"] / 2
            lines_out.append({"pts": [(bus_x, my_), (b["x"], my_)], "color": NET, "dash": True, "dot": (bus_x, my_)})
    h = max([b["y"] + b["h"] for b in boxes] + [M]) + M
    return {"w": W, "h": h, "boxes": boxes, "lines": lines_out, "labels": labels, "unused": unused}


def draw_hw(prj: Project, col: dict, geo: dict, color: str | None = None) -> Image.Image:
    """layout_hw 의 좌표로 그린다(흰 바탕 RGB, 너비 W)."""
    from diagrams import FONT_B, FONT_R, _center_text, _dashed_line, _dashed_rect, _font, _paste_fit, _polyline, _qty_suffix

    new_hex, old_hex = project_colors(prj, color)
    kc = lambda k: new_hex if k == "new" else old_hex          # noqa: E731
    im = Image.new("RGBA", (W, int(geo["h"])), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    f_box, f_name, f_data, f_small = _font(FONT_B, 40), _font(FONT_B, 28), _font(FONT_R, 24), _font(FONT_B, 24)
    lw, dash = 4, 12
    # 틀과 머리 띠를 먼저, 선을 그 위에, 상자를 맨 위에 그린다
    for b in geo["boxes"]:
        box = [b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]]
        if b["kind"] == "frame":
            d.rounded_rectangle(box, radius=40, outline=FRAME, width=lw)
        elif b["kind"] == "line":
            d.rectangle(box, fill=_tint(new_hex))
            _center_text(d, box, b["name"], f_box, INK)
    for ln in geo["lines"]:
        _polyline(d, ln["pts"], ln["color"], lw, ln["dash"], 9)
        if ln.get("dot"):
            x, y = ln["dot"]
            d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=ln["color"])
    for b in geo["boxes"]:
        x0, y0, x1, y1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
        k = b["kind"]
        if k == "legend":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF", outline="#A6A6A6", width=2)
            x = x0 + 18
            for label, c in (("신규도입장비", new_hex), ("기존 장비", old_hex)):
                _dashed_rect(d, [x, y0 + 20, x + 50, y1 - 20], c, 3, 7)
                d.text((x + 60, y0 + 18), ": " + label, font=f_small, fill=INK)
                x += 60 + d.textlength(": " + label, font=f_small) + 30
        elif k == "upper":
            d.rounded_rectangle([x0, y0, x1, y1], radius=int(b["h"] * 0.45), fill="#FFFFFF", outline="#7F7F7F", width=lw)
            _center_text(d, (x0, y0, x1, y1), b["name"], f_box, INK)
        elif k == "device":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            _center_text(d, (x0, y0, x1, y0 + 40), b["name"], f_name, INK)
            _paste_fit(im, b["pic"], [x0 + 10, y0 + 44, x1 - 10, y1 - 6])
        elif k == "collector":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            _dashed_rect(d, [x0, y0, x1, y1], kc(b["color"]), lw, dash)
            _center_text(d, (x0, y0 + 6, x1, y0 + 46), display_name(prj, b["ref"]), f_name, INK)
            pw = (x1 - x0) * 0.36
            _paste_fit(im, _pic(prj, col, b["ref"]), [x0 + 12, y0 + 54, x0 + 12 + pw, y1 - 12])
            ly = y0 + 54 + max(0, (y1 - y0 - 66 - len(b["lines"]) * 30) / 2)
            for t in b["lines"]:
                _center_text(d, (x0 + pw + 20, ly, x1 - 10, ly + 30), t, f_data, INK)
                ly += 30
        elif k == "plc":
            d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
            pic = _pic(prj, col, "PLC")
            if pic is not None:
                d.text((x0 + 4, (y0 + y1) / 2 - 18), "PLC", font=f_name, fill=INK)
                _paste_fit(im, pic, [x0 + 80, y0 + 6, x1 - 6, y1 - 6])
            else:
                d.rectangle([x0, y0, x1, y1], fill="#F2F2F2", outline=FRAME, width=lw)
                _center_text(d, (x0, y0, x1, y1), "PLC", f_box, INK)
        elif k in ("target", "input", "office"):
            if k != "office" or b.get("color"):
                d.rectangle([x0, y0, x1, y1], fill="#FFFFFF")
                _dashed_rect(d, [x0, y0, x1, y1], kc(b["color"]), lw, dash)
            e = _any(prj, b["ref"])
            name = (e.name if e else b["ref"]) + (_qty_suffix(e) if k == "target" else "")
            pic = _pic(prj, col, b["ref"])
            if k == "target":
                _center_text(d, (x0, y0 + 6, x1, y0 + 46), name, f_name, INK)
                if pic is not None:
                    _paste_fit(im, pic, [x0 + 12, y0 + 52, x1 - 12, y1 - 12])
            elif k == "office":
                if pic is not None:
                    _paste_fit(im, pic, [x0 + 20, y0 + 8, x1 - 20, y1 - 46])
                    _center_text(d, (x0, y1 - 44, x1, y1 - 6), name, f_name, INK)
                else:
                    _center_text(d, (x0, y0, x1, y1), name, f_name, INK)
            else:
                ph = max(40, min(140, (y1 - y0) - 66 - len(b["lines"]) * 30))   # 그림 칸: 이름·데이터 줄을 뺀 높이
                if pic is not None:
                    _paste_fit(im, pic, [x0 + 14, y0 + 10, x1 - 14, y0 + 10 + ph])
                title = b.get("title")
                _center_text(d, (x0, y0 + 14 + ph, x1, y0 + 50 + ph), name + (f" ({title})" if title else ""), f_name, INK)
                ly = y0 + 56 + ph
                for t in b["lines"]:
                    _center_text(d, (x0 + 6, ly, x1 - 6, ly + 30), t, f_data, INK)
                    ly += 30
    for lb in geo["labels"]:
        tw = d.textlength(lb["text"], font=f_small)
        if lb.get("boxed"):
            bx = [lb["x"] - tw / 2 - 12, lb["y"] - 20, lb["x"] + tw / 2 + 12, lb["y"] + 20]
            d.rounded_rectangle(bx, radius=16, fill=_tint(NET, 0.85), outline=NET, width=2)
            _center_text(d, bx, lb["text"], f_small, NET)
        else:
            d.text((lb["x"], lb["y"]), lb["text"], font=f_small, fill=lb["color"])
    return im.convert("RGB")


def render(prj: Project, col: dict, color: str | None = None, width: int = W, stretch: float = 1.0,
           offsets: dict | None = None) -> Image.Image:
    """HW 구성도 그림. offsets 가 없으면 업체 폴더(prj.base_dir)의 hw_layout.json 을 쓴다. width 로 크기를 바꾼다."""
    if offsets is None:
        offsets = load_offsets(prj.base_dir)
    im = draw_hw(prj, col, layout_hw(prj, col, stretch, offsets), color)
    if width != W:
        im = im.resize((width, max(1, round(im.height * width / W))), Image.LANCZOS)
    return im


def geometry_for_screen(prj: Project, col: dict) -> dict:
    """화면의 HW 구성도 작업판에 줄 값: 그림 크기와 옮길 수 있는 상자의 자리·이름."""
    offsets = load_offsets(prj.base_dir)
    geo = layout_hw(prj, col, 1.0, offsets)
    names = {"legend": "범례", "frame": "그룹 영역", "line": "라인명", "plc": "PLC"}
    out = []
    for b in geo["boxes"]:
        label = b.get("name") or names.get(b["kind"]) or display_name(prj, b.get("ref", "")) or b["id"]
        if b["kind"] == "collector":
            label = display_name(prj, b["ref"]) + "(집계)"
        out.append({"id": b["id"], "kind": b["kind"], "x": round(b["x"], 1), "y": round(b["y"], 1), "w": round(b["w"], 1),
                    "h": round(b["h"], 1), "label": label, "offset": offsets.get(b["id"])})
    return {"w": geo["w"], "h": round(geo["h"]), "boxes": out, "unused": geo["unused"]}
