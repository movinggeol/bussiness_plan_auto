"use strict";
/* 가안: 양식의 틀(점선 자리)을 그림에 미리 보여 주고, 설비 목록에서 끌어다 놓아 채운다.
   구성(누가 누구와 연결되는가)은 놓은 자리로 정해지므로 선은 그리지 않아도 된다. 글자와 선 표기는 그림에서 눌러 고친다.
   화면 파일이 window.VARIANT = {key, title, how, outline} 을 정한 뒤 이 파일을 부른다.
   outline 이 참이면(마안, 추천안) 오른쪽 칸에 다안의 구성 목록과 라안의 '빠진 것 확인'을 함께 둔다. */
const V = window.VARIANT;
const NL = String.fromCharCode(10);
let rightTab = "eq";       // 오른쪽 칸(합친 안): eq(설비 목록) | list(구성 목록)
let OL = null;             // 구성 목록(합친 안)
const O = P.ops;
let mode = "build";        // build(구성) | move(위치 다듬기)
let preview = false;       // 완성 그림 보기(자리 표시 숨김)
let sel = null;            // 고른 요소(상자 식별자)
let armed = null;          // 목록에서 눌러 둔 설비(다음에 누르는 자리에 놓는다)
let dragType = null;       // 끄는 것의 종류(받을 수 있는 자리를 강조한다)
let perRow = 3;
let missTold = false;

const NOTE = { newcol: "집계 장치로 추가", target: "대상 설비로 연결", input: "입력 장치로 추가", office: "사무실 기기로 추가", colpos: "열 순서 바꾸기", upper: "순서 바꾸기", officepos: "순서 바꾸기" };
const inside = (p, b) => p.x >= b.x && p.x <= b.x + b.w && p.y >= b.y && p.y <= b.y + b.h;
const editing = () => !preview && mode === "build";

function render() {
  const edit = editing();
  const geo = P.board === "hw" ? P.layoutHW(P.S, { slots: edit, perRow }) : P.layoutCollect(P.S, { slots: edit });
  if (sel && !geo.boxes.some((b) => b.id === sel) && !geo.labels.some((l) => l.id === sel)) sel = null;
  (P.board === "hw" ? P.drawHW : P.drawCollect)(P.svg, geo, { edit, selected: preview ? null : sel, dragType: dragType || (armed ? "eq" : null) });
  P.size(geo);
  P.$("#mBuild").classList.toggle("on", mode === "build");
  P.$("#mMove").classList.toggle("on", mode === "move");
  P.$("#preview").classList.toggle("on", preview);
  P.$("#autoPos").hidden = mode !== "move";
  P.$("#perRowBox").hidden = P.board !== "hw";
  P.$("#noteAdd").hidden = P.board !== "hw" || mode !== "build";
  P.eqPanel({ box: P.$("#eqBox"), plan: P.board === "collect", down: eqDown });
  if (armed) { const n = P.$(`#eqBox [data-ref="${CSS.escape(armed)}"]`); if (n) n.classList.add("on"); }
  P.$("#eqHint").textContent = armed ? `'${P.nameOf(armed)}'을(를) 놓을 자리를 누르십시오. Esc 로 그만둡니다.`
    : P.board === "hw" ? "끌어서 그림의 점선 자리에 놓습니다. 누른 뒤 자리를 눌러도 됩니다." : "끌어서 도면 위에 놓습니다. 집계 장치 가까이에 놓으면 같은 영역으로 묶입니다.";
  if (V.outline) {
    P.$("#rtEq").classList.toggle("on", rightTab === "eq");
    P.$("#rtList").classList.toggle("on", rightTab === "list");
    P.$("#eqPane").hidden = rightTab !== "eq";
    P.$("#listPane").hidden = rightTab !== "list";
    if (OL) OL.draw();
    const miss = P.missing(P.board);
    P.$("#miss").innerHTML = miss.map((t) => `<div class="warn">${P.esc(t)}</div>`).join("") || `<div class="okmsg">빠진 것이 없습니다.</div>`;
    P.$("#missCnt").textContent = miss.length ? miss.length + "건" : "";
  }
  P.closeMini();
  if (sel && !preview && !P.dragging) showMini();
}

