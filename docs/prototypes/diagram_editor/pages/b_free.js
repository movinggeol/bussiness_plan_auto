// 나안 · 자유 배치와 선 잇기(원래 b_free.html 의 인라인 스크립트). 함께 묶는 순서: shared.js, 이 파일
"use strict";
/* 나안: 발표 자료를 만들 때처럼 요소를 아무 곳에나 놓고, 선을 직접 이어 구성을 만든다.
   누가 집계 장치이고 무엇이 대상 설비인지는 이은 선으로 판단한다(맨 아래 상위 시스템과 이은 설비 = 집계 장치,
   집계 장치나 그 PLC 와 이은 설비 = 대상 설비, 다른 상위 시스템과 이은 설비 = 사무실 기기·입력 장치).
   자유 배치 자료(P.extra.free)가 원본이고, 다른 시안과 같은 구성 자료(P.S)는 여기서 계산한다. */
const O = P.ops;
const INPUT_HINT = /태블릿|스캐너|POP|키오스크/;
let sel = null;             // "n:<요소>" | "e:<선>" | "it:<도면 위 설비>"
let connectFrom = null;     // 선 잇기: 먼저 고른 요소("n:.." 또는 "it:..")
let hover = null;           // 마우스가 올라간 요소(선 잇는 점을 보인다)
let armed = null;           // 놓으려고 고른 것: {kind: "eq", ref} | {kind: "upper"} | {kind: "plc"} | {kind: "note"}
let guides = [];            // 끄는 동안의 맞춤 선
const F = () => P.extra.free;
const newId = () => "n" + (P.S.seq++);

