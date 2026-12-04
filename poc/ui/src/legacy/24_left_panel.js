// ---- 파일 끌어 놓기: 파일 고르기 칸이 있는 곳에 파일을 끌어 놓으면 그 칸에서 고른 것과 같이 처리한다 ----
// 놓을 수 없는 곳에 놓으면 브라우저가 그 파일을 열어 이 화면을 떠나므로 막는다(설비 표시를 도면에 놓는 끌기는 파일이 아니라 그대로 둔다).
const hasFiles = (ev) => !!ev.dataTransfer && [...ev.dataTransfer.types].includes("Files");
window.addEventListener("dragover", (ev) => { if (hasFiles(ev)) { ev.preventDefault(); ev.dataTransfer.dropEffect = "none"; } });
window.addEventListener("drop", (ev) => { if (hasFiles(ev)) ev.preventDefault(); });
function fileOk(f, accept) {                       // accept: 파일 고르기 칸의 accept 값(".png,.jpg")
  const i = f.name.lastIndexOf(".");
  return i > 0 && accept.split(",").includes(f.name.slice(i).toLowerCase());
}
// 창 옮기기(2026-11-23 사용자 요청): 모든 창(dialog)의 머리글(첫 h2)을 끌면 창이 따라 움직인다. 머리글이 화면 밖으로
// 나가지 않게 막고, 창을 닫으면 다음에 열 때 다시 가운데에 뜨도록 자리를 지운다.
function dialogDrag(dlg) {
  const head = dlg.querySelector(":scope > h2");
  if (!head) return;
  head.classList.add("dlgHead");
  head.title = "끌어서 옮깁니다. 두 번 누르면 원래 크기";
  let d = null;
  head.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    const r = dlg.getBoundingClientRect();
    d = { x: ev.clientX - r.left, y: ev.clientY - r.top, w: r.width };
    head.setPointerCapture(ev.pointerId);
    ev.preventDefault();                           // 끄는 동안 글자가 선택되지 않게 한다
  });
  head.addEventListener("pointermove", (ev) => {
    if (!d) return;
    const keep = 80;                               // 머리글이 화면 안에 남는 최소 너비(px)
    const x = Math.min(innerWidth - keep, Math.max(keep - d.w, ev.clientX - d.x));
    const y = Math.min(innerHeight - head.offsetHeight, Math.max(0, ev.clientY - d.y));
    Object.assign(dlg.style, { margin: "0", left: x + "px", top: y + "px", right: "auto", bottom: "auto" });
  });
  const end = () => { d = null; };
  head.addEventListener("pointerup", end);
  head.addEventListener("pointercancel", end);
  // 크기 조정(2026-12-02 사용자 요청: 오른쪽 아래만이 아니라 보통 창처럼 네 변과 네 모서리 어디서나). 가장자리(안쪽 DLG_EDGE, 바깥 DLG_OUT 화소)에
  // 마우스를 대면 커서가 그 방향의 화살표로 바뀌고(data-edge), 끌면 그 변이 마우스를 따라간다(맞은편 변은 그대로). 모서리는 DLG_CORNER 화소까지 넓게 잡는다.
  // 놓을 때 크기가 바뀌었으면 이 브라우저에 창마다 기억한다(다음에 열 때 그 크기, 화면보다 크면 화면에 맞춘다).
  // 머리글을 두 번 누르면 기억을 지우고 원래 크기·자리로 돌린다
  let rs = null, rsClick = false;
  const edgeAt = (ev) => {
    const r = dlg.getBoundingClientRect(), x = ev.clientX, y = ev.clientY;
    if (x < r.left - DLG_OUT || x > r.right + DLG_OUT || y < r.top - DLG_OUT || y > r.bottom + DLG_OUT) return "";
    let n = y - r.top < DLG_EDGE, s = !n && r.bottom - y < DLG_EDGE, w = x - r.left < DLG_EDGE, e = !w && r.right - x < DLG_EDGE;
    if ((n || s) && !(w || e)) { w = x - r.left < DLG_CORNER; e = !w && r.right - x < DLG_CORNER; }
    else if ((w || e) && !(n || s)) { n = y - r.top < DLG_CORNER; s = !n && r.bottom - y < DLG_CORNER; }
    return (n ? "n" : s ? "s" : "") + (w ? "w" : e ? "e" : "");
  };
  dlg.addEventListener("pointermove", (ev) => {
    if (rs) {
      const a = rs.r, dx = ev.clientX - rs.x, dy = ev.clientY - rs.y;
      const minW = parseFloat(getComputedStyle(dlg).minWidth) || 280, minH = parseFloat(getComputedStyle(dlg).minHeight) || 120;
      let left = a.left, top = a.top, width = a.width, height = a.height;
      if (rs.dir.includes("e")) width = Math.min(innerWidth - a.left, Math.max(minW, a.width + dx));
      if (rs.dir.includes("w")) { width = Math.min(a.right, Math.max(minW, a.width - dx)); left = a.right - width; }
      if (rs.dir.includes("s")) height = Math.min(innerHeight - a.top, Math.max(minH, a.height + dy));
      if (rs.dir.includes("n")) { height = Math.min(a.bottom, Math.max(minH, a.height - dy)); top = a.bottom - height; }
      Object.assign(dlg.style, { left: left + "px", top: top + "px", width: width + "px", height: height + "px" });
      return;
    }
    if (d || ev.buttons) return;                   // 옮기는 중이거나 다른 것을 끄는 중에는 커서를 바꾸지 않는다
    const dir = edgeAt(ev);
    if (dir) dlg.dataset.edge = dir; else delete dlg.dataset.edge;
  });
  dlg.addEventListener("pointerleave", () => { if (!rs) delete dlg.dataset.edge; });
  dlg.addEventListener("pointerdown", (ev) => {     // 캡처 단계: 가장자리를 누르면 안쪽 요소(머리글 옮기기, 칸, 단추)보다 먼저 크기 조정으로 잡는다
    const dir = ev.button === 0 ? edgeAt(ev) : "";
    if (!dir) return;
    ev.preventDefault(); ev.stopPropagation();
    const r = dlg.getBoundingClientRect();
    rs = { dir, x: ev.clientX, y: ev.clientY, r };
    dlg.dataset.edge = dir;
    Object.assign(dlg.style, { margin: "0", left: r.left + "px", top: r.top + "px", right: "auto", bottom: "auto", width: r.width + "px", height: r.height + "px" });
    dlg.setPointerCapture(ev.pointerId);
  }, true);
  const resized = () => {
    if (!rs) return;
    const r = dlg.getBoundingClientRect();
    if (Math.abs(r.width - rs.r.width) > 2 || Math.abs(r.height - rs.r.height) > 2) dlgSizeSave(dlg.id, { w: Math.round(r.width), h: Math.round(r.height) });
    rs = null;
    delete dlg.dataset.edge;
    rsClick = true; setTimeout(() => { rsClick = false; });   // 뒤따르는 click 은 안쪽 단추 누르기가 아니다
  };
  dlg.addEventListener("pointerup", resized);
  dlg.addEventListener("pointercancel", resized);
  dlg.addEventListener("click", (ev) => { if (rsClick) { rsClick = false; ev.stopPropagation(); ev.preventDefault(); } }, true);
  head.addEventListener("dblclick", (ev) => {
    if (ev.target.closest("button, input, select, a, label")) return;
    dlgSizeSave(dlg.id, null);
    for (const k of DLG_STYLE) dlg.style[k] = "";
  });
  // close 이벤트는 늦게 와서, 닫고 곧바로 다시 열면 옮긴 자리에 뜬다(Chrome). open 속성이 빠지는 즉시 자리·크기를 지우고, 열 때 기억한 크기를 넣는다
  new MutationObserver(() => {
    if (!dlg.open) { d = null; rs = null; delete dlg.dataset.edge; for (const k of DLG_STYLE) dlg.style[k] = ""; return; }
    const s = dlgSizes()[dlg.id];
    // data-auto-height 인 창은 높이를 내용에 맞추므로 기억한 너비만 쓴다(설비 표 창, 2026-12-02 사용자 요청: 기본 높이는 도면·설비 중 긴 쪽)
    // data-min-width: 기억한 너비가 그보다 좁으면 넓힌다(반영 창을 세 칸으로 넓힌 2026-12-04 전에 줄여 둔 너비)
    if (s) Object.assign(dlg.style, { width: Math.min(Math.max(s.w, +dlg.dataset.minWidth || 0), innerWidth - 24) + "px", height: "autoHeight" in dlg.dataset ? "" : Math.min(s.h, innerHeight - 24) + "px" });
  }).observe(dlg, { attributes: true, attributeFilter: ["open"] });
}
const DLG_STYLE = ["margin", "left", "top", "right", "bottom", "width", "height"];
const DLG_EDGE = 4, DLG_OUT = 6, DLG_CORNER = 16;     // 크기 조정으로 잡는 가장자리: 창 안쪽·바깥 폭, 모서리로 보는 길이(px)
const DLG_SIZE_KEY = "bpa.dlgSize";                // {창 id: {w, h}} 이 브라우저에만 남는다(사용자마다 따로)
function dlgSizes() { try { return JSON.parse(localStorage.getItem(DLG_SIZE_KEY)) || {}; } catch (e) { return {}; } }
function dlgSizeSave(id, v) {
  if (!id) return;
  try { const m = dlgSizes(); if (v) m[id] = v; else delete m[id]; localStorage.setItem(DLG_SIZE_KEY, JSON.stringify(m)); } catch (e) { /* 기억하지 못해도 이번 크기는 그대로 쓴다 */ }
}
document.querySelectorAll("dialog").forEach(dialogDrag);
// zone 에 파일을 놓으면 첫 파일을 onFile(f) 로 넘긴다. 형식이 다르면 onBad(문장). when() 이 거짓이면 놓을 수 없는 곳으로 둔다.
function fileDrop(zone, accept, onFile, onBad, when = () => true) {
  let depth = 0;                                   // 안쪽 요소를 지날 때 생기는 dragenter·dragleave 쌍을 센다
  const off = () => { depth = 0; zone.classList.remove("dropping"); };
  zone.addEventListener("dragenter", (ev) => { if (hasFiles(ev) && when()) { depth++; zone.classList.add("dropping"); } });
  zone.addEventListener("dragleave", () => { if (--depth <= 0) off(); });
  zone.addEventListener("dragover", (ev) => {
    if (!hasFiles(ev) || !when()) return;
    ev.preventDefault(); ev.stopPropagation(); ev.dataTransfer.dropEffect = "copy";
  });
  zone.addEventListener("drop", (ev) => {
    if (!hasFiles(ev) || !when()) return;
    ev.preventDefault(); ev.stopPropagation(); off();
    const f = ev.dataTransfer.files[0];
    if (!f) return;
    if (!fileOk(f, accept)) { onBad(accept.split(",").join(", ") + " 파일만 업로드할 수 있습니다."); return; }
    onFile(f);
  });
}
function pickFile(input, f, run) {                 // 파일 고르기 칸에 f 를 넣는다. run: 고른 즉시 올리는 칸이면 change 를 알린다
  const dt = new DataTransfer();
  dt.items.add(f);
  input.files = dt.files;
  if (run) input.dispatchEvent(new Event("change"));
}
const badStatus = (m) => setStatus(m, true);
fileDrop($("planDlg"), $("planFile").accept, (f) => { pickFile($("planFile"), f); suggestVersion(); $("planMsg").textContent = ""; },
  (m) => { $("planMsg").textContent = m; }, () => !planEdit);
