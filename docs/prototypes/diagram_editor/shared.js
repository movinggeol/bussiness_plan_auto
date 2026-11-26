"use strict";
/* 그림 편집 화면 시안의 공용 부분: 예시 기준정보, 구성 자료와 고치는 함수, 2.1 HW 구성도·2.7.1 데이터 집계 포인트 그리기, 끌어 놓기와 작은 창.
   시안마다 조작 방식만 다르고 자료와 그림은 같다. 자료 모양은 도구의 collection.json(상위 시스템, 수집 그룹, 사무실 기기)과 layout.json(도면 위 설비)을 따른다.
   실제 고객사 자료는 넣지 않는다(가상의 식품 공장 예시). */
const P = {};

// ---------------------------------------------------------------- 예시 기준정보
P.EQUIP = [
  { id: "dc", no: 1, name: "데이터 수집장치", kind: "new", qty: 3, icon: "gateway" },
  { id: "scale", no: 2, name: "자동 계량기", kind: "new", qty: 1, icon: "scale" },
  { id: "tester", no: 3, name: "물성 측정기", kind: "new", qty: 1, icon: "tester" },
  { id: "mixer", no: 4, name: "혼합기", kind: "existing", qty: 1, icon: "tank" },
  { id: "filler", no: 5, name: "충진기", kind: "existing", qty: 1, icon: "filler" },
  { id: "packer", no: 6, name: "포장기", kind: "existing", qty: 1, icon: "packer" },
  { id: "monitor", no: 7, name: "관제 모니터", kind: "new", qty: 1, icon: "monitor" },
  { id: "tablet", no: 8, name: "태블릿 PC", kind: "new", qty: 2, icon: "tablet" },
];
P.FREE = ["PC - 생산팀", "Mobile", "바코드 스캐너"];                   // 기준정보에 없는 기기(그 밖의 기기)
P.UPPER_PRESETS = ["AI Server", "MES", "Edge PC", "GPU 서버", "클라우드", "ERP"];
P.LINKS = ["OPC-UA", "TCP-IP", "MQTT", "Modbus TCP", "RS485", "RS232C", "Ethernet"];
P.COLORS = { new: "#7030A0", existing: "#2E75B6", frame: "#262626", net: "#1F4E79", ink: "#1f2430", sub: "#5b6270", wire: "#595959" };

P.eq = (ref) => P.EQUIP.find((e) => e.id === ref) || null;
P.nameOf = (ref) => { const e = P.eq(ref); return e ? e.name : String(ref); };
P.kindOf = (ref) => { const e = P.eq(ref); return e ? e.kind : "existing"; };
P.kindLabel = (k) => (k === "new" ? "신규" : "기존");
P.esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---------------------------------------------------------------- 그림 대신 쓰는 단순 아이콘(viewBox 0 0 100 80)
const ICONS = {
  gateway: '<rect x="34" y="6" width="32" height="68" rx="3" fill="#b9bec6" stroke="#6d737d" stroke-width="2"/><rect x="40" y="13" width="14" height="6" fill="#3d434d"/><rect x="40" y="25" width="12" height="10" fill="#e9ecef" stroke="#6d737d"/><rect x="40" y="39" width="12" height="10" fill="#e9ecef" stroke="#6d737d"/><rect x="40" y="55" width="12" height="13" fill="#4caf50"/><rect x="58" y="12" width="4" height="56" fill="#8d939d"/>',
  plc: '<rect x="8" y="22" width="84" height="40" rx="2" fill="#3d434d"/><rect x="10" y="24" width="18" height="36" fill="#d64541"/><rect x="31" y="24" width="12" height="36" fill="#6d737d"/><rect x="45" y="24" width="12" height="36" fill="#6d737d"/><rect x="59" y="24" width="12" height="36" fill="#6d737d"/><rect x="73" y="24" width="17" height="36" fill="#8d939d"/><g fill="#e9ecef"><rect x="33" y="28" width="8" height="5"/><rect x="47" y="28" width="8" height="5"/><rect x="61" y="28" width="8" height="5"/></g>',
  scale: '<path d="M30 8h40l-8 26H38z" fill="#d7dbe0" stroke="#6d737d" stroke-width="2"/><rect x="44" y="34" width="12" height="12" fill="#8d939d"/><rect x="20" y="50" width="60" height="8" rx="2" fill="#6d737d"/><rect x="26" y="58" width="48" height="14" fill="#b9bec6" stroke="#6d737d" stroke-width="2"/><rect x="40" y="62" width="20" height="6" fill="#4caf50"/>',
  tester: '<rect x="22" y="64" width="56" height="10" rx="2" fill="#6d737d"/><rect x="30" y="8" width="8" height="56" fill="#b9bec6" stroke="#6d737d" stroke-width="2"/><rect x="30" y="18" width="34" height="10" fill="#8d939d"/><rect x="52" y="28" width="6" height="18" fill="#3d434d"/><rect x="44" y="52" width="24" height="12" fill="#e2b34a" stroke="#9a7620" stroke-width="2"/><rect x="66" y="12" width="20" height="16" rx="2" fill="#3d7ab6"/>',
  tank: '<path d="M18 16h64l-8 50H26z" fill="#d7dbe0" stroke="#6d737d" stroke-width="2"/><path d="M22 34h56l-5 30H27z" fill="#e2b34a"/><rect x="14" y="10" width="72" height="8" rx="2" fill="#8d939d"/><rect x="46" y="2" width="8" height="38" fill="#6d737d"/>',
  filler: '<rect x="14" y="8" width="72" height="12" rx="2" fill="#8d939d"/><g fill="#6d737d"><rect x="26" y="20" width="6" height="14"/><rect x="47" y="20" width="6" height="14"/><rect x="68" y="20" width="6" height="14"/></g><g fill="#cfe3f5" stroke="#3d7ab6" stroke-width="2"><rect x="21" y="40" width="16" height="26" rx="3"/><rect x="42" y="40" width="16" height="26" rx="3"/><rect x="63" y="40" width="16" height="26" rx="3"/></g><rect x="10" y="66" width="80" height="6" fill="#3d434d"/>',
  packer: '<rect x="8" y="56" width="84" height="8" fill="#3d434d"/><circle cx="18" cy="68" r="5" fill="#6d737d"/><circle cx="50" cy="68" r="5" fill="#6d737d"/><circle cx="82" cy="68" r="5" fill="#6d737d"/><rect x="16" y="30" width="30" height="26" fill="#d9b382" stroke="#9a7620" stroke-width="2"/><path d="M16 38h30M31 30v26" stroke="#9a7620" stroke-width="2"/><rect x="58" y="10" width="28" height="46" rx="3" fill="#b9bec6" stroke="#6d737d" stroke-width="2"/><rect x="63" y="16" width="18" height="12" fill="#3d7ab6"/>',
  monitor: '<rect x="12" y="8" width="76" height="48" rx="3" fill="#2b303a"/><rect x="16" y="12" width="68" height="40" fill="#3d7ab6"/><path d="M20 44l14-16 12 10 14-18 20 24z" fill="#8fd0f0"/><rect x="44" y="56" width="12" height="10" fill="#6d737d"/><rect x="30" y="66" width="40" height="6" rx="2" fill="#6d737d"/>',
  tablet: '<rect x="16" y="14" width="68" height="50" rx="5" fill="#2b303a"/><rect x="21" y="19" width="58" height="40" fill="#7c5cc4"/><path d="M21 59l22-24 14 14 10-8 12 18z" fill="#b9a4e6"/><circle cx="50" cy="16.5" r="1.3" fill="#8d939d"/>',
  pc: '<rect x="8" y="12" width="54" height="38" rx="3" fill="#2b303a"/><rect x="12" y="16" width="46" height="30" fill="#e9ecef"/><g fill="#3d7ab6"><rect x="16" y="20" width="16" height="8"/><rect x="36" y="20" width="18" height="8"/><rect x="16" y="32" width="38" height="10"/></g><rect x="30" y="50" width="10" height="8" fill="#6d737d"/><rect x="20" y="58" width="30" height="5" rx="2" fill="#6d737d"/><rect x="70" y="14" width="20" height="52" rx="2" fill="#b9bec6" stroke="#6d737d" stroke-width="2"/><rect x="74" y="20" width="12" height="4" fill="#3d434d"/>',
  phone: '<rect x="34" y="6" width="32" height="68" rx="6" fill="#2b303a"/><rect x="38" y="13" width="24" height="50" fill="#e9ecef"/><g fill="#4caf50"><rect x="41" y="18" width="18" height="6"/><rect x="41" y="28" width="12" height="6"/></g><circle cx="50" cy="68" r="2.5" fill="#8d939d"/>',
  scanner: '<path d="M14 18h50l10 10v12H40L28 70H16l10-30H14z" fill="#b9bec6" stroke="#6d737d" stroke-width="2"/><rect x="66" y="26" width="10" height="12" fill="#d64541"/><path d="M82 22v20M88 18v28" stroke="#d64541" stroke-width="2"/>',
  server: '<g fill="#3d434d"><rect x="14" y="12" width="72" height="16" rx="2"/><rect x="14" y="32" width="72" height="16" rx="2"/><rect x="14" y="52" width="72" height="16" rx="2"/></g><g fill="#4caf50"><circle cx="24" cy="20" r="3"/><circle cx="24" cy="40" r="3"/><circle cx="24" cy="60" r="3"/></g><g fill="#8d939d"><rect x="40" y="18" width="38" height="4"/><rect x="40" y="38" width="38" height="4"/><rect x="40" y="58" width="38" height="4"/></g>',
  mes: '<g fill="#18a558"><rect x="10" y="20" width="24" height="40" rx="6"/><rect x="38" y="20" width="24" height="40" rx="6"/><circle cx="80" cy="40" r="14"/></g>',
  gpu: '<rect x="12" y="22" width="76" height="36" rx="3" fill="#2b303a"/><circle cx="34" cy="40" r="12" fill="#6d737d"/><circle cx="66" cy="40" r="12" fill="#6d737d"/><circle cx="34" cy="40" r="4" fill="#2b303a"/><circle cx="66" cy="40" r="4" fill="#2b303a"/><rect x="20" y="58" width="40" height="6" fill="#e2b34a"/>',
  cloud: '<path d="M26 60a16 16 0 0 1 2-32 22 22 0 0 1 42-4 18 18 0 0 1 4 36z" fill="#cfe3f5" stroke="#3d7ab6" stroke-width="3"/>',
  device: '<rect x="20" y="16" width="60" height="48" rx="4" fill="#d7dbe0" stroke="#6d737d" stroke-width="2"/><rect x="28" y="24" width="44" height="20" fill="#8d939d"/><circle cx="34" cy="54" r="4" fill="#4caf50"/>',
};
/** 설비·기기의 아이콘 이름. 기준정보에 없는 기기는 이름으로 짐작한다. */
P.iconName = (ref) => {
  const e = P.eq(ref);
  if (e) return e.icon;
  const n = String(ref).replace(/\s/g, "").toUpperCase();
  if (n === "PLC") return "plc";
  if (/MOBILE|모바일|휴대/.test(n)) return "phone";
  if (/스캐너|SCANNER/.test(n)) return "scanner";
  if (/모니터|MONITOR/.test(n)) return "monitor";
  if (/태블릿|TABLET/.test(n)) return "tablet";
  if (/GPU/.test(n)) return "gpu";
  if (/MES/.test(n)) return "mes";
  if (/EDGE|SERVER|서버/.test(n)) return "server";
  if (/클라우드|CLOUD/.test(n)) return "cloud";
  if (/PC|POP|단말/.test(n)) return "pc";
  return "device";
};
P.iconSvg = (name, x, y, w, h) => `<svg x="${x}" y="${y}" width="${w}" height="${h}" viewBox="0 0 100 80" preserveAspectRatio="xMidYMid meet">${ICONS[name] || ICONS.device}</svg>`;
P.iconHtml = (name) => `<svg viewBox="0 0 100 80">${ICONS[name] || ICONS.device}</svg>`;

// ---------------------------------------------------------------- 구성 자료(상태)와 실행 취소
/** 처음 상태: 양식의 틀만 있고(상위 시스템 3개) 집계 장치·설비는 비어 있다. */
P.blank = () => ({
  upper: [{ id: "u1", name: "AI Server" }, { id: "u2", name: "MES" }, { id: "u3", name: "Edge PC" }],
  upperLink: "OPC-UA", officeLink: "TCP-IP",
  groups: [],          // 수집 그룹: {id, collector, targets[], plc, port, data[]}
  inputs: [],          // 입력 장치(사람이 입력): {id, ref, title, data[]}
  office: [],          // 사무실 기기: {id, ref}
  notes: [],           // 메모(노란 상자): {id, text}
  hwOff: {},           // HW 구성도 위치 다듬기: {상자 식별자: {dx, dy}}
  plan: { items: [], off: {} },   // 도면 위 설비: {id, ref, x, y, group}
  seq: 100,
});
/** 예시가 채워진 상태(양식 그림과 같은 구성). */
P.sample = () => {
  const s = P.blank();
  s.upper[0].side = { name: "GPU 서버", desc: "RTX 32GB x2" };
  s.notes = [{ id: "n1", text: "AI 분석 데이터\n최적 조건 반영" }];
  s.groups = [
    { id: "g1", collector: "dc", targets: ["mixer"], plc: true, port: "RS485", data: ["가동 시간", "비가동 시간", "혼합 온도", "혼합 속도"] },
    { id: "g2", collector: "dc", targets: ["scale"], plc: true, port: "RS232C", data: ["투입 중량", "투입 횟수"] },
    { id: "g3", collector: "dc", targets: ["tester"], plc: true, port: "RS485", data: ["경도", "탄력성", "점성"] },
  ];
  s.inputs = [{ id: "i1", ref: "tablet", title: "작업자", data: ["원료 종류", "투입량(kg)", "작업 일자", "품질 판정 결과"] }];
  s.office = [{ id: "o1", ref: "monitor" }, { id: "o2", ref: "PC - 생산팀" }, { id: "o3", ref: "Mobile" }];
  s.plan.items = [
    { id: "p1", ref: "dc", x: 1180, y: 250, group: "g1" }, { id: "p2", ref: "mixer", x: 1380, y: 250, group: "g1" },
    { id: "p3", ref: "dc", x: 130, y: 240, group: "g2" }, { id: "p4", ref: "scale", x: 300, y: 240, group: "g2" },
    { id: "p5", ref: "dc", x: 730, y: 680, group: "g3" }, { id: "p6", ref: "tester", x: 890, y: 680, group: "g3" },
    { id: "p7", ref: "monitor", x: 560, y: 1010, group: "" }, { id: "p8", ref: "tablet", x: 1600, y: 520, group: "" },
  ];
  return s;
};

