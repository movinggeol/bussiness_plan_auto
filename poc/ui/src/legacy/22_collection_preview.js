// 창의 두 모양(2026-11-24 사용자 요청): 데이터 집계 포인트 탭에서 열면 2.7.1 칸이, HW 구성도에서 열면 2.1 그림에 쓰는 칸만 보인다
// (2026-11-25 사용자 요청: 연결·표준 연계는 2.7.1 쪽, 데이터 유형·수집 주기는 어느 그림에도 쓰지 않아 숨긴다). 두 모양은 같은 자료
// (collection.json)를 고친다. 숨긴 칸의 값은 지우지 않고 그대로 저장한다. 칸마다 보이는 조건은 COL_FIELDS, 설계는 docs/collection.md.
let colMode = "hw";
const byProcess = () => $("colColumns").value === "process";   // 고치는 그림(= 사업계획서에 넣는 그림)이 공정별 그림인가
const COL_FIELDS = {                                 // 칸 식별자: (hw 모양인가) => 보이는가. 여기 없는 칸은 두 모양 모두 보인다
  colPerRow: (hw) => hw, colColumns: (hw) => hw,
  cgLink: (hw) => !hw,                              // HW 구성도는 연결(유선·무선)을 그리지 않는다
  cgProcess: (hw) => hw && byProcess(), cgLocation: (hw) => hw && byProcess(),   // 공정별 열의 제목과 설치 위치
  cgPlc: (hw) => hw,
  cgPort: (hw) => hw && $("cgPlc").checked, cgPortDown: (hw) => hw && $("cgPlc").checked,   // PLC 위·아래 선의 글자
  // 입력 장치 칸은 보이지 않는다(2026-12-01 사용자 지시: 대상 설비 칸이 대신한다). 저장된 입력 장치는 숨긴 칸에 그대로 남아 저장 때 함께 보낸다
  cgInputs: () => false, cgData: (hw) => hw,
  // 2.8 표준연계 그림·게이트웨이 점검에 쓴다. 2026-11-26 부터 데이터 집계 포인트 모양에는 수집 그룹이 없으므로 HW 구성도 모양에서 고른다
  cgStandard: () => true,
  cgType: () => false, cgCycle: () => false,
};
function applyColFields() {
  const hw = colMode !== "collect";
  // 라인 묶음 칸은 보이지 않는다(2026-11-30 사용자 지시: "라인 추가 같은 것은 만들지 말고 지워라". 여러 그룹을 큰 틀 하나로 합치는 것은
  // 구성 탭에서 그룹 틀을 골라 "한 틀로 묶기"·"모든 그룹 한 틀로"로 한다). 저장된 라인 묶음(이름 띠)은 그대로 그린다
  $("colLineBox").hidden = true;
  $("colProcEdit").hidden = !hw;                     // 공정 목록을 고치는 단추(2026-12-01 작업판의 "공정" 단추를 옮겨 와 그룹별 그림에서도 보인다)
  for (const [id, show] of Object.entries(COL_FIELDS)) {   // 칸과 그 앞의 이름표(격자의 한 쌍)를 함께 숨긴다
    const cell = $(id) && $(id).closest(".cgrid > *");
    if (!cell) continue;
    cell.hidden = !show(hw);
    if (cell.previousElementSibling) cell.previousElementSibling.hidden = !show(hw);
  }
}
$("colColumns").addEventListener("change", () => {    // 고칠 그림을 바꾼다: 그 그림의 칸 수·공간·위치(작업판 그림)로
  colPerRowShow();
  applyColFields(); drawSpaceChips(); drawColGroups();
  hwFig = $("colColumns").value;
  // 위치 탭에서 바꾸면 바로 저장하고 그 그림의 위치를 다듬는다(자동 동기화). 구성 탭은 저장 전 미리 보기
  if (colMode !== "collect") { if (hwInDialog()) loadHw(); setColTab(colTab, colTab === "move"); }
});
// 한 줄 칸 수는 그림마다 따로(per_row: 그룹별, process_per_row: 공정별). 칸 값은 colEdit 에 바로 적는다
function colPerRowShow() {
  const v = colEdit[byProcess() ? "process_per_row" : "per_row"]; $("colPerRow").value = v ? String(v) : "";
  $("colBand").value = colEdit.process_band === false ? "off" : "";
  $("colRowLink").value = colEdit[byProcess() ? "process_row_link" : "row_link"] || "";
  $("colFlow").value = colEdit.process_flow ? "on" : "";
}
$("colFlow").addEventListener("change", () => {
  if ($("colFlow").value) colEdit.process_flow = true; else delete colEdit.process_flow;
  previewSoon();
});
$("colRowLink").addEventListener("change", () => {   // 그림마다 따로(row_link: 그룹별, process_row_link: 공정별)
  const k = byProcess() ? "process_row_link" : "row_link";
  if ($("colRowLink").value) colEdit[k] = $("colRowLink").value; else delete colEdit[k];
  previewSoon();
});
// 공정명 띠 숨기기(2026-11-30, Figma (주)풀잎라인_v5.0 2.1 은 띠 없이 틀만). 공정별 그림에만 쓴다
$("colBand").addEventListener("change", () => {
  if ($("colBand").value === "off") colEdit.process_band = false; else delete colEdit.process_band;
  previewSoon();
});
$("colPerRow").addEventListener("change", () => {
  const k = byProcess() ? "process_per_row" : "per_row";
  if ($("colPerRow").value) colEdit[k] = +$("colPerRow").value; else delete colEdit[k];
});
// 공정별 그림의 공간: 수집 그룹이 쓰는 공정(고객사 공정 목록 순서). collection.space_list 와 같다
// (2026-12-01 사용자 결정: 그룹 추가에서 공정을 고르므로 공간을 따로 고르지 않는다. 전에는 '공정 공간' 칸에서 골랐다)
function colSpaces() {
  const used = new Set(colEdit.groups.map((g) => g.process));
  return (S.processes || []).filter((p) => used.has(p));
}
function drawSpaceChips() {                          // 공정별 그림의 칸(공정명 띠)만 보이고 숨긴다
  for (const e of document.querySelectorAll("#colSecCols .spaceRow")) e.hidden = colMode === "collect" || !byProcess();
}
$("cgPlc").addEventListener("change", applyColFields);
function applyColMode() {
  const collect = colMode === "collect";
  // 창 이름은 여는 작업판마다 따로 붙인다(2026-11-27 사용자 요청: 둘 다 '수정'이지만 같은 창이 아니다)
  $("colTitle").textContent = collect ? "데이터 집계 포인트 수정" : "HW 구성도 수정";
  $("colIntro").textContent = collect ? "집계 포인트를 이을 상위 시스템과 선 표기를 정합니다. 집계 포인트와 위치는 오른쪽 도면에서 수정하면 바로 저장됩니다(Ctrl+Z로 실행 취소)."
    : "집계 장치 1대와 그 장치가 모으는 설비·데이터를 \"수집 그룹\"으로 정합니다. HW 구성도는 이 값으로 그려집니다.";
  // 데이터 집계 포인트 모양(2026-11-26 사용자 요청: 집계 원 만드는 방식이 너무 복잡하다): 수집 그룹·사무실 기기 칸 대신 집계 원 목록을 둔다.
  // 오른쪽 도면(작업판 그림을 창 안으로 옮겨 온 것)에서 설비를 눌러 고른 뒤 "포인트 만들기"로 만든다(cApply, collect_diagram.zone_areas). 수집 그룹은 2.1 쪽에서 고친다
  $("colZoneBox").hidden = !collect;
  for (const id of ["colSecOffice", "colSecCols"]) $(id).hidden = collect;   // 연결 기기·열 구성 묶음은 2.1 에만 쓴다(2026-11-27 묶음 배치)
  for (const id of ["colGroupsHead", "colGroups", "colGroupRow"]) $(id).hidden = collect;
  if (collect) cgShow(false);
  // 연결 기기(이전 사무실 기기)는 2.1 의 오른쪽 열. 집계 원은 도면의 설비를 직접 고른다. 연결 기기 묶음(colSecOffice)째 위에서 숨긴다
}
function openCollection() {
  if (!$("colDlg").open) colTakeSnap();              // 열었을 때 상태(수정 전·후 비교, 2026-12-02)
  colMode = board === "collect" ? "collect" : "hw";
  applyColMode();
  colPins = {}; cgPick = null;
  hwCtx = null; colUndo = []; hwCloseMini();
  hwFig = colMode === "collect" ? null : (S.collection.columns === "process" ? "process" : "group");   // 처음 고칠 그림: 문서에 넣는 그림
  colZoom = 1;                                       // 창을 열면 그림 전체가 보이는 크기(그림을 받으면 applyColZoom)
  setColForm(JSON.parse(JSON.stringify(S.collection)));
  cgShow(false);
  $("colMsg").textContent = "";
  drawColPics();
  cPick = []; cZone = null;                          // 집계 원(데이터 집계 포인트 수정): 고르기를 비우고 시작한다
  const docSel = $("colImportDoc");                   // 가져올 사업계획서 버전(최근 것부터)
  docSel.innerHTML = "";
  for (const p of readyPlans().slice().reverse()) docSel.add(new Option(p.version, p.id));
  $("colImport").disabled = !docSel.options.length;
  if (!$("colDlg").open) $("colDlg").showModal();
  setColTab("move");                                 // 처음에는 위치 다듬기(작업판과 같은 깨끗한 그림). 데이터 집계 포인트는 탭 없이 이 화면
}
$("colBtn").addEventListener("click", openCollection);
$("stdBtn").addEventListener("click", () => openStd());
// 구성 값을 창에 채운다(창을 열 때, 미리 보기에서 고친 뒤, 실행 취소). 그룹 카드와 미리 보기도 다시 그린다
function setColForm(col) {
  colEdit = col;
  delete colEdit.pictures; delete colEdit.headings;   // 창에서 고치지 않는 값은 보내지 않는다(서버가 파일의 값을 유지한다)
  $("colUpper").value = colEdit.upper.join(", ");
  $("colUpperLink").value = colEdit.upper_link;
  $("colOfficeLink").value = colEdit.office_link;
  tickList($("colOffice"), colEdit.office.map(masterRef).filter(Boolean));
  colOfficeOrder = colEdit.office.map((t) => masterRef(t) || t);   // 저장된 순서(그림 오른쪽 열의 위에서 아래)
  $("colOfficeFree").value = colEdit.office.filter((t) => !masterRef(t)).join(", ");
  colEdit.lines = colEdit.lines || [];
  drawLines();
  syncFields();
  $("colColumns").value = hwFig || (colEdit.columns === "process" ? "process" : "group");   // 고치는 그림(창을 열면 문서에 넣는 그림)
  colPerRowShow();
  applyColFields();
  drawSpaceChips();
  $("colUndo").disabled = !colUndo.length;
  drawColGroups();
}
// ---- 미리 보기에서 구성 고치기(2026-11-27 사용자 요청: 작업판의 '구성' 기능과 모습을 '수정' 창의 미리 보기로 옮긴다) ----
// 미리 보기에 양식의 빈 자리(+ 집계 장치, + 대상 설비, + PLC, + 입력 장치, + 연결 기기, + 상위 시스템)와 누를 수 있는 상자를 겹친다.
// 빈 자리를 누르면 고르기 창, 상자를 누르면 작은 도구줄(작업판 구성 모드와 같은 단추). 고치기는 저장 전 구성(colEdit)에만
// 적용하고(/api/collection/draft, collection.apply_edit) "저장"을 눌러야 파일에 적는다. 그룹 칸을 고치는 동안에는 쓰지 않는다
let colUndo = [];
async function colApplyOp(op, msg) {
  hwClosePop(); hwCloseMini();
  const cur = readColForm();
  const r = await postJson("/api/collection/draft", { collection: cur, op });
  if (!r.ok) { $("colMsg").textContent = errorText(r); return false; }
  colUndo.push(cur);
  setColForm(r.collection);
  $("colMsg").textContent = (msg || "구성을 수정했습니다") + ". \"저장\"을 눌러야 반영됩니다.";
  return true;
}
$("colUndo").addEventListener("click", () => {
  if (!colUndo.length) return;
  hwClosePop(); hwCloseMini();
  setColForm(colUndo.pop());
  $("colMsg").textContent = "실행 취소했습니다. \"저장\"을 눌러야 저장됩니다.";
});
const COL_PICK = ["collector", "plc", "target", "input", "office", "upper", "frame", "phead", "link", "unote"];   // 누를 수 있는 상자
function colDrawEdit(geo) {
  hwCtx = { geo };
  const sv = $("colPrevMark");
  for (const b of geo.boxes) if (b.kind === "slot" && b.label) hwDrawSlot(sv, b);
  for (const b of geo.boxes) {
    if (!COL_PICK.includes(b.kind) || b.kind === "slot") continue;
    const id = b.kind === "phead" ? b.id.replace(/\/head$/, "") : b.id;
    const h = el("rect", { x: b.x, y: b.y, width: b.w, height: b.h, class: "ph", "data-hw": id }, sv);
    const t = document.createElementNS(NS, "title");
    t.textContent = (b.label || id) + " · 눌러서 수정합니다";
    h.append(t);
  }
  // 틀(frame)은 안쪽 상자보다 먼저 그려 안쪽을 누르면 안쪽 상자가 잡히게 한다
  for (const f of [...sv.querySelectorAll("rect.ph")].filter((x) => /^(p?frame):/.test(x.dataset.hw))) sv.insertBefore(f, sv.firstChild);
}
$("colPrevMark").addEventListener("click", (ev) => {
  if (colMode === "collect" || !hwCtx || !$("colForm").hidden) return;
  const s = ev.target.closest("[data-slot]");
  if (s) { hwCloseMini(); hwSlotClick(s.dataset.slot, s.getBoundingClientRect()); return; }
  const h = ev.target.closest("rect.ph");
  for (const x of $("colPrevMark").querySelectorAll("rect.ph.on")) x.classList.remove("on");
  if (!h) { hwCloseMini(); return; }
  h.classList.add("on");
  const btn = hwMiniButtons(h.dataset.hw);
  if (btn.length) hwMiniBar(h, btn); else hwCloseMini();
});
$("colPrevBox").addEventListener("scroll", () => hwCloseMini());
// 미리 보기 확대·이동(2026-11-27 사용자 요청, 모든 그림 화면 공통: 휠 = 확대·축소, 배경 끌기 또는 휠 클릭 끌기 = 이동).
// 확대는 안쪽 칸(그림과 손잡이)의 너비를 바꾼다(손잡이는 viewBox 로 함께 커진다). 누르기만 하면(4px 안) 지금처럼 빈 자리·상자·원을 누른 것이다
// 1배는 그림 전체가 칸에 들어가는 크기(2026-11-27 사용자 요청: 가로 폭에 맞춰 세로로 긴 그림이 크게 나오고 더 줄일 수 없었다). 0.25~8배
// (같은 날 사용자 요청: 칸에 꽉 차는 크기보다 작게도 줄인다)
let colZoom = 1, colPan = null, colPanned = false;
function colFitW() {                                 // 그림 전체가 칸에 들어가는 너비(px)
  const box = $("colPrevBox"), img = $("colPrev");
  const bw = Math.max(50, box.clientWidth - 2), bh = Math.max(50, box.clientHeight - 2);
  const r = colBeforeShot(), add = r && img.naturalWidth ? r.shot.w / img.naturalWidth : 0;   // 수정 전 그림을 왼쪽에 두면 둘 다 들어가게
  return img.naturalWidth ? Math.min((bw - (add ? 24 : 0)) / (1 + add), bh * img.naturalWidth / img.naturalHeight) : bw;
}
function applyColZoom() { if (!$("colPrevBox").hidden) $("colPrevInner").style.width = Math.round(colFitW() * colZoom) + "px"; if (colBeforeOn) colPlaceBefore(); }
$("colPrev").addEventListener("load", applyColZoom);
new ResizeObserver(() => applyColZoom()).observe($("colPrevBox"));
function setColZoom(z, cx, cy) {
  const box = $("colPrevBox"), inner = $("colPrevInner");
  z = Math.min(8, Math.max(0.25, z));
  const r0 = inner.getBoundingClientRect(), fx = cx == null ? 0.5 : (cx - r0.left) / r0.width, fy = cy == null ? 0.5 : (cy - r0.top) / r0.height;
  colZoom = z;
  applyColZoom();
  const r1 = inner.getBoundingClientRect(), b = box.getBoundingClientRect();
  box.scrollLeft += r1.left + fx * r1.width - (cx == null ? b.left + b.width / 2 : cx);
  box.scrollTop += r1.top + fy * r1.height - (cy == null ? b.top + b.height / 2 : cy);
  hwCloseMini();
}
$("colPrevBox").addEventListener("wheel", (ev) => {
  ev.preventDefault();
  const dy = ev.deltaMode === 1 ? ev.deltaY * 33 : ev.deltaY;
  setColZoom(colZoom * Math.exp(-dy * 0.0015), ev.clientX, ev.clientY);
}, { passive: false });
$("colPrevBox").addEventListener("mousedown", (ev) => { if (ev.button === 1) ev.preventDefault(); });   // 브라우저의 가운데 단추 자동 스크롤을 막는다
$("colPrevBox").addEventListener("pointerdown", (ev) => {
  const keep = ev.button === 0 && ev.target.closest && ev.target.closest(".zrs");   // 원 크기 점은 그쪽이 끈다
  if (keep || (ev.button !== 0 && ev.button !== 1)) return;
  const box = $("colPrevBox");
  colPan = { x: ev.clientX, y: ev.clientY, sl: box.scrollLeft, st: box.scrollTop, mid: ev.button === 1, id: ev.pointerId };
  colPanned = false;
  if (ev.button === 1) ev.preventDefault();
});
$("colPrevBox").addEventListener("pointermove", (ev) => {
  if (!colPan) return;
  const dx = ev.clientX - colPan.x, dy = ev.clientY - colPan.y;
  if (!colPanned && Math.hypot(dx, dy) < 4) return;
  if (!colPanned) { colPanned = true; try { $("colPrevBox").setPointerCapture(colPan.id); } catch (e) { /* 이미 끝난 누름 */ } $("colPrevBox").style.cursor = "grabbing"; hwCloseMini(); }
  $("colPrevBox").scrollLeft = colPan.sl - dx;
  $("colPrevBox").scrollTop = colPan.st - dy;
});
for (const t of ["pointerup", "pointercancel"]) $("colPrevBox").addEventListener(t, () => { if (colPan) { colPan = null; $("colPrevBox").style.cursor = ""; } });
$("colPrevBox").addEventListener("click", (ev) => { if (colPanned) { colPanned = false; ev.stopPropagation(); ev.preventDefault(); } }, true);   // 끌어 옮긴 뒤의 누름은 무시
$("colDlg").addEventListener("close", () => {
  hwCtx = null; hwCloseMini(); hwClosePop();
  if (colRevertMode) colRevertSet(false);
  if (colNotePlace) colNotePlaceSet(false);
  if (hwLinkFrom) hwLinkEnd();
  colBeforeOn = false; $("colBeforeBtn").setAttribute("aria-pressed", "false"); colPlaceBefore();
  colStageHome();
  if (colOpenSnap) { for (const s of Object.values(colOpenSnap.img)) URL.revokeObjectURL(s.url); colOpenSnap = null; }
  if (hwFig !== null) { hwFig = null; if (board === "hw") loadHw(); }   // 작업판은 사업계획서에 넣는 그림으로 돌아간다
});
// 미리 보기 탭(2026-11-27 사용자 요청): 구성(빈 자리·도구줄로 구성 고치기, 저장 전 구성) | 위치 다듬기(작업판 그림을 창 안으로 옮겨 와서
// 상자를 끌어 다듬는다. 위치는 지금처럼 옮기면 바로 저장되고 실행 취소는 Ctrl+Z). 위치 다듬기는 저장한 구성으로 하므로, 구성을 고친 것이
// 있으면 먼저 저장하게 한다. 창을 처음 열면 위치 다듬기(작업판과 같은 깨끗한 그림)
let colTab = "move";
function colDirty() {                                // 창의 구성이 저장한 구성과 다른가(위치 다듬기 전에 저장하게 한다)
  const keys = ["upper", "upper_link", "office", "office_link", "groups", "lines", "per_row", "process_per_row", "process_band", "row_link", "process_row_link", "process_flow", "inner_links", "office_at", "upper_notes", "office_side", "office_counts", "zones", "office_notes"];
  const a = readColForm(), b = S.collection;
  const pick = (x) => JSON.stringify(keys.map((k) => x[k] ?? null).concat([x.columns === "process" ? "process" : "group"]));
  return pick(a) !== pick(b);
}
// 저장 전 미리 보기를 보일 때: 창에서 고친 것이 있거나, 그룹 칸을 여는 동안(그룹 반영 시 바뀌는 곳 강조). 아니면 작업판 그림(2026-11-30)
function colPreviewWanted() { return colDirty() || !!draftGroups(); }
function colStageHome() {                            // 작업판 그림을 제자리(가운데 작업판)로
  const st = $("hwStage"), home = $("zoom");
  if (hwInDialog()) { home.before(st); cSel = null; hwSel = []; cPick = []; cZone = null; if (sbOn()) drawHw(); }   // 보기 전용 작업판에는 고른 표시를 남기지 않는다
}
let colMoveShown = false;                            // 위치 탭이 작업판 그림을 보이는 중인가(아니면 저장 전 미리 보기)
function setColTab(t, sync, stale) {                 // stale: 저장하지 못했어도 작업판 그림을 보인다(데이터 집계 포인트 수정)
  // 데이터 집계 포인트 수정은 탭을 나누지 않는다(2026-11-27 사용자 요청: 구성·위치 탭을 나눌 필요가 없다): 작업판 그림을 창 안으로 옮겨 와서
  // 그 위에서 원 만들기·고르기·크기(cApply)와 원·설비·상위 시스템 옮기기를 함께 한다. 상위 시스템·선 표기를 고치면 먼저 저장하게 한다
  // 구성·위치 탭은 하나로 합쳤다(2026-12-01 사용자 지시): 상자를 누르면 그 상자(옮기기·도구줄), 틀·구역을 누르면 그 틀(크기 점·묶기·구역).
  // t 는 예전 호출과 맞추려고 받기만 한다
  const collect = colMode === "collect";
  t = "move";
  colTab = t;
  $("colZoneBox").hidden = !collect;
  hwCloseMini(); hwClosePop();
  // 구성 탭과 위치 탭은 자동으로 맞춘다(2026-11-30 사용자 요청: '저장하고 위치 다듬기'를 빼라). 위치 탭을 누르면(sync) 고친 구성을 먼저
  // 저장하고 그 구성으로 위치를 다듬는다(위치는 끌면 바로 저장되는 것과 같다). 위치 탭에서 왼쪽 칸을 고치는 동안은 저장 전 미리 보기를 보이고
  // (그룹을 고치는 동안 바뀌는 곳 강조), 미리 보기를 누르면 저장하고 작업판 그림으로 돌아온다. 데이터 집계 포인트 수정은 미리 보기가 없어 바로 저장한다.
  // 저장하지 못하면(그룹 칸을 고치는 중 등) 그대로 두고 까닭을 알린다
  if ((sync || collect) && !stale && colDirty()) {
    colSyncSaved().then((ok) => { if (ok) setColTab(t); else setColTab(t, false, collect); });
    return;
  }
  const here = stale || (collect ? !colDirty() : !colPreviewWanted());
  colMoveShown = here;
  $("colMoveBox").hidden = !here;
  $("colPrevBox").hidden = here || collect;
  $("colUndo").hidden = here || collect;
  $("colAutoAll").hidden = !here;
  $("colPrevNote").textContent = here ? (collect ? "수정하면 바로 저장됩니다(Ctrl+Z로 실행 취소)"
    : "상자는 끌어 옮기고, 틀을 누르면 크기·묶기를 수정합니다(바로 저장)") : "저장 전 내용입니다. 누르면 저장하고 그림에서 수정합니다";
  if (here) { $("colMoveBox").append($("hwStage")); $("hwStage").hidden = false; hwSel = []; drawHw(); }
  else colStageHome();
  if (collect) drawColZones();
  else if (!here) { applyColZoom(); previewSoon(); }
}
// '구역 추가'는 뺐다(2026-12-01 사용자 지시: 빈 구역을 만들어도 쓸모가 없었다). 틀 아래에 둔 기기는 그 상자의 크기 점·사진 끌기·메모로 다듬는다.
// 전에 만든 구역은 그대로 그리고 구역을 눌러 고치거나 삭제한다
// 위치 탭의 저장 전 미리 보기를 누르면 저장하고 작업판 그림으로(자동 동기화)
$("colPrevBox").addEventListener("pointerdown", () => { if (colMode !== "collect" && !colMoveShown && colDirty()) setColTab(colTab, true); });
// 원복(2026-12-02 사용자 지시): 처음 자동 자리가 아니라 최근 저장본(창을 열 때 받아 둔 위치·크기, colOpenSnap)으로 돌린다.
// '원복 선택'을 누르면 원복할 상자를 고르는 상태가 된다(상자를 누르면 넣고 빼며 옮기지 않는다, 도구줄 없음). 고른 것이 없으면 '원복 (전체)',
// 고른 만큼 '원복 (n개)'이고, 다시 누르면 원복할지 묻는다. '취소'나 Esc 는 고르기를 그만둔다(hwDrawSelection 이 단추 이름을 바꾼다)
let colNoteKeep = null;
function colRevertSet(on) {
  colRevertMode = on;
  hwSel = []; hwCloseMini();
  $("colAutoAll").setAttribute("aria-pressed", String(on));
  $("hwStage").classList.toggle("revertPick", on);
  if (on) { colNoteKeep = $("colPrevNote").textContent; $("colPrevNote").textContent = "원복할 상자를 누르십시오. 단추를 다시 누르면 원복합니다(Esc로 그만둡니다)"; }
  else if (colNoteKeep != null) { $("colPrevNote").textContent = colNoteKeep; colNoteKeep = null; }
  if (HW && sbOn()) drawHw();
}
function colSavedOffsets() {                         // 지금 그림의 최근 저장본 위치 조정({id: {dx, dy}, "size:<id>": ...}). 창 밖이면 null
  const s = colOpenSnap;
  if (!s || !$("colDlg").open) return null;
  return s.offs[s.b === "hw" ? (HW && HW.mode) : "collect"] || null;
}
async function colRevertBoxes(ids) {                 // ids 가 비면 모든 상자
  const saved = colSavedOffsets() || {};
  let o;
  if (!ids.length) o = clone(saved);
  else {
    o = hwOffsets();
    const all = new Set(ids);
    for (const b of HW.boxes) if (b.parent && all.has(b.parent)) all.add(b.id);   // 상자 안의 이미지·명칭·설명도 함께
    for (const id of all) for (const k of [id, "size:" + id]) { if (k in saved) o[k] = clone(saved[k]); else delete o[k]; }
  }
  return saveHw(o);
}
$("colAutoAll").addEventListener("click", async () => {
  if (!colRevertMode) { colRevertSet(true); return; }
  const ids = hwSel.slice();
  const ok = confirm(ids.length ? "선택한 상자 " + ids.length + "개를 최근 저장본의 위치·크기로 원복하시겠습니까?" : "모든 상자를 최근 저장본의 위치·크기로 원복하시겠습니까?");
  colRevertSet(false);
  if (ok && (await colRevertBoxes(ids))) setStatus(ids.length ? "선택한 상자 " + ids.length + "개를 원복했습니다" : "모든 상자를 원복했습니다");
});
let colSyncing = null;
async function colSyncSaved() {                      // 고친 구성을 저장하고 창의 구성·작업판을 저장한 값으로 맞춘다(여러 번 불려도 한 번만)
  if (colSyncing) return colSyncing;
  colSyncing = (async () => {
    if (!(await colSaveNow())) return false;
    colUndo = [];
    setColForm(JSON.parse(JSON.stringify(S.collection)));
    await loadHw();
    $("colMsg").textContent = "수정한 구성을 저장하고 그림에 반영했습니다.";
    return true;
  })();
  try { return await colSyncing; } finally { colSyncing = null; }
}
// 사업계획서의 수집 표에서 그룹 초안을 가져온다(collection.import_from_doc). 창의 편집 내용만 바꾸고, 저장은 "저장"으로 한다.
$("colImport").addEventListener("click", async () => {
  if (!$("colForm").hidden) { $("colMsg").textContent = "수정 중인 그룹을 먼저 \"그룹 적용\" 또는 \"취소\"하십시오."; return; }
  const pid = $("colImportDoc").value;
  if (!pid) { $("colMsg").textContent = "등록한 사업계획서가 없습니다."; return; }
  const r = await api("/api/collection/import?doc=" + encodeURIComponent(pid), undefined, true);
  if (!r.ok) { $("colMsg").textContent = errorText(r); return; }
  if (colEdit.groups.length && !confirm("지금 수집 그룹 " + colEdit.groups.length + "개를 가져온 " + r.groups.length +
      "개로 바꾸고 라인 묶음을 비웁니다. 저장하기 전에는 파일이 바뀌지 않습니다. 계속하시겠습니까?")) return;
  colEdit.groups = r.groups;
  colEdit.lines = [];
  drawLines();
  drawColGroups();
  $("colMsg").textContent = "수집 그룹 " + r.groups.length + "개를 가져왔습니다. 확인한 뒤 저장하십시오." +
    (r.notes.length ? " 알림 " + r.notes.length + "건: " + r.notes.join(" / ") : "");
});
// ---- 수정 전·후 비교(2026-12-02 사용자 결정, 방안 가) ----
// 창을 열 때 상태(구성, 그림별 위치 조정, 데이터 집계 포인트면 집계 원·도면 배치)와 그림을 받아 둔다. '수정 전'을 누르는 동안 열었을 때의 그림을
// 지금 그림 위에 같은 자리·배율로 덮어 보인다. '저장'은 수정 후로 닫고, '닫기'·Esc 는 수정한 것이 있으면 물은 뒤 열었을 때 상태로 되돌리고
// 닫는다(미리 보기의 수정은 바로 저장되므로 열었을 때 값을 다시 저장한다). 설비 이미지의 업로드·삭제는 파일이라 되돌리지 않는다
let colOpenSnap = null, colClosing = false, colBeforeOn = false, colRevertMode = false;
const colPlain = (c) => { const x = clone(c); delete x.pictures; delete x.headings; delete x.renamed; return x; };   // 창이 고치지 않는 값은 빼고 비교·저장
const offKey = (o) => JSON.stringify(Object.entries(o || {}).sort((a, b) => (a[0] < b[0] ? -1 : 1)));
async function colKeepShot(snap, f, url) {           // 그림(f)을 받아 두고 크기를 잰다. 받지 못하면 '수정 전' 보기만 쓰지 못한다
  try {
    const res = await fetch(url);
    if (!res.ok) return;
    const u = URL.createObjectURL(await res.blob());
    if (colOpenSnap !== snap) { URL.revokeObjectURL(u); return; }
    const im = new Image();
    im.src = u;
    await im.decode();
    snap.img[f] = { url: u, w: im.naturalWidth, h: im.naturalHeight };
  } catch (e) { /* 그림 없음 */ }
}
async function colTakeSnap() {
  const b = board, snap = { b, col: colPlain(S.collection), offs: {}, size: {}, img: {}, zones: null, items: null };
  colOpenSnap = snap;
  $("colBeforeBtn").hidden = b !== "hw";
  $("colBeforeBtn").disabled = true;
  $("colNoteMnu").hidden = b !== "hw";             // 메모 ▾ 는 HW 구성도 수정 창에만(2026-12-02)
  if (b === "collect" && HW) {                       // 그림을 아직 받지 못했으면(작업판을 바꾼 직후) 받아 두지 않고 닫을 때 비교·되돌리기도 않는다
    snap.offs.collect = hwOffsetsOf(HW);
    snap.zones = HW.zones ? clone(HW.zones) : null;
    snap.items = S.layout ? clone(S.layout.items) : null;
  }
  if (b !== "hw") return;
  const cur = HW && HW.mode, src = $("hwImg").getAttribute("src");
  if (cur) { snap.offs[cur] = hwOffsetsOf(HW); snap.size[cur] = { w: HW.w, h: HW.h }; }   // 지금 그림은 받은 값 그대로(곧바로 고쳐도 열었을 때 값이다)
  for (const f of ["group", "process"]) {
    if (snap.offs[f]) continue;
    const r = await api(SB.hw.api + "?fig=" + f, undefined, true);
    if (colOpenSnap !== snap) return;
    if (r.ok) { snap.offs[f] = hwOffsetsOf(r); snap.size[f] = { w: r.w, h: r.h }; }
  }
  const im0 = $("hwImg");
  if (cur && src && im0.complete && im0.naturalWidth) {   // 지금 그림은 보이는 그림을 그대로 받아 둔다(서버에 다시 그리게 하지 않는다)
    const c = document.createElement("canvas");
    c.width = im0.naturalWidth; c.height = im0.naturalHeight;
    c.getContext("2d").drawImage(im0, 0, 0);
    const blob = await new Promise((res) => c.toBlob(res, "image/png"));
    if (colOpenSnap !== snap) return;
    if (blob) snap.img[cur] = { url: URL.createObjectURL(blob), w: c.width, h: c.height };
  }
  for (const f of Object.keys(snap.offs)) {
    if (snap.img[f]) continue;
    await colKeepShot(snap, f, SB.hw.img + "?fig=" + f + "&t=" + Date.now());
    if (colOpenSnap !== snap) return;
  }
  $("colBeforeBtn").disabled = !Object.keys(snap.img).length;
}
async function colChangedSinceOpen() {
  const s = colOpenSnap;
  if (!s) return false;
  if (colDirty()) return true;                       // 저장하지 않은 왼쪽 칸
  if (JSON.stringify(colPlain(S.collection)) !== JSON.stringify(s.col)) return true;
  if (s.b === "hw") {
    for (const f of Object.keys(s.offs)) {
      const r = await api(SB.hw.api + "?fig=" + f, undefined, true);
      if (r.ok && offKey(hwOffsetsOf(r)) !== offKey(s.offs[f])) return true;
    }
    return false;
  }
  if (s.b === "collect" && HW && s.offs.collect) {
    return offKey(hwOffsetsOf(HW)) !== offKey(s.offs.collect) || JSON.stringify(HW.zones || null) !== JSON.stringify(s.zones)
      || JSON.stringify(S.layout ? S.layout.items : null) !== JSON.stringify(s.items);
  }
  return false;
}
async function colRestoreSnap() {                    // 열었을 때 값을 다시 저장한다(구성 먼저: 위치 조정은 그 구성에 있는 상자만 남는다)
  const s = colOpenSnap;
  const r = await postJson("/api/collection", s.col);
  if (!r.ok) { $("colMsg").textContent = errorText(r); return false; }
  if (s.b === "hw") for (const f of Object.keys(s.offs)) await postJson(SB.hw.save, { boxes: s.offs[f], figure: f });
  if (s.b === "collect" && s.offs.collect) {
    // 배치(원에 든 설비) → 집계 원 → 위치 조정 순서로 저장한다. 위치 조정은 그때 그림에 있는 상자만 남으므로(save_collect_layout)
    // 원을 되살리기 전에 저장하면 수정 중에 지운 원의 옮긴 자리를 잃었다(2026-12-02 점검)
    if (s.items && S.layout) {
      S.layout.items = clone(s.items);
      changed();
      if (!(await flushSave())) { $("colMsg").textContent = saveFailText(); return false; }
    }
    await postJson("/api/collect/zones", { zones: s.zones });
    await postJson(SB.collect.save, { boxes: s.offs.collect });
  }
  hwUndoStack = []; hwRedoStack = []; colUndo = [];  // 되돌린 뒤의 실행 취소는 헷갈리므로 비운다
  hwSel = [];
  await load(false);
  if (sbOn()) await loadHw();
  return true;
}
async function colTryClose() {
  if (colClosing) return;
  colClosing = true;
  try {
    hwClosePop(); hwCloseMini();
    if (await colChangedSinceOpen()) {
      if (!confirm("수정한 내용을 저장하지 않고 창을 열었을 때로 되돌리시겠습니까?\n수정한 내용을 남기려면 '취소'를 누른 뒤 '저장'을 누르십시오.")) return;
      $("colMsg").textContent = "열었을 때로 되돌리는 중입니다.";
      if (!(await colRestoreSnap())) return;
      setStatus("수정 창을 열었을 때로 되돌렸습니다");
    }
    $("colDlg").close();
  } finally { colClosing = false; }
}
$("colClose").addEventListener("click", colTryClose);
// 창의 Esc 를 브라우저의 창 닫기(cancel)에 맡기지 않고 직접 처리한다(2026-12-02 점검). 맡기면 창 안의 팝업에서 누른 Esc 에도 창이 닫혔고,
// cancel 을 막은 바로 뒤의 Esc 는 (Esc 는 사용자 활성화가 아니라) 브라우저가 막을 수 없게 보내 닫기 확인 없이 창이 닫혔다.
// 창이 아니라 문서에서 받는다: 팝업이 닫히는 등 초점이 창 밖(body)으로 나가면 창에 단 처리기에는 Esc 가 오지 않는다(Chrome 시험).
// 다른 창이 함께 열려 있으면(이 창 위에 뜬 창) 그 창이 받게 둔다. onEsc: 이 창의 Esc, onClose: Esc 밖의 닫기 요청(cancel)
function dialogEsc(id, onEsc, onClose) {
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape" || !$(id).open || document.querySelectorAll("dialog[open]").length !== 1) return;
    ev.preventDefault();
    onEsc(ev);
  }, true);
  $(id).addEventListener("cancel", (ev) => { ev.preventDefault(); onClose(); });
}
// '수정' 창의 Esc 는 먼저 열린 팝업·도구줄·글 칸·선택을 닫는다. 그런 것이 없을 때만 '닫기'와 같다
dialogEsc("colDlg", () => {
  if (colRevertMode) { colRevertSet(false); return; }   // 원복 고르기를 그만둔다
  if (colNotePlace || hwLinkFrom) { if (colNotePlace) colNotePlaceSet(false); if (hwLinkFrom) hwLinkEnd(); return; }   // 메모 둘 자리·지시선 고르기를 그만둔다
  if (hwPopEl || document.getElementById("hwMini") || document.querySelector(".noteEdit") || hwSel.length) return;   // 각자의 처리기(hwKey 등)가 닫는다
  colTryClose();
}, colTryClose);
// 수정 전 그림: 지금 고치는 그림(그룹별·공정별)의 열었을 때 그림을 그 그림 왼쪽에 둔다. 배율은 그림 좌표로 잰다(지금 그림을 새로 받는
// 중이어도 맞다). 위치 다듬기 그림은 작업판과 같은 배율, 저장 전 미리 보기는 그 그림의 화소 배율(같은 그리기)에 맞춘다
function colBeforeShot() {
  const s = colOpenSnap, fig = hwFig || (HW && HW.mode) || "group";
  const shot = colBeforeOn && $("colDlg").open && s && s.img[fig], size = s && s.size[fig];
  return shot && size && size.w ? { shot, size } : null;
}
const colBeforeExtra = () => { const r = hwInDialog() && colMoveShown ? colBeforeShot() : null; return r ? r.size.w + 24 : 0; };
function colPlaceBefore() {
  const v = $("colBeforeView"), r = colBeforeShot();
  const move = !!r && colMoveShown && !!HW, prev = !!r && !colMoveShown && $("colPrev").naturalWidth > 0;
  $("hwStage").classList.toggle("cmp", move);
  $("colPrevBox").classList.toggle("cmp", prev);
  if (!move && !prev) { v.hidden = true; return; }
  let k, top = 0, ref;
  if (move) { k = hwFit() * hwZoom; top = Math.round(hwPad() * k); ref = $("hwCanvas"); }
  else { const p = $("colPrev"); k = p.clientWidth / (p.naturalWidth * r.size.w / r.shot.w); ref = $("colPrevInner"); }
  if (v.nextElementSibling !== ref) ref.before(v);
  v.querySelector("img").src = r.shot.url;
  Object.assign(v.style, { marginTop: top + "px", marginRight: Math.round(24 * (move ? k : 1)) + "px", width: Math.round(r.size.w * k) + "px", height: Math.round(r.size.h * k) + "px" });
  v.hidden = false;
}
$("colBeforeBtn").addEventListener("click", () => {   // 누르면 켜고 다시 누르면 끈다(2026-12-02 사용자 지시)
  colBeforeOn = !colBeforeOn;
  $("colBeforeBtn").setAttribute("aria-pressed", String(colBeforeOn));
  if (colMoveShown && HW) drawHw(); else applyColZoom();   // 둘 다 들어가게 배율을 다시 맞춘다(그리면서 자리도 맞춘다)
  colPlaceBefore();
});
// 창의 입력을 구성 값으로 모은다(저장과 미리 보기가 함께 쓴다). colEdit 는 바꾸지 않고 새 값을 돌려준다
function readColForm() {
  const out = clone(colEdit);
  out.upper = splitList($("colUpper").value);
  out.upper_link = $("colUpperLink").value.trim();
  out.office_link = $("colOfficeLink").value.trim();
  out.office = officeList();                        // 고른 순서 그대로(2026-11-27: 기준정보 설비를 앞으로 모으면 작업판과 순서가 달랐다)
  out.columns = $("colColumns").value;              // 고치는 그림이 사업계획서에 넣는 그림이다(2026-11-30 사용자 요청: 하나로)
  delete out.std;                                   // 2.8 표준연계는 표준연계 창이 저장한다(보내지 않으면 서버가 파일 값을 둔다)
  const ids = new Set(out.groups.map((g) => g.id));
  // 라인의 '한 틀에 묶기'(box)·'이름 띠'(band)도 함께 보낸다(2026-11-30: 처음에는 이름·그룹만 보내 저장하면 두 값이 없어졌다)
  out.lines = (out.lines || []).map((ln) => ({ name: ln.name.trim(), groups: ln.groups.filter((id) => ids.has(id)),
    ...(ln.box === true ? { box: true } : {}), ...(ln.band === false ? { band: false } : {}) }))
    .filter((ln) => ln.name || ln.groups.length);
  return out;
}
// 미리 보기: 입력이 멈추고 0.6초 뒤 저장 전 내용으로 서버가 그린다(/api/hw/preview, 파일은 바꾸지 않는다)
// 그룹을 고치는 동안(2026-11-26 사용자 요청): 고치는 그룹을 넣어 그리고, 반영 전 구성과 견주어 바뀌는 상자를 파란 테두리로 강조한다.
// 상자 비교는 서버가 주는 상자의 내용 요약값(sig)으로 한다(자리만 밀린 상자는 강조하지 않는다). "그룹 반영"·"취소"를 누르면 강조가 없어진다.
let colPrevTimer = null, colPrevUrl = null, colPrevSeq = 0, colBaseGeo = { key: "", geo: null };
async function previewGeo(data) {
  const r = await api(colMode === "collect" ? "/api/collect/preview/geo" : "/api/hw/preview/geo",
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }, true);
  return r.ok ? r : null;
}
// 바뀌는 상자: 새로 생긴 상자, 내용(sig)이 바뀐 상자, 없어진 상자가 있던 그룹의 틀. 겹치면 새로 생긴 큰 상자(새 그룹의 틀)는 큰 것만,
// 크기만 바뀐 틀은 그 안의 바뀐 상자만 남긴다
function changedBoxes(base, draft, gid) {
  const old = new Map(base.boxes.map((b) => [b.id, b])), ids = new Set(draft.boxes.map((b) => b.id));
  let out = draft.boxes.filter((b) => !old.has(b.id) || old.get(b.id).sig !== b.sig).map((b) => ({ ...b, fresh: !old.has(b.id) }));
  if (base.boxes.some((b) => !ids.has(b.id) && b.id.includes(gid))) {
    const fr = draft.boxes.find((b) => b.id === "frame:" + gid);
    if (fr && !out.some((b) => b.id === fr.id)) out.push({ ...fr, fresh: false });
  }
  const inside = (a, b) => a !== b && b.x >= a.x - 1 && b.y >= a.y - 1 && b.x + b.w <= a.x + a.w + 1 && b.y + b.h <= a.y + a.h + 1;
  const drop = new Set();
  for (const a of out) for (const b of out) if (inside(a, b)) drop.add(a.fresh ? b : a);
  out = out.filter((b) => !drop.has(b) && b.kind !== "legend");
  return out;
}
function drawPrevMark(geo, boxes) {
  const sv = $("colPrevMark");
  sv.innerHTML = "";
  if (!geo) return;
  sv.setAttribute("viewBox", "0 0 " + geo.w + " " + geo.h);
  sv.setAttribute("preserveAspectRatio", "none");
  for (const b of boxes) {
    const t = document.createElementNS(NS, "title");
    t.textContent = b.label || "";
    const n = b.kind === "area" ? el("ellipse", { cx: b.x + b.w / 2, cy: b.y + b.h / 2, rx: b.w / 2 + 6, ry: b.h / 2 + 6 }, sv)
      : el("rect", { x: b.x - 8, y: b.y - 8, width: b.w + 16, height: b.h + 16, rx: 10 }, sv);
    n.append(t);
  }
}
// 집계 장치 후보: 도면에 놓인 그 설비마다 원과 번호. 지금 이 그룹의 집계 장치인 것은 진하게. 누르면 고른다
function drawCandidates(geo, g) {
  if (!geo || !geo.map || !g || !S.layout) return 0;
  const sv = $("colPrevMark"), m = geo.map, r = 36;
  let n = 0;
  S.layout.items.forEach((it, i) => {
    if (it.eq !== g.collector) return;
    n += 1;
    const x = (it.x - m.x0) * m.f, y = (it.y - m.y0) * m.f + m.band;
    const c = el("circle", { cx: x, cy: y, r, class: "cand" + ((geo.item_group || {})[i] === g.id ? " cur" : "") }, sv);
    const t = document.createElementNS(NS, "title");
    t.textContent = eqName(g.collector) + " " + n + "번째 대: 눌러서 이 그룹의 집계 장치로 정합니다";
    c.append(t);
    c.addEventListener("click", () => { cgPick = i; previewSoon(); });
    el("text", { x: x + r + 4, y: y - r + 6, "font-size": 30, class: "candNo" }, sv).textContent = n;
  });
  return n;
}
function previewSoon() {
  if (!$("colDlg").open || !colEdit) return;
  // 위치 탭에서 구성을 고치면 저장 전 미리 보기로 바꾼다(되돌려 같아지면 작업판 그림). 저장은 미리 보기를 누르거나 위치 탭을 누를 때(setColTab)
  // 구성 탭도 같다. 그룹 칸을 여는 동안도 미리 보기(그룹 반영 시 바뀌는 곳 강조, 2026-11-30: 두 탭 모두 작업판 그림이 되며 강조가 보이지 않았다)
  if ((colTab === "move" || colTab === "build") && colMode !== "collect" && colPreviewWanted() === colMoveShown) { setColTab(colTab); return; }
  if (colMode === "collect") { drawColZones(); return; }   // 데이터 집계 포인트 수정은 미리 보기 대신 작업판 그림(상위 시스템을 고치면 연결 목록만 다시)
  clearTimeout(colPrevTimer);
  colPrevTimer = setTimeout(async () => {
    // 작업판 그림을 보이는 동안은 숨은 미리 보기를 그리지 않는다(2026-11-30: 뒤늦게 끝난 그리기가 누른 상자의 도구줄을 닫았다)
    if (colMode !== "collect" && colMoveShown) return;
    const seq = ++colPrevSeq;
    const base = readColForm();
    base.lines = base.lines.filter((ln) => ln.name);
    if (colMode === "collect" && Object.keys(colPins).length) base._area_pins = { ...colPins };
    const dr = draftGroups(), dg = dr && dr.groups.find((x) => x.id === dr.id);
    const data = dr ? { ...base, groups: dr.groups } : base;
    // 구성 탭도 저장 전 미리 보기는 빈 자리 없이 그린다(2026-11-30 사용자 결정: 구성 탭은 작업판 그림 위의 구역 편집. 전에는 빈 자리를 비운 그림)
    if (colMode !== "collect") data._figure = $("colColumns").value;            // 고치는 그림(그룹별·공정별, 2026-11-30)
    if (dr && colMode === "collect") data._area_pins = { ...colPins, ...draftPins(dg) };
    let res;
    try {
      res = await fetch(colMode === "collect" ? "/api/collect/preview" : "/api/hw/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
    } catch (e) { $("colPrevNote").textContent = OFFLINE; return; }
    if (!res.ok || !(res.headers.get("content-type") || "").startsWith("image/")) {
      const r = await res.json().catch(() => ({}));
      if (seq !== colPrevSeq) return;
      $("colPrevNote").textContent = "그릴 수 없습니다: " + errorText(r);
      $("colPrevNote").classList.remove("mark");
      return;
    }
    const blob = await res.blob();
    let mark = null, geo = null;
    if (!dr) geo = await previewGeo(data);           // 집계 원 손잡이(설비·원 자리), HW 구성도는 그룹 번호 자리
    if (dr) {                                        // 반영 전 구성의 상자는 그 구성이 바뀔 때만 다시 받는다
      const key = colMode + JSON.stringify(base);
      if (colBaseGeo.key !== key) colBaseGeo = { key, geo: await previewGeo(base) };
      geo = await previewGeo(data);
      if (geo && colBaseGeo.geo) mark = changedBoxes(colBaseGeo.geo, geo, dr.id);
    }
    if (seq !== colPrevSeq) return;                  // 그사이 더 고쳤다
    if (colPrevUrl) URL.revokeObjectURL(colPrevUrl);
    colPrevUrl = URL.createObjectURL(blob);
    $("colPrev").src = colPrevUrl;
    drawPrevMark(geo, mark || []);
    hwCtx = null; hwCloseMini();
    // 빈 자리·누를 수 있는 상자(colDrawEdit)는 그리지 않는다(구성 탭도 작업판 그림에서 고친다, 2026-11-30)
    if (colMode !== "collect" && geo) groupBadges($("colPrevMark"), geo.boxes, data.groups);   // 카드와 같은 그룹 번호
    const nc = dr && colMode === "collect" ? drawCandidates(geo, dg) : 0;
    $("colPrevNote").classList.toggle("mark", !!(mark && mark.length) || nc > 1);
    if (!dr && colMode !== "collect") {               // 그룹 칸을 닫은 뒤: setColTab 과 같은 안내(그룹 반영 시 바뀌는 곳 안내를 지운다)
      $("colPrevNote").textContent = "저장 전 내용입니다. 누르면 저장하고 그림에서 수정합니다";
      return;
    }
    $("colPrevNote").textContent = (!dr ? "저장 전 내용으로 그립니다"
      : mark && mark.length ? "파란 테두리: 그룹 적용 시 바뀌는 곳 " + mark.length + "곳" : "이 그룹을 수정해도 그림은 같습니다")
      + (nc > 1 ? " · 원을 눌러 집계 장치를 선택합니다(" + nc + "대)" : "");
  }, dr0() ? 350 : 600);
}
const dr0 = () => !$("colForm").hidden;              // 그룹을 고치는 중이면 조금 더 빨리 그린다
for (const ev of ["input", "change"]) $("colDlg").addEventListener(ev, () => previewSoon());
$("colForm").addEventListener("click", (e) => { if (e.target.closest(".chip, button:not(#cgApply):not(#cgCancel)")) previewSoon(); });   // 항목 단추(×, 추가)
$("colSave").addEventListener("click", async () => {
  if (!(await colSaveNow())) return;
  $("colDlg").close();
  if (sbOn()) loadHw();
  setStatus("데이터 수집 구성을 저장했습니다");
});
// 창의 구성을 저장한다(창은 닫지 않는다). 저장 버튼과 위치 다듬기 탭의 "저장하고 위치 다듬기"가 쓴다
async function colSaveNow() {
  if (!$("colForm").hidden) { $("colMsg").textContent = "수정 중인 그룹을 먼저 \"그룹 적용\" 또는 \"취소\"하십시오."; return false; }
  const form = readColForm();
  if (form.lines.some((ln) => !ln.name)) { $("colMsg").textContent = "라인 이름을 입력하십시오."; return false; }
  colEdit = form;
  if (!(await flushSave())) { $("colMsg").textContent = saveFailText(); return false; }
  const data = await api("/api/collection", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(colEdit) }, true);
  if (!data.ok) { $("colMsg").textContent = errorText(data); return false; }
  await load(false);
  const pins = Object.entries(colPins);              // 미리 보기에서 고른 집계 장치를 도면 배치에 적는다(items[].area)
  if (pins.length && S.layout) {
    for (const [i, gid] of pins) { const it = S.layout.items[+i]; if (!it) continue; if (gid) it.area = gid; else delete it.area; }
    changed();
    await flushSave();
    colPins = {};
  }
  return true;
}
$("colPicFile").addEventListener("change", async () => {
  const f = $("colPicFile").files[0];
  $("colPicFile").value = "";
  if (!f || !picName) return;
  const out = $("picDlg").open ? $("picMsg") : $("colMsg");   // 설비 이미지 창이 아니면(미리 보기의 "PLC 그림") 수정 창에 알린다
  if (tooBig(f)) { out.textContent = tooBig(f); return; }
  const data = await api("/api/collection/picture", { method: "POST",
    headers: { "X-Filename": encodeURIComponent(f.name), "X-Name": encodeURIComponent(picName) }, body: f }, true);
  if (!data.ok) { out.textContent = errorText(data); return; }
  await load(false);
  drawColPics();
  out.textContent = "\"" + picName + "\" 이미지를 업로드했습니다.";
  previewSoon();
});

// ---- 왼쪽: 고객사, 사업계획서 버전, 도면 ----
// 서버가 지금 보는 고객사·도면을 기억한다(/api/select). 바꿀 때는 화면의 배치를 먼저 저장하고 그림을 다시 받는다.
function readyPlans() { return S ? S.plans.filter((p) => p.status === "ready") : []; }