// ---------------------------------------------------------------- 놓을 자리 찾기
/** 끄는 것(type)을 지금 위치에 놓으면 일어날 일. {mark, note, run} 또는 null. pl: {ref} 또는 이미 그림에 있는 요소의 값 */
function dropTarget(e, type, pl) {
  const under = document.elementFromPoint(e.clientX, e.clientY);
  if (!under) return null;
  if (!P.svg.contains(under)) {
    if (pl.remove && under.closest("#right")) return { note: "그림에서 빼기", run: pl.remove };
    return null;
  }
  const p = P.pt(e), geo = P.geo;
  if (P.board === "collect" && (type === "eq" || type === "item")) {
    const pl0 = geo.plan;
    if (!inside(p, pl0)) return null;
    const x = Math.max(P.CARD.w / 2, Math.min(P.PLAN.w - P.CARD.w / 2, p.x - pl0.x)), y = Math.max(P.CARD.h / 2, Math.min(P.PLAN.h - P.CARD.h / 2, p.y - pl0.y));
    const it = pl.item || null;
    const canJoin = !P.isCollector(pl.ref) && (!it || !it.group || overOther(p, it));
    const near = canJoin ? P.collectorNear(P.S, x, y, it && it.id, 300) : null;
    const join = near && (!it || near.group !== it.group || !it.group) ? near : null;
    return { glow: join ? "it:" + join.id : null, x, y, join,
      note: join ? `${P.nameOf(join.ref)}의 집계 영역에 넣기` : type === "eq" ? (P.isCollector(pl.ref) ? "도면에 놓기(집계 영역이 생깁니다)" : "도면에 놓기") : "",
      run: () => (it ? O.moveItem(it.id, x, y, join && join.id) : O.placeItem(pl.ref, x, y, join && join.id)) };
  }
  let s = P.nearestSlot(geo, p, type, 140);
  if (s && s.kind === "plan") s = null;
  if (!s && type === "eq" && P.board === "hw") {              // 열 위 아무 데나 놓으면 그 열의 대상 설비
    const b = geo.boxes.find((q) => (q.kind === "wrap" || q.kind === "target") && inside(p, q));
    if (b) s = geo.slots.find((q) => q.id === "slot:target:" + b.gid);
  }
  if (!s) return null;
  const k = s.id.split(":")[1];
  return { slot: s, note: NOTE[k] || "여기에 놓기", run: () => applySlot(s, type, pl) };
}
/** 끄는 설비가 다른 집계 영역 위에 있는가(이미 영역에 든 설비는 다른 영역 위로 가져가야 옮겨진다). */
function overOther(p, it) {
  return P.geo.areas.some((a) => a.gid !== it.group && ((p.x - a.cx) / a.rx) ** 2 + ((p.y - a.cy) / a.ry) ** 2 <= 1);
}
function applySlot(s, type, pl) {
  const [, k, arg] = s.id.split(":");
  let ok = true;
  if (k === "newcol") ok = !!O.addGroup(pl.ref);
  else if (k === "target") ok = type === "target" ? O.moveTarget(pl.gid, pl.ref, arg) : O.addTarget(arg, pl.ref);
  else if (k === "input") ok = O.addInput(pl.ref);
  else if (k === "office") ok = O.addOffice(pl.ref);
  else if (k === "colpos") ok = O.moveGroup(pl.gid, +arg);
  else if (k === "officepos") ok = O.moveOffice(pl.oid, +arg);
  else if (k === "upper") ok = type === "upper" ? O.moveUpper(pl.uid, +arg) : O.addUpper(pl.name, +arg);
  if (!ok) {
    if (k === "target" || k === "office") P.toast("이미 그 자리에 있는 설비입니다.");
    render();
  }
}
function markTarget(t) {
  P.markSlot(t && t.slot);
  P.previewCard(t && t.x != null && dragType === "eq" ? { x: P.geo.plan.x + t.x, y: P.geo.plan.y + t.y } : null);
  P.svg.querySelectorAll(".glow").forEach((n) => n.classList.remove("glow"));
  if (t && t.glow) { const n = P.svg.querySelector(`[data-id="${t.glow}"]`); if (n) n.classList.add("glow"); }
}
/** 끌기 공통: 받을 수 있는 자리를 강조하고, 놓으면 실행한다. */
function dragTo(ev, type, pl, label, onClick) {
  P.drag(ev, {
    ghost: `<b>${P.esc(label)}</b>`,
    start: () => { dragType = type; armed = null; sel = null; render(); },
    move: (e, ghost) => { const t = dropTarget(e, type, pl); markTarget(t); P.setGhostNote(ghost, t ? t.note : pl.remove ? "설비 목록에 놓으면 그림에서 뺍니다" : "점선 자리로 끌어 가십시오", !!t); },
    drop: (e) => {
      const t = dropTarget(e, type, pl);
      dragType = null;
      if (t) t.run();
      else if (pl.remove && !missTold) { missTold = true; P.toast("놓을 자리가 아니어서 되돌렸습니다. 위치만 옮기려면 '위치 다듬기'를 누르십시오."); }
      render();
    },
    cancel: () => { dragType = null; render(); },
    click: onClick,
  });
}
function eqDown(ev, ref) {
  if (preview) { P.toast("'완성 그림 보기'를 끄면 고칠 수 있습니다."); return; }
  if (mode !== "build") { mode = "build"; }
  dragTo(ev, "eq", { ref }, P.nameOf(ref), () => { armed = armed === ref ? null : ref; sel = null; render(); });
}

