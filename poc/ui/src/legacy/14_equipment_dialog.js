// 설비 정보 창: 설비 추가·수정·삭제, 공정별 수량, 설비 그림 올리기·내려받기.
// 견적서에서 온 설비는 수량·그림·명칭(문서에 쓰는 표기)만 바꿀 수 있다(나머지 값의 원천은 견적서).
let eqEdit = null;         // 창에서 보고 있는 설비 식별자. null 이면 새 설비
const EQ_FIELDS = ["eqName", "eqGroup", "eqModel", "eqPrice", "eqMaker", "eqSpec"];
let eqPending = null;       // 새 설비 창에서 저장 전에 고른 그림: {file} 또는 {lib: 라이브러리 경로}
function showPendingPicture(src, note) {
  const pic = $("eqPic"), img = document.createElement("img");
  pic.innerHTML = "";
  img.alt = "선택한 이미지"; img.src = src;
  pic.append(img);
  $("eqPicNote").textContent = note;
}
const NO_PROCESS = "-";      // 공정에 속하지 않는 수량의 키(master_edit.NO_PROCESS, N/W 항목과 같은 키)
const TOTAL_COL = "*total";  // 설비 표의 합계 칸(설비의 신규·기존 수량)을 가리키는 화면 전용 열 이름(저장하는 키가 아니다)
function openEquipment(id) {
  eqEdit = id;
  const e = id ? S.equipment.find((x) => x.id === id) : null;
  const editable = !e || e.manual;
  $("eqTitle").textContent = e ? "설비 정보" : "설비 추가";
  const group = $("eqGroup");
  group.innerHTML = "";
  for (const [g, sub] of S.groups) group.add(new Option(sub ? g + " > " + sub : g, g + "|" + sub));
  $("eqName").value = e ? e.name : "";
  group.value = e ? e.group + "|" + e.subgroup : S.groups[0].join("|");
  $("eqModel").value = e ? e.model : "";
  $("eqPrice").value = e ? e.unit_price : 0;
  $("eqMaker").value = e ? e.maker : "";
  $("eqSpec").value = e ? e.spec : "";
  for (const f of EQ_FIELDS) $(f).disabled = !editable && !(f === "eqName" && !e.nw);
  $("eqSrc").textContent = !e ? "견적서에 없는 설비를 직접 추가합니다. H/W 구입비 항목으로 들어갑니다."
    : e.nw ? "N/W 구축비 항목입니다. 값은 화면에서 수정할 수 없고(관리자가 기준정보 파일에서 수정), 여기서는 이미지만 업로드합니다."
    : e.manual ? "화면에서 추가한 설비입니다."
    : "견적서에서 가져온 설비입니다. 명칭은 문서에 쓰는 표기로 수정할 수 있습니다. 모델명·단가·규격은 견적서를 수정한 뒤 '견적서' 창에서 다시 만듭니다."
      + (e.quote_name ? " 견적서의 명칭: " + e.quote_name : "");
  const body = $("eqQty").tBodies[0];
  body.innerHTML = "";
  // 줄은 설비 표의 열(설치 위치, 정하지 않은 고객사는 공정, 2026-11-25). 끝 줄 "미정": 위치를 정하지 않은 수량(키 "-",
  // 2026-11-24 사용자 요청). 2.2 표에서는 위치 칸 없이 합계에만 든다
  const byLoc = S.locations != null;
  $("eqQtyHead").textContent = byLoc ? "설치 위치" : "공정";
  for (const p of (S.columns || S.processes).concat(NO_PROCESS)) {
    const tr = body.insertRow();
    tr.dataset.loc = p;
    for (const ev of ["mouseenter", "focusin"]) tr.addEventListener(ev, () => eqMapHot(p));
    for (const ev of ["mouseleave", "focusout"]) tr.addEventListener(ev, () => eqMapHot(null));
    tr.insertCell().textContent = p === NO_PROCESS ? (byLoc ? "미정" : "공정 없음(사무실 등)") : p;
    for (const kind of ["new", "existing"]) {
      const inp = document.createElement("input");
      inp.type = "number"; inp.min = 0; inp.max = MAX_QTY; inp.step = 1;
      inp.dataset.proc = p; inp.dataset.kind = kind;
      inp.value = e ? (e.by_process[kind][p] || 0) : 0;
      inp.disabled = !!(e && e.nw);
      inp.addEventListener("input", sumEquipmentQty);
      tr.insertCell().append(inp);
    }
  }
  sumEquipmentQty();
  eqMapLoad(eqMap.did && (S.drawings || []).some((d) => d.id === eqMap.did) ? eqMap.did : S.drawing_id);
  const pic = $("eqPic");
  pic.innerHTML = "";
  if (e && e.has_image) {
    const img = document.createElement("img");
    img.alt = e.name;
    img.src = viewUrl("/img/eq/" + encodeURIComponent(e.id) + "?t=" + Date.now());
    pic.append(img);
  } else pic.textContent = "이미지 없음";
  // 새 설비도 저장 전에 그림을 고른다(2026-11-24 사용자 요청). 고른 것은 eqPending 에 두고 "저장"할 때 추가한 뒤 바로 올린다
  eqPending = null;
  eqAuto = {}; eqPresetKey = ""; presetFrom(null);   // 자주 쓰는 설비로 채운 칸의 기록(applyPreset)
  $("eqUp").hidden = false;
  $("eqLibBtn").hidden = false;
  $("eqLib").hidden = true;
  $("eqDown").hidden = !(e && e.has_image);
  if (e) $("eqDown").href = viewUrl("/img/eq/" + encodeURIComponent(e.id) + "?download=1");
  $("eqPicNote").textContent = e ? "" : "이미지를 선택하면 저장할 때 함께 업로드합니다.";
  $("eqDelete").hidden = !e || e.nw;
  $("eqSave").hidden = !!(e && e.nw);
  $("eqMsg").textContent = "";
  // 추가할 때만 명칭 칸에 자주 쓰는 설비 ▼ 목록을 붙인다(2026-11-27 시연 회의). 목록은 창을 열 때마다 새로 받는다(라이브러리가 NAS 라 늦을 수 있다)
  if (e) $("eqName").removeAttribute("list");
  else { $("eqName").setAttribute("list", "eqPresets"); loadPresets(); }
  if (!$("eqDlg").open) $("eqDlg").showModal();
}
// 설비 정보 창의 도면(2026-12-02 사용자 요청: 설치 위치가 표로만 있어 도면의 어디인지 모호했다). Claude 로 읽어 둔 장소를 설치 위치에
// 맞춰 방 경계를 그린다(/api/rooms/regions, room_find.room_shape). 이 설비의 수량이 있는 위치는 진하게, 줄이나 경계에 커서를 두면 서로
// 강조하고, 경계를 누르면 그 줄의 신규 수량 칸으로 간다. 휠로 확대·축소하고 끌어 옮긴다(그림 화면 공통 규칙). 도면이 여럿이면 위에서 고른다.
// 경계는 방 모양 그대로 그린다(방은 대각선 벽·다각형일 수 있다). 도면 위에는 위치 이름 등 글씨를 띄우지 않는다(같은 날 사용자 지시)
let eqMap = { did: null, size: null, regions: {}, k: 1, tx: 0, ty: 0, seq: 0, ptSeq: 0, ptTimer: 0 };
async function eqMapLoad(did) {
  const box = $("eqMapBox"), dlg = $("eqDlg");
  const seq = ++eqMap.seq;
  if (S.locations == null) { box.hidden = true; dlg.classList.remove("withMap"); return; }   // 설치 위치를 정하지 않은 고객사(공정 열)
  const r = await api("/api/rooms/regions" + (did ? "?drawing=" + encodeURIComponent(did) : ""), {}, true);
  if (seq !== eqMap.seq) return;
  if (!r || r.ok === false || !r.drawing_id || !r.size) { box.hidden = true; dlg.classList.remove("withMap"); return; }
  eqMap = { ...eqMap, did: r.drawing_id, size: r.size, regions: r.regions || {} };
  box.hidden = false; dlg.classList.add("withMap");
  const pick = $("eqMapPick");
  pick.innerHTML = "";
  for (const d of r.drawings) pick.add(new Option(d.name, d.id));
  pick.value = r.drawing_id;
  pick.hidden = r.drawings.length < 2;
  $("eqMapName").textContent = r.drawings.length < 2 ? r.name : "";
  const img = $("eqMapImg"), [W, H] = r.size;
  img.width = W; img.height = H;
  img.src = viewUrl("/img/drawing/" + encodeURIComponent(r.drawing_id) + "?t=" + Date.now());
  const sv = $("eqMapSvg");
  sv.setAttribute("width", W); sv.setAttribute("height", H); sv.setAttribute("viewBox", "0 0 " + W + " " + H);
  sv.innerHTML = "";
  $("eqMapKey").hidden = true;                       // 이 설비의 자리는 eqMapMark 뒤에 다시 그린다(eqMapPoints)
  const outlines = r.outlines || {};
  for (const [loc, b] of Object.entries(eqMap.regions)) {
    const sh = outlines[loc];
    if (sh && sh.length >= 3) el("polygon", { points: sh.map((p) => p.join(",")).join(" "), class: "rg", "data-loc": loc }, sv);
    else el("rect", { x: b[0], y: b[1], width: b[2] - b[0], height: b[3] - b[1], class: "rg", "data-loc": loc }, sv);
  }
  const names = S.columns || [];
  const miss = names.filter((n) => !eqMap.regions[n]);
  $("eqMapNote").textContent = !r.read ? "도면을 읽지 않아 경계가 없습니다. '설치 위치' 창의 '도면 읽기'로 읽으면 보입니다."
    : miss.length ? "도면에서 찾지 못한 위치: " + miss.join(", ") : "";
  eqMapFit();
  eqMapMark();
}
function eqMapFit() {                                // 도면 전체가 칸에 들어가게
  const m = $("eqMap"), [W, H] = eqMap.size || [1, 1];
  const k = Math.min(m.clientWidth / W, m.clientHeight / H) || 1;
  eqMap.k = k; eqMap.tx = (m.clientWidth - W * k) / 2; eqMap.ty = (m.clientHeight - H * k) / 2;
  eqMapApply();
}
function eqMapApply() { $("eqMapIn").style.transform = "translate(" + eqMap.tx + "px," + eqMap.ty + "px) scale(" + eqMap.k + ")"; }
function eqMapMark() {                               // 이 설비의 수량이 있는 위치(신규·기존)를 진하게
  if ($("eqMapBox").hidden) return;
  const has = new Set();
  for (const inp of $("eqQty").querySelectorAll("input")) if (+inp.value > 0) has.add(inp.dataset.proc);
  for (const rc of $("eqMapSvg").querySelectorAll(".rg")) rc.classList.toggle("has", has.has(rc.dataset.loc));
  clearTimeout(eqMap.ptTimer);
  eqMap.ptTimer = setTimeout(eqMapPoints, 200);     // 수량을 연달아 고치면 마지막 값으로 한 번만 묻는다
}
// 이 설비의 자리(2026-12-03 사용자 요청: 설치 위치별로 수량을 나누면 이 창의 도면에서도 자동 배치해 어디 있는지 보인다).
// 이 도면에 놓인 표시는 채운 점, 위치 수량 중 그 방에 아직 놓이지 않은 수는 자동 배치와 같은 방식으로 정한 자리를 점선 점으로 그린다
// (/api/rooms/preview, room_find.preview_points). 저장 전 수량으로 그리며 배치는 고치지 않는다. 저장하면 지금 도면에는 같은 계산으로 실제로
// 놓고, 줄인 위치에 넘치게 놓인 표시는 지운다(placeSaved, 2026-12-03 사용자 요청).
// 색은 신규·기존 색, 글씨는 띄우지 않는다
async function eqMapPoints() {
  if ($("eqMapBox").hidden || !eqMap.did) return;
  const seq = ++eqMap.ptSeq, qty = { new: {}, existing: {} };
  for (const inp of $("eqQty").querySelectorAll("input")) {
    const n = Math.floor(+inp.value);
    if (n > 0 && inp.dataset.proc !== NO_PROCESS) qty[inp.dataset.kind][inp.dataset.proc] = n;
  }
  const r = await api("/api/rooms/preview", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ drawing: eqMap.did, eq: eqEdit, qty, items: eqMap.did === S.drawing_id ? S.layout.items : undefined }) }, true);   // 지금 도면은 화면의 배치로(저장 전일 수 있다)
  if (seq !== eqMap.ptSeq || !r || r.ok === false) return;
  const sv = $("eqMapSvg");
  for (const c of sv.querySelectorAll(".pt")) c.remove();
  for (const p of r.points || [])
    el("circle", { cx: p.x, cy: p.y, r: r.r || 6, fill: colorOf(p.kind), class: "pt" + (p.placed ? "" : " plan") + (p.location && p.location === eqMap.hot ? " hot" : ""), "data-loc": p.location || "" }, sv);
  // 줄인 위치에 넘치게 놓인 표시는 그리지 않고 저장하면 지운다(2026-12-03 사용자 요청, placeSaved). 지우는 것은 지금 도면뿐이다
  const gone = eqMap.did === S.drawing_id ? r.removed || 0 : 0;
  $("eqMapGone").textContent = gone ? "저장하면 " + gone + "개 삭제" : "";
  $("eqMapKey").hidden = !(r.points || []).length && !gone;
}
function eqMapHot(loc) {
  eqMap.hot = loc;                                   // 점을 다시 그려도 강조를 잇는다(eqMapPoints)
  for (const rc of $("eqMapSvg").querySelectorAll(".rg")) rc.classList.toggle("hot", rc.dataset.loc === loc);
  for (const c of $("eqMapSvg").querySelectorAll(".pt")) c.classList.toggle("hot", !!loc && c.dataset.loc === loc);
  for (const tr of $("eqQty").tBodies[0].rows) tr.classList.toggle("hot", tr.dataset.loc === loc);
}
$("eqMapPick").addEventListener("change", () => eqMapLoad($("eqMapPick").value));
$("eqMap").addEventListener("wheel", (ev) => {
  ev.preventDefault();
  const r = $("eqMap").getBoundingClientRect(), px = ev.clientX - r.left, py = ev.clientY - r.top;
  const k = Math.min(8, Math.max(0.1, eqMap.k * Math.exp(-(ev.deltaMode === 1 ? ev.deltaY * 33 : ev.deltaY) * 0.0015)));
  eqMap.tx = px - (px - eqMap.tx) * k / eqMap.k; eqMap.ty = py - (py - eqMap.ty) * k / eqMap.k; eqMap.k = k;
  eqMapApply();
}, { passive: false });
$("eqMap").addEventListener("pointerdown", (ev) => {
  if (ev.button !== 0 && ev.button !== 1) return;
  ev.preventDefault();
  const m = $("eqMap"), x0 = ev.clientX, y0 = ev.clientY, tx = eqMap.tx, ty = eqMap.ty, loc = ev.target.dataset && ev.target.dataset.loc;
  let moved = false;
  m.setPointerCapture(ev.pointerId);
  const move = (e) => {
    if (!moved && Math.hypot(e.clientX - x0, e.clientY - y0) < 4) return;
    moved = true; m.classList.add("pan");
    eqMap.tx = tx + e.clientX - x0; eqMap.ty = ty + e.clientY - y0; eqMapApply();
  };
  const up = () => {
    m.removeEventListener("pointermove", move); m.removeEventListener("pointerup", up); m.classList.remove("pan");
    if (!moved && loc) {                             // 경계를 누르면 그 줄의 신규 수량 칸
      const inp = $("eqQty").querySelector('input[data-kind="new"][data-proc="' + CSS.escape(loc) + '"]');
      if (inp) { inp.focus(); inp.select(); }
    }
  };
  m.addEventListener("pointermove", move); m.addEventListener("pointerup", up);
});
$("eqMap").addEventListener("pointerover", (ev) => { const l = ev.target.dataset && ev.target.dataset.loc; if (l) eqMapHot(l); });
$("eqMap").addEventListener("pointerout", (ev) => { if (ev.target.dataset && ev.target.dataset.loc) eqMapHot(null); });
new ResizeObserver(() => { if (!$("eqMapBox").hidden && eqMap.size) eqMapFit(); }).observe($("eqMap"));
// 자주 쓰는 설비(library.equipment_presets): 명칭 ▼ 에서 고르면 다른 고객사에서 쓴 값(구분·모델명·단가·제조사·규격)과 라이브러리 사진을
// 한 번에 채운다. 사진은 이름이 같은 것 중 고객사마다 무작위로 하나(같은 고객사에서는 늘 같은 것). 저장을 눌러야 추가된다.
// 2026-12-02 사용자 점검(모델명이 두 번 들어간 것처럼 보였다): 빈 칸과 자동으로 채운 그대로인 칸만 채우고, 이미 입력한 값과 다르면 두고 알린다.
// 명칭 글자를 칠 때마다 다시 채우지 않는다(같은 설비면 한 번). 값이 다른 고객사가 여럿이면 '값 출처'에서 고른다(sources, 최근 고객사 먼저)
let eqPresets = [];
let eqAuto = {}, eqPresetKey = "";                 // 자동으로 채운 칸의 값 {칸 id: 값}, 지금 채운 설비(명칭 키)
const EQ_FILL = [["eqModel", "model", "모델명"], ["eqPrice", "unit_price", "단가"], ["eqMaker", "maker", "제조사"], ["eqSpec", "spec", "규격"]];
async function loadPresets() {
  const r = await api("/api/equipment/presets", undefined, true);
  if (!r.ok) return;
  eqPresets = r.items;
  const dl = $("eqPresets");
  dl.innerHTML = "";
  for (const it of eqPresets) {
    const o = document.createElement("option");
    o.value = it.name;
    o.label = [it.count ? it.count + "곳에서 씀" : "라이브러리", it.values && it.values.unit_price ? fmtMan(it.values.unit_price) + "만원" : ""].filter(Boolean).join(" · ");
    dl.append(o);
  }
}
function applyPreset() {
  if (eqEdit) return;
  const key = normFind($("eqName").value), it = eqPresets.find((x) => normFind(x.name) === key);
  if (!key || !it) { eqPresetKey = ""; presetFrom(null); return; }
  if (key === eqPresetKey) return;                  // 같은 설비로 이미 채웠다
  eqPresetKey = key;
  presetFrom(it);
  fillPreset(it, 0);
}
function presetFrom(it) {                           // 값 출처 고르기: 값이 서로 다른 고객사가 둘 이상일 때만 보인다
  const sel = $("eqPresetFrom"), src = (it && it.sources) || [];
  sel.innerHTML = "";
  src.forEach((s, i) => sel.add(new Option(s.company + (i ? "" : " (최근)"), i)));
  sel.hidden = $("eqPresetLbl").hidden = src.length < 2;
}
$("eqPresetFrom").addEventListener("change", () => {
  const it = eqPresets.find((x) => normFind(x.name) === eqPresetKey);
  if (it) fillPreset(it, +$("eqPresetFrom").value);
});
function fillPreset(it, i) {
  const src = (it.sources || [])[i], v = src ? src.values : it.values, said = [], kept = [];
  if (v) {
    const g = v.group + "|" + v.subgroup, gs = $("eqGroup");
    const groupFree = eqAuto.eqGroup === gs.value || gs.value === S.groups[0].join("|");   // 처음 값이거나 자동으로 채운 그대로
    if (groupFree && [...gs.options].some((o) => o.value === g)) { gs.value = g; eqAuto.eqGroup = g; }
    for (const [id, f, label] of EQ_FILL) {
      const box = $(id), cur = box.value.trim(), val = String(v[f] == null ? "" : v[f]);
      if (cur === "" || (id === "eqPrice" && +cur === 0) || eqAuto[id] === box.value) { box.value = val; eqAuto[id] = box.value; }
      else if (cur !== val.trim()) kept.push(label);
    }
    said.push((src && (it.sources || []).length > 1 ? src.company + "의 값" : it.count + "곳에서 쓴 값") + "으로 빈 칸을 채웠습니다");
    if (kept.length) said.push("이미 입력한 칸(" + kept.join("·") + ")은 그대로 두었습니다");
  }
  if (it.pick && (!eqPending || eqPending.auto)) {
    eqPending = { lib: it.pick, auto: true };
    showPendingPicture(viewUrl("/library/" + it.pick.split("/").map(encodeURIComponent).join("/")), "라이브러리 이미지를 선택했습니다. 저장할 때 함께 업로드합니다.");
    said.push("이미지를 선택했습니다");
  }
  $("eqMsg").textContent = said.length ? said.join(", ") + ". 수량을 넣고 저장하십시오." : "";
}
$("eqName").addEventListener("input", applyPreset);
function equipmentQty(kind) {
  const out = {};
  for (const inp of $("eqQty").querySelectorAll('input[data-kind="' + kind + '"]')) out[inp.dataset.proc] = Math.max(0, Math.round(+inp.value || 0));
  return out;
}
// 수량 합계와 견적서 수량 비교. 신규 수량의 합은 견적서 수량과 같아야 한다(2.2·4.3 이 견적서와 일치해야 하므로).
// 다르면 신규 합계 옆에 주황 '!'를 두고, 마우스를 대면 견적서·도면의 신규·기존 수량을 두 칸으로 보인다(2026-12-02 사용자 요청: 표 아래
// 문구 줄은 여백이 많다). 견적서에는 사는 것(신규)만 있으므로 견적서의 기존은 0대다
function eqSum(kind) { return Object.values(equipmentQty(kind)).reduce((a, b) => a + b, 0); }
function sumEquipmentQty() {
  eqMapMark();
  $("eqSumNew").textContent = eqSum("new");
  $("eqSumOld").textContent = eqSum("existing");
  const quote = eqEdit == null ? undefined : quoteQty[eqEdit];
  $("eqQuote").hidden = quote == null || eqSum("new") === quote;
}
richTip($("eqQuote"), () => {
  const quote = eqEdit == null ? undefined : quoteQty[eqEdit];
  if (quote == null) return null;
  const box = document.createElement("div"), cols = [["견적서", quote, 0], ["도면", eqSum("new"), eqSum("existing")]];
  box.className = "qcmp";
  const add = (tag, text, cls) => { const x = document.createElement(tag); x.textContent = text; if (cls) x.className = cls; box.append(x); };
  for (const [head] of cols) add("b", head);
  for (const [k, i] of [["신규", 1], ["기존", 2]]) for (const c of cols) add("span", "- " + k + " " + c[i] + "대");
  add("span", "견적서와 다릅니다.", "qd");
  return box;
});
$("eqDlg").addEventListener("close", hideRichTip);
async function equipmentCall(path, options) {      // 오류는 설비 정보 창 안에 보여 준다
  const data = await api(path, options, true);
  if (!data.ok) $("eqMsg").textContent = errorText(data);
  return data;
}
// 라이브러리 사진 고르기(library.py): 설비 이름과 같은 사진을 먼저, 나머지는 이름이 비슷한 순서로 보인다. 고르면 고객사 폴더로 복사한다.
// 원천은 NAS 아이콘 폴더(0. 공용 자료\아이콘, 파일 이름이 명칭)이고, 없으면 범례 생성기 사진 폴더와 아이콘 모음이다(2026-11-30).
// 찾기 칸에 글자를 넣으면 그 글자와 비슷한 이름만 보인다. 아이콘 추가는 명칭과 그림을 아이콘 폴더에 새 파일로 더한다.
// 같은 작업 폴더의 다른 고객사 설비 그림도 함께 보인다(2026-12-02 사용자 점검, library._company_items). 이름 아래에 고객사명을 적는다.
let libName = "", libFindTimer = null, libSeq = 0;
// 고르는 곳: 설비 정보 창(아래 LIB_EQ)과 설비 이미지 창(21_collection_dialog.js 의 LIB_PIC, 2026-12-03 사용자 요청)이 같은 목록을 쓴다
const LIB_EQ = { list: "eqLibList", note: "eqLibNote", add: "eqLibAdd", call: (u) => equipmentCall(u), pick: (p) => pickLibrary(p) };
async function showLibrary(find, ui = LIB_EQ) {
  const seq = ++libSeq;
  const r = await ui.call("/api/library?name=" + encodeURIComponent(libName) + (find ? "&q=" + encodeURIComponent(find) : ""));
  if (seq !== libSeq || !r.ok) return !!r.ok;           // 찾기 글자를 연달아 바꾸면 늦게 온 결과는 버린다
  const list = $(ui.list);
  list.innerHTML = "";
  for (const it of r.items) {
    const b = document.createElement("button");
    b.className = it.match === "exact" ? "hit" : "";
    b.title = it.company ? it.company + "의 설비 이미지" : it.path;
    const img = document.createElement("img");
    img.alt = it.label; img.loading = "lazy";
    img.src = viewUrl("/library/" + it.path.split("/").map(encodeURIComponent).join("/"));   // 고객사 폴더 기준(다른 고객사 그림)
    b.append(img, it.label);
    if (it.company) { const co = document.createElement("small"); co.className = "co"; co.textContent = it.company; b.append(co); }
    b.addEventListener("click", () => ui.pick(it.path));
    list.append(b);
  }
  const hits = r.items.filter((it) => it.match === "exact").length;
  $(ui.note).textContent = find
    ? (r.items.length ? "'" + find + "'와(과) 비슷한 이름의 이미지 " + r.items.length + "개입니다(비슷한 순서)." : "비슷한 이름의 이미지가 없습니다.")
    : (hits ? "이름이 같은 이미지 " + hits + "개를 앞에 두었습니다. " : "이름이 같은 이미지가 없습니다. ") + "나머지는 이름이 비슷한 순서입니다. 누르면 이 설비의 이미지로 정합니다.";
  if (ui.add) $(ui.add).hidden = !r.icon_dir;            // 아이콘 폴더(NAS)에 닿을 때만 더할 수 있다
  return true;
}
$("eqLibBtn").addEventListener("click", async () => {
  const box = $("eqLib");
  if (!box.hidden) { box.hidden = true; return; }
  libName = $("eqName").value.trim() || (S.equipment.find((x) => x.id === eqEdit) || {}).name || "";
  $("eqLibFind").value = "";
  $("eqLibName").value = libName;
  $("eqLibMsg").textContent = "";
  if (await showLibrary("")) box.hidden = false;
});
$("eqLibFind").addEventListener("input", () => {
  clearTimeout(libFindTimer);
  libFindTimer = setTimeout(() => showLibrary($("eqLibFind").value.trim()), 250);
});
$("eqLibFile").addEventListener("change", async () => {
  const f = $("eqLibFile").files[0];
  $("eqLibFile").value = "";
  if (!f) return;
  const name = $("eqLibName").value.trim();
  if (!name) { $("eqLibMsg").textContent = "명칭을 입력하십시오."; return; }
  $("eqLibMsg").textContent = "추가하는 중입니다.";
  const r = await api("/api/library/add", { method: "POST", headers: { "X-Name": encodeURIComponent(name), "X-Filename": encodeURIComponent(f.name) },
    body: f }, true);
  if (!r.ok) { $("eqLibMsg").textContent = errorText(r); return; }
  $("eqLibMsg").textContent = "'" + r.path.slice(r.path.indexOf("/") + 1) + "'(으)로 추가했습니다.";
  await showLibrary($("eqLibFind").value.trim());
});
async function pickLibrary(path) {
  if (!eqEdit) {                                   // 새 설비: 저장할 때 이 사진을 정한다
    eqPending = { lib: path };
    showPendingPicture(viewUrl("/library/" + path.split("/").map(encodeURIComponent).join("/")), "선택한 이미지는 저장할 때 함께 업로드합니다.");
    $("eqLib").hidden = true;
    return;
  }
  const data = await equipmentCall("/api/equipment/" + encodeURIComponent(eqEdit) + "/library",
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }) });
  if (!data.ok) return;
  await flushSave();
  delete imgUrl["eq/" + eqEdit];        // 새 그림을 다시 받는다
  await load(false);
  openEquipment(eqEdit);
  $("eqMsg").textContent = "라이브러리 이미지로 바꿨습니다.";
}
$("eqAdd").addEventListener("click", () => openEquipment(null));
