"use strict";
// 설치 위치도 배치 화면. 설계와 동작 규칙은 docs/layout_tool.md 에 적는다.
const NS = "http://www.w3.org/2000/svg";
const API_VERSION = 48;   // 서버(layout_server.py 의 API_VERSION)와 같아야 한다. 다르면 서버를 다시 실행하라고 알린다
const BASE = 46;           // 표시 크기의 기본값(layout.py 의 CARD). 도면 위 요소의 크기는 모두 (표시 크기 / BASE) 배율로 그린다
const DOT_R = 13;          // 번호 점의 반지름(BASE 기준). layout.py 의 DOT_R 과 같다
const ZOOM_MIN = 0.5, ZOOM_MAX = 8, ZOOM_STEP = 1.25;
const HISTORY_MAX = 100;
const RETRY_MS = 5000;     // 저장에 실패했을 때 다시 시도하는 간격
const OFFLINE = "서버에 연결하지 못했습니다. 설비편집 프로그램이 실행 중인지 확인하십시오.";
let S = null;              // 서버 상태
let selected = null;       // null | {type:"el", index} | {type:"item", items:[번호…]} (마지막이 방금 고른 것)
let drag = null;           // 끌기 정보
let saveTimer = null, retryTimer = null;
let unsaved = false;       // 서버에 저장하지 못한 변경이 있다
let zoom = 1;              // 1 = 도면 전체가 화면에 맞는 크기
let undoStack = [], redoStack = [], lastSnap = "";   // 배치의 이전 상태들
let lastChange = { key: "", time: 0 };               // 방향키처럼 이어지는 변경을 실행 취소 한 단계로 묶는 데 쓴다
let itemNodes = [], elNodes = [];                    // 도면 위 요소. 끄는 동안에는 다시 만들지 않고 위치만 바꾼다
const fetching = new Set();                          // 받고 있는 그림(같은 그림을 두 번 받지 않는다)
const EL_NAMES = { text: "글자", key: "신규·기존 범례", list: "설치 장비 목록" };
let board = "layout";      // 가운데 작업판: layout(도면의 2.3 설치 위치도) | collect(그 도면의 데이터 집계 포인트 탭) | hw(2.1 HW 구성도)
// 서버가 그린 그림 위에 손잡이를 겹치는 작업판(HW 구성도, 데이터 집계 포인트)의 주소. 두 작업판이 같은 코드(loadHw·drawHw·saveHw)를 쓴다
const SB = { hw: { api: "/api/hw", save: "/api/hw/layout", img: "/img/hw" },
  collect: { api: "/api/collect", save: "/api/collect/layout", img: "/img/collect" } };
function sbOn() { return board === "hw" || board === "collect"; }
// 보기 필터(2026-11-30, 아래 loadOverlay): ① 에서 집계 원 겹쳐 보기, ② 에서 설비 표시 보기. OVL: 겹쳐 그릴 집계 그림, ovlFor: 받은 도면
const viewPref = (k, d) => { try { const v = localStorage.getItem(k); return v == null ? d : v === "1"; } catch (e) { return d; } };
let viewZones = viewPref("bpa.viewZones", true), OVL = null, ovlFor = null;
// HW 구성도 작업판이 그리는 그림(2026-11-30 두 그림 분리): null 이면 사업계획서에 넣는 그림, '수정' 창에서 고칠 그림을 고르면 group | process
let hwFig = null;
const hwFigQ = (b) => (b === "hw" && hwFig ? "fig=" + hwFig : "");
let clipboard = [], pasteCount = 0;                  // 복사한 설비 표시
let quoteQty = {};         // 견적서의 설비별 수량 {식별자: 수량}
const imgUrl = {};         // 받아 둔 그림(도면, 설비). 다시 그릴 때 서버에 다시 요청하지 않는다