P.S = P.blank();
P.key = "x";
const undoStack = [], redoStack = [];
const listeners = [];
P.on = (fn) => listeners.push(fn);
P.emit = () => listeners.forEach((fn) => fn());
P.count = { actions: 0 };                      // 조작 횟수(마우스 누름 + 글자 입력 확정)
P.save = () => { try { localStorage.setItem("bpa-proto-" + P.key, JSON.stringify({ S: P.S, extra: P.extra || null })); } catch (e) { /* 저장하지 못해도 화면은 쓴다 */ } };
P.load = () => {
  try {
    const v = JSON.parse(localStorage.getItem("bpa-proto-" + P.key) || "null");
    if (v && v.S && Array.isArray(v.S.upper)) { P.S = v.S; P.extra = v.extra || null; return true; }
  } catch (e) { /* 처음 상태로 시작 */ }
  return false;
};
/** 자료를 고친다. fn 이 false 를 돌려주면 바뀐 것이 없다고 보고 기록하지 않는다. */
P.change = (fn) => {
  const before = JSON.stringify({ S: P.S, extra: P.extra || null });
  if (fn(P.S) === false) return false;
  if (JSON.stringify({ S: P.S, extra: P.extra || null }) === before) return false;
  undoStack.push(before);
  if (undoStack.length > 200) undoStack.shift();
  redoStack.length = 0;
  P.save();
  P.emit();
  return true;
};
const restore = (from, to) => {
  if (!from.length) return;
  to.push(JSON.stringify({ S: P.S, extra: P.extra || null }));
  const v = JSON.parse(from.pop());
  P.S = v.S; P.extra = v.extra;
  P.save();
  P.emit();
};
P.undo = () => restore(undoStack, redoStack);
P.redo = () => restore(redoStack, undoStack);
P.canUndo = () => undoStack.length > 0;
P.canRedo = () => redoStack.length > 0;
P.reset = (state, extra) => P.change(() => { P.S = state; P.extra = extra || null; if (P.cfg && P.cfg.afterReset) P.cfg.afterReset(); });
P.newId = (prefix) => prefix + (P.S.seq++);

// ---------------------------------------------------------------- 구성을 고치는 함수(모든 시안이 같은 함수를 쓴다)
const M_ = {};
P.ops = M_;
M_.addUpper = (name, index) => P.change((S) => {
  name = String(name || "").trim();
  if (!name || S.upper.length >= 6) return false;
  const u = { id: P.newId("u"), name };
  S.upper.splice(index == null ? 0 : Math.max(0, Math.min(S.upper.length, index)), 0, u);
});
M_.removeUpper = (id) => P.change((S) => { if (S.upper.length <= 1) return false; S.upper = S.upper.filter((u) => u.id !== id); delete S.hwOff["upper:" + id]; });
M_.renameUpper = (id, name) => P.change((S) => { const u = S.upper.find((x) => x.id === id); if (!u || !String(name).trim()) return false; u.name = String(name).trim(); });
M_.moveUpper = (id, index) => P.change((S) => {
  const from = S.upper.findIndex((u) => u.id === id);
  if (from < 0) return false;
  const [u] = S.upper.splice(from, 1);
  S.upper.splice(Math.max(0, Math.min(S.upper.length, index > from ? index - 1 : index)), 0, u);
  S.upper.forEach((x) => delete S.hwOff["upper:" + x.id]);
});
M_.setSide = (id, name, desc) => P.change((S) => { const u = S.upper.find((x) => x.id === id); if (!u) return false; if (String(name || "").trim()) u.side = { name: String(name).trim(), desc: String(desc || "").trim() }; else delete u.side; });
M_.setLink = (which, text) => P.change((S) => { S[which === "office" ? "officeLink" : "upperLink"] = String(text || "").trim(); });
M_.addGroup = (ref, index) => { let id = null; P.change((S) => {
  if (!String(ref || "").trim() || S.groups.length >= 12) return false;
  id = P.newId("g");
  const g = { id, collector: ref, targets: [], plc: false, port: "", data: [] };
  S.groups.splice(index == null ? S.groups.length : Math.max(0, Math.min(S.groups.length, index)), 0, g);
}); return id; };
M_.removeGroup = (gid) => P.change((S) => { S.groups = S.groups.filter((g) => g.id !== gid); delete S.hwOff["g:" + gid]; S.plan.items.forEach((it) => { if (it.group === gid) it.group = ""; }); });
M_.moveGroup = (gid, index) => P.change((S) => {
  const from = S.groups.findIndex((g) => g.id === gid);
  if (from < 0) return false;
  const [g] = S.groups.splice(from, 1);
  S.groups.splice(Math.max(0, Math.min(S.groups.length, index > from ? index - 1 : index)), 0, g);
  S.groups.forEach((x) => delete S.hwOff["g:" + x.id]);
});
M_.setCollector = (gid, ref) => P.change((S) => { const g = S.groups.find((x) => x.id === gid); if (!g || !ref) return false; g.collector = ref; });
M_.addTarget = (gid, ref) => P.change((S) => { const g = S.groups.find((x) => x.id === gid); if (!g || !String(ref || "").trim() || g.targets.includes(ref) || g.targets.length >= 6) return false; g.targets.push(ref); });
M_.removeTarget = (gid, ref) => P.change((S) => { const g = S.groups.find((x) => x.id === gid); if (!g) return false; g.targets = g.targets.filter((t) => t !== ref); });
M_.moveTarget = (fromGid, ref, toGid) => P.change((S) => {
  const a = S.groups.find((x) => x.id === fromGid), b = S.groups.find((x) => x.id === toGid);
  if (!a || !b || a === b || b.targets.includes(ref)) return false;
  a.targets = a.targets.filter((t) => t !== ref); b.targets.push(ref);
});
M_.setPlc = (gid, on) => P.change((S) => { const g = S.groups.find((x) => x.id === gid); if (!g) return false; g.plc = !!on; if (g.plc && !g.port) g.port = "RS485"; });
M_.setPort = (gid, text) => P.change((S) => { const g = S.groups.find((x) => x.id === gid); if (!g) return false; g.port = String(text || "").trim(); });
M_.setData = (gid, lines) => P.change((S) => { const g = S.groups.find((x) => x.id === gid); if (!g) return false; g.data = lines.map((s) => s.trim()).filter(Boolean).slice(0, 20); });
M_.addInput = (ref) => P.change((S) => { if (!String(ref || "").trim() || S.inputs.length >= 4) return false; S.inputs.push({ id: P.newId("i"), ref, title: "작업자", data: [] }); });
M_.removeInput = (id) => P.change((S) => { S.inputs = S.inputs.filter((x) => x.id !== id); delete S.hwOff["in:" + id]; });
M_.setInputData = (id, lines) => P.change((S) => { const x = S.inputs.find((i) => i.id === id); if (!x) return false; x.data = lines.map((s) => s.trim()).filter(Boolean).slice(0, 20); });
M_.setInputTitle = (id, text) => P.change((S) => { const x = S.inputs.find((i) => i.id === id); if (!x) return false; x.title = String(text || "").trim(); });
M_.addOffice = (ref, index) => P.change((S) => {
  if (!String(ref || "").trim() || S.office.length >= 8 || S.office.some((o) => o.ref === ref)) return false;
  S.office.splice(index == null ? S.office.length : index, 0, { id: P.newId("o"), ref });
});
M_.removeOffice = (id) => P.change((S) => { S.office = S.office.filter((x) => x.id !== id); delete S.hwOff["of:" + id]; });
M_.moveOffice = (id, index) => P.change((S) => {
  const from = S.office.findIndex((o) => o.id === id);
  if (from < 0) return false;
  const [o] = S.office.splice(from, 1);
  S.office.splice(Math.max(0, Math.min(S.office.length, index > from ? index - 1 : index)), 0, o);
  S.office.forEach((x) => delete S.hwOff["of:" + x.id]);
});
M_.addNote = (text) => P.change((S) => { if (S.notes.length >= 2) return false; S.notes.push({ id: P.newId("n"), text: String(text || "메모").trim() }); });
M_.setNote = (id, text) => P.change((S) => { const n = S.notes.find((x) => x.id === id); if (!n) return false; if (String(text).trim()) n.text = String(text).trim(); else S.notes = S.notes.filter((x) => x.id !== id); });
M_.removeNote = (id) => P.change((S) => { S.notes = S.notes.filter((x) => x.id !== id); });
M_.setOffset = (map, id, dx, dy) => P.change((S) => {
  const o = map === "plan" ? S.plan.off : S.hwOff;
  if (Math.abs(dx) < 1 && Math.abs(dy) < 1) delete o[id]; else o[id] = { dx: Math.round(dx), dy: Math.round(dy) };
});
M_.clearOffsets = (map) => P.change((S) => { if (map === "plan") S.plan.off = {}; else S.hwOff = {}; });
/** 집계 장치로 쓸 수 있는 설비인가: 데이터 수집장치이거나, 이미 어느 수집 그룹의 집계 장치인 설비. */
P.isCollector = (ref, S) => { const e = P.eq(ref); return !!(e && e.icon === "gateway") || (S || P.S).groups.some((g) => g.collector === ref); };
/** 도면의 설비 a 를 집계 장치 b 의 수집 그룹에 넣는다(b 가 아직 그룹이 없으면 새 그룹을 만든다). */
const joinInto = (S, a, b) => {
  let g = S.groups.find((x) => x.id === b.group && x.collector === b.ref);
  if (!g) {
    g = { id: "g" + (S.seq++), collector: b.ref, targets: [], plc: false, port: "", data: [] };
    S.groups.push(g);
    b.group = g.id;
  }
  if (a.group && a.group !== g.id) {                      // 다른 그룹에서 옮겨 온다: 그 그룹에 같은 설비가 더 놓여 있지 않으면 대상에서도 뺀다
    const old = S.groups.find((x) => x.id === a.group);
    if (old && !S.plan.items.some((i) => i !== a && i.group === old.id && i.ref === a.ref)) old.targets = old.targets.filter((t) => t !== a.ref);
  }
  if (a.ref !== g.collector && !g.targets.includes(a.ref)) g.targets.push(a.ref);
  a.group = g.id;
};
/** 도면에 설비를 놓는다. joinId(집계 장치 표시)가 있으면 그 집계 영역에 넣는다. 없으면 그 설비를 쓰는 수집 그룹 가운데
    아직 도면에 그 설비가 없는 첫 그룹에 붙이고, 그런 그룹이 없는 집계 장치는 새 수집 그룹(집계 영역)을 만든다. */
M_.placeItem = (ref, x, y, joinId) => { let id = null; P.change((S) => {
  if (!P.eq(ref) || S.plan.items.length >= 40) return false;
  id = "p" + (S.seq++);
  const it = { id, ref, x: Math.round(x), y: Math.round(y), group: "" };
  S.plan.items.push(it);
  const to = joinId && S.plan.items.find((i) => i.id === joinId);
  if (to) { joinInto(S, it, to); return; }
  const g = S.groups.filter((u) => u.collector === ref || u.targets.includes(ref)).find((u) => !S.plan.items.some((o) => o !== it && o.group === u.id && o.ref === ref));
  if (g) it.group = g.id;
  else if (P.isCollector(ref, S)) { const n = { id: "g" + (S.seq++), collector: ref, targets: [], plc: false, port: "", data: [] }; S.groups.push(n); it.group = n.id; }
}); return id; };
/** 도면 위 설비를 옮긴다. joinId 가 있으면 그 집계 영역에 넣는다. */
M_.moveItem = (id, x, y, joinId) => P.change((S) => {
  const it = S.plan.items.find((i) => i.id === id);
  if (!it) return false;
  it.x = Math.round(x); it.y = Math.round(y);
  const to = joinId && S.plan.items.find((i) => i.id === joinId);
  if (to && to !== it) joinInto(S, it, to);
});
M_.removeItem = (id) => P.change((S) => { S.plan.items = S.plan.items.filter((i) => i.id !== id); });
/** 도면 위 설비의 집계 영역(수집 그룹)을 바꾼다. 빈 값이면 영역에서 뺀다. */
M_.setItemGroup = (id, gid) => P.change((S) => {
  const it = S.plan.items.find((i) => i.id === id);
  if (!it) return false;
  const g = S.groups.find((x) => x.id === gid);
  if (g && it.ref !== g.collector && !g.targets.includes(it.ref)) g.targets.push(it.ref);
  it.group = g ? g.id : "";
});
/** 도면 위에서 pt(도면 좌표) 가까이에 있는 집계 장치 표시(없으면 null). skipId 는 끄는 설비 자신. */
P.collectorNear = (S, x, y, skipId, limit) => {
  let best = null, bd = limit || 300;
  S.plan.items.forEach((i) => {
    if (i.id === skipId || !P.isCollector(i.ref, S)) return;
    const g = S.groups.find((q) => q.id === i.group);
    if (g && g.collector !== i.ref) return;
    const d = Math.hypot(i.x - x, i.y - y);
    if (d < bd) { bd = d; best = i; }
  });
  return best;
};
/** 집계 영역의 이름(고르기 목록용): "데이터 수집장치 · 가공실". */
P.groupLabel = (g, S) => {
  S = S || P.S;
  const it = S.plan.items.find((i) => i.group === g.id && i.ref === g.collector);
  const n = S.groups.filter((x) => x.collector === g.collector).indexOf(g) + 1;
  return P.nameOf(g.collector) + (S.groups.filter((x) => x.collector === g.collector).length > 1 ? " " + n : "") + (it ? " · " + P.roomAt(it.x, it.y) : "") + (g.targets.length ? " (" + g.targets.map(P.nameOf).join(", ") + ")" : "");
};
/** 그림에 쓰인 횟수(설비 목록의 표시). */
P.usage = (ref, S) => {
  S = S || P.S;
  let n = 0;
  S.groups.forEach((g) => { if (g.collector === ref) n++; n += g.targets.filter((t) => t === ref).length; });
  n += S.inputs.filter((i) => i.ref === ref).length + S.office.filter((o) => o.ref === ref).length;
  return n;
};
P.planUsage = (ref, S) => (S || P.S).plan.items.filter((i) => i.ref === ref).length;

