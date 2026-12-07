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
// ---- 그림을 이미지 파일로 주고받기(2026-12-04 사용자 지시: PPT 는 빼고 이미지 파일로만, docs/figure_image.md). 모든 작업판의 "그림 ▾"
// 다운로드: 사업계획서에 넣는 그림(올린 그림을 넣기로 했으면 그 그림)을 PNG 로 받는다. 업로드: 올린 그림을 사업계획서 반영 때 이 그림 자리에
// 자동 그림 대신 넣는다(사용자 결정). 올린 그림을 넣는 동안 작업판에서 고친 것은 사업계획서 그림에 들어가지 않으므로 메뉴에 알린다.
// 넣을 그림 고르기(2026-12-07 사용자 요청: 자동 그림과 올린 그림을 함께 관리): 올린 그림이 있으면 메뉴에서 "자동 그림"과 "올린 그림" 가운데
// 사업계획서에 넣을 그림을 고른다. 골라도 올린 그림은 지우지 않는다. 지우기는 "올린 그림 지우기"로 따로 한다
const figInput = document.createElement("input");
figInput.type = "file"; figInput.accept = ".png,.jpg,.jpeg,.bmp"; figInput.hidden = true;
document.body.append(figInput);
let figKey = "";                                     // 업로드를 누른 때의 그림(파일을 고르는 동안 작업판이 바뀌어도 그 그림에 넣는다)
function figUpload(key) { return ((S && S.figure_uploads) || {})[key]; }
function figUsed(up) { return !!up && up.use !== false; }   // 사업계획서에 올린 그림을 넣는가(use 가 없던 전 자료는 넣는다)
function figMenuSync() {
  const key = figureKey(), up = figUpload(key), use = figUsed(up);
  for (const m of document.querySelectorAll(".mnu.files")) {
    const now = m.querySelector(".figNow");
    now.hidden = !up;
    now.textContent = !up ? "" : use ? "사업계획서에 올린 그림 '" + up.name + "'을 넣습니다. 작업판에서 고친 것은 들어가지 않습니다."
      : "사업계획서에 자동 그림을 넣습니다. 올린 그림 '" + up.name + "'은 남겨 둡니다.";
    const box = m.querySelector(".figUse");
    box.hidden = !up;
    for (const r of box.querySelectorAll("input")) r.checked = r.value === (use ? "up" : "auto");
    m.querySelector(".figRevert").hidden = !up;
    m.querySelector(".figShow").hidden = !up || figViewing(key) === "up";
  }
}
// ---- 올린 그림 보기(2026-12-04 사용자 요청: 업로드한 그림을 흰 도화지에 띄워 보고, 버전으로도 불러온다)
// 사업계획서에 올린 그림을 넣는 그림은 작업판 위에 그 그림을 덮어 보인다(자동 그림을 고른 그림은 작업판). "자동 그림 보기"를 누르면 이 화면을
// 쓰는 동안 그 그림은 작업판을 보이고, 메뉴의 "올린 그림 보기"로 다시 띄운다. 휠로 확대·축소, 끌어서 이동(작업판과 같은 조작, 2026-11-27 규칙).
// 작업판 크기에 맞춰 처음 띄운다
const figSeen = new Map();                           // 그림 키 -> 보기로 한 쪽("auto" 작업판, "up" 올린 그림). 없으면 넣을 그림을 본다
let figVz = null;                                    // {k, x, y}: 올린 그림의 배율과 왼쪽 위 자리(화면 픽셀)
function figViewing(key) { return figSeen.get(key) || (figUsed(figUpload(key)) ? "up" : "auto"); }
function figViewSync() {
  const key = figureKey(), up = figUpload(key);
  const on = !!up && figViewing(key) === "up";
  $("figView").hidden = !on;
  if (!on) return;
  $("figViewName").textContent = "올린 그림 '" + up.name + "'" + (figUsed(up) ? "(사업계획서 반영 때 넣습니다)" : "(사업계획서에는 자동 그림을 넣습니다)");
  const img = $("figViewImg"), tag = key + "|" + up.time + "|" + up.name + "|" + up.w + "x" + up.h;
  if (img.dataset.tag !== tag) {
    img.dataset.tag = tag; figVz = null; img.style.visibility = "hidden";
    img.src = viewUrl("/api/figure/image?key=" + encodeURIComponent(key) + "&t=" + Date.now());
  } else if (!figVz) figViewFit();
}
// 배율은 그림의 너비·높이로 준다(2026-12-04 사용자 요청: 화질. CSS 배율 변환으로 줄이면 브라우저가 거칠게 줄여 글자가 뭉개졌다)
function figViewPut() {
  const im = $("figViewImg"), s = im.style;
  s.left = figVz.x + "px"; s.top = figVz.y + "px";
  s.width = im.naturalWidth * figVz.k + "px"; s.height = im.naturalHeight * figVz.k + "px";
}
function figViewFit() {
  const im = $("figViewImg"), pane = $("figViewPane"), pw = pane.clientWidth, ph = pane.clientHeight;
  if (!im.naturalWidth || !pw || !ph) return;
  const k = Math.min(pw / im.naturalWidth, ph / im.naturalHeight) * 0.95;
  figVz = { k, x: (pw - im.naturalWidth * k) / 2, y: (ph - im.naturalHeight * k) / 2 };
  figViewPut(); im.style.visibility = "";
}
$("figViewImg").addEventListener("load", figViewFit);
$("figViewAuto").addEventListener("click", () => { figSeen.set(figureKey(), "auto"); figViewSync(); figMenuSync(); });
for (const b of document.querySelectorAll(".figShow")) b.addEventListener("click", () => { figSeen.set(figureKey(), "up"); figViewSync(); figMenuSync(); });
$("figViewPane").addEventListener("wheel", (ev) => {
  if (!figVz) return;
  ev.preventDefault();
  const r = $("figViewPane").getBoundingClientRect(), px = ev.clientX - r.left, py = ev.clientY - r.top;
  const k = Math.min(20, Math.max(0.05, figVz.k * (ev.deltaY < 0 ? 1.15 : 1 / 1.15)));
  figVz = { k, x: px - (px - figVz.x) * k / figVz.k, y: py - (py - figVz.y) * k / figVz.k };   // 마우스 자리를 기준으로
  figViewPut();
}, { passive: false });
$("figViewPane").addEventListener("pointerdown", (ev) => {
  if (!figVz || (ev.button !== 0 && ev.button !== 1)) return;
  ev.preventDefault();
  const pane = $("figViewPane"), s = { x: ev.clientX, y: ev.clientY, x0: figVz.x, y0: figVz.y };
  pane.setPointerCapture(ev.pointerId); pane.classList.add("drag");
  const mv = (e) => { figVz.x = s.x0 + e.clientX - s.x; figVz.y = s.y0 + e.clientY - s.y; figViewPut(); };
  const up = () => { pane.removeEventListener("pointermove", mv); pane.removeEventListener("pointerup", up); pane.removeEventListener("pointercancel", up); pane.classList.remove("drag"); };
  pane.addEventListener("pointermove", mv); pane.addEventListener("pointerup", up); pane.addEventListener("pointercancel", up);
});
$("figViewPane").addEventListener("dblclick", figViewFit);   // 두 번 누르면 다시 맞춤
window.addEventListener("resize", () => { if (!$("figView").hidden) figViewFit(); });
for (const m of document.querySelectorAll(".mnu.files")) m.querySelector(".mbtn").addEventListener("click", figMenuSync);
for (const b of document.querySelectorAll(".figDown")) b.addEventListener("click", async () => {
  if (!(await flushSave())) return;
  const r = await postJson("/api/figure/png", { key: figureKey() });
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  setStatus("그림 파일을 만들었습니다: " + r.file + (r.uploaded ? "(올린 그림)" : ""));
  location.href = viewUrl("/out/" + encodeURIComponent(r.file) + "?download=1");
});
for (const b of document.querySelectorAll(".figUp")) b.addEventListener("click", () => { figKey = figureKey(); figInput.value = ""; figInput.click(); });
figInput.addEventListener("change", async () => {
  const f = figInput.files[0];
  if (!f) return;
  const r = await api("/api/figure/upload", { method: "POST", headers: { "X-Filename": encodeURIComponent(f.name), "X-Figure": encodeURIComponent(figKey) }, body: f }, true);
  if (!r.ok) { setStatus(errorText(r), true); return; }
  S.figure_uploads = r.uploads;
  figSeen.delete(figKey);                            // 올리면 그 그림을 넣는다: 작업판에 띄운다
  if (figKey === figureKey()) figViewSync();
  figMenuSync();
  setStatus("올린 그림을 사업계획서 반영 때 넣습니다: " + r.item.name + (r.version ? "(버전 v" + r.version.v + ")" : ""));
});
for (const r of document.querySelectorAll(".figUse input")) r.addEventListener("change", async () => {
  const key = figureKey(), use = r.value === "up";
  const res = await postJson("/api/figure/use", { key, use });
  if (!res.ok) { setStatus(res.offline ? OFFLINE : errorText(res), true); figMenuSync(); return; }
  S.figure_uploads = res.uploads;
  figSeen.delete(key);                               // 고른 그림을 본다(올린 그림이면 흰 도화지, 자동 그림이면 작업판)
  figViewSync();
  figMenuSync();
  setStatus(use ? "사업계획서 반영 때 올린 그림을 넣습니다" : "사업계획서 반영 때 자동 그림을 넣습니다. 올린 그림은 남겨 둡니다");
});
for (const b of document.querySelectorAll(".figRevert")) b.addEventListener("click", async () => {
  if (!await ask("올린 그림을 지우시겠습니까? 사업계획서 반영 때 자동 그림을 넣습니다.")) return;
  const r = await postJson("/api/figure/revert", { key: figureKey() });
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  S.figure_uploads = r.uploads;
  figViewSync();
  figMenuSync();
  setStatus("올린 그림을 지웠습니다. 사업계획서 반영 때 자동 그림을 넣습니다");
});
// ---- PPT 올리기(고친 PPT 를 도구 자료로 되돌림)와 그림 버전(2026-11-26 사용자 결정, docs/ppt_roundtrip.md)
// PPT 다운로드·업로드 단추는 화면에서 뺐다(2026-12-04). 아래 PPT 올리기 창의 동작은 단추 없이 남아 있다(서버 API 와 함께, docs/figure_image.md)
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

