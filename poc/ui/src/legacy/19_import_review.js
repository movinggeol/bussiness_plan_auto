// 사업계획서 값 가져오기 창(docs/doc_import.md 7.2): 문서에서 고친 설비 값을 골라 기준정보로 가져온다.
// 서버가 세 값 비교(문서·기준정보·마지막 반영 때 쓴 값)로 미리 고른다. 가져온 뒤 반영 창의 항목과 점검을 다시 읽는다.
const IMP_STATE = { doc: "문서에서 수정", both: "양쪽에서 수정", nobase: "비교 기준 없음", inner: "문서 안에서 다름" };
let impDoc = null, impItems = [];
async function openImport(pid) {
  impDoc = pid;
  $("impList").innerHTML = "";
  $("impNotes").innerHTML = "";
  $("impMsg").textContent = "";
  $("impBase").textContent = "읽는 중…";
  $("impDlg").showModal();
  const r = await api("/api/plan/import?doc=" + encodeURIComponent(pid), undefined, true);
  if (!r.ok) { $("impBase").textContent = ""; $("impMsg").textContent = errorText(r); return; }
  impItems = r.items;
  $("impBase").textContent = r.base
    ? "비교 기준: " + r.base.at + " 반영 결과(" + r.base.doc + ")를 수정한 문서입니다. 문서에서 수정한 값을 미리 선택했습니다."
    : "비교 기준이 없어 문서와 기준정보의 차이를 모두 보입니다. 가져올 값을 선택하십시오.";
  const ul = $("impList");
  for (const it of r.items) {
    const li = document.createElement("li");
    const lab = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.value = it.key; cb.checked = it.check; cb.disabled = !!it.blocked;
    const where = document.createElement("span");
    where.className = "where";
    where.textContent = " " + IMP_STATE[it.state] + (it.base !== null ? " · 마지막 반영 때 " + it.base : "");
    lab.append(cb, " " + it.label + " · " + it.title, where);
    const fx = document.createElement("div");
    fx.className = "fix";
    const del = document.createElement("del"); del.textContent = it.master;
    fx.append("기준정보 ", del, " → 문서 " + it.doc);
    li.append(lab, fx);
    for (const text of [it.blocked, it.note]) {
      if (!text) continue;
      const info = document.createElement("div");
      info.className = "issue"; info.textContent = text;
      li.append(info);
    }
    ul.append(li);
  }
  if (!r.items.length) fillList(ul, [], "가져올 값이 없습니다. 문서와 기준정보가 같거나, 기준정보에서 수정한 값만 있습니다.");
  fillList($("impNotes"), r.notes, "");
  $("impNotes").hidden = !r.notes.length;
  $("impOk").disabled = !r.items.some((it) => !it.blocked);
  $("impAll").disabled = $("impOk").disabled;
}
$("syncImportBtn").addEventListener("click", () => openImport($("syncDoc").value));
$("impAll").addEventListener("click", () => { for (const c of $("impList").querySelectorAll("input:not(:disabled)")) c.checked = true; });
$("impClose").addEventListener("click", () => $("impDlg").close());
$("impOk").addEventListener("click", async () => {
  const keys = new Set([...$("impList").querySelectorAll("input:checked")].map((c) => c.value));
  const picks = impItems.filter((it) => keys.has(it.key));
  if (!picks.length) { $("impMsg").textContent = "가져올 값을 선택하십시오."; return; }
  if (!(await flushSave())) { $("impMsg").textContent = saveFailText(); return; }
  const lines = picks.map((it) => it.label + " · " + it.title + ": " + it.master + " → " + it.doc);
  if (!await ask("기준정보를 다음과 같이 바꿉니다. 바꾸기 전 기준정보는 백업에 남깁니다.\n\n" + lines.join("\n"))) return;
  $("impOk").disabled = true;
  const r = await api("/api/plan/import", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc: impDoc, picks: picks.map((it) => ({ key: it.key, value: it.value })) }) }, true);
  $("impOk").disabled = false;
  if (!r.ok) { $("impMsg").textContent = errorText(r); return; }
  $("impDlg").close();
  await load(false);                 // 설비 목록·수량이 바뀌었다
  await loadSyncPlan();              // 반영 전 점검과 알림을 다시 읽는다
  $("syncMsg").textContent = "기준정보에 " + r.changes.length + "건을 가져왔습니다. 반영을 실행하면 문서에 맞춰집니다.";
});