// ---------------------------------------------------------------- 2.1 HW 구성도: 자리 계산(양식: 위에 상위 시스템, 틀 안에 집계 장치 열과 입력 장치, 오른쪽에 사무실 기기)
const W = 2400, M = 70;
P.W = W;
P.textW = (s, size) => { let w = 0; for (const ch of String(s)) w += /[ᄀ-￿]/.test(ch) ? size : size * 0.58; return w; };
/** 사무실 선이 나가는 상위 시스템: MES 가 있으면 MES, 없으면 맨 아래에서 둘째, 그것도 없으면 맨 아래. */
P.officeSource = (ups) => ups.find((b) => /MES/i.test(b.name)) || ups[ups.length - 2] || ups[ups.length - 1] || null;
P.qtyMark = (ref, S) => { const e = P.eq(ref); return e && e.qty > 1 && P.usage(ref, S) === 1 ? " x" + e.qty : ""; };

P.layoutHW = function (S, o) {
  o = o || {};
  const edit = !!o.slots;
  const boxes = [], lines = [], labels = [], slots = [];
  const offOf = (id) => (!o.noOffsets && S.hwOff[id]) || { dx: 0, dy: 0 };
  const mv = (b, id) => { const d = offOf(id || b.id); b.x += d.dx; b.y += d.dy; return b; };
  const FX0 = M, FX1 = W - 600, cx = (FX0 + FX1) / 2;
  const UW = 480, UH = 96, UG = 46, CG = 36, PAD = 40;
  const inner = FX1 - FX0 - PAD * 2;

  boxes.push(mv({ id: "legend", kind: "legend", x: W - M - 520, y: 50, w: 520, h: 70 }));

  // 상위 시스템(위에서 아래)
  let y = 50;
  if (edit) { slots.push({ id: "slot:upper-add", kind: "add", x: cx - UW / 2, y, w: UW, h: 70, text: "+ 상위 시스템", accept: ["upper-new"], always: true }); y += 100; }
  const ups = [];
  S.upper.forEach((u, i) => {
    slots.push({ id: "slot:upper:" + i, kind: "bar", x: cx - UW / 2, y: y - UG / 2 - 8, w: UW, h: 16, accept: ["upper", "upper-new"], index: i });
    const b = mv({ id: "upper:" + u.id, kind: "upper", x: cx - UW / 2, y, w: UW, h: UH, name: u.name, uid: u.id, index: i });
    ups.push(b); boxes.push(b);
    if (u.side) boxes.push(mv({ id: "side:" + u.id, kind: "side", x: b.x - 80 - 430, y: b.y, w: 430, h: UH, name: u.side.name, desc: u.side.desc, uid: u.id }));
    y += UH + UG;
  });
  slots.push({ id: "slot:upper:" + S.upper.length, kind: "bar", x: cx - UW / 2, y: y - UG / 2 - 8, w: UW, h: 16, accept: ["upper", "upper-new"], index: S.upper.length });
  const upperBottom = y - UG;
  S.notes.forEach((n, i) => {
    const at = ups[Math.min(i, ups.length - 1)] || { x: cx - UW / 2, y: 50, w: UW };
    boxes.push(mv({ id: "note:" + n.id, kind: "note", x: i % 2 ? at.x - 60 - 340 : at.x + at.w + 60, y: at.y - 8, w: 340, h: 112, text: n.text, nid: n.id }));
  });

  // 집계 장치 열
  const perRow = Math.max(1, Math.min(4, o.perRow || 3));
  const cw = (inner - CG * (perRow - 1)) / perRow;
  const frameTop = upperBottom + 130;
  const cols = S.groups.map((g) => {
    const body = Math.max(220, g.data.length * 31 + 20);
    const ch = 54 + body + 12;
    const wrapH = 14 + ch + (g.plc ? 150 : edit ? 70 : 0) + 14;
    let h = wrapH;
    g.targets.forEach((t, i) => { h += (i ? 18 : 44) + 230; });
    if (edit) h += (g.targets.length ? 18 : 44) + 76;
    return { g, body, ch, wrapH, h };
  });
  if (edit) cols.push({ add: true, h: 300 });
  let rowY = frameTop + 54, contentBottom = rowY;
  const colBoxes = [];
  for (let r = 0; r * perRow < cols.length; r++) {
    const row = cols.slice(r * perRow, (r + 1) * perRow);
    const rowH = Math.max(...row.map((c) => c.h));
    const x0 = FX0 + PAD + (inner - (row.length * cw + (row.length - 1) * CG)) / 2;
    row.forEach((c, k) => {
      const x = x0 + k * (cw + CG), gi = r * perRow + k;
      if (!c.add || S.groups.length) slots.push({ id: "slot:colpos:" + gi, kind: "bar", x: x - CG / 2 - 8, y: rowY, w: 16, h: rowH, accept: ["col"], index: gi });
      if (c.add) {
        slots.push({ id: "slot:newcol", kind: "add", x, y: rowY, w: cw, h: 300, text: "+ 집계 장치", sub: "설비를 끌어 놓거나 눌러서 고릅니다", accept: ["eq"], always: true });
        contentBottom = Math.max(contentBottom, rowY + 300);
        return;
      }
      const g = c.g, id = "g:" + g.id, d = offOf(id), bx = x + d.dx, by = rowY + d.dy;
      const wrap = { id, kind: "wrap", x: bx, y: by, w: cw, h: c.wrapH, color: P.kindOf(g.collector), gid: g.id, index: gi };
      const col = { id: "col:" + g.id, kind: "collector", x: bx + 14, y: by + 14, w: cw - 28, h: c.ch, body: c.body, ref: g.collector, lines: g.data, gid: g.id };
      boxes.push(wrap, col);
      colBoxes.push(wrap);
      const ccx = bx + cw / 2;
      if (g.plc) {
        const p = { id: "plc:" + g.id, kind: "plc", x: bx + 14, y: col.y + col.h, w: cw - 28, h: 150, port: g.port, gid: g.id };
        boxes.push(p);
      } else if (edit) slots.push({ id: "slot:plc:" + g.id, kind: "add", x: bx + 14, y: col.y + col.h + 10, w: cw - 28, h: 56, text: "+ PLC", accept: [], always: true, gid: g.id, small: true });
      let ty = by + c.wrapH, prevBottom = ty;
      g.targets.forEach((t, i) => {
        ty += i ? 18 : 44;
        const tb = { id: "t:" + g.id + ":" + i, kind: "target", x: bx, y: ty, w: cw, h: 230, ref: t, gid: g.id, color: P.kindOf(t) };
        boxes.push(tb); colBoxes.push(tb);
        lines.push({ pts: [[ccx, prevBottom], [ccx, ty]], color: P.COLORS.wire, dash: "" });
        ty += 230; prevBottom = ty;
      });
      if (edit) {
        ty += g.targets.length ? 18 : 44;
        slots.push({ id: "slot:target:" + g.id, kind: "add", x: bx, y: ty, w: cw, h: 76, text: "+ 대상 설비", accept: ["eq", "target"], always: true, gid: g.id });
        ty += 76;
      }
      contentBottom = Math.max(contentBottom, ty);
    });
    rowY += rowH + 60;
  }
  if (!cols.length) contentBottom = frameTop + 54 + 180;

  // 입력 장치(틀 안 아래)
  let inY = Math.max(contentBottom, rowY - 60) + 56;
  const inBoxes = [];
  const kIn = Math.min(2, S.inputs.length) || 1, iw = (inner - CG * (kIn - 1)) / kIn;
  for (let r = 0; r * kIn < S.inputs.length; r++) {
    const row = S.inputs.slice(r * kIn, (r + 1) * kIn);
    const rh = Math.max(...row.map((x) => Math.max(230, x.data.length * 31 + 70)));
    row.forEach((x, k) => {
      const b = mv({ id: "in:" + x.id, kind: "input", x: FX0 + PAD + k * (iw + CG), y: inY, w: iw, h: rh, ref: x.ref, title: x.title, lines: x.data, iid: x.id, color: P.kindOf(x.ref) });
      boxes.push(b); inBoxes.push(b);
    });
    inY += rh + 30;
  }
  if (edit) { slots.push({ id: "slot:input", kind: "add", x: FX0 + PAD, y: inY, w: inner, h: 76, text: "+ 입력 장치", sub: "작업자가 입력하는 태블릿 등", accept: ["eq"], always: true }); inY += 76 + 30; }
  const insideBottom = S.inputs.length || edit ? inY - 30 : Math.max(contentBottom, rowY - 60);

  // 틀: 안의 상자를 모두 감싼다(옮긴 상자가 밖으로 나가면 틀도 넓어진다)
  const inside = colBoxes.concat(inBoxes);
  const fr = { id: "frame", kind: "frame", x: FX0, y: frameTop, w: FX1 - FX0, h: insideBottom + 50 - frameTop };
  inside.forEach((b) => {
    const x1 = Math.max(fr.x + fr.w, b.x + b.w + PAD), y1 = Math.max(fr.y + fr.h, b.y + b.h + 50);
    fr.x = Math.min(fr.x, b.x - PAD); fr.y = Math.min(fr.y, b.y - 54);
    fr.w = x1 - fr.x; fr.h = y1 - fr.y;
  });
  fr.empty = !S.groups.length && !S.inputs.length;
  boxes.unshift(fr);

  // 사무실 기기(틀 오른쪽)
  const busX = fr.x + fr.w + 80, ox = busX + 80;
  let oy = fr.y + 30;
  const ofBoxes = [];
  S.office.forEach((x, i) => {
    slots.push({ id: "slot:officepos:" + i, kind: "bar", x: ox, y: oy - 19, w: 300, h: 12, accept: ["office"], index: i });
    const b = mv({ id: "of:" + x.id, kind: "office", x: ox, y: oy, w: 300, h: 210, ref: x.ref, oid: x.id, color: P.kindOf(x.ref), index: i });
    boxes.push(b); ofBoxes.push(b);
    oy += 210 + 26;
  });
  if (S.office.length) slots.push({ id: "slot:officepos:" + S.office.length, kind: "bar", x: ox, y: oy - 19, w: 300, h: 12, accept: ["office"], index: S.office.length });
  if (edit) slots.push({ id: "slot:office", kind: "add", x: ox, y: oy, w: 300, h: 76, text: "+ 사무실 기기", accept: ["eq"], always: true });

  // 선: 상위 시스템 사이, 집계 선(맨 아래 상위 시스템에서 각 열로), 사무실 선
  const cxOf = (b) => b.x + b.w / 2, cyOf = (b) => b.y + b.h / 2;
  for (let i = 0; i + 1 < ups.length; i++) {
    const a = ups[i], b = ups[i + 1], my = (a.y + a.h + b.y) / 2;
    lines.push({ pts: cxOf(a) === cxOf(b) ? [[cxOf(a), a.y + a.h], [cxOf(b), b.y]] : [[cxOf(a), a.y + a.h], [cxOf(a), my], [cxOf(b), my], [cxOf(b), b.y]], color: "#7F7F7F", dash: "" });
  }
  boxes.filter((b) => b.kind === "side").forEach((sd) => {
    const u = ups.find((b) => b.uid === sd.uid);
    if (u) lines.push({ pts: [[sd.x + sd.w, cyOf(sd)], [u.x, cyOf(u)]], color: "#7F7F7F", dash: "", arrow: true });
  });
  const wraps = boxes.filter((b) => b.kind === "wrap");
  const last = ups[ups.length - 1];
  if (last && wraps.length) {
    const ex = cxOf(last), ey = last.y + last.h;
    const busY = Math.min(fr.y - 50, Math.min(...wraps.map((b) => b.y)) - 50);
    const xs = wraps.map(cxOf).concat([ex]);
    lines.push({ id: "bus", pts: [[ex, ey], [ex, busY]], color: P.COLORS.new, dash: "18 10" });
    lines.push({ pts: [[Math.min(...xs), busY], [Math.max(...xs), busY]], color: P.COLORS.new, dash: "18 10" });
    wraps.forEach((b) => lines.push({ pts: [[cxOf(b), busY], [cxOf(b), b.y]], color: P.COLORS.new, dash: "18 10", dots: [[cxOf(b), b.y]] }));
    labels.push(mv({ id: "link:upper", kind: "link", x: ex + 26, y: ey + 14, text: S.upperLink, which: "upper" }));
  }
  const src = P.officeSource(ups);
  const ends = ofBoxes.concat(inBoxes);
  if (src && ends.length) {
    const sx = src.x + src.w, sy = cyOf(src);
    const bx = Math.max(busX, sx + 60);
    lines.push({ id: "net", pts: [[sx, sy], [bx, sy], [bx, Math.max(...ends.map(cyOf))]], color: P.COLORS.net, dash: "4 10", round: true });
    ofBoxes.forEach((b) => lines.push({ pts: [[bx, cyOf(b)], [b.x + 30, cyOf(b)]], color: P.COLORS.net, dash: "4 10", round: true, dots: [[bx, cyOf(b)]] }));
    inBoxes.forEach((b) => lines.push({ pts: [[bx, cyOf(b)], [b.x + b.w, cyOf(b)]], color: P.COLORS.net, dash: "4 10", round: true, dots: [[bx, cyOf(b)]] }));
    labels.push(mv({ id: "link:office", kind: "link", x: Math.min(bx - 190, sx + 420), y: sy - 56, text: S.officeLink, which: "office" }));
  }

  // 그림 크기: 요소가 밖으로 나가면 그만큼 넓힌다
  let x0 = 0, y0 = 0, x1 = W, y1 = 0;
  const grow = (b) => { x0 = Math.min(x0, b.x - 30); y0 = Math.min(y0, b.y - 30); x1 = Math.max(x1, b.x + b.w + 30); y1 = Math.max(y1, b.y + b.h + M); };
  boxes.forEach(grow);
  slots.filter((s) => s.always).forEach(grow);
  labels.forEach((l) => grow({ x: l.x, y: l.y, w: P.textW(l.text, 28) + 40, h: 46 }));
  lines.forEach((l) => l.pts.forEach((p) => grow({ x: p[0], y: p[1], w: 0, h: 0 })));
  return { w: x1 - x0, h: y1 - y0, x0, y0, boxes, lines, labels, slots, frame: fr };
};

