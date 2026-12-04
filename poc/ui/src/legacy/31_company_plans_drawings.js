// 고객사 등록·정보 수정
let coEdit = null;
function openCompany(id) {
  coEdit = id;
  const c = id ? WS.companies.find((x) => x.id === id) : null;
  $("coTitle").textContent = id ? "고객사 정보 수정" : "고객사 등록";
  $("coName").value = c ? c.name : "";
  $("coBiz").value = c ? c.business : "";
  $("coMsg").textContent = "";
  $("coBizBox").hidden = true; $("coBizPick").setAttribute("aria-expanded", "false");
  showBizForms();
  $("coDlg").showModal();
  // NAS 사업 목록은 'NAS에서 선택'을 누를 때 읽는다(2026-12-04 기능 점검: 창을 열 때 미리 읽자 NAS 가 느린 날 서버가 2분 가까이 멈췄다).
  // 한 번 읽은 목록은 잠시 기억하므로(biz_forms.CACHE_SEC) 다시 열면 사업명에 맞는 양식이 바로 보인다
}
// ---- 사업명과 양식(2026-11-26 사용자 요청, biz_forms.py): NAS 사업 폴더의 사업명을 고르고 그 사업의 사업계획서 양식을 내려받는다 ----
let BIZ = null, bizLoading = null;
async function loadBizForms(refresh) {
  if (bizLoading) return bizLoading;
  if (BIZ && BIZ.ok && !refresh) { drawBizItems(); showBizForms(); return; }
  $("coBizNote").textContent = "NAS에서 사업 목록을 읽는 중입니다.";
  bizLoading = (async () => {
    const r = await api("/api/bizforms" + (refresh ? "?refresh=1" : ""), undefined, true);
    BIZ = r;
    bizLoading = null;
    drawBizItems(); showBizForms();
  })();
  return bizLoading;
}
function bizByName(name) {
  const k = (name || "").replace(/\s+/g, "");
  return BIZ && BIZ.ok && k ? BIZ.businesses.find((b) => b.name.replace(/\s+/g, "") === k) : null;
}
function drawBizItems() {
  const ul = $("coBizItems");
  ul.innerHTML = "";
  if (!BIZ) return;
  if (!BIZ.ok) { $("coBizNote").textContent = errorText(BIZ); return; }
  const q = $("coBizFind").value.replace(/\s+/g, "").toLowerCase();
  let year = null, n = 0;
  for (const b of BIZ.businesses) {
    if (q && !b.name.replace(/\s+/g, "").toLowerCase().includes(q)) continue;
    if (b.year !== year) { year = b.year; const h = document.createElement("li"); h.className = "yr"; h.textContent = year + "년"; ul.append(h); }
    const li = document.createElement("li");
    li.textContent = b.name.replace(/^20\d\d /, "");
    li.title = b.folder;
    li.classList.toggle("on", b.name === $("coBiz").value.trim());
    const sm = document.createElement("small");
    sm.textContent = b.forms.length ? "양식 " + b.forms.length + "개" : "양식 없음";
    li.append(sm);
    li.addEventListener("click", () => {
      $("coBiz").value = b.name;
      $("coBizBox").hidden = true; $("coBizPick").setAttribute("aria-expanded", "false");
      showBizForms();
    });
    ul.append(li);
    n += 1;
  }
  $("coBizNote").textContent = n ? "NAS 사업 폴더 " + BIZ.businesses.length + "개(올해부터). 선택하면 사업명에 넣고 양식을 보입니다."
    : "맞는 사업이 없습니다. 사업명을 직접 적어도 됩니다.";
}
function showBizForms() {                          // 사업명에 맞는 NAS 사업의 양식 파일과 내려받기
  const b = bizByName($("coBiz").value), box = $("coFormList");
  box.innerHTML = "";
  $("coForms").hidden = !b;
  if (!b) return;
  if (!b.forms.length) { const s = document.createElement("span"); s.textContent = "이 사업 폴더에서 사업계획서 양식을 찾지 못했습니다."; box.append(s); return; }
  for (const f of b.forms) {
    const row = document.createElement("div"), nm = document.createElement("span");
    row.className = "fr"; nm.textContent = f.name;
    row.append(nm);
    for (const x of [f].concat(f.alt || [])) {
      const a = document.createElement("a");
      a.className = "btn"; a.href = "/bizforms/" + encodeURIComponent(x.id); a.download = x.name;
      a.textContent = "다운로드(." + x.ext + ")"; a.title = x.name;
      row.append(a);
    }
    box.append(row);
  }
}
$("coBizPick").addEventListener("click", () => {
  const open = $("coBizBox").hidden;
  $("coBizBox").hidden = !open; $("coBizPick").setAttribute("aria-expanded", String(open));
  if (open) { $("coBizFind").value = ""; loadBizForms(false); drawBizItems(); $("coBizFind").focus(); }
});
$("coBizFind").addEventListener("input", drawBizItems);
$("coBiz").addEventListener("input", showBizForms);
// 등록 ▾(2026-12-02 사용자 요청): 단추 아래 펼침 메뉴에서 고른다. 묶음 단추는 머리글로 누름을 넘기지 않으므로 접힌 고객사 목록은 여기서 편다
$("coAdd").addEventListener("click", () => { const h = $("coAdd").closest("h2"); if (h.classList.contains("folded")) setFold(h, false); });
$("addCo").addEventListener("click", () => openCompany(null));
$("addGrp").addEventListener("click", () => openMembers(null));
$("coClose").addEventListener("click", () => $("coDlg").close());
$("coOk").addEventListener("click", async () => {
  if (S && !(await flushSave())) { $("coMsg").textContent = saveFailText(); return; }
  const body = { name: $("coName").value, business: $("coBiz").value };      // 공정은 HW 구성도의 "공정" 창에서 고친다
  const r = await postJson(coEdit ? "/api/companies/" + encodeURIComponent(coEdit) : "/api/companies", body);
  if (!r.ok) { $("coMsg").textContent = errorText(r); return; }
  $("coDlg").close();
  if (!coEdit) { view.company = r.id; view.drawing = ""; forgetImages(true); setPlacing(null); clipboard = []; quoteQty = {}; }   // 등록한 고객사를 연다
  await load(!coEdit);
  setStatus(coEdit ? "고객사 정보를 수정했습니다" : "고객사를 등록했습니다");
});
// 고객사 삭제: 고객사 폴더 전체(기준정보, 도면, 사업계획서, 결과물)를 작업 폴더의 trash 로 옮긴다. 지운 뒤에는 남은 첫 고객사를 연다
// ---- 고객사 아래 두 단(입력 자료, 결과물) 접고 펴기(2026-11-30 사용자 요청). 고객사마다 이 브라우저에 기억한다 ----
let secShut = (() => { try { return JSON.parse(localStorage.getItem("bpa.secShut")) || {}; } catch (e) { return {}; } })();
function applySecShut() {
  const mine = secShut[view.company] || {};
  for (const h of document.querySelectorAll("#coBox .coSec")) {
    const shut = !!mine[h.dataset.sec];
    h.classList.toggle("shut", shut);
    h.setAttribute("aria-expanded", String(!shut));
    document.querySelector('#coBox .secBody[data-sec="' + h.dataset.sec + '"]').hidden = shut;
  }
}
function toggleSec(sec) {
  if (!view.company) return;
  const mine = secShut[view.company] = secShut[view.company] || {};
  mine[sec] = !mine[sec];
  try { localStorage.setItem("bpa.secShut", JSON.stringify(secShut)); } catch (e) { /* 기억하지 못해도 화면은 바뀐다 */ }
  applySecShut();
}
for (const h of document.querySelectorAll("#coBox .coSec")) {
  h.addEventListener("click", () => toggleSec(h.dataset.sec));
  h.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggleSec(h.dataset.sec); } });
}
// ---- 고객사 찾기·그룹(2026-11-27 사용자 요청) ----
const normFind = (s) => String(s || "").replace(/\s+/g, "").toLowerCase();
// 찾은 글자를 노란 바탕으로 칠한다(2026-11-27 사용자 요청). 찾기는 띄어쓰기를 무시하므로 띄어쓰기를 뺀 글자 위치를 원래 글자 위치로 되돌려 칠한다
function markFind(el, text, q) {
  if (!el || !q) return;
  text = String(text || "");
  const at = [], flat = [];
  for (let i = 0; i < text.length; i++) if (!/\s/.test(text[i])) { at.push(i); flat.push(text[i].toLowerCase()); }
  const s = flat.join(""), spans = [];
  for (let k = s.indexOf(q); k >= 0; k = s.indexOf(q, k + q.length)) spans.push([at[k], at[k + q.length - 1] + 1]);
  if (!spans.length) return;
  el.textContent = "";
  let pos = 0;
  for (const [a, b] of spans) {
    if (a > pos) el.append(text.slice(pos, a));
    const m = document.createElement("mark");
    m.textContent = text.slice(a, b);
    el.append(m);
    pos = b;
  }
  if (pos < text.length) el.append(text.slice(pos));
}
let groupShut = (() => { try { return new Set(JSON.parse(localStorage.getItem("bpa.groupShut")) || []); } catch (e) { return new Set(); } })();   // 접은 그룹("" 은 그룹 없음)
function setGroupShut(name, v) {
  if (v) groupShut.add(name); else groupShut.delete(name);
  try { localStorage.setItem("bpa.groupShut", JSON.stringify([...groupShut])); } catch (e) { /* 기억하지 못해도 화면은 바뀐다 */ }
  renderWorkspace();
}
$("coFind").addEventListener("input", () => renderWorkspace());
$("coFind").addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && $("coFind").value) { ev.preventDefault(); $("coFind").value = ""; renderWorkspace(); }
  // Enter: 맞는 고객사가 하나면 묻지 않고 연다(2026-12-02 사용자 점검: 찾아서 여는 방식을 기본으로)
  if (ev.key === "Enter" && !ev.isComposing && $("coFind").value.trim()) {
    ev.preventDefault();
    const q = normFind($("coFind").value), hits = (WS ? WS.companies : []).filter((c) => normFind(c.name + " " + c.business).includes(q));
    if (hits.length !== 1) { setStatus(hits.length ? "맞는 고객사가 " + hits.length + "곳입니다. 더 입력하거나 목록에서 고르십시오." : "찾는 고객사가 없습니다.", "guide"); return; }
    $("coFind").value = "";
    if (hits[0].id === view.company) renderWorkspace(); else switchCompany(hits[0].id);
  }
});
let grpEdit = null;                                   // {company} 그룹 지정 | {group} 그룹 이름 바꾸기
function openGroup(cid, group) {
  grpEdit = cid ? { company: cid } : { group };
  const now = cid ? ((WS.groups || []).find((g) => g.companies.includes(cid)) || {}).name || "" : group;
  $("grpTitle").textContent = cid ? "그룹 지정 · " + (WS.companies.find((c) => c.id === cid) || {}).name : "그룹 이름 바꾸기";
  $("grpName").value = now;
  $("grpHint").textContent = cid ? "있는 그룹을 누르거나 새 이름을 넣습니다. 비워 두면 그룹에서 제외합니다." : "다른 그룹과 같은 이름이면 그 그룹에 합칩니다.";
  const chips = $("grpChips");
  chips.innerHTML = "";
  for (const g of cid ? WS.groups || [] : []) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = g.name; b.classList.toggle("on", g.name === now);
    b.addEventListener("click", () => { $("grpName").value = g.name; for (const x of chips.children) x.classList.toggle("on", x === b); });
    chips.append(b);
  }
  chips.hidden = !chips.children.length;
  $("grpMsg").textContent = "";
  $("grpDlg").showModal();
  $("grpName").select();
}
async function postGroup(body) {
  const r = await api("/api/company-groups", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, true);
  if (!r.ok) return r;
  WS.groups = r.groups;
  renderWorkspace();
  return r;
}
$("grpClose").addEventListener("click", () => $("grpDlg").close());
$("grpName").addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); $("grpOk").click(); } });
$("grpOk").addEventListener("click", async () => {
  const name = $("grpName").value.trim();
  const r = grpEdit.company ? await postGroup({ action: "assign", company: grpEdit.company, group: name })
    : await postGroup({ action: "rename", group: grpEdit.group, name });
  if (!r.ok) { $("grpMsg").textContent = errorText(r); return; }
  if (grpEdit.group && groupShut.has(grpEdit.group)) { groupShut.delete(grpEdit.group); setGroupShut(name, true); }   // 접어 둔 상태는 새 이름으로
  $("grpDlg").close();
});
let memGroup = null, memSel = new Set();             // 고객사 고르기 창: 그룹 이름, 고른 고객사
function openMembers(name) {                       // name 이 null 이면 그룹 만들기(이름 칸을 보인다)
  memGroup = name;
  memSel = new Set(((WS.groups || []).find((g) => g.name === name) || { companies: [] }).companies);
  $("memTitle").textContent = name == null ? "그룹 만들기" : "그룹 고객사 · " + name;
  $("memNameRow").hidden = name != null;
  $("memName").value = "";
  $("memFind").value = ""; $("memMsg").textContent = "";
  drawMembers();
  $("memDlg").showModal();
  (name == null ? $("memName") : $("memFind")).focus();
}
function drawMembers() {
  const ul = $("memList"), q = normFind($("memFind").value), groupOf = new Map();
  for (const g of WS.groups || []) for (const c of g.companies) groupOf.set(c, g.name);
  ul.innerHTML = "";
  for (const c of WS.companies) {
    if (q && !normFind(c.name + " " + c.business).includes(q)) continue;
    const li = document.createElement("li"), lab = document.createElement("label"), box = document.createElement("input"), txt = document.createElement("span");
    box.type = "checkbox"; box.checked = memSel.has(c.id); box.dataset.co = c.id;
    box.addEventListener("change", () => { if (box.checked) memSel.add(c.id); else memSel.delete(c.id); countMembers(); });
    const b = document.createElement("b"), s = document.createElement("small"), other = groupOf.get(c.id);
    b.textContent = c.name;
    s.textContent = [c.business, other && other !== memGroup ? "지금 그룹: " + other : ""].filter(Boolean).join(" · ");
    if (q) { markFind(b, c.name, q); markFind(s, s.textContent, q); }
    txt.append(b, s); lab.append(box, txt); li.append(lab); ul.append(li);
    lab.title = c.name + (c.business ? " · " + c.business : "");
  }
  if (!ul.children.length) emptyRow(ul, "찾는 고객사가 없습니다.");
  countMembers();
}
function countMembers() { $("memCount").textContent = memSel.size + "곳 선택."; }
$("memFind").addEventListener("input", drawMembers);
$("memAll").addEventListener("click", () => { for (const x of $("memList").querySelectorAll("input[type=checkbox]")) memSel.add(x.dataset.co); drawMembers(); });
$("memNone").addEventListener("click", () => { for (const x of $("memList").querySelectorAll("input[type=checkbox]")) memSel.delete(x.dataset.co); drawMembers(); });
$("memClose").addEventListener("click", () => $("memDlg").close());
$("memOk").addEventListener("click", async () => {
  const order = WS.companies.map((c) => c.id).filter((id) => memSel.has(id));
  if (memGroup == null) {                          // 그룹 만들기
    const r = await postGroup({ action: "create", group: $("memName").value.trim(), companies: order });
    if (!r.ok) { $("memMsg").textContent = errorText(r); return; }
    $("memDlg").close();
    return;
  }
  const now = ((WS.groups || []).find((g) => g.name === memGroup) || { companies: [] }).companies;
  const r = await postGroup({ action: "members", group: memGroup, companies: now.filter((id) => memSel.has(id)).concat(order.filter((id) => !now.includes(id))) });
  if (!r.ok) { $("memMsg").textContent = errorText(r); return; }
  $("memDlg").close();
  setStatus("그룹 고객사를 저장했습니다");
});
async function ungroup(name) {
  if (!await ask('"' + name + '" 그룹을 풉니다. 고객사는 그대로 남고 그룹 없음으로 돌아갑니다. 계속하시겠습니까?')) return;
  const r = await postGroup({ action: "ungroup", group: name });
  if (!r.ok) showChecks(r.errors, true);
}
async function deleteCompany(id) {
  const c = WS.companies.find((x) => x.id === id);
  if (!c || !await ask('"' + c.name + '" 고객사를 삭제합니다. 기준정보, 도면, 사업계획서를 포함한 고객사 폴더 전체를 작업 폴더의 trash로 옮깁니다. 계속하시겠습니까?')) return;
  if (S && !(await flushSave())) return;
  const r = await postJson("/api/companies/" + encodeURIComponent(id) + "/delete");
  if (!r.ok) { showChecks(r.errors, true); return; }
  if (id === view.company) view.company = "";       // 보던 고객사를 지웠으면 서버가 고른 고객사를 연다(load)
  forgetImages(true);
  setPlacing(null); clipboard = []; quoteQty = {};
  board = "layout"; HW = null; hwSel = []; hwUndoStack = []; hwRedoStack = [];
  await load(true);
  applyBoard();
  setStatus("고객사를 삭제했습니다(" + r.trash + ")");
}
// 사업계획서 버전: 등록(.hwpx·.hwp), 수정(버전 이름·메모), 삭제(trash 로 옮김), 내려받기
let planEdit = null;
function openPlan(id) {
  planEdit = id;
  const p = id ? S.plans.find((x) => x.id === id) : null;
  $("planTitle").textContent = id ? "사업계획서 수정" : "사업계획서 등록";
  $("planVer").value = p ? p.version : "";
  $("planNote").value = p ? p.note || "" : "";
  $("planFile").value = "";
  $("planFileRow").hidden = !!id;
  // 한글이 없는 PC(서버 등)는 .hwp 를 바꿀 수 없어 .hwpx 만 받는다(docs/no_office.md)
  $("planFile").accept = office().hangul ? ".hwpx,.hwp" : ".hwpx";
  $("planHint").textContent = office().hangul ? ".hwp는 .hwpx로 변환합니다(1~2분). 파일을 이 창에 끌어 놓아도 됩니다."
    : "이 PC에는 한글이 없어 .hwpx만 받습니다. .hwp는 한글에서 .hwpx로 저장해 올리십시오. 파일을 이 창에 끌어 놓아도 됩니다.";
  $("planMsg").textContent = "";
  $("planDlg").showModal();
}
// 파일을 고르면 비어 있는 버전 칸에 이름을 넣어 둔다(고쳐 쓸 수 있다): 파일 이름에 v5.0 같은 표기가 있으면 그것, 없으면 파일 이름
function suggestVersion() {
  const f = $("planFile").files[0];
  if (!f || planEdit || $("planVer").value.trim()) return;
  const stem = f.name.replace(/[.][^.]+$/, ""), m = stem.match(/v\d+(?:[.]\d+)*/i);
  $("planVer").value = (m ? m[0] : stem).slice(0, 60);
}
$("planFile").addEventListener("change", suggestVersion);
$("planAdd").addEventListener("click", () => openPlan(null));
$("planClose").addEventListener("click", () => $("planDlg").close());
$("planOk").addEventListener("click", async () => {
  let r;
  // 버전은 파일을 보내기 전에 확인한다(전에는 큰 파일을 다 올린 뒤에야 버전이 비었다고 알렸다)
  if (!$("planVer").value.trim()) { $("planMsg").textContent = "버전을 입력하십시오."; return; }
  if (planEdit) r = await postJson("/api/plans/" + encodeURIComponent(planEdit), { version: $("planVer").value, note: $("planNote").value });
  else {
    const f = $("planFile").files[0];
    if (!f) { $("planMsg").textContent = "파일을 선택하십시오."; return; }
    if (tooBig(f)) { $("planMsg").textContent = tooBig(f); return; }
    $("planOk").disabled = true;                     // 올리는 동안 다시 누르지 못하게 한다
    $("planMsg").textContent = "업로드하는 중입니다.";
    r = await api("/api/plans", { method: "POST", body: f, headers: { "X-Filename": encodeURIComponent(f.name),
      "X-Version": encodeURIComponent($("planVer").value), "X-Note": encodeURIComponent($("planNote").value) } }, true);
    $("planOk").disabled = false;
    $("planMsg").textContent = "";
  }
  if (!r.ok) { $("planMsg").textContent = errorText(r); return; }
  $("planDlg").close();
  await refreshPlans();
  setStatus(planEdit ? "사업계획서를 수정했습니다" : (r.status === "converting" ? ".hwpx로 변환하는 중입니다" : "사업계획서를 등록했습니다"));
});
async function deletePlan(id) {
  const p = S.plans.find((x) => x.id === id);
  if (!p || !await ask('"' + p.version + '" 사업계획서를 삭제합니다. 파일은 고객사 폴더의 trash로 옮깁니다. 계속하시겠습니까?')) return;
  const r = await postJson("/api/plans/" + encodeURIComponent(id) + "/delete");
  if (!r.ok) { showChecks(r.errors, true); return; }
  await refreshPlans();
  setStatus("사업계획서를 삭제했습니다");
}
// 도면: 추가(이름·그림), 이름 바꾸기, 순서(문서의 그림 순서), 그림 바꾸기, 삭제(trash 로 옮김)
let drEdit = null;
function openDrawing(id) {
  drEdit = id;
  const d = id ? S.drawings.find((x) => x.id === id) : null;
  $("drTitle").textContent = id ? "도면 이름" : "도면 추가";
  $("drName").value = d ? d.name : "도면" + (S.drawings.length + 1);   // 기본 이름 "도면N"(2026-12-02 사용자 요청. 11-27 에는 "n층" 대신 "도면 (n)")
  $("drFile").value = "";
  $("drFileRow").hidden = $("drDropHint").hidden = !!id;
  $("drMsg").textContent = "";
  $("drDlg").showModal();
}
$("drAdd").addEventListener("click", () => openDrawing(null));
$("drClose").addEventListener("click", () => $("drDlg").close());
$("drOk").addEventListener("click", async () => {
  if (!(await flushSave())) { $("drMsg").textContent = saveFailText(); return; }
  let r;
  if (drEdit) r = await postJson("/api/drawings/" + encodeURIComponent(drEdit) + "/rename", { name: $("drName").value });
  else {
    const f = $("drFile").files[0];
    if (!f) { $("drMsg").textContent = "도면 그림을 선택하십시오."; return; }
    if (tooBig(f)) { $("drMsg").textContent = tooBig(f); return; }
    r = await api("/api/drawings", { method: "POST", body: f, headers: { "X-Filename": encodeURIComponent(f.name), "X-Name": encodeURIComponent($("drName").value) } }, true);
  }
  if (!r.ok) { $("drMsg").textContent = errorText(r); return; }
  $("drDlg").close();
  if (!drEdit) { view.drawing = r.id || ""; forgetImages(false); }   // 추가한 도면을 연다
  await load(!drEdit);
  setStatus(drEdit ? "도면 이름을 바꿨습니다" : "도면을 추가했습니다");
  if (!drEdit) autoReadRooms();                    // 장소를 읽어 둔다(2026-12-02 사용자 결정, 15_locations.js)
});
async function moveDrawing(id, delta) {
  const r = await postJson("/api/drawings/" + encodeURIComponent(id) + "/move", { delta });
  if (!r.ok) { showChecks(r.errors, true); return; }
  await load(false);
}
async function deleteDrawing(id) {
  const d = S.drawings.find((x) => x.id === id);
  if (!d || !await ask('"' + d.name + '" 도면을 삭제합니다. 배치와 그림은 고객사 폴더의 trash로 옮깁니다. 계속하시겠습니까?')) return;
  if (!(await flushSave())) return;
  const r = await postJson("/api/drawings/" + encodeURIComponent(id) + "/delete");
  if (!r.ok) { showChecks(r.errors, true); return; }
  if (id === view.drawing) view.drawing = "";       // 보던 도면을 지웠으면 서버가 고른 도면을 연다
  forgetImages(false);
  await load(true);
  setStatus("도면을 삭제했습니다");
}
load(true);

