// 지금 도면의 설치 위치도(layout.png)와 데이터 집계 포인트(collect.png)를 함께 만들고, 고른 그림만 새 창에 연다(2026-11-30 사용자 결정:
// 한 작업판이지만 미리 보기는 그림별로 나눈다)
async function openFigure(which) {
  if (!(await flushSave())) return;
  const data = await api("/api/render", { method: "POST" });
  if (data.ok) { setStatus("그림을 만들었습니다: " + (data.files || [data.file]).join(", ")); window.open(viewUrl("/img/" + which + "?t=" + Date.now()), "_blank"); }
}
$("render").addEventListener("click", () => openFigure("layout"));
$("renderCol").addEventListener("click", () => openFigure("collect"));
$("hwRenderLay").addEventListener("click", () => openFigure("layout"));
// 묶음 단추(▾, 2026-11-26 사용자 요청): 누르면 세부 단추가 아래로 뜬다. 하나만 연다. 세부 단추를 누르면 닫고(표시 묶음 keep 은 그대로),
// 바깥을 누르거나 Esc 로 닫는다. 세부 단추의 id 와 처리기는 그대로다
function closeMenus(except) {
  for (const m of document.querySelectorAll(".mnu")) if (m !== except) { m.querySelector(".mpop").hidden = true; m.querySelector(".mbtn").setAttribute("aria-expanded", "false"); }
}
for (const m of document.querySelectorAll(".mnu")) {
  const b = m.querySelector(".mbtn"), p = m.querySelector(".mpop");
  b.addEventListener("click", (ev) => { ev.stopPropagation(); const open = p.hidden; closeMenus(m); p.hidden = !open; b.setAttribute("aria-expanded", String(open)); });
  p.addEventListener("click", (ev) => { ev.stopPropagation(); if (ev.target.closest("button") && !m.classList.contains("keep")) closeMenus(); });
}
document.addEventListener("pointerdown", (ev) => { if (!ev.target.closest(".mnu")) closeMenus(); }, true);
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && document.querySelector(".mpop:not([hidden])")) closeMenus(); });
// PPT 내보내기: 지금 보는 그림 하나(설치 위치도는 범례 한 장을 붙인다)를 도형 단위로 고칠 수 있는 PPT 로 받는다
// (2026-11-27 사용자 요청: 고객사 전체를 한 파일로 하지 않고 그림마다 따로).
for (const b of document.querySelectorAll(".pptBtn")) b.addEventListener("click", async () => {
  if (!(await flushSave())) return;
  const r = await postJson("/api/export/pptx", { key: figureKey() });
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  setStatus("PPT를 만들었습니다: " + r.slides.join(", "));
  location.href = viewUrl("/out/" + encodeURIComponent(r.file) + "?download=1");
});
// ---- PPT 올리기(고친 PPT 를 도구 자료로 되돌림)와 그림 버전(2026-11-26 사용자 결정, docs/ppt_roundtrip.md)
let pptImport = null, pptTimer = null, pptKey = "";
function pptLabel() {                              // 창에 보일 지금 그림 이름(diagram_versions.figure_label 과 같은 꼴)
  if (board === "hw") return "HW 구성도";
  return (board === "collect" ? "데이터 집계 포인트: " : "설치 위치도: ") + (S && S.drawing_name || "");
}
function figureKey() { return board === "hw" ? "hw" : board + ":" + (S && S.drawing_id || ""); }
async function reloadAfterData() {                   // 자료 파일을 서버가 바꾼 뒤: 상태와 작업판을 다시 읽는다
  await load(true);
  if (sbOn()) { HW = null; await loadHw(); }
}
function cell(tr, text, cls) { const td = tr.insertCell(); td.textContent = text; if (cls) td.className = cls; return td; }
function checkCell(tr, id, on, kind) {
  const td = tr.insertCell(); td.className = "ck";
  const c = document.createElement("input"); c.type = "checkbox"; c.checked = on; c.dataset.id = id; c.dataset.kind = kind;
  c.addEventListener("change", pptCount);
  td.append(c);
}
function pptCount() {
  const n = $("pptBody").querySelectorAll("input[type=checkbox]:checked").length;
  $("pptApply").disabled = !pptImport || !n;
  $("pptApply").textContent = n ? "반영(" + n + ")" : "반영";
}
function drawPpt() {
  const box = $("pptBody");
  box.innerHTML = "";
  if (!pptImport) { pptCount(); return; }
  for (const f of pptImport.figures) {
    const h = document.createElement("h3"); h.textContent = f.label; box.append(h);
    if (f.changes.length) {
      const t = document.createElement("table"), tb = t.createTBody();
      for (const c of f.changes) {
        const tr = tb.insertRow();
        checkCell(tr, c.id, true, "pick");
        cell(tr, c.label); cell(tr, c.before); cell(tr, "→ " + c.after);
      }
      box.append(t);
    } else {
      const p = document.createElement("p"); p.className = "sub"; p.textContent = "바뀐 것이 없습니다."; box.append(p);
    }
    if (f.notes.length) { const ul = document.createElement("ul"); ul.className = "msg"; fillList(ul, f.notes, ""); box.append(ul); }
    if (f.new_shapes.length) {
      const props = (pptImport.proposals || {})[f.key] || [];
      const t = document.createElement("table"), tb = t.createTBody();
      f.new_shapes.forEach((s, i) => {
        const tr = tb.insertRow(), p = props.find((x) => x.shape === i);
        if (p && p.op) checkCell(tr, p.id, true, "extra"); else cell(tr, "", "ck");
        cell(tr, "새 " + s.type + (s.text ? " '" + s.text + "'" : ""));
        cell(tr, p ? (p.op ? "글자 요소로 추가: " + p.text : "반영하지 않음") + (p.reason ? " (" + p.reason + ")" : "") : "");
      });
      box.append(t);
      const row = document.createElement("div"); row.className = "row";
      const b = document.createElement("button"); b.textContent = "Claude로 읽기"; b.title = "새 도형의 뜻을 Claude로 읽습니다";
      b.addEventListener("click", () => pptClaude(f.key));
      const step = document.createElement("span"); step.className = "pptStep"; step.dataset.key = f.key;
      row.append(b, " ", step); box.append(row);
    }
  }
  pptCount();
}
async function pptClaude(key) {
  $("pptMsg").textContent = "";
  if (!(await claudeReady())) return;
  const r = await api("/api/pptx/claude", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ import_id: pptImport.import_id, key }) }, true);
  if (!r.ok) { $("pptMsg").textContent = errorText(r); return; }
  pptPoll();
}
async function pptPoll() {
  clearTimeout(pptTimer);
  if (!pptImport || !$("pptDlg").open) return;
  const r = await api("/api/pptx/status?import=" + encodeURIComponent(pptImport.import_id), undefined, true);
  if (!r.ok) return;
  for (const s of $("pptBody").querySelectorAll(".pptStep")) s.textContent = r.state === "running" && r.key === s.dataset.key ? (r.step || "읽는 중") + (r.pct != null ? " " + r.pct + "%" : "") : "";
  if (r.state === "running") { pptTimer = setTimeout(pptPoll, 1000); return; }
  if (r.state === "error") $("pptMsg").textContent = r.error;
  pptImport.proposals = r.proposals || {};
  drawPpt();
}
for (const b of document.querySelectorAll(".pptInBtn")) b.addEventListener("click", () => {
  pptImport = null; $("pptName").textContent = ""; $("pptMsg").textContent = ""; $("pptFile").value = "";
  pptKey = figureKey();                            // 올린 PPT 는 이 그림에만 반영한다(2026-11-27)
  $("pptFig").textContent = pptLabel();
  drawPpt();
  // PowerPoint 가 없는 PC(서버 등)는 슬라이드 그림 없이 도형 목록만 보낸다(docs/no_office.md)
  $("pptSends").textContent = office().powerpoint ? "'Claude로 읽기'를 누를 때만 슬라이드 그림과 도형 목록을 Claude로 보냅니다."
    : "'Claude로 읽기'를 누를 때만 도형 목록을 Claude로 보냅니다(이 PC에는 PowerPoint가 없어 슬라이드 그림은 보내지 않습니다).";
  $("pptDlg").showModal();
});
$("pptFile").addEventListener("change", async () => {
  const f = $("pptFile").files[0];
  if (!f) return;
  $("pptMsg").textContent = "";
  if (!(await flushSave())) { $("pptMsg").textContent = saveFailText(); return; }
  $("pptName").textContent = f.name + " 읽는 중";
  const r = await api("/api/pptx/read", { method: "POST", headers: { "X-Filename": encodeURIComponent(f.name), "X-Figure": encodeURIComponent(pptKey) }, body: f }, true);
  $("pptName").textContent = f.name;
  if (!r.ok) { pptImport = null; drawPpt(); $("pptMsg").textContent = errorText(r); return; }
  pptImport = r;
  drawPpt();
  if (r.skipped && r.skipped.length) $("pptMsg").textContent = "함께 들어 있는 다른 그림(" + r.skipped.join(", ") + ")은 반영하지 않습니다. 그 그림에서 따로 업로드하십시오.";
});
$("pptApply").addEventListener("click", async () => {
  const picks = [], extra = [];
  for (const c of $("pptBody").querySelectorAll("input[type=checkbox]:checked")) (c.dataset.kind === "extra" ? extra : picks).push(c.dataset.id);
  const r = await api("/api/pptx/apply", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ import_id: pptImport.import_id, picks, extra }) }, true);
  if (!r.ok) { $("pptMsg").textContent = errorText(r); return; }
  pptImport = null;
  $("pptDlg").close();
  await reloadAfterData();
  setStatus(r.versions.length ? "반영했습니다: " + r.versions.map((v) => v.label + " v" + v.v).join(", ") : "반영할 것이 없었습니다");
});
$("pptClose").addEventListener("click", () => { clearTimeout(pptTimer); $("pptDlg").close(); });