// ---------------------------------------------------------------- 그리기(SVG 글자열)
const T = (x, y, s, size, o) => {
  o = o || {};
  return `<text x="${x}" y="${y}" font-size="${size}" font-weight="${o.bold ? "bold" : "normal"}" text-anchor="${o.anchor || "middle"}" dominant-baseline="central" fill="${o.fill || P.COLORS.ink}"${o.cls ? ` class="${o.cls}"` : ""}>${P.esc(s)}</text>`;
};
const R = (b, attrs) => `<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" ${attrs}/>`;
const HIT = (b) => R(b, 'fill="transparent" class="eh" rx="6"');
const linesText = (x, y, h, list, size, lh) => {
  const top = y + (h - list.length * lh) / 2 + lh / 2;
  return list.map((s, i) => T(x, top + i * lh, s, size)).join("");
};
const LINK_FILL = (t) => (/OPC/i.test(t) ? "#F4B6C2" : /TCP/i.test(t) ? "#9DC3E6" : "#D9D2E9");
P.pillBox = (l) => ({ x: l.x, y: l.y, w: Math.max(90, P.textW(l.text || "선 표기", 28) + 44), h: 46 });

function drawLines(geo) {
  return geo.lines.map((l) => {
    const pts = l.pts.map((p) => p.join(",")).join(" ");
    let s = l.sel ? `<polyline points="${pts}" fill="none" stroke="#2e75b6" stroke-opacity="0.3" stroke-width="18" stroke-linejoin="round"/>` : "";
    s += `<polyline points="${pts}" fill="none" stroke="${l.color}" stroke-width="4"${l.dash ? ` stroke-dasharray="${l.dash}"` : ""}${l.round ? ' stroke-linecap="round"' : ""}/>`;
    if (l.eid) s += `<polyline points="${pts}" fill="none" stroke="transparent" stroke-width="30" data-id="${l.eid}" data-kind="edge" class="edgeHit"/>`;
    (l.dots || []).forEach((d) => { s += `<circle cx="${d[0]}" cy="${d[1]}" r="10" fill="${l.color}"/>`; });
    if (l.arrow) {
      const a = l.pts[l.pts.length - 2], b = l.pts[l.pts.length - 1], ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
      const p = (d, w) => [b[0] - d * Math.cos(ang) + w * Math.sin(ang), b[1] - d * Math.sin(ang) - w * Math.cos(ang)].join(",");
      s += `<polygon points="${b.join(",")} ${p(26, 12)} ${p(26, -12)}" fill="${l.color}"/>`;
    }
    return s;
  }).join("");
}
function drawLabels(geo, o) {
  return geo.labels.map((l) => {
    const b = P.pillBox(l), empty = !l.text;
    if (empty && !o.edit) return "";
    return `<g data-id="${l.id}" data-kind="link" class="edit"><rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="23" fill="${empty ? "#f0f1f4" : LINK_FILL(l.text)}"/>${T(b.x + b.w / 2, b.y + b.h / 2, l.text || "선 표기", 28, { bold: true, fill: empty ? "#8a909c" : P.COLORS.ink })}</g>`;
  }).join("");
}
function drawSlots(geo, o) {
  if (!o.edit) return "";
  return geo.slots.map((s) => {
    const can = o.dragType && s.accept.includes(o.dragType);
    if (s.kind === "bar") return can ? `<g class="bar" data-slot="${s.id}"><rect x="${s.x}" y="${s.y}" width="${s.w}" height="${s.h}" rx="6"/></g>` : "";
    if (o.dragType && !can) return `<g class="slot dim" data-slot="${s.id}" data-id="${s.id}" data-kind="slot"><rect x="${s.x}" y="${s.y}" width="${s.w}" height="${s.h}" rx="14"/>${T(s.x + s.w / 2, s.y + s.h / 2, s.text, 38, { bold: true })}</g>`;
    const two = s.sub && s.h > 120, fs = s.small ? 30 : 38;
    return `<g class="slot${can ? " can" : ""}" data-slot="${s.id}" data-id="${s.id}" data-kind="slot"><rect x="${s.x}" y="${s.y}" width="${s.w}" height="${s.h}" rx="14"/>${T(s.x + s.w / 2, s.y + s.h / 2 - (two ? 24 : 0), s.text, fs, { bold: true })}${two ? T(s.x + s.w / 2, s.y + s.h / 2 + 30, s.sub, 27) : ""}</g>`;
  }).join("");
}
const dashRect = (b, color, sw, dash, fill) => R(b, `fill="${fill || "#fff"}" stroke="${color}" stroke-width="${sw}" stroke-dasharray="${dash}"`);

P.drawHW = function (svg, geo, o) {
  o = o || {};
  const S = o.state || P.S, C = P.COLORS, kc = (k) => (k === "new" ? C.new : C.existing);
  const cls = (b) => (o.dim && o.dim(b.id) ? ' class="dim"' : o.glow && o.glow(b.id) ? ' class="glow"' : "");
  let h = "";
  const fr = geo.frame;
  if (!fr.hidden) h += `<g data-id="frame" data-kind="frame">${R(fr, `rx="44" fill="#fff" stroke="${C.frame}" stroke-width="4"`)}${fr.empty && !o.edit ? T(fr.x + fr.w / 2, fr.y + fr.h / 2, "집계 장치가 없습니다", 30, { fill: "#8a909c" }) : ""}</g>`;
  h += drawLines(geo);
  for (const b of geo.boxes) {
    const cx = b.x + b.w / 2, cy = b.y + b.h / 2;
    if (b.kind === "frame") continue;
    if (b.kind === "legend") {
      h += `<g data-id="legend" data-kind="legend"${cls(b)}>${R(b, 'fill="#fff" stroke="#A6A6A6" stroke-width="2"')}`;
      h += dashRect({ x: b.x + 20, y: b.y + 20, w: 54, h: 30 }, C.new, 3, "8 5") + T(b.x + 84, cy, ": 신규도입장비", 24, { bold: true, anchor: "start" });
      h += dashRect({ x: b.x + 290, y: b.y + 20, w: 54, h: 30 }, C.existing, 3, "8 5") + T(b.x + 354, cy, ": 기존 장비", 24, { bold: true, anchor: "start" }) + "</g>";
    } else if (b.kind === "upper") {
      const ic = /MES|EDGE|GPU|클라우드|CLOUD/i.test(b.name) ? P.iconName(b.name) : "";
      h += `<g data-id="${b.id}" data-kind="upper"${cls(b)}>${R(b, `rx="${b.h * 0.45}" fill="#fff" stroke="#7F7F7F" stroke-width="4"`)}`;
      if (ic) h += P.iconSvg(ic, b.x + 36, b.y + 14, 100, b.h - 28);
      h += T(cx + (ic ? 40 : 0), cy, b.name, 40, { bold: true }) + "</g>";
    } else if (b.kind === "side") {
      h += `<g data-id="${b.id}" data-kind="side"${cls(b)}>${R(b, 'rx="12" fill="#fff" stroke="#18a558" stroke-width="4"')}${P.iconSvg("gpu", b.x + 14, b.y + 14, 90, b.h - 28)}`;
      h += T(cx + 44, b.desc ? cy - 16 : cy, b.name, 34, { bold: true }) + (b.desc ? T(cx + 44, cy + 24, b.desc, 22, { fill: "#18a558" }) : "") + "</g>";
    } else if (b.kind === "note") {
      const ls = String(b.text).split("\n").slice(0, 3);
      h += `<g data-id="${b.id}" data-kind="note" class="edit${o.dim && o.dim(b.id) ? " dim" : ""}">${R(b, 'fill="#FFE94D" stroke="#C9A800" stroke-width="2"')}${ls.map((s, i) => T(cx, b.y + b.h / 2 + (i - (ls.length - 1) / 2) * 30, s, 24, { bold: true })).join("")}</g>`;
    } else if (b.kind === "wrap") {
      h += `<g data-id="${b.id}" data-kind="wrap"${cls(b)}>${dashRect(b, kc(b.color), 4, "16 9")}</g>`;
    } else if (b.kind === "collector") {
      const name = P.nameOf(b.ref) + P.qtyMark(b.ref, S);
      h += `<g data-id="${b.id}" data-kind="collector"${cls(b)}>${dashRect(b, "#8c8c8c", 2.5, "9 6")}${T(cx, b.y + 30, name, 30, { bold: true })}${P.iconSvg(P.iconName(b.ref), b.x + 14, b.y + 62, 180, b.body - 20)}`;
      const dx = b.x + 205, dw = b.w - 215, dbox = { x: dx, y: b.y + 56, w: dw, h: b.body };
      h += `<g data-id="data:${b.gid}" data-kind="data" class="edit">${HIT(dbox)}${b.lines.length ? linesText(dx + dw / 2, dbox.y, dbox.h, b.lines, 24, 31) : o.edit ? T(dx + dw / 2, dbox.y + dbox.h / 2, "+ 데이터 항목", 30, { fill: "#6b7382", bold: true }) : ""}</g></g>`;
    } else if (b.kind === "plc") {
      h += `<g data-id="${b.id}" data-kind="plc"${cls(b)}>${HIT(b)}${b.free ? "" : `<line x1="${cx}" y1="${b.y}" x2="${cx}" y2="${b.y + 46}" stroke="${C.wire}" stroke-width="4"/>`}${P.iconSvg("plc", cx - 95, b.y + 40, 190, 104)}${T(b.x + 70, b.y + 94, "PLC", 30, { bold: true })}`;
      if (!b.free) h += `<g data-id="port:${b.gid}" data-kind="port" class="edit">${HIT({ x: cx + 8, y: b.y + 4, w: 170, h: 38 })}${T(cx + 18, b.y + 23, b.port || (o.edit ? "+ 통신 방식" : ""), b.port ? 24 : 26, { bold: true, anchor: "start", fill: b.port ? C.wire : "#6b7382" })}</g>`;
      h += "</g>";
    } else if (b.kind === "target") {
      h += `<g data-id="${b.id}" data-kind="target"${cls(b)}>${dashRect(b, kc(b.color), 4, "16 9")}${T(cx, b.y + 36, P.nameOf(b.ref) + P.qtyMark(b.ref, S), 30, { bold: true })}${P.iconSvg(P.iconName(b.ref), cx - 110, b.y + 64, 220, 150)}</g>`;
    } else if (b.kind === "input") {
      const dbox = { x: b.x + b.w * 0.55, y: b.y + 18, w: b.w * 0.42, h: b.h - 36 }, px = b.x + b.w * (b.w > 1000 ? 0.36 : 0.33);
      h += `<g data-id="${b.id}" data-kind="input"${cls(b)}>${dashRect(b, kc(b.color), 4, "16 9")}`;
      h += `<g data-id="intitle:${b.iid}" data-kind="title" class="edit">${HIT({ x: b.x + 10, y: cy - 30, w: b.w * 0.16, h: 60 })}${T(b.x + b.w * 0.09, cy, b.title || (o.edit ? "+ 입력자" : ""), 28, { fill: b.title ? C.ink : "#6b7382", bold: !b.title })}</g>`;
      h += P.iconSvg(P.iconName(b.ref), px - 95, cy - 90, 190, 126) + T(px, cy + 62, P.nameOf(b.ref) + P.qtyMark(b.ref, S), 28, { bold: true });
      h += `<g data-id="indata:${b.iid}" data-kind="data" class="edit">${dashRect(dbox, "#8c8c8c", 2.5, "9 6").replace("<rect ", '<rect class="eh" ')}${b.lines.length ? linesText(dbox.x + dbox.w / 2, dbox.y, dbox.h, b.lines, 24, 31) : o.edit ? T(dbox.x + dbox.w / 2, dbox.y + dbox.h / 2, "+ 데이터 항목", 30, { fill: "#6b7382", bold: true }) : ""}</g></g>`;
    } else if (b.kind === "office") {
      h += `<g data-id="${b.id}" data-kind="office"${cls(b)}>${HIT(b)}${P.iconSvg(P.iconName(b.ref), cx - 100, b.y + 4, 200, 150)}${T(cx, b.y + 182, P.nameOf(b.ref) + P.qtyMark(b.ref, S), 28, { bold: true })}</g>`;
    }
  }
  h += drawLabels(geo, o) + drawSlots(geo, o);
  if (o.selected) {
    const b = geo.boxes.find((x) => x.id === o.selected) || geo.labels.map((l) => Object.assign({ id: l.id }, P.pillBox(l))).find((x) => x.id === o.selected);
    if (b) h += `<rect class="sel" x="${b.x - 9}" y="${b.y - 9}" width="${b.w + 18}" height="${b.h + 18}" rx="10"/>`;
  }
  svg.setAttribute("viewBox", `${geo.x0} ${geo.y0} ${geo.w} ${geo.h}`);
  svg.innerHTML = `<rect x="${geo.x0}" y="${geo.y0}" width="${geo.w}" height="${geo.h}" fill="#fff" data-bg="1"/>` + h;
};

// ---------------------------------------------------------------- 2.7.1 데이터 집계 포인트: 도면(예시 평면도) 위 설비, 집계 영역, 상위 시스템과 선
P.PLAN = { w: 2260, h: 1180, rooms: [
  { name: "원료 창고", x: 0, y: 0, w: 420, h: 520 }, { name: "전처리실", x: 420, y: 0, w: 560, h: 520 },
  { name: "가공실", x: 980, y: 0, w: 760, h: 700 }, { name: "포장실", x: 1740, y: 0, w: 520, h: 700 },
  { name: "냉장 창고", x: 0, y: 520, w: 420, h: 660 }, { name: "검사실", x: 420, y: 520, w: 560, h: 330 },
  { name: "사무실", x: 420, y: 850, w: 560, h: 330 }, { name: "출하장", x: 980, y: 700, w: 1280, h: 480 },
] };
P.roomAt = (x, y) => { const r = P.PLAN.rooms.find((q) => x >= q.x && x < q.x + q.w && y >= q.y && y < q.y + q.h); return r ? r.name : ""; };
P.CARD = { w: 150, h: 120 };

