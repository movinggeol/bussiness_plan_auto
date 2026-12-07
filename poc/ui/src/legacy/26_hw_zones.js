// ---- 구성 탭 = 구역 편집(2026-11-30 사용자 결정: 구성 탭은 이름은 그대로 두고, 작업판 그림 위에서 구역(틀)을 눌러 늘리거나 줄이고, 여러 틀을
// 한 틀로 묶고, 구역을 만들고 그 안에 요소를 더한다. 전에는 빈 자리를 비운 다른 배치라 문서 그림과 어긋났다). docs/collection.md 3장
// 구성·위치 탭을 합친 뒤(2026-12-01 사용자 지시): 같은 그림에서 상자를 누르면 그 상자, 틀·구역의 테두리나 빈 곳을 누르면 그 틀을 고른다.
// 틀 하나를 고르면 크기 점과 틀 도구줄(hwZoneMini), Shift 로 틀을 더 고르면 한 틀로 묶기
const hwEditing = () => board === "hw" && hwInDialog() && colMode !== "collect";
const hwIsFrame = (id) => { const b = HW && HW.boxes.find((x) => x.id === id); return !!b && (b.kind === "frame" || b.kind === "zone"); };
const hwFramePick = () => hwEditing() && hwSel.length > 0 && hwSel.every(hwIsFrame);
// 크기 점을 보이는 상자: 틀·구역과 설비·기기·구역 요소(2026-12-01 사용자 요청: 태블릿 PC 같은 설비도 틀 크기 조정. hw_diagram.SIZE_KINDS 와 같다)
// 상위 시스템·망 장비·집계 장치·PLC 도 크기를 바꾼다(2026-12-03 사용자 점검: VPN 라우터 이름이 이미지에 가렸는데 상자를 늘릴 수 없었다)
const HW_SIZE_KINDS = ["frame", "zone", "target", "input", "office", "zdev", "ztext", "zlist", "unote", "upper", "device", "collector", "plc"];
// 그리지 않는 안쪽 그룹 틀(inner)은 크기 점을 두지 않는다(보이는 테두리가 없다, 2026-12-04)
const hwSizable = (id) => { const b = HW && HW.boxes.find((x) => x.id === id); return !!b && HW_SIZE_KINDS.includes(b.kind) && !b.inner; };
// 상자의 보이는 범위(2026-12-04 사용자 지시: 그리지 않는 안쪽 그룹 틀의 여백까지 고르기·맞춤에 잡혀 다른 것과 맞추지 못했다).
// 안쪽 틀은 서버가 준 보이는 범위(vis: 든 상자와 집계 장치·PLC 묶음 상자를 감싼 곳), 그 밖에는 상자 자리 그대로
function hwVis(b) {
  return b.vis ? { ...b, x: b.vis[0], y: b.vis[1], w: b.vis[2], h: b.vis[3] } : b;
}
function hwVisAttrs(b) { const v = hwVis(b); return { x: v.x, y: v.y, width: v.w, height: v.h }; }
function hwFrameSizeDown(ev) {                     // 고른 틀의 크기 점을 누르면 크기를 끈다. 크기 점이 아니면 false
  const zr = ev.target.getAttribute && ev.target.getAttribute("data-zr");
  const sel = zr && hwSel.length === 1 && HW.boxes.find((x) => x.id === hwSel[0]);
  if (!sel) return false;
  hwZoneMiniFor = null;
  hwDrag = { type: "fsize", id: sel.id, dir: zr, start: hwPoint(ev), x0: sel.x, y0: sel.y, w0: sel.w, h0: sel.h, w: sel.w, h: sel.h };
  $("hwSvg").setPointerCapture(ev.pointerId);
  return true;
}
function hwZoneHandles(sv) {                       // 고른 틀·상자의 크기 점: 위·아래·왼쪽·오른쪽 가운데(2026-12-04 사용자 지시: 모서리 점 없이 상하좌우만)
  const b = HW.boxes.find((x) => x.id === hwSel[0] && HW_SIZE_KINDS.includes(x.kind));
  const m = sv.getScreenCTM();
  if (!b || !m) return;
  const s = 12 / m.a;
  // '수정2'는 왼쪽·위 점도 둔다(2026-12-03 사용자 점검: 틀의 위·왼쪽으로는 크기를 바꿀 수 없었다). 좌표 방식이라 자리와 크기를 함께 고친다
  const lt = hwCanvasOn() ? [["w", b.x, b.y + b.h / 2, "ew-resize"], ["n", b.x + b.w / 2, b.y, "ns-resize"]] : [];
  for (const [k, x, y, cur] of [["e", b.x + b.w, b.y + b.h / 2, "ew-resize"], ["s", b.x + b.w / 2, b.y + b.h, "ns-resize"], ...lt])
    el("rect", { x: x - s / 2, y: y - s / 2, width: s, height: s, class: "zr", "data-zr": k, style: "cursor:" + cur }, sv);
}
async function hwFrameSizeEnd(d) {
  const tiny = 3 / (($("hwSvg").getScreenCTM() || { a: 1 }).a || 1);
  const done = () => (hwIsFrame(d.id) ? hwZoneMini() : hwDialogMini(d.id));   // 틀은 틀 도구줄, 설비 상자는 그 상자의 도구줄
  if (Math.abs(d.dx || 0) < tiny && Math.abs(d.dy || 0) < tiny) { drawHw(); done(); return; }   // 크기 점을 누르기만 했다(떨림 포함): 도구줄
  if (hwCanvasOn() && /[nw]/.test(d.dir)) {          // 왼쪽·위로 늘이기: 상자를 옮기고 같은 만큼 키운다. 안에 든 상자는 제자리에 둔다
    const mx = d.dir.includes("w") ? d.w0 - d.w : 0, my = d.dir.includes("n") ? d.h0 - d.h : 0;
    const move = { [d.id]: { dx: Math.round(mx), dy: Math.round(my) } };
    for (const x of HW.boxes) if (hwCarried(x.id, [d.id])) move[x.id] = { dx: 0, dy: 0 };
    // 외곽선을 둔 기기는 외곽선만 늘어나고 이미지·명칭은 제자리에 둔다(2026-12-04 사용자 지시). 조각을 상자가 옮긴 만큼 되돌린다
    const ob = HW.boxes.find((x) => x.id === d.id), part = ob && ob.outline ? { [d.id + "#pic"]: { dx: -Math.round(mx), dy: -Math.round(my) } } : {};
    if (await hwCanvasDo({ do: "move", move, size: { [d.id]: { dx: Math.round(d.w - d.w0), dy: Math.round(d.h - d.h0) } }, part, wire: {} })) done();
    return;
  }
  const o = hwOffsets(), k = "size:" + d.id, c = o[k] || { dx: 0, dy: 0 };
  o[k] = { dx: Math.round(c.dx + d.w - d.w0), dy: Math.round(c.dy + d.h - d.h0) };
  if (!(await saveHw(o))) return;
  const b = HW.boxes.find((x) => x.id === d.id);   // 안에 든 것보다 작게 줄였으면 서버가 맞춘 크기로 값을 고쳐 둔다(다시 늘릴 때 밀리지 않게)
  if (!hwCanvasOn() && b && (Math.abs(b.w - d.w) > 1 || Math.abs(b.h - d.h) > 1)) {   // '수정2'는 안에 든 것과 관계없이 정한 크기
    const o2 = hwOffsets();
    o2[k] = { dx: Math.round(o[k].dx + b.w - d.w), dy: Math.round(o[k].dy + b.h - d.h) };
    if (!o2[k].dx && !o2[k].dy) delete o2[k];
    await saveHw(o2, false);
  }
  done();
}
// 구역(zone:<id>)의 단추: 요소 더하기(기기·글 상자·데이터 목록), 넣을 곳(그룹 틀·묶음 틀·그림 아래), 구역 빼기
function hwZoneButtons(boxId) {
  const zid = boxId.slice(5);
  return [
    ["기기 추가", "구역에 기기(이미지·이름)를 넣습니다", async (r) => {
      const items = S.equipment.map((e) => ({ value: e.id, label: e.name, img: e.has_image ? imgUrl["eq/" + e.id] : null }));
      const v = await hwPickList(r, "구역에 넣을 기기", items, "기준정보에 없는 기기 직접 입력", "TCP-IP 선으로 잇습니다.");
      if (v) hwRun({ op: "add_zone_item", id: zid, t: "eq", ref: v }, hwEqName(v) + "을(를) 구역에 넣었습니다");
    }],
    ["글 상자 추가", "회색 점선 글 상자(예: 작업자)", async (r) => {
      const v = await hwPickLines(r, "글 상자", ["작업자"]);
      if (v && v.length) hwRun({ op: "add_zone_item", id: zid, t: "text", lines: v }, "글 상자를 넣었습니다");
    }],
    ["목록 추가", "검은 점선 데이터 목록", async (r) => {
      const v = await hwPickLines(r, "데이터 목록(한 줄에 하나)", []);
      if (v && v.length) hwRun({ op: "add_zone_item", id: zid, t: "list", lines: v }, "데이터 목록을 넣었습니다");
    }],
    ["넣을 곳", "구역을 넣을 틀을 선택합니다", async (r) => {
      const gs = S.collection.groups, items = [{ value: "-", label: "그림 아래(넣지 않음)" }];
      for (const b of HW.boxes.filter((x) => x.kind === "frame" && /^l?frame:/.test(x.id) && !/#\d+$/.test(x.id))) {
        const g = b.id.startsWith("frame:") && gs.find((x) => x.id === b.id.slice(6));
        items.push({ value: b.id, label: b.id.startsWith("lframe:") ? "묶음 틀 · " + b.id.slice(7) : "그룹 " + (gs.indexOf(g) + 1) + " 틀", note: b.inner ? "묶음 안" : "" });
      }
      const v = await hwPickList(r, "구역을 넣을 곳", items, "", "그룹별 그림에서 그 틀 안 아래쪽에 배치됩니다.");
      if (v) hwRun({ op: "set_zone_host", id: zid, host: v === "-" ? "" : v }, "구역을 넣을 곳을 정했습니다");
    }],
    ["구역 삭제", "이 구역을 그림에서 삭제합니다", () => hwRun({ op: "remove_zone", id: zid }, "구역을 삭제했습니다"), true],
  ];
}
let hwZoneMiniFor = null;                          // 구성 탭 도구줄을 띄운 고른 틀(다시 그릴 때 다시 띄운다)
function hwColumnOrder() {                         // 수집 그룹별 열의 순서(collection._column_order 와 같다): 라인 묶음의 순서, 그다음 나머지
  const col = S.collection, auto = col.groups.filter((g) => !manualBox(g)).map((g) => g.id), out = [];
  for (const ln of col.lines || []) for (const id of ln.groups) if (auto.includes(id) && !out.includes(id)) out.push(id);
  return out.concat(auto.filter((id) => !out.includes(id)));
}
// 그룹들이 이미 한 묶음 틀 안인가(두 줄로 나뉜 묶음 #줄 도 한 묶음)
function hwSameBox(gids) {
  const fr = gids.map((g) => HW.boxes.find((x) => x.id === "frame:" + g));
  const lineOf = (x) => ((x && x.frame) || "").replace(/#\d+$/, "");
  return fr.every((x) => x && x.frame && lineOf(x) === lineOf(fr[0]));
}
function hwZoneMini() {                            // 고른 틀의 도구줄: 크기 원래대로, 한 틀로 묶기(그룹 틀 둘 이상), 묶음 풀기(라인 틀)
  hwCloseMini();
  hwZoneMiniFor = hwSel.join();
  const frames = hwSel.map((id) => HW.boxes.find((x) => x.id === id)).filter((b) => b && (b.kind === "frame" || b.kind === "zone"));
  if (!frames.length) return;
  const node = $("hwSvg").querySelector('.hb[data-hw="' + frames[frames.length - 1].id + '"]');
  const btn = [], groups = frames.filter((b) => /^frame:/.test(b.id)).map((b) => b.id.slice(6));
  // 고른 그룹 틀이 둘 이상이면 "틀로 묶기"(2026-12-04 사용자 지시: '모든 그룹 한 틀로' 대신 끌어 고른 것들을 묶는다. 범위로 고르면 hwMultiMini)
  if (groups.length >= 2 && !hwSameBox(groups)) btn.push(["틀로 묶기", "고른 그룹들을 틀 하나로 묶습니다", () => hwRun({ op: "merge_groups", ids: groups }, "틀로 묶었습니다")]);
  if (frames.length === 1) {
    const b = frames[0];
    // 묶음 틀은 그 빈 곳을 눌러 고른다('묶음 틀 선택' 단추는 같은 일이라 뺐다, 2026-12-01 사용자 지시)
    btn.push(...hwBackActs(b.id));
    if (hwCanvasOn()) btn.push(["내용에 맞춤", "틀 크기를 안의 상자에 맞춥니다", () => hwCanvasFit(b.id)]);   // '수정2': 틀은 따라 늘지 않는다
    // 공정 틀: 연결 기기를 더해 이 틀 안에 바로 붙여 놓는다(2026-12-07 사용자 결정: 태블릿을 넣는 방식을 연결 기기 하나로 통일. 30_hw_toolbar.js 의
    // 공정 공간 단추("입력 장치 추가"를 바꾼 것)와 같은 일이다. 수정 창에서 틀을 누르면 이 도구줄이 뜬다)
    const pm = /^pframe:(.+)$/.exec(b.id);
    if (pm && hwCanvasOn()) btn.push(["연결 기기 추가", "이 공정 틀에 연결 기기를 놓습니다", (r) => hwAddOfficeAt(pm[1], r)]);
    if (b.kind === "zone") btn.push(...hwZoneButtons(b.id));
    if (/^lframe:/.test(b.id)) {
      const name = b.id.slice(7).replace(/#\d+$/, "");
      btn.push(["묶음 풀기", "그룹마다 틀로 되돌립니다", () => hwRun({ op: "unmerge_line", name }, "묶음을 풀었습니다")]);
    }
    // 열 순서(2026-12-03 사용자 점검: 그룹 순서를 바꿀 수 없어 틀을 키보드로 옮겼다). 서버의 move_group, '수정2'는 틀 자리도 새 순서로
    const cm = /^frame:([^/#]+)$/.exec(b.id), order = cm && HW.mode !== "process" ? hwColumnOrder() : [], i = cm ? order.indexOf(cm[1]) : -1;
    if (i > 0) btn.push(["앞 열로", "왼쪽 열과 순서를 바꿉니다", () => hwRun({ op: "move_group", id: cm[1], before: order[i - 1] }, "열 순서를 바꿨습니다")]);
    if (i >= 0 && i < order.length - 1) btn.push(["뒤 열로", "오른쪽 열과 순서를 바꿉니다", () => hwRun({ op: "move_group", id: cm[1], after: order[i + 1] }, "열 순서를 바꿨습니다")]);
  }
  if (btn.length && node) hwMiniBar(node, btn);
}
async function saveHw(offsets, undoable = true) {
  if (board === "hw" && hwCanvasOn()) return hwCanvasSave(offsets, undoable);   // '수정2': 더 옮긴 양으로 좌표에 더한다(33_hw_canvas.js)
  const b = board;
  const before = hwOffsets();
  const r = await postJson(SB[b].save, { boxes: offsets, ...(b === "hw" && HW && HW.mode ? { figure: HW.mode } : {}) });   // 그 그림의 위치 조정
  if (!r.ok) { setStatus(r.offline ? OFFLINE : errorText(r), true); drawHw(); return false; }
  if (board !== b) return false;
  if (undoable) { hwUndoStack.push(before); hwRedoStack = []; }
  HW = r;
  hwSwapImg(b);
  drawHw();
  setStatus("저장됨");
  return true;
}
$("tabLayout").addEventListener("click", () => { if (board !== "layout") setBoard("layout"); });
$("tabCollect").addEventListener("click", async () => {     // 배치를 먼저 저장해야 집계 그림이 지금 배치로 그려진다
  if (board === "collect" || !(await flushSave())) return;
  setBoard("collect");
});
function hwPoint(ev) {
  const sv = $("hwSvg"), q = sv.createSVGPoint();
  q.x = ev.clientX; q.y = ev.clientY;
  return q.matrixTransform(sv.getScreenCTM().inverse());
}
// 이 상자를 함께 옮기는 상위: 개별 요소의 상자, 상자의 틀, 개별 요소가 든 상자의 틀(서버 layout_hw 의 위치 조정과 같은 관계)
function hwCarriers(id) {
  const b = HW.boxes.find((x) => x.id === id), out = [];
  if (!b) return out;
  // 든 틀을 끝까지 따라 올라간다(구역 요소 → 구역 → 그룹 틀 → 묶음 틀, 2026-11-30: 끄는 동안 세 겹째가 따라오지 않았다)
  const up = (fid) => { for (let k = 0; fid && k < 5; k++) { out.push(fid); const f = HW.boxes.find((x) => x.id === fid); fid = f && f.frame; } };
  // 틀 안에 놓인 메모·붙이지 않은 연결 기기(서버가 준 within)는 틀에 딸린 상자처럼 그 틀과 함께 움직인다(2026-12-07 사용자 목표: 장소 이름·
  // 데이터 항목을 메모로 적어 공정 틀 안에 배치한다. 서버 hw_canvas.move·within_map 과 같은 관계)
  up(b.frame || b.within);
  if (b.parent) { out.push(b.parent); const p = HW.boxes.find((x) => x.id === b.parent); if (p) up(p.frame || p.within); }
  return out;
}
const hwCarried = (id, ids) => hwCarriers(id).some((c) => ids.includes(c));
$("hwSvg").addEventListener("pointerdown", hwPointerDown);
// HW 구성도 작업판을 '수정' 창의 위치 다듬기 탭으로 옮겨 온 동안만 상자를 다듬는다(2026-11-27 사용자 요청: 기본으로 볼 때는 보기만)
const hwInDialog = () => $("colMoveBox").contains($("hwStage"));
// 데이터 집계 포인트 작업판도 같다(2026-11-27 사용자 요청: 기본 화면에서는 고치지 않고 원 만들기 같은 표시도 없앤다. '수정' 창에서 고친다)
const hwReadOnly = () => (board === "hw" || board === "collect") && !hwInDialog();
function hwPointerDown(ev) {
  if (ev.button !== 0 || !HW || spaceDown) return;          // 가운데 단추·Space 끌기는 화면 이동(hwStage)
  if (hwReadOnly()) return;                                // 기본 작업판: 보기만
  ev.preventDefault();
  if (hwNudge) hwNudgeFlush();                             // 방향키로 옮기던 것을 먼저 저장한다
  hwCloseMini(); hwMiniFor = null; hwZoneMiniFor = null;   // 도구줄은 다른 곳을 누르면 닫는다
  if (colNotePlace && hwInDialog()) {                  // 메모 추가(2026-12-02, docs/hw_notes.md): 누른 자리(그림 맞춤 전 좌표)에 둔다
    colNotePlaceSet(false);
    const p = hwPoint(ev), sh = HW.shift || [0, 0];
    // 외곽선을 둔 기기 상자 안에 놓는 메모는 처음부터 배경 없음(2026-12-07: 상자마다 '형태 › 배경 없음'을 다시 누르지 않게)
    const inBox = HW.boxes.some((b) => b.outline && p.x >= b.x && p.x <= b.x + b.w && p.y >= b.y && p.y <= b.y + b.h);
    hwRun({ op: "add_note", fig: HW.mode, x: Math.round(p.x - sh[0]), y: Math.round(p.y - sh[1]), lines: ["메모"], ...(inBox ? { fill: "none" } : {}) }, "메모를 추가했습니다").then((ok) => {
      const nt = ok && (S.collection.notes || []).slice(-1)[0];   // 더한 메모는 끝에 있다
      if (!nt || !HW.boxes.some((b) => b.id === "note:" + nt.id)) return;
      hwSel = ["note:" + nt.id]; drawHw(); hwNoteRich("note:" + nt.id, nt);
    });
    return;
  }
  if (hwLinkFrom && hwInDialog()) {                    // 지시선 잇기(2026-12-02): 메모 다음에 누른 상자와 잇는다(틀을 넘어도 된다)
    const t = ev.target.getAttribute && (ev.target.getAttribute("data-parent") || ev.target.getAttribute("data-hw"));
    const a = HW.boxes.find((x) => x.id === hwLinkFrom), b = t && HW.boxes.find((x) => x.id === t);
    hwLinkEnd();
    if (a && b && a.key && b.key && a.id !== b.id) {
      if ((S.collection.inner_links || []).some((x) => x.fig === HW.mode && [x.from, x.to].sort().join() === [a.key, b.key].sort().join()))
        setStatus("이미 이은 상자입니다", "guide");
      else hwRun({ op: "add_inner_link", fig: HW.mode, from: a.key, to: b.key }, "지시선을 이었습니다");
    } else if (t) setStatus("이 상자에는 지시선을 이을 수 없습니다", "guide");
    return;
  }
  if (colRevertMode && hwInDialog()) {                 // 원복 선택(2026-12-02): 누른 상자를 원복할 상자에 넣거나 뺀다(옮기지 않는다)
    const rid = ev.target.getAttribute && (ev.target.getAttribute("data-parent") || ev.target.getAttribute("data-hw"));
    if (rid) { hwSel = hwSel.includes(rid) ? hwSel.filter((x) => x !== rid) : hwSel.concat(rid); drawHw(); }
    return;
  }
  const rs = ev.target.getAttribute && ev.target.getAttribute("data-rs");
  if (rs && cZone && cEditing()) {                     // 고른 집계 원의 테두리 점: 끌어 크기를 바꾼다(가운데는 그대로)
    const b = HW.boxes.find((x) => x.id === cAreaId(cZone));
    if (!b) return;
    hwDrag = { type: "resize", zid: cZone, dir: rs, start: hwPoint(ev), rx0: b.w / 2, ry0: b.h / 2, rx: b.w / 2, ry: b.h / 2, id: b.id };
    // 크기 점 아래의 설비(2026-11-30: 설비를 원에서 빼면 원이 작아져 크기 점이 그 설비 점을 덮었고, 다시 눌러 넣을 수 없었다).
    // 끌지 않고 떼면 그 설비를 누른 것으로 본다
    const under = document.elementsFromPoint(ev.clientX, ev.clientY).find((e) => e.getAttribute && e.getAttribute("data-item") != null);
    if (under) hwDrag.under = +under.getAttribute("data-item");
    const pts = cZonePts(cZone), cx = b.x + b.w / 2, cy = b.y + b.h / 2;
    if (pts.length && cInside(pts, cx, cy, b.w / 2, b.h / 2)) hwDrag.zone = { pts, cx, cy };
    $("hwSvg").setPointerCapture(ev.pointerId);
    return;
  }
  const item = ev.target.getAttribute && ev.target.getAttribute("data-item");
  if (item != null) {                                  // 설비 손잡이(데이터 집계 포인트 탭): 하나씩 끈다
    hwCloseMini();
    hwDrag = { type: "item", i: +item, part: ev.target.dataset.part, k: +ev.target.dataset.k, start: hwPoint(ev), el: ev.target };
    ev.target.classList.add("drag");
    $("hwSvg").setPointerCapture(ev.pointerId);
    return;
  }
  let id = ev.target.getAttribute && ev.target.getAttribute("data-hw");
  // 요소 잇는 선의 손잡이(2026-12-02): 끌지 않고 누르면 그 선의 도구줄(화살표·방향 바꾸기·제외). '수정' 창에서만 고친다
  if (id && /^(ilink|uline):\d+$/.test(id)) { if (board === "hw" && hwInDialog()) { hwSel = [id]; drawHw(); hwDialogMini(id); } return; }
  if (id && /^pframe:[^/]+\/head$/.test(id)) id = id.replace(/\/head$/, "");   // 공정명 띠는 그 공간 틀과 하나(2026-12-01 사용자 요청: 띠만 따로 끌렸다)
  if (hwEditing() && hwFrameSizeDown(ev)) return;          // 고른 틀의 크기 점
  cSel = null;
  // 수정 창: 원을 누르면 그 원을 고르고(끌면 옮긴다), 빈 곳을 누르면 고르기를 푼다. Shift·Ctrl 을 누르고 빈 곳을 끌면 고른 것을 두고 더한다(cBandPick)
  if (cEditing() && !(id && /^link:/.test(id)) && !(!id && (ev.shiftKey || ev.ctrlKey || ev.metaKey))) {
    cZone = id && id.startsWith("area:") ? cZoneOfBox(id) : null;
    cPick = [];
    drawColZones();
  }
  if (board === "collect" && id && /^link:/.test(id)) {   // 데이터 집계 포인트의 통신 표기: 누르면 바로 고친다(옮기지 않는다)
    const rect = ev.target.getBoundingClientRect();
    hwSel = [id]; drawHw();
    hwEditLink(id, rect);
    return;
  }
  // 사진·명칭·설명(개별 요소)은 두 번 눌러 고른 뒤에만 따로 옮긴다. 한 번 누르면 그 상자 전체를 고른다(디자인 도구와 같다)
  // 브라우저의 dblclick 은 쓰지 않는다: 첫 누름에서 손잡이를 다시 그리면(drawHw) 누른 요소가 바뀌어 dblclick 이 생기지 않는다
  const parent = id && ev.target.getAttribute("data-parent"), now = Date.now();
  // 상위 시스템 상자를 두 번 누르면 이름·사진 창(2026-11-24 사용자 요청)
  // 옮긴 상자를 두 번 누르면 '원래 위치로'(2026-11-30 사용자 요청: 선 표기 등을 자유롭게 옮긴 뒤 원래 자리를 헷갈리지 않게)
  const box0 = id && HW.boxes.find((b) => b.id === id), moved0 = box0 && box0.offset && (box0.offset.dx || box0.offset.dy);
  if (moved0 && (!parent || hwSel.includes(id)) && hwLastDown && hwLastDown.id === id && now - hwLastDown.t < 450) {
    hwLastDown = null; hwSel = [id]; drawHw(); hwBackMini(id); return;
  }
  if (board === "hw" && id && /^upper:\d+$/.test(id) && hwLastDown && hwLastDown.id === id && now - hwLastDown.t < 450) {
    hwLastDown = null; openUpper(+id.split(":")[1]); return;
  }
  // 그룹(수집 그룹의 기본 그룹 포함)이 골라진 채로 그 안의 상자를 다시 누르면(두 번 누르기) 그 상자만 고른다(2026-12-04: 수집 그룹이 기본으로
  // 그룹이 되어, 집계 장치·PLC 등 한 상자의 도구줄을 쓰려면 하나만 고를 수 있어야 한다)
  const inner = board === "hw" && hwSel.length > 1 && hwSel.includes(parent || id) && hwLastDown && hwLastDown.id === id && now - hwLastDown.t < 450;
  if (inner) { hwSel = hwPartGroup(parent || id); drawHw(); }
  const twice = !inner && parent && !hwSel.includes(id) && hwLastDown && hwLastDown.id === id && now - hwLastDown.t < 450;
  hwLastDown = twice || inner ? null : { id, t: now };
  if (twice) { hwSel = hwPartGroup(id); drawHw(); return; }   // 이미 고른 요소를 누르면 그 요소를 끈다(이미지와 명칭은 함께)
  if (parent && !hwSel.includes(id)) id = parent;
  const add = ev.shiftKey || ev.ctrlKey || ev.metaKey;
  if (id) {
    if (add) { const pr = hwPartGroup(id); hwSel = hwSel.includes(id) ? hwSel.filter((x) => !pr.includes(x)) : hwTieParts(hwSel.concat(pr)); drawHw(); if (hwFramePick()) hwZoneMini(); else hwMultiMini(); return; }   // 틀만 골랐으면 틀 도구줄(한 틀로 묶기)
    if (!hwSel.includes(id)) hwSel = hwGroupExpand([id]);   // 그룹에 든 상자는 그룹 전체를 고른다(2026-12-02)
    hwDrag = { type: "move", start: hwPoint(ev), ids: hwTieParts(hwSel) };
    if (cEditing() && hwDrag.ids.length === 1 && hwDrag.ids[0].startsWith("area:")) {   // 원 옮기기: 든 점이 원 밖으로 나가지 않게
      const b = HW.boxes.find((x) => x.id === hwDrag.ids[0]), zid = cZoneOfBox(hwDrag.ids[0]);
      const pts = zid ? cZonePts(zid) : [];
      if (b && pts.length && cInside(pts, b.x + b.w / 2, b.y + b.h / 2, b.w / 2, b.h / 2)) hwDrag.zone = { pts, cx: b.x + b.w / 2, cy: b.y + b.h / 2, rx: b.w / 2, ry: b.h / 2 };
    }
  } else {
    if (!add) hwSel = [];
    hwDrag = { type: "band", start: hwPoint(ev), base: [...hwSel] };
  }
  drawHw();
  $("hwSvg").setPointerCapture(ev.pointerId);
}
$("hwSvg").addEventListener("pointermove", (ev) => {
  if (!hwDrag) return;
  const p = hwPoint(ev), dx = p.x - hwDrag.start.x, dy = p.y - hwDrag.start.y;
  hwDrag.dx = dx; hwDrag.dy = dy;
  if (hwDrag.type === "fsize") {                   // 구성 탭: 틀 크기(오른쪽·아래·모서리 점)
    const k = hwDrag.dir, lx = k.includes("w"), ty = k.includes("n");   // 왼쪽·위 점은 반대쪽 가장자리를 두고 늘인다
    hwDrag.w = Math.max(40, hwDrag.w0 + (lx ? -dx : k !== "s" && k !== "n" ? dx : 0));
    hwDrag.h = Math.max(40, hwDrag.h0 + (ty ? -dy : k !== "e" && k !== "w" ? dy : 0));
    const e = $("hwSvg").querySelector('.hb[data-hw="' + hwDrag.id + '"]');
    if (e) {
      e.setAttribute("width", hwDrag.w); e.setAttribute("height", hwDrag.h); e.classList.add("on");
      if (lx) e.setAttribute("x", hwDrag.x0 + hwDrag.w0 - hwDrag.w);
      if (ty) e.setAttribute("y", hwDrag.y0 + hwDrag.h0 - hwDrag.h);
    }
    // '수정2': 끄는 동안 가까운 상자의 너비·높이·가장자리에 바로 붙는다(33_hw_canvas.js). Alt 를 누르면 붙지 않는다(PPT 와 같다,
    // 2026-12-03 사용자 점검: 이웃 높이로 강하게 맞춰져 원하는 값을 줄 수 없었다)
    if (hwCanvasOn() && !ev.altKey && !lx && !ty) hwCanvasSizeSnap(hwDrag);
    return;
  }
  if (hwDrag.type === "resize") {                  // 집계 원 크기: 끈 쪽의 반지름만 바꾼다
    const k = hwDrag.dir;
    let rx = Math.max(20, hwDrag.rx0 + (k === "w" ? -dx : k === "e" || k === "se" ? dx : 0));
    let ry = Math.max(20, hwDrag.ry0 + (k === "n" ? -dy : k === "s" || k === "se" ? dy : 0));
    const g = hwDrag.zone;                         // 줄일 때도 든 점이 원 안에 남는 데까지(처음부터 밖에 점이 있으면 제한하지 않는다)
    if (g && !cInside(g.pts, g.cx, g.cy, rx, ry)) {
      let lo = 0, hi = 1;
      for (let n = 0; n < 20; n++) { const t = (lo + hi) / 2; if (cInside(g.pts, g.cx, g.cy, hwDrag.rx0 + (rx - hwDrag.rx0) * t, hwDrag.ry0 + (ry - hwDrag.ry0) * t)) lo = t; else hi = t; }
      rx = hwDrag.rx0 + (rx - hwDrag.rx0) * lo; ry = hwDrag.ry0 + (ry - hwDrag.ry0) * lo;
    }
    hwDrag.rx = rx; hwDrag.ry = ry;
    const e = $("hwSvg").querySelector('.hb[data-hw="' + hwDrag.id + '"]');
    if (e) { e.setAttribute("rx", hwDrag.rx); e.setAttribute("ry", hwDrag.ry); e.classList.add("on"); }
    return;
  }
  if (hwDrag.type === "item") {                    // 손잡이와 그 표시를 함께 옮긴다(도면 좌표 묶음 안이라 배율 f 로 나눈다)
    const f = HW.map.f, tr = "translate(" + dx / f + " " + dy / f + ")";
    hwDrag.el.setAttribute("transform", tr);
    const it0 = S.layout.items[hwDrag.i];
    if (it0) {                                     // 경계선: 옮긴 사본으로 다시 잰다
      const tmp = clone(it0), ddx = Math.round(dx / f), ddy = Math.round(dy / f);
      if (hwDrag.part === "card") moveCard(tmp, ddx, ddy);
      else if (hwDrag.part === "anchor") moveAnchor(tmp, ddx, ddy);
      else if (hwDrag.part === "seg") { moveSegment(tmp, hwDrag.k, ddx, ddy); tidyBends(tmp); }
      else moveItem(tmp, ddx, ddy);
      updateCollectFrame(hwDrag.i, tmp);
    }
    if (isCard() && it0 && it0.cx != null) {       // 지시선 방식: 옮긴 사본으로 지시선·위치점·카드를 다시 그려 끄는 동안 함께 움직인다
      const tmp = clone(it0), ddx = Math.round(dx / f), ddy = Math.round(dy / f), u = cardSize() / BASE;
      if (hwDrag.part === "card") moveCard(tmp, ddx, ddy);
      else if (hwDrag.part === "anchor") moveAnchor(tmp, ddx, ddy);
      else if (hwDrag.part === "seg") { moveSegment(tmp, hwDrag.k, ddx, ddy); tidyBends(tmp); }
      const q = (part) => $("hwSvg").querySelector('[data-cv="' + hwDrag.i + ":" + part + '"]');
      if (q("seg")) drawLeader(q("seg"), routeOf(tmp), 9 * u);
      if (q("anchor")) { q("anchor").setAttribute("x", tmp.x - 6 * u); q("anchor").setAttribute("y", tmp.y - 6 * u); }
      if (q("card")) q("card").setAttribute("transform", "translate(" + tmp.cx + " " + tmp.cy + ")");
    } else {
      for (const v of $("hwSvg").querySelectorAll('[data-cv="' + hwDrag.i + ":" + hwDrag.part + '"]'))
        v.setAttribute("transform", (v.dataset.base ??= v.getAttribute("transform") || "") + " " + tr);
    }
  }
  else if (hwDrag.type === "move" && hwDrag.ids.length === 1 && (HW.boxes.find((b) => b.id === hwDrag.ids[0]) || {}).kind === "wire") {
    hwDrag.raw = [dx, dy];                         // 선 손잡이: 두 방식 모두 끄는 동안 바로 이어진 선에 맞춘다(PPT 처럼, 2026-12-03 사용자 요청)
    hwWireSnap(hwDrag, HW.boxes.find((b) => b.id === hwDrag.ids[0]), SNAP_PX / $("hwSvg").getScreenCTM().a);
  }
  else if (hwDrag.type === "move" && hwCanvasOn()) {   // '수정2': 끄는 동안 바로 맞춘다(PPT 처럼, 누른 채 멈출 필요 없음, 33_hw_canvas.js)
    hwDrag.raw = [dx, dy];
    hwCanvasLive(hwDrag);
  }
  else if (hwDrag.type === "move") {
    // 맞춘 뒤에는 손 떨림(화면 3픽셀 미만)으로 다시 어긋나지 않게 둔다. 그보다 움직이면 다시 따라가고 멈춤 시간을 새로 잰다(설치 위치도와 같다)
    const far = !hwDrag.dw || Math.hypot(ev.clientX - hwDrag.dw[0], ev.clientY - hwDrag.dw[1]) >= 3;
    if (!far && hwDrag.snapped) { hwDrag.dx = hwDrag.mdx; hwDrag.dy = hwDrag.mdy; return; }
    hwDrag.raw = [dx, dy];
    hwMoveTo(hwDrag);
    if (far) hwArmDwell(ev);
  } else {
    let r = $("hwSvg").querySelector("#hwBand");
    if (!r) r = el("rect", { id: "hwBand", fill: "rgba(46,117,182,0.08)", stroke: "#2e75b6", "stroke-width": 3, "stroke-dasharray": "10 6", "pointer-events": "none" }, $("hwSvg"));
    const a = hwDrag.start;
    for (const [k, v] of Object.entries({ x: Math.min(a.x, p.x), y: Math.min(a.y, p.y), width: Math.abs(dx), height: Math.abs(dy) })) r.setAttribute(k, v);
  }
});
// 상자 옮기기: 끈 거리(raw)에 맞춤 거리(adj)를 더하고, 선의 꺾이는 자리는 한 방향만, 집계 원은 든 점이 밖으로 나가지 않게
function hwMoveTo(d) {
  const a = d.adj || { x: 0, y: 0 };
  // 끄는 동안 누른 방향키(kx·ky, 2026-12-04 사용자 요청: 마우스로 가로를 맞춘 뒤 세로는 방향키로)는 맞춤(adj) 뒤에 더한다(맞춤이 되돌리지 않게)
  let dx = d.raw[0] + a.x + (d.kx || 0), dy = d.raw[1] + a.y + (d.ky || 0);
  if (d.zone) [dx, dy] = cClampMove(d.zone, dx, dy);   // 원에 든 점이 밖으로 나가는 데서 멈춘다
  if (d.ids.length === 1) {                        // 선의 꺾이는 자리(2026-11-30 사용자 요청): 세로 선은 좌우, 가로 선은 위아래로만
    const wb = HW.boxes.find((x) => x.id === d.ids[0]);
    if (wb && wb.axis === "x") dy = 0;
    if (wb && wb.axis === "y") dx = 0;
  }
  d.dx = d.mdx = dx; d.dy = d.mdy = dy;
  // 상자를 옮기면 그 안의 사진·명칭·설명(개별 요소) 손잡이도, 틀을 옮기면 틀 안의 상자 손잡이도 함께 움직인다
  for (const r of $("hwSvg").querySelectorAll(".hb")) if (d.ids.includes(r.dataset.hw) || hwCarried(r.dataset.hw, d.ids)) r.setAttribute("transform", "translate(" + dx + " " + dy + ")");
  if (board === "hw") hwRouteSoon(d);
}
// 끄는 동안의 위치 조정 전체(저장할 값과 같다): 고른 상자에 끈 거리를 더한다. 상위를 따라가는 상자는 더하지 않는다
function hwDragOffsets(d) {
  const o = hwOffsets();
  for (const id of d.ids) {
    if (hwCarried(id, d.ids)) continue;
    const c = o[id] || { dx: 0, dy: 0 }; o[id] = { dx: Math.round(c.dx + d.dx), dy: Math.round(c.dy + d.dy) };
  }
  return o;
}
// 선의 예상 경로(2026-11-30 사용자 요청: 맞출 때 긴 안내선 대신 이어지는 선을 미리 보인다). 끄는 동안 서버가 옮긴 자리로 선을 다시 계산하고
// (/api/hw/route, 파일은 바꾸지 않는다) 바뀌는 선만 파란 선으로 겹쳐 그린다. 요청은 하나씩, 끝나면 마지막 자리로 다시 묻는다
let hwRouteBusy = false;
function hwClearRoute() { const g = $("hwRoute"); if (g) g.remove(); }
async function hwRouteSoon(d) {
  if (hwRouteBusy) { d.routeAgain = true; return; }
  hwRouteBusy = true;
  try {
    do {
      d.routeAgain = false;
      const r = hwCanvasOn() ? await hwCanvasPost(hwCanvasRouteBody(d))
        : await postJson("/api/hw/route", { boxes: hwDragOffsets(d), figure: hwFig || undefined, ids: d.ids });   // 끄는 상자에 닿는 선만
      if (hwDrag !== d) return;                    // 이미 놓았다
      if (!r.ok) continue;
      if (hwCanvasOn()) hwCanvasGotRoute(d, r);    // '수정2': 실려 온 선 맞춤 값(이어진 선을 곧게)
      hwClearRoute();
      d.routeN = r.lines.length;
      const sv = $("hwSvg"), u = 1 / sv.getScreenCTM().a;
      const g = el("g", { id: "hwRoute", fill: "none", stroke: "#2e75b6", "stroke-width": 2.5 * u, "pointer-events": "none" }, sv);
      for (const ln of r.lines) el("polyline", { points: ln.pts.map((p) => p.join(",")).join(" "), ...(ln.dash ? { "stroke-dasharray": 7 * u + " " + 5 * u } : {}) }, g);
      if (d.routeN) hwClearGuides();               // 이어지는 선이 보이면 맞춘 자리는 그 선으로 알 수 있다
    } while (d.routeAgain && hwDrag === d);
  } finally { hwRouteBusy = false; }
}
// 맞춰 붙이기(2026-11-30 사용자 요청, 설치 위치도의 맞춰 붙이기와 같다): 상자를 누른 채 0.5초 멈추면 화면 16픽셀 이내의 가까운 상자
// 가장자리·가운데에 가로(x)·세로(y)를 따로 맞춘다. 맞춘 기준은 파란 안내선으로 보인다. 선의 꺾이는 자리는 움직이는 방향만 맞춘다.
let hwDwellTimer = null;
function hwArmDwell(ev) {
  if (hwDrag.ids.some((x) => x.startsWith("area:"))) return;   // 집계 원은 누르고 있어도 맞추지 않는다(2026-11-30 사용자 요청)
  hwDrag.dw = [ev.clientX, ev.clientY];
  hwDrag.snapped = false;
  clearTimeout(hwDwellTimer);
  hwClearGuides();
  hwDwellTimer = setTimeout(hwSnapDrag, DWELL_MS);
}
function hwClearGuides() { const g = $("hwGuides"); if (g) g.remove(); }
// 맞춤의 기준이 될 수 있는 상자(2026-12-02 사용자 지적·코드 정리: 선 표기(OPC-UA 등), 다른 상자의 그림·명칭 조각, 선 손잡이, 그리지 않는
// 안쪽 틀처럼 뜻 없는 것에 맞춰졌다). 설비·기기·틀·구역·메모·범례처럼 그림에 보이는 요소만 기준이다
const HW_SNAP_SKIP = new Set(["slot", "wire", "ilink", "part", "link"]);
function hwSnapRef(b, ids) {
  return !HW_SNAP_SKIP.has(b.kind) && !b.inner && !ids.includes(b.id) && !hwCarried(b.id, ids);
}
async function hwSnapDrag() {
  const d = hwDrag;
  if (!d || d.type !== "move" || !d.raw || !HW) return;
  const mv = HW.boxes.filter((b) => d.ids.includes(b.id));
  if (!mv.length) return;
  const thr = SNAP_PX / $("hwSvg").getScreenCTM().a;
  if (mv.length === 1 && mv[0].kind === "wire") { hwWireSnap(d, mv[0], thr); return; }   // 선 손잡이: 이어진 선에 맞춘다(2026-12-03)
  if (board === "hw" && hwCanvasOn()) { await hwCanvasSnap(d, mv, thr); return; }   // '수정2': 좌우 대칭 맞춤만(docs/hw_canvas_plan.md 4.6)
  // 선을 곧게(2026-11-30 사용자 요청: 누른 채 멈추면 지시선대로 맞추되 꺾인 선 없이 곧은 선이 되게). 멈춘 자리에서 끄는 상자에 닿은 선을
  // 곧게 하는 옮김을 서버가 구한다(hw_diagram.straight_snap, 화면 32픽셀 이내). 일반 맞춤보다 먼저 쓴다
  let lx = null, ly = null;
  if (board === "hw") {
    const at = d.dx + "," + d.dy;
    const r = await postJson("/api/hw/route", { boxes: hwDragOffsets(d), figure: hwFig || undefined, ids: d.ids, tol: thr * 2 });
    if (hwDrag !== d || at !== d.dx + "," + d.dy) return;          // 그사이 놓았거나 움직였다
    if (r.ok && r.straight) { lx = r.straight.x; ly = r.straight.y; }
  }
  const vm = mv.map(hwVis);                         // 보이는 범위로 맞춘다(2026-12-04)
  const x0 = Math.min(...vm.map((b) => b.x)) + d.dx, x1 = Math.max(...vm.map((b) => b.x + b.w)) + d.dx;
  const y0 = Math.min(...vm.map((b) => b.y)) + d.dy, y1 = Math.max(...vm.map((b) => b.y + b.h)) + d.dy;
  const others = { xs: [], ys: [], bx: [], by: [] };
  for (const b of HW.boxes) {                      // 함께 움직이는 상자(고른 것과 그 안의 것)와 뜻 없는 상자는 기준에서 뺀다(hwSnapRef)
    if (!hwSnapRef(b, d.ids)) continue;
    others.xs.push(b.x, b.x + b.w / 2, b.x + b.w); others.ys.push(b.y, b.y + b.h / 2, b.y + b.h);
    others.bx.push(b, b, b); others.by.push(b, b, b);
  }
  const axis = mv.length === 1 && mv[0].axis;
  // 그룹 틀(2026-11-30 사용자 요청): 이어진 상위 시스템(집계 선이 나오는 맨 아래 상위 시스템) 근처면 집계 장치(여럿이면 틀) 가운데를 그 상위
  // 시스템 가운데에, 다른 그룹 틀과 위쪽 높이가 가까우면 위쪽을 맞춘다. 일반 맞춤보다 넓게(화면 48픽셀) 잡고 먼저 쓴다
  let fx = null, fy = null;
  if (mv.length === 1 && mv[0].kind === "frame") {
    const f = mv[0], big = thr * 3;
    const ups = HW.boxes.filter((b) => /^upper:\d+$/.test(b.id));
    const up = ups.length ? ups.reduce((a, b) => (b.y > a.y ? b : a)) : null;
    const colls = HW.boxes.filter((b) => b.kind === "collector" && b.frame === f.id);
    if (up) {
      const c = (colls.length === 1 ? colls[0].x + colls[0].w / 2 : f.x + f.w / 2) + d.dx, t = up.x + up.w / 2;
      if (Math.abs(t - c) <= big) fx = { d: t - c, at: t };
    }
    fy = nearest([f.y + d.dy], HW.boxes.filter((b) => b.kind === "frame" && b.id !== f.id && !hwCarried(b.id, d.ids)).map((b) => b.y), big);   // 함께 움직이는 안쪽 틀은 빼고
  }
  // 위에서 선이 내려오는 기기(연결 기기·입력 장치·사람 입력 그룹·구역): 가운데를 그림 가운데 세로선(맨 아래 상위 시스템 가운데)에 맞춘다
  // (2026-12-01 사용자 지적: 누른 채 멈추면 가장 가까운 아무 상자의 테두리에 맞춰져 매번 자리가 달랐다). 일반 맞춤보다 넓게(화면 48픽셀) 먼저.
  // 틀에 든(붙인) 기기는 그 틀의 가운데에, 이미지가 있으면 이미지 가운데로 맞춘다(2026-12-02 코드 정리: 그림이 그리는 가운데 맞춤과 같은 기준)
  if (!fx && mv.length === 1 && /^(office:\d+|manual:[^#/]+|zone:z\d+|group:[^/]+\/input:\d+)$/.test(mv[0].id)) {
    const host = mv[0].frame && HW.boxes.find((b) => b.id === mv[0].frame && /^(frame|pframe):/.test(b.id));
    const ups = HW.boxes.filter((b) => /^upper:\d+$/.test(b.id));
    const up = host ? null : ups.length ? ups.reduce((a, b) => (b.y > a.y ? b : a)) : null;
    const ref = host || up, pic = HW.boxes.find((b) => b.id === mv[0].id + "#pic") || mv[0];
    if (ref) {
      const c = pic.x + pic.w / 2 + d.dx, t = ref.x + ref.w / 2;
      if (Math.abs(t - c) <= thr * 3) fx = { d: t - c, at: t };
    }
  }
  const gx = axis === "y" ? null : (lx || fx || nearest([x0, (x0 + x1) / 2, x1], others.xs, thr));   // 곧은 선이 먼저
  const gy = axis === "x" ? null : (ly || fy || nearest([y0, (y0 + y1) / 2, y1], others.ys, thr));
  if (!gx && !gy) return;
  const src = (g, vs, bs) => bs[vs.findIndex((v) => v === g.at)];    // 맞춘 기준의 상자(안내선을 두 상자 사이에만 긋는다)
  d.adj = d.adj || { x: 0, y: 0 };
  if (gx) d.adj.x += gx.d;
  if (gy) d.adj.y += gy.d;
  hwMoveTo(d);
  d.snapped = true;
  hwClearGuides();
  if (d.routeN) return;                            // 이어지는 선의 예상 경로(hwRouteSoon)가 맞춘 자리를 보인다
  const sv = $("hwSvg"), u = 1 / sv.getScreenCTM().a;
  const g = el("g", { id: "hwGuides", stroke: "#2e75b6", "stroke-width": 1.5 * u, "stroke-dasharray": 6 * u + " " + 4 * u, "pointer-events": "none" }, sv);
  const my0 = y0 + (gy ? gy.d : 0), my1 = y1 + (gy ? gy.d : 0), mx0 = x0 + (gx ? gx.d : 0), mx1 = x1 + (gx ? gx.d : 0);
  const bx = gx && src(gx, others.xs, others.bx), by = gy && src(gy, others.ys, others.by);
  if (bx) el("line", { x1: gx.at, y1: Math.min(my0, bx.y), x2: gx.at, y2: Math.max(my1, bx.y + bx.h) }, g);
  if (by) el("line", { x1: Math.min(mx0, by.x), y1: gy.at, x2: Math.max(mx1, by.x + by.w), y2: gy.at }, g);
}
// 옮긴 상자의 '원래 위치로'(두 번 누르면 뜬다). 상위 시스템은 이름·사진도 함께 둔다
// 상자의 '원복 ▾'(위치·크기). '수정' 창에서는 최근 저장본(창을 연 때)의 위치·크기로 돌린다(2026-12-02 사용자 결정: 미리 보기 머리의
// '위치 원복'과 같은 뜻. 창에서 고친 것은 바로 저장되므로 창을 열 때 받아 둔 값이 최근 저장본이다, colSavedOffsets). 그때와 같으면 단추를 두지 않는다.
// 위치는 상자 안 이미지·명칭·설명의 위치도 함께 돌린다. 창 밖 작업판에서는 전처럼 옮긴 것·늘인 것을 지운다.
// HW 구성도 수정 창(좌표 배치)은 모든 요소에 '원래 위치로'를 두고, 창을 연 뒤 옮기지 않은 것도 기본 자리가 아니면 기본 자리로 돌린다
// (2026-12-04 사용자 요청, hwCanvasBackActs)
function hwBackActs(id) {
  if (board === "hw" && hwCanvasOn()) return hwCanvasBackActs(id);
  const b = HW && HW.boxes.find((x) => x.id === id);
  if (!b) return [];
  const saved = colSavedOffsets(), cur = hwOffsets();
  if (!saved) return [].concat(b.offset && (b.offset.dx || b.offset.dy) ? [["원래 위치로", "옮기기 전 자리로", () => { const o = hwOffsets(); delete o[id]; saveHw(o); }]] : [],
    b.size ? [["크기 원래대로", "늘이거나 줄인 크기를 되돌립니다", () => { const o = hwOffsets(); delete o["size:" + id]; saveHw(o); }]] : []);
  const same = (a, c) => ((a || {}).dx || 0) === ((c || {}).dx || 0) && ((a || {}).dy || 0) === ((c || {}).dy || 0);
  const back = (keys) => () => { const o = hwOffsets(); for (const k of keys) { if (k in saved) o[k] = clone(saved[k]); else delete o[k]; } saveHw(o); };
  const pos = [id, ...HW.boxes.filter((x) => x.parent === id).map((x) => x.id)], sk = "size:" + id, out = [];
  if (pos.some((k) => !same(cur[k], saved[k]))) out.push(["원래 위치로", "최근 저장한 자리로 돌립니다", back(pos)]);
  if (!same(cur[sk], saved[sk])) out.push(["크기 원래대로", "최근 저장한 크기로 돌립니다", back([sk])]);
  return out;
}
function hwBackMini(id) {
  const node = $("hwSvg").querySelector('.hb[data-hw="' + id + '"]');
  if (!node) return;
  const btn = hwBackActs(id).filter((a) => a[0] === "원래 위치로");
  // '수정' 창에서는 이름·이미지를 왼쪽 상위 시스템 행에서 고친다(2026-12-04 사용자 지시: 왼쪽 패널과 겹치는 단추는 두지 않는다)
  if (/^upper:\d+$/.test(id) && !hwInDialog()) { const i = +id.split(":")[1]; btn.push(["이름·이미지", "이름과 이미지를 수정합니다", () => openUpper(i)]); }
  if (btn.length) hwMiniBar(node, btn);
}
// 끌어 놓은 자리가 구성을 바꿀 수 있는가(서버 hw_drop 과 같은 판단): 다른 틀 안, 또는 기기를 제 틀 안 ↔ 틀 아래로. 아니면 위치만 저장한다
function hwDropMay(d) {
  const id = d.ids[0], b = HW.boxes.find((x) => x.id === id);
  if (!b) return false;
  const cx = b.x + b.w / 2 + d.dx, cy = b.y + b.h / 2 + d.dy;
  const frames = HW.boxes.filter((x) => x.kind === "frame"), own = frames.find((f) => f.id === b.frame);
  const hits = frames.filter((f) => f.x <= cx && cx <= f.x + f.w && f.y <= cy && cy <= f.y + f.h);
  // 묶음 틀 안의 그룹 틀(안쪽 틀)이면 보이는 묶음 틀을 기준으로 안·아래를 본다(layout_server.hw_drop 과 같다, 2026-11-30 검토)
  const vis = (own && own.inner && frames.find((f) => f.id === own.frame)) || own;
  if (hits.some((f) => !own || (f.id !== own.id && f.id !== vis.id))) return true;
  // 배치할 자리(틀 안·틀 아래)는 끌어 놓아도 바꾸지 않는다(2026-12-01 사용자 지시). '틀 아래' 연결 기기·사람 입력 그룹을 틀 아래 180 밖이나
  // 틀 옆에 놓으면 붙일 곳을 뗀다(layout_server.hw_drop 의 BELOW_NEAR 와 같다)
  if (!own || !b.outside || !/^(manual:|office:)/.test(id) || hits.length) return false;
  const near = vis.x <= cx && cx <= vis.x + vis.w && cy > vis.y + vis.h && b.y + d.dy - (vis.y + vis.h) <= 180;
  return !near && (/^office:/.test(id) || HW.mode !== "process");
}
async function hwEndDrag() {
  clearTimeout(hwDwellTimer);
  hwClearGuides(); hwClearRoute();
  if (!hwDrag) return;
  const d = hwDrag;
  hwDrag = null;
  if (d.type === "item") { await moveCollectItem(d); return; }
  if (d.type === "resize") {
    if (d.under != null && cTap(d)) { cClickItem(d.under); drawHw(); return; }   // 누르기만 함(떨림 포함): 아래 설비
    await cResizeEnd(d); return;
  }
  if (d.type === "fsize") { await hwFrameSizeEnd(d); return; }
  if (d.type === "band") {
    if (d.dx != null && cEditing()) { hwSel = d.base; await cBandPick(d); return; }   // 집계 포인트 수정 창: 범위에 든 설비를 고른다(상자는 고르지 않는다)
    if (d.dx != null) {                          // 범위에 다 들어간 상자를 고른다(열 틀처럼 큰 상자는 다 감쌀 때만)
      const x0 = Math.min(d.start.x, d.start.x + d.dx), x1 = Math.max(d.start.x, d.start.x + d.dx);
      const y0 = Math.min(d.start.y, d.start.y + d.dy), y1 = Math.max(d.start.y, d.start.y + d.dy);
      // 선 손잡이(wire)는 범위로 고르지 않는다(그 선만 따로 끈다. 2026-11-30: 틀과 함께 골라 끌면 선까지 따로 옮겨졌다)
      const got = HW.boxes.filter((b) => b.kind !== "slot" && b.kind !== "wire" && b.kind !== "ilink").map(hwVis)   // 보이는 범위로(2026-12-04)
        .filter((b) => b.x >= x0 && b.x + b.w <= x1 && b.y >= y0 && b.y + b.h <= y1).map((b) => b.id);
      hwSel = hwTieParts(hwGroupExpand([...new Set(d.base.concat(got))]));
    }
    drawHw();
    if (hwSel.length > 1 && !hwFramePick()) hwMultiMini();   // 범위로 고른 상자: 그룹·그룹 해제(2026-12-02), 틀로 묶기(2026-12-04)
    else if (hwSel.length > 1) hwZoneMini();         // 틀만 골랐으면 틀 도구줄(틀로 묶기)
    return;
  }
  // 누르기만 했다(화면 3픽셀 미만의 떨림 포함, 2026-11-30: Edge 에서 누른 자리의 작은 움직임이 끌기로 쳐져 도구줄이 뜨지 않았다):
  // '수정' 창 위치 탭이면 그 상자의 고치기 도구줄(hwDialogMini)
  const tiny = board === "hw" && hwInDialog() ? 3 / (($("hwSvg").getScreenCTM() || { a: 1 }).a || 1) : 1e-9;
  if (Math.abs(d.dx || 0) < tiny && Math.abs(d.dy || 0) < tiny) {
    if (d.dx || d.dy) drawHw();                    // 떨림으로 조금 따라 움직인 상자를 제자리에 다시 그린다
    if (hwEditing() && d.type === "move" && d.ids.length === 1 && hwIsFrame(d.ids[0])) hwZoneMini();   // 틀: 크기 원래대로, 묶기·풀기, 구역
    else if (board === "hw" && hwInDialog() && d.type === "move" && new Set(d.ids.map((x) => x.split("#")[0])).size === 1) hwDialogMini(d.ids[0].split("#")[0]);
    else if (board === "hw" && hwInDialog() && d.type === "move" && d.ids.length > 1) hwMultiMini();   // 그룹: 그룹 해제(2026-12-02)
    return;
  }
  hwLastDown = null;                               // 끌어 옮긴 누름은 두 번 누르기의 첫 누름으로 세지 않는다(끈 직후 두 번 누르면 도구줄이 떴다 닫혔다)
  // 끌어 놓은 자리로 구성도 바꾼다(2026-11-30 사용자 요청): 다른 공정 공간에 놓으면 공정, 다른 그룹 틀에 놓으면 붙일 곳, 붙인 기기를 틀 안에
  // 놓으면 틀 안(틀이 늘어난다), 틀 아래에 놓으면 틀 아래. 서버가 판단하고(/api/hw/drop), 바꿀 것이 없으면 위치만 저장한다
  // '수정2': 다른 틀 안에 놓을 때만 소속이 바뀐다(빈 곳·제 틀 밖은 자리만, 멀리 놓아도 붙일 곳을 떼지 않는다)
  if (hwCanvasOn() && d.ids.length === 1 && /^(group:[^#]+|manual:[^#]+|office:\d+)$/.test(d.ids[0])) { await hwCanvasDrop(d); return; }
  // 함께 끈 것(그룹)에 연결 기기가 있으면 그 기기도 놓인 틀에 붙인다(2026-12-07 사용자 목표: 외곽선·메모·그룹으로 꾸민 기기를 그룹째 틀에 놓는다.
  // 전에는 자리만 옮겨져 하나씩 끌어 붙인 것과 선·소속이 달랐다)
  const dropped = hwCanvasOn() && d.type === "move" && d.ids.length > 1 ? d.ids.filter((id) => /^office:\d+$/.test(id) && !hwCarried(id, d.ids)) : [];
  if (dropped.length) { await hwCanvasDrop(d, dropped); return; }
  if (board === "hw" && hwInDialog() && d.ids.length === 1 && /^(group:[^#]+|manual:[^#]+|office:\d+)$/.test(d.ids[0]) && hwDropMay(d)) {
    const before = { __col: clone(S.collection), __off: hwOffsets(), __b: board };
    const r = await postJson("/api/hw/drop", { id: d.ids[0], dx: Math.round(d.dx), dy: Math.round(d.dy), figure: hwFig || undefined });
    if (r.ok && r.changed) {
      hwUndoStack.push(before); hwRedoStack = [];
      await load(false);
      colUndo = []; setColForm(JSON.parse(JSON.stringify(S.collection)));   // 창의 구성은 그림을 받기 전에 맞춘다(hwRun 과 같은 까닭, 2026-12-04)
      await loadHw();
      $("colMsg").textContent = r.message + "(Ctrl+Z로 실행 취소)";
      return;
    }
    if (!r.ok && !r.offline) $("colMsg").textContent = errorText(r);
  }
  // 상자와 함께 고른 개별 요소, 틀과 함께 고른 상자는 상위를 따라가므로 따로 더 옮기지 않는다(더하면 두 번 옮겨져 겉과 속이 갈라진다)
  await saveHw(hwDragOffsets(d));
}
$("hwSvg").addEventListener("pointerup", hwEndDrag);
$("hwSvg").addEventListener("pointercancel", hwEndDrag);
