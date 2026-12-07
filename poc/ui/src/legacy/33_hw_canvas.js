// ---- HW 구성도 '수정2'(2026-12-02 사용자 결정, docs/hw_canvas_plan.md) ----
// 기존 '수정' 창을 그대로 쓰되, 상자의 자리를 "자동 배치 + 옮긴 거리"(hw_layout.json) 대신 좌표(hw_canvas.json)로 저장한다.
// 도구는 사람이 시킬 때만 상자를 옮긴다: 상자 하나를 옮겨도 다른 상자·틀은 그대로, 틀은 따라 늘지 않는다('내용에 맞춤'으로 맞춘다).
// 끄는 중 맞춤은 좌우 대칭 하나(든 틀의 가운데, 건너편 상자와 짝). 줄 맞춤은 '정렬 ▾' 명령으로 한다.
// 서버는 POST /api/hw/canvas {figure, do}(layout_server.App.hw_canvas). 위치 조정 방식의 기존 '수정' 단추는 없앴고(2026-12-04 사용자 지시),
// HW 구성도의 '수정' 단추가 이 방식으로 연다(openCollection). 위치 조정만 있는 그림은 처음 열 때 지금 그림을 굳혀 좌표로 만든다(hw_canvas.ensure).
let hwCanvas = false;                                 // 수정 창이 좌표 배치로 열렸는가(HW 구성도면 늘 true, openCollection)
const hwCanvasOn = () => hwCanvas && board === "hw" && $("colDlg").open;
// 고치는 그림: 창에서 고른 그림(hwFig)이 먼저다(2026-12-04: 그림을 바꿔도 지금 그림(HW.mode)을 다시 받아 그림이 바뀌지 않았다)
const hwCanvasFig = () => hwFig || (HW && HW.mode) || undefined;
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
  hwSwapImg("hw");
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
$("colDlg").addEventListener("close", () => { if (hwCanvas) { hwCanvas = false; if (sbOn()) loadHw(); } });
function hwCanvasOpened() {                           // 창을 연 뒤(openCollection 끝): 좌표 배치 전용 단추. 제목은 applyColMode("HW 구성도 수정")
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
// 상자의 '원복 ▾'(위치·크기). '원래 위치로'는 모든 요소에 둔다(2026-12-04 사용자 요청: 옮겨 저장해 둔 통신 표기 띠·범례를 되돌릴 단추가
// 없었다): 상자·틀·구역·메모·범례와 통신 표기 띠·선 손잡이. 지시선은 자리 값이 없어(두 끝 상자를 따라 긋는다) 두지 않는다.
// - 기본 자리(자동 배치 자리. 틀 안의 상자는 틀 안의 자동 자리, 띠·손잡이는 옮긴 거리 0)에 있으면 단추를 두지 않는다(서버가 주는 b.home 이 없다)
// - 창을 연 뒤 옮긴 것: 창을 열 때의 자리로(2026-12-02 사용자 결정, 최근 저장본)
// - 창을 연 뒤 옮기지 않았지만 기본 자리가 아닌 것(예전에 옮겨 저장한 것): 기본 자리로(서버 home). 도면에서 추가한 메모는 자동 배치가
//   없으므로 처음 둔 자리가 기본 자리다(풍선 도움말도 그렇게 적는다)
// 위치만 돌린다. 크기는 '크기 원래대로'(창을 열 때의 크기)가 맡는다. 틀과 함께 옮겨졌을 뿐인 안의 상자는 옮긴 것으로 보지 않고, 틀을 돌리면
// 안의 상자도 함께 돌린다(틀 안에서의 자리는 그대로)
const HW_BACK_TIP = { saved: "최근 저장한 자리로 돌립니다", home: "자동 배치 자리로 돌립니다", placed: "처음 둔 자리로 돌립니다" };
// 틀이 창을 연 뒤 옮겨진 거리 [dx, dy](안의 상자가 함께 옮겨진 거리). 크기만 바꿔 한 변이 그대로인 쪽은 0 이다. 옮기고 크기도 바꿨으면
// 왼쪽·위 변과 오른쪽·아래 변이 옮겨진 거리 가운데 안의 상자가 더 많이 따라간 쪽으로 본다
function hwCanvasCarried(f, saved) {
  const fa = f.ckey && saved.boxes[f.ckey], fc = fa && HW.canvas.boxes[f.ckey];
  if (!fc) return null;
  const kids = HW.boxes.filter((k) => k.frame === f.id && k.ckey && saved.boxes[k.ckey] && HW.canvas.boxes[k.ckey]);
  const pick = (lead, tail, n) => {
    if (Math.abs(lead - tail) < 0.01) return lead;
    if (Math.abs(lead) < 0.01 || Math.abs(tail) < 0.01) return 0;
    const vote = (v) => kids.filter((k) => Math.abs(HW.canvas.boxes[k.ckey][n] - saved.boxes[k.ckey][n] - v) < 0.01).length;
    return vote(tail) > vote(lead) ? tail : lead;
  };
  return [pick(fc.x - fa.x, fc.x + (fc.w || 0) - fa.x - (fa.w || 0), "x"), pick(fc.y - fa.y, fc.y + (fc.h || 0) - fa.y - (fa.h || 0), "y")];
}
function hwCanvasBackActs(id) {
  const b = HW && HW.boxes.find((x) => x.id === id), saved = hwCanvasSnapFig();
  if (!b || !HW.canvas) return [];
  const home = ["원래 위치로", /^note:/.test(id) ? HW_BACK_TIP.placed : HW_BACK_TIP.home, () => hwCanvasDo({ do: "home", ids: [id] })];
  if (b.wkey) {                                      // 통신 표기 띠·선 손잡이: 옮긴 거리(canvas.wires)
    const zero = { dx: 0, dy: 0 }, c = (HW.canvas.wires || {})[b.wkey] || zero, a = saved ? (saved.wires || {})[b.wkey] || zero : c;
    if (!c.dx && !c.dy) return [];
    if (a.dx === c.dx && a.dy === c.dy) return [home];
    return [["원래 위치로", HW_BACK_TIP.saved, () => {
      const next = clone(HW.canvas);
      next.wires = next.wires || {};
      if (a.dx || a.dy) next.wires[b.wkey] = clone(a); else delete next.wires[b.wkey];
      hwCanvasDo({ do: "set", canvas: next });
    }]];
  }
  const c = b.ckey && HW.canvas.boxes[b.ckey], a = c && saved && saved.boxes[b.ckey];
  if (!c) return [];
  let lead = [0, 0];                                 // 든 틀이 창을 연 뒤 옮겨진 거리(가장 가까운 틀)
  if (a) for (const fid of hwAncestors(id)) {
    const f = HW.boxes.find((x) => x.id === fid), m = f && hwCanvasCarried(f, saved);
    if (m) { lead = m; break; }
  }
  // 틀에 딸리지 않은 메모·연결 기기: 틀에 실려 옮겨진 거리(좌표의 hb, 서버 hw_canvas.move)가 창을 연 뒤 늘어난 만큼(2026-12-07)
  const hbOf = (p) => (p && p.hb) || [0, 0];
  if (a && !b.frame) lead = [hbOf(c)[0] - hbOf(a)[0], hbOf(c)[1] - hbOf(a)[1]];
  const far = (v) => Math.abs(v) > 0.01;
  const moved = a && (far(c.x - a.x - lead[0]) || far(c.y - a.y - lead[1]) || JSON.stringify(a.parts || null) !== JSON.stringify(c.parts || null));
  const put = (fields) => () => {
    const next = clone(HW.canvas), p = next.boxes[b.ckey];
    for (const f of fields) { if (f in a) p[f] = clone(a[f]); else delete p[f]; }
    if (fields.includes("x")) {
      p.x = a.x + lead[0]; p.y = a.y + lead[1];
      // 틀: 안의 상자는 틀이 옮겨졌던 만큼 함께 돌린다(틀만 돌아가 안의 상자가 밖에 남았다). 크기만 바꾼 틀의 안의 상자는 그대로 둔다
      const own = b.kind === "frame" || b.kind === "zone" ? hwCanvasCarried(b, saved) : null;
      if (own) for (const k of HW.boxes) {
        const kc = k.ckey && hwAncestors(k.id).has(id) && next.boxes[k.ckey];
        if (kc) { kc.x += lead[0] - own[0]; kc.y += lead[1] - own[1]; }
        // 틀 안에 놓인 메모·연결 기기도 함께 돌린다(실려 간 거리 hb 도 그만큼 고친다)
        const wc = k.ckey && !k.frame && k.within && (k.within === id || hwAncestors(k.within).has(id)) && next.boxes[k.ckey];
        if (wc) {
          const dx = lead[0] - own[0], dy = lead[1] - own[1], hb = [hbOf(wc)[0] + dx, hbOf(wc)[1] + dy];
          wc.x += dx; wc.y += dy;
          if (hb[0] || hb[1]) wc.hb = hb; else delete wc.hb;
        }
      }
    }
    hwCanvasDo({ do: "set", canvas: next });
  };
  const out = [];
  if (b.home) out.push(moved ? ["원래 위치로", HW_BACK_TIP.saved, put(["x", "y", "parts"])] : home);
  if (a && (a.w !== c.w || a.h !== c.h)) out.push(["크기 원래대로", "최근 저장한 크기로 돌립니다", put(["w", "h"])]);
  return out;
}
// ---- 끄는 동안: 선의 예상 경로와 맞춤 ----
// 맞춤은 PPT 처럼 끄는 동안 바로 붙는다(2026-12-03 사용자 요청: 위치 조정은 PPT 처럼 부드럽게). 마우스를 따라가다 기준과 가까워지면 그 자리에
// 붙고(안내선이 보인다), 더 움직이면 떨어진다. 매번 끈 거리(raw)에서 다시 재므로 맞춤이 쌓이지 않는다
function hwCanvasRouteBody(d) {
  d._rq = [d.dx || 0, d.dy || 0];                    // 이 요청을 보낸 때의 자리(돌아온 선 맞춤 값을 그 뒤에 움직인 만큼 고쳐 쓴다)
  const top = HW.boxes.filter((b) => d.ids.includes(b.id) && !hwCarried(b.id, d.ids));
  const tol = top.some(hwHasLine) ? 2 * SNAP_PX / $("hwSvg").getScreenCTM().a : null;
  return { do: "route", ...hwCanvasDelta(hwDragOffsets(d)), ids: d.ids, ...(tol ? { tol } : {}) };
}
function hwCanvasGotRoute(d, r) {                     // 끄는 동안 받은 예상 경로에 실린 선 맞춤 값(이어진 선을 곧게 하는 옮김)
  d.st = r.straight || null;
  d.stAt = d._rq || [0, 0];
  if (d.st && (d.st.x || d.st.y) && hwDrag === d && d.type === "move") {   // 받자마자 붙인다
    const was = d.dx + "," + d.dy, again = d.routeAgain;
    hwCanvasLive(d);
    if (was === d.dx + "," + d.dy) d.routeAgain = again;   // 자리가 그대로면 경로를 다시 묻지 않는다(같은 요청을 되풀이하지 않게)
  }
}
// 맞춤 기준이 될 가까운 상자: 고른 상자(와 실려 가는 것), 그 상자를 품은 틀은 빼고, 테두리 사이가 가까운 순서로 n 개
function hwAncestors(id) {
  const out = new Set();
  let b = HW.boxes.find((x) => x.id === id), n = 0;
  while (b && b.frame && n++ < 8) { out.add(b.frame); b = HW.boxes.find((x) => x.id === b.frame); }
  return out;
}
function hwNearBoxes(r, ids, n = 3) {
  const anc = new Set(ids.flatMap((id) => [...hwAncestors(id)]));
  const gap = (b) => Math.hypot(Math.max(0, b.x - r.x1, r.x0 - (b.x + b.w)), Math.max(0, b.y - r.y1, r.y0 - (b.y + b.h)));
  return HW.boxes.filter((b) => hwSnapRef(b, ids) && !anc.has(b.id) && b.kind !== "phead" && b.kind !== "legend")
    .sort((a, b) => gap(a) - gap(b)).slice(0, n);
}
// 선이 이어지는 상자: 통신 선·집계 사슬이 닿는 설비·기기와 그것을 품은 틀, 요소 잇는 선·지시선(inner_links)이 걸린 상자.
// 글 상자·데이터 목록·구역·범례·선 없는 메모는 아니다(그 안을 지나가는 선에 맞추지 않는다)
const HW_LINE_KINDS = new Set(["upper", "device", "collector", "plc", "target", "input", "office", "zdev", "frame"]);
function hwHasLine(b) {
  if (b.kind === "frame" && b.id.startsWith("pframe:")) return HW.boxes.some((x) => x.frame === b.id && HW_LINE_KINDS.has(x.kind));
  if (HW_LINE_KINDS.has(b.kind) || /^manual:/.test(b.id)) return true;
  return !!b.key && (S.collection.inner_links || []).some((l) => l.fig === HW.mode && (l.from === b.key || l.to === b.key));
}
function hwGuideLayer() {
  hwClearGuides();
  const sv = $("hwSvg"), u = 1 / sv.getScreenCTM().a;
  return [el("g", { id: "hwGuides", stroke: "#2e75b6", "stroke-width": 1.5 * u, "stroke-dasharray": 6 * u + " " + 4 * u, "pointer-events": "none" }, sv), u];
}
// 맞춤(docs/hw_canvas_plan.md 4.6). 끄는 상자에 선이 이어져 있으면 그 선을 먼저 본다:
// ⓪ 이어진 선: 상자에 닿은 선을 곧게 하는 자리(가까운 선의 꺾이는 점·끝, 서버 straight_snap, 화면 32픽셀 이내)가 있으면 그 방향은 그것을 쓴다
//    (2026-12-03 사용자 지시: 지시선이 있으면 그것을 기준으로 가까운 곳의 지시선에 맞춘다. 선이 없는 상자는 하지 않는다)
// ① 좌우 대칭: 끄는 상자의 가로 가운데를 든 틀의 가운데(틀 밖이면 맨 아래 상위 시스템 가운데)에, 또는 같은 틀의 다른 상자와 축을 사이에 둔
//    짝 자리(같은 높이)에. 이미지가 있는 상자는 이미지 가운데로 잰다
// ② 가까운 상자: 가장 가까운 상자(셋까지)의 왼쪽·가운데·오른쪽, 위·가운데·아래와 거의 같으면 그 줄에(2026-12-03 사용자 요청)
// ①·②는 화면 16픽셀 이내, 가로·세로를 따로 맞추고 더 가까운 것을 쓴다
function hwCanvasApply(d, mv, thr, st, stAt) {
  const top = mv.filter((b) => !hwCarried(b.id, d.ids) && b.kind !== "part").map(hwVis);   // 보이는 범위로 잰다(그리지 않는 틀의 여백 빼기, 2026-12-04)
  const raw = d.raw || [d.dx || 0, d.dy || 0];
  d.adj = { x: 0, y: 0 };
  if (!top.length) { hwMoveTo(d); return; }
  const cx = (b) => { const p = HW.boxes.find((x) => x.id === b.id + "#pic"); const r = p || b; return r.x + r.w / 2; };
  const x0 = Math.min(...top.map((b) => b.x)) + raw[0], x1 = Math.max(...top.map((b) => b.x + b.w)) + raw[0];
  const y0 = Math.min(...top.map((b) => b.y)) + raw[1], y1 = Math.max(...top.map((b) => b.y + b.h)) + raw[1];
  const c = (top.length === 1 ? cx(top[0]) : (x0 - raw[0] + x1 - raw[0]) / 2) + raw[0];
  const fid = top.every((b) => b.frame === top[0].frame) ? top[0].frame : null;
  const host = fid && HW.boxes.find((b) => b.id === fid);
  const ups = HW.boxes.filter((b) => /^upper:\d+$/.test(b.id));
  const axisBox = host || (ups.length ? ups.reduce((a, b) => (b.y > a.y ? b : a)) : null);
  const line = st && top.some(hwHasLine) ? st : {}, at = stAt || raw;
  // 선 맞춤 값은 요청한 자리 기준이므로 그 뒤에 움직인 만큼 뺀다(요청 자리 + d = 맞출 자리)
  const lx = line.x ? line.x.d + at[0] - raw[0] : null, ly = line.y ? line.y.d + at[1] - raw[1] : null;
  let bx = lx != null && Math.abs(lx) <= 2 * thr ? { d: lx, why: "line", fixed: true } : null;
  let by = ly != null && Math.abs(ly) <= 2 * thr ? { d: ly, why: "line", fixed: true } : null;
  const offerX = (dd, lim, why, extra) => { if (!(bx && bx.fixed) && Math.abs(dd) <= lim && (!bx || Math.abs(dd) < Math.abs(bx.d))) bx = { d: dd, why, ...extra }; };
  const offerY = (dd, lim, why, extra) => { if (!(by && by.fixed) && Math.abs(dd) <= lim && (!by || Math.abs(dd) < Math.abs(by.d))) by = { d: dd, why, ...extra }; };
  if (axisBox) {
    const A = axisBox.x + axisBox.w / 2;
    offerX(A - c, thr, "axis", { A });
    if (top.length === 1) {
      for (const s of HW.boxes) {                   // 같은 틀(또는 둘 다 틀 밖)의 다른 상자와 짝
        if (s.id === top[0].id || s.frame !== top[0].frame || !hwSnapRef(s, d.ids) || s.kind === "phead" || s.kind !== top[0].kind && !(s.kind in { office: 1, input: 1, target: 1, zdev: 1 })) continue;
        const before = bx;
        offerX(2 * A - cx(s) - c, thr, "pair", { A, other: s });
        if (bx !== before && Math.abs(s.y - y0) <= thr) offerY(s.y - y0, thr, "pair", { other: s });
      }
    }
  }
  for (const s of hwNearBoxes({ x0, y0, x1, y1 }, d.ids)) {   // 가까운 상자의 가장자리·가운데
    for (const [a, b] of [[x0, s.x], [(x0 + x1) / 2, s.x + s.w / 2], [x1, s.x + s.w]]) offerX(b - a, thr, "edge", { at: b, other: s });
    for (const [a, b] of [[y0, s.y], [(y0 + y1) / 2, s.y + s.h / 2], [y1, s.y + s.h]]) offerY(b - a, thr, "edge", { at: b, other: s });
  }
  d.adj = { x: bx ? bx.d : 0, y: by ? by.d : 0 };
  hwMoveTo(d);
  d.snapped = !!(bx || by);
  hwClearGuides();
  if (!d.snapped) return;
  const [g] = hwGuideLayer();
  const ny0 = y0 + (by ? by.d : 0), ny1 = y1 + (by ? by.d : 0), nx0 = x0 + (bx ? bx.d : 0), nx1 = x1 + (bx ? bx.d : 0);
  if (bx && bx.A != null) {                          // 대칭 축과 짝
    el("line", { x1: bx.A, y1: Math.min(axisBox.y, ny0), x2: bx.A, y2: Math.max(axisBox.y + axisBox.h, ny1) }, g);
    if (bx.other) { const o = bx.other, oy = o.y + o.h / 2; el("line", { x1: cx(o), y1: oy, x2: c + bx.d, y2: oy }, g); }
  } else if (bx && bx.other) {                       // 맞춘 세로줄: 두 상자 사이
    const o = bx.other;
    el("line", { x1: bx.at, y1: Math.min(ny0, o.y), x2: bx.at, y2: Math.max(ny1, o.y + o.h) }, g);
  }
  if (by && by.other) {                              // 맞춘 가로줄
    const o = by.other;
    el("line", { x1: Math.min(nx0, o.x), y1: by.at, x2: Math.max(nx1, o.x + o.w), y2: by.at }, g);
  }
  // 이어진 선으로 맞춘 방향은 안내선 대신 선의 예상 경로(파란 선)가 곧게 펴진 모습으로 보인다(hwRouteSoon)
}
function hwCanvasLive(d) {                            // 끄는 동안(pointermove): 그 자리에서 바로 맞춘다. 선 손잡이는 이어진 선에 맞춘다(hwWireSnap)
  const mv = HW.boxes.filter((b) => d.ids.includes(b.id));
  if (mv.length === 1 && mv[0].kind === "wire") { hwWireSnap(d, mv[0], SNAP_PX / $("hwSvg").getScreenCTM().a); return; }
  if (!mv.length || mv.some((b) => b.kind === "wire")) { d.adj = { x: 0, y: 0 }; hwMoveTo(d); return; }
  hwCanvasApply(d, mv, SNAP_PX / $("hwSvg").getScreenCTM().a, d.st, d.stAt);
}
// 선 손잡이 맞춤(2026-12-03 사용자 요청: 다음 줄로 내려가는 선을 좌우로 옮길 때 그 아래로 이어지는 지시선과 곧게 맞도록, PPT 처럼 끄는 동안
// 바로 붙는다). 맞출 자리는 손잡이 마디의 두 끝에서 이어지는 같은 방향 마디(서버 hw_diagram.wire_snaps, b.snap). 화면 16픽셀 이내
function hwWireSnap(d, b, thr) {
  const vert = b.axis === "x", raw = d.raw || [d.dx || 0, d.dy || 0];
  const own = vert ? b.x + b.w / 2 : b.y + b.h / 2, now = own + (vert ? raw[0] : raw[1]);
  const hit = nearest([now], b.snap || [], thr);
  d.adj = hit ? (vert ? { x: hit.d, y: 0 } : { x: 0, y: hit.d }) : { x: 0, y: 0 };
  hwMoveTo(d);
  d.snapped = !!hit;
  hwClearGuides();
  if (!hit) return;
  const [g, u] = hwGuideLayer();                     // 맞춘 줄: 손잡이 마디를 따라 조금 더 길게
  if (vert) el("line", { x1: hit.at, y1: b.y - 40 * u, x2: hit.at, y2: b.y + b.h + 40 * u }, g);
  else el("line", { x1: b.x - 40 * u, y1: hit.at, x2: b.x + b.w + 40 * u, y2: hit.at }, g);
}
async function hwCanvasSnap(d, mv, thr) {             // 한 번 맞추기(선 맞춤 값을 먼저 물어 본다. 점검·누른 채 멈춤에서 쓴다)
  const top = mv.filter((b) => !hwCarried(b.id, d.ids) && b.kind !== "part");
  if (!top.length) return;
  let st = null;
  if (top.some(hwHasLine)) {
    const at0 = (d.dx || 0) + "," + (d.dy || 0);
    const rr = await hwCanvasPost({ ...hwCanvasRouteBody(d), tol: thr * 2 });
    if (hwDrag !== d || at0 !== (d.dx || 0) + "," + (d.dy || 0)) return;   // 그사이 놓았거나 움직였다
    st = (rr.ok && rr.straight) || null;
  }
  d.raw = d.raw || [d.dx || 0, d.dy || 0];
  hwCanvasApply(d, mv, thr, st, [d.dx || 0, d.dy || 0]);
}
// 크기 맞춤(2026-12-03 사용자 요청): 크기를 바꾸는 동안 가장 가까운 상자(셋까지)의 너비·높이, 또는 오른쪽·아래 가장자리와 화면 16픽셀 이내가 되면
// 바로 그 값에 붙고, 더 움직이면 떨어진다(PPT 처럼). 끈 크기에서 매번 다시 잰다
function hwSizeShow(d) {
  const e = $("hwSvg").querySelector('.hb[data-hw="' + d.id + '"]');
  if (e) { e.setAttribute("width", d.w); e.setAttribute("height", d.h); }
}
function hwCanvasSizeSnap(d) {
  if (hwDrag !== d || d.type !== "fsize") return;
  hwClearGuides();
  const b = HW.boxes.find((x) => x.id === d.id);
  if (!b) return;
  const thr = SNAP_PX / $("hwSvg").getScreenCTM().a, r = { x0: b.x, y0: b.y, x1: b.x + d.w, y1: b.y + d.h };
  const near = hwNearBoxes(r, [d.id].concat(HW.boxes.filter((x) => hwCarried(x.id, [d.id])).map((x) => x.id)));
  let bw = null, bh = null;
  for (const s of near) {
    if (d.dir !== "s") for (const [w, why] of [[s.w, "size"], [s.x + s.w - b.x, "edge"]]) if (w > 0 && Math.abs(w - d.w) <= thr && (!bw || Math.abs(w - d.w) < Math.abs(bw.w - d.w))) bw = { w, why, s };
    if (d.dir !== "e") for (const [h, why] of [[s.h, "size"], [s.y + s.h - b.y, "edge"]]) if (h > 0 && Math.abs(h - d.h) <= thr && (!bh || Math.abs(h - d.h) < Math.abs(bh.h - d.h))) bh = { h, why, s };
  }
  if (!bw && !bh) return;
  if (bw) d.w = bw.w;
  if (bh) d.h = bh.h;
  d.snapped = true;
  d.dx = d.w - d.w0; d.dy = d.h - d.h0;
  hwSizeShow(d);
  const [g, u] = hwGuideLayer();
  const mark = (m) => {                              // 맞춘 상대: 같은 크기면 그 상자 테두리, 가장자리면 그 줄
    const s = m.s;
    if (m.why === "size") el("rect", { x: s.x, y: s.y, width: s.w, height: s.h, fill: "none" }, g);
    else if ("w" in m) el("line", { x1: s.x + s.w, y1: Math.min(b.y, s.y) - 6 * u, x2: s.x + s.w, y2: Math.max(b.y + d.h, s.y + s.h) + 6 * u }, g);
    else el("line", { x1: Math.min(b.x, s.x) - 6 * u, y1: s.y + s.h, x2: Math.max(b.x + d.w, s.x + s.w) + 6 * u, y2: s.y + s.h }, g);
  };
  if (bw) mark(bw);
  if (bh && (!bw || bh.s !== bw.s || bh.why !== bw.why)) mark(bh);
}
// ---- 끌어 놓기: 다른 틀 안에 놓을 때만 소속이 바뀐다(빈 곳·제 틀 밖은 자리만) ----
async function hwCanvasDrop(d, many) {               // many: 함께 끈 것 가운데 연결 기기(그룹째 끌어 놓기, 2026-12-07). 옮길 것은 끈 것 전체다
  const before = { __col: clone(S.collection), __canvas: HW.canvas, __off: hwOffsets(), __b: "hw" };
  const r = await hwCanvasPost(many ? { do: "drop", ids: many, dx: Math.round(d.dx), dy: Math.round(d.dy), ...hwCanvasDelta(hwDragOffsets(d)) }
    : { do: "drop", id: d.ids[0], dx: Math.round(d.dx), dy: Math.round(d.dy) });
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
// ---- 복제(2026-12-07 사용자 목표: 외곽선 + 메모 + 그룹으로 꾸민 태블릿 상자를 공정 틀마다 놓는다. 하나를 꾸민 뒤 복제해 끌어 놓는다) ----
// 고른 연결 기기·메모를 하나씩 더 만든다(외곽선·크기·글·형태·그룹을 그대로, 오른쪽 아래로 조금 옮긴 자리). 복제한 것을 고른 채로 둔다
const HW_COPY_STEP = 40;
function hwCopyKeys(ids) {                            // 복제할 수 있는 선택이면 그 열쇠(연결 기기·메모만), 아니면 null
  const base = [...new Set(ids.map((id) => id.split("#")[0]))];
  const bs = base.map((id) => HW.boxes.find((b) => b.id === id));
  if (!bs.length || bs.some((b) => !b || !b.key || !/^(office|note):/.test(b.key))) return null;
  return bs.map((b) => b.key);
}
async function hwCanvasCopy(ids) {
  const keys = hwCopyKeys(ids);
  if (!keys) return false;
  if (colDirty() && !(await colSyncSaved())) return false;
  hwClosePop(); hwCloseMini();
  const before = { __col: clone(S.collection), __canvas: HW.canvas, __off: hwOffsets(), __b: "hw" };
  const r = await hwCanvasPost({ do: "copy", keys, dx: HW_COPY_STEP, dy: HW_COPY_STEP });
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); if (!r.offline) notice(errorText(r)); return false; }
  hwUndoStack.push(before); hwRedoStack = [];
  await load(false);
  colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection)));
  hwSel = r.made || [];
  hwCanvasShow(r);
  $("colMsg").textContent = r.message + "(Ctrl+Z로 실행 취소)";
  setStatus(r.message);
  return true;
}
// ---- 공정 틀에 연결 기기 추가(2026-12-07 사용자 결정: 태블릿을 넣는 방식을 연결 기기 하나로 통일한다. 전에는 "입력 장치 추가"가 집계 장치 칸에
// 기기를 둔 사람 입력 그룹을 만들어, 같은 태블릿을 두 방식으로 넣게 되었다). 후보는 왼쪽 연결 기기 "추가…"와 같다 ----
async function hwAddOfficeAt(space, rect) {
  const col = readColForm(), placed = (id) => (col.office || []).some((k) => masterRef(officeBase(k)) === id);
  const items = S.equipment.map((e) => {
    const q = placed(e.id) ? hwQtyLeft(e.id, col) : null;
    return { value: e.id, label: eqLabel(e), img: e.has_image ? imgUrl["eq/" + e.id] : null, note: q ? (q.left ? q.left + "대 남음" : "남은 수량 없음") : "",
      off: q && !q.left ? "기준정보 수량을 모두 놓았습니다" : "" };
  });
  for (const f of OFFICE_FREE) if (!masterRef(f)) items.push({ value: f, label: f, note: "기준정보 밖" });
  const v = await hwPickList(rect, "연결 기기 선택", items, "기준정보에 없는 기기 직접 입력", "'" + space + "' 틀 안에 놓습니다.");
  if (!v) return false;
  if (!(await hwRun({ op: "add_office", ref: v, space }, hwEqName(v) + "을(를) '" + space + "' 틀에 놓았습니다"))) return false;
  const id = "office:" + (S.collection.office.length - 1);   // 더한 것은 끝에 있다
  if (HW.boxes.some((b) => b.id === id)) { hwSel = [id]; drawHw(); }
  return true;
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
  if (["front", "back", "forward", "backward"].includes(how)) {   // 앞뒤 순서(2026-12-03 사용자 요청): 겹친 상자 중 어느 것을 위에 그릴지
    const ids = bs.map((b) => b.id).concat(hwSel.filter((id) => /^ilink:\d+$/.test(id)));   // 지시선도 상자와 함께 앞뒤를 정한다(2026-12-03)
    if (!ids.length) { setStatus("순서를 바꿀 상자나 지시선을 선택하십시오", true); return; }
    return hwCanvasDo({ do: "order", ids, how }, true, "순서를 바꿨습니다");
  }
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
    else if (/^uline:\d+$/.test(id)) op = { op: "set_upper_line", fig: HW.mode, index: +m[0], hide: true };   // 상위 시스템 사이 기본 선은 숨긴다(2026-12-07)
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
  if (groups.length && !(await hwAsk("수집 그룹 " + groups.length + "개(" + groups.map((g) => groupName(hwGroup(g))).join(", ") + ")를 그림에서 삭제하시겠습니까? 실행 취소할 수 있습니다."))) return false;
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
  if (dlg) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); }   // 창의 구성은 그림을 받기 전에 맞춘다(hwRun 과 같은 까닭, 2026-12-04)
  await loadHw();
  const msg = done + "개를 삭제했습니다";
  setStatus(msg);
  if (dlg) $("colMsg").textContent = msg + "(Ctrl+Z로 실행 취소)";
  return done > 0;
}