P.layoutCollect = function (S, o) {
  o = o || {};
  const edit = !!o.slots;
  const boxes = [], lines = [], labels = [], slots = [];
  const offOf = (id) => (!o.noOffsets && S.plan.off[id]) || { dx: 0, dy: 0 };
  const mv = (b) => { const d = offOf(b.id); b.x += d.dx; b.y += d.dy; return b; };
  const cx = W / 2, UW = 400, UH = 80, UG = 30;
  let y = 40;
  if (edit) { slots.push({ id: "slot:upper-add", kind: "add", x: cx - UW / 2, y, w: UW, h: 58, text: "+ 상위 시스템", accept: ["upper-new"], always: true }); y += 82; }
  const ups = [];
  S.upper.forEach((u, i) => {
    slots.push({ id: "slot:upper:" + i, kind: "bar", x: cx - UW / 2, y: y - UG / 2 - 7, w: UW, h: 14, accept: ["upper", "upper-new"], index: i });
    const b = mv({ id: "upper:" + u.id, kind: "upper", x: cx - UW / 2, y, w: UW, h: UH, name: u.name, uid: u.id, index: i, small: true });
    ups.push(b); boxes.push(b);
    y += UH + UG;
  });
  slots.push({ id: "slot:upper:" + S.upper.length, kind: "bar", x: cx - UW / 2, y: y - UG / 2 - 7, w: UW, h: 14, accept: ["upper", "upper-new"], index: S.upper.length });
  const PX = M, PY = y - UG + 130, PL = P.PLAN;
  const plan = { id: "plan", kind: "plan", x: PX, y: PY, w: PL.w, h: PL.h };
  boxes.unshift(plan);
  boxes.push(mv({ id: "legend", kind: "legend", x: PX, y: PY - 92, w: 520, h: 70 }));
  slots.push({ id: "slot:plan", kind: "plan", x: PX, y: PY, w: PL.w, h: PL.h, accept: ["eq", "item"], always: false });

  // 도면 위 설비(번호+사진)
  const items = S.plan.items.map((it) => {
    const e = P.eq(it.ref);
    const b = { id: "it:" + it.id, kind: "item", x: PX + it.x - P.CARD.w / 2, y: PY + it.y - P.CARD.h / 2, w: P.CARD.w, h: P.CARD.h, ref: it.ref, iid: it.id, group: it.group, no: e ? e.no : "", color: P.kindOf(it.ref) };
    return b;
  });
  // 집계 영역: 같은 수집 그룹의 설비를 감싸는 타원
  const areas = [];
  S.groups.forEach((g, gi) => {
    const ms = items.filter((b) => b.group === g.id);
    if (!ms.length) return;
    const x0 = Math.min(...ms.map((b) => b.x)), y0 = Math.min(...ms.map((b) => b.y));
    const x1 = Math.max(...ms.map((b) => b.x + b.w)), y1 = Math.max(...ms.map((b) => b.y + b.h));
    const rx = (x1 - x0) / 2 * 1.3 + 26, ry = (y1 - y0) / 2 * 1.3 + 26;
    const a = { id: "area:" + g.id, kind: "area", cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, rx, ry, color: P.kindOf(g.collector), gid: g.id, index: gi };
    a.x = a.cx - rx; a.y = a.cy - ry; a.w = rx * 2; a.h = ry * 2;
    areas.push(a);
  });
  boxes.push(...areas, ...items);

  // 선
  const cxOf = (b) => b.x + b.w / 2, cyOf = (b) => b.y + b.h / 2;
  for (let i = 0; i + 1 < ups.length; i++) lines.push({ pts: [[cxOf(ups[i]), ups[i].y + UH], [cxOf(ups[i + 1]), ups[i + 1].y]], color: "#7F7F7F", dash: "" });
  const last = ups[ups.length - 1];
  if (last && areas.length) {
    const ex = cxOf(last), ey = last.y + last.h, busY = PY - 46;
    const xs = areas.map((a) => a.cx).concat([ex]);
    lines.push({ pts: [[ex, ey], [ex, busY]], color: P.COLORS.new, dash: "18 10" });
    lines.push({ pts: [[Math.min(...xs), busY], [Math.max(...xs), busY]], color: P.COLORS.new, dash: "18 10" });
    areas.forEach((a) => lines.push({ pts: [[a.cx, busY], [a.cx, a.y]], color: P.COLORS.new, dash: "18 10", dots: [[a.cx, a.y]] }));
    labels.push(mv({ id: "link:upper", kind: "link", x: ex + 24, y: ey + 10, text: S.upperLink, which: "upper" }));
  }
  const src = P.officeSource(ups);
  const offRefs = new Set(S.office.map((x) => x.ref).concat(S.inputs.map((x) => x.ref)));
  const ends = items.filter((b) => offRefs.has(b.ref) && !b.group);
  if (src && ends.length) {
    const sy = cyOf(src), right = ends.filter((b) => cxOf(b) >= cxOf(src)), left = ends.filter((b) => cxOf(b) < cxOf(src));
    if (right.length) lines.push({ pts: [[src.x + src.w, sy], [Math.max(src.x + src.w, ...right.map(cxOf)), sy]], color: P.COLORS.net, dash: "4 10", round: true });
    if (left.length) lines.push({ pts: [[src.x, sy], [Math.min(src.x, ...left.map(cxOf)), sy]], color: P.COLORS.net, dash: "4 10", round: true });
    ends.forEach((b) => lines.push({ pts: [[cxOf(b), sy], [cxOf(b), b.y]], color: P.COLORS.net, dash: "4 10", round: true, dots: [[cxOf(b), b.y]] }));
    labels.push(mv({ id: "link:office", kind: "link", x: right.length ? src.x + src.w + 50 : src.x - 190, y: sy - 54, text: S.officeLink, which: "office" }));
  }
  // 범례 표: 도면에 놓인 설비
  const refs = [...new Set(S.plan.items.map((i) => i.ref))].map(P.eq).filter(Boolean).sort((a, b) => a.no - b.no);
  const table = { id: "table", kind: "table", x: M, y: PY + PL.h + 60, w: 1180, h: 70 + 56 + refs.length * 84, rows: refs };
  boxes.push(table);
  let x0 = 0, y0 = 0, x1 = W, y1 = table.y + (refs.length ? table.h : 0) + M;
  boxes.concat(labels.map((l) => P.pillBox(l))).forEach((b) => { x0 = Math.min(x0, b.x - 30); y0 = Math.min(y0, b.y - 30); x1 = Math.max(x1, b.x + b.w + 30); });
  return { w: x1 - x0, h: y1 - y0, x0, y0, boxes, lines, labels, slots, plan, areas, items };
};

P.drawCollect = function (svg, geo, o) {
  o = o || {};
  const C = P.COLORS, kc = (k) => (k === "new" ? C.new : C.existing), pl = geo.plan;
  const cls = (b) => (o.dim && o.dim(b.id) ? ' class="dim"' : o.glow && o.glow(b.id) ? ' class="glow"' : "");
  let h = `<g data-id="plan" data-kind="plan">${R(pl, 'fill="#fff" stroke="#333" stroke-width="6"')}`;
  P.PLAN.rooms.forEach((r) => {
    h += `<rect x="${pl.x + r.x}" y="${pl.y + r.y}" width="${r.w}" height="${r.h}" fill="none" stroke="#333" stroke-width="4"/>` + T(pl.x + r.x + r.w / 2, pl.y + r.y + r.h - 40, r.name, 34, { fill: "#9aa0aa" });
  });
  if (o.edit && !geo.items.length) h += T(pl.x + pl.w / 2, pl.y + pl.h / 2, "설비 목록의 설비를 끌어 도면 위에 놓으십시오", 40, { fill: "#6b7382", bold: true });
  h += "</g>";
  geo.areas.forEach((a) => { h += `<ellipse data-id="${a.id}" data-kind="area" cx="${a.cx}" cy="${a.cy}" rx="${a.rx}" ry="${a.ry}" fill="${kc(a.color)}" fill-opacity="0.14" stroke="${kc(a.color)}" stroke-width="3"${cls(a)}/>`; });
  h += drawLines(geo);
  for (const b of geo.boxes) {
    const cx = b.x + b.w / 2, cy = b.y + b.h / 2;
    if (b.kind === "upper") {
      const ic = /MES|EDGE|GPU|클라우드|CLOUD/i.test(b.name) ? P.iconName(b.name) : "";
      h += `<g data-id="${b.id}" data-kind="upper"${cls(b)}>${R(b, `rx="${b.h * 0.45}" fill="#fff" stroke="#7F7F7F" stroke-width="4"`)}${ic ? P.iconSvg(ic, b.x + 30, b.y + 12, 84, b.h - 24) : ""}${T(cx + (ic ? 34 : 0), cy, b.name, 34, { bold: true })}</g>`;
    } else if (b.kind === "legend") {
      h += `<g data-id="legend" data-kind="legend">${R(b, 'fill="#fff" stroke="#A6A6A6" stroke-width="2"')}`;
      h += dashRect({ x: b.x + 20, y: b.y + 20, w: 54, h: 30 }, C.new, 3, "8 5") + T(b.x + 84, cy, ": 신규도입장비", 24, { bold: true, anchor: "start" });
      h += dashRect({ x: b.x + 290, y: b.y + 20, w: 54, h: 30 }, C.existing, 3, "8 5") + T(b.x + 354, cy, ": 기존 장비", 24, { bold: true, anchor: "start" }) + "</g>";
    } else if (b.kind === "item") {
      h += `<g data-id="${b.id}" data-kind="item"${cls(b)}>${dashRect(b, kc(b.color), 4, "12 7")}${P.iconSvg(P.iconName(b.ref), b.x + 20, b.y + 12, b.w - 40, b.h - 24)}<circle cx="${b.x + 6}" cy="${b.y + 6}" r="26" fill="${kc(b.color)}"/>${T(b.x + 6, b.y + 7, b.no, 28, { bold: true, fill: "#fff" })}</g>`;
    } else if (b.kind === "table" && b.rows.length) {
      const cw = [150, 520, 170, 340];
      h += `<g data-id="table" data-kind="table">${T(b.x, b.y + 30, "범례", 44, { bold: true, anchor: "start" })}`;
      let x = b.x, ty = b.y + 70;
      ["NO.", "구분", "수량", "이미지"].forEach((t, i) => { h += `<rect x="${x}" y="${ty}" width="${cw[i]}" height="56" fill="#3D7A3D" stroke="#fff" stroke-width="2"/>` + T(x + cw[i] / 2, ty + 28, t, 26, { bold: true, fill: "#fff" }); x += cw[i]; });
      b.rows.forEach((e, r) => {
        const ry = ty + 56 + r * 84;
        x = b.x;
        cw.forEach((w, i) => { h += `<rect x="${x}" y="${ry}" width="${w}" height="84" fill="${r % 2 ? "#f3f6f3" : "#fff"}" stroke="#c8ccd4" stroke-width="2"/>`; x += w; });
        h += `<circle cx="${b.x + 75}" cy="${ry + 42}" r="24" fill="${kc(e.kind)}"/>` + T(b.x + 75, ry + 43, e.no, 26, { bold: true, fill: "#fff" });
        h += T(b.x + 150 + 260, ry + 42, e.name, 28, { bold: true }) + T(b.x + 670 + 85, ry + 42, e.qty, 28) + P.iconSvg(e.icon, b.x + 840 + 110, ry + 6, 120, 72);
      });
      h += "</g>";
    }
  }
  h += drawLabels(geo, o);
  if (o.edit && o.dragType) {
    geo.slots.forEach((s) => {
      const can = s.accept.includes(o.dragType);
      if (s.kind === "bar" && can) h += `<g class="bar" data-slot="${s.id}"><rect x="${s.x}" y="${s.y}" width="${s.w}" height="${s.h}" rx="6"/></g>`;
    });
  }
  if (o.edit) geo.slots.filter((s) => s.kind === "add").forEach((s) => {
    const can = o.dragType && s.accept.includes(o.dragType);
    h += `<g class="slot${can ? " can" : o.dragType ? " dim" : ""}" data-slot="${s.id}" data-id="${s.id}" data-kind="slot"><rect x="${s.x}" y="${s.y}" width="${s.w}" height="${s.h}" rx="14"/>${T(s.x + s.w / 2, s.y + s.h / 2, s.text, 28, { bold: true })}</g>`;
  });
  if (o.selected) {
    const b = geo.boxes.find((x) => x.id === o.selected) || geo.labels.map((l) => Object.assign({ id: l.id }, P.pillBox(l))).find((x) => x.id === o.selected);
    if (b) h += `<rect class="sel" x="${b.x - 9}" y="${b.y - 9}" width="${b.w + 18}" height="${b.h + 18}" rx="10"/>`;
  }
  svg.setAttribute("viewBox", `${geo.x0} ${geo.y0} ${geo.w} ${geo.h}`);
  svg.innerHTML = `<rect x="${geo.x0}" y="${geo.y0}" width="${geo.w}" height="${geo.h}" fill="#fff" data-bg="1"/>` + h;
};

// ---------------------------------------------------------------- 화면 틀과 공용 도구
const $ = (sel, root) => (root || document).querySelector(sel);
const el = (tag, attrs, html) => { const e = document.createElement(tag); Object.entries(attrs || {}).forEach(([k, v]) => (k === "class" ? (e.className = v) : e.setAttribute(k, v))); if (html != null) e.innerHTML = html; return e; };
P.$ = $; P.el = el;
P.board = "hw";                    // hw | collect
P.view = { zoom: 1 };
P.geo = null;

