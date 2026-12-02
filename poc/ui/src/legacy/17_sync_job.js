// 사업계획서 반영: 서버가 따로 실행하고(PDF 는 1~2분), 화면은 1초마다 진행 상태를 묻는다.
let syncTimer = null;
let syncRan = false;         // 이 화면에서 반영을 실행했고 끝난 뒤의 다시 읽기가 남았다
function fileLink(label, name, download) {
  const a = document.createElement("a");
  a.className = "btn";
  a.textContent = label;
  a.href = viewUrl("/out/" + encodeURIComponent(name) + (download ? "?download=1" : ""));
  if (!download) a.target = "_blank";
  return a;
}
function fillList(ul, list, empty) {
  ul.innerHTML = "";
  for (const text of list.length ? list : [empty]) {
    const li = document.createElement("li");
    li.textContent = text;
    ul.append(li);
  }
}
const NO_PLAN = "등록한 사업계획서가 없습니다. 왼쪽 '사업계획서'에서 등록하십시오.";
// 진행률 막대: anchor 바로 뒤에 두고 실행 중일 때만 보인다(job.pct 는 서버가 어림한 %, 끝나기 전에는 95% 까지)
function showProgress(anchor, job) {
  if (!anchor) return;
  let bar = anchor.nextElementSibling;
  if (!bar || !bar.classList.contains("prog")) {
    bar = document.createElement("div");
    bar.className = "prog";
    bar.innerHTML = '<span class="track"><i></i></span><b></b>';
    anchor.after(bar);
  }
  const on = !!job && job.state === "running" && job.pct != null;
  bar.hidden = !on;
  if (on) { bar.querySelector("i").style.width = job.pct + "%"; bar.querySelector("b").textContent = job.pct + "%"; }
}
function showSync(st) {
  const running = st.state === "running";
  showProgress($("syncStep"), st);
  $("syncRun").disabled = running || readyPlans().length === 0;
  $("syncStep").textContent = running ? "실행 중: " + st.step : "";
  // 사업계획서가 없을 때의 안내는 지우지 않는다(창을 연 직후의 상태 조회가 지워, 꺼진 실행 단추만 보였다, 2026-11-25)
  $("syncMsg").textContent = st.state === "error" ? "실패했습니다. " + st.error : readyPlans().length ? "" : NO_PLAN;
  $("syncResult").hidden = st.state !== "done";
  if (st.state !== "done") return;
  const r = st.result, files = $("syncFiles");
  let when = $("syncWhen");                          // 어느 문서를 언제 반영한 결과인지(창을 다시 열어도 앞의 결과가 그대로 보인다)
  if (!when) {
    when = document.createElement("p");
    when.id = "syncWhen"; when.className = "sub";
    $("syncResult").prepend(when);
  }
  when.textContent = r.version ? r.version + " · " + r.at + " 반영 결과" : "";
  files.innerHTML = "";
  files.append(fileLink("결과 문서 다운로드", r.files.hwpx, true));
  if (r.files.pdf) files.append(fileLink("PDF 열기", r.files.pdf, false));
  if (r.files.change_table) files.append(fileLink("대비표 초안 다운로드", r.files.change_table, true));
  files.append(fileLink("변경 내역 다운로드", r.files.report, true));
  nasShow(r);
  const body = $("syncBudget").tBodies[0];
  body.innerHTML = "";
  for (const b of r.budget || []) {
    const tr = body.insertRow();
    tr.className = b.before === b.after ? "" : "chg";      // 바뀐 항목은 굵게
    for (const v of [b.item, b.before || "-", b.after || "-"]) tr.insertCell().textContent = v;
  }
  if (!body.rows.length) body.insertRow().insertCell().textContent = "문서에서 사업비 표를 찾지 못했습니다.";
  $("syncCount").textContent = "변경 " + r.changes.length + "건";
  fillList($("syncChanges"), r.changes, "바뀐 곳이 없습니다.");
  fillList($("syncNotes"), r.notes, "알림이 없습니다.");
}
// 결과물 저장(docs/nas_store.md): 반영이 끝나면 고른 분류의 파일 목록(NAS 에 넣을 곳과 처리)을 보이고, 고른 파일을
// "NAS 에 저장"(업체 폴더의 분류별 위치) 또는 "이 PC 에 내려받기"(하나는 브라우저 내려받기, 여럿은 고른 폴더)로 받는다.
// 고른 분류는 이 PC 에 기억한다. 같은 결과·같은 분류의 목록은 다시 묻지 않는다(진행 상태를 물을 때마다 showSync 가 부른다).
const NAS_KEY = "bpa.nasCats", NAS_ACT = { copy: "NAS: 새로 넣음", rename: "NAS: 새 이름으로 넣음", skip: "NAS: 이미 있음" };
let nasResult = null, nasKey = "", nasPlan = null;
function nasCats() { return [...$("nasCats").querySelectorAll("input:checked")].map((c) => c.value); }
function nasPicks() { return [...$("nasList").querySelectorAll("input:checked")].map((c) => Number(c.value)); }
try {
  const saved = JSON.parse(localStorage.getItem(NAS_KEY) || "[]");
  for (const c of $("nasCats").querySelectorAll("input")) c.checked = saved.includes(c.value);
} catch (e) { /* 기억이 없으면 고르지 않은 채로 둔다 */ }
function nasButtons() {
  const n = nasPicks().length;
  $("nasPut").disabled = !nasPlan || !nasPlan.nas_ok || !n;
  $("nasPc").disabled = !nasPlan || !n;
}
async function nasPaths() {
  const s = await api("/api/nas/settings", undefined, true);
  if (s.ok) $("nasRoot").value = s.root;
}
// 글자를 클립보드에 넣는다. 보안 연결이 아니어서 clipboard 를 쓸 수 없으면 보이지 않는 칸을 골라 복사한다(열린 창 안에 둔다:
// 모달 창 밖의 요소는 고를 수 없다). 넣었으면 true.
async function copyText(text, near) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* 아래 방법으로 */ }
  const ta = document.createElement("textarea");
  ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
  ((near && near.closest("dialog")) || document.body).append(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  ta.remove();
  return ok;
}
async function nasShow(r, keepMsg) {
  nasResult = r;
  const cats = nasCats(), key = r.files.hwpx + "|" + r.at + "|" + cats.join(",");
  $("nasBox").hidden = !cats.length;
  if (!cats.length || key === nasKey) return;
  nasKey = key; nasPlan = null;
  nasButtons();
  if (!keepMsg) { $("nasMsg").textContent = ""; $("nasMsgCopy").hidden = true; }
  $("nasFolder").textContent = "저장할 목록을 만드는 중입니다.";
  fillList($("nasList"), [], "");
  const p = await api("/api/nas/plan", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cats, result: r.files.hwpx }) }, true);
  if (key !== nasKey) return;                          // 그사이 분류를 바꿨으면 늦게 온 결과는 버린다
  if (!p.ok) { $("nasFolder").textContent = errorText(p); return; }
  $("nasFolder").textContent = p.nas_ok ? "NAS에 저장할 곳: " + p.folder : p.nas_error;
  const ul = $("nasList");
  ul.innerHTML = "";
  for (const it of p.items) {
    const li = document.createElement("li"), lab = document.createElement("label"), cb = document.createElement("input");
    li.className = it.action || "nonas";
    cb.type = "checkbox"; cb.value = it.id; cb.checked = true;
    lab.append(cb, it.cat_label + " · " + it.rel + (it.action ? " (" + NAS_ACT[it.action] + ")" : ""));
    if (it.note) li.title = it.note;
    li.append(lab);
    ul.append(li);
  }
  if (!p.items.length) fillList(ul, [], "저장할 파일이 없습니다.");
  nasPlan = p;
  nasButtons();
}
$("nasList").addEventListener("change", nasButtons);
$("nasCats").addEventListener("change", () => {
  try { localStorage.setItem(NAS_KEY, JSON.stringify(nasCats())); } catch (e) { /* 기억하지 못해도 이번에는 고른 대로 한다 */ }
  if (nasResult && !$("syncResult").hidden) nasShow(nasResult);
});
// NAS 에 저장: 저장한 곳(넣은 파일이 든 폴더의 공통 경로)을 보이고 그 경로를 복사할 수 있게 한다(2026-11-30 사용자 요청)
async function nasSave() {
  if (!nasPlan) return;
  const picks = nasPicks();
  $("nasPut").disabled = $("nasPc").disabled = true;
  $("nasMsgCopy").hidden = true;
  $("nasMsg").textContent = "저장하는 중입니다.";
  const r = await api("/api/nas/put", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: nasPlan.id, picks, target: "nas" }) }, true);
  if (!r.copied || !r.copied.length && !r.skipped.length) { $("nasMsg").textContent = errorText(r); nasButtons(); return; }
  const where = r.folder || nasPlan.folder;
  $("nasMsg").textContent = where + (r.copied.length ? " 에 저장했습니다." : " 에 같은 파일이 있어 저장하지 않았습니다.")
    + (r.copied.length && r.skipped.length ? " " + r.skipped.length + "개는 같은 파일이 있어 건너뛰었습니다." : "")
    + (r.errors.length ? " 실패: " + r.errors.join(" ") : "");
  $("nasMsgCopy").dataset.path = where;
  $("nasMsgCopy").hidden = false;
  nasKey = ""; nasShow(nasResult, true);               // NAS 에 넣은 뒤에는 목록(이미 있음)을 다시 만든다
}
// 이 PC 에 내려받기(2026-11-30 사용자 요청·결정). 하나면 브라우저 내려받기로 받아 최근 다운로드 기록에 나오게 하고 결과 문장은
// 보이지 않는다. 여럿이면 zip 으로 묶지 않고 폴더 선택 창(showDirectoryPicker, Chrome·Edge, 처음엔 다운로드 폴더)에서 고른 곳에
// <업체명>_결과물_<날짜>\<분류 폴더>\<파일> 로 쓰고 "<고른 폴더>\<만든 폴더> 에 저장했습니다"를 보인다(브라우저는 전체 경로를 알려 주지 않는다).
// 같은 이름의 폴더가 있으면 "이름 (2)"로 새로 만든다(있던 파일을 덮어쓰지 않는다).
async function nasFetchFile(file, dest) {
  let r;
  try {
    r = await fetch("/api/nas/download", { method: "POST", headers: viewHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ id: nasPlan.id, file, dest }) });
  } catch (e) { r = null; }
  const cd = r && r.ok ? r.headers.get("Content-Disposition") || "" : "";
  if (cd.startsWith("attachment")) {
    const m = /filename\*=UTF-8''([^;]+)/.exec(cd);
    return { name: m ? decodeURIComponent(m[1]) : "결과물", blob: await r.blob() };
  }
  let msg = "다운로드하지 못했습니다. 서버가 실행 중인지 확인하십시오.";
  try { if (r) msg = errorText(await r.json()); } catch (e) { /* 위 문장을 쓴다 */ }
  throw new Error(msg);
}
async function nasNewFolder(dir, name) {
  for (let n = 1; n < 100; n++) {
    const tryName = n === 1 ? name : name + " (" + n + ")";
    try { await dir.getDirectoryHandle(tryName); } catch (e) {
      if (e.name === "NotFoundError") return dir.getDirectoryHandle(tryName, { create: true });
      if (e.name !== "TypeMismatchError") throw e;     // 같은 이름의 파일이 있으면 다음 이름으로
    }
  }
  throw new Error("새 폴더 이름을 정하지 못했습니다: " + name);
}
async function nasWriteFile(top, path, blob) {
  const parts = path.split("/");
  let d = top;
  for (const part of parts.slice(0, -1)) d = await d.getDirectoryHandle(part, { create: true });
  const w = await (await d.getFileHandle(parts[parts.length - 1], { create: true })).createWritable();
  await w.write(blob);
  await w.close();
}
async function nasDownload() {
  if (!nasPlan) return;
  const picks = nasPicks(), many = picks.length > 1;
  let dir = null;
  if (many) {
    if (!window.showDirectoryPicker) {
      $("nasMsg").textContent = "이 브라우저는 폴더 다운로드를 지원하지 않습니다. Chrome이나 Edge로 여십시오.";
      return;
    }
    try {                                                // 누른 직후에 불러야 창이 뜬다(서버에 묻기 전에)
      dir = await window.showDirectoryPicker({ id: "bpaResult", mode: "readwrite", startIn: "downloads" });
    } catch (e) {
      $("nasMsg").textContent = e.name === "AbortError" ? "" : "폴더를 열지 못했습니다: " + e.message;
      return;
    }
  }
  $("nasPut").disabled = $("nasPc").disabled = true;
  $("nasMsgCopy").hidden = true;
  $("nasMsg").textContent = "다운로드하는 중입니다.";
  try {
    if (!many) {
      const f = await nasFetchFile(picks[0]);
      const href = URL.createObjectURL(f.blob), a = document.createElement("a");
      a.href = href; a.download = f.name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(href), 60000);
      $("nasMsg").textContent = "";
      return;
    }
    const list = await api("/api/nas/pcfiles", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: nasPlan.id, picks }) }, true);
    if (!list.ok) throw new Error(errorText(list));
    const top = await nasNewFolder(dir, list.folder), errors = [...list.errors];
    let done = 0;
    for (const it of list.files) {
      $("nasMsg").textContent = "다운로드하는 중입니다(" + (done + 1) + "/" + list.files.length + ").";
      try {
        const f = await nasFetchFile(it.id, top.name + "/" + it.path);
        await nasWriteFile(top, it.path, f.blob);
        done++;
      } catch (e) { errors.push(it.path + ": " + e.message); }
    }
    $("nasMsg").textContent = (done ? dir.name + "\\" + top.name + " 에 저장했습니다." : "저장하지 못했습니다.")
      + (errors.length ? " 실패: " + errors.join(" ") : "");
  } catch (e) {
    $("nasMsg").textContent = e.message;
  } finally {
    nasButtons();
  }
}
$("nasPut").addEventListener("click", nasSave);
$("nasPc").addEventListener("click", nasDownload);
$("nasMsgCopy").addEventListener("click", async () => {
  const ok = await copyText($("nasMsgCopy").dataset.path || "", $("nasMsgCopy"));
  $("nasMsgCopy").textContent = ok ? "복사했습니다" : "복사하지 못했습니다";
  setTimeout(() => { $("nasMsgCopy").textContent = "경로 복사"; }, 2000);
});
$("nasPathCopy").addEventListener("click", async () => {
  const ok = await copyText($("nasRoot").value.trim(), $("nasPathCopy"));
  $("nasPathMsg").textContent = ok ? "복사했습니다." : "복사하지 못했습니다. 경로 칸에서 직접 복사하십시오.";
});
$("nasPathSave").addEventListener("click", async () => {
  $("nasPathMsg").textContent = "";
  const r = await api("/api/nas/settings", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ root: $("nasRoot").value }) }, true);
  if (!r.ok) { $("nasPathMsg").textContent = errorText(r); return; }
  $("nasRoot").value = r.root;
  $("nasPathMsg").textContent = "저장했습니다.";
  if (nasResult && !$("syncResult").hidden) { nasKey = ""; nasShow(nasResult); }
});
$("syncBtn").addEventListener("click", () => { $("nasPathMsg").textContent = ""; nasPaths(); });
async function pollSync() {
  clearTimeout(syncTimer);
  const st = await api("/api/sync", undefined, true);
  if (!st.ok) { $("syncMsg").textContent = errorText(st); $("syncRun").disabled = false; return; }
  showSync(st);
  // 이 화면에서 실행한 반영은 창을 닫아도 끝날 때까지 묻는다. 창이 열려 있을 때만 물어, 실행 중에 창을 닫으면 끝난 뒤의 다시 읽기가
  // 창을 다시 열 때까지 일어나지 않았다(2026-12-02 전사 점검)
  if (st.state === "running" && ($("syncDlg").open || syncRan)) syncTimer = setTimeout(pollSync, 1000);
  // 반영이 기준정보를 바꿀 수 있어(양식 초안의 그림 자동 채우기) 끝나면 설비 목록과 그림을 한 번 다시 읽는다
  else if (st.state !== "running" && syncRan) {
    syncRan = false;
    await load(false);
    if (!$("syncDlg").open) setStatus(st.state === "done" ? "사업계획서 반영을 마쳤습니다" : "사업계획서 반영이 실패했습니다", st.state !== "done");
  }
}
