// 다른 고객사에서 복사(docs/company_copy.md, 2026-12-03 사용자 결정: 고객사 등록은 새 고객사만, 복사는 이미 만든 고객사에서).
// 원본 고객사와 가져올 것을 고르면 서버가 바뀔 내용을 돌려주고(미리 보기), '복사'는 지금 고객사에 자료가 있으면 한 번 더 묻는다.
let cpSeq = 0, cpHas = false;
function cpParts() { return [$("cpDrawings").checked ? "drawings" : "", $("cpHw").checked ? "hw" : ""].filter(Boolean); }
async function cpPreview() {
  const from = $("cpFrom").value, seq = ++cpSeq;
  $("cpPlan").innerHTML = ""; $("cpMsg").textContent = ""; $("cpOk").disabled = !from; cpHas = false;
  if (!from) return;
  const r = await api("/api/company-copy?from=" + encodeURIComponent(from) + "&parts=" + cpParts().join(","), undefined, true);
  if (seq !== cpSeq) return;                         // 그사이 다시 고른 것만 보인다
  if (!r.ok) { $("cpMsg").textContent = errorText(r); $("cpOk").disabled = true; return; }
  cpHas = r.has_data;
  for (const t of r.lines) { const li = document.createElement("li"); li.textContent = t; $("cpPlan").append(li); }
}
function cpOthers() { return WS.companies.filter((c) => c.id !== view.company && !c.broken); }   // 고를 수 있는 원본(지금 고객사, 읽지 못한 고객사 제외)
function cpSetFrom(id) {
  const c = WS.companies.find((x) => x.id === id), n = cpOthers().length;
  $("cpFrom").value = c ? id : "";
  $("cpFromBtn").textContent = c ? c.name + (c.business ? " · " + c.business : "") : n ? "고객사 선택…" : "다른 고객사가 없습니다";
  $("cpFromBtn").title = c ? $("cpFromBtn").textContent : "원본 고객사를 선택합니다";
  $("cpFromBtn").disabled = !n;
  cpPreview();
}
function openCopy() {
  $("cpDrawings").checked = $("cpHw").checked = true;
  cpSetFrom("");
  $("cpDlg").showModal();
}
// 원본 고객사 고르기(2026-12-03 사용자 요청: 선택 상자 대신 팝업, 왼쪽 고객사 목록처럼 그룹별로). 그룹 머리를 누르면 접고 펴며, 처음에는 모두 접는다
// (고른 고객사의 그룹은 편다). 찾기 칸에 글자가 있으면 맞는 고객사만 그룹을 편 채로 보이고, Enter 는 첫 고객사를 고른다
let cpShut = null;                                   // 접은 그룹 이름(창을 다시 열어도 이 화면에서는 그대로)
async function cpPickFrom() {
  const secs = companySections(cpOthers()).filter((s) => s.list.length), cur = $("cpFrom").value;
  if (cpShut == null) cpShut = new Set(secs.map((s) => s.name));
  for (const s of secs) if (s.list.some((c) => c.id === cur)) cpShut.delete(s.name);
  const v = await hwPop($("cpFromBtn").getBoundingClientRect(), (box, close) => {
    box.classList.add("coPick");
    box.innerHTML = "<h4>원본 고객사</h4><input type=\"search\" placeholder=\"고객사·사업명 찾기\" autocomplete=\"off\" spellcheck=\"false\"><div class=\"coTree\"></div>";
    const inp = box.querySelector("input"), tree = box.querySelector(".coTree");
    const draw = () => {
      const q = normFind(inp.value);
      tree.innerHTML = "";
      for (const sec of secs) {
        const list = sec.list.filter((c) => !q || normFind(c.name + " " + c.business).includes(q));
        if (q && !list.length) continue;
        const head = sec.name !== null, shut = head && !q && cpShut.has(sec.name);
        if (head) {
          const h = document.createElement("button"), b = document.createElement("b"), n = document.createElement("span");
          h.type = "button"; h.className = "grp" + (shut ? " shut" : ""); h.setAttribute("aria-expanded", String(!shut));
          b.textContent = sec.name || "그룹 없음"; n.className = "cnt"; n.textContent = q ? list.length + "/" + sec.list.length : sec.list.length;
          h.append(b, n);
          h.addEventListener("click", () => { if (!cpShut.delete(sec.name)) cpShut.add(sec.name); draw(); });
          tree.append(h);
        }
        if (shut) continue;
        for (const c of list) {
          const b = document.createElement("button"), nm = document.createElement("b"), sm = document.createElement("small");
          b.type = "button"; b.className = "co" + (head ? " inGroup" : "") + (c.id === cur ? " on" : ""); b.dataset.co = c.id;
          nm.textContent = c.name; sm.textContent = c.business;
          if (q) { markFind(nm, c.name, q); markFind(sm, c.business, q); }
          b.append(nm, sm); b.title = c.name + (c.business ? " · " + c.business : "");
          b.addEventListener("click", () => close(c.id));
          tree.append(b);
        }
      }
      if (!tree.children.length) tree.append(Object.assign(document.createElement("p"), { className: "empty", textContent: "찾는 고객사가 없습니다." }));
    };
    inp.addEventListener("input", draw);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { const f = tree.querySelector(".co"); if (f) f.click(); } });
    draw();
  });
  if (v) cpSetFrom(v);
}
$("cpFromBtn").addEventListener("click", cpPickFrom);
for (const id of ["cpDrawings", "cpHw"]) $(id).addEventListener("change", cpPreview);
$("cpClose").addEventListener("click", () => $("cpDlg").close());
$("cpOk").addEventListener("click", async () => {
  const from = $("cpFrom").value;
  if (!from) return;
  const name = WS.companies.find((c) => c.id === from).name;
  if (cpHas && !(await ask("지금 고객사의 자료를 \"" + name + "\"의 것으로 바꿉니다(위 미리 보기). 바꾸기 전 상태는 사본으로 남깁니다. 계속하시겠습니까?"))) return;
  if (!(await flushSave())) { $("cpMsg").textContent = saveFailText(); return; }
  const r = await postJson("/api/company-copy", { from, parts: cpParts() });
  if (!r.ok) { $("cpMsg").textContent = errorText(r); return; }
  $("cpDlg").close();
  view.drawing = "";                                 // 도면이 바뀌었을 수 있어 서버가 고른 도면을 연다
  forgetImages(true);
  setPlacing(null); clipboard = []; quoteQty = {};
  board = "layout"; HW = null; hwSel = []; hwUndoStack = []; hwRedoStack = [];
  await load(true);
  applyBoard();
  setStatus("\"" + name + "\"에서 복사했습니다. 되돌리려면 관리 창의 '변경 기록'을 쓰십시오.");
});