/** 모든 시안에서 같은 일을 해 보고 비교한다. */
P.TASKS = [
  { board: "hw", text: "집계 장치 열을 2개 만든다(데이터 수집장치)", ok: (S) => S.groups.filter((g) => g.collector === "dc").length >= 2 },
  { board: "hw", text: "첫 열에 혼합기, 둘째 열에 충진기를 대상 설비로 넣는다", ok: (S) => !!S.groups[0] && !!S.groups[1] && S.groups[0].targets.includes("mixer") && S.groups[1].targets.includes("filler") },
  { board: "hw", text: "첫 열이 PLC를 거치게 하고 통신 방식을 RS232C로 한다", ok: (S) => !!S.groups[0] && S.groups[0].plc && S.groups[0].port === "RS232C" },
  { board: "hw", text: "첫 열의 데이터 항목에 '가동 시간'을 넣는다", ok: (S) => !!S.groups[0] && S.groups[0].data.includes("가동 시간") },
  { board: "hw", text: "사무실 기기에 관제 모니터를 넣는다", ok: (S) => S.office.some((o) => o.ref === "monitor") },
  { board: "hw", text: "입력 장치에 태블릿 PC를 넣는다", ok: (S) => S.inputs.some((i) => i.ref === "tablet") },
  { board: "hw", text: "집계 선 표기를 MQTT로 바꾼다", ok: (S) => S.upperLink === "MQTT" },
  { board: "hw", text: "상위 시스템 맨 위에 '클라우드'를 추가한다", ok: (S) => !!S.upper[0] && S.upper[0].name === "클라우드" },
  { board: "collect", text: "도면의 가공실에 데이터 수집장치와 혼합기를 놓는다", ok: (S) => ["dc", "mixer"].every((r) => S.plan.items.some((i) => i.ref === r && P.roomAt(i.x, i.y) === "가공실")) },
  { board: "collect", text: "두 설비가 한 집계 영역으로 묶이게 한다", ok: (S) => S.plan.items.some((a) => a.ref === "dc" && a.group && S.plan.items.some((b) => b.ref === "mixer" && b.group === a.group)) },
];

/** 화면 틀을 만든다. cfg: {key, title, how, tools(추가 단추 HTML), right(오른쪽 칸 HTML), render(), onDelete()} */
P.page = function (cfg) {
  P.key = cfg.key; P.cfg = cfg;
  document.title = cfg.title + " · 그림 편집 시안";
  document.body.innerHTML = `
<header>
  <a class="btn" href="index.html" title="시안 목록으로 돌아갑니다">← 시안 목록</a>
  <h1>${P.esc(cfg.title)}</h1>
  <span class="tabs"><button id="tabHW" class="on" title="2.1 HW 구성도를 만듭니다">HW 구성도 (2.1)</button><button id="tabCollect" title="2.7.1 그림을 만듭니다">데이터 집계 포인트 (2.7.1)</button></span>
  <span class="fill"></span>
  <button id="taskShow" title="해 볼 일 칸을 다시 폅니다" hidden>해 볼 일</button>
  <button id="btnSample" title="양식과 같은 예시로 채웁니다">예시 채우기</button>
  <button id="btnBlank" title="빈 양식에서 다시 시작합니다">처음부터</button>
</header>
<div id="how">${cfg.how}</div>
<main>
  <div id="left"><section id="tasks"><h2>해 볼 일 <button id="taskHide" class="small" title="이 칸을 접어 그림을 넓힙니다">접기</button></h2><ol></ol><div id="taskSum"></div><div class="hint">시안마다 같은 일을 해 보고 비교합니다. 조작 횟수는 마우스 누름과 글자 입력 확정을 셉니다.</div></section></div>
  <section id="stageBox">
    <div id="tools"><button id="undo" title="실행 취소 (Ctrl+Z)">실행 취소</button><button id="redo" title="다시 실행 (Ctrl+Y)">다시 실행</button>${cfg.tools || ""}</div>${cfg.below || ""}
    <div id="stage"><svg id="canvas" xmlns="http://www.w3.org/2000/svg" font-family="Malgun Gothic, sans-serif"></svg></div>
    <div id="zoom"><button id="zoomOut" title="축소">−</button><button id="zoomFit" title="작업판 너비에 맞춤">100%</button><button id="zoomIn" title="확대">+</button><button id="zoomAll" title="그림 전체가 보이게 줄입니다">전체</button></div>
  </section>
  <div id="right">${cfg.right || ""}</div>
</main>`;
  P.svg = $("#canvas"); P.stage = $("#stage");
  if (!P.load()) { P.S = P.blank(); P.extra = cfg.blankExtra ? cfg.blankExtra() : null; }
  if (cfg.ready) cfg.ready();
  P.count.actions = (P.extra && P.extra.actions) || 0;
  const fold = (on) => { document.body.classList.toggle("noTasks", on); $("#taskShow").hidden = !on; try { localStorage.setItem("bpa-proto-fold", on ? "1" : ""); } catch (e) { /* 저장하지 못해도 접힌다 */ } P.refresh(); };
  $("#taskHide").onclick = () => fold(true);
  $("#taskShow").onclick = () => fold(false);
  try { if (localStorage.getItem("bpa-proto-fold")) { document.body.classList.add("noTasks"); $("#taskShow").hidden = false; } } catch (e) { /* 처음 상태로 */ }
  $("#tabHW").onclick = () => P.setBoard("hw");
  $("#tabCollect").onclick = () => P.setBoard("collect");
  $("#undo").onclick = P.undo; $("#redo").onclick = P.redo;
  $("#btnSample").onclick = () => { P.closeAll(); if (cfg.onReset) cfg.onReset(); P.reset(P.sample(), cfg.sampleExtra ? cfg.sampleExtra() : null); P.toast("예시로 채웠습니다. 실행 취소로 되돌릴 수 있습니다."); };
  $("#btnBlank").onclick = () => { P.closeAll(); if (cfg.onReset) cfg.onReset(); P.count.actions = 0; P.reset(P.blank(), cfg.blankExtra ? cfg.blankExtra() : null); P.toast("빈 양식으로 되돌렸습니다."); };
  $("#zoomIn").onclick = () => P.setZoom(P.view.zoom * 1.25);
  $("#zoomOut").onclick = () => P.setZoom(P.view.zoom / 1.25);
  $("#zoomFit").onclick = () => P.setZoom(1);
  $("#zoomAll").onclick = () => { const sw = P.stage.clientWidth - 30, sh = P.stage.clientHeight - 30; if (P.geo) P.setZoom(Math.min(1, (sh / P.geo.h) / (sw / P.geo.w))); };
  P.stage.addEventListener("wheel", (e) => { if (e.ctrlKey) { e.preventDefault(); P.setZoom(P.view.zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1)); } }, { passive: false });
  window.addEventListener("resize", () => P.refresh());
  document.addEventListener("keydown", (e) => {
    const typing = /INPUT|TEXTAREA/.test((e.target && e.target.tagName) || "");
    if (e.key === "Escape") { P.closeAll(); return; }
    if (typing) return;
    if (e.ctrlKey && e.key.toLowerCase() === "z") { e.preventDefault(); P.undo(); }
    else if (e.ctrlKey && e.key.toLowerCase() === "y") { e.preventDefault(); P.redo(); }
    else if ((e.key === "Delete" || e.key === "Backspace") && cfg.onDelete) { e.preventDefault(); cfg.onDelete(); }
  });
  $("main").addEventListener("pointerdown", (e) => { if (!e.target.closest("#tasks")) P.act(); }, true);
  P.on(() => P.refresh());
  P.refresh();
};
P.act = () => { P.count.actions++; P.extra = Object.assign({}, P.extra || {}, { actions: P.count.actions }); P.drawTasks(); };
P.setBoard = (b) => { P.closeAll(); P.board = b; $("#tabHW").classList.toggle("on", b === "hw"); $("#tabCollect").classList.toggle("on", b === "collect"); P.view.zoom = 1; P.refresh(); };
P.setZoom = (z) => { P.view.zoom = Math.max(0.25, Math.min(4, z)); P.closeAll(); P.refresh(); };
/** 화면을 다시 그린다(시안이 준 render 를 부르고, 크기·단추·해 볼 일을 맞춘다). */
P.refresh = () => {
  if (!P.cfg) return;
  P.cfg.render();
  $("#undo").disabled = !P.canUndo(); $("#redo").disabled = !P.canRedo();
  $("#zoomFit").textContent = Math.round(P.view.zoom * 100) + "%";
  P.drawTasks();
};
/** 그림 크기를 작업판에 맞춘다(100% = 작업판 너비에 맞는 크기. 글자를 읽을 수 있게 하고 세로는 스크롤한다). */
P.size = (geo) => {
  P.geo = geo;
  const sw = P.stage.clientWidth - 30;
  const k = (sw / geo.w) * P.view.zoom;
  P.svg.style.width = Math.max(50, geo.w * k) + "px";
  P.svg.style.height = Math.max(50, geo.h * k) + "px";
};
P.pt = (e) => { const m = P.svg.getScreenCTM().inverse(); return { x: m.a * e.clientX + m.c * e.clientY + m.e, y: m.b * e.clientX + m.d * e.clientY + m.f }; };
/** 그림 좌표의 상자를 화면 좌표의 사각형으로. */
P.rectOf = (b) => { const m = P.svg.getScreenCTM(); return { left: m.a * b.x + m.e, top: m.d * b.y + m.f, width: m.a * b.w, height: m.d * b.h, right: m.a * (b.x + b.w) + m.e, bottom: m.d * (b.y + b.h) + m.f }; };
P.boxById = (id) => (P.geo ? P.geo.boxes.find((b) => b.id === id) || P.geo.slots.find((b) => b.id === id) || P.geo.labels.map((l) => Object.assign({ id: l.id }, P.pillBox(l))).find((b) => b.id === id) : null) || null;
P.drawTasks = () => {
  const ol = $("#tasks ol");
  if (!ol) return;
  let done = 0, last = "";
  ol.innerHTML = P.TASKS.map((t) => {
    const ok = !!t.ok(P.S);
    done += ok ? 1 : 0;
    const head = t.board !== last ? `<li class="sep">${t.board === "hw" ? "HW 구성도 (2.1)" : "데이터 집계 포인트 (2.7.1)"}</li>` : "";
    last = t.board;
    return head + `<li class="${ok ? "done" : ""}"><i>${ok ? "✓" : ""}</i><span>${P.esc(t.text)}</span></li>`;
  }).join("");
  $("#taskSum").innerHTML = `완료 <b>${done}</b>/${P.TASKS.length} · 조작 ${P.count.actions}회`;
};

// ---- 끌기: 조금 움직이면 끌기로, 움직이지 않고 떼면 누름으로 본다. Esc 로 그만둔다
P.dragging = false;
P.drag = function (ev, h) {
  const sx = ev.clientX, sy = ev.clientY;
  let moved = false, ghost = null, lastEv = null, scroller = 0;
  const autoScroll = () => {
    if (!lastEv || !P.stage) return;
    const r = P.stage.getBoundingClientRect(), y = lastEv.clientY;
    if (lastEv.clientX < r.left || lastEv.clientX > r.right) return;
    const d = y < r.top + 46 ? -14 : y > r.bottom - 46 ? 14 : 0;
    if (!d) return;
    const before = P.stage.scrollTop;
    P.stage.scrollTop += d;
    if (P.stage.scrollTop !== before && h.move) h.move(lastEv, ghost);
  };
  const move = (e) => {
    if (!moved && Math.hypot(e.clientX - sx, e.clientY - sy) < 5) return;
    if (!moved) {
      moved = true; P.dragging = true;
      P.closeAll();
      if (h.ghost) { ghost = el("div", { id: "ghost" }, h.ghost); document.body.append(ghost); }
      if (h.start) h.start(e);
      scroller = setInterval(autoScroll, 30);
    }
    lastEv = e;
    if (ghost) { ghost.style.left = e.clientX + "px"; ghost.style.top = e.clientY + "px"; }
    if (h.move) h.move(e, ghost);
  };
  const stop = (e, cancelled) => {
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("keydown", key, true);
    if (ghost) ghost.remove();
    clearInterval(scroller);
    P.dragging = false;
    if (cancelled) { if (h.cancel) h.cancel(); } else if (moved) { if (h.drop) h.drop(e); } else if (h.click) h.click(e);
  };
  const up = (e) => stop(e, false);
  const key = (e) => { if (e.key === "Escape") { e.stopPropagation(); stop(e, true); } };
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); window.addEventListener("keydown", key, true);
  ev.preventDefault();
};
P.setGhostNote = (ghost, text, ok) => { if (!ghost) return; let s = ghost.querySelector("small"); if (!s) { s = el("small"); ghost.append(s); } s.textContent = text; ghost.classList.toggle("no", !ok); };
/** 끄는 것(type)을 받을 수 있는 가장 가까운 자리. 자리 안이면 거리 0, 밖이면 limit(그림 좌표) 안에서 가장 가까운 것. */
P.nearestSlot = (geo, p, type, limit) => {
  let best = null, bd = limit == null ? 150 : limit;
  geo.slots.forEach((s) => {
    if (!s.accept.includes(type)) return;
    const dx = Math.max(s.x - p.x, 0, p.x - (s.x + s.w)), dy = Math.max(s.y - p.y, 0, p.y - (s.y + s.h));
    const d = Math.hypot(dx, dy) + (s.kind === "bar" ? 0 : 1);
    if (d <= bd) { bd = d; best = s; }
  });
  return best;
};
/** 도면에 놓일 자리(카드 크기의 점선)를 보여 준다. p 가 없으면 지운다. */
P.previewCard = (p) => {
  let n = P.svg.querySelector("#dropPrev");
  if (!p) { if (n) n.remove(); return; }
  if (!n) { n = document.createElementNS("http://www.w3.org/2000/svg", "rect"); n.id = "dropPrev"; n.setAttribute("class", "hov"); n.setAttribute("rx", "8"); P.svg.append(n); }
  n.setAttribute("x", p.x - P.CARD.w / 2); n.setAttribute("y", p.y - P.CARD.h / 2); n.setAttribute("width", P.CARD.w); n.setAttribute("height", P.CARD.h);
};
P.markSlot = (slot) => {
  P.svg.querySelectorAll(".hit").forEach((n) => n.classList.remove("hit"));
  if (slot) { const n = P.svg.querySelector(`[data-slot="${slot.id}"]`); if (n) n.classList.add("hit"); }
};