// ---------------------------------------------------------------- 자유 배치 자료
function initialFree() {
  const cx = 935;
  return { nodes: [{ id: "u1", type: "upper", name: "AI Server", x: cx, y: 110, data: [] }, { id: "u2", type: "upper", name: "MES", x: cx, y: 252, data: [] }, { id: "u3", type: "upper", name: "Edge PC", x: cx, y: 394, data: [] }],
    edges: [{ id: "e1", a: "u1", b: "u2", label: "" }, { id: "e2", a: "u2", b: "u3", label: "" }] };
}
/** 구성 자료(S)를 양식 자리에 놓은 자유 배치 자료로 바꾼다(예시 채우기, 양식대로 정렬). keep: 그대로 둘 요소(선이 없는 설비 등) */
function fromState(S, keep) {
  const geo = P.layoutHW(S, { noOffsets: true }), box = (id) => geo.boxes.find((b) => b.id === id), c = (b) => ({ x: Math.round(b.x + b.w / 2), y: Math.round(b.y + b.h / 2) });
  const nodes = [], edges = [];
  let k = 0;
  const edge = (a, b, label) => edges.push({ id: "e" + (++k), a, b, label: label || "" });
  S.upper.forEach((u, i) => { nodes.push(Object.assign({ id: u.id, type: "upper", name: u.name, data: [] }, c(box("upper:" + u.id)))); if (i) edge(S.upper[i - 1].id, u.id, ""); });
  const bottom = S.upper[S.upper.length - 1], src = P.officeSource(geo.boxes.filter((b) => b.kind === "upper"));
  S.groups.forEach((g) => {
    const nid = g.id.slice(1);
    nodes.push(Object.assign({ id: nid, type: "device", ref: g.collector, data: g.data.slice() }, c(box("col:" + g.id))));
    if (bottom) edge(bottom.id, nid, S.upperLink);
    let from = nid;
    if (g.plc) { const pid = "c" + nid; nodes.push(Object.assign({ id: pid, type: "plc", data: [] }, c(box("plc:" + g.id)))); edge(nid, pid, g.port); from = pid; }
    g.targets.forEach((t, i) => { const tid = "t" + nid + "_" + i; nodes.push(Object.assign({ id: tid, type: "device", ref: t, data: [] }, c(box("t:" + g.id + ":" + i)))); edge(from, tid, ""); });
  });
  S.inputs.forEach((x) => { const b = box("in:" + x.id), n = Object.assign({ id: x.id, type: "device", ref: x.ref, input: true, title: x.title, data: x.data.slice() }, c(b)); n.x = Math.round(b.x + 550); nodes.push(n); if (src) edge(src.uid, x.id, S.officeLink); });
  S.office.forEach((x) => { nodes.push(Object.assign({ id: x.id, type: "device", ref: x.ref, input: false, data: [] }, c(box("of:" + x.id)))); if (src) edge(src.uid, x.id, S.officeLink); });
  S.notes.forEach((n) => nodes.push(Object.assign({ id: n.id, type: "note", name: n.text, data: [] }, c(box("note:" + n.id)))));
  (keep || []).forEach((n) => nodes.push(n));
  return { nodes, edges };
}
const SIZE = { upper: [480, 96], plc: [498, 150], target: [526, 230], loose: [526, 230], input: [1100, 230], office: [300, 210], note: [340, 112] };
function boxOf(n, role) {
  let w, h;
  if (role === "collector") { w = 498; h = 54 + Math.max(220, n.data.length * 31 + 20) + 12; }
  else { [w, h] = SIZE[role] || SIZE.loose; if (role === "input") h = Math.max(230, n.data.length * 31 + 70); }
  return { x: n.x - w / 2, y: n.y - h / 2, w, h };
}
/** 이은 선으로 역할과 구성을 판단한다. */
function derive() {
  const f = F(), node = (id) => f.nodes.find((n) => n.id === id);
  const adj = (id) => f.edges.filter((e) => e.a === id || e.b === id).map((e) => ({ e, o: node(e.a === id ? e.b : e.a) })).filter((a) => a.o);
  const uppers = f.nodes.filter((n) => n.type === "upper").sort((p, q) => p.y - q.y), bottom = uppers[uppers.length - 1] || null;
  const devices = f.nodes.filter((n) => n.type === "device"), roles = {}, groupOf = {};
  f.nodes.forEach((n) => { roles[n.id] = n.type === "device" ? "loose" : n.type; });
  const collectors = devices.filter((d) => bottom && adj(d.id).some((a) => a.o === bottom)).sort((p, q) => p.x - q.x || p.y - q.y);
  collectors.forEach((cnode) => { roles[cnode.id] = "collector"; });
  let upperLink = null, officeLink = null;
  const groups = collectors.map((cnode) => {
    const up = adj(cnode.id).find((a) => a.o === bottom), plc = adj(cnode.id).find((a) => a.o.type === "plc");
    if (upperLink == null) upperLink = up.e.label;
    const seen = new Set(), targets = [];
    adj(cnode.id).concat(plc ? adj(plc.o.id) : []).forEach((a) => { if (a.o.type === "device" && roles[a.o.id] !== "collector" && !seen.has(a.o.id)) { seen.add(a.o.id); roles[a.o.id] = "target"; groupOf[a.o.id] = "g" + cnode.id; targets.push(a.o); } });
    targets.sort((p, q) => p.y - q.y || p.x - q.x);
    groupOf[cnode.id] = "g" + cnode.id;
    if (plc) groupOf[plc.o.id] = "g" + cnode.id;
    return { id: "g" + cnode.id, collector: cnode.ref, targets: [...new Set(targets.map((t) => t.ref))], plc: !!plc, port: plc ? plc.e.label : "", data: cnode.data.slice(), _targets: targets.map((t) => t.id), _plc: plc ? plc.o.id : null, _node: cnode.id };
  });
  const inputs = [], office = [];
  devices.forEach((d) => {
    if (roles[d.id] !== "loose") return;
    const up = adj(d.id).find((a) => a.o.type === "upper");
    if (!up) return;
    if (officeLink == null) officeLink = up.e.label;
    if (d.input) { roles[d.id] = "input"; inputs.push({ id: d.id, ref: d.ref, title: d.title || "", data: d.data.slice() }); }
    else { roles[d.id] = "office"; office.push({ id: d.id, ref: d.ref }); }
  });
  office.sort((p, q) => node(p.id).y - node(q.id).y);
  return { roles, groupOf, groups, inputs, office, bottom, upper: uppers.map((u) => ({ id: u.id, name: u.name })), upperLink, officeLink,
    notes: f.nodes.filter((n) => n.type === "note").map((n) => ({ id: n.id, text: n.name })) };
}
/** 자유 배치 자료에서 구성 자료(P.S)를 다시 계산한다. 도면 위 설비(S.plan)는 그대로 둔다. */
function sync(S) {
  S = S || P.S;
  const D = derive();
  S.upper = D.upper;
  S.groups = D.groups.map((g) => ({ id: g.id, collector: g.collector, targets: g.targets, plc: g.plc, port: g.port, data: g.data }));
  S.inputs = D.inputs; S.office = D.office; S.notes = D.notes;
  if (D.upperLink != null) S.upperLink = D.upperLink;
  if (D.officeLink != null) S.officeLink = D.officeLink;
  S.hwOff = {};
  S.plan.items.forEach((it) => { if (it.group && !S.groups.some((g) => g.id === it.group)) it.group = ""; });
  return D;
}
/** 자유 배치 자료를 고친다(고친 뒤 구성 자료를 다시 계산한다). */
const change = (fn) => P.change((S) => { if (fn(F(), S) === false) return false; sync(S); });
// ---------------------------------------------------------------- 그리기
const center = (b) => [b.x + b.w / 2, b.y + b.h / 2];
function route(kind, a, b) {
  const [ax, ay] = center(a), [bx, by] = center(b);
  if (kind === "bus") { const my = b.y - 76 > a.y + a.h + 16 ? b.y - 76 : (a.y + a.h + b.y) / 2; return ax === bx ? [[ax, a.y + a.h], [bx, b.y]] : [[ax, a.y + a.h], [ax, my], [bx, my], [bx, b.y]]; }
  if (kind === "net") {
    if (b.x > a.x + a.w + 60) return [[a.x + a.w, ay], [b.x - 80, ay], [b.x - 80, by], [b.x, by]];
    if (b.x + b.w < a.x - 60) return [[a.x, ay], [b.x + b.w + 80, ay], [b.x + b.w + 80, by], [b.x + b.w, by]];
    const x = Math.max(a.x + a.w, b.x + b.w) + 120;
    return [[a.x + a.w, ay], [x, ay], [x, by], [b.x + b.w, by]];
  }
  if (Math.abs(by - ay) >= Math.abs(bx - ax) * 0.6) {
    const [t, u] = ay <= by ? [a, b] : [b, a], tx = t.x + t.w / 2, ux = u.x + u.w / 2, my = (t.y + t.h + u.y) / 2;
    return tx === ux ? [[tx, t.y + t.h], [ux, u.y]] : [[tx, t.y + t.h], [tx, my], [ux, my], [ux, u.y]];
  }
  const [l, r] = ax <= bx ? [a, b] : [b, a], ly = l.y + l.h / 2, ry = r.y + r.h / 2, mx = (l.x + l.w + r.x) / 2;
  return ly === ry ? [[l.x + l.w, ly], [r.x, ry]] : [[l.x + l.w, ly], [mx, ly], [mx, ry], [r.x, ry]];
}
function geoFree() {
  const f = F(), D = derive(), C = P.COLORS, boxes = [], lines = [], labels = [], bx = {};
  f.nodes.forEach((n) => { bx[n.id] = boxOf(n, D.roles[n.id]); });
  const inside = [];
  D.groups.forEach((g) => {                                 // 집계 장치와 그 PLC 를 감싸는 묶음 상자
    const c = bx[g._node], p = g._plc ? bx[g._plc] : null;
    const x0 = Math.min(c.x, p ? p.x : c.x) - 14, y0 = Math.min(c.y, p ? p.y : c.y) - 14, x1 = Math.max(c.x + c.w, p ? p.x + p.w : 0) + 14, y1 = Math.max(c.y + c.h, p ? p.y + p.h : 0) + 14;
    boxes.push({ id: "w:" + g._node, kind: "wrap", x: x0, y: y0, w: x1 - x0, h: y1 - y0, color: P.kindOf(g.collector), gid: g.id, node: g._node });
  });
  f.nodes.forEach((n) => {
    const r = D.roles[n.id], b = Object.assign({ id: "n:" + n.id, node: n.id, role: r }, bx[n.id]);
    if (r === "upper") Object.assign(b, { kind: "upper", name: n.name, uid: n.id });
    else if (r === "note") Object.assign(b, { kind: "note", text: n.name, nid: n.id });
    else if (r === "plc") Object.assign(b, { kind: "plc", free: true, gid: D.groupOf[n.id] || "", port: "" });
    else if (r === "collector") Object.assign(b, { kind: "collector", ref: n.ref, lines: n.data, body: b.h - 66, gid: "g" + n.id });
    else if (r === "input") Object.assign(b, { kind: "input", ref: n.ref, title: n.title || "", lines: n.data, iid: n.id, color: P.kindOf(n.ref) });
    else if (r === "office") Object.assign(b, { kind: "office", ref: n.ref, oid: n.id, color: P.kindOf(n.ref) });
    else Object.assign(b, { kind: "target", ref: n.ref, gid: D.groupOf[n.id] || "", color: P.kindOf(n.ref) });
    boxes.push(b);
    if (["collector", "plc", "target", "input"].includes(r)) inside.push(b);
  });
  const fr = { id: "frame", kind: "frame", x: 0, y: 0, w: 0, h: 0, hidden: !inside.length };
  if (inside.length) {
    const x0 = Math.min(...inside.map((b) => b.x)) - 54, y0 = Math.min(...inside.map((b) => b.y)) - 68, x1 = Math.max(...inside.map((b) => b.x + b.w)) + 54, y1 = Math.max(...inside.map((b) => b.y + b.h)) + 50;
    Object.assign(fr, { x: x0, y: y0, w: x1 - x0, h: y1 - y0 });
  }
  boxes.unshift(fr);
  boxes.push({ id: "legend", kind: "legend", x: P.W - 70 - 520, y: 50, w: 520, h: 70 });
  const shown = {};
  f.edges.forEach((e) => {
    const a = f.nodes.find((n) => n.id === e.a), b = f.nodes.find((n) => n.id === e.b);
    if (!a || !b) return;
    const ra = D.roles[a.id], rb = D.roles[b.id];
    const [u, d] = a.type === "upper" && b.type !== "upper" ? [a, b] : b.type === "upper" && a.type !== "upper" ? [b, a] : [null, null];
    let kind = "wire", color = C.wire, dash = "", round = false, dots = null;
    if (u && D.roles[d.id] === "collector" && u === D.bottom) { kind = "bus"; color = C.new; dash = "18 10"; }
    else if (u && d.type === "device") { kind = "net"; color = C.net; dash = "4 10"; round = true; }
    else if (ra === "upper" && rb === "upper") color = "#7F7F7F";
    let pts = kind === "wire" ? route("wire", bx[a.id], bx[b.id]) : route(kind, bx[u.id], bx[d.id]);
    if (kind === "net" && D.roles[d.id] === "input" && !fr.hidden) {
      const ub = bx[u.id], db = bx[d.id], x = Math.max(fr.x + fr.w + 80, ub.x + ub.w + 120), uy = ub.y + ub.h / 2, dy = db.y + db.h / 2;
      pts = [[ub.x + ub.w, uy], [x, uy], [x, dy], [db.x + db.w, dy]];
    }
    const plcEnd = kind === "wire" && (ra === "plc" || rb === "plc") ? bx[ra === "plc" ? a.id : b.id] : null;
    const last = pts[pts.length - 1];
    const intoPlc = plcEnd && last[1] === plcEnd.y && last[0] === plcEnd.x + plcEnd.w / 2;
    if (intoPlc) pts = pts.concat([[last[0], plcEnd.y + 44]]);
    if (kind === "bus") dots = [pts[pts.length - 1]];
    if (kind === "net") dots = [pts[pts.length - 2]];
    lines.push({ pts, color, dash, round, dots, eid: "e:" + e.id, sel: sel === "e:" + e.id });
    if (kind !== "wire" && (e.label || sel === "e:" + e.id)) {   // 집계 선·사무실 선: 상위 시스템에서 나오는 첫 구간에 한 번만
      if (!shown[kind] || sel === "e:" + e.id) {
        shown[kind] = true;
        const w = P.textW(e.label || "선 표기", 28) + 44;
        labels.push({ id: "el:" + e.id, kind: "link", text: e.label, x: kind === "bus" ? pts[0][0] + 26 : pts[1][0] > pts[0][0] ? pts[0][0] + 60 : pts[0][0] - 60 - w, y: kind === "bus" ? pts[0][1] + 14 : pts[0][1] - 58 });
      }
    } else if (intoPlc && (e.label || sel === "e:" + e.id)) {   // 집계 장치와 PLC 사이: PLC 위 오른쪽(양식의 통신 방식 자리)
      labels.push({ id: "el:" + e.id, kind: "link", text: e.label, x: plcEnd.x + plcEnd.w / 2 + 18, y: plcEnd.y - 2 });
    } else if (e.label || sel === "e:" + e.id) {            // 그 밖의 선: 가장 긴 구간의 가운데
      let best = 0, bl = -1;
      for (let i = 0; i + 1 < pts.length; i++) { const l = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]); if (l > bl) { bl = l; best = i; } }
      const p = pts[best], q = pts[best + 1], w = P.textW(e.label || "선 표기", 28) + 44, vertical = p[0] === q[0];
      labels.push({ id: "el:" + e.id, kind: "link", text: e.label, x: vertical ? p[0] + 14 : (p[0] + q[0]) / 2 - w / 2, y: vertical ? (p[1] + q[1]) / 2 - 23 : p[1] - 58 });
    }
  });
  let x0 = 0, y0 = 0, x1 = P.W, y1 = 1500;
  boxes.forEach((b) => { if (b.kind === "frame" && b.hidden) return; x0 = Math.min(x0, b.x - 60); y0 = Math.min(y0, b.y - 60); x1 = Math.max(x1, b.x + b.w + 200); y1 = Math.max(y1, b.y + b.h + 520); });
  lines.forEach((l) => l.pts.forEach((p) => { x0 = Math.min(x0, p[0] - 60); x1 = Math.max(x1, p[0] + 60); y1 = Math.max(y1, p[1] + 60); }));
  return { w: x1 - x0, h: y1 - y0, x0, y0, boxes, lines, labels, slots: [], frame: fr, D };
}
/** 그림 위에 덧그리는 것: 선 잇는 점, 맞춤 선, 처음 안내. */
function drawOverlay() {
  let h = "";
  const pr = Math.max(15, 9 / P.svg.getScreenCTM().a);
  const ids = [...new Set([hover, sel, connectFrom].filter((v) => v && (v.startsWith("n:") || v.startsWith("it:"))))];
  ids.forEach((id) => {
    const b = P.boxById(id);
    if (!b) return;
    [[b.x + b.w / 2, b.y], [b.x + b.w, b.y + b.h / 2], [b.x + b.w / 2, b.y + b.h], [b.x, b.y + b.h / 2]].forEach((p) => { h += `<circle class="port" data-port="${id}" cx="${p[0]}" cy="${p[1]}" r="${pr}"><title>끌어서 다른 요소와 선을 잇습니다</title></circle>`; });
  });
  if (P.board === "hw" && P.geo.D) P.geo.boxes.forEach((b) => { if (b.role === "loose") h += `<text x="${b.x + 6}" y="${b.y - 16}" font-size="26" font-weight="bold" fill="#a15c00" style="pointer-events:none">선을 이어 주십시오</text>`; });
  guides.forEach((g) => { h += `<line class="guide" x1="${g[0]}" y1="${g[1]}" x2="${g[2]}" y2="${g[3]}"/>`; });
  if (connectFrom) { const b = P.boxById(connectFrom); if (b) h += `<rect class="sel" x="${b.x - 9}" y="${b.y - 9}" width="${b.w + 18}" height="${b.h + 18}" rx="10" style="stroke:#2e7d32"/>`; }
  if (P.board === "hw" && F().nodes.every((n) => n.type === "upper")) h += `<text x="${P.geo.x0 + P.geo.w / 2}" y="760" font-size="40" font-weight="bold" text-anchor="middle" fill="#6b7382">설비 목록의 설비를 끌어 이 아래 아무 곳에나 놓으십시오</text><text x="${P.geo.x0 + P.geo.w / 2}" y="826" font-size="30" text-anchor="middle" fill="#6b7382">요소에 마우스를 올리면 나오는 파란 점을 끌어 다른 요소와 선을 잇습니다</text>`;
  let layer = P.svg.querySelector("#over");
  if (!layer) { layer = document.createElementNS("http://www.w3.org/2000/svg", "g"); layer.id = "over"; P.svg.append(layer); }
  layer.innerHTML = h;
}
function render() {
  let geo;
  if (P.board === "hw") {
    geo = geoFree();
    if (sel && sel.startsWith("it:")) sel = null;
    P.drawHW(P.svg, geo, { edit: false, selected: sel && sel.startsWith("n:") ? sel : null });
  } else {
    geo = P.layoutCollect(P.S, {});
    if (sel && !sel.startsWith("it:")) sel = null;
    if (sel && !geo.boxes.some((b) => b.id === sel)) sel = null;
    P.drawCollect(P.svg, geo, { edit: false, selected: sel });
  }
  P.size(geo);
  drawOverlay();
  drawPanel();
  P.$("#tidy").hidden = P.board !== "hw";
  P.$("#connect").classList.toggle("on", !!connectFrom);
  P.closeMini();
  if (sel && !P.dragging && !connectFrom) showMini();
}
function drawPanel() {
  const hw = P.board === "hw";
  P.$("#elBox").hidden = !hw;
  P.$("#elBox").querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", !!armed && armed.kind === c.dataset.new));
  P.eqPanel({ box: P.$("#eqBox"), plan: !hw, down: eqDown, used: hw ? (ref) => F().nodes.filter((n) => n.ref === ref).length : null });
  if (armed && armed.kind === "eq") { const n = P.$(`#eqBox [data-ref="${CSS.escape(armed.ref)}"]`); if (n) n.classList.add("on"); }
  P.$("#eqHint").textContent = connectFrom ? "선으로 이을 상대를 누르십시오. Esc 로 그만둡니다." : armed ? "그림에서 놓을 곳을 누르십시오. Esc 로 그만둡니다."
    : hw ? "끌어서 그림 아무 곳에나 놓고, 파란 점을 끌어 선을 잇습니다. 집계 장치를 끌면 그 PLC·대상 설비도 함께 움직입니다." : "끌어서 도면 위에 놓습니다. 설비의 파란 점을 끌어 집계 장치와 이으면 한 집계 영역으로 묶입니다.";
}

