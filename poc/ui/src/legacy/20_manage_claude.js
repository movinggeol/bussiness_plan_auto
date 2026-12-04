// 관리 창: 변경 기록(누가·어느 창에서 지웠는지, 그 직전으로 되돌리기), 삭제한 설비 복원, 설비 그림을 고객사 폴더로 모으기,
// 기준정보 백업으로 되돌리기.
function manageRow(ul, text, small, label, title, fn) {
  const li = document.createElement("li");
  const sp = document.createElement("span");
  sp.textContent = text;
  if (small) { const sm = document.createElement("small"); sm.textContent = " " + small; sp.append(sm); }
  li.append(sp);
  if (label) {
    const b = document.createElement("button");
    b.textContent = label; b.title = title; b.addEventListener("click", fn);
    li.append(b);
  }
  ul.append(li);
  return li;
}
async function manageAction(action, body, done) {
  if (!(await flushSave())) { $("manageMsg").textContent = saveFailText(); return; }
  const data = await api("/api/manage/" + action, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, true);
  if (!data.ok) { $("manageMsg").textContent = errorText(data); return; }
  for (const key in imgUrl) if (key !== "drawing") delete imgUrl[key];     // 그림 경로가 바뀌었을 수 있어 다시 받는다
  await load(true);
  await openManage();
  $("manageMsg").textContent = done(data);
}
async function openManage() {
  const data = await api("/api/manage", undefined, true);
  $("manageMsg").textContent = data.ok ? "" : errorText(data);
  const removed = $("mgRemoved"), images = $("mgImages"), backups = $("mgBackups"), hist = $("mgHistory");
  removed.innerHTML = ""; images.innerHTML = ""; backups.innerHTML = ""; hist.innerHTML = "";
  if (data.ok) {
    // 변경 기록(history.py): 지우기 전 사본이 남은 작업은 그 직전으로 되돌린다(사본 복원과 같다, 2026-12-03).
    // 그 작업만이 아니라 고객사 전체를 그 시점으로 되돌리므로 단추 이름과 확인 문구에 범위를 적는다(2026-12-04 기능 점검: '되돌리기'라는 이름과
    // "기준정보와 배치"라는 문구만 보고 그 작업 하나만 되돌리는 것으로 알았다. master_edit.BACKUP_FILES)
    const SCOPE = "설비 기준정보, 모든 도면의 배치, 수집 구성, HW 구성도·데이터 집계 포인트의 배치, 고객사 정보";
    const kept = new Set(data.backups.map((b) => b.name));
    for (const h of data.history || []) {
      const text = h.time.slice(5, 16) + " " + h.action + (h.detail ? ": " + h.detail : "");
      if (h.backup && kept.has(h.backup)) manageRow(hist, text, h.who, "이 시점으로 전체 복원", "이 작업 직전으로 전체를 복원합니다", async () => {
        if (await ask(h.time + " " + h.action + "(" + h.who + ") 직전으로 고객사 전체를 복원합니다.\n복원 범위: " + SCOPE
          + ".\n그 뒤에 한 다른 작업도 모두 되돌아갑니다. 현재 상태는 백업으로 남깁니다. 계속하시겠습니까?", { ok: "전체 복원", safe: true }))
          manageAction("restore-backup", { name: h.backup }, () => h.action + " 직전으로 되돌렸습니다.");
      });
      else manageRow(hist, text, h.who);
    }
    if (!(data.history || []).length) manageRow(hist, "기록이 없습니다.");
    for (const r of data.removed) {
      if (r.restorable) manageRow(removed, r.name, r.deleted_at + " 삭제" + (r.manual ? ", 화면에서 추가한 설비" : ""), "복원", "기준정보에 다시 넣습니다",
        () => manageAction("restore-equipment", { trash_id: r.trash_id }, () => '"' + r.name + '" 설비를 복원했습니다. 도면의 표시는 다시 배치해야 합니다.'));
      else manageRow(removed, r.name, "삭제 기록에 값이 없어 화면에서 복원할 수 없습니다(관리자가 기준정보 파일의 삭제 기록을 지운 뒤 다시 만들어야 합니다)");
    }
    if (!data.removed.length) manageRow(removed, "삭제한 설비가 없습니다.");
    if (data.external_images.length) manageRow(images, "고객사 폴더 밖의 이미지 " + data.external_images.length + "개", data.external_images.join(", "),
      "고객사 폴더로 모으기", "images 폴더로 복사합니다",
      () => manageAction("collect-images", {}, (d) => "이미지 " + d.copied.length + "개를 모았습니다." + (d.missing.length ? " 원본을 찾지 못한 설비: " + d.missing.join(", ") : "")));
    else manageRow(images, "모든 설비 이미지가 고객사 폴더 안에 있습니다.");
    for (const b of data.backups) manageRow(backups, b.time, b.reason + " 전" + (b.who ? ", " + b.who : ""), "전체 복원", "이 시점으로 전체를 복원합니다", async () => {
      if (await ask(b.time + " (" + b.reason + " 전)으로 고객사 전체를 복원합니다.\n복원 범위: " + SCOPE
        + ".\n현재 상태도 백업으로 남깁니다. 계속하시겠습니까?", { ok: "전체 복원", safe: true }))
        manageAction("restore-backup", { name: b.name }, () => b.time + "의 상태로 복원했습니다.");
    });
    if (!data.backups.length) manageRow(backups, "백업이 없습니다.");
  }
  if (!$("manageDlg").open) $("manageDlg").showModal();
}
$("manageBtn").addEventListener("click", openManage);
$("exitBtn").addEventListener("click", exitProgram);
$("manageClose").addEventListener("click", () => $("manageDlg").close());