// ---- 작은 창(하나만 연다). 바깥을 누르거나 Esc 를 누르면 닫는다
let popEl = null, popDone = null, miniEl = null;
P.closePop = (value) => { if (!popEl) return; const d = popDone; popEl.remove(); popEl = null; popDone = null; if (d) d(value === undefined ? null : value); };
P.closeMini = () => { if (miniEl) { miniEl.remove(); miniEl = null; } };
P.closeAll = () => { P.closePop(); P.closeMini(); };
document.addEventListener("pointerdown", (e) => { if (popEl && !popEl.contains(e.target)) P.closePop(); }, true);
const place = (node, a, above) => {
  document.body.append(node);
  const r = node.getBoundingClientRect(), vw = window.innerWidth, vh = window.innerHeight;
  let left = a.left + a.width / 2 - r.width / 2, top = above ? a.top - r.height - 8 : a.bottom + 8;
  if (!above && top + r.height > vh - 8) top = a.top - r.height - 8;
  if (above && top < 8) top = a.bottom + 8;
  node.style.left = Math.max(8, Math.min(vw - r.width - 8, left)) + "px";
  node.style.top = Math.max(8, Math.min(vh - r.height - 8, top)) + "px";
};
P.pop = (anchor, build) => new Promise((resolve) => {
  P.closePop();
  popEl = el("div", { class: "pop" });
  popDone = resolve;
  build(popEl, (v) => P.closePop(v));
  place(popEl, anchor, false);
  const f = popEl.querySelector("[autofocus]");
  if (f) { f.focus(); if (f.select) f.select(); }
});
/** 값 고르기: 자주 쓰는 값은 단추로, 그 밖에는 직접 입력. */
P.pickChips = (anchor, o) => P.pop(anchor, (box, close) => {
  box.innerHTML = `<h4>${P.esc(o.title)}</h4><div class="chips">${o.options.map((v) => `<span class="chip${v === o.value ? " on" : ""}" data-v="${P.esc(v)}" style="cursor:pointer">${P.esc(v)}</span>`).join("")}</div>
    <div class="row"><input type="text" maxlength="40" placeholder="${P.esc(o.placeholder || "직접 입력")}" value="${o.options.includes(o.value) ? "" : P.esc(o.value || "")}"><button class="primary small">확인</button></div>`;
  box.querySelectorAll(".chip").forEach((c) => (c.onclick = () => close(c.dataset.v)));
  const input = box.querySelector("input"), ok = () => { if (input.value.trim() || o.allowEmpty) { P.act(); close(input.value.trim()); } };
  box.querySelector("button").onclick = ok;
  input.onkeydown = (e) => { if (e.key === "Enter") ok(); };
});
/** 목록에서 고르기(설비 등). items: [{value, label, icon, note}] */
P.pickList = (anchor, o) => P.pop(anchor, (box, close) => {
  box.innerHTML = `<h4>${P.esc(o.title)}</h4>${o.sub ? `<p class="sub">${P.esc(o.sub)}</p>` : ""}<ul>${o.items.map((it, i) => `<li data-i="${i}">${it.icon ? P.iconHtml(it.icon) : ""}<span>${P.esc(it.label)}</span>${it.note ? `<small>${P.esc(it.note)}</small>` : ""}</li>`).join("")}</ul>
    ${o.custom ? `<div class="row" style="margin-top:8px"><input type="text" maxlength="40" placeholder="${P.esc(o.custom)}"><button class="primary small">추가</button></div>` : ""}`;
  box.querySelectorAll("li").forEach((li) => (li.onclick = () => close(o.items[+li.dataset.i].value)));
  if (o.custom) {
    const input = box.querySelector("input"), ok = () => { if (input.value.trim()) { P.act(); close(input.value.trim()); } };
    box.querySelector("button").onclick = ok;
    input.onkeydown = (e) => { if (e.key === "Enter") ok(); };
  }
});
/** 여러 줄 글자 고치기(데이터 항목: 한 줄에 하나). */
P.editLines = (anchor, o) => P.pop(anchor, (box, close) => {
  box.innerHTML = `<h4>${P.esc(o.title)}</h4><p class="sub">${P.esc(o.sub || "한 줄에 하나씩 적습니다.")}</p><textarea autofocus spellcheck="false">${P.esc((o.lines || []).join("\n"))}</textarea><div class="foot"><button class="small">취소</button><button class="primary small">확인</button></div>`;
  const ta = box.querySelector("textarea"), [cancel, ok] = box.querySelectorAll("button");
  cancel.onclick = () => close(null);
  const done = () => { P.act(); close(ta.value.split("\n").map((s) => s.trim()).filter(Boolean)); };
  ok.onclick = done;
  ta.onkeydown = (e) => { if (e.key === "Enter" && e.ctrlKey) done(); };
});
/** 한 줄 글자 고치기. */
P.editText = (anchor, o) => P.pop(anchor, (box, close) => {
  box.innerHTML = `<h4>${P.esc(o.title)}</h4><div class="row"><input type="text" autofocus maxlength="${o.max || 40}" value="${P.esc(o.value || "")}" placeholder="${P.esc(o.placeholder || "")}"><button class="primary small">확인</button></div>`;
  const input = box.querySelector("input"), ok = () => { if (input.value.trim() || o.allowEmpty) { P.act(); close(input.value.trim()); } };
  box.querySelector("button").onclick = ok;
  input.onkeydown = (e) => { if (e.key === "Enter") ok(); };
});
/** 고른 요소 위의 작은 도구줄. buttons: [{label, title, on, danger, run()}] */
P.mini = (anchor, buttons) => {
  P.closeMini();
  if (!buttons.length) return;
  miniEl = el("div", { id: "mini" });
  buttons.forEach((b) => {
    const n = el("button", { title: b.title || "", class: (b.on ? "on " : "") + (b.danger ? "danger" : "") }, P.esc(b.label));
    n.onpointerdown = (e) => e.stopPropagation();
    n.onclick = (e) => { e.stopPropagation(); b.run(n.getBoundingClientRect()); };
    miniEl.append(n);
  });
  place(miniEl, anchor, true);
};
let toastTimer = 0;
P.toast = (msg) => {
  let t = $("#toast");
  if (!t) { t = el("div", { id: "toast" }); document.body.append(t); }
  t.textContent = msg; t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 2600);
};

// ---- 설비 목록(끌어다 놓는 원본). o: {box(section), plan(도면용: 기준정보 설비만), down(ev, ref, node)}
P.eqPanel = (o) => {
  const used = o.used || ((ref) => (o.plan ? P.planUsage(ref) : P.usage(ref)));
  let h = `<div class="eqGrid">` + P.EQUIP.map((e) => `<div class="eq" data-ref="${e.id}" title="${P.esc(e.name)}"><div class="pic">${P.iconHtml(e.icon)}</div><div class="ttl"><span class="no" style="background:${P.COLORS[e.kind]}">${e.no}</span><span>${P.esc(e.name)}</span></div><small>${P.kindLabel(e.kind)} ${e.qty}대</small>${used(e.id) ? `<span class="used">그림에 ${used(e.id)}</span>` : ""}</div>`).join("") + `</div>`;
  if (!o.plan) h += `<h3>기준정보에 없는 기기</h3><div class="chips">` + P.FREE.map((f) => `<span class="chip" data-ref="${P.esc(f)}">${P.esc(f)}${used(f) ? " ✓" : ""}</span>`).join("") + `</div>`;
  o.box.innerHTML = h;
  o.box.querySelectorAll("[data-ref]").forEach((n) => n.addEventListener("pointerdown", (ev) => { if (ev.button === 0) o.down(ev, n.dataset.ref, n); }));
};

// ---- 여러 시안이 함께 쓰는 조작
/** 위치를 옮길 수 있는 단위(상자 식별자). 집계 장치 열은 열 전체(집계 장치·PLC·대상 설비)가 함께 움직인다. */
P.unitOf = (b) => {
  if (!b) return null;
  if (["wrap", "collector", "plc", "target"].includes(b.kind)) return "g:" + b.gid;
  if (b.kind === "input") return "in:" + b.iid;
  if (["upper", "side", "note", "office", "legend"].includes(b.kind)) return b.id;
  return null;
};
P.OWNER_SEL = '[data-kind="wrap"],[data-kind="collector"],[data-kind="plc"],[data-kind="target"],[data-kind="input"],[data-kind="upper"],[data-kind="side"],[data-kind="note"],[data-kind="office"],[data-kind="legend"]';
/** 위치 다듬기: 상자를 자동 자리에서 조금 옮긴다(끄는 동안 선도 따라 움직인다). h: {render(), click(unit), start(unit)} */
P.offsetDrag = (ev, unit, h) => {
  const map = P.board === "collect" ? P.S.plan.off : P.S.hwOff, which = P.board === "collect" ? "plan" : "hw";
  const d0 = map[unit] ? Object.assign({}, map[unit]) : null, p0 = P.pt(ev);
  const back = () => { if (d0) map[unit] = d0; else delete map[unit]; };
  let last = null;
  P.drag(ev, {
    start: () => { if (h.start) h.start(unit); },
    move: (e) => { const p = P.pt(e); back(); const base = d0 || { dx: 0, dy: 0 }; last = { dx: base.dx + p.x - p0.x, dy: base.dy + p.y - p0.y }; map[unit] = last; h.render(); },
    drop: () => { back(); if (last) P.ops.setOffset(which, unit, last.dx, last.dy); h.render(); },
    cancel: () => { back(); h.render(); },
    click: () => { if (h.click) h.click(unit); },
  });
};
/** 도면 위 설비를 끌어 옮긴다(집계 영역은 바꾸지 않는다). h: {render(), click(box), start(box)} */
P.itemMoveDrag = (ev, b, h) => {
  const it = P.S.plan.items.find((i) => i.id === b.iid), x0 = it.x, y0 = it.y, p0 = P.pt(ev);
  let last = null;
  P.drag(ev, {
    start: () => { if (h.start) h.start(b); },
    move: (e) => {
      const p = P.pt(e);
      last = { x: Math.max(P.CARD.w / 2, Math.min(P.PLAN.w - P.CARD.w / 2, x0 + p.x - p0.x)), y: Math.max(P.CARD.h / 2, Math.min(P.PLAN.h - P.CARD.h / 2, y0 + p.y - p0.y)) };
      it.x = last.x; it.y = last.y; h.render();
    },
    drop: () => { it.x = x0; it.y = y0; if (last) P.ops.moveItem(it.id, last.x, last.y); h.render(); },
    cancel: () => { it.x = x0; it.y = y0; h.render(); },
    click: () => { if (h.click) h.click(b); },
  });
};
/** 목록의 줄을 손잡이(.grip)로 끌어 순서를 바꾼다. onMove(원래 순번, 끼울 자리 0..n) */
P.sortable = (list, rowSel, onMove) => {
  list.querySelectorAll(rowSel + " .grip").forEach((grip) => grip.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    const row = grip.closest(rowSel);
    if (!row || row.parentNode !== list) return;
    const rows = [...list.children].filter((n) => n.matches(rowSel)), from = rows.indexOf(row);
    let to = from;
    const clear = () => rows.forEach((r) => r.classList.remove("ins-before", "ins-after", "moving"));
    P.drag(ev, {
      ghost: `<b>${P.esc(row.dataset.label || "")}</b><small>순서 바꾸기</small>`,
      start: () => row.classList.add("moving"),
      move: (e) => {
        clear(); row.classList.add("moving");
        to = rows.length;
        for (let i = 0; i < rows.length; i++) { const r = rows[i].getBoundingClientRect(); if (e.clientY < r.top + r.height / 2) { to = i; break; } }
        if (to < rows.length) rows[to].classList.add("ins-before"); else rows[rows.length - 1].classList.add("ins-after");
      },
      drop: () => { clear(); if (to !== from && to !== from + 1) onMove(from, to); },
      cancel: clear,
    });
  }));
};
/** 고르기 목록에 쓸 설비 항목(쓰지 않은 설비를 앞에). skip: 뺄 설비, free: 기준정보에 없는 기기도 넣는다 */
P.eqItems = (skip, free) => {
  skip = skip || [];
  let list = P.EQUIP.map((e) => ({ value: e.id, label: e.name, icon: e.icon, note: `${P.kindLabel(e.kind)} ${e.qty}대` + (P.usage(e.id) ? " · 사용 중" : "") }));
  list = list.filter((x) => !skip.includes(x.value)).sort((a, b) => (P.usage(a.value) ? 1 : 0) - (P.usage(b.value) ? 1 : 0));
  if (free) list = list.concat(P.FREE.filter((f) => !skip.includes(f)).map((f) => ({ value: f, label: f, icon: P.iconName(f), note: "기준정보 밖" })));
  return list;
};

