// ---- HW 구성도 '수정2'(2026-12-02 사용자 결정, docs/hw_canvas_plan.md) ----
// 기존 '수정' 창을 그대로 쓰되, 상자의 자리를 "자동 배치 + 옮긴 거리"(hw_layout.json) 대신 좌표(hw_canvas.json)로 저장한다.
// 도구는 사람이 시킬 때만 상자를 옮긴다: 상자 하나를 옮겨도 다른 상자·틀은 그대로, 틀은 따라 늘지 않는다('내용에 맞춤'으로 맞춘다).
// 끄는 중 맞춤은 좌우 대칭 하나(든 틀의 가운데, 건너편 상자와 짝). 줄 맞춤은 '정렬 ▾' 명령으로 한다.
// 서버는 POST /api/hw/canvas {figure, do}(layout_server.App.hw_canvas). 기존 '수정'은 그대로이고, 그 창에서 저장하면 기존 방식으로 돌아간다.
let hwCanvas = false;                                 // 수정 창이 '수정2'로 열렸는가
const hwCanvasOn = () => hwCanvas && board === "hw" && $("colDlg").open;
const hwCanvasFig = () => (HW && HW.mode) || hwFig || undefined;
const hwAsk = (t) => (typeof ask === "function" ? ask(t) : Promise.resolve(confirm(t)));   // 앱 안 확인 창(ask)이 있으면 그것
function hwCanvasPost(body, fig) { return postJson("/api/hw/canvas", { figure: fig || hwCanvasFig(), ...body }); }
// 그림을 받는 주소의 덧붙임: '수정2'는 좌표 배치, 기존 '수정' 창은 위치 조정 그림(수정2 배치를 쓰는 그림이어도)
function hwViewQ() {
  if (board !== "hw" || !$("colDlg").open) return "";
  return hwCanvas ? "canvas=1" : "legacy=1";
}
// 화면의 위치 조정 표(hwOffsets 와 같은 모양) → 지금보다 더 옮긴 양(move·size·part·wire). '수정2' 상자는 옮긴 거리가 없으므로(선 손잡이·표기만
// 있다) 기존 화면의 끌기·크기·방향키·원래 위치로가 만든 표를 그대로 받아 차이만 보낸다
function hwCanvasDelta(next) {
  const cur = hwOffsets(), out = { move: {}, size: {}, part: {}, wire: {} };
  for (const k of new Set([...Object.keys(cur), ...Object.keys(next)])) {
    const a = cur[k] || { dx: 0, dy: 0 }, b = next[k] || { dx: 0, dy: 0 }, dx = b.dx - a.dx, dy = b.dy - a.dy;
    if (!dx && !dy) continue;
    const v = { dx, dy };
    if (k.startsWith("size:")) out.size[k.slice(5)] = v;
    else if (/^(wire|link):/.test(k)) out.wire[k] = v;
    else if (k.includes("#")) out.part[k] = v;
    else out.move[k] = v;
  }
  return out;
}
function hwCanvasShow(r) {
  HW = r;
  $("hwImg").src = hwImgSrc("hw");
  hwSel = hwSel.filter((id) => HW.boxes.some((x) => x.id === id));
  drawHw();
}
async function hwCanvasDo(body, undoable = true, msg = "저장됨") {   // 일 하나를 하고 실행 취소 한 단계로 남긴다
  const before = HW && HW.canvas;
  const r = await hwCanvasPost(body);
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); drawHw(); return false; }
  if (board !== "hw") return false;
  if (undoable && before) { hwUndoStack.push({ __canvas: before, __b: "hw" }); hwRedoStack = []; }
  hwCanvasShow(r);
  setStatus(msg);
  return r;
}
const hwCanvasSave = (offsets, undoable = true) => hwCanvasDo({ do: "move", ...hwCanvasDelta(offsets) }, undoable).then(Boolean);
async function hwCanvasStep(o, from, to) {           // 실행 취소·다시 실행: 그때의 배치로 통째로 바꾼다
  const cur = { __canvas: HW && HW.canvas, __b: "hw" };
  const r = await hwCanvasPost({ do: "set", canvas: o.__canvas });
  if (!r.ok) { from.push(o); setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  to.push(cur);
  hwSel = [];
  hwCanvasShow(r);
}
// ---- 열고 닫기 ----
$("colBtn2").addEventListener("click", () => { hwCanvas = true; openCollection(); });
$("colDlg").addEventListener("close", () => { if (hwCanvas) { hwCanvas = false; if (sbOn()) loadHw(); } });
function hwCanvasOpened() {                           // 창을 연 뒤(openCollection 끝): 제목과 '수정2' 전용 단추. 제목은 수정2 일 때만 바꾼다(그 밖은 applyColMode)
  if (hwCanvas) $("colTitle").textContent = "HW 구성도 수정2";
  if (board === "hw" && (hwCanvas || (HW && HW.fixed))) loadHw();   // 작업판 그림을 이 창의 보기(좌표 배치 / 위치 조정 그림)로 다시 받는다
  $("colAlignMnu").hidden = !hwCanvas;
  if (hwCanvas) $("colPrevNote").textContent = "상자는 놓은 자리에 그대로 있습니다. 누른 채 멈추면 좌우 대칭에 맞춥니다";
}
async function hwGeoFor(f) {                          // 열었을 때 상태로 받아 둘 그림 하나의 상자 자리(수정 전 비교·되돌리기)
  if (hwCanvas) return hwCanvasPost({ do: "open" }, f);
  return api(SB.hw.api + "?fig=" + f + "&legacy=1", undefined, true);
}
const hwImgFor = (f) => SB.hw.img + "?fig=" + f + "&" + (hwCanvas ? "canvas=1" : "legacy=1") + "&t=" + Date.now();
async function hwCanvasChanged(s) {                   // 열었을 때와 배치가 다른가(그림마다)
  for (const f of Object.keys(s.canvas || {})) {
    const r = await hwCanvasPost({ do: "open" }, f);
    const pick = (c) => JSON.stringify(c ? { boxes: c.boxes, wires: c.wires } : null);
    if (r.ok && pick(r.canvas) !== pick(s.canvas[f])) return true;
  }
  return false;
}
async function hwCanvasRestore(s) {
  for (const f of Object.keys(s.canvas || {})) await hwCanvasPost({ do: "set", canvas: s.canvas[f] }, f);
}
async function hwCanvasSaved(s) {                     // '저장': 이 창에서 고친 그림(과 지금 그림)은 수정2 배치로 그린다(작업판·문서·PPT)
  for (const f of Object.keys(s.canvas || {})) {
    const r = await hwCanvasPost({ do: "open" }, f);
    const pick = (c) => JSON.stringify(c ? { boxes: c.boxes, wires: c.wires } : null);
    if (r.ok && (f === hwCanvasFig() || pick(r.canvas) !== pick(s.canvas[f]))) await hwCanvasPost({ do: "use", on: true }, f);
  }
}
async function hwLegacySaved(s) {                    // 기존 '수정' 창의 '저장': 고친 그림(과 지금 그림)은 기존 방식으로 그린다(수정2 배치는 남고 꺼진다)
  // 열 때 수정2 배치를 켠 그림만 본다(colTakeSnap 이 받은 canvas_on). 대부분의 고객사는 배치가 없어 요청을 더 하지 않는다(2026-12-02 반응 지연 점검)
  for (const f of Object.keys((s && s.on) || {}).filter((x) => s.on[x])) {
    let off = f === hwCanvasFig();
    if (!off) { const r = await api(SB.hw.api + "?fig=" + f + "&legacy=1", undefined, true); off = r.ok && offKey(hwOffsetsOf(r)) !== offKey(s.offs[f]); }
    if (off) await hwCanvasPost({ do: "use", on: false }, f);
  }
}
// ---- 원복(최근 저장본 = 창을 열 때의 배치) ----
function hwCanvasSnapFig() { const s = colOpenSnap; return s && s.canvas ? s.canvas[hwCanvasFig()] : null; }
async function hwCanvasRevert(ids) {                 // ids 가 비면 모든 상자
  const saved = hwCanvasSnapFig();
  if (!saved || !HW.canvas) return false;
  if (!ids.length) return Boolean(await hwCanvasDo({ do: "set", canvas: saved }, true, "모든 상자를 원복했습니다"));
  const next = clone(HW.canvas), keys = new Set();
  for (const id of ids) { const b = HW.boxes.find((x) => x.id === id.split("#")[0]); if (b && b.ckey) keys.add(b.ckey); }
  for (const k of keys) { if (saved.boxes[k]) next.boxes[k] = clone(saved.boxes[k]); }
  return Boolean(await hwCanvasDo({ do: "set", canvas: next }));
}
function hwCanvasBackActs(id) {                       // 상자의 '원복 ▾'(위치·크기): 창을 열 때의 자리·크기와 다르면
  const b = HW && HW.boxes.find((x) => x.id === id), saved = hwCanvasSnapFig();
  if (!b || !b.ckey || !saved || !HW.canvas) return [];
  const a = saved.boxes[b.ckey], c = HW.canvas.boxes[b.ckey];
  if (!a || !c) return [];
  const put = (fields) => () => {
    const next = clone(HW.canvas), p = next.boxes[b.ckey];
    for (const f of fields) { if (f in a) p[f] = clone(a[f]); else delete p[f]; }
    hwCanvasDo({ do: "set", canvas: next });
  };
  const out = [];
  if (a.x !== c.x || a.y !== c.y || JSON.stringify(a.parts || null) !== JSON.stringify(c.parts || null)) out.push(["원래 위치로", "최근 저장한 자리로 돌립니다", put(["x", "y", "parts"])]);
  if (a.w !== c.w || a.h !== c.h) out.push(["크기 원래대로", "최근 저장한 크기로 돌립니다", put(["w", "h"])]);
  return out;
}
// ---- 끄는 동안: 선의 예상 경로, 좌우 대칭 맞춤 ----
function hwCanvasRouteBody(d) { return { do: "route", ...hwCanvasDelta(hwDragOffsets(d)), ids: d.ids }; }
// 좌우 대칭(docs/hw_canvas_plan.md 4.6): 끄는 상자(하나 또는 함께 고른 것)의 가로 가운데를 ① 든 틀의 가운데(틀 밖이면 그림 세로축: 맨 아래
// 상위 시스템 가운데)에, ② 같은 틀의 다른 상자와 그 축을 사이에 둔 짝 자리(같은 높이)에 맞춘다. 이미지가 있는 상자는 이미지 가운데로 잰다.
// 그 밖의 가장자리 맞춤·선을 곧게 하는 맞춤은 하지 않는다(그 일은 '정렬 ▾')
function hwCanvasSnap(d, mv, thr) {
  const top = mv.filter((b) => !hwCarried(b.id, d.ids) && b.kind !== "part");
  if (!top.length) return;
  const cx = (b) => { const p = HW.boxes.find((x) => x.id === b.id + "#pic"); const r = p || b; return r.x + r.w / 2; };
  const x0 = Math.min(...top.map((b) => b.x)), x1 = Math.max(...top.map((b) => b.x + b.w));
  const c = (top.length === 1 ? cx(top[0]) : (x0 + x1) / 2) + d.dx, y = Math.min(...top.map((b) => b.y)) + d.dy;
  const fid = top.every((b) => b.frame === top[0].frame) ? top[0].frame : null;
  const host = fid && HW.boxes.find((b) => b.id === fid);
  const ups = HW.boxes.filter((b) => /^upper:\d+$/.test(b.id));
  const axisBox = host || (ups.length ? ups.reduce((a, b) => (b.y > a.y ? b : a)) : null);
  if (!axisBox) return;
  const A = axisBox.x + axisBox.w / 2, big = thr * 3;
  let best = null;
  const offer = (t, ty, why, other) => { if (Math.abs(t - c) <= big && (!best || Math.abs(t - c) < Math.abs(best.t - c))) best = { t, ty, why, other }; };
  offer(A, null, "axis");
  if (top.length === 1) {
    for (const s of HW.boxes) {                     // 같은 틀(또는 둘 다 틀 밖)의 다른 상자와 짝
      if (s.id === top[0].id || s.frame !== top[0].frame || !hwSnapRef(s, d.ids) || s.kind === "phead" || s.kind !== top[0].kind && !(s.kind in { office: 1, input: 1, target: 1, zdev: 1 })) continue;
      offer(2 * A - cx(s), Math.abs(s.y - y) <= big ? s.y : null, "pair", s);
    }
  }
  if (!best) return;
  d.adj = d.adj || { x: 0, y: 0 };
  d.adj.x += best.t - c;
  if (best.ty != null) d.adj.y += best.ty - y;
  hwMoveTo(d);
  d.snapped = true;
  hwClearGuides();
  const sv = $("hwSvg"), u = 1 / sv.getScreenCTM().a;
  const g = el("g", { id: "hwGuides", stroke: "#2e75b6", "stroke-width": 1.5 * u, "stroke-dasharray": 6 * u + " " + 4 * u, "pointer-events": "none" }, sv);
  const yy0 = Math.min(axisBox.y, y), yy1 = Math.max(axisBox.y + axisBox.h, Math.max(...top.map((b) => b.y + b.h)) + d.dy);
  el("line", { x1: A, y1: yy0, x2: A, y2: yy1 }, g);    // 대칭 축
  if (best.other) {                                     // 짝: 두 상자 가운데를 잇는 가로선
    const o = best.other, oy = o.y + o.h / 2;
    el("line", { x1: cx(o), y1: oy, x2: best.t, y2: oy }, g);
  }
}
// ---- 끌어 놓기: 다른 틀 안에 놓을 때만 소속이 바뀐다(빈 곳·제 틀 밖은 자리만) ----
async function hwCanvasDrop(d) {
  const before = { __col: clone(S.collection), __canvas: HW.canvas, __off: hwOffsets(), __b: "hw" };
  const r = await hwCanvasPost({ do: "drop", id: d.ids[0], dx: Math.round(d.dx), dy: Math.round(d.dy) });
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); drawHw(); return; }
  hwUndoStack.push(r.changed ? before : { __canvas: before.__canvas, __b: "hw" }); hwRedoStack = [];
  if (r.changed) {
    await load(false);
    colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection)));
    $("colMsg").textContent = r.message + "(Ctrl+Z로 실행 취소)";
  }
  hwCanvasShow(r);
  setStatus(r.changed ? r.message : "저장됨");
}
// ---- 틀: 내용에 맞춤, 정렬 ▾ ----
const hwCanvasFit = (id) => hwCanvasDo({ do: "fit", id }, true, "틀을 내용에 맞췄습니다");
function hwTopSel() {                                 // 고른 상자 중 다른 고른 상자에 실려 가지 않는 것(정렬 대상)
  return hwSel.map((id) => HW.boxes.find((b) => b.id === id)).filter((b) => b && !["part", "wire", "ilink", "link", "slot"].includes(b.kind) && !hwCarried(b.id, hwSel));
}
async function hwAlign(how) {
  if (how === "autoAll") {
    if (!(await hwAsk("그림 전체를 자동 배치로 다시 놓으시겠습니까? 옮겨 둔 자리와 크기가 모두 바뀝니다(실행 취소할 수 있습니다)."))) return;
    hwSel = []; return hwCanvasDo({ do: "auto" }, true, "자동 정렬했습니다");
  }
  const bs = hwTopSel();
  if (how === "autoSel") {
    if (!bs.length) { setStatus("자동 정렬할 상자를 선택하십시오", true); return; }
    return hwCanvasDo({ do: "auto", ids: bs.map((b) => b.id) }, true, "선택한 상자를 자동 정렬했습니다");
  }
  if (bs.length < (how === "spread" ? 3 : 2)) { setStatus(how === "spread" ? "상자를 셋 이상 선택하십시오" : "상자를 둘 이상 선택하십시오", true); return; }
  const move = {}, put = (b, dx, dy) => { if (dx || dy) move[b.id] = { dx, dy }; };
  const L = Math.min(...bs.map((b) => b.x)), R = Math.max(...bs.map((b) => b.x + b.w)), T = Math.min(...bs.map((b) => b.y)), B = Math.max(...bs.map((b) => b.y + b.h));
  if (how === "left") bs.forEach((b) => put(b, L - b.x, 0));
  if (how === "right") bs.forEach((b) => put(b, R - b.x - b.w, 0));
  if (how === "center") bs.forEach((b) => put(b, (L + R) / 2 - b.x - b.w / 2, 0));
  if (how === "top") bs.forEach((b) => put(b, 0, T - b.y));
  if (how === "bottom") bs.forEach((b) => put(b, 0, B - b.y - b.h));
  if (how === "middle") bs.forEach((b) => put(b, 0, (T + B) / 2 - b.y - b.h / 2));
  if (how === "spread") {                             // 가로 같은 간격: 양 끝은 그대로, 사이 상자의 간격을 같게
    const s = bs.slice().sort((a, b) => a.x - b.x), gap = (R - L - s.reduce((n, b) => n + b.w, 0)) / (s.length - 1);
    let x = L;
    for (const b of s) { put(b, x - b.x, 0); x += b.w + gap; }
  }
  if (!Object.keys(move).length) return;
  return hwCanvasDo({ do: "move", move }, true, "정렬했습니다");
}
for (const b of document.querySelectorAll("#colAlignMnu [data-al]")) b.addEventListener("click", () => hwAlign(b.dataset.al));
// ---- 여러 상자 한 번에 삭제(2026-12-02 사용자 점검: 여러 개를 골라도 하나씩만 지울 수 있었다, Delete 가 듣지 않았다) ----
// 기존 '수정'과 '수정2' 모두. 실행 취소 한 번으로 모두 되돌린다. 수집 그룹(집계 장치·틀)은 물은 뒤 지운다
function hwRemoveOps(ids) {
  const ops = [], seen = new Set(), groups = [];
  const top = ids.map((id) => id.split("#")[0]).filter((id, i, a) => a.indexOf(id) === i);
  for (const id of top) {
    const gid = hwGroupOf(id), m = id.match(/\d+$/);
    let op = null;
    if (/^ilink:\d+$/.test(id)) op = { op: "remove_inner_link", index: +m[0] };
    else if (/^note:/.test(id)) op = { op: "remove_note", id: id.slice(5) };
    else if (/\/target:\d+$/.test(id)) op = { op: "remove_target", id: gid, index: +m[0] };
    else if (/\/input:\d+$/.test(id)) op = { op: "remove_group_input", id: gid, index: +m[0] };
    else if (/^office:\d+$/.test(id)) op = { op: "remove_office", index: +m[0] };
    else if (/^upper:\d+$/.test(id)) op = { op: "remove_upper", index: +m[0] };
    else if (/^manual:/.test(id)) op = { op: "remove_group", id: id.slice(7) };
    else if (/\/plc$/.test(id)) op = { op: "set_plc", id: gid, on: false };
    else if (gid && hwGroup(gid) && (/^frame:/.test(id) || /\/collector$/.test(id))) { if (!groups.includes(gid)) groups.push(gid); continue; }
    if (op && !seen.has(JSON.stringify(op))) { seen.add(JSON.stringify(op)); ops.push(op); }
  }
  // 그룹을 지우면 그 안의 것은 함께 없어지므로 따로 지우지 않는다. 순번으로 가리키는 것은 뒤에서부터(앞 것을 지워도 순번이 밀리지 않게)
  const left = ops.filter((o) => !(o.id && groups.includes(o.id) && o.op !== "remove_group"));
  const key = (o) => (o.index == null ? -1 : o.index);
  left.sort((a, b) => (a.op + "|" + (a.id || "")).localeCompare(b.op + "|" + (b.id || "")) || key(b) - key(a));
  return { ops: left, groups };
}
async function hwRemoveMany(ids) {
  const { ops, groups } = hwRemoveOps(ids);
  if (groups.length && !(await hwAsk("수집 그룹 " + groups.length + "개(" + groups.map((g) => hwEqName(hwGroup(g).collector)).join(", ") + ")를 그림에서 삭제하시겠습니까? 실행 취소할 수 있습니다."))) return false;
  const all = ops.concat(groups.map((id) => ({ op: "remove_group", id })));
  if (!all.length) return false;
  if (all.length === 1 && !groups.length) return hwRun(all[0], "삭제했습니다");
  const dlg = board === "hw" && hwInDialog() && $("colDlg").open;
  if (dlg && colDirty() && !(await colSyncSaved())) return false;
  hwClosePop(); hwCloseMini();
  const before = { __col: clone(S.collection), __off: hwOffsets(), __b: board, ...(hwCanvasOn() && HW.canvas ? { __canvas: HW.canvas } : {}) };
  let done = 0;
  for (const op of all) {
    const r = await postJson("/api/collection/edit", op);
    if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); break; }
    done++;
  }
  if (done) { hwUndoStack.push(before); hwRedoStack = []; }
  hwSel = [];
  await load(false);
  await loadHw();
  if (dlg) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); }
  const msg = done + "개를 삭제했습니다";
  setStatus(msg);
  if (dlg) $("colMsg").textContent = msg + "(Ctrl+Z로 실행 취소)";
  return done > 0;
}