// ---------------------------------------------------------------- 그림에서 누르기·끌기
let lastPick = { id: null, t: 0 };
function select(id) {
  const now = performance.now(), twice = !!id && lastPick.id === id && now - lastPick.t < 450;
  lastPick = { id, t: now };
  sel = id; armed = null; render();
  if (OL && id && rightTab === "list") OL.flash(id);
  if (twice && mode === "build") quickEdit(id);
}
async function quickEdit(id) {
  const b = P.boxById(id);
  if (!b) return;
  P.closeMini();
  if (b.kind === "upper") { const v = await P.editText(P.rectOf(b), { title: "상위 시스템 이름", value: b.name }); if (v) O.renameUpper(b.uid, v); }
  else if (b.kind === "side") { const v = await P.editText(P.rectOf(b), { title: "옆에 붙는 장치 이름(비우면 뺍니다)", value: b.name, allowEmpty: true }); if (v != null) O.setSide(b.uid, v, b.desc || ""); }
  else if (b.kind === "note") { const v = await P.editLines(P.rectOf(b), { title: "메모", sub: "세 줄까지 적습니다.", lines: String(b.text).split(NL) }); if (v) O.setNote(b.nid, v.slice(0, 3).join(NL)); }
  else showMini();
}
function anchorOf(id) { const b = P.boxById(id); return b ? P.rectOf(b) : { left: 300, top: 200, width: 0, height: 0, right: 300, bottom: 200 }; }
const eqItems = (skip) => P.eqItems(skip, false);
async function slotClick(id) {
  const [, k, arg] = id.split(":"), a = anchorOf(id);
  if (k === "plc") { O.setPlc(arg, true); return; }
  if (k === "upper-add") {
    const v = await P.pickChips(a, { title: "상위 시스템 추가", options: P.UPPER_PRESETS.filter((n) => !P.S.upper.some((u) => u.name === n)), placeholder: "직접 입력 (예: SCADA)" });
    if (v) O.addUpper(v, 0);
    return;
  }
  const title = { newcol: "집계 장치 고르기", target: "대상 설비 고르기", input: "입력 장치 고르기", office: "사무실 기기 고르기" }[k];
  const g = k === "target" ? P.S.groups.find((x) => x.id === arg) : null;
  const skip = k === "target" ? g.targets.concat([g.collector]) : k === "office" ? P.S.office.map((o) => o.ref) : [];
  const items = P.eqItems(skip, k === "office" || k === "input");
  const v = await P.pickList(a, { title, sub: "목록에서 고르거나, 설비 목록에서 끌어 놓아도 됩니다.", items, custom: "기준정보에 없는 기기 직접 입력" });
  if (v) applySlot({ id }, "eq", { ref: v });
}
function showMini() {
  const b = P.boxById(sel);
  if (!b) return;
  const a = P.rectOf(b), S = P.S, btn = [];
  if (mode === "move") {
    const map = P.board === "collect" ? S.plan.off : S.hwOff;
    if (map[sel]) P.mini(a, [{ label: "자동 자리로", title: "이 상자를 자동 자리로 되돌립니다", run: () => O.setOffset(P.board === "collect" ? "plan" : "hw", sel, 0, 0) }]);
    return;
  }
  const k = b.kind;
  if (k === "upper") {
    btn.push({ label: "이름 바꾸기", title: "상위 시스템의 이름을 고칩니다", run: async (r) => { const v = await P.editText(r, { title: "상위 시스템 이름", value: b.name }); if (v) O.renameUpper(b.uid, v); } });
    if (P.board === "hw") btn.push({ label: "옆 장치", title: "옆에 붙는 장치(예: GPU 서버)", on: !!S.upper.find((u) => u.id === b.uid).side, run: async (r) => {
      const cur = S.upper.find((u) => u.id === b.uid).side;
      const v = await P.editText(r, { title: "옆에 붙는 장치 이름(비우면 뺍니다)", value: cur ? cur.name : "GPU 서버", allowEmpty: true });
      if (v != null) O.setSide(b.uid, v, cur ? cur.desc : "");
    } });
    btn.push({ label: "삭제", danger: true, title: "이 상위 시스템을 뺍니다", run: () => { if (!O.removeUpper(b.uid)) P.toast("상위 시스템은 하나 이상 있어야 합니다."); } });
  } else if (k === "wrap") {
    const g = S.groups.find((x) => x.id === b.gid);
    btn.push({ label: g.plc ? "PLC 빼기" : "PLC 넣기", title: "PLC를 거쳐 수집하는지 정합니다", run: () => O.setPlc(g.id, !g.plc) });
    btn.push({ label: "집계 장치 바꾸기", title: "이 열의 집계 장치를 바꿉니다", run: async (r) => { const v = await P.pickList(r, { title: "집계 장치 고르기", items: eqItems([g.collector]), custom: "직접 입력" }); if (v) O.setCollector(g.id, v); } });
    btn.push({ label: "열 삭제", danger: true, title: "이 열을 그림에서 뺍니다", run: () => O.removeGroup(g.id) });
  } else if (k === "target") btn.push({ label: "그림에서 빼기", danger: true, title: "이 대상 설비를 뺍니다", run: () => O.removeTarget(b.gid, b.ref) });
  else if (k === "input") btn.push({ label: "그림에서 빼기", danger: true, title: "이 입력 장치를 뺍니다", run: () => O.removeInput(b.iid) });
  else if (k === "office") btn.push({ label: "그림에서 빼기", danger: true, title: "이 사무실 기기를 뺍니다", run: () => O.removeOffice(b.oid) });
  else if (k === "side") btn.push({ label: "삭제", danger: true, title: "옆 장치를 뺍니다", run: () => O.setSide(b.uid, "") });
  else if (k === "note") {
    btn.push({ label: "글자 고치기", title: "메모의 글자를 고칩니다", run: async (r) => { const v = await P.editLines(r, { title: "메모", sub: "세 줄까지 적습니다.", lines: String(b.text).split("\n") }); if (v) O.setNote(b.nid, v.slice(0, 3).join("\n")); } });
    btn.push({ label: "삭제", danger: true, title: "메모를 뺍니다", run: () => O.removeNote(b.nid) });
  } else if (k === "item") {
    const it = S.plan.items.find((i) => i.id === b.iid), g = S.groups.find((x) => x.id === it.group);
    btn.push({ label: g ? "집계 영역 바꾸기" : "집계 영역에 넣기", title: "이 설비의 데이터를 모으는 영역", on: !!g, run: async (r) => {
      const items = S.groups.map((q) => ({ value: q.id, label: P.groupLabel(q), icon: P.iconName(q.collector), note: q.id === it.group ? "지금" : "" })).concat([{ value: "-", label: "영역에서 빼기" }]);
      const v = await P.pickList(r, { title: "집계 영역 고르기", sub: S.groups.length ? "" : "도면에 데이터 수집장치를 놓으면 집계 영역이 생깁니다.", items });
      if (v) O.setItemGroup(it.id, v === "-" ? "" : v);
    } });
    btn.push({ label: "도면에서 빼기", danger: true, title: "이 설비를 도면에서 뺍니다", run: () => O.removeItem(it.id) });
  }
  P.mini(a, btn);
}
function removeSelected() {
  const b = sel && P.boxById(sel);
  if (!b || preview) return;
  if (b.kind === "upper") { if (!O.removeUpper(b.uid)) P.toast("상위 시스템은 하나 이상 있어야 합니다."); }
  else if (b.kind === "wrap") O.removeGroup(b.gid);
  else if (b.kind === "target") O.removeTarget(b.gid, b.ref);
  else if (b.kind === "input") O.removeInput(b.iid);
  else if (b.kind === "office") O.removeOffice(b.oid);
  else if (b.kind === "side") O.setSide(b.uid, "");
  else if (b.kind === "note") O.removeNote(b.nid);
  else if (b.kind === "item") O.removeItem(b.iid);
}
const offsetDrag = (ev, unit) => P.offsetDrag(ev, unit, { render, start: (u) => { sel = u; }, click: (u) => select(u) });
function itemDrag(ev, b) {
  const it = P.S.plan.items.find((i) => i.id === b.iid), x0 = it.x, y0 = it.y;
  P.drag(ev, {
    ghost: `<b>${P.esc(P.nameOf(it.ref))}</b>`,
    start: () => { sel = b.id; dragType = "item"; },
    move: (e, ghost) => {
      const t = dropTarget(e, "item", { ref: it.ref, item: it, remove: () => O.removeItem(it.id) });
      if (t && t.x != null) { it.x = t.x; it.y = t.y; render(); }
      markTarget(t);
      P.setGhostNote(ghost, t ? t.note || "위치 옮기기" : "설비 목록에 놓으면 도면에서 뺍니다", !!t);
    },
    drop: (e) => {
      const t = dropTarget(e, "item", { ref: it.ref, item: it, remove: () => O.removeItem(it.id) });
      it.x = x0; it.y = y0; dragType = null;
      if (t) t.run();
      render();
    },
    cancel: () => { it.x = x0; it.y = y0; dragType = null; render(); },
    click: () => select(b.id),
  });
}
function canvasDown(ev) {
  if (ev.button !== 0) return;
  if (preview) { P.toast("'완성 그림 보기'를 끄면 고칠 수 있습니다."); return; }
  const node = ev.target.closest("[data-id]"), id = node && node.dataset.id, kind = node && node.dataset.kind;
  if (armed) {                                             // 목록에서 눌러 둔 설비를 이 자리에 놓는다
    const t = dropTarget(ev, "eq", { ref: armed });
    armed = null;
    if (t) t.run(); else P.toast("놓을 수 있는 자리가 아닙니다.");
    render();
    return;
  }
  if (!node || kind === "frame" || kind === "plan" || kind === "area" || kind === "table") { if (sel) select(null); return; }
  const b = P.boxById(id);
  if (kind === "link") {
    if (mode === "move") return offsetDrag(ev, id);
    const which = id.endsWith("office") ? "office" : "upper";
    P.drag(ev, { click: async () => { const v = await P.pickChips(anchorOf(id), { title: which === "office" ? "사무실 선 표기" : "집계 선 표기", options: P.LINKS, value: which === "office" ? P.S.officeLink : P.S.upperLink }); if (v != null) O.setLink(which, v); } });
    return;
  }
  if (kind === "item") return itemDrag(ev, b);
  if (mode === "move") {
    const owner = ev.target.closest(P.OWNER_SEL);
    const unit = P.unitOf(owner && P.boxById(owner.dataset.id));
    if (unit) offsetDrag(ev, unit);
    return;
  }
  if (kind === "slot") { P.drag(ev, { click: () => slotClick(id) }); return; }
  if (kind === "data") {
    const isIn = id.startsWith("indata:"), key = id.split(":")[1];
    const cur = isIn ? P.S.inputs.find((x) => x.id === key).data : P.S.groups.find((x) => x.id === key).data;
    P.drag(ev, { click: async () => { const v = await P.editLines(P.rectOf(P.geo.boxes.find((q) => q.id === (isIn ? "in:" : "col:") + key)), { title: "데이터 항목", lines: cur }); if (v) (isIn ? O.setInputData : O.setData)(key, v); } });
    return;
  }
  if (kind === "port") {
    const gid = id.split(":")[1];
    P.drag(ev, { click: async () => { const v = await P.pickChips(P.rectOf(P.geo.boxes.find((q) => q.id === "plc:" + gid)), { title: "집계 장치와 PLC 사이 통신 방식", options: ["RS485", "RS232C", "Ethernet", "Modbus RTU"], value: P.S.groups.find((x) => x.id === gid).port, allowEmpty: true }); if (v != null) O.setPort(gid, v); } });
    return;
  }
  if (kind === "title") {
    const iid = id.split(":")[1];
    P.drag(ev, { click: async () => { const v = await P.editText(P.rectOf(P.geo.boxes.find((q) => q.id === "in:" + iid)), { title: "입력하는 사람(예: 작업자)", value: P.S.inputs.find((x) => x.id === iid).title, allowEmpty: true }); if (v != null) O.setInputTitle(iid, v); } });
    return;
  }
  if (kind === "upper") return dragTo(ev, "upper", { uid: b.uid, remove: () => { if (!O.removeUpper(b.uid)) P.toast("상위 시스템은 하나 이상 있어야 합니다."); } }, b.name, () => select(id));
  if (kind === "collector" || kind === "wrap" || kind === "plc") { const gid = b.gid; return dragTo(ev, "col", { gid, remove: () => O.removeGroup(gid) }, P.nameOf(P.S.groups.find((g) => g.id === gid).collector) + " 열", () => select("g:" + gid)); }
  if (kind === "target") return dragTo(ev, "target", { gid: b.gid, ref: b.ref, remove: () => O.removeTarget(b.gid, b.ref) }, P.nameOf(b.ref), () => select(id));
  if (kind === "office") return dragTo(ev, "office", { oid: b.oid, remove: () => O.removeOffice(b.oid) }, P.nameOf(b.ref), () => select(id));
  if (kind === "input" || kind === "side" || kind === "note" || kind === "legend") { P.drag(ev, { click: () => select(id) }); return; }
}

