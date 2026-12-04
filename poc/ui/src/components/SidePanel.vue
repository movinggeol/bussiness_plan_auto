<!-- 오른쪽 칸: 설비 표, 선택 항목, 검증 결과 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
  <div id="side">
    <section id="listBox">
      <h2><span class="ttl">설비 표</span><span class="hbtns"><span class="mnu"><button class="mbtn" title="설비를 직접 또는 견적서로 넣습니다" aria-haspopup="true" aria-expanded="false">설비 추가 ▾</button><div class="mpop" hidden><button id="eqAdd" title="기준정보에 설비를 추가합니다">직접 추가</button><button id="qtBtn" title="견적서로 기준정보를 다시 만듭니다">견적서로 추가·갱신</button></div></span><button id="lgBtn" title="번호 순서와 범례 모양을 정합니다">범례</button><button id="wideBtn" title="단가·위치별 수량 표를 크게 봅니다">자세히</button></span><button id="sideFold" title="오른쪽 칸을 접습니다" aria-expanded="true">»</button></h2>
      <div class="railName" aria-hidden="true">설비 표 · 선택 항목</div>   <!-- 오른쪽 칸을 접었을 때만 보이는 띠 글자 -->
      <div id="eqList"></div>
      <div class="hint">배치 칸을 누른 뒤 도면을 누릅니다.</div>
    </section>
    <section id="infoBox">
      <h2>선택 항목</h2>
      <div id="sel"><span>도면에서 설비를 선택하십시오. 빈 곳을 끌면 여러 개를 선택합니다.</span></div>
    </section>
  </div>
</template>

