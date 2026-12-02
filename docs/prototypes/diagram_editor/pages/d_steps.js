// 라안 · 단계별 안내(원래 d_steps.html 의 인라인 스크립트). 함께 묶는 순서: shared.js, 이 파일
"use strict";
/* 라안: 그림을 만드는 순서를 단계로 나누고, 단계마다 물음 하나에 답하게 한다. 지금 단계에 해당하는 부분만 그림에서 진하게 보인다.
   처음 쓰는 사람도 빠뜨리지 않고 끝까지 갈 수 있게 하는 방식이다. 단계는 눌러서 아무 데나 갈 수 있다. */
const O = P.ops;
const STEPS = {
  hw: [
    { name: "상위 시스템", focus: ["upper", "side", "note"] },
    { name: "집계 장치", focus: ["wrap", "collector", "plc"] },
    { name: "대상 설비·데이터", focus: ["wrap", "collector", "plc", "target"] },
    { name: "입력·사무실 기기", focus: ["input", "office"] },
    { name: "선 표기", focus: ["link"] },
    { name: "위치 다듬기", focus: null },
  ],
  collect: [
    { name: "설비 놓기", focus: ["item", "plan"] },
    { name: "집계 영역", focus: ["item", "area", "plan"] },
    { name: "선 표기", focus: ["link", "upper"] },
    { name: "위치 다듬기", focus: null },
  ],
};
const step = { hw: 0, collect: 0 };
const visited = { hw: new Set([0]), collect: new Set([0]) };   // 한 번이라도 본 단계(기본값만 있는 단계를 '끝남'으로 보이지 않게)
let typing = null;                                             // 데이터 항목을 적는 중: {obj, orig}
let sel = null, armed = null, hl = null, quiet = false;
const cur = () => STEPS[P.board][step[P.board]];
const isLast = () => step[P.board] === STEPS[P.board].length - 1;
const short = (list, n) => (list.length ? list.slice(0, n || 2).join(", ") + (list.length > (n || 2) ? ` 외 ${list.length - (n || 2)}` : "") : "");

function drawCanvas() {
  const geo = P.board === "hw" ? P.layoutHW(P.S, {}) : P.layoutCollect(P.S, {});
  const kinds = {};
  geo.boxes.forEach((b) => { kinds[b.id] = b.kind; });
  geo.labels.forEach((l) => { kinds[l.id] = "link"; });
  const f = cur().focus;
  if (sel && !kinds[sel]) sel = null;
  (P.board === "hw" ? P.drawHW : P.drawCollect)(P.svg, geo, {
    edit: false, selected: isLast() ? sel : null,
    dim: (id) => !!f && !f.includes(kinds[id]) && kinds[id] !== "legend" && kinds[id] !== "table",
    glow: (id) => !!hl && (id === hl || (hl.startsWith("g:") && (id === "col:" + hl.slice(2) || id.startsWith("t:" + hl.slice(2) + ":")))),
  });
  P.size(geo);
}
function stepDone(board, i) {
  const S = P.S;
  if (!visited[board].has(i) || i === step[board]) return false;
  if (board === "hw") return [S.upper.length > 0, S.groups.length > 0, S.groups.length > 0 && S.groups.every((g) => g.targets.length), S.inputs.length + S.office.length > 0, !!S.upperLink, false][i];
  return [S.plan.items.length > 0, S.plan.items.some((i2) => i2.group), !!S.upperLink, false][i];
}
function drawSteps() {
  const list = STEPS[P.board];
  P.$("#steps").innerHTML = list.map((s, i) => `<button data-step="${i}" class="${i === step[P.board] ? "on" : ""}${stepDone(P.board, i) ? " done" : ""}" title="${P.esc(s.name)} 단계로 갑니다"><i>${stepDone(P.board, i) && i !== step[P.board] ? "✓" : i + 1}</i>${P.esc(s.name)}</button>`).join('<span class="arrow">›</span>');
}
const chipsOf = (opts, cur2, act, extra) => `<div class="chips pickable">${opts.map((v) => `<span class="chip${v === cur2 ? " on" : ""}" data-act="${act}" data-v="${P.esc(v)}"${extra || ""}>${P.esc(v)}</span>`).join("")}<span class="chip add" data-act="${act}-custom"${extra || ""}>직접 입력</span></div>`;

