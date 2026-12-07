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
// 사람 입력 그룹의 상자(manual:<그룹>)를 그리는 그룹인가(collection.manual_box 와 같다): 집계 장치가 없는 사람 입력 그룹은 빈 그룹과 같이
// 틀만 그린다(2026-12-04 사용자 요청: 집계 장치를 고르라고 하지 않는다. 태블릿 등은 연결 기기를 틀 안에 끌어 놓는다)
const manualBox = (g) => !!(g && g.manual && g.collector);
const groupName = (g) => (g.collector ? eqName(g.collector) : "빈 그룹");   // 그룹을 가리키는 이름(집계 장치가 없으면 빈 그룹, 2026-12-03)
function groupText(g) {             // collection.group_label 과 같은 모양
  const t = g.targets.map(eqName).join(", ") || "대상 없음";
  if (!g.collector) return (g.process ? g.process + " · " : "") + t + " (집계 장치 없음)";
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
      // 공정 머리줄은 그림의 공정명 띠와 같은 분홍 띠, 그 공정의 카드는 왼쪽에 같은 색 띠(2026-12-03 사용자 지적: 어느 그룹이 어느 공정인지
      // 알아보기 어려웠다). 공정마다 두던 '그룹 추가'는 없앴다(위의 '그룹 추가' 하나, 새 그룹은 마지막 그룹의 공정을 따른다)
      const hd = document.createElement("li"), nm = document.createElement("span"), n = document.createElement("span");
      hd.className = "phd";
      nm.textContent = p;
      n.className = "n"; n.textContent = "그룹 " + order.filter((x) => x[2] === p).length + "개";
      hd.append(nm, n);
      ul.append(hd);
    }
    const li = document.createElement("li"), add = (cls, text) => { const d = document.createElement("div"); d.className = cls; if (text != null) d.textContent = text; li.append(d); return d; };
    if (proc) li.className = "inp";                 // 공정 안의 카드(왼쪽 분홍 띠)
    li.dataset.gid = g.id;                          // 카드에 마우스를 두면 미리 보기의 그 그룹을 강조(colHover, 2026-12-04 사용자 요청)
    li.addEventListener("pointerenter", () => colHover(g.id));
    li.addEventListener("pointerleave", () => colHover(""));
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
    if (proc && p) title.after(Object.assign(document.createElement("span"), { className: "gp", textContent: p }));   // 카드에도 공정 이름(HW 구성도 카드의 제목 칸은 비어 있다)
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
    del.addEventListener("click", async () => {
      // 지우기 전에 묻는다(2026-11-27 사용자 요청)
      if (!await ask("그룹 " + (i + 1) + "(" + groupText(g) + ")을 삭제하시겠습니까?")) return;
      colEdit.groups.splice(i, 1); cgShow(false); colGroupsCommit("그룹 " + (i + 1) + "을 삭제했습니다."); });
    acts.append(edit, del);
    ul.append(li);
  });
  if (!colEdit.groups.length) manageRow(ul, "수집 그룹이 없습니다. \"그룹 추가\"로 만듭니다.");
  else if (proc && !order.length) manageRow(ul, spaces.length ? "공정별 그림에 나오는 그룹이 없습니다. \"그룹 추가\"로 만들고 공정을 정합니다."
    : "공정을 정한 그룹이 없습니다. \"그룹 추가\"에서 공정을 선택하면 그 공정의 공간이 생깁니다.");
  // 공정별 그림에 나오지 않는 그룹은 보이지 않으므로 몇 개가 어디 있는지 알린다(2026-12-03 사용자 점검: 복사로 온 빈 그룹 9·10을
  // 공정별 그림에서 찾지 못해 지우지 못했다). 목록에 넣지 않는 것은 2026-12-01 사용자 지시(두 그림을 따로 다룸)대로다
  const hidden = proc ? colEdit.groups.map((g, i) => [g, i]).filter(([g]) => !procOf(g)) : [];
  if (proc && hidden.length && order.length)
    manageRow(ul, "공정별 그림에 나오지 않는 그룹: " + hidden.map(([, i]) => "그룹 " + (i + 1)).join(", "), "그룹별 그림에서 고치거나 삭제합니다.");
  $("colGroupsHead").textContent = proc ? "공정별 수집 그룹" : "수집 그룹";
  previewSoon();
}
function openGroupForm(i) {
  // 탭은 저절로 바꾸지 않는다(2026-11-27 사용자 요청: 수정·추가를 누르면 구성 탭으로 바뀌었다). 바뀌는 곳 강조는 구성 탭에서 보인다
  cgIndex = i;
  // 새 그룹은 마지막 그룹의 설정(집계 장치·구분·공정·PLC·사람이 입력 등)을 따른다. 대상 설비·데이터는 비운다(2026-12-03 사용자 지적:
  // 태블릿 그룹 7개를 만들 때마다 기본값 '첫 설비, PLC 체크'를 같은 값으로 고쳤다). 그룹이 없으면 처음 기본값
  const last = colEdit.groups[colEdit.groups.length - 1];
  const g = i != null ? colEdit.groups[i] : last ? { ...last, id: "", targets: [], inputs: [], standard: "", data: [] }
    : { id: "", collector: S.equipment[0] ? S.equipment[0].id : "", kind: "new", link: "유선", process: "", targets: [],
      plc: true, port: "", port_down: "", inputs: [], standard: "", manual: false, data: [], data_type: "", cycle: "" };
  const sel = $("cgCollector");
  sel.innerHTML = "";
  sel.add(new Option("(없음) 틀만 그립니다", ""));   // 빈 그룹(2026-12-03 사용자 결정)
  for (const e of S.equipment) sel.add(new Option(e.name, e.id));
  sel.value = g.collector;
  $("cgUpper").checked = g.upper_line != null ? g.upper_line : !!g.collector;
  $("cgKind").value = g.kind; $("cgLink").value = g.link;
  const pr = $("cgProcess");
  pr.innerHTML = "";
  pr.add(new Option("(정하지 않음)", ""));
  for (const p of S.processes) pr.add(new Option(p, p));
  pr.value = g.process;
  tickList($("cgTargets"), g.targets.map(masterRef).filter(Boolean));
  $("cgFree").value = g.targets.filter((t) => !masterRef(t)).join(", ");
  cgTargetOrder = g.targets.map((t) => masterRef(t) || t);   // 그룹의 대상 설비 순서(그림의 대상 설비 상자 순서)
  drawTargetChips();
  $("cgPlc").checked = g.plc; $("cgPort").value = g.port; $("cgStandard").value = g.standard;
  $("cgPortDown").value = g.port_down || "";
  $("cgInputs").value = (g.inputs || []).map((x) => x.ref + (x.data.length ? ": " + x.data.join(", ") : "")).join("\n");
  cgPlcBefore = null;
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
$("cgCancel").addEventListener("click", () => { cgShow(false); previewSoon(); });
// 그룹 칸은 별도 창(cgDlg)에 있다. 칸이 보이는지(colForm.hidden)는 지금처럼 "그룹을 고치는 중"의 표시로 쓰고, 창을 함께 열고 닫는다
function cgShow(on) {
  $("colForm").hidden = !on;
  if (on && !$("cgDlg").open) $("cgDlg").showModal();
  if (!on && $("cgDlg").open) $("cgDlg").close();
}
$("cgDlg").addEventListener("close", () => { if (!$("colForm").hidden) $("cgCancel").click(); });   // Esc 로 닫으면 취소
for (const ev of ["input", "change"]) $("cgDlg").addEventListener(ev, () => { $("cgMsg").textContent = readGroupForm().err || ""; previewSoon(); });   // 틀린 값은 고치는 즉시 알린다
// 사람이 입력하면 PLC 를 끄고 PLC 칸을 숨긴다(2026-12-03 사용자 지적). 다시 끄면 체크하기 전의 PLC 로 되돌린다(같은 날 사용자 점검:
// 꺼도 PLC 가 켜지지 않았다)
let cgPlcBefore = null;
$("cgManual").addEventListener("change", () => {
  if ($("cgManual").checked) { cgPlcBefore = $("cgPlc").checked; $("cgPlc").checked = false; }
  else { $("cgPlc").checked = cgPlcBefore != null ? cgPlcBefore : true; cgPlcBefore = null; }   // 사람 입력으로 저장된 그룹은 기본(PLC 켬)
  applyColFields();
});
$("cgCollector").addEventListener("change", () => {
  drawTargetChips();
  $("cgUpper").checked = !!$("cgCollector").value;   // 상위 시스템 선의 기본: 집계 장치가 있으면 잇는다(2026-12-03)
  applyColFields();                                  // 집계 장치가 없으면 PLC·표준 연계 칸을 숨긴다
});   // 고치던 그룹을 버리고 강조를 푼다(집계 장치는 대상 후보에서 뺀다)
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
    c.dataset.i = i;                                 // 끌어서 순서 바꾸기(포인터 이벤트, dragReorder, 2026-12-02)
    dragReorder(c, c, { whole: true, items: () => [...wrap.children].filter((t) => t.classList.contains("tag")),
      drop: (to, before) => { cgTargetOrder = moveInList(list, i, +to.dataset.i, before); done(); } });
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
    targets, plc: $("cgPlc").checked, port: $("cgPort").value.trim(), port_down: $("cgPortDown").value.trim(),
    inputs: keepUnder($("cgInputs").value.split("\n").map((ln) => ln.trim()).filter(Boolean).map((ln) => {
      const [ref, rest] = ln.split(/:(.*)/s); return { ref: ref.trim(), data: splitList(rest || "") }; })),
    standard: $("cgCollector").value ? $("cgStandard").value : "", manual: $("cgManual").checked, upper_line: $("cgUpper").checked,
    data: $("cgData").value.split("\n").map((s) => s.trim()).filter(Boolean), data_type: $("cgType").value.trim(), cycle: $("cgCycle").value.trim() };
  if (!g.collector || g.manual) g.plc = false;       // 빈 그룹과 사람 입력 그룹에는 PLC 가 없다(2026-12-03)
  if (g.upper_line === !!g.collector) delete g.upper_line;   // 기본과 같으면 적지 않는다(collection.normalize 와 같다)
  if (targets.includes(g.collector)) return { err: "집계 장치를 대상 설비로 선택할 수 없습니다." };
  if (cgIndex == null) {
    // 저장된 구성의 식별자도 피한다(2026-12-03: 지운 그룹의 식별자를 새 그룹이 받으면 옛 그룹의 자리가 새 그룹에 붙었다)
    const used = new Set(colEdit.groups.concat((S.collection && S.collection.groups) || []).map((x) => x.id));
    let n = 1;
    while (used.has("g" + n)) n += 1;
    g.id = "g" + n;
  } else g.id = colEdit.groups[cgIndex].id;
  return { g };
}
// 그룹 창에 칸이 없는 값(캔버스에서 넣은 수량 counts 등)은 원래 그룹의 것을 남긴다(2026-12-04 기능 점검: 그룹 '수정' → '그룹 적용'이
// 캔버스에서 넣은 수량을 지웠다). 창의 칸이 정하는 값(upper_line 처럼 기본값이면 빠지는 것 포함)은 창의 값으로 바꾼다
const CG_FORM_KEYS = ["id", "collector", "kind", "link", "process", "targets", "plc", "port", "port_down", "inputs", "standard", "manual",
  "upper_line", "data", "data_type", "cycle"];
