// ===== 화면 개편(2026-11-25): 한눈 요약 =====
// 여기부터는 덧붙인 코드다. 위의 함수와 동작은 고치지 않는다. 이미 그려진 목록(설비 표, 검증 결과, 반영 결과)과 상태(S, board)를 읽어
// 요약 줄, 검증 결과의 종류별 건수, 사업계획서 반영 창의 단계와 결과 요약을 만든다. 목록이 다시 그려질 때마다 다시 읽는다(MutationObserver).
(() => {
  const safe = (fn) => () => { try { fn(); } catch (e) { console.error("화면 요약을 만들지 못했습니다", e); } };
  const watch = (ids, fn) => { const mo = new MutationObserver(fn); for (const id of ids) mo.observe($(id), { childList: true }); };
  const sum = (list, f) => list.reduce((n, e) => n + f(e), 0);

  // 화면 개편(2026-11-25): 검증 결과를 종류별로 모으고 건수를 보인다. 종류는 서버가 붙이는 머리말로 나눈다(layout_server.state 의 checks)
  const CATS = [["err", "오류"], ["place", "배치 수량"], ["col", "데이터 수집 구성"], ["miss", "빠진 것"], ["master", "기준정보"], ["draw", "도면"], ["etc", "그 밖"]];
  function catOf(text) {
    if (/\((신규|기존)\): 설비 표는 \d+대인데 설치 위치도에는 \d+대입니다/.test(text)) return "place";
    if (text.startsWith("데이터 수집 구성: ")) return "col";
    if (text.startsWith("빠진 것: ")) return "miss";
    if (text.startsWith("기준정보: ")) return "master";
    if (/^도면( 그림)?이 없습니다/.test(text)) return "draw";
    return "etc";
  }
  const FOLD = "bpa.checkFold";
  let checkOnly = "", checkErr = false, catsSig = "";
  function setCheckFold(on, keep) {
    $("infoBox").classList.toggle("cfold", on);
    $("checkFold").textContent = on ? "펴기" : "접기";
    $("checkFold").setAttribute("aria-expanded", String(!on));
    if (!keep) try { localStorage.setItem(FOLD, on ? "1" : "0"); } catch (e) { /* 기억하지 못해도 화면은 그대로 쓴다 */ }
  }
  const checkUpdate = safe(() => {
    const ul = $("checks"), items = [...ul.querySelectorAll("li.err")];
    // 요청을 처리하지 못해 보인 목록(showChecks 의 isError)은 상태 글자가 오류로 바뀐 직후에 그려진다
    checkErr = items.length > 0 && $("status").classList.contains("bad");
    const count = {};
    for (const li of items) { const c = checkErr ? "err" : catOf(li.textContent); li.dataset.cat = c; count[c] = (count[c] || 0) + 1; }
    if (!count[checkOnly]) checkOnly = "";
    const seen = new Set();
    for (const li of items) {
      const c = li.dataset.cat;
      li.style.order = CATS.findIndex((x) => x[0] === c);            // 같은 종류끼리 모아 보인다(목록의 순서는 그대로 둔다)
      li.classList.toggle("gfirst", !seen.has(c));
      li.classList.toggle("cOff", !!checkOnly && c !== checkOnly);
      seen.add(c);
    }
    const badge = $("checkBadge"), ok = !items.length && !!ul.querySelector("li.ok");
    badge.hidden = !items.length && !ok;
    badge.textContent = items.length ? items.length + "건" : "이상 없음";
    badge.className = "badge" + (checkErr ? " bad" : ok ? " ok" : "");
    const sig = JSON.stringify([count, checkOnly]);
    if (sig !== catsSig) {
      catsSig = sig;
      const box = $("checkCats");
      box.innerHTML = "";
      for (const [key, label] of CATS) {
        if (!count[key]) continue;
        const b = document.createElement("button"), dot = document.createElement("i"), n = document.createElement("b");
        b.type = "button"; b.dataset.cat = key; b.title = "이 종류만 보거나 모두 봅니다";
        b.setAttribute("aria-pressed", String(checkOnly === key));
        n.textContent = count[key];
        b.append(dot, label + " ", n);
        b.addEventListener("click", () => {               // 접혀 있으면 펴서 그 종류만 보이고, 펴져 있으면 그 종류만 보기를 켜고 끈다
          const folded = $("infoBox").classList.contains("cfold");
          checkOnly = !folded && checkOnly === key ? "" : key;
          if (folded) setCheckFold(false);
          checkUpdate();
        });
        box.append(b);
      }
      box.hidden = !items.length;
    }
    if (checkErr && $("checkPop").hidden) openCheckPop();             // 처리하지 못한 오류는 스스로 연다
    sumUpdate();
  });
  $("checkFold").addEventListener("click", () => setCheckFold(!$("infoBox").classList.contains("cfold")));
  // 처음에는 접어 둔다(건수와 종류별 건수는 늘 보인다). 펴거나 접은 것은 이 브라우저에 기억한다
  let foldSavedValue = null;
  try { foldSavedValue = localStorage.getItem(FOLD); } catch (e) { /* 기억이 없으면 접은 채로 시작한다 */ }
  setCheckFold(foldSavedValue !== "0", true);

  // 화면 개편(2026-11-25): 요약 줄(고객사, 설비, 도면 배치, 수집 그룹, 사업계획서, 확인 필요). 값이 없는 칸은 감춘다
  function setStat(id, value, detail, st) {
    const n = $(id), d = n.querySelector(".d");
    n.hidden = value == null;
    if (value == null) return n;
    n.querySelector(".v").textContent = value;
    if (d) d.textContent = detail || "";
    if (st) n.dataset.st = st; else delete n.dataset.st;
    return n;
  }
  const sumUpdate = safe(() => {
    const has = !!S && !document.body.classList.contains("empty");
    $("sumCo").hidden = !has;
    if (!has) { for (const id of ["sumEq", "sumCheck"]) $(id).hidden = true; $("eqCount").textContent = ""; return; }
    $("sumName").textContent = S.company || "";
    $("sumBiz").textContent = S.business || "";
    const hw = S.equipment.filter((e) => !e.nw), nw = S.equipment.length - hw.length;
    setStat("sumEq", hw.length + "종", "신규 " + sum(hw, (e) => e.qty_new) + "대 · 기존 " + sum(hw, (e) => e.qty_existing) + "대", hw.length ? "" : "off");
    $("eqCount").textContent = S.equipment.length ? hw.length + "종" + (nw ? " · N/W " + nw + "종" : "") : "";
    // 도면 배치: 도면에 놓는 설비(범례에 넣은 설비)의 놓은 수/수량. 수량은 모든 도면을 합쳐 본다(placedCount)
    const can = S.equipment.filter((e) => e.in_legend);
    const want = sum(can, (e) => e.qty_new + e.qty_existing), got = sum(can, (e) => placedCount(e.id, "new") + placedCount(e.id, "existing"));
    // 왼쪽 '결과물'의 설치 위치도·집계 포인트 줄에 놓은 수/수량과 막대를 보인다(2026-11-30: 위쪽 요약 줄의 '도면 배치'를 옮김)
    for (const li of document.querySelectorAll('#figList li[data-view="layout"]')) {
      let pl = li.querySelector(".pl");
      if (!pl) { pl = document.createElement("span"); pl.className = "pl"; pl.innerHTML = '<span class="t"></span><span class="bar"><i></i></span>'; li.append(pl); }
      pl.hidden = !(want || got);
      pl.dataset.st = got === want ? "ok" : "warn";
      pl.querySelector(".t").textContent = "배치 " + got + "/" + want;
      pl.querySelector(".bar i").style.width = (want ? Math.min(100, Math.round(100 * got / want)) : 100) + "%";
      pl.title = got === want ? "수량을 모두 배치했습니다" : "배치할 수량이 " + (want - got) + "대 남았습니다";
    }
    const shown = $("checks").children.length, errs = $("checks").querySelectorAll("li.err").length;
    setStat("sumCheck", shown ? (errs ? errs + "건" : "없음") : null, "", errs ? (checkErr ? "bad" : "warn") : "ok");
    // 설비 표의 놓기 표: 수량이 없는 표, 모두 놓은 표, 놓을 수량이 남은 표를 구분한다(글자는 그대로 둔다)
    for (const c of $("eqList").querySelectorAll(".chip")) {
      const m = /(\d+)\/(\d+)$/.exec(c.textContent);
      if (!m) continue;
      c.classList.toggle("zero", +m[2] === 0);
      c.classList.toggle("full", +m[2] > 0 && +m[1] >= +m[2]);
      c.classList.toggle("todo", +m[1] < +m[2]);
    }
  });
  // 검증 결과 창(2026-11-26 사용자 요청: 기본으로 보이지 않고 머리 줄의 "확인 필요"로 연다): 그 단추 바로 아래에 띄운다
  function openCheckPop() {
    const pop = $("checkPop"), b = $("sumCheck");
    pop.hidden = false;
    const r = (b.hidden ? $("syncBtn") : b).getBoundingClientRect(), w = pop.offsetWidth;
    pop.style.left = Math.max(12, Math.min(innerWidth - w - 12, r.left)) + "px";
    pop.style.top = r.bottom + 6 + "px";
    b.setAttribute("aria-expanded", "true");
  }
  function closeCheckPop() { $("checkPop").hidden = true; $("sumCheck").setAttribute("aria-expanded", "false"); }
  $("sumCheck").addEventListener("click", () => { if ($("checkPop").hidden) openCheckPop(); else closeCheckPop(); });
  $("checkClose").addEventListener("click", closeCheckPop);
  document.addEventListener("pointerdown", (ev) => { if (!$("checkPop").hidden && !ev.target.closest("#checkPop, #sumCheck")) closeCheckPop(); }, true);
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !$("checkPop").hidden) closeCheckPop(); });
  watch(["eqList", "coList", "planList", "drList", "hwList"], sumUpdate);
  watch(["checks"], checkUpdate);

  // 화면 개편(2026-11-25): 저장 상태 점(저장 중, 저장됨). 글자는 setStatus 가 넣은 그대로 둔다
  const st = $("status");
  new MutationObserver(safe(() => {
    const t = st.textContent, v = st.classList.contains("bad") ? "" : /…$/.test(t) ? "busy" : /(저장됨|했습니다|불러옴)$/.test(t) ? "ok" : "";
    if ((st.dataset.st || "") !== v) st.dataset.st = v;
  })).observe(st, { childList: true, attributes: true, attributeFilter: ["class"] });

  // 화면 개편(2026-11-25): 사업계획서 반영 창의 단계 요약(문서와 양식, 반영 항목, 선택 사항, 결과)과 결과 요약, 알림 나누기
  const NEED = "[확인 필요]";
  let applied = null;                                 // 서버가 알려 준 반영한 항목(결과가 그려질 때 한 번 묻는다)
  const listOf = (id, empty) => { const li = [...$(id).children]; return li.length === 1 && li[0].textContent === empty ? [] : li; };
  const setTile = (id, n, unit, state) => {
    const t = $(id), b = t.querySelector("b"), u = document.createElement("span");
    t.hidden = n == null;
    b.textContent = n == null ? "" : n;
    u.textContent = unit;
    b.append(u);
    if (state) t.dataset.st = state; else delete t.dataset.st;
  };
  const syncUpdate = safe(() => {
    const dlg = $("syncDlg"), running = $("syncStep").textContent.startsWith("실행 중"), done = !$("syncResult").hidden;
    const failed = $("syncMsg").textContent.startsWith("실패했습니다");
    const state = running ? "run" : done ? "done" : failed ? "fail" : "ready";
    if (dlg.dataset.sync !== state) dlg.dataset.sync = state;
    const doc = $("syncDoc"), opt = doc.options[doc.selectedIndex];
    $("stepV1").textContent = opt ? opt.textContent : "등록한 사업계획서 없음";
    const boxes = [...$("syncItems").querySelectorAll("input[type=checkbox]")], picked = boxes.filter((c) => c.checked).length;
    const loading = !!opt && !boxes.length && !$("syncMsg").textContent;
    $("syncItems").classList.toggle("loading", loading);
    $("stepV2").textContent = boxes.length ? picked + "개 선택(전체 " + boxes.length + "개)" : loading ? "읽는 중" : "";
    const extra = [$("syncPdf").checked ? "PDF" : "", $("syncCt").checked ? "수정전후 대비표" : "", nasCats().length ? "결과물 저장" : ""].filter(Boolean);
    $("stepV3").textContent = extra.length ? extra.join(", ") : "선택 안 함";
    $("syncSum").hidden = !done;
    let need = 0;
    if (done) {
      const notes = listOf("syncNotes", "알림이 없습니다."), changes = listOf("syncChanges", "바뀐 곳이 없습니다.");
      const isNeed = (li) => li.textContent.startsWith(NEED);
      need = notes.filter(isNeed).length;
      const rest = notes.length - need;
      let seenNeed = false, seenRest = false;
      for (const li of notes) {                         // 알림을 "[확인 필요]"와 그 밖으로 나눠 보인다(목록의 순서와 글자는 그대로 둔다)
        const n = isNeed(li);
        li.classList.toggle("need", n); li.classList.toggle("info", !n);
        li.classList.toggle("gfirst", n ? !seenNeed : !seenRest);
        li.dataset.g = n ? "확인 필요 " + need + "건" : "그 밖의 알림 " + rest + "건";
        if (n) seenNeed = true; else seenRest = true;
      }
      setTile("tileApplied", applied ? applied.length : null, "개");
      setTile("tileChanges", changes.length, "건");
      setTile("tileNeed", need, "건", need ? "warn" : "ok");
      setTile("tileInfo", rest, "건");
    }
    dlg.classList.toggle("need", need > 0);
    $("stepV4").textContent = running ? $("syncStep").textContent.replace(/^실행 중: /, "") : done ? $("syncCount").textContent + " · 확인 필요 " + need + "건"
      : failed ? "실패했습니다" : "실행 전";
  });
  function askApplied() {                               // 반영한 항목 수는 목록에 없어 진행 상태를 한 번 더 묻는다(읽기만 한다)
    api("/api/sync", undefined, true).then((r) => { applied = r.ok && r.state === "done" && r.result ? r.result.applied || [] : null; syncUpdate(); });
  }
  // 결과 요약의 칸을 누르면 그 목록이 보이는 곳으로 옮긴다(결과 칸 안에서만 스크롤한다)
  const toView = (find) => () => { const n = find(); if (n) n.scrollIntoView({ block: "start" }); };
  $("tileChanges").addEventListener("click", toView(() => $("syncCount")));
  $("tileNeed").addEventListener("click", toView(() => $("syncNotes").querySelector("li.need.gfirst") || $("syncNotes").previousElementSibling));
  $("tileInfo").addEventListener("click", toView(() => $("syncNotes").querySelector("li.info.gfirst") || $("syncNotes").previousElementSibling));
  watch(["syncItems", "syncStep", "syncMsg", "syncDoc"], syncUpdate);
  watch(["syncNotes"], () => { applied = null; askApplied(); syncUpdate(); });
  new MutationObserver(syncUpdate).observe($("syncResult"), { attributes: true, attributeFilter: ["hidden"] });
  for (const id of ["syncDoc", "syncItems", "syncPdf", "syncCt", "nasCats"]) $(id).addEventListener("change", syncUpdate);

  checkUpdate();
  syncUpdate();
})();
