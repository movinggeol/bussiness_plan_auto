// 실행 취소·다시 실행: 배치(설비·표시 크기·요소)가 바뀔 때마다 바뀌기 전 상태를 쌓아 둔다.
function snap() {
  return JSON.stringify({ zones: S.layout.zones, items: S.layout.items, card: S.layout.card || null, fit: S.layout.fit || null, style: styleOf(),
    leader: leaderOf(), elements: S.layout.elements, margin: margin() });
}
// 바꾼 번호: 바꿀 때마다 늘린다. 저장 응답이 왔을 때 보낸 뒤에 또 바꿨으면 unsaved 를 끄지 않는다(flushSave 가 그 변경을 건너뛰지 않게)
let saveSeq = 0;
function queueSave() {
  unsaved = true;
  saveSeq++;
  if (!retryTimer) setStatus("저장 중…");
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, 400);
}
// 요소의 모양(글자, 크기, 너비)을 바꿨을 때: 바로 저장해 서버가 계산한 새 크기와 그림을 받는다.
function changedElement() { changed(); save(); }
// key 를 주면 같은 key 의 변경이 짧은 간격으로 이어질 때 실행 취소 한 단계로 묶는다(방향키 이동).
function changed(key) {
  const now = snap();
  if (now !== lastSnap) {
    const chained = key && key === lastChange.key && Date.now() - lastChange.time < 800;
    if (!chained) {
      undoStack.push(lastSnap);
      if (undoStack.length > HISTORY_MAX) undoStack.shift();
    }
    redoStack = [];
    lastSnap = now;
  }
  lastChange = { key: key || "", time: Date.now() };
  draw();
  queueSave();
}
function restore(from, to) {
  if (drag || from.length === 0) return;
  to.push(lastSnap);
  lastSnap = from.pop();
  const lay = JSON.parse(lastSnap);
  S.layout.zones = lay.zones; S.layout.items = lay.items; S.layout.style = lay.style; S.layout.leader = lay.leader;
  S.layout.elements = lay.elements; S.layout.margin = lay.margin;
  if (lay.card) S.layout.card = lay.card; else delete S.layout.card;
  if (lay.fit) S.layout.fit = lay.fit; else delete S.layout.fit;
  selected = null;
  lastChange = { key: "", time: 0 };
  syncViewControls();
  draw();
  setZoom(zoom);                 // 여백이 바뀌었을 수 있다
  queueSave();
}
function undo() { restore(undoStack, redoStack); }
function redo() { restore(redoStack, undoStack); }
// 배치를 서버에 저장한다. 연결에 실패하면 안내 띠를 띄우고 RETRY_MS 마다 다시 시도한다.
async function save() {
  clearTimeout(saveTimer); clearTimeout(retryTimer);
  retryTimer = null;
  const seq = saveSeq;
  const data = await api("/api/layout", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ zones: S.layout.zones, items: S.layout.items, card: S.layout.card || null, fit: S.layout.fit || null, style: styleOf(), leader: leaderOf(),
      elements: S.layout.elements, margin: margin() }) }, true);
  if (data.ok) {
    const shape = () => JSON.stringify(S.element_boxes);
    const before = shape();
    S.element_boxes = data.element_boxes;            // 요소의 크기와 그림 식별 값은 서버가 계산한다
    if (!drag && shape() !== before) { drawStage(); markSelection(); }
    $("offline").hidden = true;
    showChecks(data.checks);
    if (seq === saveSeq) { unsaved = false; setStatus("저장됨"); }   // 보낸 뒤에 또 바꿨으면 그 변경은 아직 저장하지 않았다
  } else if (data.offline) {
    $("offline").hidden = false;
    setStatus("저장하지 못했습니다", true);
    retryTimer = setTimeout(save, RETRY_MS);
  } else {
    showChecks(data.errors, true);
    setStatus("저장하지 못했습니다", true);
  }
  return !!data.ok;
}
// 배치를 저장하지 못했을 때의 안내: 서버에 닿지 않았으면 연결 안내, 서버가 배치를 받지 않았으면 검증 결과를 보라고 한다.
// 전에는 늘 "서버에 연결하지 못했습니다"였다(수량을 0 으로 줄인 설비가 도면에 남아 저장이 거부된 경우에도, 2026-11-26)
function saveFailText() {
  return $("offline").hidden ? "배치를 저장하지 못했습니다. 머리줄의 '확인 필요'에서 검증 결과의 오류를 확인하십시오." : OFFLINE;
}
async function flushSave() {                        // 서버가 배치를 다시 읽기 전에 화면의 배치를 먼저 저장한다
  if (!S || !S.drawing) return true;               // 도면(그림)이 없으면 저장할 배치가 없다
  // 바뀐 배치가 없으면 서버가 이미 같은 배치를 가지고 있다(2026-12-02 반응 지연 점검: 저장 단추마다 배치를 다시 저장해 요청 하나만큼 늦었다).
  // 배치를 바꾸는 곳은 모두 changed()·restore() 로 queueSave 를 거친다
  if (!unsaved) return true;
  return save();
}
window.addEventListener("beforeunload", (ev) => { if (unsaved) { ev.preventDefault(); ev.returnValue = ""; } });

// 프로그램 끝내기(docs/local_exe.md 5.3절): 저장하지 못한 배치를 먼저 저장한다. 실행 중인 작업이 있으면 서버가 거부하고 그 이유를 머리 줄에 보인다
let programEnded = false;
async function exitProgram() {
  if (!await ask("프로그램을 끝내시겠습니까? 다시 쓰려면 설비편집을 실행하십시오.")) return;
  if (unsaved && !(await flushSave())) { setStatus("저장하지 못해 끝내지 않았습니다", true); return; }
  const r = await api("/api/shutdown", { method: "POST" }, true);
  if (r.ok === false) { setStatus(errorText(r), true); return; }
  programEnded = true;
  $("ended").hidden = false;
}
// 화면이 열려 있음을 1분마다 알린다. 실행 파일로 띄운 서버는 알림이 30분 넘게 없으면 스스로 끝난다(BPA_IDLE_EXIT_MIN)
// 알림의 응답으로 이 창이 보던 고객사가 다른 창에서 삭제되었거나 프로그램 판이 바뀐 것을 알아채고, 알린 뒤 편집을 막는다(2026-12-04 기능 점검:
// 지워진 고객사 화면에서도 단추가 모두 눌렸다). 탭으로 돌아올 때도 묻는다
async function aliveTick() {
  if (programEnded || document.body.classList.contains("stale")) return;
  let r;
  try { r = await (await fetch("/api/alive", { headers: viewHeaders() })).json(); } catch (e) { return; }
  const why = r.gone || (r.api_version != null && r.api_version !== API_VERSION ? "프로그램이 새 판으로 바뀌었습니다. 화면을 새로 고치십시오." : "");
  if (!why) return;
  document.body.classList.add("stale");
  $("staleText").textContent = why;
  $("stale").hidden = false;
}
setInterval(aliveTick, 60000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) aliveTick(); });
$("staleReload").addEventListener("click", () => location.reload());