<style>
  /* ---- 오른쪽: 설비 표, 선택 항목, 검증 결과 ---- */
  #side { display:flex; flex-direction:column; gap:var(--sp-4); min-height:0; min-width:0; overflow:hidden; }
  #listBox { flex:1 1 0; min-height:0; display:flex; flex-direction:column; overflow:hidden; }
  #infoBox { flex:0 1 auto; min-height:54px; max-height:44%; display:flex; flex-direction:column; overflow:hidden; }
  #infoBox > h2 { flex:none; padding:var(--sp-3) var(--sp-5); font-size:var(--fs-md); }
  /* 설비 표의 머리글: 제목, 표를 다루는 단추, 넓게 */
  #listBox h2 { flex:none; display:flex; flex-wrap:wrap; align-items:center; gap:var(--sp-2); padding:var(--sp-1) var(--sp-3) var(--sp-1) var(--sp-5); min-height:30px; }
  #listBox h2 .ttl { margin-right:var(--sp-2); }
  #listBox h2 small { color:var(--sub); font-size:var(--fs-sm); font-weight:normal; }
  #listBox h2 .hbtns { display:inline-flex; gap:var(--sp-2); margin-left:auto; }
  #listBox h2 button { height:var(--h-sm); padding:0 var(--sp-3); font-size:var(--fs-md); font-weight:normal; }
  #wideBtn { margin-left:var(--sp-3); }                              /* 보기 전환은 표를 다루는 단추와 조금 띄운다 */
  /* 오른쪽 칸 접기(2026-12-02 사용자 점검: 좁은 화면에서 도면 영역이 아주 작았다): 왼쪽 칸 접기와 같은 띠. 띠를 누르면 편다(paneFit) */
  #listBox h2 #sideFold { padding:0 var(--sp-3); }
  #side .railName { display:none; }
  body.sideFold { --w-side:var(--w-rail); }
  body.sideFold #listBox { cursor:pointer; }
  body.sideFold #listBox:hover { background:var(--hover); }
  body.sideFold #listBox > :not(h2):not(.railName), body.sideFold #listBox h2 > :not(#sideFold), body.sideFold #infoBox { display:none; }
  body.sideFold #listBox h2 { justify-content:center; padding:var(--sp-2) 0; background:none; border-bottom:0; }
  body.sideFold #listBox .railName { display:block; margin:var(--sp-4) auto 0; writing-mode:vertical-rl; color:var(--sub); font-size:var(--fs-sm); letter-spacing:0.1em; }
  #listBox > .hint { flex:none; border-top:1px solid var(--line2); background:var(--panel2); }
  /* 설비 표(2026-11-25 사용자 요청): 2.2 도입예정 장비 세부내역과 같은 표. 행은 설비, 열은 설치 위치마다 신규·기존.
     화면 개편: 좁게 볼 때는 번호·설비·합계·놓기만 보여 잘리지 않게 하고, "넓게"에서 모든 열을 본다(번호·설비·놓기 열은 옆으로 밀어도 남는다) */
  #eqList { flex:1 1 auto; min-height:0; overflow:auto; scroll-padding:calc(2 * var(--th-h) + var(--sp-2)) 0 calc(var(--th-h) + var(--sp-3)); }   /* 붙여 둔 머리줄 두 줄과 계 줄에 가리지 않게 */
  #eqList > .hint { border-top:1px solid var(--line2); }
  .eqTable { border-collapse:separate; border-spacing:0; font-size:var(--fs-sm); white-space:nowrap; background:var(--panel); }
  .eqTable th, .eqTable td { border-bottom:1px solid var(--line2); padding:var(--sp-2); text-align:center; background:var(--panel); }
  .eqTable thead th { position:sticky; top:0; z-index:2; height:var(--th-h); padding-top:0; padding-bottom:0; background:var(--panel2); color:var(--sub); font-weight:bold; border-bottom-color:var(--line); }
  .eqTable thead tr:nth-child(2) th { top:var(--th-h); }
  .eqTable .g { border-left:2px solid var(--line); }                /* 위치마다 신규·기존 두 칸을 묶어 보인다 */
  .eqTable thead th.kd { color:var(--k); box-shadow:inset 0 -2px 0 var(--k); }   /* 신규·기존 머리글: 도면의 신규·기존 색 */
  .eqTable input.q { border-color:color-mix(in srgb, var(--k, var(--line)) 55%, var(--panel)); background:color-mix(in srgb, var(--k, var(--panel)) 7%, var(--panel)); }
  .eqTable td.un { color:var(--sub); font-variant-numeric:tabular-nums; }   /* 미정: 위치에 나누지 않은 수량 */
  .eqTable td.un.todo { color:var(--warn); background:var(--warn-bg); font-weight:bold; }
  .eqTable td.un.done { color:var(--ok); }
  .eqTable td.un.over { color:var(--bad); background:var(--bad-bg, #fdecec); font-weight:bold; cursor:pointer; }   /* 위치 합이 합계보다 많다: 누르면 합계를 올린다 */
  .eqTable input.q.over { color:var(--bad); font-weight:bold; }
  .eqTable input.q.bad { border-color:var(--bad); color:var(--bad); }   /* 0~999 정수가 아닌 값(저장할 때 막는다, qtyValue) */
  .eqTable .fzEnd { box-shadow:inset -1px 0 0 var(--line); }
  .eqTable thead th.kd.fzEnd { box-shadow:inset 0 -2px 0 var(--k), inset -1px 0 0 var(--line); }
  .eqTable td.num { text-align:right; font-variant-numeric:tabular-nums; }
  .eqTable tfoot td { position:sticky; bottom:0; z-index:2; background:var(--panel2); font-weight:bold; border-top:1px solid var(--line); border-bottom:0; }
  .eqTable input.q { width:34px; height:20px; padding:0 var(--sp-1); font-size:var(--fs-sm); text-align:right; border-radius:var(--r-sm); }
  .eqTable input.q:disabled { background:var(--panel2); border-color:var(--line2); }
  .eqTable input.q.tot { font-weight:bold; }                         /* 합계 칸: 설비의 신규·기존 수량(먼저 정하고 위치 칸에 나눈다) */
  .eq .nmc.open { cursor:pointer; }                                  /* 설비 표: 설비 칸을 누르면 설비 정보 창(다른 칸은 열지 않는다) */
  .eqTable.compact tr.eq { cursor:pointer; }
  .eq:hover td { background:var(--hover); }
  .eq.on td { background:var(--pick); }
  .eq .nmc { text-align:left; }
  .eq .nrow { display:flex; align-items:center; gap:var(--sp-3); }
  .eq .pic { width:26px; height:26px; flex:none; display:flex; align-items:center; justify-content:center; overflow:hidden; border-radius:var(--r-sm); background:var(--panel2); color:var(--mute); font-size:var(--fs-xs); }
  .eq .pic img { max-width:100%; max-height:100%; }
  .eq .ttl { display:flex; align-items:flex-start; gap:var(--sp-2); }
  .eq .nob { display:flex; align-items:center; justify-content:center; gap:var(--sp-1); }
  .eq .nob .grip { color:var(--sub); font-size:var(--fs-sm); cursor:grab; user-select:none; }   /* 끌어서 순서(범례 번호)를 바꾼다 */
  .eq.dragging td { opacity:0.4; }
  .eq.over-top td { box-shadow:inset 0 2px 0 var(--accent); }
  .eq.over-bottom td { box-shadow:inset 0 -2px 0 var(--accent); }
  .eq .no.edit { cursor:text; }
  .eq .no.edit:hover, .eq .no.edit:focus { outline:2px solid var(--accent); outline-offset:1px; }
  .eq .no.editing { width:auto; border-radius:var(--r-sm); background:var(--panel) !important; }   /* 번호를 고치는 동안 */
  .eq .no input { width:40px; height:20px; padding:0 var(--sp-1); font-size:var(--fs-md); text-align:center; }
  .eq .no { width:22px; height:22px; margin:0 auto; border-radius:50%; color:var(--on-accent); display:flex; align-items:center; justify-content:center; font-weight:bold; font-size:var(--fs-sm); flex:none; }   /* 고객사 단위 설비 No.(범례 번호) */
  .eq .out { margin-top:auto; text-align:center; font-size:var(--fs-sm); color:var(--sub); border:1px dashed var(--line); border-radius:var(--r-sm); padding:var(--sp-1); }
  .eq .tag { font-size:var(--fs-xs); color:var(--sub); font-weight:normal; margin-left:var(--sp-2); padding:0 var(--sp-2); border:1px solid var(--line2); border-radius:var(--r-sm); }
  .eq .nm { min-width:0; }
  .eq .nm b { font-size:var(--fs-md); line-height:16px; overflow-wrap:anywhere; }
  .eq .chips { display:flex; flex-direction:column; gap:var(--sp-1); }   /* [신규 n/n] 아래 [기존 n/n] */
  .chip { flex:1; min-width:62px; text-align:center; border:1px dashed; border-radius:var(--r-sm); padding:0 var(--sp-3); font-size:var(--fs-xs); line-height:14px; cursor:pointer; background:var(--panel); user-select:none; }
  .chip.armed { border-style:solid; font-weight:bold; }              /* 누르기로 배치하는 중인 표: 색을 채워 보여 준다 */
  .chip.zero:not(.armed) { opacity:0.5; }                            /* 수량이 없는 표 */
  .chip.full:not(.armed)::after { content:"✓"; margin-left:var(--sp-1); color:var(--ok); font-weight:bold; }   /* 수량을 모두 놓은 표 */
  .chip.todo:not(.armed) { font-weight:bold; background:var(--warn-bg) !important; }   /* 놓을 수량이 남은 표 */
  /* 좁게·넓게 모두 2.2 표의 모든 열(단가, 위치별 신규·기존, 합계, 금액)을 보인다(2026-11-26 사용자 요청: 좁게 볼 때 위치별 열을 숨기던
     화면 개편을 되돌림). 번호·설비 열은 왼쪽에, 놓기 열은 오른쪽에 붙여 두고 그 사이의 열만 옆으로 민다. 좁게는 칸 너비만 줄인다 */
  .eqTable thead tr:first-child th:nth-child(1), .eqTable tbody td:nth-child(1) { position:sticky; left:0; width:42px; min-width:42px; }
  .eqTable thead tr:first-child th:nth-child(2), .eqTable tbody td:nth-child(2) { position:sticky; left:42px; box-shadow:inset -1px 0 0 var(--line); }
  .eqTable tfoot td:first-child { left:0; box-shadow:inset -1px 0 0 var(--line); }
  .eqTable thead tr:first-child th:last-child, .eqTable tbody td:last-child, .eqTable tfoot td:last-child { position:sticky; right:0; box-shadow:inset 1px 0 0 var(--line); }
  .eqTable tbody td:nth-child(1), .eqTable tbody td:nth-child(2), .eqTable tbody td:last-child { z-index:1; }
  .eqTable thead tr:first-child th:nth-child(1), .eqTable thead tr:first-child th:nth-child(2), .eqTable thead tr:first-child th:last-child,
  .eqTable tfoot td:first-child, .eqTable tfoot td:last-child { z-index:3; }
  .eq .nmc { white-space:normal; min-width:96px; }   /* 좁게: 설비 이름은 줄을 바꿔 옆으로 미는 열에 자리를 남긴다 */
  /* 넓게: 가로 스크롤 없이 칸 너비에 맞춘다(2026-11-26 사용자 요청). 칸이 모자라면 수량 칸(최대 34px)과 설비 이름 줄이 줄어든다 */
  /* 선택 항목 */
  #sel { flex:none; min-height:30px; padding:var(--sp-2) var(--sp-5); border-bottom:1px solid var(--line2); display:flex; gap:var(--sp-3); flex-wrap:wrap; align-items:center; }
  #sel span { flex:1 1 auto; min-width:96px; color:var(--sub); font-size:var(--fs-md); }   /* 글자와 단추를 한 줄에 둔다(고를 때 높이가 덜 바뀐다) */
  #sel button { height:var(--h-sm); padding:0 var(--sp-4); font-size:var(--fs-md); }
  #sel .mnu { flex:none; min-width:0; }          /* 묶음 단추는 안내 글자(#sel span)처럼 늘어나지 않는다 */
  #sel .mpop { min-width:120px; }                /* 정렬·동일 간격 펼침(2026-12-03). 자리는 화면 기준(04_drawing.js addMenu) */
  #sel .mpop > button { height:var(--h); }
  #sel input[type=text] { flex:1 1 100%; height:var(--h-sm); padding:0 var(--sp-3); }
  #sel select { flex:1 1 100%; height:var(--h-sm); }
  /* 검증 결과: 머리글에 건수, 그 아래 종류별 건수(누르면 그 종류만 보인다), 목록은 종류별로 모아 색 띠로 구분한다 */
  #checkHead { display:flex; align-items:center; gap:var(--sp-4); border-bottom:1px solid var(--line2); }
  #checkHead .ttl { margin-right:auto; }
  #checkHead button { height:var(--h-xs); padding:0 var(--sp-4); font-size:var(--fs-sm); font-weight:normal; border-radius:var(--r-sm); }
  #checkCats { flex:none; display:flex; flex-wrap:wrap; gap:var(--sp-2); padding:var(--sp-3) var(--sp-5); border-bottom:1px solid var(--line2); }
  #checkCats button { display:inline-flex; align-items:center; gap:var(--sp-2); height:var(--h-xs); padding:0 var(--sp-4); border-radius:var(--r-pill); font-size:var(--fs-sm); }
  #checkCats button i { width:8px; height:8px; border-radius:50%; background:var(--cc, var(--c-etc)); }
  #checkCats button b { font-variant-numeric:tabular-nums; }
  #checkCats button[aria-pressed="true"] { background:var(--accent-bg); border-color:var(--accent); color:var(--accent2); }
  [data-cat="err"] { --cc:var(--bad); } [data-cat="place"] { --cc:var(--c-place); } [data-cat="col"] { --cc:var(--c-col); }
  [data-cat="miss"] { --cc:var(--c-miss); } [data-cat="master"] { --cc:var(--c-master); } [data-cat="draw"], [data-cat="etc"] { --cc:var(--c-etc); }
  #checkBody { flex:1 1 auto; min-height:0; overflow:auto; }
  #checks { display:flex; flex-direction:column; }
  #checks li { flex:none; }
  ul.msg { list-style:none; margin:0; padding:0; }
  ul.msg li { padding:var(--sp-2) var(--sp-5); border-bottom:1px solid var(--line2); font-size:var(--fs-md); line-height:1.4; overflow-wrap:anywhere; }
  ul.msg li.ok { color:var(--ok); }
  ul.msg li.err { color:var(--warn); }
  #checks li.err { color:var(--ink); border-left:var(--bar-w) solid var(--cc, var(--warn-line)); padding-left:calc(var(--sp-5) - var(--bar-w)); }
  #checks li.ok { border-left:var(--bar-w) solid var(--ok); padding-left:calc(var(--sp-5) - var(--bar-w)); }
  #checks li.gfirst:not(:first-child) { border-top:1px solid var(--line); }
  #checks li.cOff { display:none; }
  #checks li.go { cursor:pointer; }                                  /* 누르면 고칠 곳으로 간다(2026-11-27) */
  #checks li.go:hover { background:var(--hover); }
  #checkPop { position:fixed; z-index:70; width:min(560px, calc(100vw - 24px)); max-height:min(70vh, 640px); display:flex; flex-direction:column;
    background:var(--panel); border:1px solid var(--line); border-radius:var(--r-lg); box-shadow:var(--sh-3); overflow:hidden; }
  #checkPop[hidden] { display:none; }
  #checkPop > h2 { flex:none; margin:0; padding:var(--sp-3) var(--sp-5); font-size:var(--fs-md); background:var(--panel2); }
  #sumCheck[aria-expanded="true"] { background:var(--pick); }

</style>
