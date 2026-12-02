// 확대·축소와 이동(항상: 휠 = 확대·축소, 배경 끌기 또는 휠 클릭 끌기 = 이동). 1배 = 그림 전체가 보이는 크기
function stdFit() {
  const box = $("stdPrevBox"), img = $("stdPrev");
  if (!img.naturalWidth) return 1;
  return Math.min((box.clientWidth - 16) / img.naturalWidth, (box.clientHeight - 16) / img.naturalHeight, 1.5);
}
function stdApplyZoom() { const img = $("stdPrev"); if (img.naturalWidth) img.style.width = Math.round(img.naturalWidth * stdFit() * stdZoom) + "px"; }
$("stdPrevBox").addEventListener("wheel", (ev) => {
  ev.preventDefault();
  const box = $("stdPrevBox"), r = box.getBoundingClientRect(), z0 = stdZoom;
  stdZoom = Math.min(8, Math.max(0.25, stdZoom * (ev.deltaY < 0 ? 1.15 : 1 / 1.15)));
  const fx = (box.scrollLeft + ev.clientX - r.left) / z0, fy = (box.scrollTop + ev.clientY - r.top) / z0;
  stdApplyZoom();
  box.scrollLeft = fx * stdZoom - (ev.clientX - r.left); box.scrollTop = fy * stdZoom - (ev.clientY - r.top);
}, { passive: false });
let stdPan = null;
$("stdPrevBox").addEventListener("pointerdown", (ev) => {
  if (ev.button !== 0 && ev.button !== 1) return;
  ev.preventDefault();
  const box = $("stdPrevBox");
  stdPan = { x: ev.clientX, y: ev.clientY, sl: box.scrollLeft, st: box.scrollTop };
  box.setPointerCapture(ev.pointerId); box.classList.add("panning");
});
$("stdPrevBox").addEventListener("pointermove", (ev) => {
  if (!stdPan) return;
  const box = $("stdPrevBox");
  box.scrollLeft = stdPan.sl - (ev.clientX - stdPan.x); box.scrollTop = stdPan.st - (ev.clientY - stdPan.y);
});
for (const t of ["pointerup", "pointercancel"]) $("stdPrevBox").addEventListener(t, () => { stdPan = null; $("stdPrevBox").classList.remove("panning"); });
$("stdSave").addEventListener("click", async () => {
  const r = await postJson("/api/std", { std: stdDraft });
  if (!r.ok) { $("stdMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
  stdSaved = stdBase = JSON.stringify(stdDraft);
  $("stdState").textContent = "";
  await load(false);
  drawStd();
  $("stdMsg").textContent = "저장했습니다.";
});
$("stdAuto").addEventListener("click", async () => {
  if (!confirm("표준연계를 수집 그룹의 자동 구성으로 되돌리시겠습니까? 수정한 시스템과 설비 목록은 삭제됩니다.")) return;
  const r = await postJson("/api/std", { std: null });
  if (!r.ok) { $("stdMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
  await load(false);
  const s = await api("/api/std", undefined, true);
  if (s.ok) { stdDraft = clone(s.std); stdSaved = ""; stdBase = JSON.stringify(s.std); stdAutoVal = s.auto; }
  $("stdState").textContent = "자동 구성(저장하면 이 값으로 고정합니다)";
  drawStd(); stdPreview(0);
  $("stdMsg").textContent = "자동 구성으로 되돌렸습니다.";
});
function stdTryClose() {
  if (stdDraft && JSON.stringify(stdDraft) !== stdBase && !confirm("저장하지 않은 변경이 있습니다. 닫으시겠습니까?")) return;
  $("stdDlg").close();
}
$("stdClose").addEventListener("click", stdTryClose);
// Esc 는 열린 팝업("추가…" 등)이 있으면 그것만 닫고, 없으면 '닫기'와 같다(dialogEsc). 전에는 Esc 로 확인 없이 닫혔고, 팝업에서 누른
// Esc 에도 창까지 닫혔다(2026-12-02 전사 점검)
dialogEsc("stdDlg", () => { if (hwPopEl) hwClosePop(); else stdTryClose(); }, stdTryClose);
// 상위 시스템 이름을 바꾸면 그 이름으로 가리키던 요소 잇는 선·메모 지시선(inner_links)과 그림의 그룹(obj_groups)도 새 이름으로 바꾼다.
// 연결 키가 이름(upper:<이름>)이라 바꾸지 않으면 저장할 때 정리되어 말없이 사라졌다(2026-12-02 점검)
function renameUpperKeys(col, old, name) {
  if (!col || old === name) return;
  const a = "upper:" + old, b = "upper:" + name;
  for (const l of col.inner_links || []) { if (l.from === a) l.from = b; if (l.to === a) l.to = b; }
  for (const g of col.obj_groups || []) g.keys = (g.keys || []).map((k) => (k === a ? b : k));
}
async function upOkCol() {
  const { i, list } = upCol, old = list[i], name = $("upName").value.trim().replace(/\s+/g, " ");
  if (!name) { $("upMsg").textContent = "명칭을 입력하십시오."; return; }
  if (list.some((u, j) => j !== i && u.replace(/\s+/g, "") === name.replace(/\s+/g, ""))) { $("upMsg").textContent = "같은 명칭이 이미 있습니다."; return; }
  const post = (body, fname) => api(masterRef(name) ? "/api/equipment/" + encodeURIComponent(masterRef(name)) + "/image" : "/api/collection/picture",
    { method: "POST", body, headers: { "X-Filename": encodeURIComponent(fname), "X-Name": encodeURIComponent(name) } }, true);
  if (upFile) {
    const r = await post(upFile, upFile.name);
    if (!r.ok) { $("upMsg").textContent = errorText(r); return; }
  } else if (name !== old && !masterRef(old) && !masterRef(name) && (S.collection.pictures || {})[old] && !(S.collection.pictures || {})[name]) {
    const res = await fetch(upPicUrl(old));      // 올려 둔 사진을 새 명칭으로 옮긴다(옛 명칭의 사진은 남는다)
    if (res.ok) {
      const blob = await res.blob();
      const r = await post(blob, /jpe?g/.test(blob.type) ? "picture.jpg" : "picture.png");
      if (!r.ok) { $("upMsg").textContent = errorText(r); return; }
    }
  }
  const inp = $("colUpper"), cur = splitList(inp.value);
  if (name !== old) { cur[cur.indexOf(old)] = name; inp.value = cur.join(", "); renameUpperKeys(colEdit, old, name); }
  $("upDlg").close();
  upCol = null;
  if (upFile || name !== old) { await load(false); drawColPics(); }
  drawChips("colUpper");
  previewSoon();
  $("colMsg").textContent = name !== old ? "명칭은 \"저장\"을 눌러야 반영됩니다." : upFile ? "\"" + name + "\" 이미지를 업로드했습니다." : "";
}
$("upOk").addEventListener("click", async () => {
  if (upStd) { await upOkStd(); return; }
  if (upCol) { await upOkCol(); return; }
  const col = clone(S.collection), old = col.upper[upEdit], name = $("upName").value.trim();
  if (!name) { $("upMsg").textContent = "명칭을 입력하십시오."; return; }
  if (col.upper.some((u, j) => j !== upEdit && u.replace(/\s+/g, "") === name.replace(/\s+/g, ""))) { $("upMsg").textContent = "같은 명칭이 이미 있습니다."; return; }
  if (name !== old) {
    col.upper[upEdit] = name;
    renameUpperKeys(col, old, name);
    const pics = col.pictures || {};
    if (pics[old] && !pics[name]) { pics[name] = pics[old]; delete pics[old]; }   // 이름을 바꿔도 올린 사진은 따라간다
    col.pictures = pics;
    delete col.headings; delete col.renamed;
    const r = await api("/api/collection", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(col) }, true);
    if (!r.ok) { $("upMsg").textContent = errorText(r); return; }
  }
  if (upFile) {
    const id = masterRef(name);
    const r = await api(id ? "/api/equipment/" + encodeURIComponent(id) + "/image" : "/api/collection/picture",
      { method: "POST", body: upFile, headers: { "X-Filename": encodeURIComponent(upFile.name), "X-Name": encodeURIComponent(name) } }, true);
    if (!r.ok) { $("upMsg").textContent = errorText(r); return; }
    if (id) forgetImages(false);
  }
  $("upDlg").close();
  await load(false);
  if (sbOn()) await loadHw();
  // '수정' 창의 위치 다듬기에서 상위 상자를 두 번 눌러 고친 경우: 창의 구성은 저장한 구성과 같으므로(위치 다듬기 조건) 새 값으로 맞춘다.
  // 맞추지 않으면 창의 옛 이름이 "저장" 때 되돌려 적힌다
  if ($("colDlg").open && hwInDialog()) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); }
  setStatus("상위 시스템을 수정했습니다");
});
fileDrop($("upDlg"), $("upFile").accept, (f) => pickFile($("upFile"), f, true), (m) => { $("upMsg").textContent = m; });
// 실행 취소 한 단계: 상자 위치 조정({식별자: {dx, dy}}) 또는 데이터 집계 포인트 탭에서 옮긴 설비 배치({__items})
async function hwStep(from, to) {
  if (!from.length) return;
  const o = from.pop();
  if (o.__col || o.__items) {                        // 구성(__col, 그때의 위치 조정 __off)과 도면 배치(__items)를 함께 되돌린다
    const cur = { __b: o.__b };
    if (o.__col) {
      cur.__col = clone(S.collection); cur.__off = hwOffsets();
      const col = clone(o.__col);
      delete col.pictures; delete col.headings; delete col.renamed;    // 그림·제목·표기 통일은 파일의 값을 그대로 둔다
      const r = await postJson("/api/collection", col);
      if (!r.ok) { from.push(o); setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
      await postJson(SB[o.__b || "hw"].save, { boxes: o.__off });
    }
    if (o.__items) {
      cur.__items = clone(S.layout.items);
      S.layout.items = o.__items;
      changed();
      if (!(await flushSave())) { from.push(o); return; }
    }
    if ("__zones" in o) {                            // 집계 원 목록(배치의 든 설비와 함께 되돌린다)
      cur.__zones = HW && HW.zones ? clone(HW.zones) : null;
      const r = await postJson("/api/collect/zones", { zones: o.__zones });
      if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); }
    }
    if (o.__off && !o.__col) {                       // 집계 원 '기본으로'가 함께 지운 위치 조정
      cur.__off = hwOffsets();
      await postJson(SB[o.__b || "hw"].save, { boxes: o.__off });
    }
    to.push(cur);
    hwSel = [];
    if (o.__col) await load(false);
    await loadHw();
    if (o.__col && $("colDlg").open && hwInDialog()) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); }   // 창의 구성도 되돌린 값으로
    return;
  }
  const cur = hwOffsets();
  if (await saveHw(o, false)) { to.push(cur); drawHw(); }
}
async function hwUndo() { await hwStep(hwUndoStack, hwRedoStack); }
async function hwRedo() { await hwStep(hwRedoStack, hwUndoStack); }
$("hwUndo").addEventListener("click", hwUndo);
$("hwRedo").addEventListener("click", hwRedo);
const HW_ZOOM_MIN = 0.5, HW_ZOOM_MAX = 4;
function setHwZoom(z, cx, cy) {                    // cx, cy(화면 좌표)가 가리키는 곳을 그 자리에 둔 채 배율을 바꾼다(설치 위치도의 setZoom 과 같다)
  const st = $("hwStage"), c = $("hwCanvas"), sr = st.getBoundingClientRect();
  if (cx == null) { cx = sr.left + st.clientWidth / 2; cy = sr.top + st.clientHeight / 2; }
  // 가리킨 곳은 그림 좌표로 잡는다(여백이 배율에 따라 생기거나 없어져도 그 자리가 그대로 남게, 2026-12-01)
  const r0 = c.getBoundingClientRect(), P0 = hwPad(), k0 = r0.width / (HW.w + 2 * P0) || 1;
  const gx = (cx - r0.left) / k0 - P0, gy = (cy - r0.top) / k0 - P0;
  hwZoom = Math.min(hwZoomRange()[1], Math.max(hwZoomRange()[0], z));
  drawHw();
  const r1 = c.getBoundingClientRect(), P1 = hwPad(), k1 = r1.width / (HW.w + 2 * P1) || 1;
  st.scrollLeft += r1.left + (gx + P1) * k1 - cx;
  st.scrollTop += r1.top + (gy + P1) * k1 - cy;
}
// HW 구성도·데이터 집계 포인트도 설치 위치도처럼: 휠로 확대·축소, 가운데 단추(또는 Space)를 누른 채 끌어 화면 이동(2026-11-24 사용자 요청)
$("hwStage").addEventListener("wheel", (ev) => {
  if (!HW) return;
  ev.preventDefault();
  const dy = ev.deltaMode === 1 ? ev.deltaY * 33 : ev.deltaY;
  setHwZoom(hwZoom * Math.exp(-dy * 0.0015), ev.clientX, ev.clientY);
}, { passive: false });
let hwPan = null;
$("hwStage").addEventListener("mousedown", (ev) => { if (ev.button === 1) ev.preventDefault(); });   // 브라우저의 가운데 단추 자동 스크롤을 막는다
$("hwStage").addEventListener("pointerdown", (ev) => {
  const st = $("hwStage");
  // 보기 전용 HW 작업판은 배경을 눌러 끌면 화면 이동(2026-11-27 사용자 요청: 휠 = 확대·축소, 배경 끌기 또는 휠 클릭 끌기 = 이동)
  if (!(ev.button === 1 || (ev.button === 0 && (spaceDown || hwReadOnly())))) {
    // 그림 바깥의 빈 작업판에서도 그림 위와 같이 범위 선택·선택 해제를 한다(2026-11-26 사용자 요청). 스크롤 막대는 제외한다.
    // 그림 위의 누름은 hwSvg 가 이미 처리했다. 처리 중 손잡이를 다시 그려 누른 요소가 떨어져 나가므로 contains 가 아닌 이벤트 경로로 가린다
    const r = st.getBoundingClientRect();
    if (ev.button === 0 && !ev.composedPath().includes($("hwSvg")) && ev.clientX - r.left < st.clientWidth && ev.clientY - r.top < st.clientHeight) hwPointerDown(ev);
    return;
  }
  ev.preventDefault();
  hwPan = { x: ev.clientX, y: ev.clientY, sl: st.scrollLeft, st: st.scrollTop };
  st.setPointerCapture(ev.pointerId);
  st.style.cursor = "grabbing";
});
$("hwStage").addEventListener("pointermove", (ev) => {
  if (!hwPan) return;
  const st = $("hwStage");
  st.scrollLeft = hwPan.sl - (ev.clientX - hwPan.x);
  st.scrollTop = hwPan.st - (ev.clientY - hwPan.y);
});
for (const t of ["pointerup", "pointercancel"]) $("hwStage").addEventListener(t, () => { if (hwPan) { hwPan = null; $("hwStage").style.cursor = ""; } });
$("hwRender").addEventListener("click", async () => {  // 데이터 집계 포인트 탭은 설치 위치도와 함께 만든다(설치 위치도 탭의 이미지 생성과 같다)
  const b = board;
  if (b === "collect") { openFigure("collect"); return; }
  const r = await postJson(b === "collect" ? "/api/render" : "/api/hw/render", {});
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  setStatus("그림을 만들었습니다: " + (r.files ? r.files.join(", ") : r.file));
  window.open(SB[b].img + "?t=" + Date.now(), "_blank");
});
new ResizeObserver(() => { if (sbOn()) drawHw(); }).observe($("stageWrap"));
function hwKey(ev) {                               // HW 구성도 작업판의 단축키
  if ((ev.ctrlKey || ev.metaKey) && ev.code === "KeyZ") { ev.preventDefault(); if (ev.shiftKey) hwRedo(); else hwUndo(); }
  else if ((ev.ctrlKey || ev.metaKey) && ev.code === "KeyY") { ev.preventDefault(); hwRedo(); }
  else if ((ev.ctrlKey || ev.metaKey) && ev.code === "KeyA") { ev.preventDefault(); if (!hwBuild(board)) { hwSel = HW ? HW.boxes.filter((b) => b.kind !== "slot" && b.kind !== "wire" && b.kind !== "ilink").map((b) => b.id) : []; drawHw(); } }
  else if (ev.key === "Escape") { hwArmSet(null); hwClosePop(); hwSel = []; cSel = null; cPick = []; cZone = null; drawHw(); if (cEditing()) drawColZones(); }
  else if ((ev.key === "Delete" || ev.key === "Backspace") && hwBuild(board) && hwSel.length === 1) { ev.preventDefault(); hwRemove(hwSel[0]); }
  // 방향키: 고른 상자를 1씩, Shift 와 함께 10씩 옮긴다(2026-11-30 사용자 요청: 세세한 위치는 누른 뒤 방향키로. 설치 위치도와 같다)
  else if (ARROWS[ev.key] && board === "hw" && !hwBuild(board) && !hwDrag && hwSel.length && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
    ev.preventDefault();
    const k = ev.shiftKey ? 10 : 1;
    hwNudgeBy(ARROWS[ev.key][0] * k, ARROWS[ev.key][1] * k);
  }
}
// 방향키로 옮기기: 누를 때마다 바로 보이고(손잡이를 옮긴다), 멈추고 0.35초 뒤 한 번에 저장한다(실행 취소 한 단계). 고른 상자가 바뀌면 먼저 저장한다
let hwNudge = null;
function hwNudgeBy(dx, dy) {
  const key = hwSel.join("|");
  if (hwNudge && hwNudge.key !== key) hwNudgeFlush();
  if (!hwNudge) hwNudge = { ids: [...hwSel], key, dx: 0, dy: 0, timer: null };
  const n = hwNudge;
  const wb = n.ids.length === 1 && HW.boxes.find((x) => x.id === n.ids[0]);   // 선의 꺾이는 자리는 움직이는 방향만(끌기와 같다)
  if (!(wb && wb.axis === "y")) n.dx += dx;
  if (!(wb && wb.axis === "x")) n.dy += dy;
  for (const r of $("hwSvg").querySelectorAll(".hb")) if (n.ids.includes(r.dataset.hw) || hwCarried(r.dataset.hw, n.ids)) r.setAttribute("transform", "translate(" + n.dx + " " + n.dy + ")");
  hwCloseMini();
  clearTimeout(n.timer);
  n.timer = setTimeout(hwNudgeFlush, 350);
}
async function hwNudgeFlush() {
  const n = hwNudge;
  hwNudge = null;
  if (!n) return;
  clearTimeout(n.timer);
  if (n.dx || n.dy) await saveHw(hwDragOffsets(n));
}
// ---- HW 구성도 "구성" 모드(2026-11-25 사용자 요청, docs/diagram_editor_design.md 8.2 1~4단계) ----
// 서버가 양식의 빈 자리(+ 집계 장치, + 대상 설비, + PLC, + 입력 장치, + 사무실 기기, + 상위 시스템)만큼 비운 그림과 그 자리를
// 준다(/api/hw?slots=1). 설비 목록의 신규·기존 표를 끌어 자리에 놓거나, 누른 뒤 자리를 누른다. 자리를 그냥 누르면 고르기 창이 뜬다.
// 놓인 상자를 끌어 다른 열·순서로 옮기고, 설비 목록에 놓으면 그림에서 뺀다. 고른 상자 위의 작은 도구줄로 PLC·데이터 항목 등을 고친다.
// 고치기는 서버(collection.apply_edit)가 하고, 실행 취소는 고치기 전 구성과 위치 조정을 되돌린다. 위치만 옮기는 것은 "위치 다듬기" 모드다.
function hwBuild(b) { return b === "hw" && hwMode === "build"; }
function hwImgSrc(b) { return SB[b].img + (b === "collect" ? "?items=0&" : hwBuild(b) ? "?slots=1&" : "?") + (hwFigQ(b) ? hwFigQ(b) + "&" : "") + "t=" + Date.now(); }
function setHwMode(m) {
  if (m !== "move" || hwMode === m) return;          // 구성 모드는 없다(2026-11-27)
  hwMode = m;
  try { localStorage.setItem("bpa-hw-mode", m); } catch (e) { /* 저장하지 못해도 바뀐다 */ }
  hwSel = []; hwClosePop();
  applyBoard();
  if (board === "hw") loadHw();
}
$("hwModeBuild").addEventListener("click", () => setHwMode("build"));
$("hwModeMove").addEventListener("click", () => { setHwMode("move"); notice("상자를 끌면 위치만 옮겨집니다. 구성은 바뀌지 않습니다."); });
function hwArmSet(a) {
  hwArm = a;
  if (S) for (const c of document.querySelectorAll("#eqList .chip")) markChip(c);
  for (const r of document.querySelectorAll("#eqList .compact tr.eq")) r.classList.toggle("armed", !!hwArm && hwArm.eq === r.dataset.eq);
  if (board === "hw") hwDrawSelection();
}
function hwArmToggle(a) {
  // HW 구성도 작업판에서 설비를 눌러 자리에 놓던 방식(구성 모드)은 '수정' 창 미리 보기로 옮겼다(2026-11-27)
  if (hwMode !== "build") { notice("구성과 위치는 도구 줄의 '수정'을 눌러 수정합니다. 작업판은 보기 전용입니다."); return; }
  hwArmSet(hwArm && hwArm.eq === a.eq && hwArm.kind === a.kind ? null : a);
}
function hwDrawSlot(sv, b) {
  const g = el("g", { class: "slot", "data-slot": b.id }, sv);
  el("rect", { x: b.x, y: b.y, width: b.w, height: b.h, rx: 14 }, g);
  const fs = Math.min(36, b.h * 0.4, b.w / Math.max(4, b.label.length) * 1.6);
  const t = el("text", { x: b.x + b.w / 2, y: b.y + b.h / 2, "font-size": fs, "text-anchor": "middle", "dominant-baseline": "central" }, g);
  t.textContent = b.label;
  const tip = document.createElementNS(NS, "title");
  tip.textContent = b.accept === "eq" ? "설비를 끌어 놓거나 눌러서 선택합니다" : "눌러서 넣습니다";
  g.append(tip);
}
// 구성 도우미의 대상: hwCtx 가 있으면 '수정' 창 미리 보기(상자 자리 hwCtx.geo, 구성은 저장 전 colEdit), 없으면 작업판(HW, S.collection)
let hwCtx = null;
const hwGeoNow = () => (hwCtx ? hwCtx.geo : HW);
const hwColNow = () => (hwCtx ? readColForm() : S.collection);
const hwSlot = (id) => { const G = hwGeoNow(); return G && G.boxes.find((b) => b.id === id && b.kind === "slot"); };
const hwBox = (id) => { const G = hwGeoNow(); return G && G.boxes.find((b) => b.id === id); };
function hwGroupOf(id) {                           // 상자가 속한 수집 그룹(열)
  let m = /^(?:frame:|group:)([^/#]+)/.exec(id || "");
  if (m) return m[1];
  m = /^slot:(?:target|plc):(.+)$/.exec(id || "");
  return m ? m[1] : null;
}
const hwByProcess = () => (hwCtx ? byProcess() : S.collection.columns === "process");
function hwGroup(gid) { return (hwCtx ? colEdit : S.collection).groups.find((g) => g.id === gid); }
function hwEqName(ref) { const e = S.equipment.find((x) => x.id === ref); return e ? e.name : ref; }
// 고치기 하나: 서버에 보내고, 되돌릴 수 있게 고치기 전 구성과 위치 조정을 쌓아 둔다
async function hwRun(op, msg) {
  if (hwCtx) return colApplyOp(op, msg);             // '수정' 창 미리 보기: 저장 전 구성에만
  const dlg = board === "hw" && hwInDialog() && $("colDlg").open;   // 위치 탭: 바로 저장(창에서 고친 것이 있으면 먼저 저장)
  if (dlg && colDirty() && !(await colSyncSaved())) return false;
  hwClosePop();
  const before = { __col: clone(S.collection), __off: hwOffsets(), __b: board };
  const r = await postJson("/api/collection/edit", op);
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); if (!r.offline) notice(errorText(r)); return false; }
  hwUndoStack.push(before); hwRedoStack = [];
  hwArmSet(null);
  await load(false);
  await loadHw();
  setStatus(msg || "구성을 수정했습니다");
  if (dlg) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); $("colMsg").textContent = (msg || "구성을 수정했습니다") + "(Ctrl+Z로 실행 취소)"; }
  return true;
}
// 설비(ref, kind)를 자리에 놓는다
function hwPutOn(slotId, ref, kind, s0) {
  const s = s0 || hwSlot(slotId);
  if (!s) return false;
  if (s.accept !== "eq") return false;
  const m = /^slot:(newcol|input|target|office)(?::(.*))?$/.exec(slotId);
  const name = hwEqName(ref);
  if (m[1] === "newcol") return hwRun({ op: "add_group", ref, kind, process: s.process || "" }, name + "을(를) 집계 장치로 넣었습니다");
  if (m[1] === "input") return hwRun({ op: "add_input", ref, kind, process: s.process || "" }, name + "을(를) 입력 장치로 넣었습니다");
  if (m[1] === "target") return hwRun({ op: "add_target", id: s.group, ref }, name + "을(를) 대상 설비로 넣었습니다");
  return hwRun({ op: "add_office", ref }, name + "을(를) 연결 기기로 넣었습니다");
}
// 끄는 설비를 받을 자리: 누른 곳의 자리, 열 위면 그 열의 "+ 대상 설비", 아니면 가까운 자리(그림 좌표 120 안)
function hwEqTarget(ev) {
  const t = document.elementFromPoint(ev.clientX, ev.clientY);
  if (!t || !$("hwSvg").contains(t)) return null;
  const s = t.closest("[data-slot]");
  if (s && hwSlot(s.dataset.slot).accept === "eq") return s.dataset.slot;
  const gid = hwGroupOf(t.getAttribute("data-hw") || t.getAttribute("data-parent"));
  if (gid && hwSlot("slot:target:" + gid)) return "slot:target:" + gid;
  const p = hwPoint(ev);
  let best = null, bd = 120;
  for (const b of HW.boxes) {
    if (b.kind !== "slot" || b.accept !== "eq") continue;
    const d = Math.hypot(Math.max(b.x - p.x, 0, p.x - b.x - b.w), Math.max(b.y - p.y, 0, p.y - b.y - b.h));
    if (d < bd) { bd = d; best = b.id; }
  }
  return best;
}
function hwMark(slotId, hbId) {
  for (const n of $("hwSvg").querySelectorAll(".hit, .drop")) n.classList.remove("hit", "drop");
  if (slotId) { const n = $("hwSvg").querySelector('[data-slot="' + slotId + '"]'); if (n) n.classList.add("hit"); }
  if (hbId) { const n = $("hwSvg").querySelector('.hb[data-hw="' + hbId + '"]'); if (n) n.classList.add("drop"); }
}
// 설비 목록의 신규·기존 표를 끌어 와서 놓기(HTML 끌어 놓기, 도면 배치와 같은 표)
$("hwSvg").addEventListener("dragover", (ev) => {
  if (!hwBuild(board) || !HW) return;
  ev.preventDefault();
  const s = hwEqTarget(ev);
  ev.dataTransfer.dropEffect = s ? "copy" : "none";
  hwMark(s);
});
$("hwSvg").addEventListener("dragleave", () => hwMark(null));
$("hwSvg").addEventListener("drop", (ev) => {
  if (!hwBuild(board) || !HW) return;
  ev.preventDefault();
  hwMark(null);
  let d = null;
  try { d = JSON.parse(ev.dataTransfer.getData("text/plain")); } catch (e) { return; }
  const s = d && d.eq ? hwEqTarget(ev) : null;
  if (s) hwPutOn(s, d.eq, d.kind); else notice("점선 자리에 놓으십시오.");
});
// 끌기: 조금 움직이면 끌기, 움직이지 않고 떼면 누름. Esc 로 그만둔다. 끄는 동안 작업판 위·아래 끝에서 저절로 스크롤한다
let hwMoving = false;
function hwDragStart(ev, h) {
  const sx = ev.clientX, sy = ev.clientY;
  let moved = false, ghost = null, last = null, timer = 0;
  const scroll = () => {
    if (!last) return;
    const st = $("hwStage"), r = st.getBoundingClientRect();
    const d = last.clientY < r.top + 40 ? -16 : last.clientY > r.bottom - 40 ? 16 : 0;
    if (d) { st.scrollTop += d; if (h.move) h.move(last, ghost); }
  };
  const move = (e) => {
    if (!moved && Math.hypot(e.clientX - sx, e.clientY - sy) < 5) return;
    if (!moved) {
      moved = true; hwMoving = true; hwCloseMini(); hwClosePop();
      if (h.ghost) { ghost = document.createElement("div"); ghost.id = "hwGhost"; ghost.innerHTML = h.ghost; document.body.append(ghost); }
      timer = setInterval(scroll, 30);
    }
    last = e;
    if (ghost) { ghost.style.left = e.clientX + "px"; ghost.style.top = e.clientY + "px"; }
    if (h.move) h.move(e, ghost);
  };
  const stop = (e, cancel) => {
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("keydown", key, true);
    clearInterval(timer);
    if (ghost) ghost.remove();
    hwMoving = false;
    if (cancel) { hwMark(null); $("eqList").classList.remove("dropping"); drawHw(); }
    else if (moved) { if (h.drop) h.drop(e); } else if (h.click) h.click(e);
  };
  const up = (e) => stop(e, false);
  const key = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); stop(e, true); } };   // 끌기만 그만둔다(창은 닫지 않는다)
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); window.addEventListener("keydown", key, true);
}
function hwNote(ghost, text, ok) {
  if (!ghost) return;
  let s = ghost.querySelector("small");
  if (!s) { s = document.createElement("small"); ghost.append(s); }
  s.textContent = text; ghost.classList.toggle("no", !ok);
}
const hwOverList = (e) => { const r = $("eqList").getBoundingClientRect(); return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom; };
const hwUnder = (e) => { const t = document.elementFromPoint(e.clientX, e.clientY); return t && $("hwSvg").contains(t) ? t : null; };
// 놓인 상자를 끌어 옮기기: 무엇을 끄는지(kind)에 따라 받을 곳과 할 일이 다르다
function hwStructDrop(kind, id, e) {
  const m = id.match(/\d+$/), i = m ? +m[0] : null, gid = hwGroupOf(id);
  if (hwOverList(e)) {
    const msg = "그림에서 제외했습니다";
    if (kind === "target") return { list: true, note: "그림에서 제외", msg, op: { op: "remove_target", id: gid, index: i } };
    if (kind === "office") return { list: true, note: "그림에서 제외", msg, op: { op: "remove_office", index: i } };
    if (kind === "manual") return { list: true, note: "그림에서 제외", msg, op: { op: "remove_group", id: id.slice(7) } };
    if (kind === "ginput") return { list: true, note: "그림에서 제외", msg, op: { op: "remove_group_input", id: gid, index: i } };
    return null;
  }
  const t = hwUnder(e);
  if (!t) return null;
  const hid = t.getAttribute("data-parent") || t.getAttribute("data-hw") || (t.closest("[data-slot]") || { dataset: {} }).dataset.slot;
  if (!hid) return null;
  const b = hwBox(hid), p = hwPoint(e);
  if (kind === "target") {
    const to = hwGroupOf(hid);
    if (to && to !== gid && hwGroup(to) && !hwGroup(to).manual)
      return { hb: hid.startsWith("slot:") ? null : hid, slot: hid.startsWith("slot:") ? hid : null, note: hwEqName(hwGroup(to).collector) + " 열로 옮기기", msg: "대상 설비를 다른 열로 옮겼습니다",
        op: { op: "move_target", id: gid, index: i, to } };
  }
  const k = hid.match(/^(upper|office):(\d+)$/);
  if ((kind === "upper" || kind === "office") && k && k[1] === kind && +k[2] !== i) {
    const after = p.y > b.y + b.h / 2;
    return { hb: hid, note: "순서 바꾸기", msg: "순서를 바꿨습니다", op: { op: "move_" + kind, index: i, to: +k[2] + (after ? 1 : 0) } };
  }
  if (kind === "column") {
    const to = hwGroupOf(hid), fr = to && hwBox("frame:" + to);
    if (to && to !== gid && fr && hwGroup(to) && !hwGroup(to).manual) {
      const left = p.x < fr.x + fr.w / 2;
      return { hb: "frame:" + to, note: (left ? "이 열 앞으로" : "이 열 뒤로"), msg: "열 순서를 바꿨습니다", op: Object.assign({ op: "move_group", id: gid }, left ? { before: to } : { after: to }) };
    }
  }
  return null;
}
let hwMissTold = false;
function hwBuildDown(ev) {
  hwClosePop();
  const t = ev.target, slotEl = t.closest && t.closest("[data-slot]");
  if (slotEl) { const sid = slotEl.dataset.slot; hwDragStart(ev, { click: () => hwSlotClick(sid, slotEl.getBoundingClientRect()) }); return; }
  let id = t.getAttribute && t.getAttribute("data-hw");
  if (!id) { hwSel = []; drawHw(); return; }
  const parent = t.getAttribute("data-parent");
  const now = Date.now();
  if (/^upper:\d+$/.test(id) && hwLastDown && hwLastDown.id === id && now - hwLastDown.t < 450) { hwLastDown = null; openUpper(+id.split(":")[1]); return; }
  hwLastDown = { id, t: now };
  if (parent && /#text$/.test(id) && (/\/collector$/.test(parent) || /^manual:/.test(parent))) {   // 데이터 항목 글자: 눌러서 고친다
    hwDragStart(ev, { click: () => { hwSel = [parent]; drawHw(); hwEditData(parent, t.getBoundingClientRect()); } });
    return;
  }
  if (parent) id = parent;
  if (/^link:/.test(id)) { hwDragStart(ev, { click: () => { hwSel = [id]; drawHw(); hwEditLink(id, t.getBoundingClientRect()); } }); return; }
  const gid = hwGroupOf(id);
  if (hwArm && gid && hwSlot("slot:target:" + gid)) { hwPutOn("slot:target:" + gid, hwArm.eq, hwArm.kind); return; }
  const kind = /\/target:\d+$/.test(id) ? "target" : /^office:\d+$/.test(id) ? "office" : /^upper:\d+$/.test(id) ? "upper"
    : /^manual:/.test(id) ? "manual" : /\/input:\d+$/.test(id) ? "ginput" : gid && !hwByProcess() && /^(frame:|group:[^/]+\/(collector|plc))/.test(id) ? "column" : null;
  const b = hwBox(id);
  hwDragStart(ev, {
    ghost: "<b>" + (b ? b.label : "").replace(/[<&]/g, "") + "</b>",
    move: (e, ghost) => {
      if (!kind) { hwNote(ghost, "위치만 옮기려면 '위치 다듬기'", false); return; }
      const d = hwStructDrop(kind, id, e);
      hwMark(d && d.slot, d && d.hb);
      $("eqList").classList.toggle("dropping", !!(d && d.list));
      hwNote(ghost, d ? d.note : kind === "target" || kind === "office" || kind === "manual" || kind === "ginput" ? "다른 자리나 설비 목록으로" : "같은 종류 위로 끌어 순서를 바꿉니다", !!d);
    },
    drop: (e) => {
      $("eqList").classList.remove("dropping");
      const d = kind && hwStructDrop(kind, id, e);
      hwMark(null);
      if (d) { hwRun(d.op, d.msg); return; }
      if (!hwMissTold) { hwMissTold = true; notice("구성 모드에서는 위치가 바뀌지 않습니다. 위치만 옮기려면 '위치 다듬기'를 누르십시오."); }
      drawHw();
    },
    click: () => {
      // 고른 대상 설비를 한 번 더 누르면 수량 고르기를 연다(2026-11-26 사용자 요청: 다시 누르면 수량 수정)
      const again = hwSel.length === 1 && hwSel[0] === id && /\/target:\d+$/.test(id);
      hwSel = [id]; drawHw();
      if (again) { const b = [...document.querySelectorAll("#hwMini button")].find((x) => x.textContent.startsWith("수량")); if (b) b.click(); }
    },
  });
}
// 자리를 눌렀을 때: 고른 설비가 있으면 놓고, 없으면 고르기 창
async function hwSlotClick(sid, rect, s0) {           // s0: 빈 자리 상자 없이 부를 때의 자리 값(위치 탭 도구줄의 추가)
  const s = s0 || hwSlot(sid);
  if (!s) return;
  if (sid.startsWith("slot:plc:")) { hwRun({ op: "set_plc", id: s.group, on: true }, "PLC를 추가했습니다"); return; }
  if (sid === "slot:upper") {
    const v = await hwPickText(rect, "상위 시스템 추가", CHIPS.colUpper.filter((n) => !hwColNow().upper.includes(n)), "", "직접 입력 (예: SCADA)");
    if (v) hwRun({ op: "add_upper", name: v, index: 0 }, v + "을(를) 맨 위에 넣었습니다");
    return;
  }
  if (hwArm) { hwPutOn(sid, hwArm.eq, hwArm.kind, s0); return; }
  const k = sid.split(":")[1];
  const hwOnly = k === "newcol" || k === "input";            // 집계 장치·입력 장치는 기준정보 H/W 설비만
  const skip = k === "target" ? hwGroup(s.group).targets.concat(hwGroup(s.group).collector) : k === "office" ? hwColNow().office : [];
  const items = S.equipment.filter((e) => !(hwOnly && e.nw) && !skip.includes(e.id))
    .map((e) => ({ value: e.id, label: e.name, img: e.has_image ? imgUrl["eq/" + e.id] : null, note: (e.qty_new ? "신규 " + e.qty_new : "기존 " + e.qty_existing) + "대" }));
  if (k === "office") for (const f of OFFICE_FREE) if (!skip.includes(f) && !items.some((x) => x.label === f)) items.push({ value: f, label: f, note: "기준정보 밖" });
  const title = { newcol: "집계 장치 선택", input: "입력 장치 선택", target: "대상 설비 선택", office: "연결 기기 선택" }[k];
  const v = await hwPickList(rect, title, items, hwOnly ? "" : "기준정보에 없는 기기 직접 입력");
  if (v) hwPutOn(sid, v, undefined, s0);
}
async function hwEditData(id, rect) {
  const gid = id.startsWith("manual:") ? id.slice(7) : hwGroupOf(id), g = hwGroup(gid);
  if (!g) return;
  const v = await hwPickLines(rect, "데이터 항목 · " + hwEqName(g.collector), g.data);
  if (v) hwRun({ op: "set_data", id: gid, lines: v }, "데이터 항목을 수정했습니다");
}
async function hwEditLink(id, rect) {
  const C = hwColNow(), up = id === "link:upper", cur = up ? C.upper_link : C.office_link;
  const v = await hwPickText(rect, up ? "집계 선 표기" : "연결 기기 선 표기", (up ? COMBO.colUpperLink : COMBO.colOfficeLink).concat(["MQTT", "Modbus TCP", "Ethernet"]).filter((x, i, a) => x && a.indexOf(x) === i), cur, "직접 입력");
  if (v != null) hwRun({ op: "set_link", which: up ? "upper" : "office", text: v }, "선 표기를 수정했습니다");
}
async function hwEditPort(gid, rect) {
  const g = hwGroup(gid);
  const v = await hwPickText(rect, "집계 장치와 PLC 사이 통신 방식", COMBO.cgPort.filter(Boolean), g.port, "직접 입력");
  if (v != null) hwRun({ op: "set_port", id: gid, text: v }, "통신 방식을 수정했습니다");
}
function hwRemove(id) {                            // 고른 상자를 그림에서 뺀다(Delete, 도구줄의 빼기)
  const gid = hwGroupOf(id), m = id.match(/\d+$/);
  if (/^ilink:\d+$/.test(id)) { hwSel = []; return hwRun({ op: "remove_inner_link", index: +m[0] }, "선을 삭제했습니다"); }   // 요소 잇는 선(2026-12-02)
  if (/\/target:\d+$/.test(id)) return hwRun({ op: "remove_target", id: gid, index: +m[0] }, "대상 설비를 제외했습니다");
  if (/\/input:\d+$/.test(id)) return hwRun({ op: "remove_group_input", id: gid, index: +m[0] }, "입력 장치를 제외했습니다");
  if (/^office:\d+$/.test(id)) return hwRun({ op: "remove_office", index: +m[0] }, "연결 기기를 제외했습니다");
  if (/^upper:\d+$/.test(id)) return hwRun({ op: "remove_upper", index: +m[0] }, "상위 시스템을 제외했습니다");
  if (/^manual:/.test(id)) return hwRun({ op: "remove_group", id: id.slice(7) }, "입력 장치를 삭제했습니다");
  if (/\/plc$/.test(id)) return hwRun({ op: "set_plc", id: gid, on: false }, "PLC를 제외했습니다");
  if (gid && hwGroup(gid) && confirm(hwEqName(hwGroup(gid).collector) + " 열을 그림에서 삭제하시겠습니까? 실행 취소할 수 있습니다."))
    return hwRun({ op: "remove_group", id: gid }, "열을 삭제했습니다");
}
