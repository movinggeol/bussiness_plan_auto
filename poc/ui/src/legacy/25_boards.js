// ---------- 가운데 작업판 전환과 서버 그림 작업판(2.1 HW 구성도, 데이터 집계 포인트 탭) ----------
// 왼쪽 "도면"을 누르면 그 도면의 작업판(설치 위치도 탭, 데이터 집계 포인트 탭), "HW 구성도"를 누르면 HW 구성도(2.1) 작업판이 된다.
// HW 구성도와 데이터 집계 포인트: 서버가 자동 배치로 그린 그림(SB[board].img) 위에 상자마다 투명한 손잡이(hwSvg)를 겹친다.
// 상자를 끌면 옮긴 거리를 저장하고(hw_layout.json, collect_layout.json 의 그 도면) 서버가 다시 그린다. 화면과 문서에 넣는 그림이 같은 함수로 그려진다.
let hwLastDown = null;                      // 사진·명칭·설명 손잡이를 두 번 누름(시각) 알아보기
// 상자 안 이미지와 그 명칭은 함께 고르고 함께 옮긴다(2026-12-02 사용자 요청). 설명(text)은 따로
function hwPartGroup(id) {
  const m = /^(.+)#(pic|name)$/.exec(id || "");
  if (!m || !HW) return [id];
  const pair = [m[1] + "#pic", m[1] + "#name"].filter((x) => HW.boxes.some((b) => b.id === x));
  return pair.includes(id) ? pair : [id];
}
// 이미지와 명칭은 늘 붙어 있다(2026-12-03 사용자 결정): 고른 것에 둘 중 하나가 있으면 다른 하나도 넣는다(끌기·범위 고르기·Shift 누름)
// 새 그림을 받는 동안 상자를 누르지 못하게 한다(2026-12-03 사용자 점검: 실행 취소 뒤 상자는 새 자리로 바뀌었는데 그림은 아직 앞의 것이라
// 다음 끌기가 엉뚱한 상자(틀 이동, 프린터 크기)에 들어갔다). 그림을 다 받으면(읽지 못해도) 다시 누를 수 있다
let hwImgSeq = 0;
const hwImgBusy = () => $("hwSvg").style.pointerEvents === "none";
function hwSwapImg(b) {
  const img = $("hwImg"), svg = $("hwSvg"), seq = ++hwImgSeq;
  const done = () => { if (seq === hwImgSeq) svg.style.pointerEvents = ""; };
  svg.style.pointerEvents = "none";
  img.addEventListener("load", done, { once: true });
  img.addEventListener("error", done, { once: true });
  setTimeout(done, 8000);                          // 받기가 끝나지 않아도 오래 막지 않는다
  img.src = hwImgSrc(b);
}
function hwTieParts(ids) {
  return [...new Set(ids.flatMap((id) => hwPartGroup(id)))];
}
let HW = null, hwSel = [], hwDrag = null, hwZoom = 1, hwUndoStack = [], hwRedoStack = [];
let cSel = null;                                   // 데이터 집계 포인트 탭에서 고른 설비 표시(S.layout.items 의 번호)
// 작업판은 늘 위치 다듬기(2026-11-27 사용자 요청: 기본은 위치 다듬기로 보이고, '구성'의 기능과 모습은 '수정' 창의 미리 보기에서).
// 옛 '구성' 모드(작업판에서 빈 자리에 설비 놓기, 끌어 구성 바꾸기)는 2026-12-02 전사 점검 4단계에서 지웠다(늘 꺼져 있었다).
// 창 도구줄이 함께 쓰는 도우미(hwSlotClick, hwPutOn, hwMiniButtons 등)는 남겼다
let hwArm = null;                                  // 빈 자리에 놓으려고 고른 설비 {eq, kind}
function setBoard(b) {
  if (b !== board && (b === "hw" || b === "collect")) { HW = null; hwSel = []; hwUndoStack = []; hwRedoStack = []; hwZoom = 1; }
  board = b;
  applyBoard();
  renderWorkspace();
  if (sbOn()) loadHw();
}
function applyBoard() {
  const sb = sbOn(), hw = board === "hw";
  $("hwTools").hidden = !sb; $("layTools").hidden = sb;
  $("hwStage").hidden = !sb; $("stage").hidden = sb;
  $("checkHint").hidden = sb;
  $("drTabs").hidden = hw;
  hwArmSet(null); hwCloseMini();
  $("tabLayout").classList.toggle("on", board === "layout"); $("tabCollect").classList.toggle("on", board === "collect");
  // 보기 필터: ① 설치 위치에서만 집계 보기. ② 집계 포인트는 설비를 늘 보인다(2026-11-30 사용자 요청: '설비 보기' 체크는 없앤다)
  $("viewOpts").hidden = board !== "layout";
  $("viewZones").checked = viewZones;
  $("hwRenderLay").hidden = board !== "collect";
  $("hwRender").textContent = board === "collect" ? "새 창으로 띄우기 · 데이터 집계 포인트" : "새 창으로 띄우기";
  $("hwRender").title = hw ? "HW 구성도 그림을 만듭니다" : "설치 위치도와 데이터 집계 포인트 그림을 만듭니다";
  $("boardName").textContent = hw ? "HW 구성도" + (HW && HW.mode ? " · " + (HW.mode === "process" ? "공정별" : "그룹별") : "") : (S && S.drawing_name ? S.drawing_name : "도면");
  // 오른쪽 설비 목록: HW 구성도·집계 포인트에서는 좁은 목록(drawCompactList)과 그 작업판의 안내
  const wasSb = document.body.classList.contains("sbBoard");
  document.body.classList.toggle("sbBoard", sb);
  document.body.classList.toggle("hwBoard", hw);
  const hint = document.querySelector("#listBox > .hint");
  if (hint) {
    hint.dataset.base ??= hint.textContent;
    hint.textContent = hw ? "HW 구성도는 보기만 합니다. 구성과 위치는 '수정'을 눌러 창의 그림에서 수정합니다."
      : board === "collect" ? "'모두 집계'·'미집계'는 그 설비가 집계 포인트에 들었는지입니다. 미집계 설비는 상위 시스템에 이어지지 않습니다." : hint.dataset.base;   // 보기 전용 안내는 아래 '선택 항목'에 있다
  }
  if (board !== "collect") cSel = null;
  if (S && (sb || wasSb)) drawList();
  if (sb) { setPlacing(null); hwDrawSelection(); if (HW) drawHw(); } else { drawSelection(); if (S && S.drawing) sizeSvg(); loadOverlay(); }
  figViewSync();                                     // 올린 그림이 있는 그림은 작업판 위에 그 그림을 띄운다(2026-12-04)
}
// ---- 보기 필터(2026-11-30 사용자 결정): ① 설치 위치 단계에서 집계 원을 흐리게 겹쳐 본다(눌리지 않는다, 고치기는 ② 의 '수정').
// ② 집계 포인트 단계는 설비 표시를 늘 보인다(같은 날 사용자 요청으로 '설비 보기' 체크를 뺐다). 켜고 끈 것은 이 브라우저에 기억한다
$("viewZones").addEventListener("change", () => {
  viewZones = $("viewZones").checked;
  try { localStorage.setItem("bpa.viewZones", viewZones ? "1" : "0"); } catch (e) { /* 기억하지 못해도 화면은 바뀐다 */ }
  loadOverlay();
});
async function loadOverlay() {                      // 지금 도면의 집계 원(집계 그림 좌표)을 받아 도면 좌표로 겹쳐 그린다
  if (board !== "layout" || !viewZones || !S || !S.drawing) { OVL = null; drawOverlay(); return; }
  const id = S.drawing_id;
  ovlFor = id;
  const r = await api("/api/collect", undefined, true);
  if (board !== "layout" || !S || S.drawing_id !== id) return;
  OVL = r.ok && r.map ? r : null;
  drawOverlay();
}
function drawOverlay() {
  while (ovl.firstChild) ovl.removeChild(ovl.firstChild);
  if (!OVL || board !== "layout" || !viewZones) return;
  const m = OVL.map, f = m.f, X = (x) => x / f + m.x0, Y = (y) => (y - m.band) / f + m.y0;
  for (const b of OVL.boxes.filter((x) => x.kind === "area")) {
    el("ellipse", { cx: X(b.x + b.w / 2), cy: Y(b.y + b.h / 2), rx: b.w / 2 / f, ry: b.h / 2 / f, class: "ovlZone", "vector-effect": "non-scaling-stroke" }, ovl);
  }
}
// 같은 상태(S)·작업판의 그림 요청이 진행 중이고 그 뒤 쓰기 요청이 없었으면 그 요청을 함께 기다린다(2026-12-02 전사 점검: load() 가
// 부른 loadHw 를 기다리지 않고 호출한 쪽(hwRun 등)이 곧바로 다시 불러, 고칠 때마다 /api/hw 와 /img/hw 가 두 번 나갔다)
let hwLoading = null, apiPosts = 0;
function loadHw() {
  const q = hwFigQ(board) + (board === "hw" ? "|" + hwViewQ() : "");   // 그림 종류(그룹별·공정별)나 보기(수정2·기존 창)가 바뀌었으면 새로 받는다(2026-12-02 점검)
  if (hwLoading && hwLoading.S === S && hwLoading.board === board && hwLoading.q === q && hwLoading.posts === apiPosts) return hwLoading.p;
  const me = { S, board, q, posts: apiPosts };
  me.p = loadHwNow().finally(() => { if (hwLoading === me) hwLoading = null; });
  hwLoading = me;
  return me.p;
}
async function loadHwNow() {
  const b = board;
  // 도면 작업판에서도 불린다('수정' 창의 저장·동기화 colSyncSaved 등). 그림 작업판이 아니면 받을 것이 없다
  // (2026-12-01 브라우저 점검: SB[b] 가 없어 'reading api' 오류가 잡히지 않은 채 남았다)
  if (!SB[b]) return;
  const q = hwFigQ(b);
  // '수정2' 창은 좌표 배치, 기존 '수정' 창은 위치 조정 그림을 받는다(33_hw_canvas.js, docs/hw_canvas_plan.md)
  const vq = b === "hw" ? hwViewQ() : "", qs = [q, vq].filter(Boolean).join("&");
  const r = b === "hw" && hwCanvasOn() ? await hwCanvasPost({ do: "open" }) : await api(SB[b].api + (qs ? "?" + qs : ""), undefined, true);
  if (board !== b) return;                           // 받는 사이 작업판을 바꿨다
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  HW = r;
  if (b === "hw") $("boardName").textContent = "HW 구성도 · " + (HW.mode === "process" ? "공정별" : "그룹별");   // 지금 그리는 그림(2026-11-30)
  hwSel = hwSel.filter((id) => HW.boxes.some((x) => x.id === id));
  if (cSel != null && !(S.layout && S.layout.items[cSel])) cSel = null;
  if (b === "collect") drawList();                 // 설비 목록의 "영역 밖 n대"는 이 그림의 짝짓기(item_group)로 센다
  const noProc = b === "hw" && HW.mode === "process" && !HW.boxes.some((x) => x.kind === "frame");
  const empty = b === "collect" && !HW.has_drawing ? "도면 그림이 없습니다. 도면 그림을 업로드하십시오."
    : noProc ? "공정별 그림에 나오는 그룹이 없습니다. '수정'에서 그룹을 추가하고 공정을 선택하십시오."
    : HW.has_groups || b === "collect" ? "" : "수집 그룹이 없습니다. '수정' 창 왼쪽의 '그룹 추가'로 만드십시오.";   // 집계 탭은 원을 바로 만든다(빈 자리는 2026-11-30 부터 없다)
  $("hwEmpty").hidden = !empty;
  $("hwEmpty").textContent = empty;
  if (b === "collect" && !HW.has_drawing) $("hwImg").removeAttribute("src");
  else hwSwapImg(b);                               // 집계 탭: 설비는 화면이 그린다
  drawHw();
  if (cEditing()) drawColZones();                  // 데이터 집계 포인트 수정 창의 원 목록
}
// 배율 100% 의 크기: 데이터 집계 포인트 탭은 설치 위치도와 같이 그림 전체가 작업판에 들어가는 크기(2026-11-24 사용자 요청),
// HW 구성도는 작업판 너비에 맞춘 크기(실제 크기보다 키우지 않는다). 배율 범위도 집계 탭은 설치 위치도와 같다(50~800%).
function hwFit() {
  if (board === "collect") {                       // '수정' 창의 위치 탭으로 옮겨 왔으면 그 칸에 맞춘다
    const b = hwInDialog() ? $("hwStage") : $("stageWrap");
    return Math.min((b.clientWidth - 2) / HW.w, (b.clientHeight - 2) / HW.h);
  }
  return Math.min(1, ($("hwStage").clientWidth - 20) / (HW.w + 2 * (hwInDialog() ? hwPad() : 0) + colBeforeExtra()));   // 수정 전 그림을 왼쪽에 두면 둘 다 들어가게   // 기본 작업판은 그림에 맞춘다(여백은 확대할 때만)
}
// HW 구성도 위치 탭의 도화지 여백(2026-11-30 사용자 요청: 그림을 도화지 가운데라고 보고 둘레에 빈 곳을 둔다. 전에는 그림 가장자리가 작업판
// 끝이라 그림 왼쪽·위로 상자를 놓기 어려웠다). 그림 좌표는 그대로이고 보이는 영역만 넓힌다.
// 기본 작업판(보기만)은 100%(그림 맞춤)에서는 여백 없이, 확대하면 같은 여백(2026-12-01 사용자 요청: 확대하면 그림 끝까지만 이동할 수 있어 불편했다)
// 데이터 집계 포인트 작업판도 확대하면 같은 여백(같은 날 사용자 요청, 설치 위치도는 sizeSvg 가 따로 둔다)
function hwPad() {
  if (!HW) return 0;
  const on = board === "hw" ? hwInDialog() || hwZoom > 1.001 : board === "collect" && hwZoom > 1.001;
  return on ? Math.round(Math.max(HW.w, HW.h) * 0.25) : 0;
}
function hwZoomRange() { return board === "collect" ? [ZOOM_MIN, ZOOM_MAX] : [HW_ZOOM_MIN, HW_ZOOM_MAX]; }
function drawHw() {
  if (!HW) return;
  const c = $("hwCanvas"), sv = $("hwSvg");
  // 크기를 바꾸면 스크롤 막대가 생기거나 없어져 작업판 너비(hwFit)가 달라진다. 확대했다 100% 로 돌아올 때 남은 막대 때문에
  // 좁게 맞추던 문제(2026-11-24)를 막으려고 크기가 안정될 때까지 두 번까지 다시 맞춘다
  const P = hwPad();
  for (let i = 0; i < 3; i++) {
    const k = hwFit() * hwZoom, w = Math.round((HW.w + 2 * P) * k) + "px", h = Math.round((HW.h + 2 * P) * k) + "px";
    if (c.style.width === w && c.style.height === h) break;
    c.style.width = w; c.style.height = h;
  }
  {                                                  // 그림은 여백 안쪽(도화지 가운데)에
    const k = hwFit() * hwZoom, im = $("hwImg").style;
    im.left = Math.round(P * k) + "px"; im.top = Math.round(P * k) + "px";
    im.width = P ? Math.round(HW.w * k) + "px" : "100%"; im.height = P ? Math.round(HW.h * k) + "px" : "100%";
  }
  sv.setAttribute("viewBox", -P + " " + -P + " " + (HW.w + 2 * P) + " " + (HW.h + 2 * P));
  sv.innerHTML = "";
  for (const b of HW.boxes) {                        // 집계 영역은 타원 손잡이, 그 밖에는 사각형
    const cls = "hb" + (hwSel.includes(b.id) || (cEditing() && cZone && b.id === cAreaId(cZone)) ? " on" : "");
    // 지시선(ilink)은 선 자체를 누르는 자리로 둔다(2026-12-03 사용자 지시: 가운데 사각형 손잡이 없이 선 어디를 눌러도 도구줄)
    const r = b.kind === "area" ? el("ellipse", { cx: b.x + b.w / 2, cy: b.y + b.h / 2, rx: b.w / 2, ry: b.h / 2, class: cls, "data-hw": b.id }, sv)
      : b.kind === "ilink" && b.pts ? el("polyline", { points: b.pts.map((q) => q.join(",")).join(" "), class: cls + " ilk", "data-hw": b.id, "data-parent": "" }, sv)
      : el("rect", { x: b.x, y: b.y, width: b.w, height: b.h, class: cls + (b.parent ? " part" : "") + (b.kind === "link" ? " lk" : "") + (b.kind === "ilink" ? " ilk" : "") + (b.kind === "wire" ? " wr ax-" + b.axis : ""), "data-hw": b.id, "data-parent": b.parent || "" }, sv);
    const t = document.createElementNS("http://www.w3.org/2000/svg", "title");
    t.textContent = b.label;
    r.append(t);
  }
  if (board === "hw") groupBadges(sv, HW.boxes, S.collection.groups);
  if (board === "hw") zoneHints(sv, HW.boxes);       // 빈 구역 안내(화면에만)
  $("hwCanvas").classList.toggle("svgFrame", board === "collect" && !!HW.map);
  if (board === "collect" && HW.map && S && S.layout) drawCollectItems(sv);
  cZonePath(sv);                                     // 고른 집계 원이 집계되는 선(상위 시스템까지)
  cResizeHandles(sv);                                // 수정 창에서 고른 집계 원의 크기 점
  if (hwEditing() && !colRevertMode && hwSel.length === 1 && hwSizable(hwSel[0])) hwZoneHandles(sv);   // 원복할 상자를 고르는 동안은 크기 점 없음   // 고른 틀·설비 상자의 크기 점
  $("hwUndo").disabled = !hwUndoStack.length; $("hwRedo").disabled = !hwRedoStack.length;
  $("zoomReset").textContent = Math.round(hwZoom * 100) + "%";
  $("zoomOut").disabled = hwZoom <= hwZoomRange()[0]; $("zoomIn").disabled = hwZoom >= hwZoomRange()[1];
  c.classList.toggle("framed", board === "collect");          // 그림 영역을 설치 위치도처럼 회색 점선으로 보인다
  $("hwStage").classList.toggle("ro", board === "collect" && hwReadOnly());   // 보기 전용 집계 작업판: 손잡이가 반응하지 않는다
  if (colBeforeOn || $("hwStage").classList.contains("cmp")) colPlaceBefore();   // 수정 전 그림의 배율·자리를 지금 그림에 맞춘다
  hwDrawSelection();
  hwShowMini();
}
// 수집 그룹 번호(2026-11-27 사용자 요청: 그림의 수집 그룹이 각각 어느 것인지 모르겠다). 그룹의 첫 상자(집계 장치, 사람 입력 그룹은 입력 장치)
// 왼쪽 위에 "그룹 N"을 붙인다. N 은 수정 창의 그룹 카드 순서와 같다. 화면에만 보이고 그림·PPT·문서에는 넣지 않는다
// 요소가 없는 구역은 화면에만 안내 글을 둔다(2026-11-30 점검: 빈 구역이 무엇인지 알기 어려웠다). 그림·PPT·문서에는 넣지 않는다
function zoneHints(sv, boxes) {
  for (const z of boxes.filter((b) => b.kind === "zone" && !boxes.some((x) => x.frame === b.id))) {
    const t = el("text", { x: z.x + z.w / 2, y: z.y + z.h / 2 + 9, "font-size": 26, "text-anchor": "middle", class: "zhint", "pointer-events": "none" }, sv);
    t.textContent = "빈 구역 · 눌러서 요소 추가";
  }
}
function groupBadges(sv, boxes, groups) {
  groups.forEach((g, i) => {
    const b = boxes.find((x) => x.id === "group:" + g.id + "/collector") || boxes.find((x) => x.id === "manual:" + g.id);
    if (!b) return;
    const text = "그룹 " + (i + 1), w = 22 * text.length + 26;
    const gg = el("g", { class: "gno", "pointer-events": "none" }, sv);   // 누르기는 아래 상자로 간다
    el("rect", { x: b.x + 4, y: b.y + 4, width: w, height: 38, rx: 19 }, gg);
    el("text", { x: b.x + 4 + w / 2, y: b.y + 31, "font-size": 24, "text-anchor": "middle" }, gg).textContent = text;
  });
}
// 데이터 집계 포인트 탭의 설비 손잡이(2026-11-24 사용자 요청): 설치 위치도 탭과 같은 배치(S.layout.items)를 쓴다. 설치 지점·카드·지시선
// 토막을 끌면 그 배치를 고쳐 저장하고(두 탭이 함께 바뀐다) 집계 그림을 다시 받는다. HW.map 은 도면 좌표 -> 집계 그림 좌표 변환이다.
function cpt(x, y) { const m = HW.map; return [(x - m.x0) * m.f, (y - m.y0) * m.f + m.band]; }
function drawCollectItems(sv) {
  // 설비 표시는 화면이 그린다(서버 그림은 /img/collect?items=0 으로 설비를 빼고 받는다). 끄는 동안 표시가 바로 따라오고,
  // 놓으면 곧바로 새 자리에 그린 뒤 집계 영역·선만 서버가 다시 그린다(2026-11-24 사용자 요청: 설치 위치도처럼 자연스럽고 빠르게).
  // 도면 좌표로 그리도록 집계 그림 좌표 변환(HW.map)을 묶음(root)의 transform 으로 건다.
  const m = HW.map, f = m.f, card = cardSize(), u = card / BASE, h = card / 2;
  const root = el("g", { transform: "translate(" + (-m.x0 * f) + " " + (m.band - m.y0 * f) + ") scale(" + f + ")" }, sv);
  const vis = el("g", { "pointer-events": "none" }, root), hand = el("g", {}, root);
  const byId = new Map(S.equipment.filter((e) => e.number).map((e) => [e.id, e]));
  const zoneIdx = cEditing() && cZone ? cMembers(cZone) : [];
  const cardGroup = (parent, e, col, x, y, cv) => {        // 카드: 흰 바탕, 점선 테두리, 설비 그림, 왼쪽 위 번호(설치 위치도와 같은 모양)
    const g = el("g", { transform: "translate(" + x + " " + y + ")", "data-cv": cv }, parent);
    el("rect", { x: -h, y: -h, width: card, height: card, fill: "#fff", stroke: col, "stroke-width": 2 * u, "stroke-dasharray": 4 * u + " " + 3 * u }, g);
    if (e.has_image) {
      const im = el("image", { "data-img": "eq/" + e.id, x: -h + 9 * u, y: -h + 9 * u, width: card - 12 * u, height: card - 12 * u }, g);
      if (imgUrl["eq/" + e.id]) im.setAttribute("href", imgUrl["eq/" + e.id]); else wantImage("eq/" + e.id, "/img/eq/" + encodeURIComponent(e.id));
    }
    el("circle", { cx: -h + 7 * u, cy: -h + 7 * u, r: 9 * u, fill: col, stroke: "#fff", "stroke-width": u }, g);
    el("text", { x: -h + 7 * u, y: -h + 11 * u, "font-size": 11 * u, "font-weight": "bold", "text-anchor": "middle", fill: inkOn(col) }, g).textContent = e.number;
  };
  S.layout.items.forEach((it, i) => {
    const e = byId.get(it.eq);
    if (!e) return;                                  // 범례에 없는 설비는 그림에 그리지 않는다
    const col = colorOf(it.kind);
    const add = (tag, attrs, part, k) => {
      const grp = HW.item_group || {}, mine = cSel != null && grp[cSel] && grp[i] === grp[cSel];
      const zon = part !== "seg" && (cPick.includes(i) || zoneIdx.includes(i));    // 수정 창: 원 만들기로 고른 설비, 고른 원에 든 설비
      const r = el(tag, { ...attrs, class: "hi" + (part === "seg" ? " seg" : "") + (zon || (part !== "seg" && i === cSel) ? " on" : part !== "seg" && mine && i !== cSel ? " mate" : ""),
        "data-item": i, "data-part": part, "data-k": k == null ? "" : k }, hand);
      if (part === "seg") r.setAttribute("stroke-width", 10 * u);
      const t = document.createElementNS(NS, "title");
      t.textContent = e.name;
      r.append(t);
    };
    if (isCard() && it.cx != null) {                 // 번호+사진(지시선): 선 -> 설치 지점 -> 카드
      const pts = routeOf(it);
      const line = el("g", { stroke: col, "stroke-width": 2 * u, "stroke-dasharray": leaderDash(u), fill: "none", "data-cv": i + ":seg" }, vis);
      drawLeader(line, pts, 9 * u);
      el("rect", { x: it.x - 6 * u, y: it.y - 6 * u, width: 12 * u, height: 12 * u, fill: col, stroke: "#fff", "stroke-width": u, "data-cv": i + ":anchor" }, vis);
      cardGroup(vis, e, col, it.cx, it.cy, i + ":card");
      for (let k = 0; k + 1 < pts.length; k++) add("line", { x1: pts[k][0], y1: pts[k][1], x2: pts[k + 1][0], y2: pts[k + 1][1] }, "seg", k);
      add("rect", { x: it.cx - h, y: it.cy - h, width: card, height: card }, "card");
      add("circle", { cx: it.x, cy: it.y, r: 10 * u }, "anchor");
    } else if (isPhoto()) {                          // 번호+사진: 설치 자리에 카드
      cardGroup(vis, e, col, it.x, it.y, i + ":item");
      add("rect", { x: it.x - h, y: it.y - h, width: card, height: card }, "item");
    } else {                                         // 번호 표시
      const g = el("g", { transform: "translate(" + it.x + " " + it.y + ")", "data-cv": i + ":item" }, vis);
      el("circle", { r: DOT_R * u, fill: col, stroke: "#fff", "stroke-width": 1.5 * u }, g);
      el("text", { y: DOT_R * u * 0.36, "font-size": DOT_R * u, "font-weight": "bold", "text-anchor": "middle", fill: inkOn(col) }, g).textContent = e.number;
      add("circle", { cx: it.x, cy: it.y, r: (DOT_R + 1) * u }, "item");
    }
  });
  updateCollectFrame(null);
}
// 경계선(2026-11-24 사용자 요청: 요소가 밖으로 나가면 경계선도 그만큼 커지게): 서버 그림 영역과 설비 표시(설치 위치도와 같은
// contentBoxes 규칙, 여백 8u)를 모두 감싸는 점선. 끄는 동안에는 옮긴 사본(tmp)으로 다시 잰다. 저장 뒤 서버 그림이 넓어지면 둘이 같아진다.
function updateCollectFrame(i, tmp) {
  const sv = $("hwSvg");
  if (!HW || !HW.map) return;
  const items = S.layout.items, keep = i == null ? null : items[i];
  if (keep) items[i] = tmp;
  let boxes;
  try { boxes = contentBoxes(); } finally { if (keep) items[i] = keep; }
  // 서버(layout.canvas_bounds)와 같은 규칙: 지금 그림의 도면 영역 밖으로 나간 것만, 나간 끝에서 여백 8u 를 더해 넓힌다
  const m = HW.map, pad = 8 * cardSize() / BASE;
  const base = [m.x0, m.y0, m.x0 + HW.w / m.f, m.y0 + (HW.h - m.band) / m.f];
  let [bx0, by0, bx1, by1] = base;
  for (const [a, b, c, d] of boxes) {
    if (a < base[0]) bx0 = Math.min(bx0, a - pad);
    if (b < base[1]) by0 = Math.min(by0, b - pad);
    if (c > base[2]) bx1 = Math.max(bx1, c + pad);
    if (d > base[3]) by1 = Math.max(by1, d + pad);
  }
  const [x0, q0] = cpt(bx0, by0), [x1, y1] = cpt(bx1, by1), y0 = Math.min(0, q0);
  let fr = sv.querySelector("#cFrame");
  if (!fr) fr = el("rect", { id: "cFrame", "vector-effect": "non-scaling-stroke" }, sv);
  for (const [k, v] of Object.entries({ x: x0, y: y0, width: x1 - x0, height: y1 - y0 })) fr.setAttribute(k, v);
}
// 설비 손잡이를 놓았을 때: 옮긴 거리를 도면 좌표로 바꿔 설치 위치도와 같은 함수로 고친다(카드, 설치 지점, 지시선 토막, 숫자원이면 설비 전체).
async function moveCollectItem(d) {
  const it = S.layout.items[d.i], f = HW.map.f;
  const dx = Math.round(d.dx / f), dy = Math.round(d.dy / f);
  // 수정 창: 누르기만 했으면 원 만들기로 고르거나 고른 원에 넣고 뺀다. 화면 3픽셀 미만의 떨림도 누르기다(2026-12-04 사용자 요청: 포인트를 고른 채
  // 안의 설비 점을 누르면 빠져야 하는데, 누를 때의 작은 움직임이 옮기기로 쳐져 점만 조금 움직였다)
  if (it && cEditing() && cTap(d)) { cClickItem(d.i); return; }
  if (!it || (!dx && !dy)) { cSel = it ? d.i : null; hwSel = []; drawHw(); return; }   // 누르기만 했으면 고른다(같은 원의 설비도 옅게 보인다)
  cSel = d.i;
  const before = clone(S.layout.items);
  if (d.part === "card") moveCard(it, dx, dy);
  else if (d.part === "anchor") moveAnchor(it, dx, dy);
  else if (d.part === "seg") { moveSegment(it, d.k, dx, dy); tidyBends(it); }
  else moveItem(it, dx, dy);
  changed();
  hwUndoStack.push({ __items: before }); hwRedoStack = [];
  drawHw();                                        // 새 자리에 곧바로 그린다. 집계 영역·선은 저장 뒤 서버가 다시 그린다
  if (await flushSave()) await loadHw();
}
function hwDrawSelection() {
  $("colAutoAll").textContent = !colRevertMode ? "원복 선택" : "원복 (" + (hwSel.length ? hwSel.length + "개" : "전체") + ")";   // 2026-12-02 사용자 지시
  if (!sbOn()) return;
  const box = $("sel");
  box.innerHTML = "";
  const info = document.createElement("span");
  const picked = HW ? HW.boxes.filter((b) => hwSel.includes(b.id)) : [];
  const where = board === "hw" ? "HW 구성도" : "데이터 집계 포인트";
  info.textContent = picked.length ? picked.map((b) => b.label).join(", ") + " 선택"
    : hwReadOnly() ? "보기 전용입니다. " + (board === "collect" ? "집계 포인트와 위치" : "구성과 위치") + "는 도구 줄의 '수정'에서 수정합니다."
    : board === "collect" ? "집계 포인트·설비·상위 시스템을 끌어 옮깁니다. 선 위의 통신 표기는 눌러서 수정합니다."
    : where + "에서 상자를 선택하십시오. 끌어서 옮깁니다. 이미지·명칭·설명은 두 번 눌러 따로 옮깁니다.";
  if (!hwReadOnly()) box.append(info);              // 보기 전용 작업판에는 고를 것이 없어 칸을 숨긴다(아래 알림만, 2026-12-01)
  const notes = [];
  if (board === "collect" && HW && !picked.length) {   // 그림에 들지 않는 그룹을 알린다
    if (HW.unplaced && HW.unplaced.length) notes.push("수집 장치를 도면에 배치하지 않은 그룹 " + HW.unplaced.length + "개는 위쪽에 글자로 둡니다.");
    if (HW.skipped && HW.skipped.length) notes.push("다른 도면에 배치된 그룹 " + HW.skipped.length + "개는 그 도면에서 봅니다.");
    for (const n of notes) { const s = document.createElement("span"); s.textContent = n; box.append(s); }
  }
  $("infoBox").classList.toggle("hasNotes", notes.length > 0);
}
function hwOffsets() { return hwOffsetsOf(HW); }   // 위치 조정과 구역 크기("size:<틀>", 구성 탭)
function hwOffsetsOf(h) {                          // 받은 그림(h)의 위치 조정(수정 창의 열었을 때 상태에도 쓴다)
  const o = {};
  for (const b of h.boxes) {
    if (b.offset) o[b.id] = { dx: b.offset.dx, dy: b.offset.dy };
    if (b.size) o["size:" + b.id] = { dx: b.size.dx, dy: b.size.dy };
  }
  return o;
}
