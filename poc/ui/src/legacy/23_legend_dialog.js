// ---------- 범례 창: 고객사 단위 설비 번호(순서), 범례 포함, 모양 ----------
// 창 안에서는 백업(lgEdit)을 고치고 "저장"에서 서버로 보낸다(기준정보의 numbering, in_legend, legend). 미리 보기는 저장하지 않고 그린다.
let lgEdit = null, lgTimer = null;
function openLegend() {
  const order = S.legend_all.filter((x) => x.number != null).sort((a, b) => a.number - b.number).map((x) => x.id);
  lgEdit = { order: order.concat(S.legend_all.filter((x) => x.number == null).map((x) => x.id)),
    in_legend: Object.fromEntries(S.legend_all.map((x) => [x.id, x.in_legend])), legend: { ...S.legend_style } };
  $("lgMsg").textContent = "";
  const plans = readyPlans();
  $("lgPlan").innerHTML = "";
  for (const pl of plans.slice().reverse()) $("lgPlan").add(new Option(pl.version, pl.id));
  $("lgTake").disabled = !plans.length;
  drawLegendForm();
  showDocLegend();
  if (!$("legendDlg").open) $("legendDlg").showModal();
}
function legendBody() {
  return { numbering: lgEdit.order.filter((id) => lgEdit.in_legend[id]), in_legend: lgEdit.in_legend, legend: lgEdit.legend };
}
function drawLegendForm() {
  const ul = $("lgList");
  ul.innerHTML = "";
  const byId = Object.fromEntries(S.legend_all.map((x) => [x.id, x]));
  let n = 0;
  lgEdit.order.forEach((id, k) => {
    const x = byId[id], on = lgEdit.in_legend[id];
    const li = document.createElement("li");
    li.classList.toggle("off", !on);
    li.dataset.id = id;
    const no = document.createElement("span");
    no.className = "n";
    no.textContent = on && x.qty !== "(0)" ? ++n : "-";          // 수량이 없는 설비는 번호를 받지 않는다
    const nm = document.createElement("span");
    nm.textContent = x.name + (x.nw ? " (N/W)" : "") + "  " + x.qty;
    const box = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.checked = on; cb.title = "범례에 넣습니다";
    cb.addEventListener("change", () => { lgEdit.in_legend[id] = cb.checked; drawLegendForm(); previewLegend(); });
    box.append(cb, " 범례");
    // 순서는 줄을 끌어 놓아 바꾼다(▲▼ 단추 대신, 2026-11-24 사용자 요청). 놓은 줄의 위쪽 절반이면 그 앞, 아래쪽이면 그 뒤로 간다
    const grip = document.createElement("span");
    grip.className = "grip"; grip.textContent = "⋮⋮"; grip.title = "끌어서 번호 순서를 바꿉니다";
    // 왼쪽 손잡이를 눌렀을 때만 끈다(2026-11-26 사용자 요청: 설치 위치 창과 같게. 전에는 줄 어디를 눌러도 끌렸다)
    grip.addEventListener("pointerdown", () => { li.draggable = true; });
    grip.addEventListener("pointerup", () => { li.draggable = false; });
    li.addEventListener("dragstart", (ev) => {
      if (ev.target !== li || !li.draggable) return;
      ev.dataTransfer.setData("text/x-legend", String(k)); ev.dataTransfer.effectAllowed = "move"; li.classList.add("dragging");
    });
    li.addEventListener("dragend", () => { li.classList.remove("dragging"); li.draggable = false; });
    li.addEventListener("dragover", (ev) => {
      if (![...ev.dataTransfer.types].includes("text/x-legend")) return;
      ev.preventDefault();
      const top = ev.clientY < li.getBoundingClientRect().top + li.offsetHeight / 2;
      li.classList.toggle("over-top", top); li.classList.toggle("over-bottom", !top);
    });
    li.addEventListener("dragleave", () => li.classList.remove("over-top", "over-bottom"));
    li.addEventListener("drop", (ev) => {
      ev.preventDefault();
      const from = +ev.dataTransfer.getData("text/x-legend");
      const before = ev.clientY < li.getBoundingClientRect().top + li.offsetHeight / 2;
      li.classList.remove("over-top", "over-bottom");
      if (Number.isNaN(from)) return;
      const o = lgEdit.order, [moved] = o.splice(from, 1);
      let to = k + (before ? 0 : 1);
      if (from < to) to -= 1;
      o.splice(to, 0, moved);
      drawLegendForm(); previewLegend();
    });
    li.append(grip, no, nm, box);
    ul.append(li);
  });
  const st = lgEdit.legend;
  $("lgCols").value = String(st.columns);
  $("lgHeader").value = st.header.toLowerCase();
  $("lgBadge").value = st.badge;
  $("lgBadgeColor").value = st.badge_color.toLowerCase();
  $("lgBadgeColor").disabled = st.badge !== "single";
  $("lgSpace").value = st.qty_space ? "1" : "0";
}
function previewLegend() {                 // 고칠 때마다 서버에 그려 달라고 한다(0.3초 묶음)
  clearTimeout(lgTimer);
  lgTimer = setTimeout(async () => {
    try {
      const r = await fetch("/api/legend/preview", { method: "POST", headers: viewHeaders({ "Content-Type": "application/json" }), body: JSON.stringify(legendBody()) });
      if (!r.ok) return;
      const url = URL.createObjectURL(await r.blob());
      const old = $("lgPreview").src;
      $("lgPreview").src = url;
      if (old.startsWith("blob:")) URL.revokeObjectURL(old);
    } catch (e) { $("lgMsg").textContent = OFFLINE; }
  }, 300);
}
async function showDocLegend() {           // 고른 사업계획서 버전의 범례 그림(고객사 양식)을 옆에 보여 준다
  $("lgDoc").removeAttribute("src");
  previewLegend();
  const pid = $("lgPlan").value;
  if (!pid) { $("lgDoc").alt = "등록한 사업계획서가 없습니다"; return; }
  const r = await api("/api/plans/" + encodeURIComponent(pid) + "/legend", {}, true);
  if (!r.ok) { $("lgDoc").alt = errorText(r); $("lgTake").disabled = true; return; }
  $("lgTake").disabled = false;
  $("lgDoc").dataset.style = JSON.stringify(r.style || {});
  $("lgDoc").src = viewUrl("/plans/" + encodeURIComponent(pid) + "/bin/" + r.href);
}
for (const [id, key, conv] of [["lgCols", "columns", (v) => +v], ["lgHeader", "header", (v) => v.toUpperCase()], ["lgBadge", "badge", (v) => v],
  ["lgBadgeColor", "badge_color", (v) => v.toUpperCase()], ["lgSpace", "qty_space", (v) => v === "1"]]) {
  $(id).addEventListener("input", () => {
    const v = conv($(id).value);
    $("lgMsg").textContent = "";
    if ((key === "header" || key === "badge_color") && isRed(v)) sideNote($(id), RED_NOTE);
    lgEdit.legend[key] = v;
    $("lgBadgeColor").disabled = lgEdit.legend.badge !== "single";
    previewLegend();
  });
}
$("lgPlan").addEventListener("change", showDocLegend);
$("lgTake").addEventListener("click", () => {
  const st = JSON.parse($("lgDoc").dataset.style || "{}");
  if (!Object.keys(st).length) { $("lgMsg").textContent = "문서 범례에서 모양을 읽지 못했습니다."; return; }
  Object.assign(lgEdit.legend, st);
  drawLegendForm(); previewLegend();
  $("lgMsg").textContent = st.frame ? "문서 범례의 표 모양과 색을 가져왔습니다. 번호 원은 신규·기존 설비 색으로 그립니다."
    : "문서 범례의 " + (st.header ? "머리줄 색과 " : "") + "단 수를 가져왔습니다. 번호 원 색은 직접 선택하십시오.";
});
$("lgReset").addEventListener("click", () => { lgEdit.legend = { ...S.legend_defaults }; drawLegendForm(); previewLegend(); });
$("lgClose").addEventListener("click", () => $("legendDlg").close());
$("lgBtn").addEventListener("click", openLegend);
$("lgSave").addEventListener("click", async () => {
  if (!(await flushSave())) { $("lgMsg").textContent = saveFailText(); return; }
  const r = await postJson("/api/legend", legendBody());
  if (!r.ok) { $("lgMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
  await load(false);
  $("legendDlg").close();
  setStatus("범례 설정을 저장했습니다");
});
async function postJson(path, obj) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(obj || {}) }, true);
}
function rowItem(ul, on, title, sub, onclick) {
  const li = document.createElement("li");
  li.classList.toggle("on", !!on);
  const b = document.createElement("b");
  b.textContent = title;
  li.append(b);
  if (sub) { const s = document.createElement("small"); s.textContent = sub; li.append(s); }
  if (onclick) li.addEventListener("click", (ev) => { if (!ev.target.closest(".acts")) onclick(); });
  ul.append(li);
  return li;
}
function rowActs(li, acts) {
  const box = document.createElement("div");
  box.className = "acts";
  for (const [label, title, fn, href] of acts) {
    const el = document.createElement(href ? "a" : "button");
    el.textContent = label; el.title = title;
    if (href) { el.className = "btn"; el.href = href; } else el.addEventListener("click", fn);
    if (label === "삭제") el.className = "danger";
    box.append(el);
  }
  li.append(box);
}
function emptyRow(ul, text) { const li = document.createElement("li"); li.className = "empty"; li.textContent = text; ul.append(li); }
