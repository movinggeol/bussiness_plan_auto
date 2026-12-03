// 카드 방식에서 고른 설비 하나의 선에 꺾는 손잡이를 단다. 선의 각 토막 가운데에 두고, 끌면 그 토막이 직각 방향으로 움직인다.
let handleLayer = null;
function drawHandles() {
  if (!handleLayer) return;
  while (handleLayer.firstChild) handleLayer.removeChild(handleLayer.firstChild);
  const picked = selItems();
  if (!isCard() || picked.length !== 1) return;
  const it = S.layout.items[picked[0]];
  if (!it || it.cx == null) return;
  const u = cardSize() / BASE, pts = routeOf(it), col = colorOf(it.kind);
  for (let k = 0; k + 1 < pts.length; k++) {
    const [a, b] = [pts[k], pts[k + 1]];
    if (a[0] === b[0] && a[1] === b[1]) continue;
    const horiz = Math.abs(b[0] - a[0]) >= Math.abs(b[1] - a[1]);
    const h = el("rect", { x: (a[0] + b[0]) / 2 - 5 * u, y: (a[1] + b[1]) / 2 - 5 * u, width: 10 * u, height: 10 * u, fill: "#fff",
      stroke: col, "stroke-width": 1.5 * u, "data-seg": k }, handleLayer);
    h.style.cursor = horiz ? "ns-resize" : "ew-resize";
  }
}
// 지시선을 토막마다 그린다. 점선 무늬는 토막의 시작이 아니라 도면 좌표에 맞춘다(period: 무늬 한 주기). 그래서 같은 줄 위에
// 겹친 토막(병합한 지시선)은 무늬가 정확히 겹쳐 한 줄로 보인다. layout.py 의 _dashed_axis_line 과 같은 규칙이다.
function drawLeader(g, pts, period) {
  while (g.firstChild) g.removeChild(g.firstChild);
  for (let k = 0; k + 1 < pts.length; k++) {
    let [a, b] = [pts[k], pts[k + 1]];
    if (a[0] === b[0] && a[1] === b[1]) continue;
    const h = a[1] === b[1], v = a[0] === b[0];
    if ((h && a[0] > b[0]) || (v && a[1] > b[1])) [a, b] = [b, a];          // 작은 좌표에서 시작한다
    const s = h ? a[0] : a[1];
    el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], "stroke-dashoffset": h || v ? ((s % period) + period) % period : 0 }, g);
  }
}
function placeItem(i, quiet) {
  const it = S.layout.items[i], n = itemNodes[i];
  if (!n) return;
  const p = n.dot || n.photo ? { x: it.x, y: it.y } : cardPos(it);
  n.g.setAttribute("transform", "translate(" + p.x + " " + p.y + ")");
  if (n.line) {                                    // 사진 표시 설비의 선과 설치 지점
    const pts = routeOf(it);
    drawLeader(n.line, pts, 9 * n.u);
    drawLeader(n.hit, pts, 9 * n.u);
    n.anchor.setAttribute("x", it.x - 6 * n.u); n.anchor.setAttribute("y", it.y - 6 * n.u);
  }
  if (!quiet && selItems().includes(i)) drawHandles();
}
function selItems() { return selected && selected.type === "item" ? selected.items : []; }
// 고른 꾸밈 요소: 하나만 고르면 {type:"el"}, 끌어서 고르기·Ctrl+A 로 여러 개 고르면 {type:"item", items, els} 의 els.
function selEls() { return !selected ? [] : selected.type === "el" ? [selected.index] : (selected.els || []); }
function selectItems(list) { select(list.length ? { type: "item", items: list } : null); }
function markSelection() {
  const picked = selItems();
  itemNodes.forEach((n, i) => {
    const on = picked.includes(i);
    if (n.dot) {
      n.card.setAttribute("stroke", on ? "#000" : "#fff");
      n.card.setAttribute("stroke-width", (on ? 3 : 1.5) * n.u);
    } else {
      n.card.setAttribute("stroke", on ? "#000" : n.col);
      n.card.setAttribute("stroke-width", (on ? 3 : 2) * n.u);
      n.card.setAttribute("stroke-dasharray", on ? "none" : 4 * n.u + " " + 3 * n.u);
    }
  });
  markElement();
  drawHandles();
  // 선택한 설비를 설비 목록에서도 표시한다. 방금 고른 설비의 카드가 보이도록 목록을 움직인다.
  const ids = picked.map((i) => S.layout.items[i].eq);
  const last = ids[ids.length - 1];
  for (const row of $("eqList").querySelectorAll(".eq")) {        // 설비 표의 행
    const on = ids.includes(row.dataset.eq);
    if (on && row.dataset.eq === last && !row.classList.contains("on")) row.scrollIntoView({ block: "nearest" });
    row.classList.toggle("on", on);
  }
}
function markElement() {                           // 고른 요소의 둘레에 파란 점선을 그린다
  const old = layer.querySelector("#elSel");
  if (old) old.remove();
  const nodes = selEls().map((i) => elNodes[i]).filter(Boolean);
  if (!nodes.length) return;
  const u = cardSize() / BASE, g = el("g", { id: "elSel", "pointer-events": "none" }, layer);
  for (const n of nodes) el("rect", { x: n.getAttribute("x"), y: n.getAttribute("y"), width: n.getAttribute("width"), height: n.getAttribute("height"),
    fill: "none", stroke: "#2e75b6", "stroke-width": 1.5 * u, "stroke-dasharray": 5 * u + " " + 3 * u }, g);
}
function select(sel) {
  selected = sel;
  markSelection();
  drawSelection();
}
// ---- 누르기로 배치 ----
// 설비 목록의 "신규"·"기존"을 누르면 켜진다. 켜져 있는 동안 도면을 누를 때마다 그 설비를 하나씩 배치하는다.
// 같은 표를 다시 누르거나 Esc·오른쪽 단추로 끝낸다. 다른 표를 누르면 그 설비로 바뀐다.
function markChip(chip) {
  const p = board === "hw" ? hwArm : placing;         // HW 구성도에서는 점선 자리에 놓으려고 고른 설비
  const on = !!p && chip.dataset.eq === p.eq && chip.dataset.kind === p.kind;
  const col = colorOf(chip.dataset.kind);
  chip.classList.toggle("armed", on);
  chip.style.background = on ? col : "#fff";
  chip.style.color = on ? inkOn(col) : "";
}
// 정해진 수량(기준정보 수량)까지만 배치하는다. 더 배치하려면 설비 카드를 눌러 설비 정보 창에서 수량을 늘린다.
function remaining(eqId, kind) {
  const e = S.equipment.find((x) => x.id === eqId);
  if (!e) return 0;
  return (kind === "new" ? e.qty_new : e.qty_existing) - placedCount(eqId, kind);
}
let noticeTimer = null;
function notice(text) {                            // 도면 아래쪽에 잠깐 알린다
  const n = $("notice");
  n.textContent = text; n.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { n.hidden = true; }, 5000);
}
function fullText(eqId, kind) {
  const e = S.equipment.find((x) => x.id === eqId);
  const label = kind === "new" ? "신규" : "기존", want = e ? (kind === "new" ? e.qty_new : e.qty_existing) : 0;
  return (e ? e.name : eqId) + " " + label + " " + want + "대를 모두 배치했습니다. 더 배치하려면 설비 표에서 수량을 늘리십시오.";
}
function canPlace(eqId, kind) {                    // 배치할 수 있으면 true, 아니면 알리고 false
  if (remaining(eqId, kind) > 0) return true;
  notice(fullText(eqId, kind));
  return false;
}
function placingInfo() {                           // 배치하는 설비와 남은 수량
  const e = S.equipment.find((x) => x.id === placing.eq);
  const want = placing.kind === "new" ? e.qty_new : e.qty_existing;
  return { e, label: placing.kind === "new" ? "신규" : "기존", rest: want - placedCount(e.id, placing.kind) };
}
function updatePlaceHint() {
  const h = $("placeHint");
  if (!placing || !S || !S.equipment.some((x) => x.id === placing.eq)) { h.hidden = true; return; }
  const { e, label, rest } = placingInfo();
  const tail = "남은 수량 " + Math.max(0, rest) + "대";
  h.textContent = (e.number == null ? "" : e.number + ". ") + e.name + " " + label + " 배치 · " + tail + " · Esc로 끝냄";
  h.style.borderColor = colorOf(placing.kind);
  h.hidden = false;
}
function drawGhost() {
  while (ghost.firstChild) ghost.removeChild(ghost.firstChild);
  const e = placing && S ? S.equipment.find((x) => x.id === placing.eq) : null;
  if (!e || !hover || !S.drawing) { ghost.setAttribute("visibility", "hidden"); return; }
  const col = colorOf(placing.kind), u = cardSize() / BASE, num = e.number == null ? "?" : e.number;
  ghost.setAttribute("visibility", "visible");
  ghost.setAttribute("transform", "translate(" + hover.x + " " + hover.y + ")");
  if (isPhoto()) {                                 // 번호+사진: 누른 자리에 카드가 놓인다
    const card = cardSize(), h = card / 2;
    el("rect", { x: -h, y: -h, width: card, height: card, fill: "#fff", stroke: col, "stroke-width": 2 * u, "stroke-dasharray": 4 * u + " " + 3 * u }, ghost);
    el("circle", { cx: -h + 7 * u, cy: -h + 7 * u, r: 9 * u, fill: col }, ghost);
    el("text", { x: -h + 7 * u, y: -h + 11 * u, "font-size": 11 * u, "font-weight": "bold", "text-anchor": "middle", fill: inkOn(col) }, ghost).textContent = num;
  } else if (!isCard()) {                          // 번호: 실제로 놓일 번호과 같은 모양
    el("circle", { r: DOT_R * u, fill: col }, ghost);
    el("text", { y: DOT_R * u * 0.36, "font-size": DOT_R * u, "font-weight": "bold", "text-anchor": "middle", fill: inkOn(col) }, ghost).textContent = num;
  } else {                                         // 카드 방식: 누른 자리가 설치 지점이고 카드는 그 위에 배치된다
    const card = cardSize(), h = card / 2, up = Math.round(1.6 * card);
    el("line", { x1: 0, y1: 0, x2: 0, y2: -up, stroke: col, "stroke-width": 2 * u, "stroke-dasharray": leaderDash(u) }, ghost);
    el("rect", { x: -6 * u, y: -6 * u, width: 12 * u, height: 12 * u, fill: col }, ghost);
    el("rect", { x: -h, y: -up - h, width: card, height: card, fill: "#fff", stroke: col, "stroke-width": 2 * u, "stroke-dasharray": 4 * u + " " + 3 * u }, ghost);
    el("circle", { cx: -h + 7 * u, cy: -up - h + 7 * u, r: 9 * u, fill: col }, ghost);
    el("text", { x: -h + 7 * u, y: -up - h + 11 * u, "font-size": 11 * u, "font-weight": "bold", "text-anchor": "middle", fill: inkOn(col) }, ghost).textContent = num;
  }
}
function baseCursor() { return placing ? "crosshair" : "default"; }
function setPlacing(p) {
  placing = p;
  for (const c of document.querySelectorAll("#eqList .chip")) markChip(c);
  svg.style.cursor = baseCursor();
  updatePlaceHint();
  drawGhost();
}
function placeAt(p) {                              // 누른 자리가 설치 위치다. 카드 방식은 카드를 포함해 그 위에 둔다
  if (!canPlace(placing.eq, placing.kind)) { setPlacing(null); return; }
  const it = { eq: placing.eq, kind: placing.kind, x: p.x, y: p.y };
  if (isCard()) { it.cx = p.x; it.cy = p.y - Math.round(1.6 * cardSize()); }
  S.layout.items.push(it);
  selected = { type: "item", items: [S.layout.items.length - 1] };
  changed();
  if (remaining(it.eq, it.kind) <= 0) {            // 다 배치하면 배치를 끝낸다
    const done = placingInfo();
    setPlacing(null);
    notice(done.e.name + " " + done.label + " 수량을 모두 배치했습니다.");
  }
}
function draw() {
  renderWorkspace();
  drawList();
  drawStage();
  markSelection();
  drawSelection();
  updatePlaceHint();
  $("undo").disabled = undoStack.length === 0;
  $("redo").disabled = redoStack.length === 0;
}
let keepSelPanel = false;                          // 참이면 선택 항목을 다시 그리지 않는다(요소 글자 칸의 change 참고)
function drawSelection() {
  if (keepSelPanel) return;
  const box = $("sel");
  box.innerHTML = "";
  const info = document.createElement("span");
  box.append(info);
  const addBtn = (label, title, fn) => {
    const b = document.createElement("button");
    b.textContent = label; b.title = title; b.addEventListener("click", fn);
    if (label === "삭제") b.className = "danger";
    box.append(b);
  };
  // 묶음 단추(▾): 누르면 세부 단추가 단추 아래(자리가 없으면 위)에 뜬다. 모양과 닫기는 머리줄의 묶음 단추(.mnu, 12_export_ppt.js)와 같다.
  // 선택 항목 칸은 오른쪽 아래에 있어 칸 밖으로 펼치려고 화면 기준 자리(fixed)에 둔다(2026-12-03 사용자 지시: 정렬·동일 간격 묶기)
  const addMenu = (label, title, items) => {
    const m = document.createElement("span"), b = document.createElement("button"), pop = document.createElement("div");
    m.className = "mnu"; b.className = "mbtn"; pop.className = "mpop"; pop.hidden = true;
    b.textContent = label + " ▾"; b.title = title; b.setAttribute("aria-haspopup", "true"); b.setAttribute("aria-expanded", "false");
    for (const [name, tip, fn] of items) {
      const o = document.createElement("button");
      o.textContent = name; o.title = tip;
      o.addEventListener("click", (ev) => { ev.stopPropagation(); closeMenus(); fn(); });
      pop.append(o);
    }
    b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const open = pop.hidden;
      closeMenus(m);
      pop.hidden = !open; b.setAttribute("aria-expanded", String(open));
      if (!open) return;
      const r = b.getBoundingClientRect(), h = pop.offsetHeight, w = pop.offsetWidth;
      pop.style.position = "fixed";
      pop.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left)) + "px";
      pop.style.top = (r.bottom + 4 + h > innerHeight - 8 ? Math.max(8, r.top - 4 - h) : r.bottom + 4) + "px";
    });
    m.append(b, pop);
    box.append(m);
  };
  // 고른 것이 없으면 범위 고르기를 알리고, 배치가 둘 이상이면 '모두 선택'을 둔다(2026-12-02 사용자 점검: 배치 13개를 하나씩 지웠다).
  // 모두 고른 뒤의 '삭제'는 확인을 받는다(removeSelected)
  if (!selected) {
    info.textContent = "도면에서 설비를 선택하십시오. 빈 곳을 끌면 여러 개를 선택합니다.";
    if (!sbOn() && S.layout && S.layout.items.length + S.layout.elements.length > 1) addBtn("모두 선택", "이 도면의 배치를 모두 선택합니다", selectAll);
    return;
  }
  if (selected.type === "el") {
    const e = S.layout.elements[selected.index];
    info.textContent = EL_NAMES[e.type];
    if (e.type !== "key") {                          // 글자와 목록의 제목은 고칠 수 있다
      const inp = document.createElement("input");
      inp.type = "text"; inp.id = "elText"; inp.maxLength = 200;
      inp.value = e.type === "list" ? (e.text == null ? "설치 장비 목록" : e.text) : (e.text || "");
      inp.title = e.type === "list" ? "목록의 제목(비우면 제목 없음)" : "표시할 글자";
      // 글자를 고친 뒤 곧바로 단추(삭제 등)를 누르면, 단추를 누르는 순간 이 change 가 먼저 일어난다. 이때 선택 항목을 다시
      // 그리면 누르던 단추가 사라져 클릭이 전달되지 않는다(2026-11-23 사용자 보고: 요소가 삭제되지 않음). 글자만 바뀌어 단추
      // 구성은 같으므로 선택 항목은 다시 그리지 않는다.
      inp.addEventListener("change", () => { e.text = inp.value; keepSelPanel = true; try { changedElement(); } finally { keepSelPanel = false; } });
      box.append(inp);
    }
    const scale = (f) => { e.size = Math.min(300, Math.max(6, Math.round(e.size * f * 10) / 10)); changedElement(); };
    addBtn("작게", "글자를 줄입니다", () => scale(1 / 1.15));
    addBtn("크게", "글자를 키웁니다", () => scale(1.15));
    if (e.type === "list") {
      addBtn("좁게", "목록의 너비를 줄입니다", () => { e.w = Math.max(50, Math.round(e.w / 1.15)); changedElement(); });
      addBtn("넓게", "목록의 너비를 늘립니다", () => { e.w = Math.min(20000, Math.round(e.w * 1.15)); changedElement(); });
    }
    addBtn("삭제", "선택한 요소를 삭제합니다", removeSelected);
    return;
  }
  const picked = selItems(), els = selEls();
  if (picked.length === 1 && !els.length) {
    const it = S.layout.items[picked[0]];
    const e = S.equipment.find((x) => x.id === it.eq);
    info.textContent = (e ? e.name : it.eq) + " (" + (it.kind === "new" ? "신규" : "기존") + ")";
    if (isCard()) {
      // 사진 숨김은 카드 자리와 지시선의 꺾이는 점을 설치 지점에 대한 상대 위치로 기억하고(hidden_card), 사진 표시는 그 자리로 되살린다
      // (2026-11-26 사용자 요청: 숨겼다 다시 보이면 사진이 설비 위로 돌아가 다시 배치해야 했다). 숨긴 동안 번호를 옮겨도 같은 간격으로 따라온다
      if (it.cx == null) addBtn("이미지 표시", "설비 이미지를 위에 두고 지시선으로 잇습니다", () => {
        const h = it.hidden_card;
        delete it.nocard; delete it.hidden_card;
        if (h) {
          it.cx = it.x + h.dx; it.cy = it.y + h.dy;
          if (h.bends && h.bends.length) it.bends = h.bends.map(([bx, by]) => [it.x + bx, it.y + by]);
        } else { it.cx = it.x; it.cy = it.y - Math.round(1.6 * cardSize()); }
        changed();
      });
      else {
        addBtn("이미지 숨김", "이미지와 지시선을 숨기고 번호만 표시합니다", () => {
          it.hidden_card = { dx: it.cx - it.x, dy: it.cy - it.y };
          if (it.bends && it.bends.length) it.hidden_card.bends = it.bends.map(([bx, by]) => [bx - it.x, by - it.y]);
          delete it.cx; delete it.cy; delete it.bends; it.nocard = true; changed();
        });
        if (it.bends) addBtn("지시선 자동", "지시선을 자동 모양으로 되돌립니다", () => { delete it.bends; changed(); });
      }
    }
    const other = it.kind === "new" ? "existing" : "new";
    addBtn(it.kind === "new" ? "기존으로 변경" : "신규로 변경", "신규·기존 구분을 바꿉니다", () => {
      if (!canPlace(it.eq, other)) return;           // 바꿀 구분의 수량이 차 있으면 바꾸지 않는다
      it.kind = other; changed();
    });
  } else {
    info.textContent = [picked.length ? "설비 " + picked.length + "개" : "", els.length ? "요소 " + els.length + "개" : ""].filter(Boolean).join(", ") + " 선택";
    if (picked.length > 1) {
      // 정렬·동일 간격은 묶음 단추로(2026-12-03 사용자 지시). 메뉴 안 이름은 한글·PowerPoint 의 맞춤과 같은 말(왼쪽·오른쪽·위쪽·아래쪽)
      addMenu("정렬", "고른 설비를 한쪽 끝에 맞춥니다", [
        ["왼쪽", "가장 왼쪽 설비에 맞춥니다", () => alignItems("x")],
        ["오른쪽", "가장 오른쪽 설비에 맞춥니다", () => alignItems("x", true)],
        ["위쪽", "가장 위쪽 설비에 맞춥니다", () => alignItems("y")],
        ["아래쪽", "가장 아래쪽 설비에 맞춥니다", () => alignItems("y", true)]]);
      // 양 끝 설비는 두고 가운데 설비를 같은 간격으로 놓는다. 셋 이상일 때만 뜻이 있어 그때만 보인다(쓸 수 없는 단추는 숨긴다, ui_guide 5장)
      if (picked.length > 2) addMenu("동일 간격", "양 끝 사이를 같은 간격으로 놓습니다", [
        ["가로 간격", "양 끝은 두고 가로 간격을 같게 합니다", () => spreadItems("x")],
        ["세로 간격", "양 끝은 두고 세로 간격을 같게 합니다", () => spreadItems("y")]]);
      const withCard = picked.map((i) => S.layout.items[i]).filter((it) => it.cx != null);
      if (isCard() && withCard.length > 1) {
        if (withCard.some((it) => it.bends)) addBtn("지시선 자동", "지시선을 자동 모양으로 되돌립니다", () => { for (const it of withCard) delete it.bends; changed(); });
      }
    }
  }
  addBtn("삭제", "선택한 것을 삭제합니다", removeSelected);
}
function selectAll() { toggleSelected(S.layout.items.map((it, i) => i), S.layout.elements.map((e, i) => i)); }
const BIG_DELETE = 5;      // 한 번에 이만큼 이상 지우면 묻는다. 서버도 이 수부터 지우기 전 사본을 남긴다(history.BIG_LAYOUT)
async function removeSelected() {
  if (!selected) return;
  // 도면의 배치를 모두 지울 때(2026-12-02 사용자 점검, 앱 안의 확인 창 ask)와 설비 표시를 많이 지울 때(2026-12-03) 묻는다.
  // 실행 취소로 되돌릴 수 있고, 저장하면 관리 창 '변경 기록'에 남는다
  const its = selItems().slice(), els = selEls().slice();
  const all = its.length + els.length > 1 && its.length === S.layout.items.length && els.length === S.layout.elements.length;
  if (all || its.length >= BIG_DELETE) {
    const what = [its.length ? "설비 " + its.length + "개" : "", els.length ? "요소 " + els.length + "개" : ""].filter(Boolean).join("와 ");
    if (!(await ask((all ? "이 도면의 " + what + "를 모두" : "선택한 " + what + "를") + " 삭제하시겠습니까? 실행 취소로 되돌릴 수 있습니다."))) return;
  }
  for (const i of els.sort((a, b) => b - a)) S.layout.elements.splice(i, 1);
  for (const i of its.sort((a, b) => b - a)) S.layout.items.splice(i, 1);
  selected = null;
  changed();
}