// ---------------------------------------------------------------- 요소 놓기
async function addAt(what, p, clientRect) {
  if (P.board === "collect") {
    if (what.kind !== "eq") return;
    const pl = P.geo.plan;
    if (!(p.x >= pl.x && p.x <= pl.x + pl.w && p.y >= pl.y && p.y <= pl.y + pl.h)) { P.toast("도면 안에 놓아야 합니다."); return; }
    placeOnPlan(what.ref, Math.max(75, Math.min(P.PLAN.w - 75, p.x - pl.x)), Math.max(60, Math.min(P.PLAN.h - 60, p.y - pl.y)));
    return;
  }
  const at = { x: Math.round(p.x), y: Math.round(p.y) };
  let id = null;
  if (what.kind === "upper") {
    const v = await P.pickChips(clientRect, { title: "상위 시스템 이름", options: P.UPPER_PRESETS.filter((n) => !F().nodes.some((q) => q.type === "upper" && q.name === n)), placeholder: "직접 입력 (예: SCADA)" });
    if (!v) return;
    change((f) => { id = newId(); f.nodes.push({ id, type: "upper", name: v, x: at.x, y: at.y, data: [] }); });
  } else if (what.kind === "plc") change((f) => { id = newId(); f.nodes.push({ id, type: "plc", x: at.x, y: at.y, data: [] }); });
  else if (what.kind === "note") change((f) => { id = newId(); f.nodes.push({ id, type: "note", name: "메모", x: at.x, y: at.y, data: [] }); });
  else change((f) => { id = newId(); const inp = INPUT_HINT.test(P.nameOf(what.ref)); f.nodes.push({ id, type: "device", ref: what.ref, x: at.x, y: at.y, data: [], input: inp, title: inp ? "작업자" : "" }); });
  sel = "n:" + id;
  render();
}
function paletteDown(ev, what, label) {
  P.drag(ev, {
    ghost: `<b>${P.esc(label)}</b><small>놓을 곳으로 끌어 가십시오</small>`,
    start: () => { armed = null; sel = null; connectFrom = null; render(); },
    drop: (e) => { const under = document.elementFromPoint(e.clientX, e.clientY); if (under && P.svg.contains(under)) addAt(what, P.pt(e), { left: e.clientX, top: e.clientY, width: 0, height: 0, right: e.clientX, bottom: e.clientY }); },
    click: () => { armed = armed && armed.kind === what.kind && armed.ref === what.ref ? null : what; sel = null; connectFrom = null; render(); },
  });
}
const eqDown = (ev, ref) => paletteDown(ev, { kind: "eq", ref }, P.nameOf(ref));
// ---------------------------------------------------------------- 선 잇기
function defaultLabel(a, b, D) {
  const u = a.type === "upper" ? a : b.type === "upper" ? b : null, d = u === a ? b : a;
  if (u && d.type === "device") return u === D.bottom ? (P.S.groups.length ? P.S.upperLink : "OPC-UA") : (P.S.office.length + P.S.inputs.length ? P.S.officeLink : "TCP-IP");
  if ((a.type === "plc" && D.roles[b.id] === "collector") || (b.type === "plc" && D.roles[a.id] === "collector")) return "RS485";
  return "";
}
function connect(fromId, toId) {
  if (fromId === toId) return false;
  if (fromId.startsWith("it:") || toId.startsWith("it:")) return connectItems(fromId, toId);
  const a = fromId.slice(2), b = toId.slice(2);
  let made = null;
  const ok = change((f) => {
    if (f.edges.some((e) => (e.a === a && e.b === b) || (e.a === b && e.b === a))) return false;
    const na = f.nodes.find((n) => n.id === a), nb = f.nodes.find((n) => n.id === b);
    if (!na || !nb || na.type === "note" || nb.type === "note") return false;
    const e = { id: newId(), a, b, label: "" };
    f.edges.push(e);
    e.label = defaultLabel(na, nb, derive());
    made = e.id;
  });
  if (!ok) P.toast("이을 수 없거나 이미 이어진 요소입니다.");
  else { sel = "e:" + made; render(); }
  return ok;
}
function portDrag(ev, fromId) {
  const c0 = center(P.boxById(fromId));
  let line = null, target = null;
  P.drag(ev, {
    start: () => { connectFrom = null; sel = fromId; P.closeMini(); line = document.createElementNS("http://www.w3.org/2000/svg", "line"); line.setAttribute("class", "rubber"); P.svg.append(line); },
    move: (e) => {
      const p = P.pt(e);
      line.setAttribute("x1", c0[0]); line.setAttribute("y1", c0[1]); line.setAttribute("x2", p.x); line.setAttribute("y2", p.y);
      const under = document.elementFromPoint(e.clientX, e.clientY), node = under && under.closest && under.closest('[data-id^="n:"],[data-id^="it:"],[data-port]');
      const id = node ? node.dataset.port || node.dataset.id : null;
      target = id && id !== fromId ? id : null;
      P.svg.querySelectorAll(".glow").forEach((n) => n.classList.remove("glow"));
      if (target) { const n = P.svg.querySelector(`[data-id="${target}"]`); if (n) n.classList.add("glow"); }
    },
    drop: () => { if (line) line.remove(); if (target) connect(fromId, target); else { P.toast("선을 이을 요소 위에서 놓으십시오."); render(); } },
    cancel: () => { if (line) line.remove(); render(); },
    click: () => { connectFrom = fromId; sel = null; render(); },
  });
}