// 설비 부분 찾기 창: Claude로 찾은 곳(쪽·캡처·기준정보와의 차이)을 보여 주고, 고른 곳을 고친 전후를 본 뒤 새 버전으로 등록한다.
// 찾기 결과는 버전마다 저장되어(review/<버전 id>.json) 다시 열 때 비용이 들지 않는다.
let rvDoc = null, rvTimer = null;
const RV_REL = { tool_item: "도구가 수정", equipment_value: "설비 값만 수정", needs_rewrite: "사람이 다시 작성", reference_only: "확인만" };
function rvImg(src, alt, quote) {
  if (!src) {                                   // 캡처가 없다(한글이 없어 PDF 없이 찾은 경우, docs/no_office.md): 찾은 글자를 보인다
    const s = document.createElement("div"); s.className = "sub";
    s.textContent = quote ? "찾은 글: " + quote : "캡처 없음(PDF 없이 찾음)";
    return s;
  }
  const img = document.createElement("img");
  img.src = src + "?t=" + Date.now(); img.alt = alt;
  img.addEventListener("click", () => window.open(img.src, "_blank"));
  return img;
}
function rvShow(r) {
  const rv = r.review, job = r.job || {};
  const running = job.state === "running";
  const took = job.elapsed >= 60 ? Math.floor(job.elapsed / 60) + "분 " + (job.elapsed % 60) + "초" : (job.elapsed || 0) + "초";
  $("rvStep").textContent = running ? job.step + "… (" + took + " 경과)" : "";
  showProgress($("rvStep"), job);
  $("rvMsg").textContent = job.state === "error" ? job.error : "";
  $("rvAnalyze").disabled = running;
  $("rvPreviewBtn").disabled = running || !rv;
  $("rvAdopt").hidden = !(rv && rv.preview);
  $("rvPreviewBtn").classList.toggle("primary", $("rvAdopt").hidden);
  $("rvAdopt").disabled = running;
  const ul = $("rvList");
  const keep = new Set([...ul.querySelectorAll("input:checked")].map((c) => c.value));
  ul.innerHTML = "";
  rvShowCheck(r.check);
  if (!rv) {
    $("rvDoc").textContent = "아직 찾지 않았습니다. '찾기 실행'을 누르십시오.";
    $("rvPreview").hidden = true;
    return;
  }
  $("rvDoc").textContent = rv.summary + " (" + rv.at + ", " + rv.model + (rv.seconds ? ", " + Math.round(rv.seconds) + "초" : "") +
    ", 찾은 곳 " + rv.findings.length + "개, " +
    (rv.backend === "cli" ? "구독 사용, API 환산 약 $" : "비용 약 $") + rv.cost_usd + ")";
  for (const f of rv.findings) {
    const li = document.createElement("li");
    const lab = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.value = f.id; cb.disabled = !f.fixable;
    cb.checked = f.fixable && (keep.size ? keep.has(f.id) : f.issue !== "일치");
    const where = document.createElement("span");
    where.className = "where";
    where.textContent = (f.pdf_page ? " PDF " + f.pdf_page + "쪽" + (f.printed_page ? "(인쇄 " + f.printed_page + "쪽)" : "") + " · " : " ") + f.section;
    lab.append(cb, " " + f.topic, where);
    const info = document.createElement("div");
    info.className = "issue";
    info.textContent = f.issue + " [" + (RV_REL[f.relation] || f.relation) + " · " + f.owner + (f.confidence === "low" ? " · 확실하지 않음" : "") + "]";
    li.append(lab, info);
    if (f.before && f.after) {
      const fx = document.createElement("div");
      fx.className = "fix";
      const del = document.createElement("del"); del.textContent = f.before;
      fx.append(del, " → " + f.after);
      li.append(fx);
    }
    li.append(rvImg(f.image, f.topic, f.quote));
    ul.append(li);
  }
  const pv = rv.preview;
  $("rvPreview").hidden = !pv;
  if (!pv) return;
  const pairs = $("rvPairs");
  pairs.innerHTML = "";
  const byId = Object.fromEntries(rv.findings.map((f) => [f.id, f]));
  for (const p of pv.pairs) {
    const li = document.createElement("li");
    const b = document.createElement("b"); b.textContent = (byId[p.id] ? byId[p.id].topic : p.id) + " · " + p.section;
    const grid = document.createElement("div"); grid.className = "pair";
    for (const [label, src, page] of [["수정 전", p.before, p.before_page], ["수정 후", p.after, p.after_page]]) {
      const cell = document.createElement("div");
      const sm = document.createElement("small"); sm.textContent = label + (page ? " (PDF " + page + "쪽)" : "");
      cell.append(sm, rvImg(src, label));
      grid.append(cell);
    }
    li.append(b, grid);
    pairs.append(li);
  }
  fillList($("rvNotes"), pv.notes, "알림이 없습니다.");
  if (!$("rvVersion").value) {
    const plan = S.plans.find((x) => x.id === rvDoc);
    $("rvVersion").value = (plan ? plan.version : "") + " 설비 검토";
  }
}
// 도구 대조(check): 반영 항목 묶음(1.6 설비 행, 2.2·4.3·4.4 표, 참고)마다 차이를 보이고, 고칠 수 있는 묶음은 고를 수 있다
const RV_CHECK_GROUPS = [["t16", "SW·HW 보유현황 설비 행"], ["tables", "설비 세부내역·사업비 표"], ["none", "참고(도구가 수정하지 않음)"]];
// 양식 판별 한 줄(form_probe.summary): 지금 설정과 읽은 표 수, 더 맞는 설정 추천, 표마다 판정(펼쳐 보기)
function showForm(el, f) {
  el.innerHTML = "";
  if (!f) return;
  const line = document.createElement("div");
  line.textContent = f.text;
  el.append(line);
  if (f.advice) {
    const a = document.createElement("div");
    a.className = "advice"; a.textContent = f.advice;
    el.append(a);
  }
  const d = document.createElement("details");
  const s = document.createElement("summary");
  s.textContent = "표마다 보기";
  const ul = document.createElement("ul");
  for (const x of f.details || []) {
    const li = document.createElement("li");
    li.textContent = x;
    ul.append(li);
  }
  d.append(s, ul);
  el.append(d);
}
function rvShowCheck(chk) {
  showForm($("rvForm"), chk && chk.form);
  const ul = $("rvCheck");
  const keep = new Set([...ul.querySelectorAll("input:checked")].map((c) => c.value));
  const first = !ul.dataset.shown;
  ul.innerHTML = "";
  const items = (chk && chk.items) || [];
  $("rvCheckNote").textContent = chk && chk.note ? chk.note : (items.length ? "" : "기준정보와 다른 곳이 없습니다.");
  for (const [key, label] of RV_CHECK_GROUPS) {
    const rows = items.filter((it) => it.tool_item === key);
    if (!rows.length) continue;
    const li = document.createElement("li");
    const lab = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.value = "chk:" + key; cb.disabled = key === "none";
    cb.checked = key !== "none" && (first ? true : keep.has(cb.value));
    const only = rows.filter((it) => !it.claude).length;
    lab.append(cb, " " + label + " · " + rows.length + "건" + (key === "none" ? "" : ", 도구 대조만 " + only + "건"));
    const sub = document.createElement("ul"); sub.className = "chk";
    for (const it of rows) {
      const row = document.createElement("li");
      if (key !== "none") {
        const tag = document.createElement("span");
        tag.className = it.claude ? "both" : "only"; tag.textContent = it.claude ? "[Claude도 찾음] " : "[도구 대조만] ";
        row.append(tag);
      }
      row.append(it.text);
      sub.append(row);
    }
    li.append(lab, sub);
    ul.append(li);
  }
  ul.dataset.shown = "1";
}
async function rvPoll(withCheck) {
  clearTimeout(rvTimer);
  if (!rvDoc || !$("reviewDlg").open) return;
  const r = await api("/api/review?doc=" + encodeURIComponent(rvDoc) + (withCheck ? "&check=1" : ""), undefined, true);
  if (!r.ok) { $("rvMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
  rvShow(r);
  if (r.job && r.job.state === "running") rvTimer = setTimeout(rvPoll, 1500);
}
function openReview(id) {
  rvDoc = id;
  $("rvList").innerHTML = ""; $("rvVersion").value = ""; $("rvMsg").textContent = ""; $("rvStep").textContent = "";
  $("rvCheck").innerHTML = ""; delete $("rvCheck").dataset.shown; $("rvCheckNote").textContent = "기준정보와 대조하는 중…";
  $("rvForm").innerHTML = "";
  $("rvSends").textContent = office().hangul ? "'찾기 실행'은 사업계획서 PDF(글자와 쪽 그림)를 Claude(이 PC의 Claude Code 구독)로 보냅니다."
    : "'찾기 실행'은 사업계획서의 글과 문서 안 그림을 Claude(이 PC의 Claude Code 구독)로 보냅니다(한글이 없어 PDF 대신).";
  $("reviewDlg").showModal();
  rvPoll(true);
}
async function rvStart(action) {
  const ids = [...$("rvList").querySelectorAll("input:checked"), ...$("rvCheck").querySelectorAll("input:checked")].map((c) => c.value);
  if (action === "preview" && !ids.length) { $("rvMsg").textContent = "수정할 곳을 하나 이상 선택하십시오."; return; }
  if (action === "preview" && !(await flushSave())) { $("rvMsg").textContent = saveFailText(); return; }
  if (action === "analyze" && !(await claudeReady())) return;
  const r = await postJson("/api/review", { doc: rvDoc, action, ids });
  if (!r.ok) { $("rvMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
  rvPoll();
}
$("rvAnalyze").addEventListener("click", () => rvStart("analyze"));
$("rvPreviewBtn").addEventListener("click", () => rvStart("preview"));
$("rvAdopt").addEventListener("click", async () => {
  const r = await postJson("/api/review/adopt", { doc: rvDoc, version: $("rvVersion").value });
  if (!r.ok) { $("rvMsg").textContent = r.offline ? OFFLINE : errorText(r); return; }
  await refreshPlans();
  $("reviewDlg").close();
  setStatus("새 버전으로 등록했습니다: " + r.plan.version);
});
$("rvClose").addEventListener("click", () => { clearTimeout(rvTimer); $("reviewDlg").close(); });

