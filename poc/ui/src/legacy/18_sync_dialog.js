// 반영 전 점검(명령줄 check 와 같은 점검): 문서와 기준정보·견적서가 다른 곳. 그림 글자 읽기와 견적서 읽기로 몇 초 걸려
// 항목 목록과 따로 묻는다(항목을 먼저 보이고, 그사이 다른 문서를 고르면 늦게 온 결과는 버린다).
let syncCheckSeq = 0;
async function loadSyncCheck(pid) {
  const seq = ++syncCheckSeq;
  $("syncCheckHead").textContent = "반영 전 점검";
  $("syncCheck").hidden = false;
  fillList($("syncCheck"), [], "점검하는 중입니다.");
  const r = await api("/api/sync/check?doc=" + encodeURIComponent(pid), undefined, true);
  if (seq !== syncCheckSeq || !$("syncDlg").open) return;
  if (!r.ok) { fillList($("syncCheck"), [], errorText(r)); return; }
  const fs = r.findings || [];
  $("syncCheckHead").textContent = "반영 전 점검" + (r.findings_note ? "" : " " + fs.length + "건");
  fillList($("syncCheck"), fs, r.findings_note || "기준정보와 다른 곳이 없습니다.");
}
// ---- 미리 보기(2026-12-04 사용자 요청): 항목을 누르면 그 항목만 반영했을 때의 기존 문서 내용과 수정안을 가운데 칸에 보인다.
// 서버가 저장하지 않고 반영해 본다(sync_preview.py, 몇 초). 같은 창에서 다시 누르면 받아 둔 것을 보인다(문서를 바꾸면 버린다)
let syncPrevSeq = 0, syncPrevCache = {};
function syncPrevClear() {
  syncPrevSeq++; syncPrevCache = {};
  $("syncPrevName").textContent = "";
  $("syncPrevBody").innerHTML = '<p class="sub" id="syncPrevEmpty">② 반영 항목을 누르면 기존 문서와 수정안을 보입니다.</p>';
}
async function syncPreview(key, label) {
  const pid = $("syncDoc").value, seq = ++syncPrevSeq;
  for (const li of $("syncItems").children) li.classList.toggle("pv", li.dataset.key === key);
  $("syncPrevName").textContent = label;
  const picked = [...$("syncItems").querySelectorAll("input:checked")].map((c) => c.value);
  const ck = pid + "|" + key + "|" + picked.includes("draft");
  let r = syncPrevCache[ck];
  if (!r) {
    $("syncPrevBody").innerHTML = '<p class="sub">미리 보기를 만드는 중입니다(몇 초 걸릴 수 있습니다).</p>';
    r = await postJson("/api/sync/preview", { doc: pid, key, picked });
    if (seq !== syncPrevSeq || !$("syncDlg").open) return;
    if (r.ok) syncPrevCache[ck] = r;
  }
  syncPrevDraw(r);
}
function syncPrevSide(cls, title, fill) {
  const d = document.createElement("div"); d.className = "pvSide " + cls;
  const b = document.createElement("b"); b.textContent = title;
  const body = document.createElement("div"); fill(body);
  d.append(b, body);
  return d;
}
function syncPrevImg(src, empty) {
  return (body) => { if (src) { const im = document.createElement("img"); im.src = src; im.alt = ""; body.append(im); } else body.textContent = empty; };
}
function syncPrevDraw(r) {
  const box = $("syncPrevBody");
  box.innerHTML = "";
  if (!r.ok) { const p = document.createElement("p"); p.className = "msgtxt"; p.textContent = r.offline ? OFFLINE : errorText(r); box.append(p); return; }
  // "기존 문서"는 고른 사업계획서 파일에서 읽은 것이다(지난 반영 결과가 아니다). 어느 파일인지 적는다
  const src = document.createElement("p"); src.className = "sub pvSrc"; src.textContent = "기존 문서: " + r.source + " · 수정안: 이 문서에 지금 기준정보를 반영한 모습";
  box.append(src);
  const BEFORE = "기존 문서(" + r.source + ")";
  if (r.kind === "picture") {
    if (!r.pictures.length) { const p = document.createElement("p"); p.className = "sub"; p.textContent = "문서에서 이 그림의 자리를 찾지 못했습니다."; box.append(p); }
    r.pictures.forEach((pic, i) => {
      if (r.pictures.length > 1) { const h = document.createElement("h4"); h.textContent = (i + 1) + "장"; box.append(h); }   // 여러 장으로 나눠 넣는 HW 구성도
      const pair = document.createElement("div"); pair.className = "pvPair";
      pair.append(syncPrevSide("before", BEFORE, syncPrevImg(pic.before, "문서에 그림이 없습니다.")),
        syncPrevSide("after", "수정안", syncPrevImg(pic.after, "바꾸지 않습니다.")));
      box.append(pair);
    });
  } else {
    if (!r.tables.length) { const p = document.createElement("p"); p.className = "sub"; p.textContent = "문서에서 이 항목의 표를 찾지 못했습니다."; box.append(p); }
    for (const t of r.tables) {
      const h = document.createElement("h4"); h.textContent = t.name + (t.n ? " (바뀌는 칸 " + t.n + "개)" : " (바뀌는 칸 없음)");
      const pair = document.createElement("div"); pair.className = "pvPair";
      pair.append(syncPrevSide("before", BEFORE, (b) => { b.innerHTML = t.before; }), syncPrevSide("after", "수정안", (b) => { b.innerHTML = t.after; }));
      box.append(h, pair);
    }
  }
  const other = r.changes;
  if (r.kind !== "picture" && other.length) {
    const h = document.createElement("h4"); h.textContent = "바뀌는 값 " + other.length + "건(표 칸과 본문 문장)";
    const ul = document.createElement("ul"); ul.className = "pvChg";
    for (const c of other) { const li = document.createElement("li"); li.textContent = c.section + " · " + c.item + (c.field ? " · " + c.field : "") + ": " + (c.before || "(없음)") + " → " + (c.after || "(없음)"); ul.append(li); }
    box.append(h, ul);
  }
}
// 반영할 항목: 서버가 반영할 수 있는 항목을 모두 미리 고르고(sync_plan), 표시 없는 그림은 그림을 보여 주어 사용자가 확인하고 고르게 한다.
async function loadSyncPlan() {
  const ul = $("syncItems");
  ul.innerHTML = "";
  syncPrevClear();
  $("syncLast").textContent = "";
  $("syncCheckHead").textContent = "";
  $("syncCheck").innerHTML = "";
  $("syncCheck").hidden = true;
  $("syncForm").innerHTML = "";
  $("syncImport").hidden = true;
  showFunding(null);
  const pid = $("syncDoc").value;
  if (!pid) return;
  const r = await api("/api/sync/plan?doc=" + encodeURIComponent(pid), undefined, true);
  if (!r.ok) { $("syncMsg").textContent = errorText(r); return; }
  if (pid === $("syncDoc").value) showFunding(r.funding || null);     // 3단계 4.1 재원: 지금 금액과 이 문서의 이전 값
  showForm($("syncForm"), r.form);
  // 사업계획서 값 가져오기(docs/doc_import.md 7.1): 문서에서 고친 값이 있으면 반영 전에 알린다. 반영은 막지 않는다
  if (r.import_count || (!r.import_base && r.import_diff)) {
    $("syncImportText").textContent = r.import_count
      ? "문서에서 수정한 값 " + r.import_count + "건이 있습니다. 반영하면 기준정보 값으로 바뀝니다."
      : "비교 기준이 없는 문서입니다. 문서 값을 쓰려면 먼저 가져오십시오.";
    $("syncImport").hidden = false;
  }
  loadSyncCheck(pid);
  const ask = r.items.some((it) => it.available && !it.check);
  $("syncLast").textContent = ask ? "반영할 수 있는 항목을 선택했습니다. 처음 바꾸는 그림은 확인한 뒤 선택하십시오." : "반영할 수 있는 항목을 모두 선택했습니다.";
  for (const it of r.items) {
    const li = document.createElement("li");
    li.dataset.key = it.key;
    const lab = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.checked = it.check; cb.disabled = !it.available; cb.value = it.key;
    lab.append(cb, " " + it.label + " ");
    if (!it.available) {
      const sm = document.createElement("small");
      sm.textContent = "(" + it.reason + ")";
      lab.append(sm);
    }
    li.append(lab);
    // 항목 이름을 누르면 가운데에 미리 보기(2026-12-04 사용자 요청). 선택은 체크 상자로 한다
    lab.addEventListener("click", (ev) => {
      if (ev.target === cb) return;
      ev.preventDefault();
      if (it.available) syncPreview(it.key, it.label);
    });
    if (it.available && it.picture && !it.picture.tagged) {      // 표시가 없는 그림: 바꿀 그림을 보여 주고 확인받는다
      const note = document.createElement("div");
      note.className = "picnote";
      note.textContent = it.picture.confirmed ? "전에 확인한 그림입니다." : "처음 바꾸는 그림입니다. 이 그림이 맞으면 선택하십시오.";
      const img = document.createElement("img");
      img.alt = it.label; img.src = viewUrl("/plans/" + encodeURIComponent(pid) + "/bin/" + it.picture.href);
      li.append(note, img);
    }
    ul.append(li);
  }
}
$("syncDoc").addEventListener("change", loadSyncPlan);
$("syncBtn").addEventListener("click", () => {
  const doc = $("syncDoc");
  doc.innerHTML = "";
  for (const p of readyPlans().slice().reverse()) doc.add(new Option(p.version + (p.source && p.source !== p.version ? " (" + p.source + ")" : ""), p.id));
  loadSyncPlan();
  // 결과물은 수정본·수정전후 대비표 두 개(2026-12-04 사용자 지시). 대비표 양식이 없으면 고르지 못한다.
  // 한글이 없는 PC(서버 등)는 대비표를 그림·쪽 번호 없이 만든다(docs/no_office.md). 있으면 원본·결과를 PDF 로 바꿔 쪽 번호와 그림을 넣는다
  $("syncCt").disabled = !S.has_template;
  if ($("syncCt").disabled) $("syncCt").checked = false;
  $("syncCtText").textContent = office().hangul ? "수정전후 대비표(.hwpx, 2~4분)" : "수정전후 대비표(.hwpx, 그림·쪽 번호 없이)";
  $("syncResult").hidden = true;
  $("syncStep").textContent = "";
  $("syncMsg").textContent = readyPlans().length ? "" : NO_PLAN;
  $("syncRun").disabled = readyPlans().length === 0;
  $("syncDlg").showModal();
  pollSync();                // 앞서 실행한 것이 있으면 그 상태를 보여 준다
});
$("syncClose").addEventListener("click", () => { if (!syncRan) clearTimeout(syncTimer); $("syncDlg").close(); });   // 실행한 반영은 끝날 때까지 묻는다(pollSync)
// 4.1 설비 행의 재원(master_edit.set_funding). 2026-11-30 사용자 요청: 비율 대신 문서를 고르면 지금 H/W(N/W) 금액과 문서 4.1 표의
// 이전 값을 보이고 금액(천원)을 직접 적는다. 현금·현물을 적으면 정부지원금 칸에 나머지를 미리 채운다(정부지원금을 직접 적기 전까지).
// 세 칸의 합이 지금 금액과 같으면 바로 저장하고, 행의 세 칸을 모두 비우면 그 행을 지운다(문서의 현금·현물을 두는 방식).
// info: sync_plan 결과의 funding(sync.funding_view). null 이면 칸을 숨긴다
const FUND_ROWS = [["hw", "H/W 구입비"], ["nw", "N/W 구축비"]], FUND_KEYS = ["gov", "cash", "kind"];
let fundInfo = null;
const kwon = (v) => (v == null ? "-" : Math.round(v).toLocaleString("ko-KR"));
function showFunding(info) {
  fundInfo = info || null;
  $("fundBox").hidden = !info;
  $("fundMsg").textContent = "";
  const body = $("fundTbl").tBodies[0];
  body.innerHTML = "";
  if (!info) return;
  const saved = info.saved || {}, before = info.before || {};
  const rows = FUND_ROWS.filter(([k]) => k === "hw" || info.nw_total || saved[k] || (before[k] && before[k].sum));
  $("fundHead").textContent = "재원: 지금 " + rows.map(([k, label]) => label + " " + kwon(info[k + "_total"] / 1000) + "천원").join(", ")
    + ". 정부지원금·현금·현물을 천원 단위로 입력하십시오.";
  for (const [k, label] of rows) {
    const tr = body.insertRow(), was = before[k] || {}, s = saved[k];
    tr.dataset.row = k;
    const th = document.createElement("th");
    th.textContent = label;
    tr.append(th);
    for (const f of FUND_KEYS) {
      const td = tr.insertCell(), inp = document.createElement("input"), sm = document.createElement("small");
      inp.type = "number"; inp.min = "0"; inp.step = "1"; inp.dataset.k = f;
      inp.value = s ? s[f] / 1000 : "";
      sm.textContent = "이전 " + kwon(was[f]);
      td.append(inp, sm);
    }
    const td = tr.insertCell(), now = document.createElement("b"), sm = document.createElement("small");
    now.textContent = kwon(info[k + "_total"] / 1000);
    sm.textContent = "이전 " + kwon(was.sum);
    td.append(now, sm);
  }
  if (!info.cols && Object.keys(before).length) $("fundMsg").textContent = "이 문서의 사업비 표에는 현금·현물 열이 없어 적은 값을 쓰지 못합니다.";
  else $("fundMsg").textContent = fundAllGov();
}
// 재원을 정하지 않았고 문서의 현금·현물 칸도 빈칸이면 그 행의 금액이 모두 정부지원금으로 들어간다(sync.sync_41). 금액을 넣는 방식은 그대로 두고
// 반영 전에 알린다(2026-12-04 풀잎라인 테스트1 반영 점검: H/W 구입비 61,500천원 전액이 정부지원금에 들어갔다). 현금 칸에 0 을 적어 둔
// 작성 문서는 정한 것으로 보고 알리지 않는다. 알릴 것이 없으면 ""
function fundAllGov() {
  const i = fundInfo, saved = (i && i.saved) || {}, was = (i && i.before) || {};
  if (!i || !i.cols) return "";
  const rows = FUND_ROWS.filter(([k]) => i[k + "_total"] && !saved[k] && was[k] && was[k].cash == null && was[k].kind == null);
  return rows.length ? "재원을 비워 두어 " + rows.map(([k, label]) => label + " " + kwon(i[k + "_total"] / 1000) + "천원").join(", ") + "이 모두 정부지원금으로 들어갑니다." : "";
}
$("fundTbl").addEventListener("input", (ev) => {        // 현금·현물을 적으면 정부지원금에 나머지를 채운다
  const tr = ev.target.closest("tr");
  if (!tr || !fundInfo || !ev.target.dataset.k) return;
  if (ev.target.dataset.k === "gov") { tr.dataset.govTyped = ev.target.value.trim() ? "1" : ""; return; }
  if (tr.dataset.govTyped) return;
  const val = (f) => tr.querySelector(`input[data-k="${f}"]`).value.trim();
  const rest = Math.round(fundInfo[tr.dataset.row + "_total"] / 1000) - (+val("cash") || 0) - (+val("kind") || 0);
  tr.querySelector('input[data-k="gov"]').value = !val("cash") && !val("kind") ? "" : rest >= 0 ? rest : "";
});
async function saveFunding() {
  if (!fundInfo) return;
  const out = {}, bad = [];
  for (const tr of $("fundTbl").tBodies[0].rows) {
    const k = tr.dataset.row, label = FUND_ROWS.find((r) => r[0] === k)[1], ins = [...tr.querySelectorAll("input")];
    if (ins.every((i) => !i.value.trim())) continue;                       // 비운 행: 문서의 현금·현물을 둔다
    const nums = ins.map((i) => +i.value || 0);
    if (nums.some((n) => n < 0 || !Number.isInteger(n))) { bad.push(label + ": 0 이상의 정수(천원)로 입력하십시오."); continue; }
    const want = Math.round(fundInfo[k + "_total"] / 1000), got = nums.reduce((a, b) => a + b, 0);
    if (got !== want) { bad.push(label + ": 합 " + kwon(got) + "천원이 지금 금액 " + kwon(want) + "천원과 다릅니다."); continue; }
    out[k] = Object.fromEntries(ins.map((i, n) => [i.dataset.k, nums[n] * 1000]));
  }
  if (bad.length) { $("fundMsg").textContent = bad.join(" "); return; }
  const r = await postJson("/api/funding", { funding: Object.keys(out).length ? out : null });
  if (!r.ok) { $("fundMsg").textContent = errorText(r); return; }
  S.funding = fundInfo.saved = r.funding;
  $("fundMsg").textContent = Object.keys(out).length ? "저장했습니다." : "삭제했습니다. 문서의 현금·현물을 둡니다.";
  if (fundAllGov()) $("fundMsg").textContent += " " + fundAllGov();
}
$("fundTbl").addEventListener("change", saveFunding);
$("syncRun").addEventListener("click", async () => {
  if (!(await flushSave())) { $("syncMsg").textContent = saveFailText(); return; }
  const only = [...$("syncItems").querySelectorAll("input:checked")].map((c) => c.value);
  if (!only.length) { $("syncMsg").textContent = "반영할 항목을 하나 이상 선택하십시오."; return; }
  $("syncRun").disabled = true;
  $("syncResult").hidden = true;
  $("syncMsg").textContent = "";
  const data = await api("/api/sync", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc: $("syncDoc").value, only, pdf: $("syncCt").checked, change_table: $("syncCt").checked }) }, true);
  if (!data.ok) { $("syncMsg").textContent = errorText(data); $("syncRun").disabled = false; return; }
  syncRan = true;
  pollSync();
});