const $ = (id) => document.getElementById(id);
// 확인 창(#askDlg). 브라우저 기본 확인창(confirm) 대신 쓴다(2026-12-02 사용자 점검: 앱에 내장된 브라우저에서는 기본 확인창이 저절로
// 취소되어 복원이 되지 않았다). '확인'이면 true, '취소'·Esc 면 false 를 돌려준다(await ask(...)). 이미 떠 있으면 앞의 질문은 취소로 끝낸다
let askDone = null;
// opts(2026-12-04 기능 점검: 지우거나 옮기는 확인창도 Enter 한 번에 실행됐다): ok·no 단추 글, safe 면 처음 포커스를 '취소' 쪽에 둔다
function ask(text, opts = {}) {
  if (askDone) askDone(false);
  $("askText").textContent = text;
  $("askOk").textContent = opts.ok || "확인";
  $("askNo").textContent = opts.no || "취소";
  return new Promise((resolve) => {
    askDone = (v) => { askDone = null; if ($("askDlg").open) $("askDlg").close(); resolve(v); };
    $("askDlg").showModal();
    $(opts.safe ? "askNo" : "askOk").focus();
  });
}
$("askOk").addEventListener("click", () => { if (askDone) askDone(true); });
$("askNo").addEventListener("click", () => { if (askDone) askDone(false); });
$("askDlg").addEventListener("close", () => { if (askDone) askDone(false); });
const svg = $("svg");
const stage = $("stage");