// Claude 로그인 확인(2026-12-01 사용자 요청: 실행 파일을 쓰는 동료는 VS Code·터미널을 쓰지 않는다. plan_review.auth_status).
// Claude 기능을 누를 때 묻고, 로그인이 없거나 warn_days 안에 끝나면 로그인 창을 띄운다. 확인하지 못하면 그대로 실행해 그 오류를 보인다.
// 돌려주는 값: 실행해도 되면 true. 로그인을 마치면 창이 저절로 닫히고 누른 기능이 이어서 실행된다
let clDone = null, clTimer = 0;
const clSoon = (s) => s.logged_in && s.days_left !== null && s.days_left <= s.warn_days;
function clClosed(go) {
  clearInterval(clTimer); clTimer = 0;
  const f = clDone; clDone = null;
  if ($("claudeDlg").open) $("claudeDlg").close();
  if (f) f(go);
}
async function claudeReady() {
  const s = await api("/api/claude", undefined, true);
  if (!s.ok || s.backend !== "cli" || s.logged_in === null || (s.logged_in && !clSoon(s))) return true;
  const end = new Date(s.ends);
  $("clText").textContent = !s.installed ? "이 PC에 Claude Code가 없습니다. PowerShell에 아래 명령을 붙여 넣어 설치한 뒤 '로그인'을 누르십시오."
    : clSoon(s) ? "Claude 로그인이 " + (end.getMonth() + 1) + "월 " + end.getDate() + "일에 끝납니다(" + Math.max(0, Math.floor(s.days_left))
      + "일 남음). 지금 다시 로그인하면 작업 중에 끊기지 않습니다."
    : "Claude에 로그인되어 있지 않습니다. '로그인'을 누른 뒤 브라우저에서 자기 계정을 승인하십시오.";
  $("clInstall").hidden = s.installed;
  $("clCmd").textContent = s.install_cmd || "";
  $("clRun").hidden = !clSoon(s);
  $("clMsg").textContent = "";
  $("claudeDlg").showModal();
  return new Promise((res) => { clDone = res; });
}
$("clLogin").addEventListener("click", async () => {
  const r = await api("/api/claude/login", { method: "POST" }, true);
  if (!r.ok) { $("clMsg").textContent = errorText(r); return; }
  $("clMsg").textContent = "열린 창과 브라우저에서 로그인을 마치십시오. 마치면 이 창이 닫히고 이어서 실행합니다.";
  clearInterval(clTimer);
  clTimer = setInterval(async () => {
    const s = await api("/api/claude", undefined, true);
    if (s.ok && s.logged_in && !clSoon(s)) clClosed(true);
  }, 3000);
});
$("clCopy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("clCmd").textContent); $("clMsg").textContent = "명령을 복사했습니다."; }
  catch { $("clMsg").textContent = "복사하지 못했습니다. 명령을 직접 선택해 복사하십시오."; }
});
$("clRun").addEventListener("click", () => clClosed(true));
$("clClose").addEventListener("click", () => clClosed(false));
// Esc 로 닫은 경우. close 이벤트는 늦게 오므로, 닫은 직후 다시 연 창이면(open) 앞의 닫기에서 온 것이라 무시한다
$("claudeDlg").addEventListener("close", () => { if (clDone && !$("claudeDlg").open) clClosed(false); });

