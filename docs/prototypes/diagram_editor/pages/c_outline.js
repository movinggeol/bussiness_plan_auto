// 다안 · 구성 목록과 그림(원래 c_outline.html 의 인라인 스크립트). 함께 묶는 순서: shared.js, 이 파일
"use strict";
/* 다안: 오른쪽 구성 목록에서 구성을 정하고(추가, 순서 바꾸기, 값 고르기), 그림은 그 결과를 바로 보여 준다.
   그림에서는 위치만 옮긴다. 지금 도구의 '데이터 수집 구성' 창을 화면 옆에 붙여 둔 모양이다. */
const O = P.ops;
let sel = null;        // 고른 요소(그림의 상자 식별자, 목록의 줄과 같은 값)
let hl = null;         // 목록에서 마우스를 올린 줄의 상자(그림에서 강조)
let armed = null;      // 도면에 놓으려고 고른 설비
let told = false;
const glows = (id) => !!hl && (id === hl || (hl.startsWith("g:") && (id === "col:" + hl.slice(2) || id.startsWith("t:" + hl.slice(2) + ":"))) || (hl.startsWith("area:") && id === hl));

function drawCanvas() {
  const geo = P.board === "hw" ? P.layoutHW(P.S, {}) : P.layoutCollect(P.S, {});
  if (sel && !geo.boxes.some((b) => b.id === sel) && !geo.labels.some((l) => l.id === sel)) sel = null;
  (P.board === "hw" ? P.drawHW : P.drawCollect)(P.svg, geo, { edit: false, selected: sel, glow: glows });
  P.size(geo);
}
let OL = null;
function drawPanel() { if (OL) OL.draw(); }
function render() { drawCanvas(); drawPanel(); P.$("#autoPos").disabled = !Object.keys(P.board === "collect" ? P.S.plan.off : P.S.hwOff).length; }
const showRow = (boxId) => { if (OL) OL.flash(boxId); };
function pick(unit) {
  sel = unit; render(); showRow(unit);
  if (!told) { told = true; P.toast("구성은 오른쪽 목록에서 고칩니다. 그림에서는 끌어서 위치만 옮깁니다."); }
}
function canvasDown(ev) {
  if (ev.button !== 0) return;
  const node = ev.target.closest("[data-id]"), id = node && node.dataset.id, kind = node && node.dataset.kind;
  if (armed) {
    const pl = P.geo.plan, p = P.pt(ev), ref = armed;
    armed = null;
    if (pl && p.x >= pl.x && p.x <= pl.x + pl.w && p.y >= pl.y && p.y <= pl.y + pl.h) { const nid = O.placeItem(ref, Math.max(75, Math.min(P.PLAN.w - 75, p.x - pl.x)), Math.max(60, Math.min(P.PLAN.h - 60, p.y - pl.y))); if (nid) { sel = "it:" + nid; render(); showRow(sel); } }
    else { P.toast("도면 안을 눌러야 놓입니다."); render(); }
    return;
  }
  if (!node || ["frame", "plan", "table"].includes(kind)) { if (sel) { sel = null; render(); } return; }
  if (kind === "link") return P.offsetDrag(ev, id, { render: drawCanvas, start: (u) => { sel = u; }, click: (u) => pick(u) });
  if (kind === "item") return P.itemMoveDrag(ev, P.boxById(id), { render: drawCanvas, start: (b) => { sel = b.id; }, click: (b) => pick(b.id) });
  if (kind === "area") { P.drag(ev, { click: () => { const first = P.S.plan.items.find((i) => i.group === id.slice(5)); if (first) pick("it:" + first.id); } }); return; }
  const owner = ev.target.closest(P.OWNER_SEL), unit = P.unitOf(owner && P.boxById(owner.dataset.id));
  if (unit) P.offsetDrag(ev, unit, { render: drawCanvas, start: (u) => { sel = u; }, click: (u) => pick(u) });
}
function removeSelected() {
  if (!sel) return;
  const [k, id] = [sel.split(":")[0], sel.split(":")[1]];
  if (k === "upper") { if (!O.removeUpper(id)) P.toast("상위 시스템은 하나 이상 있어야 합니다."); }
  else if (k === "g") O.removeGroup(id);
  else if (k === "in") O.removeInput(id);
  else if (k === "of") O.removeOffice(id);
  else if (k === "it") O.removeItem(id);
}

P.page({
  key: "c", title: "다안 · 구성 목록과 그림",
  how: "오른쪽 <b>구성 목록</b>에서 추가하고 고르면 그림이 바로 바뀝니다. 줄 앞의 ⠿ 를 끌면 순서가 바뀝니다. 그림에서는 상자를 끌어 위치만 옮깁니다.",
  tools: `<span class="sep"></span><button id="autoPos" title="옮긴 상자를 자동 자리로 되돌립니다">자동 자리로</button>`,
  right: `<section class="tree" id="tree"></section>`,
  render, onDelete: removeSelected,
});
P.$("#autoPos").onclick = () => O.clearOffsets(P.board === "collect" ? "plan" : "hw");
OL = P.outline({ box: P.$("#tree"), sel: () => sel, setSel: (v) => { sel = v; }, armed: () => armed, setArmed: (v) => { armed = v; }, render, hover: (v) => { hl = v; drawCanvas(); } });
P.svg.addEventListener("pointerdown", canvasDown);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && armed) { armed = null; render(); } });
render();