function cgMerged(g) {
  const old = cgIndex == null ? null : colEdit.groups[cgIndex];
  if (!old) return g;
  const keep = { ...old };
  for (const k of CG_FORM_KEYS) delete keep[k];
  return { ...keep, ...g };
}
// 고치는 중인 그룹을 넣은 구성(미리 보기용). 그룹 칸이 닫혀 있거나 값이 틀리면 null
let cgOpenSig = null;                              // 새 그룹 칸을 열었을 때의 값(고치지 않았으면 그리지 않는다)
function draftGroups() {
  if ($("colForm").hidden) return null;
  const { g } = readGroupForm();
  if (!g || (cgIndex == null && JSON.stringify(g) === cgOpenSig)) return null;
  const groups = colEdit.groups.slice();
  if (cgIndex == null) groups.push(g); else groups[cgIndex] = cgMerged(g);
  return { groups, id: g.id };
}
$("cgApply").addEventListener("click", () => {
  const { g, err } = readGroupForm();
  if (err) { $("cgMsg").textContent = err; return; }
  const added = cgIndex == null;
  if (added) colEdit.groups.push(g); else colEdit.groups[cgIndex] = cgMerged(g);
  cgShow(false);
  colGroupsCommit(added ? "그룹을 추가했습니다." : "그룹 " + (cgIndex + 1) + "을 수정했습니다.");
});
// 그룹을 적용·삭제하면 바로 저장하고 작업판 그림에 반영한다(2026-12-07 사용자 요청: 그룹 하나 추가할 때마다 '저장 전 미리 보기'로 바뀌었다가
// 미리 보기를 눌러야 저장되며 창을 다시 그렸다). 왼쪽 칸의 스크롤은 그대로 둔다. 저장하지 못하면 고친 내용은 창에 두고 까닭을 알린다(colSaveNow)
let colCommitting = false;                          // 저장하는 동안은 저장 전 미리 보기로 바꾸지 않는다(previewSoon)
async function colGroupsCommit(msg) {
  const keep = [$("colDlg").querySelector(".qbody"), $("colGroups")].map((el) => [el, el.scrollTop]);
  colCommitting = true;
  let ok = false;
  try {
    drawColGroups();                                 // 카드는 바로 바꾼다
    ok = await colSyncSaved();
  } finally { colCommitting = false; }
  if (!ok) drawColGroups();                          // 저장하지 못하면 저장 전 미리 보기로 고친 구성을 보인다
  else if (!colMoveShown) setColTab(colTab);
  for (const [el, top] of keep) el.scrollTop = top;
  if (ok) $("colMsg").textContent = msg;
}
$("colAdd").addEventListener("click", () => {
  openGroupForm(null);
  // 공정별 그림에서는 첫 공정 공간(없으면 고객사 공정 목록의 첫 공정)으로 시작한다(공정이 없으면 이 그림에 나오지 않는다, 2026-12-01).
  // 연 그대로면 미리 보기 그대로
  // 마지막 그룹의 공정이 이 그림의 공정 공간이면 그것을 따른다(2026-12-03 사용자 점검: 다른 칸은 마지막 그룹을 따르는데 공정만 첫 공정으로 돌아갔다)
  const lastP = (colEdit.groups[colEdit.groups.length - 1] || {}).process;
  const p0 = colMode !== "collect" && byProcess() ? (colSpaces().includes(lastP) ? lastP : colSpaces()[0] || (S.processes || [])[0]) : "";
  if (p0) { $("cgProcess").value = p0; cgOpenSig = JSON.stringify(readGroupForm().g || null); }
});
// 설비 이미지 창(2026-11-30 사용자 요청: 미리 보기 위 단추로 옮기고, 한데 늘어놓지 않고 상위 시스템·연결 기기 등으로 나눠 보인다)
function drawColPics() {
  const ul = $("colPics"), col = S.collection;
  ul.innerHTML = "";
  const cats = [["상위 시스템", (n) => (col.upper || []).includes(n)], ["연결 기기", (n) => (col.office || []).some((k) => officeBase(k) === n)],
    ["대상 설비", (n) => col.groups.some((g) => !manualBox(g) && g.targets.includes(n))],
    ["입력 장치", (n) => col.groups.some((g) => (g.inputs || []).some((x) => x.ref === n) || (manualBox(g) && (g.collector === n || g.targets.includes(n))))],
    ["PLC", (n) => n === "PLC"], ["메모", (n) => /^note:/.test(n)], ["그 밖", () => true]];
  // 메모의 이미지(2026-12-07): 이름은 "note:<메모 id>"이고 화면에는 메모의 첫 줄로 보인다(picLabel)
  const left = [...S.free_names, ...(col.notes || []).map((n) => "note:" + n.id)];
  for (const [title, test] of cats) {
    const names = left.filter(test);
    if (!names.length) continue;
    for (const n of names) left.splice(left.indexOf(n), 1);
    ul.append(Object.assign(document.createElement("li"), { className: "cat", textContent: title + " · " + names.length }));
    for (const name of names) {
      const has = !!(col.pictures && col.pictures[name]);
      // 이미지가 있으면 글 대신 그 이미지를 작게 보인다(2026-12-01 사용자 요청)
      const li = manageRow(ul, picLabel(name), has ? "" : /^note:/.test(name) ? "이미지 없음" : "이미지 없음(명칭만 그립니다)", "이미지 업로드", "PNG·JPG 이미지를 선택하거나 끌어 놓습니다",
        () => { picName = name; $("colPicFile").click(); });
      li.classList.toggle("nopic", !has);
      // 라이브러리·아이콘·다른 고객사 그림에서 가져오기(2026-12-03 사용자 요청: 설비 정보 창의 '이미지 선택'과 같은 목록)
      const pick = Object.assign(document.createElement("button"), { textContent: "이미지 선택", title: "라이브러리·아이콘에서 선택합니다" });
      pick.addEventListener("click", () => colPicLibrary(name));
      li.append(pick);
      if (has) {
        const im = document.createElement("img");
        im.className = "thumb"; im.alt = ""; im.src = viewUrl("/img/free/" + encodeURIComponent(name) + "?t=" + Date.now());
        li.prepend(im);
        // 이 창에서도 이미지를 삭제한다(2026-12-01 사용자 요청). 상위 시스템 창의 '이미지 삭제'와 같은 서버 기능(수집 구성의 이미지만, 사본을 남긴다)
        const del = Object.assign(document.createElement("button"), { className: "danger", textContent: "이미지 삭제", title: "이 설비의 이미지를 삭제합니다" });
        del.addEventListener("click", async () => {
          const r = await postJson("/api/collection/picture/delete", { name });
          if (!r.ok) { $("picMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
          await load(false);
          drawColPics();
          if (hwInDialog() && sbOn()) await loadHw(); else previewSoon();
          $("picMsg").textContent = r.removed ? picLabel(name) + "의 이미지를 삭제했습니다." : "삭제할 이미지가 없습니다.";
        });
        li.append(del);
      } else li.prepend(Object.assign(document.createElement("span"), { className: "thumb none" }));   // 자리 맞춤용 빈 칸
      fileDrop(li, $("colPicFile").accept, (f) => { picName = name; pickFile($("colPicFile"), f, true); }, (m) => { $("picMsg").textContent = m; });
    }
  }
  if (!S.free_names.length && !(col.notes || []).length) manageRow(ul, "기준정보에 없는 설비가 없습니다. 새로 적은 명칭은 저장한 뒤 이미지를 업로드할 수 있습니다.");
}
// 이미지를 붙이는 이름의 화면 표기: 메모("note:<메모 id>")는 '메모 <첫 줄>', 그 밖은 이름 그대로(2026-12-07)
function picNote(name) { const m = /^note:(n\d+)$/.exec(name || ""); return m ? ((S.collection || {}).notes || []).find((n) => n.id === m[1]) || null : null; }
function picLabel(name) { const nt = picNote(name); return nt ? "메모 " + nt.lines[0] : name; }
$("colPicBtn").addEventListener("click", () => { drawColPics(); $("picMsg").textContent = ""; $("picLib").hidden = true; $("picDlg").showModal(); });
// 설비 이미지 창의 라이브러리 목록(14_equipment_dialog.js 의 showLibrary 를 같이 쓴다). 고르면 그 파일을 받아 업로드와 같은 길로 올린다
const LIB_PIC = { list: "picLibList", note: "picLibNote", add: null, call: async (u) => {
  const r = await api(u, undefined, true);
  if (!r.ok) $("picMsg").textContent = r.offline ? OFFLINE : errorText(r);
  return r;
}, pick: async (path) => {
  const res = await fetch(viewUrl("/library/" + path.split("/").map(encodeURIComponent).join("/"))).catch(() => null);
  if (!res || !res.ok) { $("picMsg").textContent = "이미지를 가져오지 못했습니다."; return; }
  $("picLib").hidden = true;
  await colPicUpload(await res.blob(), path.split("/").pop());
} };
async function colPicLibrary(name) {
  const box = $("picLib");
  if (!box.hidden && picName === name) { box.hidden = true; return; }
  picName = name;
  libName = picNote(name) ? picNote(name).lines[0] : name;   // 메모는 첫 줄과 이름이 맞는 이미지를 먼저 보인다
  $("picLibFind").value = "";
  $("picLibTitle").textContent = picLabel(name);
  $("picMsg").textContent = "";
  if (await showLibrary("", LIB_PIC)) { box.hidden = false; box.scrollIntoView({ block: "nearest" }); }
}
$("picLibFind").addEventListener("input", () => {
  clearTimeout(libFindTimer);
  libFindTimer = setTimeout(() => showLibrary($("picLibFind").value.trim(), LIB_PIC), 250);
});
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
// 값은 colOfficeOrder 에 둔다(2026-12-04: 같은 기기를 여러 번 놓게 되어 체크 상자로는 담을 수 없다). 보관 칸 #colOffice(체크)와
// #colOfficeFree(쉼표 목록)는 목록을 따라 맞추고(officeSet), 보관 칸에만 넣은 기기는 목록 끝에 붙는다(officeList)
function eqLabel(e) {
  const dup = S.equipment.filter((x) => x.name.replace(/\s+/g, "") === e.name.replace(/\s+/g, "")).length > 1;
  return e.name + (dup && e.model ? " (" + e.model + ")" : "");
}
// 같은 연결 기기를 여러 번 놓기(2026-12-04 사용자 요청: "한 종류의 기기를 여러 개 놓을 수도 있어야 한다". 전에는 둘째 것이 하나로 합쳐졌다).
// 목록의 항목은 놓은 것 하나의 열쇠다: 첫째는 기기 그대로, 둘째부터 끝에 "~2", "~3"(빈 번호 중 가장 작은 것). 서버의
// collection.office_base·office_new_key 와 같은 규칙이다. 기기별 값(office_at 등)은 열쇠마다 따로이고, 화면에는 번호를 보이지 않는다
function officeBase(key) { const m = /^(.+)~([2-9]|[1-9]\d{1,2})$/.exec(key || ""); return m ? m[1] : key; }
function officeNewKey(list, base) {
  if (!list.includes(base)) return base;
  let n = 2;
  while (list.includes(base + "~" + n)) n++;
  return base + "~" + n;
}
// 연결 기기 목록(놓은 것의 열쇠, 그림 오른쪽 열의 위에서 아래 순서). 보관 칸에만 있는 것(점검이 칸 값을 직접 넣은 경우 등)은 끝에 붙인다
let colOfficeOrder = [];
function officeList() {
  const out = colOfficeOrder.slice(), has = (r) => out.some((k) => officeBase(k) === r || masterRef(officeBase(k)) === r);
  for (const r of [...tickedIds($("colOffice")), ...splitList($("colOfficeFree").value)]) if (!has(r)) out.push(r);
  return out;
}
function officeSet(list) {                           // 목록을 정하고 보관 칸을 그에 맞춘다
  colOfficeOrder = list.slice();
  const bases = list.map(officeBase), ids = bases.map(masterRef).filter(Boolean);
  for (const cb of $("colOffice").querySelectorAll("input")) cb.checked = ids.includes(cb.value);
  $("colOfficeFree").value = bases.filter((b, i, a) => !masterRef(b) && a.indexOf(b) === i).join(", ");
}
function officeDrop(key) {                           // 뺀 것의 기기별 값을 창의 구성에서 지운다(같은 열쇠로 다시 놓을 때 옛 값이 붙지 않게)
  for (const k of ["office_at", "office_side", "office_counts", "office_style"]) {
    if (colEdit[k]) { delete colEdit[k][key]; if (!Object.keys(colEdit[k]).length) delete colEdit[k]; }
  }
  if (colEdit.office_notes) { colEdit.office_notes = colEdit.office_notes.filter((n) => n.office !== key); if (!colEdit.office_notes.length) delete colEdit.office_notes; }
}
// 연결 기기를 붙일 곳(2026-11-30 사용자 요청): 수집 그룹(틀에), 그 그룹의 대상 설비(바로 아래), 공정(공정별 그림의 공간).
// 그룹별 그림은 붙인 그룹의 틀에, 공정별 그림은 정한 공정(없으면 붙인 그룹의 공정) 공간에 놓이고, 붙이지 않으면 오른쪽 열이다
function officeWhere(ref) {                          // 항목 단추 뒤에 붙는 짧은 표시
  const at = (colEdit.office_at || {})[ref];
  if (!at) return "";
  const gs = colEdit.groups, g = gs.find((x) => x.id === at.host), below = at.place === "below" && !hwCanvasOn() ? "(틀 아래)" : "";
  // 그림마다 붙는 곳이 다를 수 있다(2026-12-07: 끌어 놓기는 그 그림의 붙일 곳만 바꾼다). 지금 고치는 그림에서 붙은 곳을 적는다:
  // 공정별 그림은 공정(space, 없으면 붙인 그룹의 공정. loose 면 붙이지 않은 것), 그룹별 그림은 붙인 그룹(없으면 오른쪽 열)
  if (colMode !== "collect" && byProcess()) { const p = at.space || (!at.loose && g ? g.process : ""); return p ? " · " + p + below : ""; }
  return g ? " · 그룹 " + (gs.indexOf(g) + 1) + (at.under ? " " + hwEqName(at.under) + " 아래" : "") + below : "";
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
    // '수정2'는 놓은 자리가 붙일 곳·자리를 정하므로 두 칸을 두지 않는다(2026-12-03 사용자 결정: 틀 안에 놓으면 그 틀에 붙고, 모든 틀 밖이면 뗀다)
    const cv = hwCanvasOn();
    let h = "<h4>" + hwEsc(hwEqName(officeBase(ref))) + " 연결</h4><div class=\"pair " + (cv ? "q2" : "q4") + "\">" + (cv ? "" : "<label><span class=\"sec\">붙일 곳</span><select class=\"place\" data-k=\"at\">" + o("||", "붙이지 않음(오른쪽 열)")
      + gs.filter((x) => !manualBox(x)).map((g) => o(g.id + "||", "그룹 " + (gs.indexOf(g) + 1) + " · " + groupName(g))).join("")
      + colSpaces().map((p) => o("||" + p, "공정 공간 · " + p)).join("") + "</select></label>"
      + "<label><span class=\"sec\">배치할 자리</span><select class=\"place\" data-k=\"place\"" + (on ? "" : " disabled title=\"붙일 곳을 정하면 선택할 수 있습니다\"") + ">"
      + so("place:in", "틀 안", at.place === "below" ? "" : "place:in") + so("place:below", "틀 아래(틀은 감싸지 않음)", at.place === "below" ? "place:below" : "") + "</select></label>")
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
  const groups = S.collection.groups, no = (g) => "그룹 " + (groups.indexOf(g) + 1);
  const now = (m.host || "") + "|" + (m.under || ""), below = m.place === "below";
  const v = await hwPop(rect, (box, close) => {
    const o = (value, label, cur) => "<option value=\"" + hwEsc(value) + "\"" + (value === cur ? " selected" : "") + ">" + hwEsc(label) + "</option>";
    let at = o("|", "붙이지 않음(맨 아래 줄)", now);
    for (const g of groups.filter((x) => !manualBox(x))) {
      at += o(g.id + "|", no(g) + " · " + groupName(g) + " 틀", now);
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
const colOp = (op, msg) => (board === "hw" && hwInDialog() ? hwRun(op, msg) : colApplyOp(op, msg));
function drawOfficeChips() {
  const wrap = $("colOfficeChips");
  const list = officeList();
  officeSet(list);
  const done = () => { drawOfficeChips(); previewSoon(); };
  wrap.innerHTML = "";
  list.forEach((ref, i) => {                       // 항목 단추: × 로 빼고, 끌어 놓아 순서를 바꾼다(상위 시스템과 같다)
    const base = officeBase(ref), eid = masterRef(base), e = eid && S.equipment.find((x) => x.id === eid);
    const c = document.createElement("span"), x = document.createElement("button");
    c.className = "tag pick"; c.textContent = e ? eqLabel(e) : base;   // 같은 기기를 여러 번 놓아도 이름은 그대로(놓은 번호는 보이지 않는다)
    c.title = (e ? "기준정보 설비" : "기준정보 밖 기기") + " · 눌러 붙일 곳, 끌어 순서 바꾸기";
    // 상위 시스템 행과 같이 사진을 작게. 사진이 없으면 이름만(2026-12-02 사용자 지시: '없음' 칸을 두지 않는다)
    if (!e || e.has_image) {
      const th = document.createElement("img");
      th.className = "uth"; th.alt = ""; th.src = viewUrl(e ? "/img/eq/" + encodeURIComponent(e.id) : upPicUrl(base));
      th.addEventListener("error", () => th.remove());
      c.append(th);
    }
    c.append(Object.assign(document.createElement("span"), { className: "where", textContent: officeWhere(ref).replace(/^ · /, "") || "오른쪽 열" }));
    // 붙일 곳(2026-11-30 사용자 요청: 연결 기기를 각 그룹 또는 공정 아래에 넣는다)
    c.addEventListener("click", (ev) => { if (ev.target !== x) officePlacePick(i, ref, c.getBoundingClientRect(), true); });
    x.textContent = "×"; x.title = "제외합니다"; x.type = "button";
    x.addEventListener("click", () => {             // 그것 하나만 뺀다(같은 기기의 다른 것은 남는다)
      officeSet(list.filter((_, j) => j !== i));
      officeDrop(ref);
      done();
    });
    c.dataset.i = i;                                 // 끌어서 순서 바꾸기(포인터 이벤트, dragReorder, 2026-12-02)
    dragReorder(c, c, { whole: true, items: () => [...wrap.children].filter((t) => t.classList.contains("tag")),
      drop: (to, before) => { officeSet(moveInList(list, i, +to.dataset.i, before)); done(); } });
    c.append(x); wrap.append(c);
  });
  const sel = document.createElement("select"), own = document.createElement("input");
  sel.add(new Option("추가…", ""));
  const g1 = document.createElement("optgroup"), g2 = document.createElement("optgroup");
  g1.label = "기준정보 설비"; g2.label = "기준정보 밖 기기";
  // 이미 놓은 기기도 다시 고를 수 있다(2026-12-04). 기준정보 설비는 남은 대수를 함께 보이고, 남은 대수가 없으면 고를 수 없다
  const cur = list.length ? readColForm() : null;
  const left = (id) => (list.some((k) => masterRef(officeBase(k)) === id) ? hwQtyLeft(id, cur) : null);
  for (const eq of S.equipment) {
    const q = left(eq.id), o = new Option(eqLabel(eq) + (q ? (q.left ? " (" + q.left + "대 남음)" : " (남은 수량 없음)") : ""), "eq:" + eq.id);
    if (q && !q.left) { o.disabled = true; o.title = "기준정보 수량을 모두 놓았습니다"; }
    g1.append(o);
  }
  for (const f of OFFICE_FREE) if (!masterRef(f)) g2.append(new Option(f, "free:" + f));   // 기준정보에 있는 기기는 위 묶음에서 고른다
  // 하나 더 놓는다. 띄어쓰기만 다른 기준정보 밖 기기는 이미 놓은 것과 같은 기기로 본다
  const add = (v) => {
    const same = list.map(officeBase).find((b) => !masterRef(b) && b.replace(/\s+/g, "") === v.replace(/\s+/g, ""));
    officeSet(list.concat(officeNewKey(list, same || v)));
  };
  if (g1.children.length) sel.append(g1);
  if (g2.children.length) sel.append(g2);
  sel.add(new Option("직접 입력…", OWN));
  own.type = "text"; own.hidden = true; own.maxLength = 60; own.placeholder = "적고 Enter";
  sel.addEventListener("change", () => {
    if (sel.value === OWN) { own.hidden = false; own.focus(); return; }
    if (sel.value.startsWith("eq:")) add(sel.value.slice(3));
    else if (sel.value.startsWith("free:")) add(sel.value.slice(5));
    done();
  });
  own.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const v = own.value.trim().replace(/,/g, " "), m = v && masterRef(v), q = m && left(m);
    // 기준정보 설비 명칭을 적으면 그 설비로. 남은 대수가 없거나 끝이 놓은 번호 모양("~2")이면 넣지 않고 까닭을 알린다
    if (q && !q.left) $("colMsg").textContent = eqName(m) + ": 기준정보 수량 " + q.total + "대를 이 그림에 모두 놓았습니다.";
    else if (m) add(m);
    else if (v && officeBase(v) !== v) $("colMsg").textContent = "기기 이름 끝에는 '~숫자'를 쓸 수 없습니다.";
    else if (v) add(v);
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
      c.title = "눌러 명칭·이미지, 끌어 순서 바꾸기"; c.dataset.i = i;
      c.classList.add("pick");
      // 한 행에 하나, 사진 작게(2026-11-30 사용자 요청: 상위 시스템마다 눌러 이름·사진을 관리하므로 한 행씩. 수정 창의 '설비 이미지' 단추 대신)
      const th = document.createElement("img");
      th.className = "uth"; th.alt = ""; th.src = viewUrl(upPicUrl(t) + "?t=" + Date.now());
      th.addEventListener("error", () => th.remove());   // 사진이 없으면 이름만(2026-12-02 사용자 지시: '없음' 칸을 두지 않는다)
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
      // 끌어서 순서 바꾸기(포인터 이벤트, dragReorder, 2026-12-02). 끈 뒤에는 누르기(위 click)로 보지 않는다
      dragReorder(c, c, { whole: true, items: () => [...wrap.children].filter((t) => t.classList.contains("tag")),
        drop: (to, before) => put(moveInList(list, i, +to.dataset.i, before)) });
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
setupFields();