// ---------------------------------------------------------------- 도면(2.7.1): 설비를 놓고, 집계 장치와 선으로 이어 영역을 만든다
/** 집계 장치를 도면에 놓으면 HW 구성도에도 그 집계 장치가 생긴다(다른 시안에서 열이 생기는 것과 같다). */
function collectorGroup(f, S, ref) {
  const D = derive(), free = D.groups.find((g) => g.collector === ref && !S.plan.items.some((i) => i.group === g.id && i.ref === ref));
  if (free) return free.id;
  const id = newId(), k = D.groups.length;
  f.nodes.push({ id, type: "device", ref, x: 330 + (k % 3) * 562, y: 800 + Math.floor(k / 3) * 760, data: [] });
  if (D.bottom) f.edges.push({ id: newId(), a: D.bottom.id, b: id, label: D.groups.length ? S.upperLink : "OPC-UA" });
  return "g" + id;
}
function placeOnPlan(ref, x, y) {
  let nid = null;
  change((f, S) => {
    if (!P.eq(ref)) return false;
    nid = "p" + (S.seq++);
    const it = { id: nid, ref, x: Math.round(x), y: Math.round(y), group: "" };
    if (P.isCollector(ref, S)) it.group = collectorGroup(f, S, ref);
    else { const g = S.groups.find((u) => u.targets.includes(ref) && !S.plan.items.some((o) => o.group === u.id && o.ref === ref)); if (g) it.group = g.id; }
    S.plan.items.push(it);
  });
  if (nid) { sel = "it:" + nid; render(); }
}
function connectItems(fromId, toId) {
  const S = P.S, a = S.plan.items.find((i) => "it:" + i.id === fromId), b = S.plan.items.find((i) => "it:" + i.id === toId);
  if (!a || !b) { P.toast("도면 위 설비끼리 이을 수 있습니다."); return false; }
  const isCol = (i) => { const g = S.groups.find((q) => q.id === i.group); return !!g && g.collector === i.ref; };
  const [col, eq] = isCol(b) ? [b, a] : isCol(a) ? [a, b] : [null, null];
  if (!col || isCol(eq)) { P.toast("한쪽은 집계 장치(데이터 수집장치)여야 합니다."); return false; }
  const ok = change((f, S2) => {
    const D = derive(), g = D.groups.find((q) => q.id === col.group);
    if (!g) return false;
    if (!g.targets.includes(eq.ref)) {                      // HW 구성도에도 대상 설비로 이어 준다
      const cn = f.nodes.find((n) => n.id === g._node), from = g._plc || g._node, id = newId();
      f.nodes.push({ id, type: "device", ref: eq.ref, x: cn.x, y: cn.y + 460 + g._targets.length * 250, data: [] });
      f.edges.push({ id: newId(), a: from, b: id, label: "" });
    }
    S2.plan.items.find((i) => i.id === eq.id).group = g.id;
  });
  if (ok) { sel = "it:" + eq.id; render(); } else P.toast("이미 그 집계 영역에 있는 설비입니다.");
  return ok;
}

