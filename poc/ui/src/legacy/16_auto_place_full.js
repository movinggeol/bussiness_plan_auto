// 자동 배치: 설치 위치별 남은 수량을 맞춘 장소(도면에서 고른 자리, 읽은 장소)의 방 안에 놓는다. mapping 이 null 이면 서버가 맞춘다.
// 자세히 창(도면)의 '자동 배치'가 쓴다. 놓은 것은 실행 취소 한 번으로 되돌린다. 돌려주는 값: {said, notes} 또는 null
// keep: 놓인 표시는 두고 남은 수량만 놓는다(표시 크기도 그대로, 2026-12-04 기능 점검: 확인 없이 손으로 놓은 표시까지 모두 옮겼다)
async function placeRooms(mapping, msgEl, keep = false) {
  if (!(await flushSave())) { msgEl.textContent = saveFailText(); return null; }
  const r = await api("/api/rooms/place", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mapping, keep }) }, true);
  if (!r.ok) { msgEl.textContent = errorText(r); return null; }
  // 이미 놓인 표시도 설치 위치의 방 안으로 다시 놓는다(2026-11-26 사용자 요청). 카드 방식은 서버가 정돈한 카드 자리(도면 밖 변마다
  // 한 줄)와 꺾는 점을 함께 준다(room_find.tidy_cards, card_arrange.py). 카드와 겹친 도면 요소는 비킨 자리(r.elements)로 옮긴다
  const moves = r.moves || [];
  if (!r.placements.length && !moves.length) {
    if (keep) return { said: "", notes: r.notes || [], none: true };
    msgEl.textContent = "설비 표에서 설치 위치에 나눈 수량이 없습니다."; return null;
  }
  const start = S.layout.items.length, touched = [];
  const card = (it, p) => {
    if (p.cx != null) { it.cx = p.cx; it.cy = p.cy; it.bends = p.bends || []; }
    else delete it.bends;
  };
  for (const m of moves) {
    const it = S.layout.items[m.index];
    if (!it) continue;
    it.x = m.x; it.y = m.y;
    card(it, m);
    touched.push(m.index);
  }
  for (const p of r.placements) {
    const it = { eq: p.eq, kind: p.kind, x: p.x, y: p.y };
    if (p.cx != null) card(it, p);
    else if (isCard()) { it.cx = p.x; it.cy = p.y - Math.round(1.6 * cardSize()); }
    S.layout.items.push(it);
  }
  if (r.elements) S.layout.elements = r.elements;
  // 표시 크기를 방 크기에 맞춘 자동 크기로 둔다(2026-11-27 사용자 요청). 서버가 이 크기로 자리를 정했다. 바꾼 뒤에도 '자동'이 이 크기로 돌아온다.
  // 남은 수량만 놓을 때(keep)는 지금 크기로 자리를 정했으므로 그대로 둔다
  if (!r.keep) { delete S.layout.card; if (r.fit) S.layout.fit = r.fit; else delete S.layout.fit; }
  syncViewControls();
  // 놓은 것을 함께 선택해 두지 않는다(2026-12-01 사용자 요청: 자동 배치 직후 카드 하나를 끌면 놓인 것이 모두 함께 옮겨졌다.
  // 여러 개 선택은 사용자가 끌어서 범위를 정할 때만)
  selected = null;
  changed();
  const said = (moves.length ? moves.length + "개를 다시 배치하고 " : "") + r.placements.length + "개를 새로 배치했습니다.";
  setStatus(said + " 실행 취소로 되돌릴 수 있습니다");
  return { said, notes: r.notes };
}
// 설비 정보에서 설치 위치별 수량을 정하고 저장하면 그 설비의 남은 수량을 지금 도면의 그 위치(도면에서 고른 자리·읽은 장소) 방 안에 놓는다
// (2026-11-30 사용자 요청). 수량을 줄인 위치의 넘치는 표시는 지운다(2026-12-03). 다른 설비와 남는 표시는 옮기지 않고 표시 크기도 그대로다. 장소를 찾아 두지 않은 도면이면 아무것도 하지 않는다.
// 놓은 것은 실행 취소 한 번으로 되돌린다. 돌려주는 값: 알림에 덧붙일 짧은 문장
async function placeSaved(eqId) {
  if (!S || !S.drawing || !S.layout || !eqId) return "";
  const r = await api("/api/rooms/place", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mapping: null, only: [eqId] }) }, true);
  if (!r.ok || r.norooms) return "";
  const ps = r.placements || [];
  // 줄인 위치에 넘치게 놓인 표시는 지운다(2026-12-03 사용자 요청: 전처리실 2대를 0으로 줄여 저장해도 도면에 남았다). 서버가 본 배치와
  // 같은 표시인지(설비·자리) 확인하고 뒤 번호부터 지운다
  const rm = (r.removes || []).filter((d) => { const it = S.layout.items[d.index]; return it && it.eq === d.eq && it.x === d.x && it.y === d.y; })
    .map((d) => d.index).sort((a, b) => b - a);
  if (!ps.length && !rm.length) return r.notes && r.notes.length ? " · " + r.notes[0] : "";
  for (const i of rm) S.layout.items.splice(i, 1);
  for (const p of ps) {
    const it = { eq: p.eq, kind: p.kind, x: p.x, y: p.y };
    if (p.cx != null) { it.cx = p.cx; it.cy = p.cy; it.bends = p.bends || []; }
    else if (isCard()) { it.cx = p.x; it.cy = p.y - Math.round(1.6 * cardSize()); }
    S.layout.items.push(it);
  }
  selected = null;                                   // 놓은 것을 함께 선택해 두지 않는다(placeRooms 와 같다, 2026-12-01)
  changed();
  const did = [ps.length ? ps.length + "개를 배치" : "", rm.length ? rm.length + "개를 삭제" : ""].filter(Boolean).join("하고 ");
  return " · 도면에 " + did + "했습니다(실행 취소로 되돌림)";
}
// "자세히"(2026-11-26 사용자 요청: "넓게"를 창 띄우기로 바꾼다): 설비 표 전체를 창에 그린다. 고치면 load 가 두 표를 함께 다시 그린다
function openEqFull() {
  eqFullPage = 0;
  $("eqFullDlg").showModal();
  drawFullTable($("eqFull"), false);
  $("lpMsg").textContent = "";
  drawLocPane();
}
// ---- 자세히 창의 도면(2026-11-27 시연 회의): 놓인 설비를 점으로 보이고, '자동 배치'는 도면을 읽어 찾은 방 안에 놓는다(placeRooms).
// 도면을 눌러 설치 위치를 더하거나 그 자리를 옮기는 기능(고른 자리, /api/rooms/spot)은 2026-12-02 사용자 지시로 뺐다(쓸모가 없다)
function drawLocPane() {
  const has = !!(S && S.drawing);
  $("eqFullWrap").classList.toggle("noMap", !has);
  $("lpPlace").hidden = !has;                       // 자동 배치는 도면이 있을 때만(아래 단추 줄)
  if (!has) return;
  $("lpDrawing").textContent = S.drawing_name || "";
  const img = $("lpImg"), src = imgUrl.drawing || viewUrl("/img/drawing");
  if (img.getAttribute("src") !== src) img.src = src;
  drawLpDots();
  lpLoadRooms();
}
// 도면을 읽어 둔 방(2026-12-02 사용자 요청: 도면에 마우스를 대면 표의 그 설치 위치 열을, 열에 대면 도면의 그 방을 강조한다). 방 모양은 설비 정보
// 창과 같다(/api/rooms/regions 의 outlines, room_find.room_shape). 도면을 읽지 않았으면 그리지 않는다. 도면 위에 글씨는 두지 않는다
let lpRegions = null;
async function lpLoadRooms() {
  lpRegions = null; drawLpRooms();
  const did = S && S.drawing_id;
  if (!did) return;
  const r = await api("/api/rooms/regions?drawing=" + encodeURIComponent(did), undefined, true);
  if (!r.ok || !r.read || !S || S.drawing_id !== did || !$("eqFullDlg").open) return;
  lpRegions = r.outlines || {};
  drawLpRooms();
}
function drawLpRooms() {
  const sv = $("lpRooms");
  sv.innerHTML = "";
  if (!lpRegions || !S || !S.drawing) return;
  sv.setAttribute("viewBox", "0 0 " + S.drawing.w + " " + S.drawing.h);
  for (const [loc, sh] of Object.entries(lpRegions))
    if (sh && sh.length >= 3) el("polygon", { points: sh.map((p) => p.join(",")).join(" "), class: "rg", "data-loc": loc }, sv);
}
function lpHot(loc) {                               // 표를 다시 그린 뒤에도 다시 칠하도록 늘 고친다
  for (const p of $("lpRooms").querySelectorAll(".rg")) p.classList.toggle("hot", p.dataset.loc === loc);
  for (const c of $("eqFull").querySelectorAll("[data-loc]")) c.classList.toggle("colHot", c.dataset.loc === loc);
}
$("lpRooms").addEventListener("pointerover", (ev) => { if (ev.target.dataset && ev.target.dataset.loc) lpHot(ev.target.dataset.loc); });
$("lpRooms").addEventListener("pointerout", (ev) => { if (ev.target.dataset && ev.target.dataset.loc) lpHot(null); });
$("eqFull").addEventListener("pointerover", (ev) => { const c = ev.target.closest && ev.target.closest("[data-loc]"); lpHot(c ? c.dataset.loc : null); });
$("eqFull").addEventListener("pointerleave", () => lpHot(null));
function drawLpDots() {                             // 놓인 설비(작은 점): 자동 배치 결과를 이 창에서 바로 본다
  if (!$("eqFullDlg").open || !S || !S.drawing) return;
  eqFullFit();
  const W = S.drawing.w, H = S.drawing.h, dots = $("lpDots");
  dots.innerHTML = "";
  for (const it of S.layout.items) {
    const d = document.createElement("i");
    d.style.background = colorOf(it.kind);
    d.style.left = (it.x / W * 100) + "%"; d.style.top = (it.y / H * 100) + "%";
    dots.append(d);
  }
}
$("lpImg").addEventListener("load", drawLpDots);
// 쪽 넘기기와 크기(2026-12-02 사용자 요청: 기본 크기는 도면이나 설비 중 긴 쪽, 최대 높이는 설비 15개 정도, 그 뒤는 쪽을 넘긴다).
// 표의 행은 모두 만들고(합계·칸 이동은 그대로) 지금 쪽 밖의 행만 숨긴다. 도면은 설비 15개 표의 높이를 넘지 않게 줄인다
let EQ_PAGE = 15;                                   // 한 쪽의 설비 수(브라우저 점검이 줄여 시험한다)
let eqFullPage = 0, eqFullCap = 0;                  // 지금 쪽(0부터), 설비 15개 표의 높이(px)
function eqFullRows() { const t = $("eqFull").querySelector("table"); return t ? [...t.tBodies[0].rows] : []; }
function eqFullPaging(table) {                      // drawFullTable 이 자세히 창의 표를 다시 그린 뒤 부른다(행을 숨기기 전에 잰다)
  const rows = [...table.tBodies[0].rows], rowH = rows.length ? rows[0].getBoundingClientRect().height : 33;
  eqFullCap = table.tHead.getBoundingClientRect().height + EQ_PAGE * rowH + table.tFoot.getBoundingClientRect().height;
  eqFullShow(eqFullPage);
}
function eqFullShow(page) {
  const rows = eqFullRows(), pages = Math.max(1, Math.ceil(rows.length / EQ_PAGE));
  eqFullPage = Math.max(0, Math.min(page, pages - 1));
  rows.forEach((r, i) => { r.hidden = Math.floor(i / EQ_PAGE) !== eqFullPage; });
  $("eqFullPager").hidden = pages < 2;
  $("eqFullPageNo").textContent = (eqFullPage + 1) + " / " + pages + "쪽";
  $("eqFullPrev").disabled = eqFullPage === 0;
  $("eqFullNext").disabled = eqFullPage >= pages - 1;
  eqFullFit();
}
$("eqFullPrev").addEventListener("click", () => eqFullShow(eqFullPage - 1));
$("eqFullNext").addEventListener("click", () => eqFullShow(eqFullPage + 1));
function eqFullFit() {                              // 도면: 칸 너비 안에서, 오른쪽(안내 + 설비 15개 표) 높이를 넘지 않게
  const img = $("lpImg");
  if (!$("eqFullDlg").open || !S || !S.drawing || !img.naturalWidth || !eqFullCap) return;
  const W = S.drawing.w, H = S.drawing.h, map = $("lpMap");
  const cap = eqFullCap + $("eqFullRight").querySelector(".sub").offsetHeight - document.querySelector("#locPane .lpHead").offsetHeight;
  const w = Math.max(80, Math.round(W * Math.min(map.clientWidth / W, Math.max(120, cap) / H))) + "px";
  if (img.style.width !== w) img.style.width = w;
  $("lpDots").style.width = $("lpRooms").style.width = w;
  $("lpDots").style.height = $("lpRooms").style.height = img.offsetHeight + "px";
}
new ResizeObserver(() => eqFullFit()).observe($("lpMap"));
// '자동 배치'(2026-12-04 기능 점검 반영): 남은 수량만 놓는다. 남은 수량이 없을 때만 놓인 표시를 방 안으로 다시 놓을지 묻는다(2026-11-26 사용자 요청:
// 이미 다 놓였어도 다시 배치한다). 결과 옆 '되돌리기'로 바로 되돌린다(창이 열린 동안에는 Ctrl+Z 가 도면에 닿지 않는다)
$("lpPlace").addEventListener("click", async () => {
  if (sbOn()) setBoard("layout");                   // 도면에 놓으므로 설치 위치도 작업판으로
  let r = await placeRooms(null, $("lpMsg"), true);
  if (r && r.none) {
    const n = S.layout.items.length;
    if (!n) { $("lpMsg").textContent = "설비 표에서 설치 위치에 나눈 수량이 없습니다."; return; }
    if (!(await ask("남은 수량이 없습니다. 놓인 표시 " + n + "개를 설치 위치의 방 안으로 다시 배치하시겠습니까? 손으로 옮긴 자리도 바뀝니다.",
      { ok: "다시 배치", safe: true }))) { $("lpMsg").textContent = "남은 수량이 없습니다."; return; }
    r = await placeRooms(null, $("lpMsg"));
  }
  if (!r) return;
  drawLpDots();
  const m = $("lpMsg"), back = document.createElement("button");
  m.textContent = r.said + (r.notes.length ? " " + r.notes.join(" ") : "") + " ";
  back.type = "button"; back.className = "link"; back.textContent = "되돌리기";
  back.addEventListener("click", () => { undo(); drawLpDots(); m.textContent = "자동 배치를 되돌렸습니다."; });
  m.append(back);
});
$("wideBtn").addEventListener("click", openEqFull);
$("eqFullClose").addEventListener("click", () => $("eqFullDlg").close());
$("eqFullLoc").addEventListener("click", openLocDlg);
// 자세히 창에서도 설비를 추가한다(2026-11-27 시연 회의: 오른쪽 표 머리에도 있고 창에도 있으면 된다). 설비 정보 창이 이 창 위에 뜬다
$("eqFullAdd").addEventListener("click", () => $("eqAdd").click());
$("eqClose").addEventListener("click", () => $("eqDlg").close());
// 저장 중에는 단추를 막는다(2026-12-02 사용자 점검: 저장이 끝나기 전에 다시 누를 수 있었다)
$("eqSave").addEventListener("click", async () => {
  const btn = $("eqSave");
  if (btn.disabled) return;
  btn.disabled = true;
  try { await saveEquipment(); } finally { btn.disabled = false; }
});
async function saveEquipment() {
  // 수량 칸 검사(자세히 표와 같은 규칙, qtyValue). 전에는 -5 → 0, 2.5 → 3, 글자 → 0 으로 말없이 바꿔 저장했다(2026-12-04 기능 점검)
  const bad = [...$("eqQty").querySelectorAll("input")].find((x) => !x.disabled && ((x.validity && x.validity.badInput) || qtyValue(x.value) == null));
  if (bad) { $("eqMsg").textContent = QTY_RULE; bad.focus(); bad.select(); return; }
  const [group, subgroup] = $("eqGroup").value.split("|");
  const body = { name: $("eqName").value, group, subgroup, model: $("eqModel").value, unit_price: Math.round(+$("eqPrice").value || 0),
    maker: $("eqMaker").value, spec: $("eqSpec").value, qty_new: equipmentQty("new"), qty_existing: equipmentQty("existing") };
  if (!(await flushSave())) { $("eqMsg").textContent = saveFailText(); return; }
  const adding = !eqEdit;
  const data = await equipmentCall(adding ? "/api/equipment" : "/api/equipment/" + encodeURIComponent(eqEdit),
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!data.ok) return;
  let picMsg = "";
  if (adding && eqPending) {                       // 저장 전에 고른 그림을 이어서 올린다
    const pend = eqPending, path = "/api/equipment/" + encodeURIComponent(data.id);
    const r = pend.file ? await equipmentCall(path + "/image", { method: "POST", headers: { "X-Filename": encodeURIComponent(pend.file.name) }, body: pend.file })
      : await equipmentCall(path + "/library", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: pend.lib }) });
    picMsg = r.ok ? " 이미지도 업로드했습니다." : " 이미지는 업로드하지 못했습니다: " + errorText(r);
    eqPending = null;
    delete imgUrl["eq/" + data.id];
  }
  await load(false);
  const placed = await placeSaved(data.id);         // 설치 위치에 나눈 수량을 도면에도 놓는다(2026-11-30 사용자 요청)
  // 추가도 수정처럼 창을 닫고 알린다(2026-12-02 사용자 점검: 추가한 뒤 같은 창을 '설비 정보'로 다시 열어 첫 저장이 무시된 것처럼 보였다)
  $("eqDlg").close();
  if (adding) { const said = "'" + body.name.trim() + "'을(를) 추가했습니다." + picMsg + placed; notice(said); setStatus(said); }
  else { setStatus("설비 정보를 저장했습니다" + placed); if (data.removed_items) notice("수량이 0이 되어 도면에서 " + data.removed_items + "개를 삭제했습니다."); }
}
$("eqDelete").addEventListener("click", async () => {
  const e = S.equipment.find((x) => x.id === eqEdit);
  if (!e) return;
  const placed = S.layout.items.filter((it) => it.eq === e.id).length;
  if (!(await ask('"' + e.name + '" 설비를 기준정보에서 삭제합니다.' + (placed ? " 도면에 배치한 표시 " + placed + "개도 함께 삭제합니다." : "") +
    ' 삭제한 설비는 "데이터 관리"에서 복원할 수 있습니다. 계속하시겠습니까?'))) return;
  if (!(await flushSave())) { $("eqMsg").textContent = saveFailText(); return; }
  const data = await equipmentCall("/api/equipment/" + encodeURIComponent(e.id) + "/delete", { method: "POST" });
  if (!data.ok) return;
  $("eqDlg").close();
  await load(true);          // 지운 설비의 표시가 실행 취소로 되살아나지 않게 이력을 비운다
  setStatus("설비를 삭제했습니다");
});
$("eqFile").addEventListener("change", async () => {
  const f = $("eqFile").files[0];
  if (!f) return;
  if (tooBig(f)) { $("eqMsg").textContent = tooBig(f); $("eqFile").value = ""; return; }
  if (!eqEdit) {                                   // 새 설비: 저장할 때 올린다
    eqPending = { file: f };
    $("eqFile").value = "";
    showPendingPicture(URL.createObjectURL(f), "선택한 이미지는 저장할 때 함께 업로드합니다.");
    return;
  }
  const data = await equipmentCall("/api/equipment/" + encodeURIComponent(eqEdit) + "/image",
    { method: "POST", headers: { "X-Filename": encodeURIComponent(f.name) }, body: f });
  $("eqFile").value = "";
  if (!data.ok) return;
  await flushSave();
  delete imgUrl["eq/" + eqEdit];        // 새 그림을 다시 받는다
  await load(false);
  openEquipment(eqEdit);
  $("eqMsg").textContent = "이미지를 바꿨습니다.";
});