// ---- 구성 목록(다안, 합친 안): 상위 시스템·집계 장치 열·입력 장치·사무실 기기를 목록으로 고친다
/** X: {box, sel(), setSel(id), armed(), setArmed(ref), render(), hover(id)} 를 받아 {draw(), flash(상자 식별자)} 를 돌려준다. */
P.outline = function (X) {
  const O = P.ops;
  const short = (list, n) => (list.length ? list.slice(0, n || 2).join(", ") + (list.length > (n || 2) ? ` 외 ${list.length - (n || 2)}` : "") : "");
  const kindTag = (ref) => (P.eq(ref) ? `<span class="kind" style="background:${P.COLORS[P.kindOf(ref)]}">${P.kindLabel(P.kindOf(ref))}</span>` : `<span class="kind" style="background:#8a909c">기준정보 밖</span>`);
  function upperRows() {
    const S = P.S;
    return `<h3>상위 시스템 <button class="mini add" data-act="upper-add" title="상위 시스템을 추가합니다">+ 추가</button></h3><div id="upList">` +
      S.upper.map((u) => `<div class="trow${X.sel() === "upper:" + u.id ? " on" : ""}" data-box="upper:${u.id}" data-label="${P.esc(u.name)}"><span class="grip" title="끌어서 순서를 바꿉니다">⠿</span><span class="nm"><b>${P.esc(u.name)}</b>${u.side ? `<small style="color:var(--sub)">+ ${P.esc(u.side.name)}</small>` : ""}</span><span><button class="mini" data-act="upper-rename" data-id="${u.id}" title="이름을 고칩니다">이름</button>${P.board === "hw" ? `<button class="mini" data-act="upper-side" data-id="${u.id}" title="옆에 붙는 장치(예: GPU 서버)">옆 장치</button>` : ""}<button class="x" data-act="upper-del" data-id="${u.id}" title="삭제">×</button></span></div>`).join("") + `</div>
      <div class="links"><div class="tcard line" style="border:0;margin:0;padding:0"></div>
        <div class="tcard" style="border:0;padding:0;margin:0"><div class="line" data-box="link:upper"><span>집계 선 표기</span><span class="vals"><button class="mini val" data-act="link" data-id="upper" title="집계 서버와 집계 장치 사이 선">${P.esc(S.upperLink || "없음")}</button></span></div>
        <div class="line" data-box="link:office"><span>사무실 선 표기</span><span class="vals"><button class="mini val" data-act="link" data-id="office" title="상위 시스템과 사무실 기기 사이 선">${P.esc(S.officeLink || "없음")}</button></span></div></div></div>`;
  }
  function draw() {
    const S = P.S;
    let h = (X.noTitle ? "" : `<h2>구성 목록</h2>`) + upperRows();
    if (P.board === "hw") {
      h += `<h3>집계 장치 열 <button class="mini add" data-act="group-add" title="집계 장치 열을 추가합니다">+ 추가</button></h3><div id="grList">`;
      h += S.groups.map((g, i) => `<div class="tcard${X.sel() === "g:" + g.id ? " on" : ""}" data-box="g:${g.id}" data-label="${P.esc(P.nameOf(g.collector))} 열">
        <div class="head"><span class="grip" title="끌어서 순서를 바꿉니다">⠿</span><span class="nm">${P.iconHtml(P.iconName(g.collector))}<b>${i + 1}. ${P.esc(P.nameOf(g.collector))}</b>${kindTag(g.collector)}</span><span><button class="mini" data-act="collector" data-id="${g.id}" title="집계 장치를 바꿉니다">바꾸기</button><button class="x" data-act="group-del" data-id="${g.id}" title="이 열을 삭제">×</button></span></div>
        <div class="line"><span>PLC</span><span class="vals"><label><input type="checkbox" data-act="plc" data-id="${g.id}"${g.plc ? " checked" : ""}> 거쳐서 수집</label>${g.plc ? `<button class="mini val" data-act="port" data-id="${g.id}" title="집계 장치와 PLC 사이 통신 방식">${P.esc(g.port || "통신 방식")}</button>` : ""}</span></div>
        <div class="line"><span>대상 설비</span><span class="vals">${g.targets.map((t) => `<span class="tag">${P.esc(P.nameOf(t))}<button data-act="target-del" data-id="${g.id}" data-ref="${P.esc(t)}" title="빼기">×</button></span>`).join("")}<button class="mini add" data-act="target-add" data-id="${g.id}" title="데이터를 내는 설비를 추가합니다">+ 추가</button></span></div>
        <div class="line"><span>데이터 항목</span><span class="vals"><button class="mini ${g.data.length ? "val" : "add"}" data-act="data" data-id="${g.id}" title="수집하는 데이터 항목을 적습니다">${g.data.length ? P.esc(short(g.data)) : "+ 입력"}</button></span></div></div>`).join("") || `<div class="empty">'+ 추가'를 눌러 집계 장치를 고르십시오.</div>`;
      h += `</div><h3>입력 장치 <button class="mini add" data-act="input-add" title="작업자가 입력하는 장치를 추가합니다">+ 추가</button></h3>`;
      h += S.inputs.map((x) => `<div class="tcard${X.sel() === "in:" + x.id ? " on" : ""}" data-box="in:${x.id}">
        <div class="head"><span></span><span class="nm">${P.iconHtml(P.iconName(x.ref))}<b>${P.esc(P.nameOf(x.ref))}</b>${kindTag(x.ref)}</span><span><button class="x" data-act="input-del" data-id="${x.id}" title="삭제">×</button></span></div>
        <div class="line"><span>입력자</span><span class="vals"><button class="mini ${x.title ? "val" : "add"}" data-act="input-title" data-id="${x.id}" title="입력하는 사람(예: 작업자)">${P.esc(x.title || "+ 입력")}</button></span></div>
        <div class="line"><span>데이터 항목</span><span class="vals"><button class="mini ${x.data.length ? "val" : "add"}" data-act="input-data" data-id="${x.id}" title="입력하는 데이터 항목을 적습니다">${x.data.length ? P.esc(short(x.data)) : "+ 입력"}</button></span></div></div>`).join("") || `<div class="empty">태블릿 PC 등 사람이 입력하는 장치입니다.</div>`;
      h += `<h3>사무실 기기 <button class="mini add" data-act="office-add" title="사무실 기기를 추가합니다">+ 추가</button></h3><div id="ofList">`;
      h += S.office.map((x) => `<div class="trow${X.sel() === "of:" + x.id ? " on" : ""}" data-box="of:${x.id}" data-label="${P.esc(P.nameOf(x.ref))}"><span class="grip" title="끌어서 순서를 바꿉니다">⠿</span><span class="nm">${P.iconHtml(P.iconName(x.ref))}<b>${P.esc(P.nameOf(x.ref))}</b>${kindTag(x.ref)}</span><span><button class="x" data-act="office-del" data-id="${x.id}" title="삭제">×</button></span></div>`).join("") || `<div class="empty">관제 모니터, 사무실 PC 등입니다.</div>`;
      h += `</div>`;
    } else {
      h += `<h3>놓을 설비 <small>${X.armed() ? "도면에서 놓을 곳을 누르십시오" : "누른 뒤 도면을 누릅니다"}</small></h3><div class="chips">` +
        P.EQUIP.map((e) => `<span class="chip arm${X.armed() === e.id ? " on" : ""}" data-act="arm" data-id="${e.id}" title="${P.esc(e.name)}을(를) 도면에 놓습니다"><span class="no" style="background:${X.armed() === e.id ? "#fff;color:var(--accent)" : P.COLORS[e.kind]};margin-right:5px;width:20px;height:20px">${e.no}</span>${P.esc(e.name)} ${P.planUsage(e.id)}/${e.qty}</span>`).join("") + `</div>`;
      h += `<h3>도면 위 설비 <small>${S.plan.items.length}개</small></h3>`;
      h += S.plan.items.map((it) => {
        const e = P.eq(it.ref), g = S.groups.find((q) => q.id === it.group);
        return `<div class="trow${X.sel() === "it:" + it.id ? " on" : ""}" data-box="it:${it.id}"><span class="no" style="background:${P.COLORS[e.kind]}">${e.no}</span><span class="nm"><b>${P.esc(e.name)}</b><small style="color:var(--sub)">${P.esc(P.roomAt(it.x, it.y))}</small></span><span><button class="mini ${g ? "val" : "add"}" data-act="item-group" data-id="${it.id}" title="이 설비의 데이터를 모으는 집계 영역">${g ? "영역: " + P.esc(P.nameOf(g.collector)) + " " + (S.groups.indexOf(g) + 1) : "+ 집계 영역"}</button><button class="x" data-act="item-del" data-id="${it.id}" title="도면에서 빼기">×</button></span></div>`;
      }).join("") || `<div class="empty">위의 설비를 누른 뒤 도면을 누르면 놓입니다.</div>`;
    }
    const box = X.box, top = box.scrollTop;
    box.innerHTML = h;
    box.scrollTop = top;
    P.sortable(box.querySelector("#upList"), ".trow", (from, to) => O.moveUpper(P.S.upper[from].id, to));
    if (P.board === "hw") {
      P.sortable(box.querySelector("#grList"), ".tcard", (from, to) => O.moveGroup(P.S.groups[from].id, to));
      P.sortable(box.querySelector("#ofList"), ".trow", (from, to) => O.moveOffice(P.S.office[from].id, to));
    }
  }

  // ---------------------------------------------------------------- 목록의 단추
  const ACT = {
    "upper-add": async (r) => { const v = await P.pickChips(r, { title: "상위 시스템 추가", options: P.UPPER_PRESETS.filter((n) => !P.S.upper.some((u) => u.name === n)), placeholder: "직접 입력 (예: SCADA)" }); if (v) O.addUpper(v, 0); },
    "upper-rename": async (r, d) => { const u = P.S.upper.find((x) => x.id === d.id), v = await P.editText(r, { title: "상위 시스템 이름", value: u.name }); if (v) O.renameUpper(u.id, v); },
    "upper-side": async (r, d) => { const u = P.S.upper.find((x) => x.id === d.id), v = await P.editText(r, { title: "옆에 붙는 장치 이름(비우면 뺍니다)", value: u.side ? u.side.name : "GPU 서버", allowEmpty: true }); if (v != null) O.setSide(u.id, v, u.side ? u.side.desc : ""); },
    "upper-del": (r, d) => { if (!O.removeUpper(d.id)) P.toast("상위 시스템은 하나 이상 있어야 합니다."); },
    link: async (r, d) => { const v = await P.pickChips(r, { title: d.id === "office" ? "사무실 선 표기" : "집계 선 표기", options: P.LINKS, value: d.id === "office" ? P.S.officeLink : P.S.upperLink }); if (v != null) O.setLink(d.id, v); },
    "group-add": async (r) => { const v = await P.pickList(r, { title: "집계 장치 고르기", items: P.eqItems([], false), custom: "기준정보에 없는 기기 직접 입력" }); if (v) { const id = O.addGroup(v); X.setSel("g:" + id); X.render(); } },
    "group-del": (r, d) => O.removeGroup(d.id),
    collector: async (r, d) => { const g = P.S.groups.find((x) => x.id === d.id), v = await P.pickList(r, { title: "집계 장치 고르기", items: P.eqItems([g.collector], false), custom: "직접 입력" }); if (v) O.setCollector(g.id, v); },
    plc: (r, d, node) => O.setPlc(d.id, node.checked),
    port: async (r, d) => { const v = await P.pickChips(r, { title: "집계 장치와 PLC 사이 통신 방식", options: ["RS485", "RS232C", "Ethernet", "Modbus RTU"], value: P.S.groups.find((x) => x.id === d.id).port, allowEmpty: true }); if (v != null) O.setPort(d.id, v); },
    "target-add": async (r, d) => { const g = P.S.groups.find((x) => x.id === d.id), v = await P.pickList(r, { title: "대상 설비 고르기", items: P.eqItems(g.targets.concat([g.collector]), false), custom: "기준정보에 없는 설비 직접 입력" }); if (v) O.addTarget(g.id, v); },
    "target-del": (r, d) => O.removeTarget(d.id, d.ref),
    data: async (r, d) => { const v = await P.editLines(r, { title: "데이터 항목", lines: P.S.groups.find((x) => x.id === d.id).data }); if (v) O.setData(d.id, v); },
    "input-add": async (r) => { const v = await P.pickList(r, { title: "입력 장치 고르기", items: P.eqItems([], true), custom: "기준정보에 없는 기기 직접 입력" }); if (v) O.addInput(v); },
    "input-del": (r, d) => O.removeInput(d.id),
    "input-title": async (r, d) => { const v = await P.editText(r, { title: "입력하는 사람(예: 작업자)", value: P.S.inputs.find((x) => x.id === d.id).title, allowEmpty: true }); if (v != null) O.setInputTitle(d.id, v); },
    "input-data": async (r, d) => { const v = await P.editLines(r, { title: "데이터 항목", lines: P.S.inputs.find((x) => x.id === d.id).data }); if (v) O.setInputData(d.id, v); },
    "office-add": async (r) => { const v = await P.pickList(r, { title: "사무실 기기 고르기", items: P.eqItems(P.S.office.map((o) => o.ref), true), custom: "기준정보에 없는 기기 직접 입력" }); if (v) O.addOffice(v); },
    "office-del": (r, d) => O.removeOffice(d.id),
    arm: (r, d) => { X.setArmed(X.armed() === d.id ? null : d.id); X.setSel(null); X.render(); },
    "item-group": async (r, d) => {
      const S = P.S, it = S.plan.items.find((i) => i.id === d.id);
      const items = S.groups.map((q) => ({ value: q.id, label: P.groupLabel(q), icon: P.iconName(q.collector), note: q.id === it.group ? "지금" : "" })).concat([{ value: "-", label: "영역에서 빼기" }]);
      const v = await P.pickList(r, { title: "집계 영역 고르기", sub: S.groups.length ? "" : "데이터 수집장치를 도면에 놓으면 집계 영역이 생깁니다.", items });
      if (v) O.setItemGroup(it.id, v === "-" ? "" : v);
    },
    "item-del": (r, d) => O.removeItem(d.id),
  };
  function panelClick(e) {
    const node = e.target.closest("[data-act]");
    if (node && ACT[node.dataset.act]) { ACT[node.dataset.act](node.getBoundingClientRect(), node.dataset, node); return; }
    const row = e.target.closest("[data-box]");
    if (row && !e.target.closest(".grip")) { X.setSel(row.dataset.box); X.render(); }
  }
  /** 그림에서 고른 요소의 줄을 목록에서 보여 준다. */
  function flash(boxId) {
    const row = X.box.querySelector(`[data-box="${boxId}"]`);
    if (!row) return;
    row.scrollIntoView({ block: "nearest" });
    row.classList.remove("flash");
    void row.offsetWidth;
    row.classList.add("flash");
  }
  let hl = null;
  X.box.addEventListener("click", panelClick);
  X.box.addEventListener("pointerover", (e) => { const row = e.target.closest("[data-box]"), v = row ? row.dataset.box : null; if (v !== hl && !P.dragging) { hl = v; if (X.hover) X.hover(v); } });
  X.box.addEventListener("pointerleave", () => { if (hl) { hl = null; if (X.hover) X.hover(null); } });
  return { draw, flash };
};
/** 빠진 것 확인(라안, 합친 안): 그림을 끝내기 전에 볼 것. */
P.missing = (board, S) => {
  S = S || P.S;
  const w = [];
  if (board === "hw") {
    if (!S.groups.length) w.push("집계 장치가 없습니다.");
    S.groups.forEach((g, i) => { if (!g.targets.length) w.push(`${i + 1}열에 대상 설비가 없습니다.`); if (!g.data.length) w.push(`${i + 1}열에 데이터 항목이 없습니다.`); if (g.plc && !g.port) w.push(`${i + 1}열의 통신 방식이 없습니다.`); });
    if (!S.office.length && !S.inputs.length) w.push("입력 장치와 사무실 기기가 없습니다.");
  } else {
    if (!S.plan.items.length) w.push("도면에 놓은 설비가 없습니다.");
    else if (!S.plan.items.some((i) => i.group)) w.push("집계 영역이 없습니다.");
    S.groups.forEach((g, i) => { if (!S.plan.items.some((it) => it.group === g.id)) w.push(`${i + 1}열의 집계 장치가 도면에 없습니다.`); });
  }
  return w;
};