function el(name, attrs, parent) {
  const e = document.createElementNS(NS, name);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
// 흰 사각형: 그림 영역(이미지 생성·사업계획서 반영에 들어가는 범위). 그 밖의 회색은 작업 영역으로, 도면 밖에도 배치할 수 있게 넓혀 둔 곳이다.
const outRect = el("rect", { fill: "#fff", stroke: "#9aa0aa", "stroke-dasharray": "6 4", "vector-effect": "non-scaling-stroke", "pointer-events": "none" }, svg);
const bg = el("image", { x: 0, y: 0 }, svg);      // 도면 그림은 한 번만 만들고 계속 쓴다
const ovl = el("g", { "pointer-events": "none", class: "ovl" }, svg);   // ① 설치 위치 단계에서 겹쳐 보는 집계 원(고칠 수 없음, 2026-11-30)
const layer = el("g", {}, svg);                   // 설비는 이 안에 그린다
const ghost = el("g", { "pointer-events": "none", visibility: "hidden", opacity: 0.6 }, svg);   // 누르기로 배치할 때 놓일 모양 미리 보기
let placing = null;        // 누르기로 배치: {eq, kind}. 설비 목록의 "신규"·"기존"을 누르면 켜지고, 도면을 누를 때마다 하나씩 배치하는다
let hover = null;          // 도면 위 마우스 위치(도면 좌표). 미리 보기에 쓴다

// bad: true 는 오류, "guide" 는 할 일 안내. 둘 다 아니면(방금 한 작업 알림) 글은 넣되 보이지 않는다(2026-11-27 사용자 요청)
function setStatus(text, bad) {
  $("status").textContent = text;
  $("status").title = text;              // 잘려 보일 때 전체 문장을 볼 수 있게 한다
  $("status").classList.toggle("bad", bad === true);
  $("status").classList.toggle("guide", bad === "guide");
  // 좁은 화면에서는 상태 칸이 몇 픽셀만 남아 오류·안내를 읽을 수 없다(2026-12-04 기능 점검: 880px 이하에서 폭 6px). 그때는 아래 알림으로도 띄운다
  if (bad && text && $("status").clientWidth < 160) notice(text);
}
// 창 안 안내 칸에 실패를 굵은 빨강으로 보인다(2026-12-03 사용자 지적: '사업계획서에서 가져오기' 실패가 창 맨 아래 작은 글씨라 알아차리지 못했다).
// 그 칸의 글이 다음에 바뀌면 보통 모양으로 돌아간다
function failText(id, text) {
  const e = $(id);
  e.textContent = text;
  e.classList.add("bad");
  const mo = new MutationObserver(() => { e.classList.remove("bad"); mo.disconnect(); });
  mo.observe(e, { childList: true, characterData: true, subtree: true });
}
function colorOf(kind) { return kind === "new" ? S.new_color : S.existing_color; }
function cardSize() { return S.layout.card || autoCard(); }          // 표시 크기(번호 점 지름의 기준). 정하지 않았으면 자동 크기
// 자동 크기(layout.auto_card 와 같다, 2026-11-27 사용자 요청): 도면 너비에 비례한 크기(S.auto_card)에서 시작해, 자동 배치가 방 크기에
// 맞춰 정한 표시 지름(fit)이 있으면 지금 표시 방식으로 그 지름이 되는 크기보다 크지 않게 한다. 사진 방식은 카드 한 변, 그 밖은 번호 원 지름
function autoCard() {
  const fit = S.layout.fit;
  if (!(fit > 0)) return S.auto_card;
  const per = styleOf() === "photo" ? 1 : 2 * DOT_R / BASE;
  return Math.round(Math.max(20, Math.min(S.auto_card, fit / per)));
}
// dot(번호 표시, 기본) | photo(번호+사진: 설치 자리에 사진 카드, 지시선 없음, 2026-11-24) | card(번호+사진(지시선))
function styleOf() { return ["card", "photo"].includes(S.layout.style) ? S.layout.style : "dot"; }
function isCard() { return styleOf() === "card"; }     // 지시선이 있는 방식(카드 위치 cx, cy 를 쓴다)
function isPhoto() { return styleOf() === "photo"; }
function leaderOf() { return S.layout.leader === "solid" ? "solid" : "dash"; }   // 지시선 모양: dash(점선, 기본) | solid(직선). layout.leader_of
function leaderDash(u) { return leaderOf() === "solid" ? "none" : 5 * u + " " + 4 * u; }
function clone(o) { return JSON.parse(JSON.stringify(o)); }
// 카드 방식: 설치 위치(x, y)는 설치 지점, 카드는 cx, cy 에 둔다(없으면 설치 위치에 둔다). layout.py 의 card_center·auto_bends·route_of 와 같다.
function cardPos(it) { return it.cx != null ? { x: it.cx, y: it.cy } : { x: it.x, y: it.y }; }
function hasCard(it) { return isCard() && it.cx != null; }               // 카드 방식에서 "사진 표시"인 설비. 아니면 번호 표시 그린다
function autoBends(it) {
  const c = cardPos(it);
  if (c.x === it.x) return [];
  const m = Math.round((c.y + it.y) / 2);
  return [[c.x, m], [it.x, m]];
}
function routeOf(it) { const c = cardPos(it); return [[c.x, c.y], ...clone(it.bends || autoBends(it)), [it.x, it.y]]; }
function shown(it) { return hasCard(it) ? cardPos(it) : { x: it.x, y: it.y }; }  // 설비를 화면에 대표로 보이는 자리(photo 는 설치 자리)
function margin() { return S.layout.margin || { top: 0, right: 0, bottom: 0, left: 0 }; }
// 그림에 들어가는 것들의 상자. layout.py 의 content_boxes 와 같은 규칙이다.
function contentBoxes() {
  const card = cardSize(), u = card / BASE, out = [];
  const known = new Set(S.equipment.map((e) => e.id));
  const items = S.layout.items.filter((it) => known.has(it.eq));
  const r = (DOT_R + 1) * u, h = card / 2;
  for (const it of items) {
    if (isPhoto()) { out.push([it.x - h - 2 * u, it.y - h - 2 * u, it.x + h, it.y + h]); continue; }   // 설치 자리의 카드
    if (!hasCard(it)) { out.push([it.x - r, it.y - r, it.x + r, it.y + r]); continue; }
    const c = cardPos(it);
    out.push([c.x - h - 2 * u, c.y - h - 2 * u, c.x + h, c.y + h]);         // 왼쪽 위 번호이 카드 밖으로 2u 나온다
    for (const [x, y] of routeOf(it)) out.push([x - 7 * u, y - 7 * u, x + 7 * u, y + 7 * u]);
  }
  S.layout.elements.forEach((e, i) => { const b = S.element_boxes[i]; if (b) out.push([e.x, e.y, e.x + b.w, e.y + b.h]); });
  return out;
}
// 그림 영역 [x0, y0, x1, y1]: 도면과 여백이 기본이고, 밖으로 나간 것이 있으면 그쪽을 넓힌다(layout.py 의 canvas_bounds).
function canvasBounds() {
  const m = margin(), W = S.drawing.w, H = S.drawing.h, pad = 8 * cardSize() / BASE;
  const base = [-m.left, -m.top, W + m.right, H + m.bottom];
  let [x0, y0, x1, y1] = base;
  for (const [a, b, c, d] of contentBoxes()) {
    if (a < base[0]) x0 = Math.min(x0, a - pad);
    if (b < base[1]) y0 = Math.min(y0, b - pad);
    if (c > base[2]) x1 = Math.max(x1, c + pad);
    if (d > base[3]) y1 = Math.max(y1, d + pad);
  }
  return [Math.floor(x0), Math.floor(y0), Math.ceil(x1), Math.ceil(y1)];
}
function canvasBox() {                                                 // 그림 영역(도면 좌표)
  if (!S || !S.drawing) return { x: 0, y: 0, w: 800, h: 300 };
  const [x0, y0, x1, y1] = canvasBounds();
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}
// 작업 영역: 그림 영역보다 넓게 두어 도면 밖에도 배치할 수 있게 한다. 놓은 것이 가장자리로 가면 넓어지고, 새로 열면 다시 정한다.
let ws = null;                                                         // [x0, y0, x1, y1] (도면 좌표)
// 기본 여백: 도면의 긴 변 × 0.15(최소 80). 화면에서 배치할 수 있는 흰 캔버스이며, 그림에는 놓은 것이 있는 곳까지만 들어간다.
function canvasMargin() { return Math.max(80, Math.round(0.15 * Math.max(S.drawing.w, S.drawing.h))); }
function wsSize() { return ws ? { w: ws[2] - ws[0], h: ws[3] - ws[1] } : { w: 800, h: 300 }; }
function fitScale() {                                                  // 배율 100% 에서 도면 좌표 1 이 차지하는 화면 픽셀
  const box = $("stageWrap"), s = wsSize();
  return Math.min((box.clientWidth - 2) / s.w, (box.clientHeight - 2) / s.h);
}
function sizeSvg() {
  const s = wsSize(), f = fitScale();
  svg.style.width = Math.floor(s.w * f * zoom) + "px";
  svg.style.height = Math.floor(s.h * f * zoom) + "px";
  // 확대해 그림이 작업판보다 커진 쪽에는 둘레에 여백(작업판의 1/4)을 둔다(2026-12-01 사용자 요청: 확대하면 그림 끝까지만 이동되어 불편했다.
  // 배율이 작을 때처럼 그림 둘레가 보이게. HW 작업판의 hwPad 와 같은 뜻). 들어맞는 쪽은 여백 없이 가운데
  const wv = $("stageWrap").clientWidth - 2, hv = $("stageWrap").clientHeight - 2;   // 여백을 뺀 바깥 크기(fitScale 과 같은 기준)
  const px = s.w * f * zoom > wv + 1 ? Math.round(wv / 4) : 0, py = s.h * f * zoom > hv + 1 ? Math.round(hv / 4) : 0;
  stage.style.padding = py + "px " + px + "px";
  frameLabelSize();
  $("zoomReset").textContent = Math.round(zoom * 100) + "%";
  $("zoomOut").disabled = zoom <= ZOOM_MIN;
  $("zoomIn").disabled = zoom >= ZOOM_MAX;
}
function updateWorkspace() {
  if (!S.drawing) { ws = null; svg.setAttribute("viewBox", "0 0 800 300"); return; }
  const m = canvasMargin(), [x0, y0, x1, y1] = canvasBounds(), pad = 8 * cardSize() / BASE;
  const need = [Math.min(-m, x0 - pad), Math.min(-m, y0 - pad), Math.max(S.drawing.w + m, x1 + pad), Math.max(S.drawing.h + m, y1 + pad)];
  for (const o of otherFrames()) {                   // 도면 여러 장: 다른 도면 틀까지 작업 영역에 넣는다(2026-12-02)
    need[0] = Math.min(need[0], o.box[0] - m); need[1] = Math.min(need[1], o.box[1] - m);
    need[2] = Math.max(need[2], o.box[2] + m); need[3] = Math.max(need[3], o.box[3] + m);
  }
  const next = ws ? [Math.min(ws[0], need[0]), Math.min(ws[1], need[1]), Math.max(ws[2], need[2]), Math.max(ws[3], need[3])] : need;
  if (ws && next.every((v, k) => v === ws[k])) return;
  // 넓어질 때는 화면에서 보이는 크기와 자리를 그대로 둔다(배율 표시만 바뀐다).
  // 작업판이 숨어 있으면(데이터 집계 포인트·HW 구성도 탭에서 배치를 바꾼 경우) 화면 크기가 0 이라 배율을 0 으로 잡았다(2026-11-24). 그때는 배율을 그대로 둔다
  const shownW = svg.getBoundingClientRect().width;
  const keep = ws && shownW > 0 && svg.getScreenCTM() ? { ppu: shownW / wsSize().w, o: svg.getScreenCTM() } : null;
  ws = next;
  svg.setAttribute("viewBox", ws[0] + " " + ws[1] + " " + (ws[2] - ws[0]) + " " + (ws[3] - ws[1]));
  if (keep) {
    zoom = keep.ppu / fitScale();
    sizeSvg();
    const o = svg.getScreenCTM();
    stage.scrollLeft += o.e - keep.o.e;
    stage.scrollTop += o.f - keep.o.f;
  }
}
function inkOn(hex) {
  const r = parseInt(hex.substr(1, 2), 16), g = parseInt(hex.substr(3, 2), 16), b = parseInt(hex.substr(5, 2), 16);
  return (0.299 * r + 0.587 * g + 0.114 * b) > 170 ? "#000000" : "#ffffff";
}
function pt(evt) {
  const p = svg.createSVGPoint();
  p.x = evt.clientX; p.y = evt.clientY;
  const q = p.matrixTransform(svg.getScreenCTM().inverse());
  return { x: Math.round(q.x), y: Math.round(q.y) };
}
// 한글 조합 중 Enter(2026-12-03 사용자 지적: 직접 입력 칸에 한글을 적으면 Enter 를 두 번 눌러야 들어갔다). 조합 중의 Enter 는 칸의 처리기에
// 넘기지 않고, 조합이 끝나 글자가 확정된 뒤 같은 Enter 를 한 번 다시 보낸다. 글 칸(input)에만 쓴다(여러 줄 칸의 줄바꿈은 그대로)
document.addEventListener("keydown", (ev) => {
  const t = ev.target;
  if (ev.key !== "Enter" || !ev.isComposing || !(t instanceof HTMLInputElement)) return;
  ev.stopImmediatePropagation();
  const opts = { key: "Enter", code: ev.code, shiftKey: ev.shiftKey, ctrlKey: ev.ctrlKey, altKey: ev.altKey, metaKey: ev.metaKey, bubbles: true, cancelable: true };
  t.addEventListener("compositionend", () => setTimeout(() => { if (t.isConnected) t.dispatchEvent(new KeyboardEvent("keydown", opts)); }, 0), { once: true });
}, true);
