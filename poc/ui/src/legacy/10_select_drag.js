// 고른 설비·요소를 정한다. 요소 하나만이면 요소 편집(type "el"), 그 밖에는 여러 개 고르기(type "item")로 둔다.
function toggleSelected(items, els) {
  if (!items.length && els.length === 1) select({ type: "el", index: els[0] });
  else select(items.length || els.length ? { type: "item", items, els } : null);
}
// 범위 고르기: 설비는 대표로 보이는 자리(번호·카드의 가운데), 요소는 상자가 범위에 걸치면 고른다.
function bandPick(a, b) {
  const x0 = Math.min(a.x, b.x), x1 = Math.max(a.x, b.x), y0 = Math.min(a.y, b.y), y1 = Math.max(a.y, b.y);
  const items = [], els = [];
  S.layout.items.forEach((it, i) => { const p = shown(it); if (p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1) items.push(i); });
  S.layout.elements.forEach((e, i) => { const bx = S.element_boxes[i]; if (bx && e.x <= x1 && e.x + bx.w >= x0 && e.y <= y1 && e.y + bx.h >= y0) els.push(i); });
  return { items, els };
}
let spaceDown = false;                                       // Space 를 누른 채 끌면 화면을 옮긴다
document.addEventListener("keydown", (ev) => { if (ev.code === "Space" && !/^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(document.activeElement.tagName)) { spaceDown = true; if (!drag) svg.style.cursor = "grab"; ev.preventDefault(); } });
document.addEventListener("keyup", (ev) => { if (ev.code === "Space") { spaceDown = false; if (!drag) svg.style.cursor = baseCursor(); } });
svg.addEventListener("pointermove", (ev) => {
  if (placing && !drag) { hover = pt(ev); drawGhost(); }
  if (!drag) return;
  if (drag.type === "pan") {
    stage.scrollLeft = drag.sl - (ev.clientX - drag.cx);
    stage.scrollTop = drag.st - (ev.clientY - drag.cy);
    return;
  }
  const p = pt(ev);
  if (drag.type === "band") {
    const a = drag.start, u = cardSize() / BASE;
    if (!drag.rect) drag.rect = el("rect", { fill: "rgba(46,117,182,0.08)", stroke: "#2e75b6", "stroke-width": u, "stroke-dasharray": 4 * u + " " + 3 * u, "pointer-events": "none" }, svg);
    for (const [k, v] of Object.entries({ x: Math.min(a.x, p.x), y: Math.min(a.y, p.y), width: Math.abs(p.x - a.x), height: Math.abs(p.y - a.y) })) drag.rect.setAttribute(k, v);
    drag.end = p;
    return;
  }
  if (DWELL_TYPES.includes(drag.type)) {
    // 맞춰 붙인 뒤에는 손 떨림(화면 3픽셀 미만)으로 다시 어긋나지 않게 둔다. 그보다 움직이면 다시 따라가고 멈춤 시간을 새로 잰다.
    const far = !drag.dw || Math.hypot(ev.clientX - drag.dw[0], ev.clientY - drag.dw[1]) >= 3;
    if (!far && drag.snapped) return;
    dragTo(p);
    if (far) armDwell(ev);
    return;
  }
  if (drag.type === "el") {
    const e = S.layout.elements[drag.index];
    e.x = drag.from.x + p.x - drag.start.x; e.y = drag.from.y + p.y - drag.start.y; drag.moved = true;
    elNodes[drag.index].setAttribute("x", e.x); elNodes[drag.index].setAttribute("y", e.y);
    markElement();
  }
});
// 설비·위치점·선 토막을 끄는 위치 p 로 옮긴다. drag.adj 는 맞춰 붙이기로 더한 거리다.
function dragTo(p) {
  drag.last = p;
  const a = drag.adj || { x: 0, y: 0 };
  const dx = p.x - drag.start.x + a.x, dy = p.y - drag.start.y + a.y;
  if (drag.type === "item") {
    for (const f of drag.from) {                  // 끌기 시작 때의 모습에서 옮긴 거리만큼 다시 계산한다
      S.layout.items[f.k] = clone(f.it);
      moveShown(S.layout.items[f.k], dx, dy);
      placeItem(f.k);
    }
    for (const f of drag.els || []) {             // 함께 고른 꾸밈 요소도 같은 거리만큼 옮긴다
      const e = S.layout.elements[f.k];
      e.x = f.x + dx; e.y = f.y + dy;
      elNodes[f.k].setAttribute("x", e.x); elNodes[f.k].setAttribute("y", e.y);
    }
    if (drag.els && drag.els.length) markElement();
    drag.moved = true;
  } else {                                        // anchor, seg
    const it = S.layout.items[drag.index] = clone(drag.snap);
    if (drag.type === "anchor") moveAnchor(it, dx, dy); else moveSegment(it, drag.k, dx, dy);
    placeItem(drag.index);
    drag.moved = true;
  }
}
// 맞춰 붙이기(2026-11-20 사용자 요청): 설비(카드·번호)·위치점·선 토막을 누른 채 0.5초 멈추면, 화면 16픽셀 이내의 가까운
// 기준(다른 카드의 가장자리·가운데, 번호·위치점, 같은 방향 지시선)에 가로·세로를 따로 맞춘다. 맞춘 기준은 파란 안내선으로 보인다.
// 카드를 끌 때는 그 카드의 중심점을 다른 카드의 중심점(과 제 위치점)에만 맞춘다(2026-11-30 사용자 요청: 끄는 카드의 가장자리가
// 옆 카드의 가운데나 다른 기준에 붙었다).
const DWELL_TYPES = ["item", "anchor", "seg"], DWELL_MS = 500, SNAP_PX = 16;
let dwellTimer = null, guideLayer = null;
function armDwell(ev) {
  drag.dw = [ev.clientX, ev.clientY];
  drag.snapped = false;
  clearTimeout(dwellTimer);
  clearGuides();
  dwellTimer = setTimeout(snapDrag, DWELL_MS);
}
function clearGuides() { if (guideLayer) { guideLayer.remove(); guideLayer = null; } }
// 기준 값들: 설비 o 의 세로선 x 들과 가로선 y 들. 카드는 가장자리·가운데, 번호와 위치점은 가운데, 지시선은 토막의 줄.
function snapLines(o, withLeader) {
  const xs = [o.x], ys = [o.y];
  if (hasCard(o)) {
    const h = cardSize() / 2;
    xs.push(o.cx - h, o.cx, o.cx + h); ys.push(o.cy - h, o.cy, o.cy + h);
    if (withLeader) for (const s of leaderSegments([o])) (s.h ? ys : xs).push(s.c);
  }
  return { xs, ys };
}
// 가장 가까운 짝(옮기는 값 c, 기준 t)을 찾는다. 한도 thr 를 넘으면 null.
function nearest(cs, ts, thr) {
  let best = null;
  for (const c of cs) for (const t of ts) { const d = t - c; if (Math.abs(d) <= thr && (!best || Math.abs(d) < Math.abs(best.d))) best = { d, at: t }; }
  return best;
}
function snapDrag() {
  if (!drag || !DWELL_TYPES.includes(drag.type)) return;
  const thr = SNAP_PX / svg.getScreenCTM().a;
  const moving = new Set(drag.type === "item" ? drag.from.map((f) => f.k) : [drag.index]);
  const others = { xs: [], ys: [] };
  S.layout.items.forEach((o, k) => { if (moving.has(k)) return; const l = snapLines(o, true); others.xs.push(...l.xs); others.ys.push(...l.ys); });
  let gx = null, gy = null;
  if (drag.type === "item") {
    const it = S.layout.items[drag.lead];
    if (!it) return;
    let cx, cy;
    if (hasCard(it)) {                               // 카드: 중심점을 다른 카드의 중심점에, 그리고 제 위치점에(곧은 선)
      const cards = S.layout.items.filter((o, k) => !moving.has(k) && hasCard(o));
      cx = [it.cx]; cy = [it.cy];
      gx = nearest(cx, cards.map((o) => o.cx), thr); gy = nearest(cy, cards.map((o) => o.cy), thr);
      const ox = nearest([it.cx], [it.x], thr), oy = nearest([it.cy], [it.y], thr);
      if (ox && (!gx || Math.abs(ox.d) < Math.abs(gx.d))) gx = ox;
      if (oy && (!gy || Math.abs(oy.d) < Math.abs(gy.d))) gy = oy;
    } else {
      gx = nearest([it.x], others.xs, thr); gy = nearest([it.y], others.ys, thr);
    }
  } else if (drag.type === "anchor") {                // 위치점: 다른 기준과 제 카드 가운데에
    const it = S.layout.items[drag.index];
    const xs = others.xs.concat(hasCard(it) ? [it.cx] : []), ys = others.ys.concat(hasCard(it) ? [it.cy] : []);
    gx = nearest([it.x], xs, thr); gy = nearest([it.y], ys, thr);
  } else {                                           // 선 토막: 움직이는 방향의 값만 맞춘다(제 카드 가운데·위치점 포함)
    const it = S.layout.items[drag.index];
    const pts = routeOf(drag.snap), [a, b] = [pts[drag.k], pts[drag.k + 1]];
    const horiz = Math.abs(b[0] - a[0]) >= Math.abs(b[1] - a[1]);
    const ad = drag.adj || { x: 0, y: 0 }, p = drag.last || drag.start;
    const own = hasCard(it) ? [horiz ? it.cy : it.cx, horiz ? it.y : it.x] : [];
    if (horiz) gy = nearest([a[1] + p.y - drag.start.y + ad.y], others.ys.concat(own), thr);
    else gx = nearest([a[0] + p.x - drag.start.x + ad.x], others.xs.concat(own), thr);
  }
  if (!(gx && gx.d) && !(gy && gy.d)) { if (gx || gy) { drawGuides(gx, gy); drag.snapped = true; } return; }   // 이미 맞아 있으면 안내선만 보인다
  drag.adj = drag.adj || { x: 0, y: 0 };
  if (gx) drag.adj.x += gx.d;
  if (gy) drag.adj.y += gy.d;
  dragTo(drag.last || drag.start);
  drag.snapped = true;
  drawGuides(gx, gy);
}
function drawGuides(gx, gy) {
  clearGuides();
  if (!ws) return;
  const u = cardSize() / BASE;
  guideLayer = el("g", { stroke: "#2e75b6", "stroke-width": u, "stroke-dasharray": 6 * u + " " + 4 * u, "pointer-events": "none" }, svg);
  if (gx) el("line", { x1: gx.at, y1: ws[1], x2: gx.at, y2: ws[3] }, guideLayer);
  if (gy) el("line", { x1: ws[0], y1: gy.at, x2: ws[2], y2: gy.at }, guideLayer);
}
function endDrag(ev) {
  clearTimeout(dwellTimer);
  clearGuides();
  if (!drag) return;
  const d = drag;
  drag = null;
  if (d.type === "pan") { svg.style.cursor = spaceDown ? "grab" : baseCursor(); return; }
  if (d.type === "band") {
    if (d.rect) d.rect.remove();
    if (!d.end) return;                           // 누르기만 했으면 선택을 푼 상태로 둔다
    const got = bandPick(d.start, d.end);
    toggleSelected([...new Set(d.base.items.concat(got.items))], [...new Set(d.base.els.concat(got.els))]);
    return;
  }
  if (d.moved) {
    if (d.type === "seg") tidyBends(S.layout.items[d.index]);
    changed();
  }
}
svg.addEventListener("pointerup", endDrag);
svg.addEventListener("pointercancel", endDrag);
svg.addEventListener("pointerleave", () => { if (hover) { hover = null; drawGhost(); } });
svg.addEventListener("contextmenu", (ev) => { if (placing) { ev.preventDefault(); setPlacing(null); } });   // 오른쪽 단추로 배치를 끝낸다
const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
document.addEventListener("keydown", (ev) => {
  if (!S) return;
  if (document.querySelector("dialog[open]")) {                  // 창이 떠 있는 동안에는 도면 단축키를 쓰지 않는다
    if (hwInDialog() && $("colDlg").open && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) hwKey(ev);   // 창의 위치 다듬기
    return;
  }
  if (sbOn()) { if (!hwReadOnly() && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) hwKey(ev); return; }
  const act = document.activeElement, tag = act.tagName;
  // 글자를 쓰는 칸에 초점이 있을 때만 단축키를 쓰지 않는다. 파일 고르기·크기 조절 칸에 초점이 남아 있어도 단축키는 동작한다.
  if (tag === "TEXTAREA" || (tag === "INPUT" && !["range", "file", "checkbox", "radio", "button"].includes(act.type))) return;
  if ((ev.ctrlKey || ev.metaKey) && !ev.altKey) {
    // 한글 입력 상태에서도 동작하도록 글자(key)가 아니라 자판 위치(code)로 판단한다.
    if (ev.code === "KeyZ") { ev.preventDefault(); if (ev.shiftKey) redo(); else undo(); }
    else if (ev.code === "KeyY") { ev.preventDefault(); redo(); }
    else if (ev.code === "KeyA") { ev.preventDefault(); toggleSelected(S.layout.items.map((it, i) => i), S.layout.elements.map((e, i) => i)); }
    else if (ev.code === "KeyC") { if (selItems().length) { ev.preventDefault(); copySelected(); } }
    else if (ev.code === "KeyV") { if (clipboard.length) { ev.preventDefault(); pasteItems(); } }
    return;
  }
  if (drag || tag === "SELECT") return;
  if (ev.key === "Escape") { if (placing) setPlacing(null); else select(null); return; }   // 배치하는 중이면 배치부터 끝낸다
  if (ARROWS[ev.key] && (selItems().length || selEls().length) && act.type !== "range") {   // 방향키: 1씩, Shift 와 함께 10씩 옮긴다(크기 조절 칸에서는 크기를 바꾼다)
    ev.preventDefault();
    const k = ev.shiftKey ? 10 : 1;
    for (const i of selItems()) moveShown(S.layout.items[i], ARROWS[ev.key][0] * k, ARROWS[ev.key][1] * k);
    for (const i of selEls()) { const e = S.layout.elements[i]; e.x += ARROWS[ev.key][0] * k; e.y += ARROWS[ev.key][1] * k; }
    changed("nudge");
    return;
  }
  if ((ev.key === "Delete" || ev.key === "Backspace") && selected) {
    ev.preventDefault();
    removeSelected();
  }
});
$("undo").addEventListener("click", undo);
$("redo").addEventListener("click", redo);

