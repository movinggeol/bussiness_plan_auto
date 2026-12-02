// 데이터 수집 구성 창: 상위 시스템, 사무실 기기, 수집 그룹(집계 장치 1대 + 대상 설비 + 데이터 항목), 기준정보에 없는 설비의 그림.
// 창 안에서는 백업(colEdit)을 고치고 "저장"을 눌러야 collection.json 에 저장한다. 설계는 docs/collection.md.
let colEdit = null, cgIndex = null, picName = "";
function eqName(ref) { const e = S.equipment.find((x) => x.id === ref); return e ? e.name : ref; }
function splitList(text) { return text.split(",").map((s) => s.trim()).filter(Boolean); }
function masterRef(ref) {           // 기준정보 설비 식별자(식별자 또는 띄어쓰기를 무시한 명칭이 같은 설비). 없으면 null
  const key = ref.replace(/\s+/g, "");
  const e = S.equipment.find((x) => x.id === ref || x.name.replace(/\s+/g, "") === key);
  return e ? e.id : null;
}
function tickList(box, checked) {   // 기준정보 H/W 설비 고르기(체크 상자)
  box.innerHTML = "";
  for (const e of S.equipment) {
    const lb = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.value = e.id; cb.checked = checked.includes(e.id);
    lb.append(cb, e.name);
    box.append(lb);
  }
}
function tickedIds(box) { return [...box.querySelectorAll("input:checked")].map((x) => x.value); }
function groupText(g) {             // collection.group_label 과 같은 모양
  const t = g.targets.map(eqName).join(", ") || "대상 없음";
  return (g.process ? g.process + " · " : "") + t + " ← " + eqName(g.collector) + "(" + (g.kind === "new" ? "신규" : "기존") + ")";
}
function drawColGroups() {          // 수집 그룹을 카드로 보인다(2026-11-24 사용자 요청: 목록이 보기 불편했다)
  const ul = $("colGroups");
  ul.innerHTML = "";
  ul.classList.add("cards");
  // 열 기준이 공정별이면 공정 목록 순서로 공정마다 머리줄과 그 공정의 그룹 카드, 끝에 공정 없는 그룹(2026-11-27 사용자 요청: 공정별이면
  // 공정을, 수집 그룹별이면 수집 그룹을 다루는 것이 드러나게). 그룹 번호는 어느 쪽이든 목록 순서(작업판·미리 보기의 "그룹 N"과 같다)
  const proc = colMode !== "collect" && byProcess();
  const spaces = proc ? colSpaces() : [];
  const procOf = (g) => spaces.includes(g.process) ? g.process : "";
  // 공정별 그림에서는 그 그림에 나오는 그룹(공간의 공정인 그룹)만 보인다(2026-12-01 사용자 지시: 그룹별 그림의 그룹이 '공정별 그림에 나오지 않는
  // 그룹'으로 함께 떴다. 두 그림을 따로 다룬다). 공간에 없는 그룹은 그룹별 그림에서 고친다
  const order = proc ? spaces.flatMap((p) => colEdit.groups.map((g, i) => [g, i]).filter(([g]) => procOf(g) === p).map((x) => [...x, p]))
    : colEdit.groups.map((g, i) => [g, i, null]);
  let lastP = null;
  order.forEach(([g, i, p]) => {
    if (proc && p !== lastP) {
      lastP = p;
      const hd = document.createElement("li"), nm = document.createElement("span"), n = document.createElement("span"), add1 = document.createElement("button");
      hd.className = "phd";
      nm.textContent = p;
      n.className = "n"; n.textContent = "그룹 " + order.filter((x) => x[2] === p).length + "개";
      add1.textContent = "그룹 추가"; add1.title = p + "에 그룹을 넣습니다"; add1.type = "button";
      add1.addEventListener("click", () => { openGroupForm(null); $("cgProcess").value = p; cgOpenSig = JSON.stringify(readGroupForm().g || null); previewSoon(); });   // 공정을 넣은 채 연 그대로면 미리 보기 그대로
      hd.append(nm, n, add1);
      ul.append(hd);
    }
    const li = document.createElement("li"), add = (cls, text) => { const d = document.createElement("div"); d.className = cls; if (text != null) d.textContent = text; li.append(d); return d; };
    const head = add("gt"), no = document.createElement("span"), badge = document.createElement("span"), title = document.createElement("span");
    no.className = "gn"; no.textContent = "그룹 " + (i + 1);     // 그림(작업판·미리 보기)의 번호와 같다(2026-11-27 사용자 요청)
    badge.className = "gk"; badge.textContent = g.kind === "new" ? "신규" : "기존";
    badge.style.background = g.kind === "new" ? S.new_color : S.existing_color;
    // HW 구성도: 든 설비(집계 장치, 대상 설비, 입력 장치)만 작은 글씨로 줄여 자르지 않고 적는다(2026-12-02 사용자 요청: 그룹을 알아보기 어려웠다.
    // 핵심 정보만). 통신·데이터 항목은 툴팁. 집계 포인트는 지금처럼 그룹 이름과 연결 요약
    const hwCard = colMode !== "collect";
    const eqs = [...new Set([g.collector, ...g.targets, ...(g.inputs || []).map((x) => x.ref)].filter(Boolean).map(eqName))];
    // 첫 줄은 "그룹 N"·신규/기존, 그 아래에 든 설비를 한 줄에 하나씩 "- 명칭"으로(2026-12-02 사용자 지시)
    title.textContent = hwCard ? "" : groupText(g);
    head.append(no, badge, title);
    if (hwCard) {
      const list = add("geqs");
      for (const n of eqs) list.append(Object.assign(document.createElement("div"), { textContent: "- " + n }));
    }
    // 카드 요약도 그 모양에서 고치는 값만 보인다(2026-11-25 사용자 요청). 집계 포인트: 연결·표준 연계, HW 구성도: 사람 입력·PLC 통신
    const way = (colMode === "collect" ? [g.manual ? "사람 입력" : g.link, g.standard && g.standard + " 표준연계"]
      : [g.manual && "사람 입력", g.plc && "PLC" + (g.port ? "(" + g.port + (g.port_down ? " → " + g.port_down : "") + ")" : "")]).filter(Boolean).join(" · ");
    // 작은 카드(2026-11-27 사용자 요청: 그룹 상자가 너무 크다): 제목 줄 오른쪽에 수정·삭제, 아래 한 줄 요약(통신 · 입력 장치 · 데이터 항목).
    // 요약이 길면 줄임표로 자르고 전체는 툴팁으로 본다
    const data = colMode === "collect" ? "" : g.data.length ? "데이터 " + g.data.slice(0, 3).join(", ") + (g.data.length > 3 ? " 외 " + (g.data.length - 3) + "개" : "") : "데이터 항목 없음";
    const line = [way, colMode !== "collect" && (g.inputs || []).length && "입력 " + g.inputs.map((x) => eqName(x.ref)).join(", "), data].filter(Boolean).join(" · ");
    const full = [way, (g.inputs || []).map((x) => eqName(x.ref)).join(", "), g.data.join(", ")].filter(Boolean).join("\n");
    title.title = groupText(g) + (full ? "\n" + full : "");
    if (line && !hwCard) add("gl", line).title = full;
    const acts = document.createElement("span"), edit = document.createElement("button"), del = document.createElement("button");
    acts.className = "ga";
    head.append(acts);
    edit.textContent = "수정"; edit.title = "이 그룹을 수정합니다"; edit.addEventListener("click", () => openGroupForm(i));
    del.textContent = "삭제"; del.title = "이 그룹을 삭제합니다"; del.className = "danger";
    del.addEventListener("click", () => {
      // 지우기 전에 묻는다(2026-11-27 사용자 요청)
      if (!confirm("그룹 " + (i + 1) + "(" + groupText(g) + ")을 삭제하시겠습니까? 창의 \"저장\"을 눌러야 파일에 반영됩니다.")) return;
      colEdit.groups.splice(i, 1); cgShow(false); drawColGroups(); $("colMsg").textContent = "\"저장\"을 눌러야 반영됩니다."; });
    acts.append(edit, del);
    ul.append(li);
  });
  if (!colEdit.groups.length) manageRow(ul, "수집 그룹이 없습니다. \"그룹 추가\"로 만듭니다.");
  else if (proc && !order.length) manageRow(ul, spaces.length ? "공정별 그림에 나오는 그룹이 없습니다. \"그룹 추가\"로 만들고 공정을 정합니다."
    : "공정을 정한 그룹이 없습니다. \"그룹 추가\"에서 공정을 선택하면 그 공정의 공간이 생깁니다.");
  $("colGroupsHead").textContent = proc ? "공정별 수집 그룹" : "수집 그룹";
  if (colEdit.lines) drawLines();                 // 그룹이 바뀌면 라인 묶음의 고를 수 있는 그룹도 바뀐다
  previewSoon();
}
function openGroupForm(i) {
  // 탭은 저절로 바꾸지 않는다(2026-11-27 사용자 요청: 수정·추가를 누르면 구성 탭으로 바뀌었다). 바뀌는 곳 강조는 구성 탭에서 보인다
  cgIndex = i;
  cgPick = null;
  const g = i == null ? { id: "", collector: S.equipment[0] ? S.equipment[0].id : "", kind: "new", link: "유선", process: "", location: "", targets: [],
    plc: true, port: "", port_down: "", inputs: [], standard: "", manual: false, data: [], data_type: "", cycle: "" } : colEdit.groups[i];
  const sel = $("cgCollector");
  sel.innerHTML = "";
  for (const e of S.equipment) sel.add(new Option(e.name, e.id));
  sel.value = g.collector;
  $("cgKind").value = g.kind; $("cgLink").value = g.link;
  const pr = $("cgProcess");
  pr.innerHTML = "";
  pr.add(new Option("(정하지 않음)", ""));
  for (const p of S.processes) pr.add(new Option(p, p));
  pr.value = g.process;
  $("cgLocation").value = g.location || "";
  tickList($("cgTargets"), g.targets.map(masterRef).filter(Boolean));
  $("cgFree").value = g.targets.filter((t) => !masterRef(t)).join(", ");
  cgTargetOrder = g.targets.map((t) => masterRef(t) || t);   // 그룹의 대상 설비 순서(그림의 대상 설비 상자 순서)
  drawTargetChips();
  $("cgPlc").checked = g.plc; $("cgPort").value = g.port; $("cgStandard").value = g.standard;
  $("cgPortDown").value = g.port_down || "";
  $("cgInputs").value = (g.inputs || []).map((x) => x.ref + (x.data.length ? ": " + x.data.join(", ") : "")).join("\n");
  $("cgManual").checked = g.manual; $("cgType").value = g.data_type; $("cgCycle").value = g.cycle;
  $("cgData").value = g.data.join("\n");
  syncFields();
  applyColFields();
  $("cgMsg").textContent = "";
  $("cgTitle").textContent = i == null ? "수집 그룹 추가" : "그룹 " + (i + 1) + " 수정";
  cgShow(true);
  // 새 그룹 칸을 연 그대로(아무것도 고치지 않음)면 미리 보기를 바꾸지 않는다(2026-12-01 사용자 지적: '그룹 추가'만 눌렀는데 미리 보기가 바뀌었다)
  cgOpenSig = i == null ? JSON.stringify(readGroupForm().g || null) : null;
  previewSoon();                                     // 고친 새 그룹·고치는 그룹은 미리 보기에 강조된다
}
$("cgCancel").addEventListener("click", () => { cgShow(false); cgPick = null; previewSoon(); });
// 그룹 칸은 별도 창(cgDlg)에 있다. 칸이 보이는지(colForm.hidden)는 지금처럼 "그룹을 고치는 중"의 표시로 쓰고, 창을 함께 열고 닫는다
function cgShow(on) {
  $("colForm").hidden = !on;
  if (on && !$("cgDlg").open) $("cgDlg").showModal();
  if (!on && $("cgDlg").open) $("cgDlg").close();
}
$("cgDlg").addEventListener("close", () => { if (!$("colForm").hidden) $("cgCancel").click(); });   // Esc 로 닫으면 취소
for (const ev of ["input", "change"]) $("cgDlg").addEventListener(ev, () => previewSoon());
// 집계 장치 고르기(2026-11-26 사용자 요청: 종류만 고르면 도면의 그 설비 중 아무 것이나 되는 것 같다): 데이터 집계 포인트 모양에서
// 미리 보기에 도면의 그 설비 후보를 원으로 보이고, 누른 것을 이 그룹의 집계 장치로 정한다(도면 배치 items[].area, collect_diagram.assign).
// 고른 것은 "그룹 반영"으로 colPins 에 모으고 "저장" 때 배치에 적는다. 미리 보기는 저장 전 선택(_area_pins)으로 그린다
let cgPick = null, colPins = {};
function draftPins(g) {
  const out = {};
  if (colMode !== "collect" || !g || cgPick == null || !S.layout) return out;
  S.layout.items.forEach((it, i) => {
    if (it.eq !== g.collector) return;
    if (i === cgPick) out[i] = g.id;
    else if ((colPins[i] ?? it.area) === g.id) out[i] = "";        // 같은 그룹으로 골라 둔 다른 대는 푼다
  });
  return out;
}
$("cgCollector").addEventListener("change", () => { cgPick = null; drawTargetChips(); });   // 고치던 그룹을 버리고 강조를 푼다(집계 장치는 대상 후보에서 뺀다)
// 대상 설비(2026-11-27 사용자 요청: 기준정보 설비를 체크 상자로 모두 늘어놓지 않는다). 연결 기기와 같은 방식: 고른 것만 항목 단추(× 빼기,
// 끌어 순서 바꾸기), "추가…"에서 기준정보 설비와 기준정보 밖 설비를 고르거나 직접 적는다. 값은 #cgTargets(체크)와 #cgFree(쉼표)에 두고
// 순서는 cgTargetOrder 에 둔다(이전 "그 밖의 대상" 칸은 여기에 합쳤다)
let cgTargetOrder = [];
function targetList() {
  const ticked = tickedIds($("cgTargets")), free = splitList($("cgFree").value), have = new Set([...ticked, ...free]);
  const out = cgTargetOrder.filter((r, i, a) => have.has(r) && a.indexOf(r) === i);
  for (const r of [...ticked, ...free]) if (!out.includes(r)) out.push(r);
  return out;
}
function drawTargetChips() {
  const wrap = $("cgTargetChips"), ticks = [...$("cgTargets").querySelectorAll("input")], free = splitList($("cgFree").value);
  const list = targetList(), coll = $("cgCollector").value;
  cgTargetOrder = list.slice();
  const done = () => { drawTargetChips(); previewSoon(); };
  wrap.innerHTML = "";
  list.forEach((ref, i) => {
    const cb = ticks.find((x) => x.value === ref), e = cb && S.equipment.find((x) => x.id === ref);
    const c = document.createElement("span"), x = document.createElement("button");
    c.className = "tag"; c.textContent = e ? eqLabel(e) : ref;
    c.title = (cb ? "기준정보 설비" : "기준정보 밖 설비") + " · 끌어 순서 바꾸기";
    x.textContent = "×"; x.title = "제외합니다"; x.type = "button";
    x.addEventListener("click", () => {
      if (cb) cb.checked = false; else $("cgFree").value = free.filter((t) => t !== ref).join(", ");
      cgTargetOrder = cgTargetOrder.filter((r) => r !== ref);
      done();
    });
    c.draggable = true;
    c.addEventListener("dragstart", (ev) => { ev.dataTransfer.setData("text/x-target", String(i)); ev.dataTransfer.effectAllowed = "move"; });
    c.addEventListener("dragover", (ev) => { if ([...ev.dataTransfer.types].includes("text/x-target")) { ev.preventDefault(); c.classList.add("over"); } });
    c.addEventListener("dragleave", () => c.classList.remove("over"));
    c.addEventListener("drop", (ev) => {
      ev.preventDefault();
      const from = +ev.dataTransfer.getData("text/x-target");
      if (Number.isNaN(from) || from === i) { c.classList.remove("over"); return; }
      const l = list.slice(), [moved] = l.splice(from, 1);
      l.splice(i, 0, moved);
      cgTargetOrder = l;
      done();
    });
    c.append(x); wrap.append(c);
  });
  const sel = document.createElement("select"), own = document.createElement("input");
  sel.add(new Option("추가…", ""));
  const g1 = document.createElement("optgroup");
  g1.label = "기준정보 설비";
  for (const cb of ticks.filter((x) => !x.checked && x.value !== coll)) {
    const e = S.equipment.find((x) => x.id === cb.value);
    if (e) g1.append(new Option(eqLabel(e), "eq:" + e.id));
  }
  if (g1.children.length) sel.append(g1);
  sel.add(new Option("직접 입력(기준정보 밖)…", OWN));
  own.type = "text"; own.hidden = true; own.maxLength = 60; own.placeholder = "적고 Enter (예: 침지조)";
  sel.addEventListener("change", () => {
    if (sel.value === OWN) { own.hidden = false; own.focus(); return; }
    if (sel.value.startsWith("eq:")) { const cb = ticks.find((x) => x.value === sel.value.slice(3)); if (cb) { cb.checked = true; cgTargetOrder.push(cb.value); } }
    done();
  });
  own.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const v = own.value.trim().replace(/,/g, " "), m = v && masterRef(v);
    if (m) { const cb = ticks.find((x) => x.value === m); if (cb) { cb.checked = true; cgTargetOrder.push(m); } }
    else if (v && !free.includes(v)) { $("cgFree").value = free.concat(v).join(", "); cgTargetOrder.push(v); }
    done();
  });
  wrap.append(sel, own);
}
$("cgTargets").addEventListener("change", () => drawTargetChips());     // 보관 칸을 직접 바꾼 경우(점검 등)
$("cgFree").addEventListener("input", () => drawTargetChips());
// 그룹 입력 칸의 값을 그룹 하나로 모은다. 틀리면 { err }. 그룹 반영과 미리 보기(고치는 중인 그룹을 넣어 그리기)가 함께 쓴다
// 입력 장치 칸은 "장치: 데이터" 글자라 붙인 대상 설비(under)를 담지 못한다. 같은 장치의 원래 값을 순서대로 짝지어 지킨다(2026-11-30 1:N 붙이기)
function keepUnder(list) {
  const old = cgIndex == null ? [] : ((colEdit.groups[cgIndex] || {}).inputs || []).slice();
  return list.map((x) => {
    const k = old.findIndex((o) => o.ref === x.ref);
    if (k < 0) return x;
    const [o] = old.splice(k, 1);
    return o.under ? { ...x, under: o.under } : x;
  });
}
function readGroupForm() {
  const targets = targetList();                      // 고른 순서 그대로(2026-11-27: 항목 단추로 바꾸며 순서를 지킨다)
  const g = { collector: $("cgCollector").value, kind: $("cgKind").value, link: $("cgLink").value, process: $("cgProcess").value,
    location: $("cgLocation").value.trim(), targets, plc: $("cgPlc").checked, port: $("cgPort").value.trim(), port_down: $("cgPortDown").value.trim(),
    inputs: keepUnder($("cgInputs").value.split("\n").map((ln) => ln.trim()).filter(Boolean).map((ln) => {
      const [ref, rest] = ln.split(/:(.*)/s); return { ref: ref.trim(), data: splitList(rest || "") }; })),
    standard: $("cgStandard").value, manual: $("cgManual").checked,
    data: $("cgData").value.split("\n").map((s) => s.trim()).filter(Boolean), data_type: $("cgType").value.trim(), cycle: $("cgCycle").value.trim() };
  if (!g.collector) return { err: "집계 장치를 선택하십시오." };
  if (targets.includes(g.collector)) return { err: "집계 장치를 대상 설비로 선택할 수 없습니다." };
  if (cgIndex == null) {
    const used = new Set(colEdit.groups.map((x) => x.id));
    let n = 1;
    while (used.has("g" + n)) n += 1;
    g.id = "g" + n;
  } else g.id = colEdit.groups[cgIndex].id;
  return { g };
}
// 고치는 중인 그룹을 넣은 구성(미리 보기용). 그룹 칸이 닫혀 있거나 값이 틀리면 null
let cgOpenSig = null;                              // 새 그룹 칸을 열었을 때의 값(고치지 않았으면 그리지 않는다)
function draftGroups() {
  if ($("colForm").hidden) return null;
  const { g } = readGroupForm();
  if (!g || (cgIndex == null && JSON.stringify(g) === cgOpenSig)) return null;
  const groups = colEdit.groups.slice();
  if (cgIndex == null) groups.push(g); else groups[cgIndex] = g;
  return { groups, id: g.id };
}
$("cgApply").addEventListener("click", () => {
  const { g, err } = readGroupForm();
  if (err) { $("cgMsg").textContent = err; return; }
  if (cgIndex == null) colEdit.groups.push(g); else colEdit.groups[cgIndex] = g;
  Object.assign(colPins, draftPins(g));              // 미리 보기에서 고른 집계 장치는 "저장" 때 배치에 적는다
  cgPick = null;
  cgShow(false);
  drawColGroups();                                   // 미리 보기를 반영한 구성으로 다시 그리고 강조를 푼다
  $("colMsg").textContent = "\"저장\"을 눌러야 반영됩니다.";
});
$("colAdd").addEventListener("click", () => {
  openGroupForm(null);
  // 공정별 그림에서는 첫 공정 공간(없으면 고객사 공정 목록의 첫 공정)으로 시작한다(공정이 없으면 이 그림에 나오지 않는다, 2026-12-01).
  // 연 그대로면 미리 보기 그대로
  const p0 = colMode !== "collect" && byProcess() ? (colSpaces()[0] || (S.processes || [])[0]) : "";
  if (p0) { $("cgProcess").value = p0; cgOpenSig = JSON.stringify(readGroupForm().g || null); }
});
// 설비 이미지 창(2026-11-30 사용자 요청: 미리 보기 위 단추로 옮기고, 한데 늘어놓지 않고 상위 시스템·연결 기기 등으로 나눠 보인다)
function drawColPics() {
  const ul = $("colPics"), col = S.collection;
  ul.innerHTML = "";
  const cats = [["상위 시스템", (n) => (col.upper || []).includes(n)], ["연결 기기", (n) => (col.office || []).includes(n)],
    ["대상 설비", (n) => col.groups.some((g) => !g.manual && g.targets.includes(n))],
    ["입력 장치", (n) => col.groups.some((g) => (g.inputs || []).some((x) => x.ref === n) || (g.manual && (g.collector === n || g.targets.includes(n))))],
    ["PLC", (n) => n === "PLC"], ["그 밖", () => true]];
  const left = [...S.free_names];
  for (const [title, test] of cats) {
    const names = left.filter(test);
    if (!names.length) continue;
    for (const n of names) left.splice(left.indexOf(n), 1);
    ul.append(Object.assign(document.createElement("li"), { className: "cat", textContent: title + " · " + names.length }));
    for (const name of names) {
      const has = !!(col.pictures && col.pictures[name]);
      // 이미지가 있으면 글 대신 그 이미지를 작게 보인다(2026-12-01 사용자 요청)
      const li = manageRow(ul, name, has ? "" : "이미지 없음(명칭만 그립니다)", "이미지 업로드", "PNG·JPG 이미지를 선택하거나 끌어 놓습니다",
        () => { picName = name; $("colPicFile").click(); });
      li.classList.toggle("nopic", !has);
      if (has) {
        const im = document.createElement("img");
        im.className = "thumb"; im.alt = ""; im.src = "/img/free/" + encodeURIComponent(name) + "?t=" + Date.now();
        li.prepend(im);
        // 이 창에서도 이미지를 삭제한다(2026-12-01 사용자 요청). 상위 시스템 창의 '이미지 삭제'와 같은 서버 기능(수집 구성의 이미지만, 사본을 남긴다)
        const del = Object.assign(document.createElement("button"), { className: "danger", textContent: "이미지 삭제", title: "이 설비의 이미지를 삭제합니다" });
        del.addEventListener("click", async () => {
          const r = await postJson("/api/collection/picture/delete", { name });
          if (!r.ok) { $("picMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
          await load(false);
          drawColPics();
          if (hwInDialog() && sbOn()) await loadHw(); else previewSoon();
          $("picMsg").textContent = r.removed ? name + "의 이미지를 삭제했습니다." : "삭제할 이미지가 없습니다.";
        });
        li.append(del);
      } else li.prepend(Object.assign(document.createElement("span"), { className: "thumb none" }));   // 자리 맞춤용 빈 칸
      fileDrop(li, $("colPicFile").accept, (f) => { picName = name; pickFile($("colPicFile"), f, true); }, (m) => { $("picMsg").textContent = m; });
    }
  }
  if (!S.free_names.length) manageRow(ul, "기준정보에 없는 설비가 없습니다. 새로 적은 명칭은 저장한 뒤 이미지를 업로드할 수 있습니다.");
}
$("colPicBtn").addEventListener("click", () => { drawColPics(); $("picMsg").textContent = ""; $("picDlg").showModal(); });
$("picClose").addEventListener("click", () => $("picDlg").close());
$("colProcEdit").addEventListener("click", openProc);   // 공정 목록(고객사 정보)을 고치는 "공정" 창
// ---- 데이터 수집 구성 창의 입력 도우미(2026-11-24 사용자 요청: 선택 상자로 고르고, 그 밖의 값은 직접 입력) ----
// 값은 지금처럼 각 입력 칸(id)이 갖는다(읽고 쓰는 코드는 그대로). combo: 앞에 선택 상자를 두고 '직접 입력…'일 때만 칸을 보인다.
// chips: 쉼표 목록 칸을 숨기고 항목 단추(×로 빼기)와 '추가' 선택 상자로 고친다. syncFields()는 칸 값을 바꾼 뒤 화면을 맞춘다.
const COMBO = { colUpperLink: ["OPC-UA", "TCP-IP"], colOfficeLink: ["TCP-IP", "OPC-UA"],
  cgPort: ["", "RS485", "RS232C", "Ethernet", "Modbus RTU"], cgPortDown: ["", "RS232C", "RS485", "디지털 입출력", "아날로그(4~20mA)"],
  cgType: ["", "수치 계측값", "범주형", "상태값", "이벤트"], cgCycle: ["", "1초", "10초", "1분", "5분", "측정 시", "LOT 단위", "작업 시"] };
const CHIPS = { colUpper: ["AI Server", "MES", "Edge PC", "ERP", "클라우드"] };
const OFFICE_FREE = ["PC - 생산량", "Mobile", "태블릿 PC", "키오스크"];   // 연결 기기 "추가…"의 기준정보 밖 기기 예시
// 연결 기기(2026-11-27 사용자 요청: 기준정보 설비를 체크 상자로 모두 늘어놓으면 설비가 많은 곳에서 알아보기 어렵다): 고른 기기만 항목 단추로
// 보이고, "추가…"에서 기준정보 설비(같은 명칭이 여럿이면 모델명을 붙인다)와 기준정보 밖 기기를 나눠 고르거나 직접 적는다.
// 값은 지금처럼 #colOffice(체크)와 #colOfficeFree(쉼표 목록)에 둔다(readColForm 그대로)
function eqLabel(e) {
  const dup = S.equipment.filter((x) => x.name.replace(/\s+/g, "") === e.name.replace(/\s+/g, "")).length > 1;
  return e.name + (dup && e.model ? " (" + e.model + ")" : "");
}
// 연결 기기의 순서(그림 오른쪽 열의 위에서 아래). 체크·쉼표 목록은 고른 것만 알고 순서를 모르므로 순서는 여기에 둔다.
// 보관 칸에만 있는 것(점검이 칸 값을 직접 넣은 경우 등)은 끝에 붙인다
let colOfficeOrder = [];
function officeList() {
  const ticked = tickedIds($("colOffice")), free = splitList($("colOfficeFree").value), have = new Set([...ticked, ...free]);
  const out = colOfficeOrder.filter((r, i, a) => have.has(r) && a.indexOf(r) === i);
  for (const r of [...ticked, ...free]) if (!out.includes(r)) out.push(r);
  return out;
}
// 연결 기기를 붙일 곳(2026-11-30 사용자 요청): 수집 그룹(틀에), 그 그룹의 대상 설비(바로 아래), 공정(공정별 그림의 공간).
// 그룹별 그림은 붙인 그룹의 틀에, 공정별 그림은 정한 공정(없으면 붙인 그룹의 공정) 공간에 놓이고, 붙이지 않으면 오른쪽 열이다
function officeWhere(ref) {                          // 항목 단추 뒤에 붙는 짧은 표시
  const at = (colEdit.office_at || {})[ref];
  if (!at) return "";
  const gs = colEdit.groups, g = gs.find((x) => x.id === at.host);
  return " · " + (g ? "그룹 " + (gs.indexOf(g) + 1) + (at.under ? " " + hwEqName(at.under) + " 아래" : "") : at.space) + (at.place === "below" ? "(틀 아래)" : "");
}
async function officePlacePick(i, ref, rect, more) {   // more: 왼쪽 행에서 열었다(미리 보기 도구줄의 다른 단추도 "고치기"로 보인다)
  // 왼쪽 행에서 열면 미리 보기 도구줄과 같은 단추를 함께 보인다(2026-12-01 사용자 요청). '연결 설정'은 이 팝업이고 '제외'는 행의 × 와 같다
  const acts = more && (await colBoardReady()) ? hwBoxActions("office:" + readColForm().office.indexOf(ref)).filter((a) => a[0] !== "연결 설정" && a[0] !== "제외") : [];
  if (more) i = readColForm().office.indexOf(ref);
  const cur = readColForm(), at = (cur.office_at || {})[ref] || {}, gs = cur.groups;
  const now = [at.host || "", at.under || "", at.space || ""].join("|");
  // 선이 붙는 쪽(2026-11-30 사용자 요청: 선이 기기를 뚫고 반대쪽까지 갔다. 기기를 눌러 위·아래·왼쪽·오른쪽을 고른다)
  const side = (cur.office_side || {})[ref] || "";
  // 수량도 이 창의 한 칸(2026-12-02 사용자 지시: 도구줄 항목 4개 이하. 전에는 도구줄의 '수량 n대' 단추). 기준정보 수량 중 이 그림에
  // 아직 놓지 않은 만큼만 고르고 몇 대 중 몇 대 남았는지 보인다(같은 날 사용자 요청). 기준정보 밖 기기는 10대까지
  const cnt = (cur.office_counts || {})[ref] || 1, q = hwQtyLeft(ref, cur), top = Math.min(99, q ? Math.max(1, cnt + q.left) : Math.max(10, cnt));
  const v = await hwPop(rect, (box, close) => {
    // 붙일 곳은 선택 상자 하나(2026-12-01 사용자 요청: 그룹마다 "그룹 틀에"·"<설비> 아래" 단추를 늘어놓아 그룹이 늘면 끝없이 길어지고
    // 두 자리의 차이도 보이지 않았다). 그룹을 고르면 그 그룹 틀 아래칸에 놓는다. 저장된 '설비 아래'(under)는 다른 곳을 고를 때까지 둔다
    const sel = at.host ? at.host + "||" : at.space ? "||" + at.space : "||";
    const o = (value, label) => "<option value=\"" + hwEsc(value) + "\"" + (value === sel ? " selected" : "") + ">" + hwEsc(label) + "</option>";
    // 붙일 곳과 배치할 자리는 한 줄의 두 칸(2026-12-02 사용자 요청: 둘은 이어진 값이라 다른 줄이 아니라 같은 줄 다른 열에, 선택 상자로).
    // 선 붙는 쪽도 선택 상자. 붙이지 않았으면 배치할 자리는 고를 수 없다
    const on = !!(at.host || at.space), so = (value, label, cur) => "<option value=\"" + hwEsc(value) + "\"" + (value === cur ? " selected" : "") + ">" + hwEsc(label) + "</option>";
    let h = "<h4>" + hwEsc(hwEqName(ref)) + " 연결</h4><div class=\"pair q4\"><label><span class=\"sec\">붙일 곳</span><select class=\"place\" data-k=\"at\">" + o("||", "붙이지 않음(오른쪽 열)")
      + gs.filter((x) => !x.manual).map((g) => o(g.id + "||", "그룹 " + (gs.indexOf(g) + 1) + " · " + hwEqName(g.collector))).join("")
      + colSpaces().map((p) => o("||" + p, "공정 공간 · " + p)).join("") + "</select></label>"
      + "<label><span class=\"sec\">배치할 자리</span><select class=\"place\" data-k=\"place\"" + (on ? "" : " disabled title=\"붙일 곳을 정하면 선택할 수 있습니다\"") + ">"
      + so("place:in", "틀 안", at.place === "below" ? "" : "place:in") + so("place:below", "틀 아래(틀은 감싸지 않음)", at.place === "below" ? "place:below" : "") + "</select></label>"
      + "<label><span class=\"sec\">선 붙는 쪽</span><select class=\"place\" data-k=\"side\">"
      + [["", "자동"], ["top", "위"], ["bottom", "아래"], ["left", "왼쪽"], ["right", "오른쪽"]].map(([k, l]) => so("side:" + k, l, "side:" + side)).join("") + "</select></label>"
      + "<label><span class=\"sec\">수량</span><select class=\"place\" data-k=\"qty\">"
      + Array.from({ length: top }, (_, n) => so("qty:" + (n + 1), (n + 1) + "대", "qty:" + cnt)).join("") + "</select>"
      + (q ? "<small>총 " + q.total + "대 중 " + q.left + "대 남음</small>" : "") + "</label></div>";
    h += colActsHtml(acts);
    box.innerHTML = h;
    box.classList.add("wide");
    colActsWire(box, close);
    for (const ps of box.querySelectorAll("select.place")) ps.addEventListener("change", () => close(ps.value));
  });
  if (v == null || v === now || v === "side:" + side) return;
  if (v.startsWith("act:")) { acts[+v.slice(4)][2](rect); return; }
  if (v.startsWith("qty:")) {
    if (+v.slice(4) !== cnt) colOp({ op: "set_office_count", index: i, n: +v.slice(4) }, "수량을 수정했습니다");
    return;
  }
  if (v.startsWith("side:")) {
    colOp({ op: "set_office_side", index: i, side: v.slice(5) }, "선 붙는 쪽을 바꿨습니다");
    return;
  }
  if (v.startsWith("place:")) {
    if ((v === "place:below") !== (at.place === "below")) colOp({ op: "set_office_place", index: i, place: v.slice(6) }, v === "place:below" ? "틀 아래에 두었습니다" : "틀 안에 두었습니다");
    return;
  }
  const [host, under, space] = v.split("|");
  colOp({ op: "set_office_at", index: i, host, under, space }, host || space ? "붙일 곳을 정했습니다" : "오른쪽 열로 옮겼습니다");
}
// 사람 입력 그룹의 연결 설정(2026-12-02 사용자 지시: 도구줄 항목 4개 이하). 전에는 도구줄에 '붙일 곳: 그룹 N'과 '틀 아래로'를 따로 두었다.
// 연결 기기의 '연결 설정'과 같이 한 줄의 선택 상자 두 칸(붙일 곳, 배치할 자리). 붙이지 않았으면 배치할 자리는 고를 수 없다
async function manualPlacePick(m, rect) {
  const groups = (hwCtx ? colEdit : S.collection).groups, no = (g) => "그룹 " + (groups.indexOf(g) + 1);
  const now = (m.host || "") + "|" + (m.under || ""), below = m.place === "below";
  const v = await hwPop(rect, (box, close) => {
    const o = (value, label, cur) => "<option value=\"" + hwEsc(value) + "\"" + (value === cur ? " selected" : "") + ">" + hwEsc(label) + "</option>";
    let at = o("|", "붙이지 않음(맨 아래 줄)", now);
    for (const g of groups.filter((x) => !x.manual)) {
      at += o(g.id + "|", no(g) + " · " + hwEqName(g.collector) + " 틀", now);
      for (const t of g.targets) at += o(g.id + "|" + t, no(g) + " · " + hwEqName(t) + " 아래", now);
    }
    box.innerHTML = "<h4>" + hwEsc(hwEqName(m.collector)) + " 연결</h4><div class=\"pair q2\"><label><span class=\"sec\">붙일 곳</span><select class=\"place\" data-k=\"at\">" + at + "</select></label>"
      + "<label><span class=\"sec\">배치할 자리</span><select class=\"place\" data-k=\"place\"" + (m.host ? "" : " disabled title=\"붙일 곳을 정하면 선택할 수 있습니다\"") + ">"
      + o("place:in", "틀 안", below ? "" : "place:in") + o("place:below", "틀 아래(틀은 감싸지 않음)", below ? "place:below" : "") + "</select></label></div>"
      + "<p class=\"sub\">공정별 그림에서는 그룹의 공정 공간에 배치됩니다.</p>";
    box.classList.add("wide");
    for (const ps of box.querySelectorAll("select.place")) ps.addEventListener("change", () => close(ps.value));
  });
  if (v == null || v === now) return;
  if (v.startsWith("place:")) {
    if ((v === "place:below") !== below) hwRun({ op: "set_place", id: m.id, place: v.slice(6) }, v === "place:below" ? "틀 아래에 두었습니다" : "틀 안에 두었습니다");
    return;
  }
  const [host, under] = v.split("|");
  hwRun({ op: "set_host", id: m.id, host, under }, host ? "붙일 곳을 정했습니다" : "붙일 곳을 해제했습니다");
}
// 창의 고치기 하나: 구성 탭(미리 보기)이나 위치 탭이 아닌 때는 저장 전 구성에, 위치 탭이면 바로 저장(hwRun, 2026-11-30)
const colOp = (op, msg) => (!hwCtx && board === "hw" && hwInDialog() ? hwRun(op, msg) : colApplyOp(op, msg));
function drawOfficeChips() {
  const wrap = $("colOfficeChips"), ticks = [...$("colOffice").querySelectorAll("input")], free = splitList($("colOfficeFree").value);
  const list = officeList();
  colOfficeOrder = list.slice();
  const done = () => { drawOfficeChips(); previewSoon(); };
  wrap.innerHTML = "";
  list.forEach((ref, i) => {                       // 항목 단추: × 로 빼고, 끌어 놓아 순서를 바꾼다(상위 시스템과 같다)
    const cb = ticks.find((x) => x.value === ref), e = cb && S.equipment.find((x) => x.id === ref);
    const c = document.createElement("span"), x = document.createElement("button");
    c.className = "tag pick"; c.textContent = e ? eqLabel(e) : ref;
    c.title = (cb ? "기준정보 설비" : "기준정보 밖 기기") + " · 눌러 붙일 곳, 끌어 순서 바꾸기";
    const none = () => Object.assign(document.createElement("span"), { className: "uth none", textContent: "없음", title: "이미지 없음" });
    let th = none();                                   // 상위 시스템 행과 같이 사진을 작게(없으면 '없음')
    if (!e || e.has_image) {
      th = document.createElement("img");
      th.className = "uth"; th.alt = ""; th.src = e ? "/img/eq/" + encodeURIComponent(e.id) : upPicUrl(ref);
      th.addEventListener("error", () => th.replaceWith(none()));
    }
    c.append(th, Object.assign(document.createElement("span"), { className: "where", textContent: officeWhere(ref).replace(/^ · /, "") || "오른쪽 열" }));
    // 붙일 곳(2026-11-30 사용자 요청: 연결 기기를 각 그룹 또는 공정 아래에 넣는다)
    c.addEventListener("click", (ev) => { if (ev.target !== x) officePlacePick(i, ref, c.getBoundingClientRect(), true); });
    x.textContent = "×"; x.title = "제외합니다"; x.type = "button";
    x.addEventListener("click", () => {
      if (cb) cb.checked = false; else $("colOfficeFree").value = free.filter((t) => t !== ref).join(", ");
      colOfficeOrder = colOfficeOrder.filter((r) => r !== ref);
      done();
    });
    c.draggable = true;
    c.addEventListener("dragstart", (ev) => { ev.dataTransfer.setData("text/x-office", String(i)); ev.dataTransfer.effectAllowed = "move"; });
    c.addEventListener("dragover", (ev) => { if ([...ev.dataTransfer.types].includes("text/x-office")) { ev.preventDefault(); c.classList.add("over"); } });
    c.addEventListener("dragleave", () => c.classList.remove("over"));
    c.addEventListener("drop", (ev) => {
      ev.preventDefault();
      const from = +ev.dataTransfer.getData("text/x-office");
      if (Number.isNaN(from) || from === i) { c.classList.remove("over"); return; }
      const l = list.slice(), [moved] = l.splice(from, 1);
      l.splice(i, 0, moved);
      colOfficeOrder = l;
      done();
    });
    c.append(x); wrap.append(c);
  });
  const sel = document.createElement("select"), own = document.createElement("input");
  sel.add(new Option("추가…", ""));
  const g1 = document.createElement("optgroup"), g2 = document.createElement("optgroup");
  g1.label = "기준정보 설비"; g2.label = "기준정보 밖 기기";
  for (const cb of ticks.filter((x) => !x.checked)) {
    const e = S.equipment.find((x) => x.id === cb.value);
    if (e) g1.append(new Option(eqLabel(e), "eq:" + e.id));
  }
  for (const f of OFFICE_FREE) if (!free.includes(f)) g2.append(new Option(f, "free:" + f));
  if (g1.children.length) sel.append(g1);
  if (g2.children.length) sel.append(g2);
  sel.add(new Option("직접 입력…", OWN));
  own.type = "text"; own.hidden = true; own.maxLength = 60; own.placeholder = "적고 Enter";
  sel.addEventListener("change", () => {
    if (sel.value === OWN) { own.hidden = false; own.focus(); return; }
    if (sel.value.startsWith("eq:")) { const cb = ticks.find((x) => x.value === sel.value.slice(3)); if (cb) { cb.checked = true; colOfficeOrder.push(cb.value); } }
    else if (sel.value.startsWith("free:")) { $("colOfficeFree").value = free.concat(sel.value.slice(5)).join(", "); colOfficeOrder.push(sel.value.slice(5)); }
    done();
  });
  own.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const v = own.value.trim().replace(/,/g, " "), m = v && masterRef(v);
    if (m) { const cb = ticks.find((x) => x.value === m); if (cb) { cb.checked = true; colOfficeOrder.push(m); } }   // 기준정보 설비 명칭을 적으면 그 설비로
    else if (v && !free.includes(v)) { $("colOfficeFree").value = free.concat(v).join(", "); colOfficeOrder.push(v); }
    done();
  });
  wrap.append(sel, own);
}
const OWN = "\u0001직접";
function setupFields() {
  for (const [id, opts] of Object.entries(COMBO)) {
    const inp = $(id), sel = document.createElement("select"), wrap = document.createElement("div");
    wrap.className = "combo"; sel.id = id + "Pick";
    for (const o of opts) sel.add(new Option(o || "(없음)", o));
    sel.add(new Option("직접 입력…", OWN));
    inp.replaceWith(wrap); wrap.append(sel, inp);
    const lb = document.querySelector(`label[for="${id}"]`);
    if (lb) lb.htmlFor = sel.id;
    sel.addEventListener("change", () => {
      if (sel.value === OWN) { inp.hidden = false; inp.value = ""; inp.focus(); } else { inp.value = sel.value; inp.hidden = true; }
    });
  }
  for (const [id, opts] of Object.entries(CHIPS)) {
    const inp = $(id), wrap = document.createElement("div");
    inp.hidden = true; wrap.className = "chips"; wrap.id = id + "Chips"; wrap.dataset.opts = JSON.stringify(opts);
    inp.after(wrap);
    const lb = document.querySelector(`label[for="${id}"]`);
    if (lb) lb.removeAttribute("for");
  }
}
function drawChips(id) {
  const inp = $(id), wrap = $(id + "Chips"), list = splitList(inp.value), opts = JSON.parse(wrap.dataset.opts);
  const put = (l) => { inp.value = l.join(", "); drawChips(id); previewSoon(); };
  wrap.innerHTML = "";
  list.forEach((t, i) => {
    const c = document.createElement("span"), x = document.createElement("button");
    c.className = "tag"; c.textContent = t;
    x.textContent = "×"; x.title = "제외합니다"; x.type = "button";
    x.addEventListener("click", () => put(list.filter((_, j) => j !== i)));
    c.append(x); wrap.append(c);
    if (id === "colUpper") {                       // 상위 시스템은 위에서 아래 순서다: 끌어 놓아 순서를 바꾼다(2026-11-24 사용자 요청)
      c.draggable = true; c.title = "눌러 명칭·이미지, 끌어 순서 바꾸기";
      c.classList.add("pick");
      // 한 행에 하나, 사진 작게(2026-11-30 사용자 요청: 상위 시스템마다 눌러 이름·사진을 관리하므로 한 행씩. 수정 창의 '설비 이미지' 단추 대신)
      const th = document.createElement("img");
      th.className = "uth"; th.alt = ""; th.src = upPicUrl(t) + "?t=" + Date.now();
      th.addEventListener("error", () => { th.replaceWith(Object.assign(document.createElement("span"), { className: "uth none", textContent: "없음", title: "이미지 없음" })); });
      c.append(th);
      // 누르면 상위 시스템 창(명칭·사진, 2026-11-27 사용자 요청: HW 구성도 작업판과 같게). 명칭은 이 창의 목록만 고친다
      // 2026-12-01 사용자 요청: 미리 보기 도구줄과 같은 단추(이름·이미지, 옆 상자 추가, 메모 추가, 원래 위치로)를 팝업으로. 그룹 칸을 여는 중이면 전처럼 바로 창
      c.addEventListener("click", async (ev) => {
        if (ev.target === x) return;
        const r = c.getBoundingClientRect();
        const acts = (await colBoardReady()) ? hwBoxActions("upper:" + i).filter((a) => a[0] !== "제외") : [];
        if (!acts.length) { openUpperFromCol(i, list); return; }
        const v = await hwPop(r, (box, close) => {
          box.innerHTML = "<h4>" + hwEsc(t) + "</h4>" + colActsHtml(acts);
          colActsWire(box, close);
        });
        if (v && v.startsWith("act:")) acts[+v.slice(4)][2](r);
      });
      c.addEventListener("dragstart", (ev) => { ev.dataTransfer.setData("text/x-upper", String(i)); ev.dataTransfer.effectAllowed = "move"; });
      c.addEventListener("dragover", (ev) => { if ([...ev.dataTransfer.types].includes("text/x-upper")) { ev.preventDefault(); c.classList.add("over"); } });
      c.addEventListener("dragleave", () => c.classList.remove("over"));
      c.addEventListener("drop", (ev) => {
        ev.preventDefault();
        const from = +ev.dataTransfer.getData("text/x-upper");
        if (Number.isNaN(from) || from === i) { c.classList.remove("over"); return; }
        const l = list.slice(), [moved] = l.splice(from, 1);
        l.splice(i, 0, moved);
        put(l);
      });
    }
  });
  const sel = document.createElement("select"), own = document.createElement("input");
  sel.add(new Option("추가…", ""));
  for (const o of opts) if (!list.includes(o)) sel.add(new Option(o, o));
  sel.add(new Option("직접 입력…", OWN));
  own.type = "text"; own.hidden = true; own.maxLength = 60; own.placeholder = "적고 Enter";
  sel.addEventListener("change", () => {
    if (sel.value === OWN) { own.hidden = false; own.focus(); return; }
    if (sel.value) put(list.concat(sel.value));
  });
  own.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const v = own.value.trim().replace(/,/g, " ");
    if (v && !list.includes(v)) put(list.concat(v)); else drawChips(id);
  });
  wrap.append(sel, own);
}
function syncFields() {
  for (const [id, opts] of Object.entries(COMBO)) {
    const inp = $(id), v = inp.value.trim(), hit = opts.includes(v);
    $(id + "Pick").value = hit ? v : OWN;
    inp.hidden = hit;
  }
  for (const id of Object.keys(CHIPS)) drawChips(id);
  drawOfficeChips();
}
// 라인 묶음: 라인 이름과 그 라인에 넣을 수집 그룹(체크). 한 그룹은 한 라인에만 둔다.
function drawLines() {
  const box = $("colLines");
  box.innerHTML = "";
  const hint = document.createElement("p");
  hint.className = "hint";
  hint.textContent = "여러 수집 그룹을 한 생산 라인으로 묶으면 HW 구성도에서 라인 이름 띠 아래에 나란히 배치됩니다.";
  box.append(hint);
  (colEdit.lines || []).forEach((ln, i) => {
    const row = document.createElement("div"), name = document.createElement("input"), del = document.createElement("button");
    row.className = "lrow";
    name.type = "text"; name.value = ln.name; name.maxLength = 60; name.placeholder = "라인 이름 (예: 두부라인_제조실)";
    name.addEventListener("input", () => { ln.name = name.value; });
    row.append(name);
    for (const g of colEdit.groups) {
      const lb = document.createElement("label"), cb = document.createElement("input");
      cb.type = "checkbox"; cb.checked = ln.groups.includes(g.id);
      cb.addEventListener("change", () => {
        for (const other of colEdit.lines) other.groups = other.groups.filter((x) => x !== g.id);
        if (cb.checked) ln.groups.push(g.id);
        ln.groups.sort((a, b) => colEdit.groups.findIndex((x) => x.id === a) - colEdit.groups.findIndex((x) => x.id === b));
        drawLines();
      });
      lb.append(cb, " " + groupText(g));
      row.append(lb);
    }
    if (!colEdit.groups.length) row.append("수집 그룹을 먼저 만드십시오.");
    del.textContent = "삭제"; del.className = "danger"; del.title = "이 라인을 삭제합니다"; del.type = "button";
    del.addEventListener("click", () => { colEdit.lines.splice(i, 1); drawLines(); previewSoon(); });
    row.append(del);
    box.append(row);
  });
}
$("colLineAdd").addEventListener("click", () => { (colEdit.lines = colEdit.lines || []).push({ name: "", groups: [] }); drawLines(); });
setupFields();
