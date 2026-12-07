// 고른 상자의 구성 단추 [글자, 툴팁, 실행, 빨간 글자]. 작업판(예전 구성 모드)과 '수정' 창 미리 보기가 함께 쓴다
function hwMiniButtons(id) {
  const gid = hwGroupOf(id), g = gid && hwGroup(gid), btn = [];
  // '수정' 창에서는 왼쪽 패널(수집 그룹 창, 상위 시스템·연결 기기 목록)에서 고칠 수 있는 것을 도구줄·하위 메뉴에 두지 않는다
  // (2026-12-04 사용자 지시: 여기서 띄울 고유한 것만). 데이터 항목, PLC, 통신 방식, 대상 설비 추가, 집계 장치 바꾸기, 선 표기, 상위 시스템 이름·이미지,
  // 제외·열 삭제(목록의 ×·카드의 삭제)는 패널에서 고친다. Delete 키로 빼기는 그대로다(hwRemove)
  const panel = hwInDialog();
  const ilm = /^ilink:(\d+)$/.exec(id);
  if (ilm) {                                         // 요소 잇는 선(2026-12-02): 형태, 방향 바꾸기, 선 추가, 삭제
    const k = +ilm[1], links = S.collection.inner_links || [], il = links[k];
    if (!il) return btn;
    // 선 종류·굵기·색·화살표는 '형태' 창 한 곳에서 정한다(2026-12-07 사용자 지시: Figma 풀잎라인·담꽃의 선을 그릴 수 있게. 전의
    // '화살표 추가'·'화살표 삭제' 단추는 형태 창의 화살표 줄(없음·한쪽·양쪽)이 대신한다)
    btn.push(["형태", "선 종류·굵기·색·화살표를 정합니다", (r) => hwLineShape("ilink", k, r)]);
    btn.push(["방향 바꾸기", "선의 처음과 끝을 바꿉니다", () => hwRun({ op: "set_inner_link", index: k, flip: true }, "선의 방향을 바꿨습니다")]);
    // 같은 두 상자 사이에 반대 방향 선을 하나 더(둘까지, 나란히 그린다. 풀잎라인 v5.0 2.1 의 AI Server 와 MES 사이 화살표 둘)
    if (links.filter((x) => x.fig === il.fig && [x.from, x.to].sort().join() === [il.from, il.to].sort().join()).length < 2)
      btn.push(["선 추가", "반대 방향 선을 나란히 추가합니다", () => hwRun({ op: "dup_inner_link", index: k }, "선을 추가했습니다")]);
    btn.push(["삭제", "이 선을 삭제합니다", () => { hwSel = []; hwRun({ op: "remove_inner_link", index: k }, "선을 삭제했습니다"); }, true]);
    return btn;
  }
  const ulm = /^uline:(\d+)$/.exec(id);
  if (ulm) {                                         // 상위 시스템 사이 기본 선(2026-12-07): 형태, 숨기기. 다시 보이기는 그 상위 시스템 상자의 도구줄
    const k = +ulm[1];
    btn.push(["형태", "선 종류·굵기·색·화살표를 정합니다", (r) => hwLineShape("uline", k, r)]);
    btn.push(["숨기기", "이 선을 그리지 않습니다", () => { hwSel = []; hwRun({ op: "set_upper_line", fig: HW.mode, index: k, hide: true }, "선을 숨겼습니다"); }]);
    return btn;
  }
  if (id === "legend" && panel) {                    // 그림 안 범례: 가로 한 줄(기본)·세로(2026-12-07, 풀잎라인 v5.0 2.1)
    const up = S.collection[HW.mode === "group" ? "legend_dir" : "process_legend_dir"] === "vertical";
    btn.push([up ? "가로 배치" : "세로 배치", up ? "범례를 가로 한 줄로 둡니다" : "범례 항목을 세로로 쌓습니다",
      () => hwRun({ op: "set_legend", fig: HW.mode, dir: up ? "" : "vertical" }, "범례 배치를 바꿨습니다")]);
    return btn;
  }
  if (/^zone:z\d+$/.test(id)) return hwZoneButtons(id);   // 구역(2026-11-30)
  const zm = /^zone:(z\d+)\/item:(\d+)$/.exec(id);
  if (zm) {                                          // 구역의 요소: 글 고치기, 앞·뒤로, 빼기
    const z = (S.collection.zones || []).find((x) => x.id === zm[1]), k = +zm[2], it = z && z.items[k];
    if (!it) return btn;
    if (it.t !== "eq") btn.push(["글 수정", "적은 글자를 수정합니다", async (r) => {
      const v = await hwPickLines(r, it.t === "text" ? "글 상자" : "데이터 목록", it.lines);
      if (v && v.length) hwRun({ op: "set_zone_item", id: z.id, index: k, lines: v }, "수정했습니다");
    }]);
    if (k > 0) btn.push(["앞으로", "왼쪽 요소와 자리를 바꿉니다", () => hwRun({ op: "move_zone_item", id: z.id, index: k, to: k - 1 }, "옮겼습니다")]);
    if (k < z.items.length - 1) btn.push(["뒤로", "오른쪽 요소와 자리를 바꿉니다", () => hwRun({ op: "move_zone_item", id: z.id, index: k, to: k + 1 }, "옮겼습니다")]);
    btn.push(["제외", "구역에서 제외합니다", () => hwRun({ op: "remove_zone_item", id: z.id, index: k }, "제외했습니다"), true]);
    return btn;
  }
  // 그룹에 넣은 대상 설비의 수량(2026-11-26 사용자 요청: 넣으면 1대, 다시 눌러 고친다)
  const cm = /^group:([^/]+)\/target:(\d+)$/.exec(id);
  // 집계 장치·사람 입력 상자(c)와 입력 장치(i)도 상자마다 대수를 적는다(2026-12-03 사용자 결정: 기준정보 전체 수량을 붙이지 않는다)
  const qm = /^group:([^/]+)\/(collector|input:(\d+))$/.exec(id), mm = /^manual:([^/#]+)$/.exec(id);
  const qg = mm ? hwGroup(mm[1]) : g, qid = mm ? mm[1] : gid;
  const qty = cm ? { role: "t", i: +cm[2], ref: g && g.targets[+cm[2]] }
    : qm && qm[3] != null ? { role: "i", i: +qm[3], ref: g && (g.inputs[+qm[3]] || {}).ref }
    : (qm || mm) && qg && qg.collector ? { role: "c", i: 0, ref: qg.collector } : null;
  if (qty && qg && qty.ref) {
    const cur = (qg.counts || {})[qty.role + ":" + qty.ref] || 1;
    btn.push(["수량 " + cur + "대", "이 상자의 수량을 수정합니다", async (r) => {
      const v = await hwPickText(r, "수량 · " + hwEqName(qty.ref), ["1", "2", "3", "4", "5"], String(cur), "직접 입력(숫자)");
      if (v != null && String(v).trim() !== String(cur)) hwRun({ op: "set_count", id: qid, role: qty.role, index: qty.i, n: parseInt(v, 10) }, "수량을 수정했습니다");
    }]);
  }
  // PLC 그림(2026-11-30 시연 회의 조치: PLC 는 그림을 첨부할 수 있게). 모든 PLC 상자에 같은 그림을 쓴다(수집 구성의 pictures["PLC"])
  if (/\/plc$/.test(id) && hwInDialog()) btn.push(["PLC 이미지", "PLC 이미지를 업로드합니다", () => { picName = "PLC"; $("colPicFile").click(); }]);
  // 대상 설비 아래에 기기 붙이기(1:N, 2026-11-30 시연 회의 조치: 포장기 하나에 태블릿·스캐너·프린터, 청소기 바로 아래 태블릿)
  if (cm && g) btn.push(["기기 붙이기", "이 설비 바로 아래에 기기를 붙입니다", async (r) => {
    const items = S.equipment.filter((e) => !e.nw && e.id !== g.collector).map((e) => ({ value: e.id, label: e.name, img: e.has_image ? imgUrl["eq/" + e.id] : null }));
    const v = await hwPickList(r, hwEqName(g.targets[+cm[2]]) + " 아래에 붙이기", items, "기준정보에 없는 기기 직접 입력", "TCP-IP 선으로 잇습니다.");
    if (v) hwRun({ op: "attach_input", id: gid, index: +cm[2], ref: v }, hwEqName(v) + "을(를) " + hwEqName(g.targets[+cm[2]]) + " 아래에 붙였습니다");
  }]);
  const im = /^group:([^/]+)\/input:(\d+)$/.exec(id);
  if (im && g) {                                     // 틀 안 / 틀 아래(2026-11-30)
    const below = (g.inputs[+im[2]] || {}).place === "below";
    btn.push([below ? "틀 안으로" : "틀 아래로", below ? "틀 안에 둡니다" : "틀 바로 아래에 둡니다(틀은 감싸지 않습니다)",
      () => hwRun({ op: "set_place", id: gid, index: +im[2], place: below ? "in" : "below" }, below ? "틀 안에 두었습니다" : "틀 아래에 두었습니다")]);
  }
  if (im && g) {                                     // 붙일 설비 바꾸기·떼기
    const x = g.inputs[+im[2]] || {}, cur = x.under || "";
    btn.push([cur ? "붙인 설비: " + hwEqName(cur) : "설비에 붙이기", "이 기기를 붙일 대상 설비를 선택합니다", async (r) => {
      const items = g.targets.map((t) => ({ value: t, label: hwEqName(t) })).concat([{ value: "-", label: "열 아래(붙이지 않음)" }]);
      const v = await hwPickList(r, "붙일 대상 설비", items, "", "");
      if (v && v !== (cur || "-")) hwRun({ op: "set_input_under", id: gid, index: +im[2], under: v === "-" ? "" : v }, v === "-" ? "열 아래로 옮겼습니다" : hwEqName(v) + " 아래에 붙였습니다");
    }]);
  }
  const om = /^office:(\d+)$/.exec(id);
  if (om && hwInDialog()) {               // 연결 기기: 연결 설정(붙일 곳, 배치할 자리, 선 붙는 쪽. 2026-11-30 사용자 요청)
    const i = +om[1], ref = readColForm().office[i];
    // 단추 하나로 연결 팝업을 연다(2026-12-01 사용자 요청: '붙일 곳: 그룹 2' 대신 설정 이름으로, 팝업의 '배치할 자리'와 겹치는 '틀 아래로' 단추는 뺐다)
    if (ref != null) btn.push(["연결 설정", hwCanvasOn() ? "선 붙는 쪽·수량을 정합니다" : "붙일 곳·자리·선·수량을 정합니다", (r) => officePlacePick(i, ref, r)]);
    // 상자 외곽선(2026-12-04 사용자 요청: 관제 모니터처럼 이미지 바깥에 외곽선. 메모 형태의 외곽선 설정을 그대로 쓴다)
    if (ref != null) btn.push(["외곽선", "외곽선 종류·색을 정합니다", (r) => hwNoteShape("obox", i, { ...((S.collection.office_style || {})[ref] || {}), at: (hwBox(id) || {}).kind === "input" }, r)]);   // at: 틀에 붙인 기기(기본이 점선 상자라 '없음'을 따로 둔다)
    // 복제(2026-12-07): 같은 기기를 하나 더 놓는다(외곽선·크기 그대로). 메모와 묶은 그룹은 그룹을 고른 도구줄의 '복제'가 메모까지 함께 만든다
    if (ref != null && hwCanvasOn()) btn.push(["복제", "같은 기기를 하나 더 놓습니다", () => hwCanvasCopy([id])]);
    // 메모는 설비에 붙이지 않고 미리 보기 머리의 '메모 ▾ › 메모 추가'로 도면에 둔다(2026-12-02 사용자 지시, docs/hw_notes.md)
    // '이미지 선택' 단추는 뺐다(2026-12-03 사용자 지시). 이미지·명칭은 상자를 고른 뒤 사진을 한 번 더 눌러 함께 고른다(hwPartGroup)
  }
  // 연결 기기 수량(2026-12-01 사용자 요청: 여러 대인 기기는 몇 대인지 적는다)은 '연결 설정' 창의 한 칸이다(2026-12-02, officePlacePick)
  if (/\/target:\d+$/.test(id) || /\/input:\d+$/.test(id) || /^office:\d+$/.test(id)) { if (!panel) btn.push(["제외", "그림에서 제외합니다", () => hwRemove(id), true]); }
  else if (/^manual:/.test(id)) {
    if (!panel) btn.push(["데이터 항목", "입력하는 데이터 항목을 수정합니다", (r) => hwEditData(id, r)]);
    // 붙일 곳(2026-11-30 시연 회의 조치: 바깥 TCP-IP 기기를 그룹·공정에 맞춘다). 수집 그룹 또는 그 그룹의 대상 설비 아래
    // 붙일 곳·배치할 자리는 '연결 설정' 창 하나(2026-12-02 사용자 지시: 도구줄 항목 4개 이하, manualPlacePick)
    const m = hwGroup(id.slice(7));
    // '수정2'는 놓은 자리가 붙일 곳을 정하므로 사람 입력 그룹의 연결 설정(붙일 곳·자리)은 두지 않는다(2026-12-03 사용자 결정)
    if (m && !hwCanvasOn()) btn.push(["연결 설정", "붙일 곳·자리를 정합니다", (r) => manualPlacePick(m, r)]);
    if (!panel) btn.push(["제외", "그림에서 제외합니다", () => hwRemove(id), true]);
  }
  else if (/^upper:\d+$/.test(id)) {
    const i = +id.split(":")[1];
    // 숨긴 선 다시 보이기(2026-12-07): 이 상위 시스템의 위·아래 기본 선을 숨겼으면 그 단추만 둔다
    const ups = S.collection.upper || [], hid = (S.collection.upper_lines || []).filter((x) => x.fig === HW.mode && x.hide).map((x) => x.to);
    for (const j of [i, i + 1]) if (panel && j >= 1 && j < ups.length && hid.includes(ups[j]))
      btn.push([j === i ? "위 선 보이기" : "아래 선 보이기", "숨긴 선을 다시 그립니다", () => hwRun({ op: "set_upper_line", fig: HW.mode, index: j, hide: false }, "선을 다시 보였습니다")]);
    if (panel) return btn;                           // 이름·이미지와 제외는 왼쪽 '상위 시스템' 목록에서(행 누르기, ×)
    btn.push(["이름·이미지", "이름과 이미지를 수정합니다", () => openUpper(i)]);
    // 옆 상자·메모는 도면에서 추가하는 메모가 대신한다(2026-12-02 사용자 지시: 메모가 옆 상자 기능을 흡수, docs/hw_notes.md)
    btn.push(["제외", "이 상위 시스템을 제외합니다", () => hwRemove(id), true]);
  }
  else if (/^link:/.test(id)) { if (!panel) btn.push(["표기 바꾸기", "선 위에 적을 통신 방식", (r) => hwEditLink(id, r)]); }   // 창에서는 선 표기·통신 방식 칸
  else if (/^unote:\d+$/.test(id)) {                // 상위 시스템 옆 상자·메모
    const k = +id.split(":")[1], nt = (S.collection.upper_notes || [])[k];
    if (nt) {
      btn.push(["글 수정", "메모에서 바로 수정합니다", () => hwNoteInline(id, "upper", k, nt)]);
      btn.push(["형태", "자리·배경·외곽선·글자를 정합니다", (r) => hwNoteShape("upper", k, nt, r)]);   // 왼쪽·오른쪽 자리도 형태 창에서(2026-12-02)
      btn.push(["제외", "그림에서 제외합니다", () => hwRun({ op: "remove_upper_note", note: k }, "제외했습니다"), true]);
    }
  }
  else if (/^onote:\d+$/.test(id)) {                // 연결 기기 메모(2026-12-01)
    const k = +id.split(":")[1], nt = (S.collection.office_notes || [])[k];
    if (nt) {
      btn.push(["글 수정", "메모에서 바로 수정합니다", () => hwNoteInline(id, "office", k, nt)]);
      btn.push(["형태", "배경·외곽선·글자를 정합니다", (r) => hwNoteShape("office", k, nt, r)]);
      btn.push(["제외", "그림에서 제외합니다", () => hwRun({ op: "remove_office_note", note: k }, "제외했습니다"), true]);
    }
  }
  else if (/^note:n\d+$/.test(id)) {               // 도면에서 추가한 메모(2026-12-02 사용자 지시, docs/hw_notes.md)
    const nt = (S.collection.notes || []).find((n) => "note:" + n.id === id);
    if (nt) {
      btn.push(["글 수정", "메모에서 바로 수정합니다", () => hwNoteRich(id, nt)]);
      btn.push(["형태", "배경·외곽선·글자·모서리를 정합니다", (r) => hwNoteShape("note", nt.id, nt, r)]);
      btn.push(["지시선 잇기", "다음에 누른 상자와 잇습니다", () => hwLinkStart(id)]);
      btn.push(["삭제", "이 메모를 삭제합니다", () => { hwSel = []; hwRun({ op: "remove_note", id: nt.id }, "메모를 삭제했습니다"); }, true]);
    }
  }
  else if (/^pframe:/.test(id)) {
    // 공정별 공간: 공정을 넣을지(띠를 그릴지), 넣으면 어느 공정인지 고른다(2026-11-26 사용자 요청, Figma 2.1 양식)
    const fb = hwBox(id.replace(/\/.*$/, "")), cur = (fb && fb.process) || "";
    btn.push(["공정: " + (cur || "없음"), "이 공간에 넣을 공정을 선택합니다", async (r) => {
      const items = (S.processes || []).filter((p) => p !== cur).map((p) => ({ value: p, label: p }));
      const v = await hwPickList(r, "이 공간의 공정", items, "", "공정 목록은 '공정 목록'에서 수정합니다.");
      if (v && v !== cur) hwRun({ op: "set_space_process", from: cur, to: v }, "공간의 공정을 '" + v + "'(으)로 정했습니다");
    }]);
    if (cur) {                                      // 빈 자리("+ 집계 장치"·"+ 입력 장치") 대신(2026-11-30 구성 탭을 위치 탭으로 합침)
      btn.push(["집계 장치 추가", "이 공정에 수집 그룹을 추가합니다", (r) => hwSlotClick("slot:newcol:" + cur, r, { accept: "eq", process: cur })]);
      // "입력 장치 추가"(집계 장치 칸에 기기를 둔 사람 입력 그룹을 만든다)는 "연결 기기 추가"로 바꿨다(2026-12-07 사용자 결정: 같은 태블릿을
      // 다른 방식으로 넣어야 해 헷갈렸다). 고른 기기를 연결 기기로 더해 이 공정 틀 안에 바로 붙여 놓는다(hwAddOfficeAt)
      btn.push(["연결 기기 추가", "이 공정 틀에 연결 기기를 놓습니다", (r) => hwAddOfficeAt(cur, r)]);
    }
  }
  else if (g && !manualBox(g) && !panel) {
    btn.push(["데이터 항목", "수집하는 데이터 항목을 수정합니다", (r) => hwEditData(id, r)]);
    btn.push([g.plc ? "PLC 제외" : "PLC 추가", "PLC를 거쳐 수집하는지 정합니다", () => hwRun({ op: "set_plc", id: gid, on: !g.plc }, g.plc ? "PLC를 제외했습니다" : "PLC를 추가했습니다")]);
    // 빈 자리("+ 대상 설비") 대신(2026-11-30 구성 탭을 위치 탭으로 합침)
    btn.push(["대상 설비 추가", "이 그룹에 대상 설비를 추가합니다", (r) => hwSlotClick("slot:target:" + gid, r, { accept: "eq", group: gid })]);
    if (g.plc) btn.push(["통신 방식", "집계 장치와 PLC 사이", (r) => hwEditPort(gid, r)]);
    btn.push(["집계 장치 바꾸기", "이 열의 집계 장치를 바꿉니다", async (r) => {
      const items = S.equipment.filter((e) => !e.nw && e.id !== g.collector).map((e) => ({ value: e.id, label: e.name, img: e.has_image ? imgUrl["eq/" + e.id] : null }));
      const v = await hwPickList(r, "집계 장치 선택", items, "");
      if (v) hwRun({ op: "set_collector", id: gid, ref: v }, "집계 장치를 바꿨습니다");
    }]);
    btn.push(["열 삭제", "이 열을 그림에서 삭제합니다", () => hwRemove("frame:" + gid), true]);
  }
  return btn;
}
// 도구줄 단추를 성격별로 묶는다(2026-12-01 사용자 요청: 기능을 흩어 놓지 말고 비슷한 것끼리 옆에 두거나 대분류 단추를 눌러 고르게).
// 차례: 그 상자의 주된 수정 → '구성 ▾' → '추가 ▾'(…추가) → '순서 ▾' → '원복 ▾'(원래 위치로·크기 원래대로) → 빨간 단추(제외·삭제)는 끝에 떼어 둔다.
// 하나뿐인 묶음은 메뉴 없이 그 자리에 단추로 둔다. 목록을 만드는 곳(hwBoxActions·hwZoneMini 등)은 그대로 두고 그리기에서만 묶는다
// 메뉴 안의 이름은 묶음 단추의 말을 되풀이하지 않는다(2026-12-02 사용자 지시: '원복' 아래에 '크기 원래대로'·'원래 위치로'는 같은 말의 반복).
// 셋째 값이 메뉴 안에 보일 이름이다. 단추 목록(hwBoxActions 등)과 풍선 도움말에는 원래 이름을 그대로 쓴다. 넷째 값은 묶음 단추의 풍선 도움말이다
// (없으면 든 단추 이름을 잇는다). 보이는 항목은 4개 이하로 한다(2026-12-02 사용자 지시, docs/ui_guide.md 5장): 집계 장치·PLC 상자의
// 집계 장치 바꾸기·PLC·통신 방식은 '구성 ▾'(PLC가 있으면 7개까지 늘어섰다), 구역 요소의 앞으로·뒤로는 '순서 ▾'로 묶는다.
// 앞의 묶음이 먼저 잡는다('PLC 추가'·'대상 설비 추가'는 '추가'가 아니라 '구성'. 대상 설비 추가는 옮긴 집계 장치도 4개 이하가 되도록
// 2026-12-02 사용자 지시로 넣었다)
const HW_BACK = { "원래 위치로": "위치", "크기 원래대로": "크기" };
const HW_SETUP = ["대상 설비 추가", "집계 장치 바꾸기", "PLC 추가", "PLC 제외", "PLC 이미지", "통신 방식"];
const HW_GROUPS = [
  ["구성", (l) => HW_SETUP.includes(l), (l) => l, "대상 설비·집계 장치·PLC"],
  ["추가", (l) => / 추가$/.test(l) || l === "복제", (l) => l.replace(/ 추가$/, "")],   // 복제도 하나 더 놓는 일이라 이 묶음(2026-12-07)
  ["순서", (l) => l === "앞으로" || l === "뒤로", (l) => l],
  ["원복", (l) => l in HW_BACK, (l) => HW_BACK[l]],   // 2026-12-02 사용자 지시: "되돌리기"에서 "원복"으로
];
function hwGroupActs(btn) {
  const main = [], danger = [], groups = HW_GROUPS.map(() => []);
  for (const a of btn) {
    const g = a[3] ? -1 : HW_GROUPS.findIndex(([, t]) => t(a[0]));
    if (a[3]) danger.push(a); else if (g >= 0) groups[g].push(a); else main.push(a);
  }
  const out = main.slice();
  groups.forEach((list, i) => {
    if (list.length < 2) { out.push(...list); return; }
    const menu = [HW_GROUPS[i][0] + " ▾", HW_GROUPS[i][3] || list.map((a) => a[0]).join(", "), async (r, btnEl) => {
      if (btnEl) btnEl.setAttribute("aria-expanded", "true");
      const v = await hwPop(r, (box, close) => {
        box.classList.add("menu");
        box.innerHTML = list.map((a, k) => "<button type=\"button\" class=\"opt\" data-v=\"" + k + "\" data-full=\"" + hwEsc(a[0])
          + "\" title=\"" + hwEsc(a[1] || "") + "\">" + hwEsc(HW_GROUPS[i][2](a[0])) + "</button>").join("");
        for (const b of box.querySelectorAll(".opt")) b.addEventListener("click", () => close(b.dataset.v));
      });
      if (btnEl) btnEl.setAttribute("aria-expanded", "false");
      if (v != null) list[+v][2](r);
    }];
    menu.items = list.map((a) => a[0]);
    out.push(menu);
  });
  return out.concat(danger);
}
function hwMiniBar(node, btn) {
  hwCloseMini();
  const bar = document.createElement("div");
  bar.id = "hwMini";
  let first = true;
  for (const a of hwGroupActs(btn)) {
    const [label, tip, run, danger] = a;
    const b = document.createElement("button");
    b.textContent = label; b.title = tip;
    if (a.items) b.dataset.items = a.items.join("|");   // 묶음 메뉴에 든 단추(점검·도움말용)
    if (danger) { b.className = "danger" + (first ? " sep" : ""); first = false; }
    b.addEventListener("pointerdown", (e) => e.stopPropagation());
    b.addEventListener("click", (e) => { e.stopPropagation(); run(b.getBoundingClientRect(), b); });
    bar.append(b);
  }
  (document.querySelector("dialog[open]") || document.body).append(bar);   // 창이 열려 있으면 창 안(창 위에 보이게)
  const r = node.getBoundingClientRect(), w = bar.getBoundingClientRect();
  const top = r.top - w.height - 8 > 60 ? r.top - w.height - 8 : r.bottom + 8;
  bar.style.left = Math.max(8, Math.min(innerWidth - w.width - 8, r.left + r.width / 2 - w.width / 2)) + "px";
  bar.style.top = Math.max(8, Math.min(innerHeight - w.height - 8, top)) + "px";
}
$("hwStage").addEventListener("scroll", () => { if (document.getElementById("hwMini")) hwShowMini(); });
// 작은 고르기 창(하나만 연다). 바깥을 누르거나 Esc 를 누르면 닫는다
let hwPopEl = null, hwPopDone = null;
const hwPopAt = {};                                  // 옮긴 팝업의 자리(제목별). 같은 제목의 팝업은 다음에도 그 자리에 뜬다(화면을 새로 고치면 지운다)
// 팝업 옮기기(2026-12-02 사용자 요청): 제목 줄을 끌면 팝업이 따라간다. 제목 줄이 화면 밖으로 나가지 않게 막는다(창 옮기기 dialogDrag 와 같다)
function hwPopPlace(box, x, y, headH) {
  const w = box.getBoundingClientRect().width;
  box.style.left = Math.min(innerWidth - 60, Math.max(60 - w, x)) + "px";
  box.style.top = Math.min(innerHeight - headH, Math.max(0, y)) + "px";
}
function hwPopDrag(box, head) {
  const key = head.textContent;
  head.classList.add("popHead");
  head.title = "끌어서 옮깁니다";
  let d = null;
  head.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    const r = box.getBoundingClientRect();
    d = { x: ev.clientX - r.left, y: ev.clientY - r.top };
    head.setPointerCapture(ev.pointerId);
    ev.preventDefault();                           // 끄는 동안 글자가 선택되지 않게 한다
  });
  head.addEventListener("pointermove", (ev) => { if (d) hwPopPlace(box, ev.clientX - d.x, ev.clientY - d.y, head.offsetHeight); });
  const end = () => {
    if (!d) return;
    d = null;
    const r = box.getBoundingClientRect();
    hwPopAt[key] = { x: r.left, y: r.top };
  };
  head.addEventListener("pointerup", end);
  head.addEventListener("pointercancel", end);
}
function hwClosePop(v) { if (!hwPopEl) return; const d = hwPopDone; hwPopEl.remove(); hwPopEl = null; hwPopDone = null; if (d) d(v === undefined ? null : v); }
document.addEventListener("pointerdown", (e) => {
  if (!hwPopEl || hwPopEl.contains(e.target)) return;
  const keep = hwPopEl.classList.contains("shape");   // 메모 형태 창: 닫는 누름은 뒤의 그림으로 넘기지 않는다(2026-12-02 사용자 점검: 뒤 상자의 창이 열렸다)
  hwClosePop();
  if (!keep) return;
  e.stopPropagation(); e.preventDefault();
  const eat = (c) => { c.stopPropagation(); c.preventDefault(); };
  document.addEventListener("click", eat, { capture: true, once: true });
  setTimeout(() => document.removeEventListener("click", eat, true), 500);
}, true);
function hwPop(rect, build) {
  hwClosePop();
  return new Promise((resolve) => {
    const box = document.createElement("div");
    box.className = "hwPop";
    hwPopEl = box; hwPopDone = resolve;
    build(box, (v) => hwClosePop(v));
    (document.querySelector("dialog[open]") || document.body).append(box);   // 창이 열려 있으면 창 안(창 위에 보이게)
    const w = box.getBoundingClientRect(), menu = box.classList.contains("menu");   // 묶음 메뉴는 누른 단추 바로 아래, 왼쪽을 맞춘다
    const gap = menu ? 2 : 8;
    let top = rect.bottom + gap;
    if (top + w.height > innerHeight - 8) top = Math.max(8, rect.top - w.height - gap);
    box.style.left = Math.max(8, Math.min(innerWidth - w.width - 8, menu ? rect.left : rect.left + rect.width / 2 - w.width / 2)) + "px";
    box.style.top = top + "px";
    const head = box.querySelector(":scope > h4");   // 제목이 있으면 머리로 두고 끌어 옮긴다. 옮긴 적이 있으면 그 자리에
    if (head) {
      hwPopDrag(box, head);
      const at = hwPopAt[head.textContent];
      if (at) hwPopPlace(box, at.x, at.y, head.offsetHeight);
    }
    const f = box.querySelector("textarea, input");
    if (f) { f.focus(); if (f.select) f.select(); }
    // Esc 는 팝업만 닫는다. preventDefault 가 없으면 창 안의 팝업에서 누른 Esc 에 창까지 닫혔다(2026-12-02 전사 점검)
    box.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); hwClosePop(); } });
  });
}
const hwEsc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function hwPickText(rect, title, options, value, placeholder, sub = "") {      // 자주 쓰는 값은 단추로, 그 밖에는 직접 입력. sub: 제목 아래 안내
  return hwPop(rect, (box, close) => {
    box.innerHTML = "<h4>" + hwEsc(title) + "</h4>" + (sub ? "<p class=\"sub\">" + hwEsc(sub) + "</p>" : "") + "<div class=\"opts\">" + options.map((o) => "<button class=\"opt" + (o === value ? " on" : "") + "\" data-v=\"" + hwEsc(o) + "\">" + hwEsc(o) + "</button>").join("")
      + "</div><div class=\"row\"><input maxlength=\"60\" placeholder=\"" + hwEsc(placeholder || "") + "\" value=\"" + hwEsc(options.includes(value) ? "" : value || "") + "\"><button class=\"primary\">확인</button></div>";
    for (const b of box.querySelectorAll(".opt")) b.addEventListener("click", () => close(b.dataset.v));
    const inp = box.querySelector("input"), ok = () => { if (inp.value.trim()) close(inp.value.trim()); };
    box.querySelector(".row button").addEventListener("click", ok);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") ok(); });
  });
}
// 기준정보 수량(신규+기존) 가운데 이 그림에 놓지 않은 대수. 연결 기기 수량, 수집 그룹의 집계 장치·대상 설비(수량)·입력 장치, 구역의 기기를 센다.
// 기준정보 밖 기기나 수량이 0 이면 null
// 같은 기기를 연결 기기에 여러 번 놓았으면 놓은 것마다의 대수를 더한다(2026-12-04, ref 는 놓은 것의 열쇠여도 된다. 서버 collection.office_placed)
function hwQtyLeft(ref, col) {
  ref = officeBase(ref);
  const e = S.equipment.find((x) => x.id === ref), total = e ? (e.qty_new || 0) + (e.qty_existing || 0) : 0;
  if (!total) return null;
  const mine = (col.office || []).filter((k) => masterRef(officeBase(k)) === ref);
  let used = mine.reduce((s, k) => s + ((col.office_counts || {})[k] || 1), 0);
  for (const g of col.groups || []) {
    if (g.collector === ref) used += 1;
    for (const t of g.targets || []) if (t === ref) used += (g.counts || {})["t:" + t] || 1;
    for (const x of g.inputs || []) if (x.ref === ref) used += 1;
  }
  if (!mine.length) {                                // 연결 기기이면 구역의 같은 기기는 같은 것(한 번만 그린다)
    for (const z of col.zones || []) for (const it of z.items || []) if (it.t === "eq" && it.ref === ref) used += 1;
  }
  return { total, left: Math.max(0, total - used) };
}
function hwPickList(rect, title, items, custom, sub = "") {   // 목록에서 고르기. custom 이 있으면 직접 입력 칸
  return hwPop(rect, (box, close) => {
    // off: 고를 수 없는 항목과 그 까닭(풍선 도움말). 흐리게 보이고 눌러도 닫히지 않는다(2026-12-07 공정 틀의 연결 기기 추가: 남은 수량 없음)
    box.innerHTML = "<h4>" + hwEsc(title) + "</h4>" + (sub ? "<p class=\"sub\">" + hwEsc(sub) + "</p>" : "") + "<ul>" + items.map((it, i) => "<li data-i=\"" + i + "\""
      + (it.off ? " class=\"off\" aria-disabled=\"true\" title=\"" + hwEsc(it.off) + "\"" : "") + ">"
      + (it.img ? "<img src=\"" + it.img + "\" alt=\"\">" : "") + "<span>" + hwEsc(it.label) + "</span>" + (it.note ? "<small>" + hwEsc(it.note) + "</small>" : "") + "</li>").join("") + "</ul>"
      + (custom ? "<div class=\"row\"><input maxlength=\"60\" placeholder=\"" + hwEsc(custom) + "\"><button class=\"primary\">추가</button></div>" : "");
    for (const li of box.querySelectorAll("li")) li.addEventListener("click", () => { if (!items[+li.dataset.i].off) close(items[+li.dataset.i].value); });
    if (custom) {
      const inp = box.querySelector("input"), ok = () => { if (inp.value.trim()) close(inp.value.trim()); };
      box.querySelector(".row button").addEventListener("click", ok);
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") ok(); });
    }
  });
}
function hwPickLines(rect, title, lines) {                         // 여러 줄 글자(한 줄에 하나)
  return hwPop(rect, (box, close) => {
    box.innerHTML = "<h4>" + hwEsc(title) + "</h4><p class=\"sub\">한 줄에 하나씩 적습니다. Ctrl+Enter로 확인합니다.</p><textarea spellcheck=\"false\"></textarea>"
      + "<div class=\"foot\"><button>취소</button><button class=\"primary\">확인</button></div>";
    const ta = box.querySelector("textarea"), [no, ok] = box.querySelectorAll(".foot button");
    ta.value = (lines || []).join("\n");
    const done = () => close(ta.value.split("\n").map((s) => s.trim()).filter(Boolean));
    no.addEventListener("click", () => close(null));
    ok.addEventListener("click", done);
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) done(); });
  });
}