// 견적서 창: 올리기, 읽을 시트, 목록에서 빼기, 견적서로 기준정보 다시 만들기(바뀔 내용을 먼저 보이고 '적용'으로 저장). docs/web_only.md 4장
function quoteReset() { $("qtHead").hidden = $("qtPreview").hidden = true; $("qtApply").disabled = true; }
async function loadQuotes() {
  const r = await api("/api/quotes", undefined, true), ul = $("qtList");
  ul.innerHTML = "";
  if (!r.ok) { $("qtMsg").textContent = errorText(r); return; }
  if (!r.quotes.length) emptyRow(ul, "등록한 견적서가 없습니다.");
  for (const q of r.quotes) {
    const li = rowItem(ul, false, q.file, q.error || "시트 " + q.sheet + " · 품목 " + q.items + "개 · " + q.modified);
    rowActs(li, [["제외", "목록에서 제외합니다(파일은 유지)", async () => {
      if (!await ask('"' + q.file + '" 견적서를 목록에서 제외합니다. 기준정보는 다시 만들 때 바뀝니다. 계속하시겠습니까?')) return;
      const x = await postJson("/api/quotes/" + encodeURIComponent(q.file) + "/remove");
      $("qtMsg").textContent = x.ok ? "목록에서 제외했습니다." : errorText(x);
      quoteReset(); loadQuotes();
    }]]);
    if (q.sheets.length > 1) {                    // 같은 양식의 시트가 여럿(비교견적 등)이면 읽을 시트를 고른다
      const sel = document.createElement("select");
      sel.title = "읽을 시트";
      for (const s of q.sheets) sel.add(new Option(s.sheet + " (" + s.items + "개)", s.sheet));
      sel.value = q.sheet;
      sel.addEventListener("change", async () => {
        const x = await postJson("/api/quotes/" + encodeURIComponent(q.file) + "/sheet", { sheet: sel.value });
        $("qtMsg").textContent = x.ok ? "읽을 시트를 바꿨습니다." : errorText(x);
        quoteReset(); loadQuotes();
      });
      li.querySelector(".acts").prepend(sel);
    }
  }
}
async function uploadQuote(f, replace) {
  const big = tooBig(f);
  if (big) { $("qtMsg").textContent = big; return; }
  $("qtMsg").textContent = "업로드하는 중입니다.";
  const r = await api("/api/quotes", { method: "POST", body: f,
    headers: { "X-Filename": encodeURIComponent(f.name), "X-Replace": replace ? "1" : "0" } }, true);
  if (!r.ok && r.exists && !replace) {
    if (await ask(errorText(r) + ". 바꿔 쓰시겠습니까? 이전 파일은 백업에 남깁니다.")) return uploadQuote(f, true);
    $("qtMsg").textContent = "";
    return;
  }
  $("qtMsg").textContent = r.ok ? "업로드했습니다. '기준정보 다시 만들기'로 반영하십시오." : errorText(r);
  quoteReset(); loadQuotes();
}
$("qtBtn").addEventListener("click", () => {
  $("qtMsg").textContent = ""; quoteReset();
  $("quoteDlg").showModal();
  loadQuotes();
});
$("qtFile").addEventListener("change", () => { const f = $("qtFile").files[0]; $("qtFile").value = ""; if (f) uploadQuote(f, false); });
$("qtCheck").addEventListener("click", async () => {
  quoteReset();
  $("qtMsg").textContent = "견적서와 설비규격을 읽는 중입니다.";
  const r = await postJson("/api/master/rebuild", { apply: false });
  if (!r.ok) { $("qtMsg").textContent = errorText(r); return; }
  $("qtMsg").textContent = "";
  const lines = r.changes.concat(r.notes);
  if (r.dropped) lines.push("다시 만든 기준정보에 없는 설비의 도면 표시 " + r.dropped + "개를 삭제합니다.");
  $("qtHead").textContent = r.changes.length ? "바뀔 내용 " + r.changes.length + "건" : "바뀔 내용";
  fillList($("qtPreview"), r.changes.length ? lines : ["바뀌는 것이 없습니다."].concat(r.notes), "");
  $("qtHead").hidden = $("qtPreview").hidden = false;
  $("qtApply").disabled = !r.changes.length;
});
$("qtApply").addEventListener("click", async () => {
  if (!(await flushSave())) { $("qtMsg").textContent = saveFailText(); return; }
  $("qtApply").disabled = true;
  const r = await postJson("/api/master/rebuild", { apply: true });
  if (!r.ok) { $("qtMsg").textContent = errorText(r); $("qtApply").disabled = false; return; }   // 다시 누를 수 있게 둔다(2026-12-02 전사 점검)
  quoteReset();
  await load(false);
  $("qtMsg").textContent = r.applied ? "기준정보를 다시 만들었습니다. 이전 상태는 백업에 남겼습니다." : "바뀌는 것이 없습니다.";
  if (r.applied) setStatus("견적서로 기준정보를 다시 만들었습니다");
});
$("qtClose").addEventListener("click", () => $("quoteDlg").close());