// ---------------------------------------------------------------- 고른 요소의 도구줄
const pointRect = (x, y) => ({ left: x, top: y, width: 0, height: 0, right: x, bottom: y });
function showMini() {
  const S = P.S, btn = [];
  if (sel.startsWith("e:")) {
    const e = F().edges.find((x) => "e:" + x.id === sel);
    if (!e) return;
    const lb = P.geo.labels.find((l) => l.id === "el:" + e.id);
    btn.push({ label: e.label ? "표기 바꾸기" : "표기 넣기", title: "선 위에 적을 통신 방식", run: (r) => editLabel(e.id, r) });
    btn.push({ label: "선 삭제", danger: true, title: "이 선을 지웁니다", run: () => change((f) => { f.edges = f.edges.filter((x) => x.id !== e.id); }) });
    P.mini(lb ? P.rectOf(P.pillBox(lb)) : pointRect(400, 300), btn);
    return;
  }
  const b = P.boxById(sel);
  if (!b) return;
  if (sel.startsWith("it:")) {
    const it = S.plan.items.find((i) => i.id === b.iid), g = S.groups.find((q) => q.id === it.group);
    btn.push({ label: "선 잇기", title: "집계 장치와 이어 영역으로 묶습니다", run: () => { connectFrom = sel; sel = null; render(); } });
    if (g && g.collector !== it.ref) btn.push({ label: "영역에서 빼기", title: "집계 영역에서 뺍니다", run: () => O.setItemGroup(it.id, "") });
    btn.push({ label: "도면에서 빼기", danger: true, title: "이 설비를 도면에서 뺍니다", run: () => O.removeItem(it.id) });
    P.mini(P.rectOf(b), btn);
    return;
  }
  const n = F().nodes.find((x) => x.id === b.node), role = b.role;
  if (n.type !== "note") btn.push({ label: "선 잇기", title: "누른 뒤 이을 상대를 누릅니다", run: () => { connectFrom = sel; sel = null; render(); } });
  if (n.type === "upper") btn.push({ label: "이름", title: "이름을 고칩니다", run: async (r) => { const v = await P.editText(r, { title: "상위 시스템 이름", value: n.name }); if (v) change((f) => { f.nodes.find((x) => x.id === n.id).name = v; }); } });
  if (n.type === "note") btn.push({ label: "글자", title: "메모의 글자를 고칩니다", run: async (r) => { const v = await P.editLines(r, { title: "메모", sub: "세 줄까지 적습니다.", lines: String(n.name).split("\n") }); if (v && v.length) change((f) => { f.nodes.find((x) => x.id === n.id).name = v.slice(0, 3).join("\n"); }); } });
  if (role === "collector" || role === "input") btn.push({ label: "데이터 항목", title: "데이터 항목을 적습니다", run: (r) => editData(n.id, r) });
  if (role === "office" || role === "input") btn.push({ label: n.input ? "사무실 기기로" : "입력 장치로", title: "사람이 입력하는 장치인지 정합니다", run: () => change((f) => { const x = f.nodes.find((q) => q.id === n.id); x.input = !x.input; if (x.input && !x.title) x.title = "작업자"; }) });
  btn.push({ label: "삭제", danger: true, title: "이 요소와 이어진 선을 지웁니다", run: () => removeNode(n.id) });
  P.mini(P.rectOf(b), btn);
}
async function editLabel(eid, r) {
  const e = F().edges.find((x) => x.id === eid), v = await P.pickChips(r, { title: "선 표기", options: P.LINKS, value: e.label, allowEmpty: true });
  if (v == null) return;
  change((f) => {                                           // 집계 선·사무실 선은 그림 전체에 한 가지 표기를 쓴다
    const D = derive();
    const kindOf = (x) => {
      const a = f.nodes.find((n) => n.id === x.a), b = f.nodes.find((n) => n.id === x.b);
      if (!a || !b) return "x";
      const u = a.type === "upper" ? a : b.type === "upper" ? b : null, d = u === a ? b : a;
      return u && d.type === "device" ? (D.roles[d.id] === "collector" && u === D.bottom ? "bus" : "net") : "wire:" + x.id;
    };
    const k = kindOf(f.edges.find((x) => x.id === eid));
    f.edges.forEach((x) => { if (kindOf(x) === k) x.label = v; });
  });
}
async function editData(nid, r) {
  const n = F().nodes.find((x) => x.id === nid), v = await P.editLines(r, { title: "데이터 항목", lines: n.data });
  if (v) change((f) => { f.nodes.find((x) => x.id === nid).data = v.slice(0, 20); });
}
function removeNode(id) {
  change((f) => {
    if (f.nodes.find((n) => n.id === id).type === "upper" && f.nodes.filter((n) => n.type === "upper").length <= 1) { P.toast("상위 시스템은 하나 이상 있어야 합니다."); return false; }
    f.nodes = f.nodes.filter((n) => n.id !== id); f.edges = f.edges.filter((e) => e.a !== id && e.b !== id);
  });
}
function removeSelected() {
  if (!sel) return;
  if (sel.startsWith("e:")) change((f) => { f.edges = f.edges.filter((x) => "e:" + x.id !== sel); });
  else if (sel.startsWith("it:")) O.removeItem(sel.slice(3));
  else if (sel.startsWith("n:")) removeNode(sel.slice(2));
}
// ---------------------------------------------------------------- 그림에서 누르기·끌기
function nodeDrag(ev, id) {
  const f = F(), n = f.nodes.find((x) => x.id === id), D = derive(), p0 = P.pt(ev);
  const g = D.roles[id] === "collector" ? D.groups.find((q) => q._node === id) : null;
  const moving = [n].concat(g ? [g._plc].concat(g._targets).filter(Boolean).map((q) => f.nodes.find((x) => x.id === q)) : []);
  const start = moving.map((m) => ({ x: m.x, y: m.y })), others = f.nodes.filter((m) => !moving.includes(m));
  const back = () => moving.forEach((m, i) => { m.x = start[i].x; m.y = start[i].y; });
  let last = null;
  P.drag(ev, {
    start: () => { sel = "n:" + id; connectFrom = null; },
    move: (e) => {
      const p = P.pt(e);
      let dx = p.x - p0.x, dy = p.y - p0.y;
      guides = [];
      const nx = start[0].x + dx, ny = start[0].y + dy;       // 다른 요소의 가운데와 줄이 맞으면 붙인다
      const sx = others.find((o) => Math.abs(o.x - nx) < 18), sy = others.find((o) => Math.abs(o.y - ny) < 18);
      if (sx) { dx = sx.x - start[0].x; guides.push([sx.x, Math.min(sx.y, ny) - 80, sx.x, Math.max(sx.y, ny) + 80]); }
      if (sy) { dy = sy.y - start[0].y; guides.push([Math.min(sy.x, nx) - 120, sy.y, Math.max(sy.x, nx) + 120, sy.y]); }
      moving.forEach((m, i) => { m.x = Math.round(start[i].x + dx); m.y = Math.round(start[i].y + dy); });
      last = { dx, dy };
      render();
    },
    drop: () => { back(); guides = []; if (last) change(() => { moving.forEach((m, i) => { m.x = Math.round(start[i].x + last.dx); m.y = Math.round(start[i].y + last.dy); }); }); render(); },
    cancel: () => { back(); guides = []; render(); },
    click: () => {
      if (connectFrom && connectFrom !== "n:" + id) { const from = connectFrom; connectFrom = null; connect(from, "n:" + id); render(); return; }
      sel = "n:" + id; connectFrom = null; render();
    },
  });
}
function canvasDown(ev) {
  if (ev.button !== 0) return;
  if (ev.target.dataset && ev.target.dataset.port) return portDrag(ev, ev.target.dataset.port);
  const node = ev.target.closest("[data-id]"), id = node && node.dataset.id, kind = node && node.dataset.kind;
  if (armed) { const what = armed; armed = null; addAt(what, P.pt(ev), pointRect(ev.clientX, ev.clientY)); render(); return; }
  if (P.board === "collect") {
    if (kind === "item") {
      if (connectFrom && connectFrom !== id) { const from = connectFrom; connectFrom = null; P.drag(ev, { click: () => { connect(from, id); render(); } }); return; }
      const redraw = () => { const g = P.layoutCollect(P.S, {}); P.drawCollect(P.svg, g, { selected: sel }); P.size(g); drawOverlay(); };
      return P.itemMoveDrag(ev, P.boxById(id), { render: redraw, start: (b) => { sel = b.id; P.closeMini(); }, click: (b) => { sel = b.id; render(); } });
    }
    if (sel || connectFrom) { sel = null; connectFrom = null; render(); }
    return;
  }
  if (kind === "edge" || (kind === "link" && id.startsWith("el:"))) {
    const eid = "e:" + id.slice(id.indexOf(":") + 1);
    P.drag(ev, { click: () => { sel = eid; connectFrom = null; render(); if (kind === "link") editLabel(eid.slice(2), P.rectOf(P.boxById(id))); } });
    return;
  }
  const owner = ev.target.closest('[data-id^="n:"]');
  if (owner) {
    const nid = owner.dataset.id.slice(2);
    if (kind === "data" && !connectFrom) { P.drag(ev, { click: () => { sel = "n:" + nid; render(); editData(nid, P.rectOf(P.boxById("n:" + nid))); } }); return; }
    if (kind === "title" && !connectFrom) {
      P.drag(ev, { click: async () => { const n = F().nodes.find((x) => x.id === nid), v = await P.editText(P.rectOf(P.boxById("n:" + nid)), { title: "입력하는 사람(예: 작업자)", value: n.title || "", allowEmpty: true }); if (v != null) change((f) => { f.nodes.find((x) => x.id === nid).title = v; }); } });
      return;
    }
    return nodeDrag(ev, nid);
  }
  const wrap = kind === "wrap" ? P.geo.boxes.find((b) => b.id === id) : null;
  if (wrap) return nodeDrag(ev, wrap.node);
  if (sel || connectFrom) { sel = null; connectFrom = null; render(); }
}
function canvasMove(ev) {
  if (P.dragging) return;
  const node = ev.target.closest && ev.target.closest('[data-id^="n:"],[data-id^="it:"],[data-port]');
  const id = node ? node.dataset.port || node.dataset.id : null;
  if (id !== hover) { hover = id; drawOverlay(); }
}
function tidy() {
  const D = derive();
  const keep = F().nodes.filter((n) => D.roles[n.id] === "loose" || (n.type === "plc" && !D.groupOf[n.id]));
  const ok = change((f, S) => { sync(S); const nf = fromState(S, keep.map((n) => Object.assign({}, n))); f.nodes = nf.nodes; f.edges = nf.edges; });
  P.toast(ok ? "양식의 자리로 정렬했습니다. 선이 없는 요소는 그대로 두었습니다." : "이미 양식의 자리에 있습니다.");
}
const plainSample = () => { const s = P.sample(); s.upper.forEach((u) => delete u.side); return s; };

