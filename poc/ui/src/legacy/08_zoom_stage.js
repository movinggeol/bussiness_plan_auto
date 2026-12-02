// 확대·축소: 배율 1 은 도면 전체가 가운데 영역에 들어가는 크기다. (cx, cy)는 화면에서 그대로 둘 점이다.
// 확대·축소: 배율 1 은 작업 영역 전체가 가운데 영역에 들어가는 크기다. (cx, cy)는 화면에서 그대로 둘 점이다.
function setZoom(z, cx, cy) {
  const sr = stage.getBoundingClientRect();
  if (cx == null) { cx = sr.left + stage.clientWidth / 2; cy = sr.top + stage.clientHeight / 2; }
  const r0 = svg.getBoundingClientRect();
  const fx = r0.width ? (cx - r0.left) / r0.width : 0.5, fy = r0.height ? (cy - r0.top) / r0.height : 0.5;
  zoom = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z));
  sizeSvg();
  const r1 = svg.getBoundingClientRect();
  stage.scrollLeft += r1.left + fx * r1.width - cx;
  stage.scrollTop += r1.top + fy * r1.height - cy;
}
stage.addEventListener("wheel", (ev) => {
  ev.preventDefault();
  const dy = ev.deltaMode === 1 ? ev.deltaY * 33 : ev.deltaY;
  setZoom(zoom * Math.exp(-dy * 0.0015), ev.clientX, ev.clientY);
}, { passive: false });
$("zoomIn").addEventListener("click", () => sbOn() ? setHwZoom(hwZoom * ZOOM_STEP) : setZoom(zoom * ZOOM_STEP));
$("zoomOut").addEventListener("click", () => sbOn() ? setHwZoom(hwZoom / ZOOM_STEP) : setZoom(zoom / ZOOM_STEP));
$("zoomReset").addEventListener("click", () => sbOn() ? setHwZoom(1) : setZoom(1));
// 도면 영역의 크기가 바뀌면(창 크기 변경, 머리줄 줄 수 변화, 안내 띠 표시) 같은 배율로 다시 맞춘다.
new ResizeObserver(() => { if (S) setZoom(zoom); }).observe($("stageWrap"));

// 표시 방식과 크기
$("cardSize").addEventListener("input", () => {            // 미는 동안에는 도면만 다시 그린다
  S.layout.card = +$("cardSize").value;
  $("cardAuto").disabled = false;
  drawStage(); markSelection();
});
$("cardSize").addEventListener("change", () => changed());
$("cardAuto").addEventListener("click", () => { delete S.layout.card; syncViewControls(); changed(); });
// 카드 방식으로 바꾸면 카드 위치가 없는 설비(번호 방식에서 놓은 설비)에 카드를 위에 붙인다. 사용자가 "사진 숨김"을 고른 설비(nocard)는 그대로 둔다.
$("style").addEventListener("change", () => {
  S.layout.style = $("style").value;
  if (isCard()) for (const it of S.layout.items) if (it.cx == null && !it.nocard) { it.cx = it.x; it.cy = it.y - Math.round(1.6 * cardSize()); }
  syncViewControls(); changed(); drawGhost();
});
$("leader").addEventListener("change", () => { S.layout.leader = $("leader").value; changed(); drawGhost(); });

// 꾸밈 도면 요소: 제목, 신규·기존 범례, 설치 장비 목록. 그림 영역의 알맞은 자리에 놓고 고른 상태로 둔다.
$("addEl").addEventListener("change", () => {
  const type = $("addEl").value;
  $("addEl").value = "";
  if (!type || !S.drawing) return;
  const u = cardSize() / BASE, cv = { x: 0, y: 0, w: S.drawing.w, h: S.drawing.h };     // 도면 둘레의 여백에 배치하는다
  const e = { type, x: 0, y: Math.round(-36 * u), size: Math.round(11 * u) };
  if (type === "text") { e.size = Math.round(20 * u); e.text = "장비 설치 위치도"; e.y = Math.round(-44 * u); }   // 도면 위
  if (type === "key") e.x = Math.round(cv.w - 260 * u);                          // 도면 오른쪽 위
  if (type === "list") { e.w = Math.round(cv.w); e.y = Math.round(cv.h + 12 * u); }   // 도면 아래에 도면 너비만큼
  S.layout.elements.push(e);
  selected = { type: "el", index: S.layout.elements.length - 1 };
  changedElement();
});

// 목록에서 끌어 놓기: 캔버스 밖 배경(#stage)에 놓아도 그 자리에 배치된다(작업 영역이 넓어진다). svg 의 놓기도 여기로 올라온다.
stage.addEventListener("dragover", (ev) => ev.preventDefault());
stage.addEventListener("drop", (ev) => {
  ev.preventDefault();
  if (!S.drawing) return;
  let d;
  try { d = JSON.parse(ev.dataTransfer.getData("text/plain")); } catch (e) { return; }
  if (!d || !d.eq || !canPlace(d.eq, d.kind)) return;
  const p = pt(ev);
  S.layout.items.push({ eq: d.eq, kind: d.kind, x: p.x, y: p.y });
  selected = { type: "item", items: [S.layout.items.length - 1] };
  changed();
});
// 캔버스 밖 배경(#stage)도 작업판이다(2026-11-24 사용자 요청): 누르기로 배치, 가운데 단추·Space 로 화면 이동, 배치 미리 보기.
// 배치한 설비가 캔버스 밖이면 작업 영역과 그림 영역이 넓어진다(updateWorkspace, canvasBounds).
stage.addEventListener("mousedown", (ev) => { if (ev.target === stage) ev.preventDefault(); });
stage.addEventListener("pointerdown", (ev) => {
  if (ev.target !== stage || !S || !S.drawing || drag) return;
  if (placing && ev.button === 0) { ev.preventDefault(); placeAt(pt(ev)); return; }
  if (ev.button === 1 || ev.button === 0) {                  // 도면 바깥 배경: 왼쪽·가운데 단추로 끌어 화면 이동(2026-11-27 사용자 요청)
    ev.preventDefault();
    drag = { type: "pan", cx: ev.clientX, cy: ev.clientY, sl: stage.scrollLeft, st: stage.scrollTop };
    svg.setPointerCapture(ev.pointerId);                       // 이동은 svg 의 pointermove·endDrag 가 처리한다
  }
});
stage.addEventListener("pointermove", (ev) => { if (ev.target === stage && placing && !drag) { hover = pt(ev); drawGhost(); } });
stage.addEventListener("pointerleave", () => { if (hover) { hover = null; drawGhost(); } });
stage.addEventListener("contextmenu", (ev) => { if (placing && ev.target === stage) { ev.preventDefault(); setPlacing(null); } });
// 브라우저의 기본 동작(끄는 중 가장자리 자동 스크롤, 글자 선택, 가운데 단추 스크롤)이 끌기와 겹치지 않게 막는다.
svg.addEventListener("mousedown", (ev) => ev.preventDefault());
svg.addEventListener("dblclick", (ev) => {           // 도면 이름표를 두 번 누르면 이름 수정
  const fr = ev.target.closest && ev.target.closest(".frLabel");
  if (fr) openDrawing(fr.getAttribute("data-frame"));
});
