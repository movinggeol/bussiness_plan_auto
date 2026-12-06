// 설비 번호 고치기: 번호 칸에 새 번호를 넣으면 그 자리로 옮기고 나머지는 한 칸씩 밀린다(기준정보의 numbering, 범례 창과 같은 값).
function editNumber(no, e) {
  if (no.querySelector("input")) return;
  const count = S.equipment.filter((x) => x.number != null).length;
  const inp = document.createElement("input");
  inp.type = "number"; inp.min = 1; inp.max = count; inp.value = e.number;
  inp.title = "1~" + count + " 사이 번호";
  no.textContent = "";
  no.classList.add("editing");
  no.append(inp);
  inp.focus(); inp.select();
  let done = false;
  const finish = (save) => {
    if (done) return;
    done = true;
    const n = Number(inp.value);
    if (!save || n === e.number) { drawList(); return; }
    if (!Number.isInteger(n) || n < 1 || n > count) { drawList(); setStatus("번호는 1부터 " + count + "까지 넣을 수 있습니다", true); return; }
    setNumber(e, n);
  };
  inp.addEventListener("click", (ev) => ev.stopPropagation());
  inp.addEventListener("keydown", (ev) => {
    ev.stopPropagation();                            // 도면 단축키(방향키·Delete 등)로 넘기지 않는다
    // Esc 는 번호 고치기만 그만둔다(preventDefault 가 없으면 '자세히' 창까지 닫혔다, 2026-12-02 전사 점검)
    if (ev.key === "Enter") finish(true); else if (ev.key === "Escape") { ev.preventDefault(); finish(false); }
  });
  inp.addEventListener("blur", () => finish(true));
}
// 설비 표의 순서 바꾸기(2026-11-26 사용자 요청): 번호 칸 왼쪽 손잡이를 끌어 다른 설비 줄에 놓는다. 줄의 위쪽 절반이면 그 앞, 아래쪽이면
// 그 뒤로 간다(범례 창과 같다). 순서는 범례 번호이며 번호 고치기(setNumber)와 같은 값을 바꾼다. 손잡이를 누를 때만 줄이 끌린다
// (놓기 칸의 신규·기존 표를 도면으로 끄는 것과 섞이지 않는다). 2026-12-02 부터 포인터 이벤트로 끈다(dragReorder).
function eqRowDrag(row, box, e) {
  const grip = document.createElement("span");
  grip.className = "grip"; grip.textContent = "⋮⋮"; grip.title = "끌어서 순서를 바꿉니다";
  grip.addEventListener("click", (ev) => ev.stopPropagation());   // 설비 정보 창을 열지 않는다
  box.append(grip);
  dragReorder(grip, row, {
    items: () => [...row.parentElement.children].filter((r) => r.classList.contains("eq") && r.querySelector(".nob .grip")),
    drop: (to, before) => {
      const m = S.equipment.find((x) => x.id === e.id), t = S.equipment.find((x) => x.id === to.dataset.eq);
      if (!m || !t || m.number == null || t.number == null) return;
      let n = t.number + (before ? 0 : 1);
      if (m.number < n) n -= 1;
      if (n !== m.number) setNumber(m, n);
    },
  });
}
// 끌어서 순서 바꾸기(공용, 2026-12-02 사용자 점검: 앱에 내장된 브라우저에서는 HTML5 끌어 놓기(draggable·drop)가 일어나지 않아 범례 번호
// 순서를 끌어 바꿀 수 없었다). 포인터 이벤트로 한다. handle 을 누른 채 4px 넘게 움직이면 item 을 끌고, items() 중 다른 것 위에서 놓으면
// drop(target, before) 를 부른다. before: 놓은 자리가 target 의 앞쪽 절반인가(같은 줄에 나란히 있으면 왼쪽, 위아래로 있으면 위쪽).
// 놓을 자리는 over-top·over-bottom(나란히면 over-left·over-right)으로, 끄는 것은 dragging 으로 보인다. 목록이 스크롤되면 끝에 닿을 때 굴린다.
// whole: handle 이 item 전체(칩·줄). 그 안의 단추·입력 칸·선택 상자를 누른 것은 끌기가 아니고, 끈 뒤에는 그 누름의 click 을 막는다.
// 설비 표·설치 위치·공정·범례 창의 줄, 수정 창의 대상 설비·연결 기기·상위 시스템 칩, 표준연계 시스템 줄이 쓴다
function dragReorder(handle, item, opt) {
  const sides = ["over-top", "over-bottom", "over-left", "over-right"];
  const clear = () => { for (const el of opt.items()) el.classList.remove(...sides); };
  const scrollerOf = (el) => {                     // 세로로 스크롤되는 가장 가까운 조상
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const oy = getComputedStyle(p).overflowY;
      if ((oy === "auto" || oy === "scroll") && p.scrollHeight > p.clientHeight) return p;
    }
    return null;
  };
  handle.style.touchAction = "none";
  handle.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    if (opt.whole && ev.target !== handle && ev.target.closest("button, input, select, textarea, a")) return;
    ev.preventDefault();                             // 글자 고르기·그림 끌기를 막는다(click 은 그대로 온다)
    const x0 = ev.clientX, y0 = ev.clientY, id = ev.pointerId, box = scrollerOf(item);
    let moving = false, target = null, before = false;
    const move = (e) => {
      if (e.pointerId !== id) return;
      if (!moving) {
        if (Math.hypot(e.clientX - x0, e.clientY - y0) < 4) return;
        moving = true; item.classList.add("dragging");
      }
      if (box) {
        const r = box.getBoundingClientRect();
        if (e.clientY < r.top + 24) box.scrollTop -= 12; else if (e.clientY > r.bottom - 24) box.scrollTop += 12;
      }
      clear(); target = null;
      const me = item.getBoundingClientRect();
      for (const el of opt.items()) {
        if (el === item) continue;
        const r = el.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) continue;
        const row = Math.abs(r.top - me.top) < Math.min(r.height, me.height) / 2;   // 같은 줄에 나란히(칩)
        before = row ? e.clientX < r.left + r.width / 2 : e.clientY < r.top + r.height / 2;
        target = el;
        el.classList.add(row ? (before ? "over-left" : "over-right") : (before ? "over-top" : "over-bottom"));
        break;
      }
    };
    const end = (e) => {
      if (e.pointerId !== id) return;
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", end); window.removeEventListener("pointercancel", end);
      if (!moving) return;
      item.classList.remove("dragging"); clear();
      if (opt.whole) {                               // 끈 뒤의 click 은 누르기(창 열기 등)가 아니다
        const stop = (c) => { c.stopPropagation(); c.preventDefault(); };
        window.addEventListener("click", stop, { capture: true, once: true });
        setTimeout(() => window.removeEventListener("click", stop, { capture: true }), 0);
      }
      if (e.type === "pointerup" && target) opt.drop(target, before);
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", end); window.addEventListener("pointercancel", end);
  });
}
// 목록 안의 순서 옮기기: list 에서 from 번째를 to 번째 항목의 앞(before) 또는 뒤로 옮긴 새 배열
function moveInList(list, from, to, before) {
  const l = list.slice(), [m] = l.splice(from, 1);
  let at = to + (before ? 0 : 1);
  if (from < at) at -= 1;
  l.splice(at, 0, m);
  return l;
}
async function setNumber(e, n) {
  const all = S.legend_all;
  const order = all.filter((x) => x.number != null).sort((a, b) => a.number - b.number).map((x) => x.id).filter((id) => id !== e.id);
  order.splice(n - 1, 0, e.id);
  const rest = all.filter((x) => x.number == null && x.in_legend).map((x) => x.id);   // 수량이 없어 번호가 없는 설비는 뒤에 둔다
  if (!(await flushSave())) { drawList(); return; }
  const r = await postJson("/api/legend", { numbering: order.concat(rest) });
  if (!r.ok) { drawList(); setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  await load(false);
  setStatus(e.name + " 번호를 " + n + "번으로 바꿨습니다");
}
function placedCount(id, kind) {                   // 지금 도면과 다른 도면에 배치된 수를 합친다(수량은 모든 도면을 합쳐 본다)
  const here = S.layout.items.filter((it) => it.eq === id && it.kind === kind).length;
  return here + ((S.placed_elsewhere[id] || {})[kind] || 0);
}
// 설비 표(2026-11-25 사용자 요청, docs/location_table.md): 2.2 도입예정 장비 세부내역과 같은 표가 설비 기준이다. 행은 설비, 열은 설치
// 위치(정하지 않은 고객사는 공정)마다 신규·기존 수량, 단가·합계·금액, 놓기 칸의 [신규 n/n]·[기존 n/n] 표. 칸에 수량을 넣으면 바로 저장한다.
const fmtMan = (won) => (won / 10000).toLocaleString("ko-KR", { maximumFractionDigits: 1 });
function tableKeys() { return S.columns || S.processes || []; }   // 표의 위치 열: 설치 위치(또는 공정). 위치를 정하지 않은 수량은 '미정' 열에 따로 보인다
// HW 구성도·데이터 집계 포인트 작업판의 설비 목록(2026-11-26 사용자 요청: 간단하고 직관적으로). 수량 표 대신 번호·설비·쓰임만 보이고
// 오른쪽 칸을 좁게 두어 그림을 넓게 본다. HW 구성도: 행을 끌어 점선 자리에 놓거나, 행을 누른 뒤 자리를 누른다(신규·기존 표로 구분을 고를 수도 있다).
// 행 아래에 그 설비가 그림에서 쓰이는 곳(집계 장치, 대상 설비 등)을 적어 남은 설비가 보이게 한다. 데이터 집계 포인트: 행을 누르면 도면의 그 설비를 고른다.
function hwUse(id) {                               // HW 구성도에서 그 설비가 쓰이는 곳
  const c = S.collection || { groups: [], office: [] }, is = (r) => r === id || masterRef(r) === id, parts = [];
  const n = (k, v) => { if (v) parts.push(k + (v > 1 ? " " + v : "")); };
  n("집계 장치", c.groups.filter((g) => !g.manual && is(g.collector)).length);
  n("입력 장치", c.groups.filter((g) => g.manual && is(g.collector)).length + c.groups.reduce((s, g) => s + (g.inputs || []).filter((x) => is(x.ref)).length, 0));
  n("대상 설비", c.groups.filter((g) => g.targets.some(is)).length);
  n("연결 기기", (c.office || []).filter((k) => is(officeBase(k))).length);   // 이전 "사무실 기기"(2026-11-27). 여러 번 놓았으면 그 수(2026-12-04)
  return parts.join(" · ");
}
function drawCompactList() {
  const box = $("eqList"), hw = board === "hw";
  box.innerHTML = "";
  const table = document.createElement("table");
  table.className = "eqTable compact";
  const h = table.createTHead().insertRow();
  for (const t of hw ? ["No.", "설비"] : ["No.", "설비", "도면"]) { const c = document.createElement("th"); c.textContent = t; h.append(c); }
  const body = table.createTBody();
  for (const e of S.equipment) {
    if (!hw && !e.in_legend) continue;                // 도면에 없는 설비는 집계 그림에도 없다
    const row = body.insertRow(), kind0 = e.qty_new > 0 || !e.qty_existing ? "new" : "existing";
    row.className = "eq"; row.dataset.eq = e.id;
    const col = colorOf(kind0), no = document.createElement("div");
    no.className = "no"; no.textContent = e.number == null ? "-" : e.number;
    no.style.background = col; no.style.color = inkOn(col);
    row.insertCell().append(no);
    const nmc = row.insertCell(), nrow = document.createElement("div"), pic = document.createElement("div"), nm = document.createElement("div"), b = document.createElement("b");
    nmc.className = "nmc"; nrow.className = "nrow"; pic.className = "pic"; nm.className = "nm";
    if (e.has_image) {
      const img = document.createElement("img");
      img.alt = e.name; img.draggable = false; img.dataset.img = "eq/" + e.id;
      if (imgUrl["eq/" + e.id]) img.src = imgUrl["eq/" + e.id];
      pic.append(img);
    } else pic.textContent = "없음";
    b.textContent = e.name;
    const use = document.createElement("small");
    use.className = "use";
    if (hw) { use.textContent = hwUse(e.id) || "그림에 없음"; use.classList.toggle("none", use.textContent === "그림에 없음"); }
    else {
      const idx = S.layout.items.map((it, i) => (it.eq === e.id ? i : -1)).filter((i) => i >= 0);
      const out = HW && HW.item_group ? idx.filter((i) => !HW.item_group[i]).length : 0;
      use.textContent = idx.length ? (out ? "미집계 " + out + "대" : "모두 집계") : "도면에 없음";
      use.classList.toggle("none", !idx.length || out > 0);
    }
    nm.append(b, use);
    nrow.append(pic, nm);
    nmc.append(nrow);
    if (hw) {                                        // 보기 전용 작업판: 두 번 누르면 설비 정보. 끌어 놓을 곳이 없어 신규·기존 칩과
      row.title = "두 번 누르면 설비 정보를 엽니다";       // 끌기·누르기는 뺐다(2026-12-01 사용자 지시: 알림만 뜨던 쓸데없는 단추)
      row.addEventListener("dblclick", () => openEquipment(e.id));
    } else {
      const last = row.insertCell();
      const n = S.layout.items.filter((it) => it.eq === e.id).length;
      last.className = "num"; last.textContent = n + "대";
      // 보기 전용 작업판: 눌러도 고르지 않는다(2026-11-27 사용자 요청). '수정' 창이 열리면 모달이라 이 목록을 누를 수 없어, 누르면 고르던
      // 처리기는 실행되지 않았다(2026-12-02 전사 점검 4단계에서 지웠다)
      row.title = "";
    }
  }
  box.append(table);
}
function drawList() {
  if ($("eqFullDlg").open) { drawFullTable($("eqFull"), false); drawLpDots(); }   // 자세히 창이 열려 있으면 그 표와 도면도 다시 그린다
  if (sbOn()) { drawCompactList(); return; }
  drawFullTable($("eqList"), true);
}
// 설비 표(2.2 모양). slim: 오른쪽 칸(No.·설비·놓기만 보인다), 아니면 자세히 창(놓기 칸은 숨긴다)
function drawFullTable(box, slim) {
  const act = document.activeElement;              // 수량 칸에서 다음 칸으로 넘어가는 동안 다시 그려도 그 칸을 잃지 않는다
  const keep = act && act.matches && act.matches("input.q") && box.contains(act) ? [act.closest(".eq").dataset.eq, act.dataset.col, act.dataset.kind, act.value, !!act.dataset.allsel] : null;
  box.innerHTML = "";
  if (!slim) $("eqFullCount").textContent = S.equipment.length + "종";
  const keys = tableKeys();
  const table = document.createElement("table");
  table.className = "eqTable" + (slim ? " slim" : "");
  const head = table.createTHead(), h1 = head.insertRow(), h2 = head.insertRow();
  const th = (row, text, span, rows) => { const c = document.createElement("th"); c.textContent = text; if (span) c.colSpan = span; if (rows) c.rowSpan = rows; row.append(c); return c; };
  // 열 순서(2026-11-27 사용자 요청): 합계·미정을 설비 바로 옆에 두어 남은 수량을 보면서 위치 칸에 나눈다. 단가·금액은 끝에 둔다
  th(h1, "No.", 0, 2); th(h1, "설비", 0, 2);
  th(h1, "합계", 2).className = "g"; th(h1, "미정", 2).className = "g";
  // data-loc: 설치 위치 열의 칸(머리·신규·기존·계). 자세히 창은 도면의 방과 서로 강조한다(2026-12-02 사용자 요청, lpHot)
  for (const k of keys) { const c = th(h1, k, 2); c.className = "loc g"; c.dataset.loc = k; }
  th(h1, "단가(만원)", 0, 2).className = "g"; th(h1, "금액(만원)", 0, 2); th(h1, "배치", 0, 2);
  for (let i = 0; i < keys.length + 2; i++)
    for (const kind of ["new", "existing"]) {         // 신규·기존 칸은 도면의 신규·기존 색으로 구분한다
      const c = th(h2, kind === "new" ? "신규" : "기존");
      c.className = "kd" + (kind === "new" ? " g" : "");
      c.style.setProperty("--k", colorOf(kind));
      if (i >= 2) c.dataset.loc = keys[i - 2];       // 앞의 두 쌍은 합계·미정
    }
  const body = table.createTBody();
  const sum = { price: 0, amount: 0, new: {}, existing: {}, tn: 0, te: 0, un: { new: 0, existing: 0 }, over: { new: 0, existing: 0 } };
  for (const e of S.equipment) {
    const row = body.insertRow();
    row.className = "eq";
    row.dataset.eq = e.id;
    const pic = document.createElement("div");
    pic.className = "pic";
    if (e.has_image) {
      const img = document.createElement("img");
      img.alt = e.name;
      img.draggable = false;                  // 그림 자체가 끌려 나가지 않게 한다(끌어다 배치는 아래의 표로 한다)
      img.dataset.img = "eq/" + e.id;
      if (imgUrl["eq/" + e.id]) img.src = imgUrl["eq/" + e.id];
      pic.append(img);
    } else pic.textContent = "없음";
    const no = document.createElement("div");
    no.className = "no";
    no.textContent = e.number == null ? "-" : e.number;
    no.style.background = colorOf(e.qty_new > 0 ? "new" : "existing");
    no.style.color = inkOn(colorOf(e.qty_new > 0 ? "new" : "existing"));
    const nm = document.createElement("div");
    nm.className = "nm";
    const b = document.createElement("b");
    b.textContent = e.name;
    nm.append(b);
    if (e.nw) { const t = document.createElement("span"); t.className = "tag"; t.textContent = "N/W"; b.append(t); }
    if (e.number != null) {                           // 번호를 눌러 바로 고친다(범례 창의 순서와 같은 값)
      no.classList.add("edit");
      no.title = "눌러서 번호를 바꿉니다";
      no.tabIndex = 0;
      no.setAttribute("role", "button");
      no.addEventListener("click", (ev) => { ev.stopPropagation(); editNumber(no, e); });
      no.addEventListener("keydown", (ev) => { if (ev.target === no && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); editNumber(no, e); } });
    }
    const noc = row.insertCell(), nob = document.createElement("div");
    nob.className = "nob";
    if (e.number != null) eqRowDrag(row, nob, e);    // 번호가 있는 설비는 왼쪽 손잡이를 끌어 순서(범례 번호)를 바꾼다
    nob.append(no);
    noc.append(nob);
    const nmc = row.insertCell(), nrow = document.createElement("div");
    nmc.className = "nmc open"; nrow.className = "nrow";
    nrow.append(pic, nm);
    nmc.append(nrow);
    // 설비 정보 창은 설비 칸(그림·명칭)을 누를 때만 연다. 수량 칸 사이·단가 등 다른 칸을 눌러도 열리지 않는다(2026-11-27 사용자 요청)
    nmc.title = "눌러서 설비 정보를 엽니다";
    nmc.addEventListener("click", () => openEquipment(e.id));
    const cell = (text, cls) => { const c = row.insertCell(); c.textContent = text; if (cls) c.className = cls; return c; };
    // 수량 칸: 위치별 칸(data-col=위치)과 합계 칸(data-col=TOTAL_COL). 합계가 설비의 신규·기존 수량이고, 위치 칸은 그것을 나눈다(saveTableQty)
    const qtyInput = (k, kind, n, title) => {
      const inp = document.createElement("input");
      // 숫자 글 칸(2026-12-03 사용자 점검: number 칸은 위아래 단추가 누름을 가로채고, 누르는 즉시 저장·다시 그리기가 돌아 치던 값과 포커스를 잃었다).
      // 숫자만 남기고, 저장은 칸을 떠나거나 Enter 일 때(change)
      inp.type = "text"; inp.inputMode = "numeric"; inp.maxLength = 5; inp.autocomplete = "off"; inp.className = "q" + (k === TOTAL_COL ? " tot" : "");
      inp.value = n ? n : ""; inp.placeholder = k === TOTAL_COL ? "0" : "";   // 위치 칸의 0 은 비워 두어 넣은 수량만 눈에 띄게 한다
      inp.dataset.col = k; inp.dataset.kind = kind;
      inp.title = title + " " + (kind === "new" ? "신규" : "기존");
      inp.dataset.orig = inp.value;                   // Esc 로 되돌릴 값
      inp.addEventListener("change", () => { delete inp.dataset.typed; saveTableQty(e.id, inp); });
      // 다시 그리는 사이에 친 값(typed, 아래 keep)은 change 가 나지 않을 수 있어 칸을 떠날 때 저장한다
      inp.addEventListener("blur", () => { if (inp.dataset.typed) { delete inp.dataset.typed; saveTableQty(e.id, inp); } });
      inp.addEventListener("keydown", (ev) => qtyKey(ev, inp));
      // 칸에 들어오면(누르기, Tab, 화살표) 값 전체를 골라 둔다. 숫자를 치면 그 값으로 바뀐다(표 계산기처럼, 2026-11-27 시연 회의)
      inp.addEventListener("focus", () => { inp.select(); inp.dataset.allsel = "1"; });
      // 숫자가 아닌 글자를 지우지 않고 틀린 값으로 표시한다(2026-12-04 기능 점검: "2.5"가 점만 빠져 25로, "-5"가 5로 저장됐다). 저장할 때 막는다
      inp.addEventListener("input", () => { delete inp.dataset.allsel; inp.classList.toggle("bad", qtyValue(inp.value) == null); });   // 친 뒤에는 '모두 고름'이 아니다(다시 그릴 때 커서를 끝에 둔다)
      inp.addEventListener("mouseup", (ev) => { if (document.activeElement === inp && !inp.dataset.picked) { inp.dataset.picked = "1"; ev.preventDefault(); } });
      inp.addEventListener("blur", () => { delete inp.dataset.picked; });
      inp.style.setProperty("--k", colorOf(kind));
      const pv = qtyPending[qtyKeyOf(e.id, k, kind)];  // 저장을 기다리는 값(앞 칸의 저장으로 표를 다시 그려도 친 값을 보인다)
      if (pv != null) inp.value = pv === "0" ? "" : pv;
      const c = row.insertCell();
      c.append(inp);
      if (kind === "new") c.className = "g";
      if (k !== TOTAL_COL) c.dataset.loc = k;
      return inp;
    };
    // 합계 칸은 사용자가 정한 수량(계획)이다. 위치 칸의 합이 그보다 많아지면 막지 않고 합계를 빨간 글씨로, 미정 칸에 "+n 초과"를 보인다.
    // 미정 칸을 누르면 합계를 위치 합으로 올려 해소한다(2026-11-27 사용자 결정, 정한 수량은 기준정보 qty_plan 에 남는다)
    if (e.nw) { cell(e.qty_new, "num g"); cell(e.qty_existing, "num"); }
    else for (const kind of ["new", "existing"]) {
      const over = planOver(e, kind), total = kind === "new" ? e.qty_new : e.qty_existing;
      const inp = qtyInput(TOTAL_COL, kind, total - over, "설비 수량");
      if (over) { inp.classList.add("over"); inp.title = "위치 합 " + total + "대가 " + over + "대 많습니다"; }
    }
    for (const kind of ["new", "existing"]) {          // 미정: 위치에 나누지 않은 수량(고치지 않고 보기만 한다. 합계·위치 칸을 고치면 따라 바뀐다)
      const total = kind === "new" ? e.qty_new : e.qty_existing, un = e.nw ? 0 : e.by_process[kind][NO_PROCESS] || 0, over = e.nw ? 0 : planOver(e, kind);
      const c = cell(e.nw ? "-" : over ? "+" + over + " 초과" : un ? un : total ? "✓" : "",
        "un" + (kind === "new" ? " g" : "") + (over ? " over" : un ? " todo" : total && !e.nw ? " done" : ""));
      c.dataset.kind = kind;
      c.title = over ? "눌러서 합계를 " + total + "대로 늘립니다" : un ? "위치에 나눌 수량 " + un + "대" : "";
      if (over) c.addEventListener("click", () => raisePlan(e, kind));
      if (!e.nw) { sum.un[kind] += un; sum.over[kind] += over; }
    }
    for (const k of keys) {
      for (const kind of ["new", "existing"]) {
        const n = e.by_process[kind][k] || 0;
        qtyInput(k, kind, n, k).disabled = e.nw;      // N/W 항목(4.4)은 위치별 수량이 없다
        if (!e.nw) sum[kind][k] = (sum[kind][k] || 0) + n;
      }
    }
    cell(e.nw ? "-" : fmtMan(e.unit_price), "num g");
    cell(e.nw ? "-" : fmtMan(e.unit_price * e.qty_new), "num");
    if (!e.nw) { sum.price += e.unit_price; sum.amount += e.unit_price * e.qty_new; sum.tn += e.qty_new; sum.te += e.qty_existing; }
    const place = row.insertCell();
    if (!e.in_legend) {                               // 범례에서 뺀 설비는 번호가 없어 도면에 놓지 않는다
      const out = document.createElement("div");
      out.className = "out";
      out.textContent = "범례에서 제외";
      out.title = "범례 창에서 다시 추가할 수 있습니다";
      place.append(out);
      continue;
    }
    const chips = document.createElement("div");
    chips.className = "chips";
    for (const [kind, label] of [["new", "신규"], ["existing", "기존"]]) {
      const chip = document.createElement("div");
      chip.className = "chip";
      chip.textContent = label + " " + placedCount(e.id, kind) + "/" + (kind === "new" ? e.qty_new : e.qty_existing);   // 배치한 수/기준정보 수량
      chip.title = "누르면 도면에 연속으로 배치합니다";
      chip.dataset.eq = e.id;
      chip.dataset.kind = kind;
      chip.tabIndex = 0;
      chip.setAttribute("role", "button");
      chip.draggable = true;
      chip.style.borderColor = colorOf(kind);
      markChip(chip);
      chip.addEventListener("dragstart", (ev) => ev.dataTransfer.setData("text/plain", JSON.stringify({ eq: e.id, kind })));
      chip.addEventListener("click", (ev) => {        // 설비 정보 창은 열지 않는다
        ev.stopPropagation();
        // 도면이 없으면 놓을 곳이 없다(전에는 배치 안내만 뜨고 눌러도 놓이지 않았다, 2026-11-25)
        if (!S.drawing) { notice("도면이 없습니다. 왼쪽 '도면'에서 추가하십시오."); return; }
        const same = !!placing && placing.eq === e.id && placing.kind === kind;
        if (same) setPlacing(null);
        else if (canPlace(e.id, kind)) setPlacing({ eq: e.id, kind });
        else if (placing) setPlacing(null);
      });
      chip.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); chip.click(); } });
      chips.append(chip);
    }
    place.append(chips);
  }
  const foot = table.createTFoot().insertRow();      // 계: 2.2 의 계 행과 같은 합(N/W 항목은 뺀다)
  const fc = (text, cls, span) => { const c = foot.insertCell(); c.textContent = text; if (cls) c.className = cls; if (span) c.colSpan = span; return c; };
  fc("계", "", 2); fc(sum.tn - sum.over.new, "num g"); fc(sum.te - sum.over.existing, "num");
  fc(sum.un.new || "", "num un g" + (sum.un.new ? " todo" : "")); fc(sum.un.existing || "", "num un" + (sum.un.existing ? " todo" : ""));
  for (const k of keys) { fc(sum.new[k] || 0, "num g").dataset.loc = k; fc(sum.existing[k] || 0, "num").dataset.loc = k; }
  fc(fmtMan(sum.price), "num g"); fc(fmtMan(sum.amount), "num"); fc("");
  box.append(table);
  if (!slim) { freezeLeft(table); eqFullPaging(table); }   // 왼쪽 고정 열은 모든 행이 보일 때 잰다
  if (!(S.columns || S.processes || []).length) {
    const p = document.createElement("p");
    p.className = "hint";
    p.textContent = "설치 위치가 없습니다. '설치 위치'에서 추가하십시오.";
    box.append(p);
  }
  if (keep) {
    const again = box.querySelector(`.eq[data-eq="${CSS.escape(keep[0])}"] input.q[data-col="${CSS.escape(keep[1])}"][data-kind="${keep[2]}"]`);
    if (again) {
      again.focus();
      // 앞 칸의 저장이 끝나 표를 다시 그리는 사이에 이 칸에 친 숫자를 잃지 않는다(두 자리 수의 첫 숫자가 사라졌다, 2026-11-25).
      // 칸에 들어오면 값을 모두 고르므로(focus) 값을 다시 넣어 고른 것을 풀고 커서를 끝에 둔다. 이어 친 숫자가 뒤에 붙는다
      // 아직 치지 않은 칸(값 전체를 고른 채)은 그대로 고른 채 둔다. 표를 다시 그린 직후에 친 숫자가 값 뒤에 붙었다("12"에 7 → "127", 2026-11-30)
      const typed = keep[3] !== again.value;
      if (keep[4] && !typed) again.select();
      else { again.value = ""; again.value = keep[3]; delete again.dataset.allsel; }
      if (typed) again.dataset.typed = "1";
    }
  }
}
// 자세히 창: 번호·설비·합계·미정 열을 왼쪽에 붙여 두어 위치 열을 옆으로 밀어도 남은 수량이 보인다(열 너비를 재어 left 를 정한다)
function freezeLeft(table) {
  const first = table.tBodies[0].rows[0];
  if (!first) return;
  // 표 왼쪽 끝에서의 거리(offsetLeft 는 기준이 창이 될 수 있어 쓰지 않는다: 왼쪽에 도면 칸이 생기자 어긋났다, 2026-11-30).
  // 앞 칸들의 너비를 더해 잰다. 화면 위치의 차로 재면 표를 옆으로 민 채 다시 그릴 때 민 만큼 더해진 자리에 붙었다(2026-12-04 기능 점검,
  // 스크롤 264px). 표는 칸 사이 간격이 없다(border-spacing 0)
  const L = [0];
  for (const c of [...first.cells].slice(0, 5)) L.push(L[L.length - 1] + c.getBoundingClientRect().width);
  const pin = (c, i, z) => {
    c.style.position = "sticky"; c.style.left = L[i] + "px"; c.style.zIndex = z;
    if (i === 5 || (i === 4 && c.colSpan === 2)) c.classList.add("fzEnd");
  };
  for (const r of table.tBodies[0].rows) for (let i = 0; i < 6; i++) pin(r.cells[i], i, 1);
  const [h1, h2] = table.tHead.rows;
  pin(h1.cells[0], 0, 3); pin(h1.cells[1], 1, 3); pin(h1.cells[2], 2, 3); pin(h1.cells[3], 4, 3);
  for (let i = 0; i < 4; i++) pin(h2.cells[i], i + 2, 3);
  const f = table.tFoot.rows[0];
  pin(f.cells[0], 0, 3);
  for (let i = 1; i <= 4; i++) pin(f.cells[i], i + 1, 3);
}
// 수량 칸의 Enter·위아래 화살표: 같은 열의 아래·위 설비 칸으로 간다(화살표가 값을 1씩 바꾸고 바로 저장하던 것을 막는다). Shift+Enter 는 위로
// 좌우 화살표는 같은 설비 줄의 옆 칸으로 간다(2026-11-27 시연 회의: 칸마다 눌러 고르지 않고 키보드로 바로 친다)
function qtyKey(ev, inp) {
  // Esc: 이 칸에 친 값만 되돌린다(2026-12-04 기능 점검: Esc 가 친 값을 저장하고 창까지 닫았다). 되돌릴 것이 없으면 창의 Esc 로 넘긴다
  if (ev.key === "Escape" && inp.value !== (inp.dataset.orig || "")) {
    ev.preventDefault(); ev.stopPropagation();
    inp.value = inp.dataset.orig || ""; delete inp.dataset.typed; inp.classList.remove("bad"); inp.select();
    return;
  }
  const side = ev.key === "ArrowRight" ? 1 : ev.key === "ArrowLeft" ? -1 : 0;
  if (side) {
    ev.preventDefault();
    const row = [...inp.closest("tr").querySelectorAll("input.q:not(:disabled)")];
    const next = row[row.indexOf(inp) + side];
    if (next) { next.focus(); next.select(); }
    return;
  }
  const dir = ev.key === "ArrowDown" || (ev.key === "Enter" && !ev.shiftKey) ? 1 : ev.key === "ArrowUp" || (ev.key === "Enter" && ev.shiftKey) ? -1 : 0;
  if (!dir) return;
  ev.preventDefault();
  const cells = [...inp.closest("table").querySelectorAll(`input.q[data-col="${CSS.escape(inp.dataset.col)}"][data-kind="${inp.dataset.kind}"]:not(:disabled)`)];
  const next = cells[cells.indexOf(inp) + dir];
  if (!next) return;
  const tr = next.closest("tr");                     // 자세히 창에서 다른 쪽의 설비로 넘어가면 그 쪽을 보인다
  if (tr.hidden && $("eqFull").contains(tr)) eqFullShow(Math.floor(eqFullRows().indexOf(tr) / EQ_PAGE));
  next.focus(); next.select();
}
// 숫자 칸에 초점이 있을 때 휠을 굴리면 브라우저가 값을 바꾼다(설비 표에서는 그 값이 저장되기까지 했다, 2026-11-25).
// 값은 그대로 두고 그 칸이 든 목록을 대신 내린다
document.addEventListener("wheel", (ev) => {
  const t = ev.target;
  if (!(t instanceof HTMLInputElement) || t.type !== "number" || document.activeElement !== t) return;
  ev.preventDefault();
  let box = t.parentElement;
  while (box && !(box.scrollHeight > box.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
  if (box) box.scrollBy(ev.deltaX, ev.deltaY);
}, { passive: false });
// 설비 표의 수량 칸을 고치면 그 설비의 위치별 수량을 저장한다(설비 정보 창의 저장과 같은 주소)
// 수량을 먼저 정하고 위치는 나중에 나눈다(2026-11-26 사용자 요청): 합계 칸이 설비의 신규·기존 수량이다. 합계를 바꾸면 위치에 나누지 않은
// 수량('미정', 키 "-")이 늘거나 준다. 위치 칸에 넣으면 '미정'에서 가져오고(모자라면 합계가 는다), 위치 칸을 줄이면 '미정'으로 돌아간다(합계 그대로).
// '미정' 칸을 직접 고치면 그만큼 합계가 바뀐다.
// 합계 칸은 정한 수량(계획)이다(2026-11-27 사용자 결정). 위치 칸의 합이 합계보다 많아지면 막지 않고, 합계는 그대로 두며 넘친 만큼을
// 표시한다(설비의 수량은 위치 칸의 합이 되고, 정한 합계는 qty_plan 에 남는다. 서버는 위치 합이 정한 합계 이하가 되면 qty_plan 을 지운다).
function planOver(e, kind) {                        // 위치 칸의 합이 합계 칸에 정한 수량보다 많은 만큼
  const plan = (e.qty_plan || {})[kind], total = kind === "new" ? e.qty_new : e.qty_existing;
  return plan != null && total > plan ? total - plan : 0;
}
function tableQty(e, inp) {
  const q = { new: { ...e.by_process.new }, existing: { ...e.by_process.existing } }, plans = { ...(e.qty_plan || {}) };
  const kind = inp.dataset.kind, col = inp.dataset.col, v = Math.max(0, Math.round(+inp.value || 0)), m = q[kind];
  let plan = (kind === "new" ? e.qty_new : e.qty_existing) - planOver(e, kind);
  if (col === TOTAL_COL) plan = v;
  else if (col === NO_PROCESS) m[NO_PROCESS] = v;
  else m[col] = v;
  const placed = Object.entries(m).reduce((s, [k, n]) => s + (k === NO_PROCESS ? 0 : n), 0);
  if (col === NO_PROCESS) delete plans[kind];
  else { m[NO_PROCESS] = Math.max(plan - placed, 0); plans[kind] = plan; }   // 나누지 않은 수량 = 정한 합계 - 위치 합(넘치면 0)
  for (const k of Object.keys(m)) if (!m[k]) delete m[k];
  return { q, plans };
}
async function raisePlan(e, kind) {                 // 넘친 것 해소: 합계를 위치 합으로 올린다(정한 수량을 지운다)
  const plans = { ...(e.qty_plan || {}) };
  delete plans[kind];
  if (!(await flushSave())) { setStatus(saveFailText(), true); return; }
  const data = await api("/api/equipment/" + encodeURIComponent(e.id), { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ qty_plan: plans }) }, true);
  if (!data.ok) notice(errorText(data));
  else setStatus("합계를 늘렸습니다");
  await load(false);
}
// 수량 칸 하나의 값: 0~MAX_QTY 의 정수(빈칸은 0). 아니면 null(2026-12-04 기능 점검: 칸마다 -5·2.5·글자를 다르게 고쳐 저장했다.
// 설비 정보 창·자세히 표·서버(master_edit._qty)가 같은 규칙을 쓴다)
const MAX_QTY = 999;
function qtyValue(s) {
  const t = String(s == null ? "" : s).trim();
  if (!t) return 0;
  if (!/^[0-9]+$/.test(t)) return null;
  const n = +t;
  return n <= MAX_QTY ? n : null;
}
const QTY_RULE = "수량은 0~" + MAX_QTY + " 사이의 정수로 넣으십시오.";
// 칸마다의 저장을 줄 세운다(2026-12-04 기능 점검: 40~150ms 간격으로 칸을 이어 고치면 저장 요청이 앞 칸의 저장이 반영되기 전의 설비 값으로
// 만들어져 마지막 칸만 남았다). 앞 저장과 다시 읽기가 끝난 뒤의 설비 값에 이 칸만 얹어 보낸다. 기다리는 값은 qtyPending 에 두어 그동안
// 표를 다시 그려도 친 값을 보인다
let qtyChain = Promise.resolve();
const qtyPending = {};
const qtyKeyOf = (id, col, kind) => id + "\u0001" + col + "\u0001" + kind;
function saveTableQty(id, inp) {
  if (!inp) return qtyChain;
  const v = qtyValue(inp.value);
  if (v == null) {                                    // 틀린 값: 저장하지 않고 칸을 원래 값으로
    notice(QTY_RULE);
    inp.value = inp.dataset.orig || ""; inp.classList.remove("bad");
    return qtyChain;
  }
  const cell = { dataset: { col: inp.dataset.col, kind: inp.dataset.kind }, value: String(v) }, key = qtyKeyOf(id, cell.dataset.col, cell.dataset.kind);
  qtyPending[key] = cell.value;
  qtyChain = qtyChain.then(() => saveTableQtyNow(id, cell)).catch(() => {}).then(() => { if (qtyPending[key] === cell.value) delete qtyPending[key]; });
  return qtyChain;
}
async function saveTableQtyNow(id, inp) {
  const e = S.equipment.find((x) => x.id === id);
  if (!e || !inp) return;
  const { q, plans } = tableQty(e, inp);
  // 바뀐 것이 없으면 저장하지 않는다(같은 값을 다시 넣어도 저장과 다시 읽기가 돌아 그동안 다른 작업과 겹쳤다, 2026-11-27).
  // 정한 합계는 서버처럼 위치 합보다 적을 때만 남는 것으로 견준다
  const sumOf = (m) => Object.values(m).reduce((s, n) => s + n, 0), keep = (p, m) => p != null && p < sumOf(m) ? p : null;
  const same = ["new", "existing"].every((k) => JSON.stringify(Object.entries(q[k]).sort()) === JSON.stringify(Object.entries(e.by_process[k]).sort())
    && keep(plans[k], q[k]) === keep((e.qty_plan || {})[k], e.by_process[k]));
  if (same) { drawList(); return; }
  if (!(await flushSave())) { setStatus(saveFailText(), true); return; }
  const data = await api("/api/equipment/" + encodeURIComponent(id), { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ qty_new: q.new, qty_existing: q.existing, qty_plan: plans }) }, true);
  if (!data.ok) notice(errorText(data));
  else if (data.removed_items) notice("수량이 0이 되어 도면에서 " + data.removed_items + "개를 삭제했습니다.");
  else setStatus("수량을 저장했습니다");
  await load(false);
}
function drawStage() {
  while (layer.firstChild) layer.removeChild(layer.firstChild);
  if (board === "layout" && viewZones && S && S.drawing && ovlFor !== S.drawing_id) loadOverlay();   // 도면을 바꾸면 겹쳐 볼 집계 원도 다시 받는다
  const W = S.drawing ? S.drawing.w : 800, H = S.drawing ? S.drawing.h : 300;
  const cv = canvasBox();
  updateWorkspace();
  for (const [k, v] of Object.entries({ x: cv.x, y: cv.y, width: cv.w, height: cv.h })) outRect.setAttribute(k, v);
  itemNodes = []; elNodes = [];
  if (!S.drawing) {
    bg.removeAttribute("href");
    el("text", { x: 20, y: 40 }, layer).textContent = "도면이 없습니다. 도면을 업로드하십시오.";
    return;
  }
  bg.setAttribute("width", W); bg.setAttribute("height", H);
  if (imgUrl.drawing && bg.getAttribute("href") !== imgUrl.drawing) bg.setAttribute("href", imgUrl.drawing);
  drawFrames(cv);
  const card = cardSize(), u = card / BASE;
  // 꾸밈 요소(제목, 신규·기존 범례, 설치 장비 목록): 서버가 그린 그림을 그대로 보여 준다. 그래서 만든 그림과 모양이 같다.
  S.layout.elements.forEach((e, i) => {
    const box = S.element_boxes[i] || { w: e.size * 8, h: e.size * 2, sig: "" };     // 저장 전: 크기를 아직 모른다
    const key = "el/" + box.sig;
    const im = el("image", { "data-el": i, "data-img": key, x: e.x, y: e.y, width: box.w, height: box.h, preserveAspectRatio: "none" }, layer);
    im.style.cursor = "move";
    if (imgUrl[key]) im.setAttribute("href", imgUrl[key]);
    else if (box.sig) wantImage(key, "/img/element/" + box.sig);
    elNodes[i] = im;
  });
  const byId = {};
  for (const e of S.equipment) byId[e.id] = e;
  // 카드 방식은 선 -> 설치 지점 -> 카드 순서로 겹친다(카드가 선을 덮는다). 손잡이는 맨 위에 둔다.
  const card_ = isCard();
  const gLines = el("g", {}, layer), gAnchors = el("g", {}, layer), gItems = el("g", {}, layer);
  S.layout.items.forEach((it, i) => {
    const e = byId[it.eq];
    if (!e) return;
    const col = colorOf(it.kind);
    const asCard = card_ && it.cx != null;          // 사진 표시: 카드·선·설치 지점, 사진 숨김: 번호 표시
    const photo = isPhoto();                        // 번호+사진: 설치 자리에 카드만(선·설치 지점 없음)
    const n = { col, u, dot: !asCard && !photo, photo };
    if (asCard) {
      n.line = el("g", { stroke: col, "stroke-width": 2 * u, "stroke-dasharray": leaderDash(u), "stroke-linecap": leaderOf() === "solid" ? "square" : "butt", "pointer-events": "none" }, gLines);
      // 지시선을 눌러도 카드를 누른 것으로 친다. 점선 틈과 얇은 선 때문에 누르기 어려우므로 보이지 않는 굵은 선을 겹쳐 둔다.
      n.hit = el("g", { stroke: "transparent", "stroke-width": 10 * u, "pointer-events": "stroke", "data-leader": i }, gLines);
      n.hit.style.cursor = "move";
      n.anchor = el("rect", { width: 12 * u, height: 12 * u, fill: col, stroke: "#fff", "stroke-width": u, "data-anchor": i }, gAnchors);
      n.anchor.style.cursor = "move";
    }
    // 묶음 안의 요소는 가운데를 원점으로 그리고, 위치는 묶음의 이동(transform)으로 정한다.
    n.g = el("g", { "data-item": i }, gItems);
    n.g.style.cursor = "move";
    const number = e.number == null ? "?" : e.number;
    if (n.dot) {                                   // 번호: 번호가 든 색 원만 그린다(설비 그림은 설비 목록과 범례에서 본다)
      n.card = el("circle", { r: DOT_R * u, fill: col }, n.g);
      el("text", { y: DOT_R * u * 0.36, "font-size": DOT_R * u, "font-weight": "bold", "text-anchor": "middle", fill: inkOn(col), "pointer-events": "none" }, n.g).textContent = number;
    } else {                                       // 카드: 설비 그림과 왼쪽 위의 번호
      const h = card / 2;
      n.card = el("rect", { x: -h, y: -h, width: card, height: card, fill: "#fff" }, n.g);
      if (e.has_image) {
        const im = el("image", { "data-img": "eq/" + e.id, x: -h + 9 * u, y: -h + 9 * u, width: card - 12 * u, height: card - 12 * u }, n.g);
        if (imgUrl["eq/" + e.id]) im.setAttribute("href", imgUrl["eq/" + e.id]);
      }
      el("circle", { cx: -h + 7 * u, cy: -h + 7 * u, r: 9 * u, fill: col, stroke: "#fff", "stroke-width": u }, n.g);
      el("text", { x: -h + 7 * u, y: -h + 11 * u, "font-size": 11 * u, "font-weight": "bold", "text-anchor": "middle", fill: inkOn(col) }, n.g).textContent = number;
    }
    itemNodes[i] = n;
    placeItem(i, true);
  });
  handleLayer = el("g", {}, layer);
}
