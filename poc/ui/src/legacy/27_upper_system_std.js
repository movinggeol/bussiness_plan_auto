// 상위 시스템 창: HW 구성도에서 상위 시스템 상자를 두 번 누르면 연다. 명칭은 데이터 수집 구성의 상위 시스템(upper)을, 사진은
// 기준정보 설비면 그 설비 그림을, 아니면 데이터 수집 구성의 그림(pictures)을 바꾼다. 상자 자리(hw_layout 의 upper:<순번>)는 그대로다.
let upEdit = null, upFile = null;
function upPicUrl(name) {
  const id = masterRef(name);
  return id ? "/img/eq/" + encodeURIComponent(id) : "/img/free/" + encodeURIComponent(name);
}
// 데이터 수집 구성 창에서 연 상위 시스템 창(upCol): 명칭은 그 창의 목록(저장 전)만 고치고 "저장" 때 반영한다. 사진은 바로 올린다
// (그 창의 "그림 올리기"와 같다). 명칭을 바꾸면 올려 둔 사진도 새 명칭으로 옮긴다.
let upCol = null;
function openUpperFromCol(i, list) {
  upCol = { i, list: list.slice() };
  upEdit = null; upFile = null;
  const name = list[i];
  $("upName").value = name;
  $("upPic").src = viewUrl(upPicUrl(name) + "?t=" + Date.now());
  $("upMsg").textContent = "";
  $("upDlg").showModal();
}
function openUpper(i) {
  const name = S.collection.upper[i];
  if (name == null) return;
  upCol = null;
  upEdit = i; upFile = null;
  $("upName").value = name;
  $("upPic").src = viewUrl(upPicUrl(name) + "?t=" + Date.now());
  $("upMsg").textContent = "";
  $("upDlg").showModal();
}
$("upPic").addEventListener("error", () => { $("upPic").removeAttribute("src"); $("upPic").alt = "이미지 없음"; });
$("upFile").addEventListener("change", () => {
  const f = $("upFile").files[0];
  if (!f) return;
  const big = tooBig(f);
  if (big) { $("upMsg").textContent = big; return; }
  upFile = f;
  $("upPic").src = URL.createObjectURL(f);
  $("upMsg").textContent = "저장하면 이미지가 바뀝니다.";
});
$("upClose").addEventListener("click", () => $("upDlg").close());
// 이미지 빼기(2026-11-30 사용자 요청: 고르기뿐 아니라 빼기도). 기준정보 설비면 그 설비의 이미지(다른 그림에서도 빠진다), 아니면 수집 구성의 이미지
$("upClear").addEventListener("click", async () => {
  const name = upStd ? stdDraft.chain[upStd.i].name : upCol ? upCol.list[upCol.i] : (S.collection.upper[upEdit] || "");
  if (!name) return;
  const id = masterRef(name);
  if (id && !await ask("기준정보 설비 '" + name + "'의 이미지를 삭제합니다. 설치 위치도·범례 등 다른 그림에서도 사라집니다. 삭제하시겠습니까?")) return;
  const r = id ? await postJson("/api/equipment/" + encodeURIComponent(id) + "/image_clear", {}) : await postJson("/api/collection/picture/delete", { name });
  if (!r.ok) { $("upMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
  upFile = null; $("upFile").value = "";
  $("upPic").removeAttribute("src"); $("upPic").alt = "이미지 없음";
  if (id) forgetImages(false);
  await load(false);
  if (upStd) { drawStd(); stdPreview(); }
  else if (upCol) { drawChips("colUpper"); previewSoon(); }
  else if (sbOn()) await loadHw();
  $("upMsg").textContent = r.removed ? "이미지를 삭제했습니다." : "삭제할 이미지가 없습니다.";
});
$("upDlg").addEventListener("close", () => { upStd = null; });
// ---- 2.8 표준연계 창(2026-11-30 사용자 요청: 자동이 아니라 사용자가 고친다. 설계 docs/collection.md 3장 "표준연계 창") ----
// stdDraft: {chain: [{name, style}], targets: [설비 id 또는 명칭]}. "저장"하면 collection.json 의 std 에 적는다(/api/std).
const STD_STYLES = [["pic", "이미지"], ["pill", "타원 글자"], ["pill_pic", "타원 글자+이미지"]];
let stdDraft = null, stdSaved = "", stdAutoVal = null, stdTimer = null, stdUrl = null, stdSeq = 0, stdZoom = 1, upStd = null;
// stdBase: 창을 열거나 저장하거나 자동 구성으로 되돌린 때의 값. 닫을 때 이것과 다르면 묻는다. 저장한 적 없는(자동 구성) 고객사는
// stdSaved 가 "" 라서 묻지 않고 닫혀 고친 내용이 사라졌다(2026-12-02 전사 점검)
let stdBase = "";
const stdDirty = () => !!stdDraft && JSON.stringify(stdDraft) !== stdSaved;
async function openStd() {
  if (!S) return;
  const r = await api("/api/std", undefined, true);
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); return; }
  stdDraft = clone(r.std); stdAutoVal = r.auto;
  stdSaved = r.saved ? JSON.stringify(r.std) : "";
  stdBase = JSON.stringify(r.std);
  $("stdState").textContent = r.saved ? "" : "자동 구성(저장하면 이 값으로 고정합니다)";
  $("stdMsg").textContent = "";
  stdZoom = 1;
  drawStd();
  $("stdDlg").showModal();
  stdPreview(0);
}
function stdThumb(src, fallback) {                    // 행 앞의 작은 사진. 없으면 글자
  const th = document.createElement("img");
  th.className = "uth"; th.alt = ""; th.src = src;
  // 사진이 없으면 칸 크기에 맞는 짧은 글자(기본·없음)를 보이고 마우스를 올리면 뜻을 보인다(2026-11-30: 긴 글자가 넘쳤다)
  th.addEventListener("error", () => th.replaceWith(Object.assign(document.createElement("span"), { className: "uth none",
    textContent: fallback === "기본 이미지" ? "기본" : "없음", title: fallback === "기본 이미지" ? "기본 이미지로 그립니다" : "이미지가 없습니다" })));
  return th;
}
function stdRowButton(text, tip, run) {
  const b = document.createElement("button");
  b.textContent = text; b.title = tip;
  b.addEventListener("click", (ev) => { ev.stopPropagation(); run(); });
  return b;
}
function drawStd() {
  const ch = $("stdChain"), tg = $("stdTargets");
  ch.innerHTML = ""; tg.innerHTML = "";
  stdDraft.chain.forEach((c, i) => {
    const li = document.createElement("li");
    li.draggable = true; li.dataset.i = i;
    const builtin = /^HUB$/i.test(c.name.replace(/\s+/g, "")) || /게이트웨이|gateway/i.test(c.name);
    li.append(stdThumb(viewUrl(upPicUrl(c.name) + "?t=" + Date.now()), builtin ? "기본 이미지" : "이미지 없음"));
    const nm = Object.assign(document.createElement("span"), { className: "nm", textContent: c.name, title: "명칭·이미지를 수정합니다" });
    nm.addEventListener("click", () => openUpperFromStd(i));
    const sel = document.createElement("select");
    sel.title = "그림에 나타내는 방식";
    for (const [v, t] of STD_STYLES) sel.append(new Option(t, v, false, v === c.style));
    sel.addEventListener("change", () => { c.style = sel.value; stdPreview(); });
    li.append(nm, sel, stdRowButton("×", "이 시스템을 제외합니다", () => { stdDraft.chain.splice(i, 1); drawStd(); stdPreview(); }));
    // 끌어 놓아 순서 바꾸기(상위 시스템 목록과 같다)
    li.addEventListener("dragstart", (ev) => { ev.dataTransfer.setData("text/plain", String(i)); ev.dataTransfer.effectAllowed = "move"; });
    li.addEventListener("dragover", (ev) => { ev.preventDefault(); li.classList.add("over"); });
    li.addEventListener("dragleave", () => li.classList.remove("over"));
    li.addEventListener("drop", (ev) => {
      ev.preventDefault(); li.classList.remove("over");
      const from = +ev.dataTransfer.getData("text/plain");
      if (Number.isNaN(from) || from === i) return;
      const [m] = stdDraft.chain.splice(from, 1);
      stdDraft.chain.splice(i, 0, m);
      drawStd(); stdPreview();
    });
    ch.append(li);
  });
  if (!stdDraft.chain.length) ch.append(Object.assign(document.createElement("li"), { className: "empty", textContent: "시스템이 없습니다. '추가…'로 추가합니다." }));
  stdDraft.targets.forEach((t, i) => {
    const li = document.createElement("li"), id = masterRef(t), e = id && S.equipment.find((x) => x.id === id);
    li.append(stdThumb(e ? (e.has_image ? viewUrl("/img/eq/" + encodeURIComponent(e.id)) : "") : viewUrl(upPicUrl(t)), "이미지 없음"),
      Object.assign(document.createElement("span"), { className: "nm", textContent: e ? e.name : t }),
      stdRowButton("×", "이 설비를 제외합니다", () => { stdDraft.targets.splice(i, 1); drawStd(); stdPreview(); }));
    tg.append(li);
  });
  if (!stdDraft.targets.length) tg.append(Object.assign(document.createElement("li"), { className: "empty", textContent: "설비가 없습니다. '추가…'로 추가합니다." }));
  $("stdSave").disabled = !stdDirty() && !!stdSaved;
}
$("stdAddSys").addEventListener("click", async (ev) => {
  const have = new Set(stdDraft.chain.map((c) => c.name.replace(/\s+/g, "")));
  const cand = [...S.collection.upper.map((u) => [u, "HW 상위 시스템"]), ["HUB", "기본 이미지"], ["OPC-UA 게이트웨이", "집계 장치 이미지"]];
  const items = cand.filter(([n]) => !have.has(n.replace(/\s+/g, ""))).map(([n, note]) => ({ value: n, label: n, note }));
  const v = await hwPickList(ev.currentTarget.getBoundingClientRect(), "시스템 추가", items, "직접 입력(예: NAVER CLOUD PLATFORM)", "맨 위에 추가합니다. 끌어 순서를 바꿉니다.");
  if (!v) return;
  if (have.has(v.replace(/\s+/g, ""))) { $("stdMsg").textContent = "같은 명칭이 이미 있습니다."; return; }
  stdDraft.chain.unshift({ name: v.replace(/\s+/g, " ").trim(), style: masterRef(v) || (S.collection.pictures || {})[v] ? "pill_pic" : "pill" });
  drawStd(); stdPreview();
});
$("stdAddEq").addEventListener("click", async (ev) => {
  const have = new Set(stdDraft.targets);
  const items = S.equipment.filter((e) => !have.has(e.id)).map((e) => ({ value: e.id, label: e.name, img: e.has_image ? imgUrl["eq/" + e.id] : null }));
  const v = await hwPickList(ev.currentTarget.getBoundingClientRect(), "표준연계 설비 추가", items, "기준정보에 없는 설비 직접 입력", "");
  if (!v || have.has(v)) return;
  stdDraft.targets.push(v);
  drawStd(); stdPreview();
});
// 명칭·사진: 상위 시스템 창을 그대로 쓴다(HW 구성도와 같은 창. 2026-11-30 사용자 요청). 사진은 바로 올리고, 명칭은 "저장" 때 반영한다
function openUpperFromStd(i) {
  upStd = { i }; upCol = null; upEdit = null; upFile = null;
  const name = stdDraft.chain[i].name;
  $("upName").value = name;
  $("upPic").src = viewUrl(upPicUrl(name) + "?t=" + Date.now());
  $("upMsg").textContent = "";
  $("upDlg").showModal();
}
async function upOkStd() {
  const { i } = upStd, old = stdDraft.chain[i].name, name = $("upName").value.trim().replace(/\s+/g, " ");
  if (!name) { $("upMsg").textContent = "명칭을 입력하십시오."; return; }
  if (stdDraft.chain.some((c, j) => j !== i && c.name.replace(/\s+/g, "") === name.replace(/\s+/g, ""))) { $("upMsg").textContent = "같은 명칭이 이미 있습니다."; return; }
  if (upFile) {
    const id = masterRef(name);
    const r = await api(id ? "/api/equipment/" + encodeURIComponent(id) + "/image" : "/api/collection/picture",
      { method: "POST", body: upFile, headers: { "X-Filename": encodeURIComponent(upFile.name), "X-Name": encodeURIComponent(name) } }, true);
    if (!r.ok) { $("upMsg").textContent = errorText(r); return; }
    if (id) forgetImages(false);
  }
  stdDraft.chain[i].name = name;
  const changed = !!upFile;
  $("upDlg").close();
  if (changed) await load(false);
  drawStd(); stdPreview();
  $("stdMsg").textContent = name !== old ? "명칭은 \"저장\"을 눌러야 반영됩니다." : changed ? "\"" + name + "\" 이미지를 업로드했습니다." : "";
}
function stdPreview(delay = 400) {                    // 저장 전 값으로 서버가 그린다(/api/std/preview, 파일은 바꾸지 않는다)
  clearTimeout(stdTimer);
  $("stdSave").disabled = !stdDirty() && !!stdSaved;
  stdTimer = setTimeout(async () => {
    const seq = ++stdSeq;
    try {
      const res = await fetch("/api/std/preview", { method: "POST", headers: viewHeaders({ "Content-Type": "application/json" }), body: JSON.stringify({ std: stdDraft }) });
      if (!res.ok || seq !== stdSeq) return;
      const blob = await res.blob();
      if (stdUrl) URL.revokeObjectURL(stdUrl);
      stdUrl = URL.createObjectURL(blob);
      const img = $("stdPrev");
      img.onload = () => stdApplyZoom();
      img.src = stdUrl;
    } catch (e) { $("stdMsg").textContent = OFFLINE; }
  }, delay);
}