P.page({
  key: "b", title: "나안 · 자유 배치와 선 잇기",
  how: "요소를 <b>아무 곳에나</b> 놓고, 요소의 파란 점을 끌어 <b>선을 직접 잇습니다</b>. 이은 선으로 집계 장치·대상 설비·사무실 기기를 판단합니다. '양식대로 정렬'을 누르면 양식의 자리로 맞춥니다.",
  tools: `<span class="sep"></span><button id="connect" title="요소 둘을 차례로 눌러 선을 잇습니다">선 잇기</button><button id="tidy" title="양식의 자리로 한 번에 정렬합니다">양식대로 정렬</button>`,
  right: `<section><h2>요소와 설비</h2><div id="elBox"><h3>요소</h3><div class="chips"><span class="chip" data-new="upper" title="상위 시스템 상자를 놓습니다">상위 시스템</span><span class="chip" data-new="plc" title="PLC 를 놓습니다">PLC</span><span class="chip" data-new="note" title="노란 메모 상자를 놓습니다">메모</span></div></div><h3>설비 목록</h3><div id="eqBox"></div><div class="hint" id="eqHint"></div></section>`,
  render, onDelete: removeSelected,
  blankExtra: () => ({ free: initialFree() }),
  sampleExtra: () => ({ free: fromState(plainSample()) }),
  ready: () => { if (!P.extra || !P.extra.free) P.extra = Object.assign({}, P.extra || {}, { free: initialFree() }); sync(); },
  onReset: () => { sel = null; connectFrom = null; armed = null; },
  afterReset: () => sync(),
});
P.$("#connect").onclick = () => {
  if (connectFrom) { connectFrom = null; render(); return; }
  if (sel && !sel.startsWith("e:")) { connectFrom = sel; sel = null; render(); } else P.toast("이을 요소를 먼저 누른 뒤 '선 잇기'를 누르십시오.");
};
P.$("#tidy").onclick = tidy;
P.$("#elBox").querySelectorAll(".chip").forEach((c) => c.addEventListener("pointerdown", (ev) => { if (ev.button === 0) paletteDown(ev, { kind: c.dataset.new }, c.textContent); }));
P.svg.addEventListener("pointerdown", canvasDown);
P.svg.addEventListener("pointermove", canvasMove);
P.svg.addEventListener("pointerleave", () => { if (hover && !P.dragging) { hover = null; drawOverlay(); } });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && (armed || connectFrom)) { armed = null; connectFrom = null; render(); } });
window.B = { F, derive };