const EQ_PANE = `<div id="eqBox"></div><div class="hint" id="eqHint"></div>`;
P.page({
  key: V.key, title: V.title, how: V.how,
  tools: `<span class="sep"></span><span class="tabs"><button id="mBuild" title="끌어 놓아 구성을 바꿉니다">구성</button><button id="mMove" title="상자 위치만 조금 옮깁니다">위치 다듬기</button></span>
    <button id="autoPos" title="옮긴 상자를 자동 자리로 되돌립니다" hidden>자동 자리로</button>
    <span id="perRowBox"><select id="perRow" title="한 줄에 놓을 열 수"><option value="2">한 줄 2칸</option><option value="3" selected>한 줄 3칸</option><option value="4">한 줄 4칸</option></select></span>
    <button id="noteAdd" title="노란 메모 상자를 추가합니다">메모 추가</button>
    <span class="sep"></span><button id="preview" title="점선 자리를 숨긴 완성 그림">완성 그림 보기</button>`,
  right: V.outline
    ? `<section><h2><span class="tabs"><button id="rtEq" class="small" title="끌어다 놓을 설비 목록">설비 목록</button><button id="rtList" class="small" title="구성 전체를 목록으로 보고 고칩니다">구성 목록</button></span></h2><div id="eqPane">${EQ_PANE}</div><div id="listPane" class="tree" hidden></div></section>
       <section style="flex:0 0 auto;max-height:28%"><h2>빠진 것 확인 <small id="missCnt" style="font-weight:normal;color:var(--warn)"></small></h2><div id="miss" style="padding:2px 0 8px"></div></section>`
    : `<section><h2>설비 목록</h2>${EQ_PANE}</section>`,
  render, onDelete: removeSelected,
});
if (V.outline) {
  const glow = (id) => {                                    // 목록의 줄에 마우스를 올리면 그림의 해당 요소를 강조한다
    P.svg.querySelectorAll(".glow").forEach((n) => n.classList.remove("glow"));
    if (!id) return;
    const ids = id.startsWith("g:") ? [id, "col:" + id.slice(2)] : [id];
    ids.forEach((q) => { const n = P.svg.querySelector(`[data-id="${q}"]`); if (n) n.classList.add("glow"); });
  };
  OL = P.outline({ box: P.$("#listPane"), noTitle: true, sel: () => sel, setSel: (v) => { sel = v; if (v) armed = null; }, armed: () => armed, setArmed: (v) => { armed = v; if (v && preview) preview = false; if (v) mode = "build"; }, render, hover: glow });
  P.$("#rtEq").onclick = () => { rightTab = "eq"; render(); };
  P.$("#rtList").onclick = () => { rightTab = "list"; render(); };
}
P.$("#mBuild").onclick = () => { mode = "build"; sel = null; render(); };
P.$("#mMove").onclick = () => { mode = "move"; preview = false; sel = null; armed = null; render(); P.toast("상자를 끌면 위치만 옮겨집니다. 구성은 바뀌지 않습니다."); };
P.$("#autoPos").onclick = () => { if (!O.clearOffsets(P.board === "collect" ? "plan" : "hw")) P.toast("옮긴 상자가 없습니다."); };
P.$("#perRow").onchange = (e) => { perRow = +e.target.value; render(); };
P.$("#noteAdd").onclick = () => { if (!O.addNote("메모")) P.toast("메모는 두 개까지 넣을 수 있습니다."); };
P.$("#preview").onclick = () => { preview = !preview; sel = null; armed = null; render(); };
P.svg.addEventListener("pointerdown", canvasDown);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && armed) { armed = null; render(); } });
render();
window.A = { get mode() { return mode; }, get sel() { return sel; } };