const PANEL = {
  hw: [
    () => `<div class="ask">그림 맨 위에 둘 상위 시스템을 고르십시오.<small>맨 아래 시스템이 집계 장치와 이어집니다. ⠿ 를 끌면 순서가 바뀝니다.</small></div>
      <div class="chips pickable">${P.UPPER_PRESETS.map((n) => `<span class="chip${P.S.upper.some((u) => u.name === n) ? " on" : ""}" data-act="upper-toggle" data-v="${P.esc(n)}">${P.esc(n)}</span>`).join("")}<span class="chip add" data-act="upper-custom">직접 입력</span></div>
      <h3>위에서 아래 순서</h3><div id="upList">${P.S.upper.map((u) => `<div class="trow" data-box="upper:${u.id}" data-label="${P.esc(u.name)}"><span class="grip" title="끌어서 순서를 바꿉니다">⠿</span><span class="nm"><b>${P.esc(u.name)}</b>${u.side ? `<small style="color:var(--sub)">+ ${P.esc(u.side.name)}</small>` : ""}</span><span><button class="mini" data-act="upper-side" data-id="${u.id}" title="옆에 붙는 장치(예: GPU 서버)">옆 장치</button><button class="x" data-act="upper-del" data-id="${u.id}" title="삭제">×</button></span></div>`).join("")}</div>`,
    () => {
      const n = P.S.groups.filter((g) => g.collector === "dc").length, others = P.S.groups.filter((g) => g.collector !== "dc");
      return `<div class="ask">데이터 수집장치를 몇 대 그립니까?<small>한 대가 그림의 한 열이 됩니다. 기준정보의 수량은 ${P.eq("dc").qty}대입니다.</small></div>
        <div class="counter"><button data-act="dc-minus" title="한 열 줄입니다"${n ? "" : " disabled"}>−</button><b id="dcCount">${n}</b><button data-act="dc-plus" title="한 열 늘립니다">+</button><span style="color:var(--sub)">열</span></div>
        <h3>다른 설비가 직접 집계 장치인 경우 <button class="mini add" data-act="group-add" title="다른 설비를 집계 장치로 추가합니다">+ 추가</button></h3>
        ${others.map((g) => `<div class="trow" data-box="g:${g.id}"><span></span><span class="nm">${P.iconHtml(P.iconName(g.collector))}<b>${P.esc(P.nameOf(g.collector))}</b></span><span><button class="x" data-act="group-del" data-id="${g.id}" title="삭제">×</button></span></div>`).join("") || `<div class="empty">없으면 그대로 두십시오.</div>`}`;
    },
    () => `<div class="ask">집계 장치마다 데이터를 내는 설비를 고르십시오.<small>PLC를 거치면 표시하고, 수집하는 데이터 항목을 적습니다.</small></div>` +
      (P.S.groups.map((g, i) => `<div class="tcard" data-box="g:${g.id}"><div class="head"><span></span><span class="nm">${P.iconHtml(P.iconName(g.collector))}<b>${i + 1}열. ${P.esc(P.nameOf(g.collector))}</b></span><span></span></div>
        <div class="line"><span>대상 설비</span><span class="vals">${P.EQUIP.filter((e) => e.id !== g.collector && !P.isCollector(e.id)).map((e) => { const el2 = P.S.groups.find((q) => q !== g && q.targets.includes(e.id)); return `<span class="chip${g.targets.includes(e.id) ? " on" : ""}" style="cursor:pointer;height:26px;font-size:12px${el2 && !g.targets.includes(e.id) ? ";opacity:0.55" : ""}" data-act="target-toggle" data-id="${g.id}" data-v="${e.id}" title="${el2 ? "다른 열에서 쓰는 설비입니다" : P.esc(e.name)}">${P.esc(e.name)}</span>`; }).join("")}<button class="mini add" data-act="target-custom" data-id="${g.id}" title="기준정보에 없는 설비를 적습니다">직접 입력</button>${g.targets.filter((t) => !P.eq(t)).map((t) => `<span class="tag">${P.esc(t)}<button data-act="target-del" data-id="${g.id}" data-ref="${P.esc(t)}" title="빼기">×</button></span>`).join("")}</span></div>
        <div class="line"><span>PLC</span><span class="vals"><label><input type="checkbox" data-act="plc" data-id="${g.id}"${g.plc ? " checked" : ""}> 거쳐서 수집</label>${g.plc ? ["RS485", "RS232C", "Ethernet"].map((v) => `<span class="chip${g.port === v ? " on" : ""}" style="cursor:pointer;height:26px;font-size:12px" data-act="port" data-id="${g.id}" data-v="${v}">${v}</span>`).join("") : ""}</span></div>
        <div class="line"><span>데이터 항목</span><span><textarea data-data="${g.id}" placeholder="한 줄에 하나씩 (예: 가동 시간)" spellcheck="false">${P.esc(g.data.join("\n"))}</textarea></span></div></div>`).join("") || `<div class="warn">집계 장치가 없습니다. 앞 단계에서 먼저 정하십시오.</div>`),
    () => `<div class="ask">사람이 입력하는 장치와 사무실 기기를 고르십시오.<small>입력 장치는 틀 안 아래에, 사무실 기기는 틀 오른쪽에 그려집니다.</small></div>
      <h3>입력 장치</h3><div class="chips pickable">${["tablet"].concat(P.FREE.filter((f) => /스캐너|POP/.test(f))).map((r) => `<span class="chip${P.S.inputs.some((x) => x.ref === r) ? " on" : ""}" data-act="input-toggle" data-v="${P.esc(r)}">${P.esc(P.nameOf(r))}</span>`).join("")}<span class="chip add" data-act="input-custom">직접 입력</span></div>
      ${P.S.inputs.map((x) => `<div class="tcard" data-box="in:${x.id}"><div class="head"><span></span><span class="nm">${P.iconHtml(P.iconName(x.ref))}<b>${P.esc(P.nameOf(x.ref))}</b></span><span><button class="x" data-act="input-del" data-id="${x.id}" title="삭제">×</button></span></div>
        <div class="line"><span>입력자</span><span class="vals">${["작업자", "검사자", "관리자"].map((v) => `<span class="chip${x.title === v ? " on" : ""}" style="cursor:pointer;height:26px;font-size:12px" data-act="input-title" data-id="${x.id}" data-v="${v}">${v}</span>`).join("")}</span></div>
        <div class="line"><span>데이터 항목</span><span><textarea data-indata="${x.id}" placeholder="한 줄에 하나씩 (예: 투입량)" spellcheck="false">${P.esc(x.data.join("\n"))}</textarea></span></div></div>`).join("")}
      <h3>사무실 기기</h3><div class="chips pickable">${["monitor"].concat(P.FREE.filter((f) => !/스캐너|POP/.test(f))).map((r) => `<span class="chip${P.S.office.some((x) => x.ref === r) ? " on" : ""}" data-act="office-toggle" data-v="${P.esc(r)}">${P.esc(P.nameOf(r))}</span>`).join("")}<span class="chip add" data-act="office-custom">직접 입력</span></div>
      <div id="ofList">${P.S.office.map((x) => `<div class="trow" data-box="of:${x.id}" data-label="${P.esc(P.nameOf(x.ref))}"><span class="grip" title="끌어서 순서를 바꿉니다">⠿</span><span class="nm">${P.iconHtml(P.iconName(x.ref))}<b>${P.esc(P.nameOf(x.ref))}</b></span><span><button class="x" data-act="office-del" data-id="${x.id}" title="삭제">×</button></span></div>`).join("")}</div>`,
    () => linkPanel(),
    () => finishPanel("hw"),
  ],
  collect: [
    () => `<div class="ask">설비를 고른 뒤 도면에서 놓을 곳을 누르십시오.<small>${armed ? `'${P.esc(P.nameOf(armed))}'을(를) 놓을 곳을 도면에서 누르십시오.` : "놓은 설비는 끌어서 옮깁니다. 숫자는 놓은 수/기준정보 수량입니다."}</small></div>
      <div class="chips pickable">${P.EQUIP.map((e) => `<span class="chip${armed === e.id ? " on" : ""}" data-act="arm" data-v="${e.id}" title="${P.esc(e.name)}을(를) 도면에 놓습니다"><span class="no" style="background:${armed === e.id ? "#fff;color:var(--accent)" : P.COLORS[e.kind]};margin-right:5px;width:20px;height:20px">${e.no}</span>${P.esc(e.name)} ${P.planUsage(e.id)}/${e.qty}</span>`).join("")}</div>
      <h3>도면 위 설비 <small>${P.S.plan.items.length}개</small></h3>${P.S.plan.items.map((it) => `<div class="trow" data-box="it:${it.id}"><span class="no" style="background:${P.COLORS[P.kindOf(it.ref)]}">${P.eq(it.ref).no}</span><span class="nm"><b>${P.esc(P.nameOf(it.ref))}</b><small style="color:var(--sub)">${P.esc(P.roomAt(it.x, it.y))}</small></span><span><button class="x" data-act="item-del" data-id="${it.id}" title="도면에서 빼기">×</button></span></div>`).join("") || `<div class="empty">아직 놓은 설비가 없습니다.</div>`}`,
    () => {
      const S = P.S, cols = S.plan.items.filter((it) => { const g = S.groups.find((q) => q.id === it.group); return g && g.collector === it.ref; });
      const rest = S.plan.items.filter((it) => !cols.includes(it));
      return `<div class="ask">집계 장치마다 데이터를 모으는 설비를 고르십시오.<small>고른 설비가 한 집계 영역(타원)으로 묶입니다.</small></div>` +
        (cols.map((c) => `<div class="tcard" data-box="area:${c.group}"><div class="head"><span></span><span class="nm">${P.iconHtml(P.iconName(c.ref))}<b>${P.esc(P.nameOf(c.ref))} · ${P.esc(P.roomAt(c.x, c.y))}</b></span><span></span></div>
          <div class="line"><span>모으는 설비</span><span class="vals">${rest.map((it) => `<span class="chip${it.group === c.group ? " on" : ""}" style="cursor:pointer;height:26px;font-size:12px${it.group && it.group !== c.group ? ";opacity:0.55" : ""}" data-act="area-toggle" data-id="${it.id}" data-v="${c.group}" title="${it.group && it.group !== c.group ? "다른 영역에 있는 설비입니다" : P.esc(P.nameOf(it.ref))}">${P.esc(P.nameOf(it.ref))} · ${P.esc(P.roomAt(it.x, it.y))}</span>`).join("") || `<small style="color:var(--sub)">도면에 다른 설비가 없습니다.</small>`}</span></div></div>`).join("") || `<div class="warn">도면에 집계 장치(데이터 수집장치)가 없습니다. 앞 단계에서 먼저 놓으십시오.</div>`);
    },
    () => linkPanel(),
    () => finishPanel("collect"),
  ],
};
function linkPanel() {
  return `<div class="ask">선에 적을 통신 방식을 고르십시오.<small>두 그림(2.1, 2.7.1)에 같은 값이 쓰입니다.</small></div>
    <h3>집계 선 표기 <small>집계 서버와 집계 장치 사이</small></h3>${chipsOf(P.LINKS.slice(0, 4), P.S.upperLink, "link-upper")}
    <h3>사무실 선 표기 <small>상위 시스템과 사무실 기기 사이</small></h3>${chipsOf(["TCP-IP", "Ethernet", "Wi-Fi"], P.S.officeLink, "link-office")}`;
}
function finishPanel(board) {
  const S = P.S, w = [];
  if (board === "hw") {
    if (!S.groups.length) w.push("집계 장치가 없습니다.");
    S.groups.forEach((g, i) => { if (!g.targets.length) w.push(`${i + 1}열에 대상 설비가 없습니다.`); if (!g.data.length) w.push(`${i + 1}열에 데이터 항목이 없습니다.`); });
    if (!S.office.length && !S.inputs.length) w.push("입력 장치와 사무실 기기가 없습니다.");
  } else {
    if (!S.plan.items.length) w.push("도면에 놓은 설비가 없습니다.");
    else if (!S.plan.items.some((i) => i.group)) w.push("집계 영역이 없습니다.");
  }
  return `<div class="ask">그림에서 상자를 끌어 위치를 다듬으십시오.<small>구성은 바뀌지 않고 위치만 옮겨집니다. 요소가 밖으로 나가면 그림도 넓어집니다.</small></div>
    <div style="padding:4px 12px"><button data-act="auto" title="옮긴 상자를 자동 자리로 되돌립니다">자동 자리로</button></div>
    <h3>빠진 것 확인</h3>${w.map((t) => `<div class="warn">${P.esc(t)}</div>`).join("") || `<div class="okmsg">빠진 것이 없습니다.</div>`}`;
}
function drawPanel() {
  const i = step[P.board], list = STEPS[P.board], body = P.$("#panel .body"), top = body.scrollTop;
  P.$("#panelTitle").textContent = `${i + 1}단계 · ${list[i].name}`;
  body.innerHTML = PANEL[P.board][i]();
  body.scrollTop = top;
  P.$("#prev").disabled = i === 0;
  P.$("#next").textContent = i + 1 < list.length ? `다음: ${list[i + 1].name} ›` : P.board === "hw" ? "데이터 집계 포인트로 ›" : "끝";
  P.$("#next").disabled = i + 1 >= list.length && P.board === "collect";
  const up = P.$("#upList"), of = P.$("#ofList");
  if (up) P.sortable(up, ".trow", (from, to) => O.moveUpper(P.S.upper[from].id, to));
  if (of) P.sortable(of, ".trow", (from, to) => O.moveOffice(P.S.office[from].id, to));
}
function render() { drawCanvas(); drawSteps(); if (!quiet) drawPanel(); }
function go(i) { P.closeAll(); step[P.board] = Math.max(0, Math.min(STEPS[P.board].length - 1, i)); visited[P.board].add(step[P.board]); sel = null; armed = null; hl = null; P.stage.scrollTop = 0; render(); }

const ask = async (r, title, placeholder) => P.editText(r, { title, placeholder: placeholder || "" });
const ACT = {
  "upper-toggle": (r, d) => { const u = P.S.upper.find((x) => x.name === d.v); if (u) { if (!O.removeUpper(u.id)) P.toast("상위 시스템은 하나 이상 있어야 합니다."); } else O.addUpper(d.v, 0); },
  "upper-custom": async (r) => { const v = await ask(r, "상위 시스템 이름", "예: SCADA"); if (v) O.addUpper(v, 0); },
  "upper-side": async (r, d) => { const u = P.S.upper.find((x) => x.id === d.id), v = await P.editText(r, { title: "옆에 붙는 장치 이름(비우면 뺍니다)", value: u.side ? u.side.name : "GPU 서버", allowEmpty: true }); if (v != null) O.setSide(u.id, v, u.side ? u.side.desc : ""); },
  "upper-del": (r, d) => { if (!O.removeUpper(d.id)) P.toast("상위 시스템은 하나 이상 있어야 합니다."); },
  "dc-plus": () => { O.addGroup("dc"); },
  "dc-minus": () => { const g = [...P.S.groups].reverse().find((x) => x.collector === "dc"); if (g) O.removeGroup(g.id); },
  "group-add": async (r) => { const v = await P.pickList(r, { title: "집계 장치 고르기", items: P.eqItems(["dc"], false), custom: "기준정보에 없는 기기 직접 입력" }); if (v) O.addGroup(v); },
  "group-del": (r, d) => O.removeGroup(d.id),
  "target-toggle": (r, d) => { const g = P.S.groups.find((x) => x.id === d.id); if (g.targets.includes(d.v)) O.removeTarget(g.id, d.v); else O.addTarget(g.id, d.v); },
  "target-custom": async (r, d) => { const v = await ask(r, "기준정보에 없는 설비 이름", "예: 침지조"); if (v) O.addTarget(d.id, v); },
  "target-del": (r, d) => O.removeTarget(d.id, d.ref),
  plc: (r, d, node) => O.setPlc(d.id, node.checked),
  port: (r, d) => O.setPort(d.id, d.v),
  "input-toggle": (r, d) => { const x = P.S.inputs.find((q) => q.ref === d.v); if (x) O.removeInput(x.id); else O.addInput(d.v); },
  "input-custom": async (r) => { const v = await ask(r, "입력 장치 이름", "예: POP 단말"); if (v) O.addInput(v); },
  "input-del": (r, d) => O.removeInput(d.id),
  "input-title": (r, d) => O.setInputTitle(d.id, P.S.inputs.find((x) => x.id === d.id).title === d.v ? "" : d.v),
  "office-toggle": (r, d) => { const x = P.S.office.find((q) => q.ref === d.v); if (x) O.removeOffice(x.id); else O.addOffice(d.v); },
  "office-custom": async (r) => { const v = await ask(r, "사무실 기기 이름", "예: PC - 품질팀"); if (v) O.addOffice(v); },
  "office-del": (r, d) => O.removeOffice(d.id),
  "link-upper": (r, d) => O.setLink("upper", d.v),
  "link-office": (r, d) => O.setLink("office", d.v),
  "link-upper-custom": async (r) => { const v = await ask(r, "집계 선 표기", "예: MQTT"); if (v) O.setLink("upper", v); },
  "link-office-custom": async (r) => { const v = await ask(r, "사무실 선 표기", "예: LTE"); if (v) O.setLink("office", v); },
  auto: () => { if (!O.clearOffsets(P.board === "collect" ? "plan" : "hw")) P.toast("옮긴 상자가 없습니다."); },
  arm: (r, d) => { armed = armed === d.v ? null : d.v; render(); },
  "item-del": (r, d) => O.removeItem(d.id),
  "area-toggle": (r, d) => { const it = P.S.plan.items.find((i) => i.id === d.id); O.setItemGroup(it.id, it.group === d.v ? "" : d.v); },
};
/** 그림을 누르면 그 요소를 고치는 단계로 간다(마지막 단계에서는 끌어서 위치를 옮긴다). */
const STEP_OF = { hw: { upper: 0, side: 0, note: 0, wrap: 2, collector: 2, plc: 2, target: 2, data: 2, port: 2, input: 3, title: 3, office: 3, link: 4 }, collect: { item: 0, area: 1, upper: 2, link: 2 } };
function canvasDown(ev) {
  if (ev.button !== 0) return;
  const node = ev.target.closest("[data-id]"), id = node && node.dataset.id, kind = node && node.dataset.kind;
  if (armed) {
    const pl = P.geo.plan, p = P.pt(ev), ref = armed;
    if (pl && p.x >= pl.x && p.x <= pl.x + pl.w && p.y >= pl.y && p.y <= pl.y + pl.h) { armed = null; O.placeItem(ref, Math.max(75, Math.min(P.PLAN.w - 75, p.x - pl.x)), Math.max(60, Math.min(P.PLAN.h - 60, p.y - pl.y))); render(); }
    else P.toast("도면 안을 눌러야 놓입니다.");
    return;
  }
  if (kind === "item") return P.itemMoveDrag(ev, P.boxById(id), { render: drawCanvas, click: () => { if (step.collect > 1) go(0); } });
  if (!node) return;
  if (isLast()) {
    if (kind === "link") return P.offsetDrag(ev, id, { render: drawCanvas, start: (u) => { sel = u; }, click: (u) => { sel = u; render(); } });
    const owner = ev.target.closest(P.OWNER_SEL), unit = P.unitOf(owner && P.boxById(owner.dataset.id));
    if (unit) P.offsetDrag(ev, unit, { render: drawCanvas, start: (u) => { sel = u; }, click: (u) => { sel = u; render(); } });
    return;
  }
  const to = STEP_OF[P.board][kind];
  if (to != null && to !== step[P.board]) P.drag(ev, { click: () => { go(to); P.toast(`'${STEPS[P.board][to].name}' 단계로 옮겼습니다.`); } });
}

P.page({
  key: "d", title: "라안 · 단계별 안내",
  how: "위의 <b>단계</b>를 차례로 따라가며 물음에 답하면 그림이 채워집니다. 지금 단계에 해당하는 부분만 진하게 보입니다. 단계는 눌러서 아무 데나 갈 수 있습니다.",
  right: `<section id="panel"><h2 id="panelTitle"></h2><div class="body tree"></div><div class="stepFoot"><button id="prev" title="앞 단계로 갑니다">‹ 이전</button><button id="next" class="primary" title="다음 단계로 갑니다"></button></div></section>`,
  below: `<div id="steps"></div>`,
  render,
});
P.$("#steps").addEventListener("click", (e) => { const b = e.target.closest("[data-step]"); if (b) go(+b.dataset.step); });
P.$("#prev").onclick = () => go(step[P.board] - 1);
P.$("#next").onclick = () => { if (isLast() && P.board === "hw") { P.setBoard("collect"); } else go(step[P.board] + 1); };
const panel = P.$("#panel .body");
panel.addEventListener("click", (e) => {
  const node = e.target.closest("[data-act]");
  if (node && ACT[node.dataset.act]) ACT[node.dataset.act](node.getBoundingClientRect(), node.dataset, node);
});
panel.addEventListener("change", (e) => {                 // 데이터 항목: 적는 동안에는 다시 그리지 않고, 다 적고 나가면 반영한다
  const t = e.target;
  if (!t.matches("textarea")) return;
  const lines = t.value.split("\n");
  if (typing) { typing.obj.data = typing.orig; typing = null; }
  quiet = true;
  if (t.dataset.data) O.setData(t.dataset.data, lines); else O.setInputData(t.dataset.indata, lines);
  quiet = false;
  P.act();
});
panel.addEventListener("input", (e) => {                  // 적는 대로 그림에 바로 보인다(기록은 다 적고 나갈 때 한 번)
  const t = e.target;
  if (!t.matches("textarea")) return;
  const obj = t.dataset.data ? P.S.groups.find((x) => x.id === t.dataset.data) : P.S.inputs.find((x) => x.id === t.dataset.indata);
  if (!obj) return;
  if (!typing || typing.obj !== obj) typing = { obj, orig: obj.data.slice() };
  obj.data = t.value.split("\n").map((v) => v.trim()).filter(Boolean).slice(0, 20);
  drawCanvas();
});
panel.addEventListener("pointerover", (e) => { const row = e.target.closest("[data-box]"), v = row ? row.dataset.box : null; if (v !== hl && !P.dragging) { hl = v; drawCanvas(); } });
panel.addEventListener("pointerleave", () => { if (hl) { hl = null; drawCanvas(); } });
P.svg.addEventListener("pointerdown", canvasDown);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && armed) { armed = null; render(); } });
const baseSetBoard = P.setBoard;
P.setBoard = (b) => { armed = null; sel = null; baseSetBoard(b); };
render();
window.D = { step, go };
