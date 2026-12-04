// 이 창이 보는 고객사·도면. 서버의 '지금 고객사'는 하나뿐이라(창 두 개가 서로 다른 고객사를 열면 저장이 거부되거나 섞였다,
// 2026-12-02 사용자 점검) 모든 요청에 붙여 서버가 이 고객사·도면으로 처리하게 한다(layout_server.py Studio.bind).
// 고객사를 바꾸거나 만들 때 먼저 바꾸고, 상태를 받으면 받은 값으로 맞춘다(load). 도면을 비우면 서버가 고른 도면을 쓴다.
const view = { company: "", drawing: "" };
// 창(탭) 식별자: 변경 기록(history.jsonl)에 어느 창에서 지웠는지 적게 모든 요청에 X-Client 로 붙인다(2026-12-03)
const clientId = (() => {
  let id = "";
  try { id = sessionStorage.getItem("bpa.client") || ""; } catch (e) { /* 저장소를 못 쓰면 이 창에서만 쓴다 */ }
  if (!id) {
    id = Math.random().toString(36).slice(2, 6);
    try { sessionStorage.setItem("bpa.client", id); } catch (e) { /* 위와 같다 */ }
  }
  return id;
})();
function viewHeaders(headers) {
  const h = { ...(headers || {}), "X-Client": clientId };
  if (!view.company) return h;
  return { ...h, "X-Company": encodeURIComponent(view.company), "X-Drawing": encodeURIComponent(view.drawing || "") };
}
// 머리글을 붙일 수 없는 주소(그림 src, 새 창, 내려받기)에는 co·dr 로 붙인다
function viewUrl(path) {
  if (!view.company) return path;
  const q = "co=" + encodeURIComponent(view.company) + (view.drawing ? "&dr=" + encodeURIComponent(view.drawing) : "");
  return path + (path.includes("?") ? "&" : "?") + q;
}
// 서버 호출. 연결에 실패해도 예외를 내지 않고 {ok:false, offline:true} 를 돌려준다.
// quiet 이 아니면 오류를 검증 결과 영역에 보여 준다(창 안에서 부를 때는 quiet 로 받아 창에 보여 준다).
async function api(path, options, quiet) {
  let data;
  if (options && options.method === "POST") apiPosts++;   // 쓰기 요청을 센다(loadHw 가 그 앞의 그림 요청을 다시 쓰지 않게)
  // 이 창이 보는 고객사·도면을 붙인다(view). 고객사를 고르거나 만드는 요청과 작업 폴더 목록은 창 식별자만 붙인다
  const mine = options && options.headers;
  options = { ...(options || {}), headers: /^\/api\/(select|companies|workspace)/.test(path) ? { ...(mine || {}), "X-Client": clientId } : viewHeaders(mine) };
  try {
    const res = await fetch(path, options);
    data = await res.json();
  } catch (e) {
    data = { ok: false, offline: true, errors: [OFFLINE] };
  }
  if (data.ok === false && !quiet) showChecks(data.errors || ["요청을 처리하지 못했습니다"], true);
  return data;
}
// 서버 한도(state 의 max_upload)를 넘는 파일은 보내지 않고 알린다. 서버는 큰 파일을 읽지 않고 연결을 끊으므로, 보내면
// "서버에 연결하지 못했습니다"로만 보인다(2026-11-20 약 201MB .hwp 에서 생긴 일).
function tooBig(f) {
  const max = S && S.max_upload, mb = (n) => Math.ceil(n / 1048576);
  return max && f.size > max ? "파일이 너무 큽니다(" + mb(f.size) + "MB). " + Math.floor(max / 1048576) + "MB 이하만 업로드할 수 있습니다." : "";
}
function errorText(data) { return (data.errors || ["요청을 처리하지 못했습니다"]).join(" "); }
// 그림은 한 번 받아 두고 쓴다. 받는 동안 화면을 막지 않고, 도착하면 이미 그려 둔 요소에 바로 넣는다.
async function fetchImage(key, path) {
  let res;
  try { res = await fetch(path, { headers: viewHeaders() }); } catch (e) { return; }
  if (!res.ok) return;
  const old = imgUrl[key];
  imgUrl[key] = URL.createObjectURL(await res.blob());
  if (key === "drawing") bg.setAttribute("href", imgUrl[key]);
  else {
    for (const im of layer.querySelectorAll("image")) if (im.dataset.img === key) im.setAttribute("href", imgUrl[key]);
    for (const im of $("hwSvg").querySelectorAll("image")) if (im.dataset.img === key) im.setAttribute("href", imgUrl[key]);   // 집계 탭의 카드
    for (const im of $("eqList").querySelectorAll("img")) if (im.dataset.img === key) im.src = imgUrl[key];
  }
  if (old) URL.revokeObjectURL(old);
}
function wantImage(key, path) {                    // 아직 없고 받는 중도 아닌 그림만 받는다
  if (imgUrl[key] || fetching.has(key)) return;
  fetching.add(key);
  fetchImage(key, path).finally(() => fetching.delete(key));
}
let WS = null;              // 작업 폴더: {companies: [{id, name, business}], current: 지금 보는 고객사 id}
// 이 PC의 한글·PowerPoint 설치 상태(/api/workspace 의 office). 없으면 그 기능을 끄고 안내한다(docs/no_office.md)
function office() { return (WS && WS.office) || { hangul: true, powerpoint: true }; }
// 받은 상태(data)의 고객사에 지금 열을 설치 위치로 정한다. api() 는 이전 화면의 고객사(S)를 머리글에 붙이므로 받은 상태의 고객사를 직접 붙인다
async function adoptLocations(data) {
  try {
    const res = await fetch("/api/locations", { method: "POST", headers: { "Content-Type": "application/json",
      "X-Company": encodeURIComponent(data.company_id), "X-Drawing": encodeURIComponent(data.drawing_id || "") },
      body: JSON.stringify({ locations: data.columns, renamed: {} }) });
    return (await res.json()).ok === true;
  } catch (e) { return false; }
}
async function load(resetHistory) {
  const w = await api("/api/workspace", undefined, true);
  if (w.ok !== false && w.api_version !== API_VERSION || w.ok === false && !w.offline) {   // 화면과 서버의 판이 다른 경우
    showChecks(["화면과 프로그램의 판이 다릅니다. 설비편집을 끝내고 다시 실행한 뒤 이 화면을 새로 고치십시오."], true);
    return false;
  }
  if (w.ok === false) { showChecks(w.errors, true); return false; }
  WS = w;
  // 새로 고친 창은 이 탭이 보던 고객사·도면을 다시 연다(탭마다의 저장소, 2026-12-04 기능 점검: 다른 탭이 마지막으로 연 고객사가 열렸다)
  if (!view.company) {
    try { const v = JSON.parse(sessionStorage.getItem("bpa.view") || "null"); if (v && v.company) { view.company = v.company; view.drawing = v.drawing || ""; } }
    catch (e) { /* 저장소를 못 쓰면 서버가 고른 고객사 */ }
  }
  // 처음 열 때나 이 창이 보던 고객사가 없어졌으면(다른 창에서 삭제) 서버가 마지막으로 고른 고객사를 연다
  if (!view.company || !(w.companies || []).some((c) => c.id === view.company)) { view.company = w.current || ""; view.drawing = ""; }
  let data = await api("/api/state", undefined, true);
  if (data.no_company) {                            // 고객사가 없으면 왼쪽의 고객사 등록만 쓸 수 있다
    S = null;
    document.body.classList.add("empty");
    renderWorkspace();
    setStatus("고객사를 등록하십시오", "guide");
    return false;
  }
  if (data.ok === false) { showChecks(data.errors || ["불러오지 못했습니다"], true); setStatus("불러오지 못했습니다", true); return false; }
  document.body.classList.remove("empty");
  // 설치 위치를 정하지 않은 고객사(2026-11-26 사용자 요청: 수량은 공정이 아닌 장소별로 넣는다): 화면에서 처음 열 때 지금 열을 설치 위치로
  // 정한다(docs/location_table.md 7장 결정 3, 설치 위치 창에서 처음 저장하는 것과 같다. 문서 결과는 그대로다). 이름은 설치 위치 창에서 고친다.
  // 정하지 못하면(공정 이름이 설치 위치 규칙에 맞지 않는 경우) 지금처럼 공정을 열로 쓴다. 새 상태(S)는 정한 뒤에 한 번만 바꾼다
  // (먼저 바꾸면 저장을 기다리는 동안 S 와 화면 목록이 어긋난다)
  if (data.locations == null && (data.columns || []).length && await adoptLocations(data)) {
    const again = await api("/api/state", undefined, true);
    if (again.ok !== false && !again.no_company) data = again;
  }
  S = data;
  view.company = S.company_id || ""; view.drawing = S.drawing_id || "";
  try { sessionStorage.setItem("bpa.view", JSON.stringify(view)); } catch (e) { /* 위와 같다 */ }
  if (resetHistory) ws = null;                      // 작업 영역을 다시 정한다
  if (placing && !S.equipment.some((e) => e.id === placing.eq)) placing = null;   // 놓던 설비가 삭제된 경우
  for (const e of S.equipment) if (e.has_image && !imgUrl["eq/" + e.id]) fetchImage("eq/" + e.id, "/img/eq/" + encodeURIComponent(e.id));
  if (S.drawing) fetchImage("drawing", "/img/drawing");
  api("/api/quote-qty", undefined, true).then((q) => { if (q.ok) quoteQty = q.quote_qty; });   // 견적서를 읽느라 늦을 수 있어 따로 받는다
  if (resetHistory) { undoStack = []; redoStack = []; selected = null; }
  // 서버의 배치가 바뀌었으면(다른 창에서 저장, 설비 수량을 줄여 지운 표시 등) 없는 번호의 선택을 버린다. 두면 고른 표시를 그리다 멈춘다
  // (2026-12-02: flushSave 가 바뀐 배치가 있을 때만 저장하면서, 화면이 서버의 배치를 덮어쓰지 않아 드러났다)
  if (selected && S.layout) {
    const n = S.layout.items.length, m = S.layout.elements.length;
    if (selected.type === "el") { if (selected.index >= m) selected = null; }
    else {
      selected.items = (selected.items || []).filter((i) => i < n);
      selected.els = (selected.els || []).filter((i) => i < m);
      if (!selected.items.length && !selected.els.length) selected = null;
    }
  }
  lastSnap = snap();
  buildControls();
  draw();
  setZoom(resetHistory ? 1 : zoom);
  showChecks(S.checks);
  applyBoard();
  if (sbOn()) loadHw();
  setStatus(S.company + " · 불러옴");
  return true;
}
function buildControls() {
  syncViewControls();
}
function syncViewControls() {
  $("style").value = styleOf();
  $("leader").value = leaderOf();
  $("leader").hidden = !isCard();                  // 지시선은 번호+사진 방식에만 있다
  $("cardSize").value = cardSize();
  $("cardAuto").disabled = !S.layout.card;
}
