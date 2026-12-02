// 자동 배치: 설치 위치별 남은 수량을 맞춘 장소(도면에서 고른 자리, 읽은 장소)의 방 안에 놓는다. mapping 이 null 이면 서버가 맞춘다.
// 자세히 창(도면)의 '자동 배치'가 쓴다. 놓은 것은 실행 취소 한 번으로 되돌린다. 돌려주는 값: {said, notes} 또는 null
async function placeRooms(mapping, msgEl) {
  if (!(await flushSave())) { msgEl.textContent = saveFailText(); return null; }
  const r = await api("/api/rooms/place", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mapping }) }, true);
  if (!r.ok) { msgEl.textContent = errorText(r); return null; }
  // 이미 놓인 표시도 설치 위치의 방 안으로 다시 놓는다(2026-11-26 사용자 요청). 카드 방식은 서버가 정돈한 카드 자리(도면 밖 변마다
  // 한 줄)와 꺾는 점을 함께 준다(room_find.tidy_cards, card_arrange.py). 카드와 겹친 도면 요소는 비킨 자리(r.elements)로 옮긴다
  const moves = r.moves || [];
  if (!r.placements.length && !moves.length) { msgEl.textContent = "설비 표에서 설치 위치에 나눈 수량이 없습니다."; return null; }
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
  // 표시 크기를 방 크기에 맞춘 자동 크기로 둔다(2026-11-27 사용자 요청). 서버가 이 크기로 자리를 정했다. 바꾼 뒤에도 '자동'이 이 크기로 돌아온다
  delete S.layout.card;
  if (r.fit) S.layout.fit = r.fit; else delete S.layout.fit;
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
// (2026-11-30 사용자 요청). 다른 설비와 이미 놓은 표시는 옮기지 않고 표시 크기도 그대로다. 장소를 찾아 두지 않은 도면이면 아무것도 하지 않는다.
// 놓은 것은 실행 취소 한 번으로 되돌린다. 돌려주는 값: 알림에 덧붙일 짧은 문장
async function placeSaved(eqId) {
  if (!S || !S.drawing || !S.layout || !eqId) return "";
  const r = await api("/api/rooms/place", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mapping: null, only: [eqId] }) }, true);
  if (!r.ok || r.norooms) return "";
  const ps = r.placements || [];
  if (!ps.length) return r.notes && r.notes.length ? " · " + r.notes[0] : "";
  for (const p of ps) {
    const it = { eq: p.eq, kind: p.kind, x: p.x, y: p.y };
    if (p.cx != null) { it.cx = p.cx; it.cy = p.cy; it.bends = p.bends || []; }
    else if (isCard()) { it.cx = p.x; it.cy = p.y - Math.round(1.6 * cardSize()); }
    S.layout.items.push(it);
  }
  selected = null;                                   // 놓은 것을 함께 선택해 두지 않는다(placeRooms 와 같다, 2026-12-01)
  changed();
  return " · 도면에 " + ps.length + "개를 배치했습니다(실행 취소로 되돌림)";
}
// "자세히"(2026-11-26 사용자 요청: "넓게"를 창 띄우기로 바꾼다): 설비 표 전체를 창에 그린다. 고치면 load 가 두 표를 함께 다시 그린다
function openEqFull() {
  $("eqFullDlg").showModal();
  drawFullTable($("eqFull"), false);
  lpArm = null; $("lpMsg").textContent = "";
  drawLocPane();
}
// ---- 자세히 창의 도면(2026-11-27 시연 회의): 도면을 누르면 그 자리에 설치 위치를 더하고, 위치를 고른 뒤 누르면 그 위치의 자리를 옮긴다.
// 자리는 도면 그림 좌표로 서버에 둔다(POST /api/rooms/spot, room_find.set_spot). 자동 배치는 그 자리의 방 안에 놓는다(Claude 로 읽지 않아도 된다)
let lpArm = null, lpRooms = null;                  // 자리를 정할 설치 위치, 장소 상태(GET /api/rooms)
async function drawLocPane() {
  const has = !!(S && S.drawing);
  $("eqFullWrap").classList.toggle("noMap", !has);
  if (!has) return;
  $("lpDrawing").textContent = S.drawing_name || "";
  const img = $("lpImg"), src = imgUrl.drawing || "/img/drawing";
  if (img.getAttribute("src") !== src) img.src = src;
  const r = await api("/api/rooms", undefined, true);
  lpRooms = r.ok ? r : null;
  drawLpSpots();
}
function lpSpots() { return (lpRooms && lpRooms.found && lpRooms.found.spots) || {}; }
function drawLpSpots() {
  if (!$("eqFullDlg").open || !S || !S.drawing) return;
  const W = S.drawing.w, H = S.drawing.h, cols = S.columns || S.processes || [], spots = lpSpots();
  const pct = (x, y, el) => { el.style.left = (x / W * 100) + "%"; el.style.top = (y / H * 100) + "%"; };
  const box = $("lpSpots"), dots = $("lpDots"), ih = $("lpImg").offsetHeight;
  box.style.height = dots.style.height = ih + "px";
  box.innerHTML = ""; dots.innerHTML = "";
  for (const it of S.layout.items) {                // 놓인 설비(작은 점): 자동 배치 결과를 이 창에서 바로 본다
    const d = document.createElement("i");
    d.style.background = colorOf(it.kind);
    pct(it.x, it.y, d);
    dots.append(d);
  }
  for (const loc of cols) {
    const s = spots[loc];
    if (!s) continue;
    const m = document.createElement("div");
    m.className = "lpSpot" + (lpArm === loc ? " armed" : "");
    m.textContent = loc;
    pct(s[0], s[1], m);
    box.append(m);
  }
  const chips = $("lpChips");
  chips.innerHTML = "";
  for (const loc of cols) {
    const c = document.createElement("span"), dot = document.createElement("span"), t = document.createElement("span"), x = document.createElement("button");
    c.className = "lc" + (spots[loc] ? " has" : "") + (lpArm === loc ? " armed" : "");
    c.dataset.loc = loc;
    c.title = spots[loc] ? "누른 뒤 도면을 누르면 자리를 옮깁니다" : "누른 뒤 도면에서 자리를 누릅니다";
    dot.className = "dot"; t.textContent = loc;
    x.className = "x"; x.type = "button"; x.textContent = "×"; x.title = "이 위치를 삭제합니다";
    x.addEventListener("click", (ev) => { ev.stopPropagation(); lpRemove(loc); });
    c.addEventListener("click", () => { lpArm = lpArm === loc ? null : loc; closeLpAdd(); drawLpSpots(); });
    c.append(dot, t, x);
    chips.append(c);
  }
  const hint = $("lpHint");
  hint.classList.toggle("armed", !!lpArm);
  hint.textContent = lpArm ? "'" + lpArm + "'의 자리를 도면에서 누르십시오." : cols.length ? "도면을 누르면 그 자리에 위치를 추가합니다. 위치를 누른 뒤 도면을 누르면 자리를 옮깁니다."
    : "도면에서 설치 위치(방)를 누르고 이름을 입력하십시오.";
}
$("lpImg").addEventListener("load", drawLpSpots);
$("lpMap").addEventListener("click", (ev) => {
  if (ev.target.closest("#lpAddBox")) return;
  const r = $("lpImg").getBoundingClientRect();
  const x = (ev.clientX - r.left) / r.width * S.drawing.w, y = (ev.clientY - r.top) / r.height * S.drawing.h;
  if (x < 0 || y < 0 || x > S.drawing.w || y > S.drawing.h) return;
  if (lpArm) { lpSetSpot(lpArm, x, y); return; }
  openLpAdd(ev, x, y);
});
function closeLpAdd() { const b = $("lpAddBox"); if (b) b.remove(); }
function openLpAdd(ev, x, y) {
  closeLpAdd();
  const map = $("lpMap"), mr = map.getBoundingClientRect(), box = document.createElement("div"), inp = document.createElement("input"), ok = document.createElement("button");
  box.id = "lpAddBox";
  inp.placeholder = "위치 이름"; inp.maxLength = 30;
  // 도면을 읽어 둔 장소가 있으면 누른 곳에서 가장 가까운 장소 이름을 미리 넣는다
  const cols = S.columns || S.processes || [], read = ((lpRooms && lpRooms.found && lpRooms.found.rooms) || []).filter((rm) => !rm.spot && !cols.includes(rm.text));
  let best = null, bd = Infinity;
  for (const rm of read) { const cx = (rm.box[0] + rm.box[2]) / 2, cy = (rm.box[1] + rm.box[3]) / 2, d = Math.hypot(cx - x, cy - y); if (d < bd) { bd = d; best = rm; } }
  if (best && bd < 0.12 * Math.hypot(S.drawing.w, S.drawing.h)) inp.value = best.text;
  ok.textContent = "추가"; ok.className = "primary"; ok.type = "button";
  const go = () => lpAdd(inp.value, x, y);
  ok.addEventListener("click", go);
  inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); go(); } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeLpAdd(); } });
  box.append(inp, ok);
  box.style.left = Math.min(ev.clientX - mr.left + map.scrollLeft, map.scrollWidth - 230) + "px";
  box.style.top = (ev.clientY - mr.top + map.scrollTop + 6) + "px";
  map.append(box);
  inp.focus(); inp.select();
}
async function lpSetSpot(loc, x, y) {
  const r = await postJson("/api/rooms/spot", { location: loc, x: Math.round(x), y: Math.round(y) });
  if (!r.ok) { $("lpMsg").textContent = errorText(r); return; }
  lpArm = null;
  if (lpRooms && lpRooms.found) lpRooms.found.spots = r.spots; else await drawLocPane();
  drawLpSpots();
  $("lpMsg").textContent = "'" + loc + "'의 자리를 정했습니다.";
}
async function lpAdd(name, x, y) {
  name = String(name || "").trim();
  if (!name) return;
  const cols = S.columns || S.processes || [], same = cols.find((c) => normFind(c) === normFind(name));
  closeLpAdd();
  if (!same) {                                      // 새 위치: 설비 표의 열을 더한 뒤 자리를 정한다
    if (!(await flushSave())) { $("lpMsg").textContent = saveFailText(); return; }
    const r = await postJson("/api/locations", { locations: cols.concat(name), renamed: {} });
    if (!r.ok) { $("lpMsg").textContent = errorText(r); return; }
    await load(false);
  }
  const loc = same || name;
  const s = await postJson("/api/rooms/spot", { location: loc, x: Math.round(x), y: Math.round(y) });
  if (!s.ok) { $("lpMsg").textContent = errorText(s); return; }
  await drawLocPane();
  $("lpMsg").textContent = same ? "'" + loc + "'의 자리를 옮겼습니다." : "'" + loc + "' 위치를 추가했습니다. 표의 그 열에 수량을 나누십시오.";
}
async function lpRemove(loc) {
  const n = qtyAt(loc);
  if (!confirm("'" + loc + "' 위치를 삭제합니다." + (n ? " 이 위치에 나눈 수량 " + n + "대는 '미정'으로 돌아갑니다." : "") + " 계속하시겠습니까?")) return;
  if (!(await flushSave())) { $("lpMsg").textContent = saveFailText(); return; }
  const r = await postJson("/api/locations", { locations: (S.columns || []).filter((c) => c !== loc), renamed: {} });
  if (!r.ok) { $("lpMsg").textContent = errorText(r); return; }
  if (lpArm === loc) lpArm = null;
  await load(false);
  await drawLocPane();
  $("lpMsg").textContent = "'" + loc + "' 위치를 삭제했습니다." + (n ? " 수량 " + n + "대는 '미정'으로 돌렸습니다." : "");
}
$("lpPlace").addEventListener("click", async () => {
  if (sbOn()) setBoard("layout");                   // 도면에 놓으므로 설치 위치도 작업판으로
  const r = await placeRooms(null, $("lpMsg"));
  if (!r) return;
  drawLpSpots();
  $("lpMsg").textContent = r.said + (r.notes.length ? " " + r.notes.join(" ") : "") + " 실행 취소로 되돌릴 수 있습니다.";
});
$("wideBtn").addEventListener("click", openEqFull);
$("eqFullClose").addEventListener("click", () => $("eqFullDlg").close());
$("eqFullLoc").addEventListener("click", openLocDlg);
// 자세히 창에서도 설비를 추가한다(2026-11-27 시연 회의: 오른쪽 표 머리에도 있고 창에도 있으면 된다). 설비 정보 창이 이 창 위에 뜬다
$("eqFullAdd").addEventListener("click", () => $("eqAdd").click());
$("eqClose").addEventListener("click", () => $("eqDlg").close());
$("eqSave").addEventListener("click", async () => {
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
  if (adding) { openEquipment(data.id); $("eqMsg").textContent = "추가했습니다." + picMsg + placed; setStatus("설비를 추가했습니다" + placed); }
  else { $("eqDlg").close(); setStatus("설비 정보를 저장했습니다" + placed); if (data.removed_items) notice("수량이 0이 되어 도면에서 " + data.removed_items + "개를 삭제했습니다."); }
});
$("eqDelete").addEventListener("click", async () => {
  const e = S.equipment.find((x) => x.id === eqEdit);
  if (!e) return;
  const placed = S.layout.items.filter((it) => it.eq === e.id).length;
  if (!confirm('"' + e.name + '" 설비를 기준정보에서 삭제합니다.' + (placed ? " 도면에 배치한 표시 " + placed + "개도 함께 삭제합니다." : "") +
    ' 삭제한 설비는 "데이터 관리"에서 복원할 수 있습니다. 계속하시겠습니까?')) return;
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

