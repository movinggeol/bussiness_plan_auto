// ---------- 도면 여러 장을 한 화면에(2026-12-02 사용자 요청: 다뤄야 할 도면이 여러 장이면 Figma 섹션처럼 한 화면에 띄우고 왼쪽 위에
// 이름표를 붙이며 자리를 옮긴다). 편집은 고른 도면 하나만 하고(사용자 결정), 다른 도면은 배치가 그려진 미리 보기 틀(/img/drawview/<id>)로 둔다.
// 좌표: 도면마다 그림 영역(bounds)의 긴 변을 맞추지 않고 도면 그림의 긴 변을 FRAME_UNIT 으로 맞춘 공통 좌표에 틀(그림 영역)의 왼쪽 위(pos)를
// 둔다(drawings.json). 자리를 정하지 않은 도면은 두 열로 차례로 놓는다. 그림과 문서에는 쓰지 않는 보기 값이다.
const FRAME_UNIT = 1000, FRAME_GAP = 260;
let frameNodes = {};                                 // 도면 id -> 이름표와 함께 옮길 묶음
function frameList() {
  const ds = ((S && S.drawings) || []).filter((d) => d.w && d.h);
  const fs = ds.map((d) => {
    const f = FRAME_UNIT / Math.max(d.w, d.h), b = d.bounds || [0, 0, d.w, d.h];
    return { ...d, f, b, fw: (b[2] - b[0]) * f, fh: (b[3] - b[1]) * f };
  });
  const cw = Math.max(0, ...fs.map((d) => d.fw)) + FRAME_GAP, ch = Math.max(0, ...fs.map((d) => d.fh)) + FRAME_GAP;
  fs.forEach((d, i) => { if (!Array.isArray(d.pos)) d.pos = [(i % 2) * cw, Math.floor(i / 2) * ch]; });
  return fs;
}
function otherFrames() {                             // 고르지 않은 도면 틀(지금 도면 좌표의 상자 box)
  if (!S || !S.drawing) return [];
  const fs = frameList(), cur = fs.find((d) => d.id === S.drawing_id);
  if (!cur || fs.length < 2) return [];
  const ox = cur.pos[0] - cur.b[0] * cur.f, oy = cur.pos[1] - cur.b[1] * cur.f;   // 지금 도면의 원점(공통 좌표)
  return fs.filter((d) => d.id !== cur.id).map((d) => {
    const x = (d.pos[0] - ox) / cur.f, y = (d.pos[1] - oy) / cur.f;
    return { ...d, box: [x, y, x + d.fw / cur.f, y + d.fh / cur.f] };
  });
}
function drawFrames(cv) {
  frameNodes = {};
  const others = otherFrames();
  if (!others.length) return;
  const g = el("g", {}, layer);
  for (const o of others) {
    const fg = el("g", { "data-frame-g": o.id }, g);
    const [x0, y0, x1, y1] = o.box;
    el("rect", { x: x0, y: y0, width: x1 - x0, height: y1 - y0, fill: "#fff" }, fg);
    el("image", { x: x0, y: y0, width: x1 - x0, height: y1 - y0, preserveAspectRatio: "none", "pointer-events": "none",
      href: viewUrl("/img/drawview/" + encodeURIComponent(o.id) + "?s=" + (o.sig || "")) }, fg);
    const hit = el("rect", { x: x0, y: y0, width: x1 - x0, height: y1 - y0, class: "frBox", "data-frame": o.id }, fg);
    const t = document.createElementNS(NS, "title"); t.textContent = o.name + " · 누르면 이 도면을 편집합니다"; hit.append(t);
    el("text", { x: x0, y: y0, class: "frLabel", "data-frame": o.id }, fg).textContent = o.name;
    frameNodes[o.id] = fg;
  }
  const cg = el("g", { "data-frame-g": S.drawing_id }, layer);     // 지금 도면: 이름표와 끄는 동안의 윤곽
  el("rect", { x: cv.x, y: cv.y, width: cv.w, height: cv.h, class: "frGhost" }, cg);
  el("text", { x: cv.x, y: cv.y, class: "frLabel cur", "data-frame": S.drawing_id }, cg).textContent = S.drawing_name || "";
  frameNodes[S.drawing_id] = cg;
  frameLabelSize();
}
function frameLabelSize() {                          // 이름표는 배율과 관계없이 화면에서 같은 크기(13px), 틀 위에 붙인다
  const ppu = ws ? svg.getBoundingClientRect().width / wsSize().w : 0;
  if (!ppu) return;
  for (const t of layer.querySelectorAll(".frLabel")) {
    t.setAttribute("font-size", 13 / ppu);
    t.setAttribute("dy", -5 / ppu);
  }
}
function frameDown(ev, id) {
  ev.preventDefault();
  const cur = id === S.drawing_id, x0 = ev.clientX, y0 = ev.clientY, g = frameNodes[id];
  const ppu = svg.getBoundingClientRect().width / wsSize().w;
  let moved = false, dx = 0, dy = 0;
  const move = (e) => {
    if (!moved && Math.hypot(e.clientX - x0, e.clientY - y0) < 4) return;
    moved = true; dx = (e.clientX - x0) / ppu; dy = (e.clientY - y0) / ppu;
    if (g) { g.setAttribute("transform", "translate(" + dx + " " + dy + ")"); g.classList.add("moving"); }
  };
  const up = async () => {
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
    if (!moved) { if (!cur) switchDrawing(id); return; }
    const fs = frameList(), f = fs.find((d) => d.id === S.drawing_id).f;
    // 처음 옮길 때는 차례로 놓였던 다른 틀도 지금 자리에 고정한다(도면을 더하거나 빼도 자리가 바뀌지 않게)
    const want = fs.map((d) => ({ id: d.id, pos: d.id === id ? [d.pos[0] + dx * f, d.pos[1] + dy * f] : d.pos, save: d.id === id || !Array.isArray((S.drawings.find((x) => x.id === d.id) || {}).pos) }));
    for (const w of want.filter((x) => x.save)) {
      const r = await postJson("/api/drawings/" + encodeURIComponent(w.id) + "/pos", { x: w.pos[0], y: w.pos[1] });
      if (!r.ok) { showChecks(r.errors, true); draw(); return; }
      S.drawings.find((x) => x.id === w.id).pos = w.pos;
    }
    draw();
    if (cur) { stage.scrollLeft -= dx * ppu; stage.scrollTop -= dy * ppu; }   // 다른 틀은 그 자리에, 지금 도면이 옮겨진 것처럼 보이게
    setStatus("도면 자리를 옮겼습니다");
  };
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
}
svg.addEventListener("pointerdown", (ev) => {
  if (!S.drawing || (ev.button !== 0 && ev.button !== 1)) return;
  if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();   // 기본 동작을 막았으므로 직접 초점을 뗀다
  // 도면 틀·이름표(2026-12-02). 휠 클릭·Space 끌기는 틀 위에서도 화면 이동이다(2026-12-02 점검: 틀이 옮겨지거나 도면이 바뀌었다)
  const fr = !placing && ev.button === 0 && !spaceDown && ev.target.closest && ev.target.closest("[data-frame]");
  if (fr) { frameDown(ev, fr.getAttribute("data-frame")); return; }
  if (placing && ev.button === 0) { placeAt(pt(ev)); return; }       // 누르기로 배치: 무엇 위를 누르든 그 자리에 배치하는다
  const t = ev.target;
  const g = t.closest("[data-item], [data-leader]");          // 지시선(data-leader)을 누르면 그 설비의 카드를 누른 것으로 친다
  if (t.hasAttribute("data-seg")) {                 // 카드 방식: 선 토막 손잡이
    const i = selItems()[0];
    drag = { type: "seg", index: i, k: +t.getAttribute("data-seg"), start: pt(ev), snap: clone(S.layout.items[i]) };
    svg.setPointerCapture(ev.pointerId);
    armDwell(ev);
    return;
  }
  if (t.hasAttribute("data-anchor")) {              // 카드 방식: 설치 지점
    const i = +t.getAttribute("data-anchor");
    selectItems([i]);
    drag = { type: "anchor", index: i, start: pt(ev), snap: clone(S.layout.items[i]) };
    svg.setPointerCapture(ev.pointerId);
    armDwell(ev);
    return;
  }
  const pan = () => ({ type: "pan", cx: ev.clientX, cy: ev.clientY, sl: stage.scrollLeft, st: stage.scrollTop });
  const group = () => ({ type: "item", start: pt(ev), from: selItems().map((k) => ({ k, it: clone(S.layout.items[k]) })),
    els: selEls().map((k) => ({ k, x: S.layout.elements[k].x, y: S.layout.elements[k].y })) });
  const multi = selItems().length + selEls().length > 1;
  if (ev.button === 1 || spaceDown) {                        // 화면 이동: 가운데 단추 또는 Space 를 누른 채 끈다
    drag = pan();
  } else if (t.hasAttribute("data-el")) {
    const i = +t.getAttribute("data-el");
    const e = S.layout.elements[i];
    if (ev.shiftKey || ev.ctrlKey || ev.metaKey) { toggleSelected(selItems(), selEls().includes(i) ? selEls().filter((k) => k !== i) : selEls().concat(i)); return; }
    if (multi && selEls().includes(i)) drag = group();        // 여러 개 고른 상태에서 고른 요소를 끌면 고른 것 전체를 옮긴다
    else { select({ type: "el", index: i }); drag = { type: "el", index: i, start: pt(ev), from: { x: e.x, y: e.y } }; }
  } else if (g) {
    const i = +(g.getAttribute("data-item") ?? g.getAttribute("data-leader"));
    const picked = selItems();
    if (ev.shiftKey || ev.ctrlKey || ev.metaKey) {           // 여러 개 고르기: 누른 설비를 넣거나 뺀다
      toggleSelected(picked.includes(i) ? picked.filter((k) => k !== i) : picked.concat(i), selEls());
      return;
    }
    if (!picked.includes(i)) selectItems([i]);               // 이미 고른 설비를 끌면 고른 것 전체(요소 포함)를 옮긴다
    drag = group();
    drag.lead = i;                                           // 맞춰 붙이기는 누른 설비를 기준으로 계산한다
    armDwell(ev);
  } else {                                                   // 빈 곳을 끌면 범위 안의 설비·요소를 고른다(Shift·Ctrl 이면 더한다)
    const add = ev.shiftKey || ev.ctrlKey || ev.metaKey;
    drag = { type: "band", start: pt(ev), add, base: add ? { items: selItems(), els: selEls() } : { items: [], els: [] } };
    if (!add) select(null);
  }
  if (drag.type === "pan") svg.style.cursor = "grabbing";
  svg.setPointerCapture(ev.pointerId);
});