function drawVersions(r) {
  // 버전은 "지금 상태 저장"(과 PPT 반영)으로만 만든다. 되돌리기는 버전을 만들지 않는다(2026-11-26 사용자 요청). "지금"은 지금 상태와 같은 버전이다
  verCurrent = r.current;
  $("verSub").textContent = r.label + "의 버전입니다. 버전은 '지금 상태 저장'으로 만들고, 복원해도 새로 만들지 않습니다."
    + (r.current == null && r.versions.length ? " 지금 상태는 아직 버전으로 저장하지 않았습니다." : "")
    + (r.key === "hw" ? " HW 구성도를 복원하면 데이터 수집 구성도 함께 복원됩니다." : "");
  const tb = $("verTable").tBodies[0];
  tb.innerHTML = "";
  if (!r.versions.length) { const tr = tb.insertRow(); cell(tr, "버전이 없습니다. '지금 상태 저장'으로 남깁니다.").colSpan = 5; return; }
  r.versions.forEach((v, i) => {
    const tr = tb.insertRow();
    cell(tr, "v" + v.v); cell(tr, v.time); cell(tr, v.source); cell(tr, v.note || "");
    const td = tr.insertCell(); td.className = "act";
    if (v.v !== r.current) {
      const b = document.createElement("button"); b.textContent = "복원"; b.title = "이 버전으로 복원합니다";
      b.addEventListener("click", () => verAction("restore", { key: r.key, v: v.v }));
      td.append(b);
    } else td.textContent = "지금";
  });
}
let verCurrent = null;
async function verAction(action, body) {
  $("verMsg").textContent = "";
  if (action === "restore" && verCurrent == null
    && !await ask("지금 상태는 버전으로 저장하지 않았습니다. 복원하면 지금 상태는 남지 않습니다(남기려면 먼저 '지금 상태 저장').\n계속 복원하시겠습니까?")) return;
  if (!(await flushSave())) { $("verMsg").textContent = saveFailText(); return; }
  const r = await api("/api/versions/" + action, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, true);
  if (!r.ok) { $("verMsg").textContent = errorText(r); return; }
  drawVersions(r);
  $("verMsg").textContent = action === "restore" ? "v" + body.v + "로 복원했습니다." : r.version.created ? "v" + r.version.v + "로 저장했습니다." : "v" + r.version.v + "와 같아 새로 만들지 않았습니다.";
  if (action === "restore") await reloadAfterData();
}
for (const b of document.querySelectorAll(".verBtn")) b.addEventListener("click", async () => {
  $("verMsg").textContent = ""; $("verNote").value = "";
  if (!(await flushSave())) { setStatus(saveFailText(), true); return; }
  const r = await api("/api/versions?key=" + encodeURIComponent(figureKey()), undefined, true);
  if (!r.ok) { setStatus(errorText(r), true); return; }
  drawVersions(r);
  $("verDlg").showModal();
});
$("verSave").addEventListener("click", () => verAction("save", { key: figureKey(), note: $("verNote").value }));
$("verClose").addEventListener("click", () => $("verDlg").close());

