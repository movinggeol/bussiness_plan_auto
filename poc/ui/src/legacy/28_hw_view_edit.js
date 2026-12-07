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
// 자동 구성: 넣을 설비를 체크 목록으로 골라 다시 구성한다(2026-12-02 사용자 결정 가안: 전에는 모든 대상 설비를 넣어 일부만 쓰려면 하나씩 빼야
// 했고, 누르면 확인 뒤 저장된 표준연계를 바로 지웠다). 고른 값은 미리 보기에만 반영되고 '저장'해야 저장된다
$("stdAuto").addEventListener("click", async () => {
  const s = await api("/api/std", undefined, true);
  if (!s.ok) { $("stdMsg").textContent = s.offline ? OFFLINE : errorText(s); return; }
  const picked = await stdAutoPick($("stdAuto").getBoundingClientRect(), s.choices || []);
  if (picked == null) return;
  stdDraft = { chain: clone(s.auto.chain), targets: picked };
  stdAutoVal = s.auto;
  $("stdState").textContent = "자동 구성(저장하면 이 값으로 고정합니다)";
  drawStd(); stdPreview(0);
  $("stdMsg").textContent = "고른 설비 " + picked.length + "개로 다시 구성했습니다. 저장해야 반영됩니다.";
});
async function stdTryClose() {
  if (stdDraft && JSON.stringify(stdDraft) !== stdBase && !await ask("저장하지 않은 변경이 있습니다. 닫으시겠습니까?")) return;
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
  for (const u of col.upper_lines || []) if (u.to === old) u.to = name;   // 상위 시스템 사이 선의 모양(2026-12-07)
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
    const res = await fetch(upPicUrl(old), { headers: viewHeaders() });      // 올려 둔 사진을 새 명칭으로 옮긴다(옛 명칭의 사진은 남는다)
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
  // '수정' 창의 위치 다듬기에서 상위 상자를 두 번 눌러 고친 경우: 창의 구성은 저장한 구성과 같으므로(위치 다듬기 조건) 새 값으로 맞춘다.
  // 맞추지 않으면 창의 옛 이름이 "저장" 때 되돌려 적힌다. 그림을 받기 전에 맞춘다(hwRun 과 같은 까닭, 2026-12-04)
  if ($("colDlg").open && hwInDialog()) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); }
  if (sbOn()) await loadHw();
  setStatus("상위 시스템을 수정했습니다");
});
fileDrop($("upDlg"), $("upFile").accept, (f) => pickFile($("upFile"), f, true), (m) => { $("upMsg").textContent = m; });
// 실행 취소 한 단계: 상자 위치 조정({식별자: {dx, dy}}) 또는 데이터 집계 포인트 탭에서 옮긴 설비 배치({__items})
async function hwStep(from, to) {
  if (!from.length) return;
  const o = from.pop();
  if (o.__canvas !== undefined && !o.__col) { await hwCanvasStep(o, from, to); return; }   // '수정2' 배치(33_hw_canvas.js)
  if (o.__col || o.__items) {                        // 구성(__col, 그때의 위치 조정 __off)과 도면 배치(__items)를 함께 되돌린다
    const cur = { __b: o.__b };
    if (o.__col) {
      cur.__col = clone(S.collection); cur.__off = hwOffsets();
      const col = clone(o.__col);
      delete col.pictures; delete col.headings; delete col.renamed;    // 그림·제목·표기 통일은 파일의 값을 그대로 둔다
      const r = await postJson("/api/collection", col);
      if (!r.ok) { from.push(o); setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
      if ("__canvas" in o) { cur.__canvas = HW && HW.canvas; await hwCanvasPost({ do: "set", canvas: o.__canvas }); }   // '수정2': 그때의 배치
      else await postJson(SB[o.__b || "hw"].save, { boxes: o.__off });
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
    if (o.__col && $("colDlg").open && hwInDialog()) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); }   // 창의 구성도 되돌린 값으로(그림을 받기 전에, hwRun 과 같은 까닭)
    await loadHw();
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
  window.open(viewUrl(SB[b].img + "?t=" + Date.now()), "_blank");
});
new ResizeObserver(() => { if (sbOn()) drawHw(); }).observe($("stageWrap"));
function hwKey(ev) {                               // HW 구성도 작업판의 단축키
  if ((ev.ctrlKey || ev.metaKey) && ev.code === "KeyZ") { ev.preventDefault(); if (ev.shiftKey) hwRedo(); else hwUndo(); }
  else if ((ev.ctrlKey || ev.metaKey) && ev.code === "KeyY") { ev.preventDefault(); hwRedo(); }
  else if ((ev.ctrlKey || ev.metaKey) && ev.code === "KeyA") { ev.preventDefault(); hwSel = HW ? HW.boxes.filter((b) => b.kind !== "slot" && b.kind !== "wire" && b.kind !== "ilink").map((b) => b.id) : []; drawHw(); }
  // 고른 상자를 한 번에 삭제(2026-12-02 사용자 점검: Delete 가 듣지 않았고 하나씩만 지웠다). 실행 취소 한 번으로 되돌린다(33_hw_canvas.js)
  else if ((ev.key === "Delete" || ev.key === "Backspace") && board === "hw" && hwInDialog() && $("colDlg").open && hwSel.length && !hwDrag) { ev.preventDefault(); hwRemoveMany(hwSel); }
  else if (ev.key === "Escape") { hwArmSet(null); hwClosePop(); hwSel = []; cSel = null; cPick = []; cZone = null; drawHw(); if (cEditing()) drawColZones(); }
  // 끄는 중의 방향키(2026-12-04 사용자 요청: 마우스로 들고 있어도 방향키로 딸깍딸깍·꾹 누른 만큼 옮긴다). 1씩, Shift 와 함께 10씩. 놓으면 끈 거리와 함께 저장한다
  else if (ARROWS[ev.key] && board === "hw" && hwDrag && hwDrag.type === "move" && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
    ev.preventDefault();
    const k = ev.shiftKey ? 10 : 1;
    hwDrag.kx = (hwDrag.kx || 0) + ARROWS[ev.key][0] * k; hwDrag.ky = (hwDrag.ky || 0) + ARROWS[ev.key][1] * k;
    hwDrag.raw = hwDrag.raw || [0, 0];
    hwMoveTo(hwDrag);
  }
  // 방향키: 고른 상자를 1씩, Shift 와 함께 10씩 옮긴다(2026-11-30 사용자 요청: 세세한 위치는 누른 뒤 방향키로. 설치 위치도와 같다)
  else if (ARROWS[ev.key] && board === "hw" && !hwDrag && hwSel.length && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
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
// ---- 구성 고치기 도우미('수정' 창 도구줄이 쓴다) ----
// 서버(collection.apply_edit)가 고치고, 실행 취소는 고치기 전 구성과 위치 조정을 되돌린다. 작업판에서 빈 자리에 설비를 놓고 끌어 구성을
// 바꾸던 옛 '구성' 모드(2026-11-25)는 2026-11-27 부터 늘 꺼져 있어 2026-12-02 전사 점검 4단계에서 지웠다
function hwImgSrc(b) { return viewUrl(SB[b].img + (b === "collect" ? "?items=0&" : "?") + (hwFigQ(b) ? hwFigQ(b) + "&" : "") + (b === "hw" && hwViewQ() ? hwViewQ() + "&" : "") + "t=" + Date.now()); }
function hwArmSet(a) {
  hwArm = a;
  if (S) for (const c of document.querySelectorAll("#eqList .chip")) markChip(c);
  for (const r of document.querySelectorAll("#eqList .compact tr.eq")) r.classList.toggle("armed", !!hwArm && hwArm.eq === r.dataset.eq);
  if (board === "hw") hwDrawSelection();
}
// 구성 도우미의 대상은 작업판(HW, S.collection)이다. '수정' 창 미리 보기에서 상자를 눌러 고치던 hwCtx(colDrawEdit)는 부르는 곳이 없어
// 2026-12-02 전사 점검 4단계에서 지웠다(위치 탭이 작업판 그림을 창 안으로 옮겨 와 고친다)
const hwSlot = (id) => HW && HW.boxes.find((b) => b.id === id && b.kind === "slot");
const hwBox = (id) => HW && HW.boxes.find((b) => b.id === id);
function hwGroupOf(id) {                           // 상자가 속한 수집 그룹(열)
  let m = /^(?:frame:|group:)([^/#]+)/.exec(id || "");
  if (m) return m[1];
  m = /^slot:(?:target|plc):(.+)$/.exec(id || "");
  return m ? m[1] : null;
}
function hwGroup(gid) { return S.collection.groups.find((g) => g.id === gid); }
const hwEqName = (ref) => eqName(ref);           // 21 의 eqName 과 같다(2026-12-02 전사 점검: 본문이 같은 함수가 둘이었다)
// 고치기 하나: 서버에 보내고, 되돌릴 수 있게 고치기 전 구성과 위치 조정을 쌓아 둔다
async function hwRun(op, msg) {
  const dlg = board === "hw" && hwInDialog() && $("colDlg").open;   // 위치 탭: 바로 저장(창에서 고친 것이 있으면 먼저 저장)
  if (dlg && colDirty() && !(await colSyncSaved())) return false;
  hwClosePop();
  const before = { __col: clone(S.collection), __off: hwOffsets(), __b: board, ...(hwCanvasOn() && HW && HW.canvas ? { __canvas: HW.canvas } : {}) };
  const r = await postJson("/api/collection/edit", op);
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); if (!r.offline) notice(errorText(r)); return false; }
  hwUndoStack.push(before); hwRedoStack = [];
  hwArmSet(null);
  await load(false);
  // 창의 구성은 그림을 받기 전에 맞춘다(2026-12-04: 그림을 받는 동안 다른 고치기를 누르면 창의 옛 구성이 먼저 저장되어(colSyncSaved)
  // 방금 이은 지시선이 지워졌다. 좌표 배치는 그림 받기가 더 걸려 잘 드러났다)
  if (dlg) { colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection))); $("colMsg").textContent = (msg || "구성을 수정했습니다") + "(Ctrl+Z로 실행 취소)"; }
  await loadHw();
  setStatus(msg || "구성을 수정했습니다");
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
let hwMoving = false;                              // 상자를 끄는 중(옛 '구성' 모드의 끌기만 켰다. 지금은 늘 거짓, 29 의 도구줄 조건이 본다)
// 자리를 눌렀을 때: 고른 설비가 있으면 놓고, 없으면 고르기 창
async function hwSlotClick(sid, rect, s0) {           // s0: 빈 자리 상자 없이 부를 때의 자리 값(위치 탭 도구줄의 추가)
  const s = s0 || hwSlot(sid);
  if (!s) return;
  if (sid.startsWith("slot:plc:")) { hwRun({ op: "set_plc", id: s.group, on: true }, "PLC를 추가했습니다"); return; }
  if (sid === "slot:upper") {
    const v = await hwPickText(rect, "상위 시스템 추가", CHIPS.colUpper.filter((n) => !S.collection.upper.includes(n)), "", "직접 입력 (예: SCADA)");
    if (v) hwRun({ op: "add_upper", name: v, index: 0 }, v + "을(를) 맨 위에 넣었습니다");
    return;
  }
  if (hwArm) { hwPutOn(sid, hwArm.eq, hwArm.kind, s0); return; }
  const k = sid.split(":")[1];
  const hwOnly = k === "newcol" || k === "input";            // 집계 장치·입력 장치는 기준정보 H/W 설비만
  // 연결 기기는 같은 기기를 여러 번 놓을 수 있어 이미 놓은 것도 목록에 둔다(2026-12-04. 남은 대수가 없으면 서버가 까닭을 알린다)
  const skip = k === "target" ? hwGroup(s.group).targets.concat(hwGroup(s.group).collector) : [];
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
  const v = await hwPickLines(rect, "데이터 항목 · " + groupName(g), g.data);
  if (v) hwRun({ op: "set_data", id: gid, lines: v }, "데이터 항목을 수정했습니다");
}
async function hwEditLink(id, rect) {
  const C = S.collection, up = id === "link:upper", cur = up ? C.upper_link : C.office_link;
  const v = await hwPickText(rect, up ? "집계 선 표기" : "연결 기기 선 표기", (up ? COMBO.colUpperLink : COMBO.colOfficeLink).concat(["MQTT", "Modbus TCP", "Ethernet"]).filter((x, i, a) => x && a.indexOf(x) === i), cur, "직접 입력");
  if (v != null) hwRun({ op: "set_link", which: up ? "upper" : "office", text: v }, "선 표기를 수정했습니다");
}
async function hwEditPort(gid, rect) {
  const g = hwGroup(gid);
  const v = await hwPickText(rect, "집계 장치와 PLC 사이 통신 방식", COMBO.cgPort.filter(Boolean), g.port, "직접 입력");
  if (v != null) hwRun({ op: "set_port", id: gid, text: v }, "통신 방식을 수정했습니다");
}
async function hwRemove(id) {                            // 고른 상자를 그림에서 뺀다(Delete, 도구줄의 빼기)
  const gid = hwGroupOf(id), m = id.match(/\d+$/);
  if (/^ilink:\d+$/.test(id)) { hwSel = []; return hwRun({ op: "remove_inner_link", index: +m[0] }, "선을 삭제했습니다"); }   // 요소 잇는 선(2026-12-02)
  if (/^uline:\d+$/.test(id)) { hwSel = []; return hwRun({ op: "set_upper_line", fig: HW.mode, index: +m[0], hide: true }, "선을 숨겼습니다"); }   // 상위 시스템 사이 기본 선은 숨긴다(2026-12-07)
  if (/\/target:\d+$/.test(id)) return hwRun({ op: "remove_target", id: gid, index: +m[0] }, "대상 설비를 제외했습니다");
  if (/\/input:\d+$/.test(id)) return hwRun({ op: "remove_group_input", id: gid, index: +m[0] }, "입력 장치를 제외했습니다");
  if (/^office:\d+$/.test(id)) return hwRun({ op: "remove_office", index: +m[0] }, "연결 기기를 제외했습니다");
  if (/^upper:\d+$/.test(id)) return hwRun({ op: "remove_upper", index: +m[0] }, "상위 시스템을 제외했습니다");
  if (/^manual:/.test(id)) return hwRun({ op: "remove_group", id: id.slice(7) }, "입력 장치를 삭제했습니다");
  if (/\/plc$/.test(id)) return hwRun({ op: "set_plc", id: gid, on: false }, "PLC를 제외했습니다");
  if (gid && hwGroup(gid) && await ask(groupName(hwGroup(gid)) + " 열을 그림에서 삭제하시겠습니까? 실행 취소할 수 있습니다."))
    return hwRun({ op: "remove_group", id: gid }, "열을 삭제했습니다");
}
// 표준연계 자동 구성의 설비 체크 목록(2026-12-02 사용자 결정 가안: 자동 구성이 모든 대상 설비를 넣어 일부만 쓰려면 하나씩 빼야 했다).
// choices: 서버의 target_choices({ref, name, groups, on}). 고른 설비의 ref 목록(목록 순서), 취소하면 null
async function stdAutoPick(rect, choices) {
  return hwPop(rect, (box, close) => {
    box.classList.add("wide");
    box.innerHTML = "<h4>자동 구성에 넣을 설비</h4><p class=\"sub\">고른 설비로 표준연계를 다시 구성합니다. 저장해야 반영됩니다.</p><ul>"
      + choices.map((c, i) => "<li><input type=\"checkbox\" id=\"stdPick" + i + "\"" + (c.on ? " checked" : "") + "><label for=\"stdPick" + i + "\">"
        + hwEsc(c.name) + "</label><small>" + hwEsc(c.groups.join(", ")) + "</small></li>").join("")
      + "</ul><div class=\"foot\"><button type=\"button\" data-k=\"all\">모두 선택</button><button type=\"button\" data-k=\"none\">모두 해제</button>"
      + "<button type=\"button\" data-k=\"cancel\">취소</button><button type=\"button\" class=\"primary\" data-k=\"ok\">확인</button></div>";
    const ticks = [...box.querySelectorAll("input[type=checkbox]")];
    for (const li of box.querySelectorAll("li")) li.addEventListener("click", (e) => { if (e.target.tagName !== "INPUT" && e.target.tagName !== "LABEL") li.querySelector("input").click(); });
    box.querySelector('[data-k="all"]').addEventListener("click", () => ticks.forEach((x) => { x.checked = true; }));
    box.querySelector('[data-k="none"]').addEventListener("click", () => ticks.forEach((x) => { x.checked = false; }));
    box.querySelector('[data-k="cancel"]').addEventListener("click", () => close(null));
    box.querySelector('[data-k="ok"]').addEventListener("click", () => close(choices.filter((_, i) => ticks[i].checked).map((c) => c.ref)));
  });
}
