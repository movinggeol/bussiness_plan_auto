// 설치 위치 창(2026-11-25, docs/location_table.md): 설비 표와 2.2 설치 수량의 열. 이름을 고치면 서버가 수량의 키를 옮긴다(renamed).
// 공정을 쓰던 고객사는 지금 열(공정 이름)에서 시작하고, 저장하면 설치 위치가 생긴다(공정 목록은 그대로). 끌어서 순서를 바꾼다.
function locRow(name, old, ph = "예: 세척실", what = "위치") {
  const li = document.createElement("li");
  if (old != null) li.dataset.old = old;
  const grip = document.createElement("span");
  grip.className = "grip"; grip.textContent = "⋮⋮"; grip.title = "끌어서 순서를 바꿉니다";
  // 순서 바꾸기는 왼쪽 손잡이를 눌렀을 때만 끈다(2026-11-26 사용자 요청: 행 어디를 눌러도 끌렸다). 2026-12-02 부터 포인터 이벤트(dragReorder).
  // 놓은 줄의 위쪽 절반이면 그 앞, 아래쪽이면 그 뒤로 간다
  dragReorder(grip, li, { items: () => [...li.parentElement.children], drop: (to, before) => (before ? to.before(li) : to.after(li)) });
  const inp = document.createElement("input");
  inp.type = "text"; inp.maxLength = 30; inp.value = name; inp.placeholder = ph;
  const del = document.createElement("button");
  del.type = "button"; del.className = "danger"; del.textContent = "삭제"; del.title = "이 " + what + "을(를) 삭제합니다";
  del.addEventListener("click", () => { li.remove(); if (what === "위치") locNotes(); });   // 남은 줄의 겹침 표시를 다시 본다
  // 설치 위치 행의 이름 칸은 도면에서 읽은 장소를 고르는 칸을 겸한다(2026-11-30 사용자 요청으로 선택 상자를 두었다가 2026-12-02 사용자 요청:
  // 마우스로만 고르는 선택 상자 대신 글을 치면 맞는 장소만 남는 목록, 가나다순). 목록에 없는 이름을 적으면 그 이름(대체 이름)을 쓴다
  const combo = what === "위치";
  if (combo) {
    inp.classList.add("locName"); inp.autocomplete = "off"; inp.spellcheck = false;
    inp.setAttribute("role", "combobox"); inp.setAttribute("aria-autocomplete", "list");
    inp.setAttribute("aria-controls", "locDrop"); inp.setAttribute("aria-expanded", "false");
    inp.addEventListener("click", () => locDropShow(li));               // 창을 열 때 저절로 들어간 포커스로는 목록을 펴지 않는다
    inp.addEventListener("input", () => { locSyncPick(li, true); locDropShow(li, true); });   // 적는 대로 목록을 거른다
    inp.addEventListener("change", () => locSyncPick(li));               // 다 적으면 읽은 장소와 맞춘다(띄어쓰기 무시)
    inp.addEventListener("keydown", (ev) => locDropKey(ev, li));
    inp.addEventListener("blur", locDropHide);
  }
  else inp.addEventListener("keydown", (ev) => {     // 공정 목록: Enter 로 바로 아래에 새 줄(2026-12-03 사용자 점검)
    if (ev.key !== "Enter" || ev.isComposing || !inp.value.trim()) return;
    ev.preventDefault();
    const next = locRow("", null, ph, what);
    li.after(next);
    next.querySelector("input").focus();
  });
  const info = combo ? Object.assign(document.createElement("span"), { className: "locInfo" }) : null;   // 수량·읽은 장소 맞춤(locNotes)
  li.append(grip, ...(combo ? [inp, info] : [inp]), del);
  if (combo) locSyncPick(li);
  return li;
}
// 설치 위치 창의 도면 읽기(2026-11-30 사용자 요청: 위치를 하나하나 적지 않고 Claude 로 도면을 읽은 뒤 골라 넣는다. 직접 적어도 된다).
// 장소로 놓기와 같은 읽기와 결과(/api/rooms, room_find.py)를 쓴다. Claude 가 읽은 장소 이름을 고르게 한다
let locRoomNames = [], locRoomMatch = {}, locTimer = null;
// 행 이름과 읽은 장소 맞추기(2026-12-02 사용자 요청): 띄어쓰기만 다르면 같은 장소로 보고 자동으로 맞춘다(이름 칸의 글은 그대로 둔다).
// 완전히 같지 않고 비슷하면 행 오른쪽에 '도면: <장소>'를 작게 보이고, 누르면 그 이름으로 바꾼다(이름 칸에서 직접 고쳐도 된다).
// 비슷한 차례는 자동 배치의 이름 맞추기(room_find.match_rooms)와 같다: Claude 가 맞춘 장소(match), 한쪽이 다른 쪽을 품는 이름, 글자가 거의 같은 이름
const locKey = (s) => String(s || "").replace(/\s+/g, "");
function locHit(v) { const k = locKey(v); return k ? locRoomNames.find((n) => locKey(n) === k) || "" : ""; }
function locEditDist(a, b) {
  const d = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    let prev = d[0]; d[0] = i;
    for (let j = 1; j <= b.length; j++) { const t = d[j]; d[j] = Math.min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1)); prev = t; }
  }
  return d[b.length];
}
function locSimilar(li) {                           // 이 행과 비슷한 읽은 장소(다른 행이 이미 맞춘 장소는 뺀다). 없으면 ""
  const v = li.querySelector("input").value.trim(), k = locKey(v);
  if (!k) return "";
  const taken = new Set([...$("locList").children].filter((x) => x !== li).map((x) => locHit(x.querySelector("input").value)).filter(Boolean));
  let best = "", score = 0;
  for (const n of locRoomNames) {
    if (taken.has(n)) continue;
    const m = locKey(n);
    const s = locRoomMatch[n] === v ? 1 : m.length >= 2 && (m.includes(k) || k.includes(m)) ? 0.9 : 1 - locEditDist(k, m) / Math.max(k.length, m.length);
    if (s > score) { score = s; best = n; }
  }
  return score >= 0.6 ? best : "";
}
// 같은 위치를 여러 줄 넣지 않는다(2026-12-04 사용자 요청: 같은 이름의 줄이 여러 개 생겼다). 띄어쓰기는 무시하고 견준다(서버 set_locations 와 같다).
// 다른 줄이 쓴 이름은 읽은 장소 목록에서 빼고, 겹치는 줄은 이름 칸을 오류 색으로 두고 '같은 위치가 있습니다'를 보이며, 저장하지 않는다
function locTaken(li) {                            // 다른 줄들이 쓴 이름(띄어쓰기 뺀 열쇠)
  return new Set([...$("locList").children].filter((x) => x !== li && x.querySelector("input")).map((x) => locKey(x.querySelector("input").value)).filter(Boolean));
}
function locDups() {                               // 이름이 다른 줄과 겹치는 줄
  const rows = [...$("locList").children].filter((x) => x.querySelector("input")), count = {};
  for (const li of rows) { const k = locKey(li.querySelector("input").value); if (k) count[k] = (count[k] || 0) + 1; }
  return rows.filter((li) => count[locKey(li.querySelector("input").value)] > 1);
}
function locNotes() {                              // 행 오른쪽: 그 위치에 나눈 수량, 읽은 장소와 맞지 않으면 비슷한 장소 또는 '도면에 없음'
  const dups = new Set(locDups());
  for (const li of $("locList").children) {
    const box = li.querySelector(".locInfo");
    if (!box) continue;
    box.innerHTML = "";
    li.classList.toggle("dup", dups.has(li));
    if (dups.has(li)) box.append(Object.assign(document.createElement("span"), { className: "bad", textContent: "같은 위치가 있습니다", title: "한 줄을 삭제하거나 이름을 바꾸십시오" }));
    const n = li.dataset.old != null ? qtyAt(li.dataset.old) : 0;
    if (n) box.append(Object.assign(document.createElement("span"), { textContent: n + "대", title: "이 위치에 나눈 수량" }));
    const v = li.querySelector("input").value.trim();
    if (!locRoomNames.length || !v || locHit(v)) continue;
    const sim = locSimilar(li);
    if (!sim) { box.append(Object.assign(document.createElement("span"), { textContent: "도면에 없음", title: "읽은 장소에 이 이름이 없습니다" })); continue; }
    const b = Object.assign(document.createElement("button"), { type: "button", className: "locSim", textContent: "도면: " + sim, title: "누르면 도면 이름으로 바꿉니다" });
    b.addEventListener("click", () => { li.querySelector("input").value = sim; locSyncPick(li); });
    box.append(b);
  }
}
function locSyncPick(li, typing = false) {       // 이름 칸이 읽은 장소와 맞으면(띄어쓰기 무시) 'picked'. 적는 도중에는 바꾸지 않는다
  if (!li.querySelector("input.locName")) return;
  if (!typing) li.classList.toggle("picked", !!locHit(li.querySelector("input").value));
  locNotes();
}
// 읽은 장소 목록(#locDrop, 이름 칸 아래에 뜬다). 가나다순이고, 글을 치면 적은 글을 띄어쓰기를 무시하고 품는 장소만 남긴다. 누르거나 화살표로
// 펼칠 때 이름 칸이 이미 읽은 장소와 같으면 모두 보인다(다른 장소로 바꿔 고를 수 있게). 위아래 화살표로 옮기고 Enter 로 고르며, Esc 는 목록만 닫는다
let locDropFor = null, locDropAt = -1;
function locDropNames(li, typing) {                // 다른 줄이 이미 쓴 장소는 빼고 보인다(같은 위치를 두 번 넣지 않게)
  const v = li.querySelector("input").value, k = locKey(v).toLowerCase(), taken = locTaken(li);
  const names = !k || (!typing && locHit(v)) ? locRoomNames : locRoomNames.filter((n) => locKey(n).toLowerCase().includes(k));
  return names.filter((n) => !taken.has(locKey(n)));
}
function locDropShow(li, typing = false) {
  const ul = $("locDrop"), inp = li.querySelector("input");
  const names = locRoomNames.length ? locDropNames(li, typing) : [];
  if (!names.length || document.activeElement !== inp) { locDropHide(); return; }
  if (locDropFor !== li) locDropAt = -1;
  if (locDropFor && locDropFor !== li) locDropFor.querySelector("input").setAttribute("aria-expanded", "false");
  locDropFor = li;
  const cur = locHit(inp.value);
  ul.innerHTML = "";
  names.forEach((n, i) => {
    const o = Object.assign(document.createElement("li"), { id: "locOpt" + i, textContent: n });
    o.dataset.name = n; o.setAttribute("role", "option"); o.setAttribute("aria-selected", String(n === cur));
    ul.append(o);
  });
  locDropAt = Math.min(locDropAt, names.length - 1);
  ul.hidden = false;
  locDropPlace();
  inp.setAttribute("aria-expanded", "true");
  locDropMark();
}
function locDropPlace() {                          // 펼친 목록을 이름 칸 바로 아래(아래가 모자라면 위)에 둔다
  const ul = $("locDrop"), r = locDropFor.querySelector("input").getBoundingClientRect();
  Object.assign(ul.style, { left: r.left + "px", top: r.bottom + 2 + "px", minWidth: r.width + "px" });
  if (r.bottom + 2 + ul.offsetHeight > innerHeight - 8 && r.top - 2 - ul.offsetHeight >= 8) ul.style.top = r.top - 2 - ul.offsetHeight + "px";   // 아래가 모자라면 위로
}
function locDropMark() {
  const ul = $("locDrop");
  [...ul.children].forEach((o, i) => o.classList.toggle("at", i === locDropAt));
  const at = ul.children[locDropAt];
  if (at && at.offsetTop < ul.scrollTop) ul.scrollTop = at.offsetTop;          // 목록 안에서만 민다(창은 그대로)
  else if (at && at.offsetTop + at.offsetHeight > ul.scrollTop + ul.clientHeight) ul.scrollTop = at.offsetTop + at.offsetHeight - ul.clientHeight;
  if (locDropFor) {
    const inp = locDropFor.querySelector("input");
    if (at) inp.setAttribute("aria-activedescendant", at.id); else inp.removeAttribute("aria-activedescendant");
  }
}
function locDropHide() {
  const ul = $("locDrop");
  if (!ul) return;
  ul.hidden = true; ul.innerHTML = "";
  if (locDropFor) { const inp = locDropFor.querySelector("input"); inp.setAttribute("aria-expanded", "false"); inp.removeAttribute("aria-activedescendant"); }
  locDropFor = null; locDropAt = -1;
}
function locDropPick(li, name) {
  li.querySelector("input").value = name;
  locDropHide();
  locSyncPick(li);
}
function locDropKey(ev, li) {
  if (ev.isComposing || ev.keyCode === 229) return;          // 한글을 조합하는 중에는 화살표·Enter 를 조합에 맡긴다
  const ul = $("locDrop"), open = !ul.hidden && locDropFor === li, n = ul.children.length;
  if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
    ev.preventDefault();
    if (!open) { locDropShow(li); return; }
    locDropAt = ev.key === "ArrowDown" ? (locDropAt + 1) % n : locDropAt <= 0 ? n - 1 : locDropAt - 1;
    locDropMark();
  } else if (ev.key === "Enter" && open && locDropAt >= 0) {
    ev.preventDefault(); locDropPick(li, ul.children[locDropAt].dataset.name);
  } else if (ev.key === "Escape" && open) {
    ev.preventDefault(); ev.stopPropagation(); locDropHide();
  }
}
$("locDrop").addEventListener("mousedown", (ev) => ev.preventDefault());    // 목록을 눌러도 이름 칸이 포커스를 잃지 않게
$("locDrop").addEventListener("click", (ev) => {
  const o = ev.target.closest("li[data-name]");
  if (o && locDropFor) locDropPick(locDropFor, o.dataset.name);
});
// 창 안이 밀리면 목록이 이름 칸을 따라간다(2026-12-04 사용자 요청: '위치 추가'로 새 줄까지 밀리면 펼친 목록이 닫혔다).
// 이름 칸이 밀린 칸 밖으로 완전히 나가면 그때만 닫는다
$("locDlg").addEventListener("scroll", (ev) => {
  if (ev.target === $("locDrop") || !locDropFor || $("locDrop").hidden) return;
  const r = locDropFor.querySelector("input").getBoundingClientRect(), box = ev.target instanceof Element ? ev.target.getBoundingClientRect() : null;
  if (!locDropFor.isConnected || (box && (r.bottom <= box.top || r.top >= box.bottom))) locDropHide();
  else locDropPlace();
}, true);
async function locLoadRooms() {
  clearTimeout(locTimer);
  const r = await api("/api/rooms", undefined, true);
  if (!r.ok) { $("locReadStep").textContent = errorText(r); return; }
  const rooms = r.found ? r.found.rooms : [];
  locRoomNames = [...new Set(rooms.map((rm) => String(rm.text || "").trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b, "ko"));   // 가나다순
  locRoomMatch = Object.fromEntries(rooms.filter((rm) => rm.match).map((rm) => [String(rm.text || "").trim(), rm.match]));   // Claude 가 맞춘 위치
  $("locReadStep").textContent = r.state === "running" ? "읽는 중: " + r.step : r.state === "error" ? "실패했습니다. " + r.error
    : locRoomNames.length ? "도면에서 장소 " + locRoomNames.length + "곳을 읽었습니다."
    : r.has_drawing ? "아직 읽지 않았습니다." : "도면 그림이 없습니다. 위치 이름을 직접 적습니다.";
  showProgress($("locReadStep"), r);
  $("locRead").textContent = locRoomNames.length ? "다시 읽기" : "도면 읽기";
  $("locRead").disabled = r.state === "running" || !r.has_drawing;
  $("locList").classList.toggle("rooms", locRoomNames.length > 0);
  for (const li of $("locList").children) locSyncPick(li);
  if (locDropFor) locDropShow(locDropFor);         // 펼친 목록은 새로 읽은 장소로
  if (locRoomNames.length && r.state !== "running" && r.state !== "error") {
    const hit = [...$("locList").children].filter((li) => li.classList.contains("picked")).length;
    $("locReadStep").textContent = "도면에서 장소 " + locRoomNames.length + "곳을 읽어 위치 " + hit + "곳과 맞췄습니다(띄어쓰기 무시).";
  }
  if (r.state === "running" && $("locDlg").open) locTimer = setTimeout(locLoadRooms, 1000);
}
// 도면을 올리면 장소를 읽어 둔다(2026-12-02 사용자 결정: 설치 위치 창에서 '도면 읽기'를 먼저 누르지 않아도 읽은 장소를 고른다).
// 서버가 이미 읽은 도면, 읽는 중, Claude 로그인 전이면 넘어간다(로그인 창은 띄우지 않는다. 그때는 설치 위치 창의 '도면 읽기'로 읽는다).
// 뒤에서 조용히 읽는다(상태 줄은 저장 상태를 보이므로 쓰지 않는다). 읽는 중에 설치 위치 창을 열면 "읽는 중"과 진행을 보인다
function autoReadRooms() {
  return api("/api/rooms/find", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ auto: true }) }, true);
}
$("locRead").addEventListener("click", async () => {
  $("locMsg").textContent = "";
  if (!(await claudeReady())) return;
  const r = await api("/api/rooms/find", { method: "POST" }, true);
  if (!r.ok) { $("locMsg").textContent = errorText(r); return; }
  locLoadRooms();
});
function openLocDlg() {                           // 설치 위치 창(자세히 창 아래 '설치 위치'로 연다)
  const ul = $("locList");
  ul.innerHTML = "";
  for (const name of S.columns || S.processes || []) ul.append(locRow(name, name));
  $("locMsg").textContent = S.locations == null ? "지금은 공정 이름을 열로 씁니다. 저장하면 설치 위치가 되고 공정은 그대로 남습니다." : "";
  locNotes();                                      // 위치마다 나눈 수량(도면을 읽지 않았어도 보인다)
  $("locDlg").showModal();
  locLoadRooms();
}
$("locAdd").addEventListener("click", () => {
  const li = locRow("", null);
  $("locList").append(li);
  li.querySelector("input").focus();
  locDropShow(li);                                 // 읽은 장소가 있으면 목록부터 펼친다
});
$("locClose").addEventListener("click", () => { clearTimeout(locTimer); $("locDlg").close(); });
$("locDlg").addEventListener("close", locDropHide);
$("locSave").addEventListener("click", async () => {
  const dup = locDups();
  if (dup.length) {                                  // 같은 위치가 두 번 있으면 저장하지 않고 그 줄로 간다
    const inp = dup[dup.length - 1].querySelector("input");
    locNotes();
    $("locMsg").textContent = "같은 위치가 두 번 있습니다: " + inp.value.trim() + ". 한 줄을 삭제하거나 이름을 바꾸십시오.";
    inp.focus(); inp.select();
    return;
  }
  const rows = [...$("locList").children], names = rows.map((li) => li.querySelector("input").value.trim()), renamed = {};
  rows.forEach((li, i) => { if (li.dataset.old != null && names[i] !== li.dataset.old) renamed[li.dataset.old] = names[i]; });
  if (!(await locConfirm(rows, names, renamed))) return;
  if (!(await flushSave())) { $("locMsg").textContent = saveFailText(); return; }
  const r = await api("/api/locations", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ locations: names, renamed }) }, true);
  if (!r.ok) { $("locMsg").textContent = errorText(r); return; }
  await load(false);
  $("locDlg").close();
  const back = Object.values(r.unassigned || {}).reduce((s, n) => s + n, 0);
  const moved = Object.entries(r.renamed || {}).map(([o, m]) => o + " " + m.qty + "대 → " + m.to + (m.merged ? "(합쳐 " + (m.qty + m.merged) + "대)" : ""));
  const said = (moved.length ? " 수량을 옮겼습니다: " + moved.join(", ") + "." : "") + (back ? " 삭제한 위치의 수량 " + back + "대는 '미정'으로 돌렸습니다." : "");
  if (said) notice("설치 위치를 저장했습니다." + said);
  else setStatus("설치 위치를 저장했습니다");
});
// 저장 전 확인(2026-12-02 사용자 점검: 이름 칸에서 도면 장소를 고르면 이름 바꾸기가 되어, 화장실 수량이 알림 없이 완제품 냉동실로 넘어갔다).
// 수량이 있는 위치의 이름 바꾸기는 "화장실 3대 → 완제품 냉동실"처럼 보이고, 바꾼 이름이 삭제한 위치의 이름과 같아 수량이 합쳐지면 따로 알린다.
// 수량이 있는 위치를 삭제하면 그 수량은 '미정'으로 돌아간다(2026-11-26). 삭제한 위치의 이름을 다시 쓰면 수량이 남으므로 '미정'에 넣지 않는다
async function locConfirm(rows, names, renamed) {
  const one = (s) => s.split(/\s+/).filter(Boolean).join(" ");      // 서버와 같이 띄어쓰기를 하나로
  const keep = new Set(names.map(one)), olds = new Set(rows.map((li) => li.dataset.old).filter((x) => x != null));
  const moves = [], merges = [], gone = [];
  for (const [o, n] of Object.entries(renamed)) {
    const q = qtyAt(o), to = one(n);
    if (!q) continue;
    const had = to in renamed ? 0 : qtyAt(to);       // 새 이름에 남아 있는 수량(그 위치도 이름을 바꾸면 비워진다)
    moves.push("- " + o + " " + q + "대 → " + to);
    if (had) merges.push("- " + to + ": 남아 있던 " + had + "대와 합쳐 " + (q + had) + "대");
  }
  for (const c of S.columns || []) if (!olds.has(c) && !keep.has(c) && qtyAt(c) > 0) gone.push("- " + c + " " + qtyAt(c) + "대");
  const parts = [];
  if (moves.length) parts.push("이름을 바꾼 위치의 수량을 새 이름으로 옮깁니다.\n" + moves.join("\n"));
  if (merges.length) parts.push("바꾼 이름이 삭제한 위치와 같아 수량이 합쳐집니다. 합친 뒤에는 위치별로 다시 나눌 수 없습니다.\n" + merges.join("\n"));
  if (gone.length) parts.push("삭제한 위치의 수량은 '미정'으로 돌아갑니다. 설비별 신규·기존 수량은 그대로이며 설비 표에서 다시 나눌 수 있습니다.\n" + gone.join("\n"));
  return !parts.length || await ask(parts.join("\n\n") + "\n\n계속하시겠습니까?");   // 앱 안의 확인 창(01_state.js)
}
// 공정 창(2026-11-26 사용자 요청: 공정은 그것이 필요한 HW 구성도에서 넣는다). 고객사 정보의 공정 목록을 고친다(/api/companies/<id>).
// 설비 수량에 쓰이는 공정은 뺄 수 없다(서버가 거부하고 이유를 알린다)
// 2026-12-01 사용자 요청: 작업판 도구 줄의 "공정" 단추를 없애고 '수정' 창의 "공정 목록"(늘 보임)에서 연다
function openProc() {
  const ul = $("procList");
  ul.innerHTML = "";
  for (const name of S.processes || []) ul.append(locRow(name, name, "예: 입고", "공정"));
  if (!(S.processes || []).length) ul.append(locRow("", null, "예: 입고", "공정"));
  $("procMsg").textContent = "";
  $("procDlg").showModal();
  const first = ul.querySelector("input");
  if (first && !first.value) first.focus();
}
$("procAdd").addEventListener("click", () => { const li = locRow("", null, "예: 입고", "공정"); $("procList").append(li); li.querySelector("input").focus(); });
$("procClose").addEventListener("click", () => $("procDlg").close());
$("procSave").addEventListener("click", async () => {
  const rows = [...$("procList").children], names = rows.map((li) => li.querySelector("input").value.trim()).filter(Boolean);
  // 이름을 고친 줄: 수집 그룹의 공정과 그림의 공정 틀도 함께 바꾼다(2026-12-04 기능 점검: 바꾸면 그 공정의 그룹이 그림에서 빠졌다, workspace.rename_processes)
  const renamed = {};
  for (const li of rows) { const v = li.querySelector("input").value.trim(); if (li.dataset.old != null && v && v !== li.dataset.old) renamed[li.dataset.old] = v; }
  const r = await postJson("/api/companies/" + encodeURIComponent(view.company), { processes: names, renamed });
  if (!r.ok) { $("procMsg").textContent = errorText(r); return; }
  $("procDlg").close();
  await load(false);
  if ($("colDlg").open) drawColGroups();             // 수정 창에서 연 경우: 공정별 그룹 목록을 새 공정 목록으로
  if (sbOn()) await loadHw();
  setStatus("공정을 저장했습니다");
});
function qtyAt(loc) {                              // 설치 위치에 나눈 수량(신규·기존 합)
  let n = 0;
  for (const e of S.equipment) if (!e.nw) n += (e.by_process.new[loc] || 0) + (e.by_process.existing[loc] || 0);
  return n;
}