fileDrop($("drDlg"), $("drFile").accept, (f) => { pickFile($("drFile"), f); $("drMsg").textContent = ""; },
  (m) => { $("drMsg").textContent = m; }, () => !drEdit);
fileDrop($("eqDlg"), $("eqFile").accept, (f) => pickFile($("eqFile"), f, true), (m) => { $("eqMsg").textContent = m; });
fileDrop($("quoteDlg"), $("qtFile").accept, (f) => pickFile($("qtFile"), f, true), (m) => { $("qtMsg").textContent = m; });
// 왼쪽 패널: 사업계획서 목록에 문서를, 도면 목록에 그림을 놓으면 등록·추가 창을 그 파일을 고른 채로 연다.
for (const z of [document.querySelector('#wsBox h2[data-fold="planList"]'), $("planList")])
  fileDrop(z, $("planFile").accept, (f) => { openPlan(null); pickFile($("planFile"), f); suggestVersion(); }, badStatus, () => !!S);
for (const z of [document.querySelector('#wsBox h2[data-fold="drList"]'), $("drList")])
  fileDrop(z, $("drFile").accept, (f) => { openDrawing(null); pickFile($("drFile"), f); }, badStatus, () => !!S);

// 접고 펴기: 고객사·사업계획서·도면·HW 구성도 머리글을 누르면 목록을 접는다(항목이 하나여도 접는다, 2026-11-24 사용자 요청). 접은 상태는 이 브라우저에만 기억한다.
// 머리글의 등록·추가 단추를 누르면 접힌 목록을 편다(새로 만든 것이 보이도록).
const FOLD_KEY = "bpa.fold";
function foldSaved() { try { return JSON.parse(localStorage.getItem(FOLD_KEY)) || {}; } catch (e) { return {}; } }
function setFold(h, folded) {
  h.classList.toggle("folded", folded);
  $(h.dataset.fold).hidden = folded;
  h.querySelector(".fold").setAttribute("aria-expanded", String(!folded));
  const all = foldSaved();
  all[h.dataset.fold] = folded;
  try { localStorage.setItem(FOLD_KEY, JSON.stringify(all)); } catch (e) { /* 기억하지 못해도 화면은 그대로 쓴다 */ }
}
function foldCounts() {
  const n = { coList: WS ? WS.companies.length : 0, planList: S ? S.plans.length : 0, drList: S ? S.drawings.length : 0, hwList: S ? 1 : 0 };
  for (const h of document.querySelectorAll("#wsBox h2[data-fold]")) h.querySelector(".cnt").textContent = "(" + n[h.dataset.fold] + ")";
}
for (const h of document.querySelectorAll("#wsBox h2[data-fold]")) {
  setFold(h, !!foldSaved()[h.dataset.fold]);
  h.addEventListener("click", (ev) => {
    if (document.body.classList.contains("leftFold") || ev.target.closest("#leftFold")) return;   // 왼쪽 칸 접기·펴기는 아래 setPaneFold
    if (ev.target.closest("button, label")) { if (h.classList.contains("folded")) setFold(h, false); return; }
    setFold(h, !h.classList.contains("folded"));
  });
  h.querySelector(".fold").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); setFold(h, !h.classList.contains("folded")); }
  });
}
// 왼쪽 칸 전체 접기(2026-11-26 사용자 요청): 고객사·사업계획서·도면·HW 구성도 칸을 좁은 띠로 접어 작업판을 넓힌다. 띠 어디를 눌러도 편다.
// 오른쪽 칸(설비 표·선택 항목)도 같은 띠로 접는다. 칸을 편 채로 두면 작업판이 최소 너비(--w-stage-min)보다 좁아지는 화면이면 왼쪽부터 저절로
// 접고, 그래도 좁으면 오른쪽도 접는다. 넓어지면 저절로 접은 칸은 다시 편다(2026-12-02 사용자 점검: 좁은 화면에서 도면 영역이 아주 작았다).
// 기억(이 브라우저): "1" 사용자가 접음(너비와 관계없이 접어 둔다), "0" 좁은 화면에서 사용자가 폄(넓어질 때까지 저절로 접지 않는다),
// "" 화면 너비에 따른다. 작업판 크기는 stageWrap 의 ResizeObserver 가 다시 맞춘다
const PANES = {
  left: { key: "bpa.leftFold", cls: "leftFold", btn: "leftFold", box: "wsBox", name: "왼쪽 칸", shut: "»", open: "«" },
  side: { key: "bpa.sideFold", cls: "sideFold", btn: "sideFold", box: "listBox", name: "오른쪽 칸", shut: "«", open: "»" },
};
const paneState = {};
for (const p in PANES) { try { paneState[p] = localStorage.getItem(PANES[p].key) || ""; } catch (e) { paneState[p] = ""; } }
function paneStore(p, v) {
  paneState[p] = v;
  try { localStorage.setItem(PANES[p].key, v); } catch (e) { /* 기억하지 못해도 화면은 바뀐다 */ }
}
function paneFolded(p) { return document.body.classList.contains(PANES[p].cls); }
function paneFit() {
  const m = document.querySelector("body > main"), ms = getComputedStyle(m), rs = getComputedStyle(document.documentElement);
  const v = (k) => parseFloat(rs.getPropertyValue(k)) || 0;       // 편 칸의 너비(화면 너비에 따른 :root 값)
  const room = m.clientWidth - (parseFloat(ms.paddingLeft) || 0) - (parseFloat(ms.paddingRight) || 0) - 2 * (parseFloat(ms.columnGap) || 0) - v("--w-stage-min");
  const need = { left: room < v("--w-left") + v("--w-side") }, fold = {};
  fold.left = paneState.left === "1" || (paneState.left === "" && need.left);
  need.side = room < (fold.left ? v("--w-rail") : v("--w-left")) + v("--w-side");
  fold.side = paneState.side === "1" || (paneState.side === "" && need.side);
  for (const p in PANES) {
    const c = PANES[p], b = $(c.btn);
    if (paneState[p] === "0" && !need[p]) paneStore(p, "");
    document.body.classList.toggle(c.cls, fold[p]);
    b.textContent = fold[p] ? c.shut : c.open;
    b.title = c.name + (fold[p] ? "을 폅니다" : "을 접습니다");
    b.setAttribute("aria-expanded", String(!fold[p]));
  }
}
function setPaneFold(p, on) { paneStore(p, on ? "1" : "0"); paneFit(); }   // 사용자가 접거나 폈다
for (const p in PANES) {
  $(PANES[p].btn).addEventListener("click", (ev) => { ev.stopPropagation(); setPaneFold(p, !paneFolded(p)); });
  $(PANES[p].box).addEventListener("click", () => { if (paneFolded(p)) setPaneFold(p, false); });
}
let paneRaf = 0;
window.addEventListener("resize", () => { cancelAnimationFrame(paneRaf); paneRaf = requestAnimationFrame(paneFit); });
paneFit();
let planPoll = null;
let coShut = (() => { try { return localStorage.getItem("bpa.coShut") === "1"; } catch (e) { return false; } })();   // 지금 고객사의 아래 단계를 접었나
function setCoShut(v) {
  coShut = v;
  try { localStorage.setItem("bpa.coShut", v ? "1" : ""); } catch (e) { /* 기억하지 못해도 화면은 바뀐다 */ }
  renderWorkspace();
}
// 줄 오른쪽 "⋯"을 눌러야 그 줄의 단추가 보인다(2026-11-26 사용자 요청: 왼쪽 칸이 난잡하다). 한 목록에서 하나만 연다
function addMore(li, ul) {
  li.classList.add("hasMore");
  const more = document.createElement("button");
  more.className = "more"; more.textContent = "⋯"; more.title = "작업 단추를 보입니다";
  more.setAttribute("aria-expanded", "false");
  more.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const open = !li.classList.contains("open");
    closeMore();
    if (!open) return;
    li.classList.add("open"); more.setAttribute("aria-expanded", "true");
    // 단추 바로 아래, 오른쪽 끝을 맞춘다. 화면 아래로 넘치면 단추 위로 띄운다
    const acts = li.querySelector(".acts"), r = more.getBoundingClientRect(), h = acts.offsetHeight, w = acts.offsetWidth;
    acts.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.right - w)) + "px";
    acts.style.top = (r.bottom + 4 + h > innerHeight - 8 ? Math.max(8, r.top - 4 - h) : r.bottom + 4) + "px";
  });
  li.prepend(more);
  const acts = li.querySelector(".acts");
  if (acts) acts.addEventListener("click", () => setTimeout(closeMore));   // 고르면 닫는다(처리기가 먼저 돈다)
}
function closeMore() {
  for (const x of document.querySelectorAll("#wsBox li.open")) {
    x.classList.remove("open");
    const a = x.querySelector(".acts");
    if (a) a.style.left = a.style.top = "";
    const m = x.querySelector(".more");
    if (m) m.setAttribute("aria-expanded", "false");
  }
}
document.addEventListener("pointerdown", (ev) => { if (!ev.target.closest("#wsBox li.open > .acts, #wsBox li.hasMore > .more")) closeMore(); }, true);
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") closeMore(); });
$("wsBox").addEventListener("scroll", closeMore, true);   // 떠 있는 메뉴가 줄에서 떨어지지 않게 스크롤하면 닫는다
// 고객사를 그룹별로 나눈다(왼쪽 고객사 목록, 다른 고객사에서 복사 창의 원본 고르기가 같이 쓴다, 2026-12-03). [{name, list}]: 그룹마다 하나,
// 그룹이 하나라도 있으면 끝에 그룹에 들지 않은 고객사(name "", 화면의 "그룹 없음"). 그룹이 없으면 name null 하나(머리 줄 없이 보인다)
function companySections(companies) {
  const coGroups = (WS && WS.groups) || [], byId = new Map(companies.map((c) => [c.id, c]));
  const grouped = new Set(coGroups.flatMap((g) => g.companies));
  const secs = coGroups.map((g) => ({ name: g.name, list: g.companies.map((id) => byId.get(id)).filter(Boolean) }));
  const rest = companies.filter((c) => !grouped.has(c.id));
  if (rest.length || !coGroups.length) secs.push({ name: coGroups.length ? "" : null, list: rest });
  return secs;
}
function renderWorkspace() {
  const co = $("coList"), pl = $("planList"), dr = $("drList"), kids = $("coBox");
  // 트리(2026-11-26 사용자 요청: 고객사마다 그 아래에 사업계획서·도면·HW 구성도가 보이게). 고른 고객사 바로 아래에 펼치고,
  // 다른 고객사는 접힌 줄(▸)로 둔다. 다른 고객사를 누르면 그 고객사로 바꾸고 그 아래에 펼친다. 아래 단계 칸(coBox)은 지우지 않고 옮긴다
  kids.remove();
  co.innerHTML = ""; pl.innerHTML = ""; dr.innerHTML = "";
  const companyRow = (c, grouped) => {
    const on = c.id === view.company;
    // 지금 고객사 줄을 누르면 그 아래를 접고 편다(2026-11-26 사용자 요청: 연 고객사를 접으려면 다른 고객사를 열어야 했다).
    // 다른 고객사는 물은 뒤 연다(2026-12-02 사용자 점검: 목록이 펼쳐지며 줄이 밀려 다른 고객사가 바로 열렸다). 찾기 칸의 Enter 는 묻지 않는다
    const li = rowItem(co, on, c.name, c.business, async () => {
      if (on) setCoShut(!coShut);
      else if (await ask('"' + c.name + '" 고객사를 엽니다. 계속하시겠습니까?')) switchCompany(c.id);
    });
    li.dataset.co = c.id;
    if (q) { markFind(li.querySelector("b"), c.name, q); markFind(li.querySelector("small"), c.business, q); }
    li.classList.toggle("inGroup", grouped);
    li.title = c.name + (c.business ? " · " + c.business : "");   // 이름·사업명은 한 줄로 줄여 보이고 마우스를 올리면 전체(2026-11-27)
    li.classList.toggle("shut", on && coShut);
    li.setAttribute("aria-expanded", String(on && !coShut));
    rowActs(li, [["그룹 지정", "이 고객사를 묶을 그룹을 정합니다", () => openGroup(c.id, null)],
      ...(on ? [["정보 수정", "고객사명·사업명을 수정합니다", () => openCompany(c.id)],
        ["다른 고객사에서 복사", "다른 고객사의 설비·도면을 가져옵니다", openCopy], ["삭제", "고객사를 삭제합니다", () => deleteCompany(c.id)]] : [])]);
    addMore(li, co);                                  // 고객사 단추도 "⋯" 메뉴에 둔다(다른 줄과 같게)
    if (on) {
      const sub = document.createElement("li");
      sub.className = "coKids" + (grouped ? " inGroup" : "");
      sub.hidden = coShut;
      sub.append(kids);
      co.append(sub);
    }
  };
  // 그룹(2026-11-27 사용자 요청): 그룹마다 머리 줄(누르면 접고 편다, ⋯: 이름 바꾸기·그룹 풀기)과 그 고객사. 그룹이 하나라도 있으면
  // 그룹에 들지 않은 고객사는 끝의 "그룹 없음" 아래에 둔다. 찾기 칸에 글자가 있으면 맞는 고객사만, 그룹은 펼쳐 보인다
  const q = normFind($("coFind").value), match = (c) => !q || normFind(c.name + " " + c.business).includes(q);
  const secs = companySections(WS ? WS.companies : []);
  let shown = 0;
  for (const sec of secs) {
    const list = sec.list.filter(match);
    if (q && !list.length) continue;
    shown += list.length;
    if (sec.name === null) { for (const c of list) companyRow(c, false); continue; }
    const shut = !q && groupShut.has(sec.name);
    const h = document.createElement("li");
    h.className = "coGroup" + (shut ? " shut" : "") + (sec.name ? "" : " none");
    h.dataset.group = sec.name;
    const b = document.createElement("b"), n = document.createElement("span");
    b.textContent = sec.name || "그룹 없음"; n.className = "cnt"; n.textContent = q ? list.length + "/" + sec.list.length : sec.list.length;
    b.append(n);
    h.append(b);
    h.title = shut ? "누르면 펼칩니다" : "누르면 접습니다";
    h.setAttribute("aria-expanded", String(!shut));
    h.addEventListener("click", (ev) => { if (!ev.target.closest(".acts, .more")) setGroupShut(sec.name, !shut); });
    if (sec.name) {
      rowActs(h, [["고객사 선택", "이 그룹에 넣을 고객사를 선택합니다", () => openMembers(sec.name)],
        ["이름 바꾸기", "그룹 이름을 바꿉니다", () => openGroup(null, sec.name)],
        ["그룹 풀기", "그룹을 풀고 고객사는 그대로 둡니다", () => ungroup(sec.name)]]);
      addMore(h, co);
    }
    co.append(h);
    if (!shut) for (const c of list) companyRow(c, true);
    if (!shut && sec.name && !sec.list.length && !q) {    // 고객사가 없는 그룹(먼저 만든 그룹, 2026-11-30)
      const e = document.createElement("li");
      e.className = "empty inGroup"; e.textContent = "고객사가 없습니다. ⋯ → 고객사 선택으로 추가합니다.";
      co.append(e);
    }
  }
  if (!kids.isConnected) { kids.hidden = true; $("wsBox").append(kids); } else kids.hidden = false;   // 고른 고객사가 없으면 숨긴다
  applySecShut();
  if (!WS || !WS.companies.length) emptyRow(co, "등록한 고객사가 없습니다.");
  else if (q && !shown) emptyRow(co, "찾는 고객사가 없습니다.");
  foldCounts();
  $("planAdd").disabled = $("drAdd").disabled = !S;
  if (!S) return;
  const plans = S.plans.slice().reverse();          // 최근에 등록한 버전을 맨 위에 둔다(2026-11-26)
  for (const p of plans) {
    const sub = [p.source && p.source !== p.version ? p.source : "", (p.uploaded || "").slice(0, 16), p.note].filter(Boolean).join(" · ");
    const li = rowItem(pl, false, p.version + (p === plans[0] && plans.length > 1 ? " (최근)" : ""), sub, null);
    li.dataset.plan = p.id;
    li.style.cursor = "default";
    if (p.status !== "ready") {
      const st = document.createElement("small");
      st.className = p.status === "error" ? "bad" : "";
      st.textContent = p.status === "error" ? p.error : ".hwpx로 변환하는 중…";
      li.append(st);
    }
    rowActs(li, [...(p.status === "ready" ? [["설비 찾기", "설비 관련 부분을 찾습니다", () => openReview(p.id)]] : []),
      ["다운로드", "이 버전의 파일을 다운로드합니다", null, viewUrl("/plans/" + encodeURIComponent(p.id))],
      ["수정", "버전 이름과 메모를 수정합니다", () => openPlan(p.id)], ["삭제", "이 버전을 삭제합니다", () => deletePlan(p.id)]]);
    li.title = [p.version, sub].filter(Boolean).join(" · ");   // 긴 이름·설명은 줄여 보이고 마우스를 올리면 전체
    addMore(li, pl);
  }
  if (!S.plans.length) emptyRow(pl, "등록한 사업계획서가 없습니다.");
  for (const d of S.drawings) {
    const on = d.id === S.drawing_id;
    const count = on ? S.layout.items.length : d.items;
    const li = rowItem(dr, on, d.name, "설비 " + count + "개" + (d.has_image ? "" : " · 그림 없음"), () => switchDrawing(d.id));
    li.dataset.dr = d.id;
    if (on) {                                         // 고른 도면의 단추도 "⋯" 안에 둔다(2026-11-26 사용자 요청)
      // 순서 단추는 옮길 수 있을 때만 보인다(2026-12-01 사용자 지시: 쓸데없는 단추를 없앤다. 도면이 하나면 둘 다 없다)
      const k = S.drawings.indexOf(d), order = [];
      if (k > 0) order.push(["▲ 앞으로", "앞으로(문서 그림 순서)", () => moveDrawing(d.id, -1)]);
      if (k < S.drawings.length - 1) order.push(["▼ 뒤로", "뒤로(문서 그림 순서)", () => moveDrawing(d.id, 1)]);
      rowActs(li, [...order,
        ["이름 수정", "도면 이름을 바꿉니다", () => openDrawing(d.id)], ["그림 교체", "도면 그림을 바꿉니다", () => $("file").click()],
        ["삭제", "도면을 삭제합니다", () => deleteDrawing(d.id)]]);
      addMore(li, dr);
    }
  }
  // 결과물(2026-11-30 사용자 요청, 이전 이름 '작성 그림'): 도면마다 설치 위치도·데이터 집계 포인트, 끝에 HW 구성도. 누르면 그 도면으로 바꾸고 그 작업판을 연다.
  // 도면이 둘 이상이면 줄 아래에 도면 이름을 적는다. 도면(입력 자료)을 누르면 그 도면의 설치 위치도가 열린다
  const fig = $("figList");
  fig.innerHTML = "";
  // 설치 위치도와 데이터 집계 포인트는 도면마다 한 작업판(2026-11-30 사용자 결정): 도면마다 한 줄, 누르면 ① 설치 위치 단계로 연다
  for (const d of S.drawings) {
    const on = d.id === S.drawing_id && (board === "layout" || board === "collect");
    const li = rowItem(fig, on, "설치 위치도·집계 포인트", S.drawings.length > 1 ? d.name : "", async () => {
      if (d.id !== S.drawing_id) await switchDrawing(d.id);
      if (d.id !== S.drawing_id) return;              // 바꾸지 못했다(저장 실패 등)
      if (board !== "layout") setBoard("layout");
    });
    li.dataset.view = "layout"; li.dataset.dr = d.id;
    li.title = (S.drawings.length > 1 ? d.name + "의 " : "") + "설치 위치도와 데이터 집계 포인트를 엽니다(① 설치 위치 → ② 집계 포인트)";
  }
  if (!S.drawings.length) emptyRow(fig, "도면을 추가하면 설치 위치도·집계 포인트가 생깁니다.");
  if (!S.drawings.length) emptyRow(dr, "도면이 없습니다. '추가'로 업로드하십시오.");
  foldCounts();
  const hw = $("hwList");
  hw.innerHTML = "";
  const groups = S.collection.groups;
  const hli = rowItem(hw, board === "hw", "HW 구성도", groups.length ? "수집 그룹 " + groups.length + "개" : "구성 없음",
    () => setBoard("hw"));
  hli.dataset.hw = "1";
  // 2.8 표준연계는 왼쪽 목록에 따로 두지 않고 HW 구성도 도구 줄의 '표준연계' 단추로 연다(2026-12-01 사용자 요청)
  // "⋯" 메뉴는 두지 않는다(2026-11-27 사용자 요청: 메뉴에 '수정'뿐이고, 줄을 눌러 연 작업판의 도구 줄에 같은 '수정'이 있다)
  for (const li of dr.children) if (board === "hw") li.classList.remove("on");
  clearTimeout(planPoll);
  if (S.plans.some((p) => p.status === "converting")) planPoll = setTimeout(refreshPlans, 3000);   // 한글 변환이 끝났는지 다시 묻는다
}
async function refreshPlans() {
  const data = await api("/api/state", undefined, true);
  if (data.ok !== false && S) { S.plans = data.plans; renderWorkspace(); }
}
function forgetImages(all) {                       // 고객사·도면을 바꾸면 받아 둔 그림을 버리고 다시 받는다
  for (const k of Object.keys(imgUrl)) if (all || k === "drawing") { URL.revokeObjectURL(imgUrl[k]); delete imgUrl[k]; }
  bg.removeAttribute("href");
}
let switching = false;           // 고객사를 바꾸는 중(연속 클릭으로 겹쳐 실행하지 않는다)
async function switchCompany(id) {
  if (switching || id === view.company) return;
  switching = true;
  try {
    if (S && unsaved && !(await flushSave())) return;   // 바뀐 배치가 있을 때만 저장한다(2026-12-02 사용자 점검: 고객사를 열기만 해도 저장했다)
    const r = await postJson("/api/select", { company: id });
    if (!r.ok) { showChecks(r.errors, true); return; }
    view.company = id; view.drawing = "";            // 이 창이 보는 고객사(02_api.js view). 도면은 서버가 고른다
    forgetImages(true);
    coShut = false;                                  // 바꾼 고객사는 펼친 채로 연다(왼쪽 트리)
    try { localStorage.setItem("bpa.coShut", ""); } catch (e) { /* 기억하지 못해도 화면은 바뀐다 */ }
    setPlacing(null); clipboard = []; quoteQty = {};
    board = "layout"; HW = null; hwSel = []; hwUndoStack = []; hwRedoStack = [];
    await load(true);
    applyBoard();
  } finally {
    switching = false;
  }
}
async function switchDrawing(id) {
  if (board === "hw") setBoard("layout");
  if (id === S.drawing_id) return;
  if (!(await flushSave())) return;
  const r = await postJson("/api/select", { company: view.company, drawing: id });
  if (!r.ok) { showChecks(r.errors, true); return; }
  view.drawing = id;
  forgetImages(false);
  if (board === "collect") { HW = null; hwSel = []; hwUndoStack = []; hwRedoStack = []; }   // 집계 탭은 도면마다 따로다
  await load(true);
}
