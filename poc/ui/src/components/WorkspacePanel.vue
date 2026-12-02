<!-- 왼쪽 칸: 고객사, 사업계획서, 도면, HW 구성도 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
  <section id="wsBox">
    <h2 data-fold="coList"><span class="fold" role="button" tabindex="0" title="목록을 접거나 폅니다">고객사<span class="cnt"></span></span> <span class="mnu" id="coAddMnu"><button id="coAdd" class="mbtn" title="고객사나 그룹을 등록합니다" aria-haspopup="true" aria-expanded="false">등록 ▾</button><div class="mpop" hidden><button id="addCo" type="button" title="고객사명과 사업명으로 새 고객사를 만듭니다">고객사</button><button id="addGrp" type="button" title="이름을 정하고 고객사를 넣는 그룹을 만듭니다">그룹</button></div></span><button id="leftFold" title="왼쪽 칸을 접습니다" aria-expanded="true">«</button></h2>
    <div class="railName" aria-hidden="true">고객사 · 사업계획서 · 도면</div>   <!-- 왼쪽 칸을 접었을 때만 보이는 띠 글자 -->
    <!-- 고객사 찾기(2026-11-27 사용자 요청): 고객사명·사업명으로 거른다(띄어쓰기·대소문자 무시) -->
    <div id="coFindBox"><input id="coFind" type="search" placeholder="고객사·사업명 찾기(Enter: 열기)" aria-label="고객사 찾기" autocomplete="off"></div>
    <ul id="coList" class="rows2"></ul>
    <div id="coBox">                                   <!-- 고른 고객사 아래: 입력 자료(사업계획서, 도면)와 결과물(설치 위치도·집계 포인트, HW 구성도. 2.8 표준연계는 HW 구성도 도구 줄의 단추, 2026-12-01) -->
      <!-- 2026-11-30 사용자 요청: 고객사마다 '입력'(사업계획서 양식·수정 전, 도면)과 '결과물'(설치 위치도, 데이터 집계 포인트, HW 구성도)로 나눈다.
           전에는 도면 아래에 설치 위치도·데이터 집계 포인트가 들어 있었다 -->
      <div class="coSec" data-sec="in" role="button" tabindex="0" title="누르면 접거나 폅니다">입력 자료</div>
      <div class="secBody" data-sec="in">
      <h2 data-fold="planList"><span class="fold" role="button" tabindex="0" title="목록을 접거나 폅니다">사업계획서<span class="cnt"></span></span> <button id="planAdd" title="사업계획서 버전을 등록합니다">등록</button></h2>
      <ul id="planList" class="rows2"></ul>
      <!-- 화면의 이름에는 장 번호를 붙이지 않는다(2026-11-27 사용자 요청: 사업계획서 양식마다 구성·순서가 다르다).
           순서는 사업계획서, 도면, HW 구성도(2026-11-27 사용자 요청. 전에는 HW 구성도가 도면 앞). HW 구성도는 한 줄(머리글 없음).
           도면마다 아래에 그림 두 개(설치 위치도, 데이터 집계 포인트)를 드러내 왼쪽에서 바로 연다(2026-11-26 사용자 결정) -->
      <h2 data-fold="drList"><span class="fold" role="button" tabindex="0" title="목록을 접거나 폅니다">도면<span class="cnt"></span></span> <button id="drAdd" title="도면을 추가합니다">추가</button></h2>
      <ul id="drList" class="rows2"></ul>
      </div>
      <!-- 이름 "결과물"(2026-11-30 사용자 요청으로 '작성 그림'에서 바꿈). 두 단은 고객사마다 접고 편다(이 브라우저에 기억) -->
      <div class="coSec" data-sec="out" role="button" tabindex="0" title="누르면 접거나 폅니다">결과물</div>
      <div class="secBody" data-sec="out">
      <ul id="figList" class="rows2 figs"></ul>
      <ul id="hwList" class="rows2 figs"></ul>
      </div>
    </div>
    <input id="file" type="file" accept=".png,.jpg,.jpeg,.pdf" hidden>
  </section>
</template>

<style>
  /* ---- 왼쪽: 고객사, 사업계획서 버전, 도면, HW 구성도 ---- */
  /* 트리(2026-11-26 사용자 요청): 고객사 줄 바로 아래에 그 고객사의 사업계획서·도면·HW 구성도를 들여 쓴다. 다른 고객사는 접힌 줄(▸) */
  #coList > li[data-co] > b::before { content:"▸"; display:inline-block; width:var(--fold-w); color:var(--sub); font-size:var(--fs-sm); font-weight:normal; }
  #coList > li[data-co].on > b::before { content:"▾"; }
  #coList > li[data-co] > small, #coList > li[data-co] > .acts { margin-left:var(--fold-w); }
  #coList > li.coKids { padding:0 0 var(--sp-3); cursor:default; background:var(--pick); }
  #coList > li.coKids:hover { background:var(--pick); }
  #coList > li[data-co].on { border-bottom:0; }
  #coBox { margin:0 var(--sp-3) 0 calc(var(--sp-5) + var(--fold-w) / 2); border-left:2px solid var(--line); background:var(--panel); border-radius:0 var(--r-sm) var(--r-sm) 0; }   /* 고객사 아래 단계 */
  #coBox h2 { background:none; border-bottom:0; min-height:32px; padding-left:var(--sp-3); }
  /* 계층(2026-11-26 사용자 요청: 사업계획서 안의 plan 이 머리글과 같은 단계로 보였다): 항목은 머리글보다 한 단계 더 들여 쓰고,
     머리글의 ▾ 아래로 내려오는 세로선과 항목마다의 가지선(├)으로 묶는다. 항목 이름은 머리글보다 가늘게 쓴다 */
  #coBox ul.rows2 { margin:0 0 var(--sp-2) calc(var(--sp-3) + 4px); border-left:1.5px solid #a9b1bd; }
  #coBox ul.rows2 > li { position:relative; padding-left:26px; border-bottom:0; }
  #coBox ul.rows2 > li::before { content:""; position:absolute; left:0; top:calc(var(--sp-3) + 0.7em); width:16px; border-top:1.5px solid #a9b1bd; }
  #coBox ul.rows2 > li.empty::before { display:none; }
  #coBox ul.rows2 > li > b { font-weight:500; }
  #coBox ul.rows2 > li.on { box-shadow:inset 3px 0 0 var(--accent); border-radius:0 var(--r-sm) var(--r-sm) 0; }
  #coBox h2 { font-weight:bold; }
  #coList > li[data-co].on.shut > b::before { content:"▸"; }        /* 지금 고객사를 접었을 때 */
  #coList > li[data-co].on.shut { border-bottom:1px solid var(--line2); }
  #wsBox li.hasMore { position:relative; padding-right:calc(var(--sp-3) + 28px); }
  /* 도면 아래의 그림 두 개(설치 위치도, 데이터 집계 포인트): 도면보다 한 단계 들여 쓰고 지금 연 작업판을 표시한다 */
  #drList ul.views { list-style:none; margin:var(--sp-2) 0 0; padding:0 0 0 var(--sp-4); border-left:1.5px solid #a9b1bd; }
  #drList ul.views li { position:relative; padding:var(--sp-1) var(--sp-3) var(--sp-1) var(--sp-5); font-size:var(--fs-md); color:var(--ink); cursor:pointer; border-radius:var(--r-sm); }
  #drList ul.views li::before { content:""; position:absolute; left:0; top:50%; width:10px; border-top:1.5px solid #a9b1bd; }
  #drList ul.views li:hover { background:var(--hover); }
  #drList ul.views li.on { background:var(--accent-bg); color:var(--accent2); font-weight:600; }
  #drList ul.views li { border-bottom:0; box-shadow:none; }
  /* HW 구성도(2.1)는 머리글 없이 머리글과 같은 단계의 한 줄(항목이 늘 하나다) */
  #coBox ul.rows2.solo { margin:var(--sp-1) 0; border-left:0; }
  #coBox ul.rows2.solo > li { padding-left:calc(var(--sp-3) + var(--fold-w)); }
  #coBox ul.rows2.solo > li::before { display:none; }
  #coBox ul.rows2.solo > li > b { font-weight:bold; }
  #wsBox li.hasMore:not(.open) > .acts { display:none; }
  #wsBox li.hasMore > .more { position:absolute; top:var(--sp-2); right:var(--sp-2); width:26px; height:var(--h-xs); padding:0; font-size:var(--fs-md); line-height:1; }
  #wsBox li.hasMore > .more[aria-expanded="true"] { background:var(--pick); border-color:var(--accent); }
  /* "⋯" 메뉴(2026-11-26 사용자 요청: 줄 아래로 펼치지 말고 단추 아래에 메뉴처럼 띄운다). 자리는 openMore 가 정한다(화면 기준) */
  #wsBox li.hasMore.open > .acts { position:fixed; z-index:60; display:flex; flex-direction:column; flex-wrap:nowrap; gap:2px; min-width:150px; margin:0; padding:var(--sp-2);
    background:var(--panel); border:1px solid var(--line); border-radius:var(--r-lg); box-shadow:var(--sh-2); }
  #wsBox li.hasMore.open > .acts > button, #wsBox li.hasMore.open > .acts > a.btn, #wsBox li.hasMore.open > .acts > label.btn {
    display:flex; align-items:center; justify-content:flex-start; width:100%; height:var(--h-sm); padding:0 var(--sp-4); border:0; background:none; text-align:left; text-decoration:none; font-size:var(--fs-md); }
  #wsBox li.hasMore.open > .acts > :hover { background:var(--hover); }
  #planList li > b { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
  #planList li > small { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  #planList li > small.bad { white-space:normal; }

  #wsBox h2 { display:flex; align-items:center; justify-content:space-between; min-height:28px; padding:var(--sp-1) var(--sp-4) var(--sp-1) var(--sp-5); font-size:var(--fs-md); }
  #wsBox h2 button, #wsBox h2 label.btn { height:var(--h-sm); padding:0 var(--sp-5); font-size:var(--fs-md); font-weight:normal; }
  ul.rows2 { list-style:none; margin:0; padding:0; }
  ul.rows2 li { padding:var(--sp-3) var(--sp-5); border-bottom:1px solid var(--line2); cursor:pointer; }
  ul.rows2 li:hover { background:var(--hover); }
  ul.rows2 li.on { background:var(--pick); box-shadow:inset var(--bar-w) 0 0 var(--accent); }
  ul.rows2 li b { display:block; font-size:var(--fs-md); overflow-wrap:anywhere; }
  ul.rows2 li small { display:block; color:var(--sub); font-size:var(--fs-sm); line-height:1.3; overflow-wrap:anywhere; }
  ul.rows2 li small.bad { color:var(--warn); }
  ul.rows2 .acts { display:flex; flex-wrap:wrap; gap:var(--sp-2); margin-top:var(--sp-3); }
  ul.rows2 .acts button, ul.rows2 .acts a.btn, ul.rows2 .acts label.btn { height:var(--h-xs); padding:0 var(--sp-3); font-size:var(--fs-sm); border-radius:var(--r-sm); }
  ul.rows2 li.empty { color:var(--sub); font-size:var(--fs-sm); cursor:default; }
  ul.rows2 li.empty:hover { background:none; }
  /* 접고 펴기: 머리글을 누르면 아래 목록을 접는다. 접으면 개수를 보인다 */
  #wsBox h2[data-fold] { cursor:pointer; user-select:none; }
  #wsBox h2[data-fold]:hover { background:var(--hover); }
  #wsBox .fold { border-radius:var(--r-sm); }
  #wsBox .fold::before { content:"▾"; display:inline-block; width:var(--fold-w); color:var(--sub); font-size:var(--fs-sm); }
  #wsBox h2.folded .fold::before { content:"▸"; }
  #wsBox .fold .cnt { margin-left:var(--sp-2); color:var(--sub); font-size:var(--fs-sm); font-weight:normal; }
  #wsBox h2:not(.folded) .cnt { display:none; }
  #coBox h2:not([data-fold]) { padding-left:calc(var(--sp-5) + var(--fold-w)); }   /* 접지 않는 머리글도 글자 위치를 맞춘다 */
  /* 왼쪽 칸 전체 접기(2026-11-26 사용자 요청): 좁은 띠로 접어 작업판을 넓힌다. 띠를 누르면 편다. 좁은 화면에서는 저절로 접는다(paneFit, 2026-12-02) */
  #coAddMnu { margin-left:auto; }
  /* 등록 ▾(2026-12-02 사용자 요청: 고르기만 하는 일에 화면 가운데 창을 띄우지 않고 단추 아래에 '고객사'·'그룹'을 펼친다) */
  #coAddMnu .mpop { left:auto; right:0; min-width:120px; font-weight:normal; }
  #wsBox h2 #coAddMnu .mpop > button { height:var(--h-sm); justify-content:flex-start; color:var(--ink); font-size:var(--fs-md); }
  #wsBox h2 #coAddMnu .mpop > button:hover { background:var(--hover); }
  #wsBox h2 #leftFold { margin-left:var(--sp-2); padding:0 var(--sp-3); }
  #wsBox .railName { display:none; }
  body.leftFold { --w-left:var(--w-rail); }
  body.leftFold #wsBox { cursor:pointer; overflow:hidden; }
  body.leftFold #wsBox:hover { background:var(--hover); }
  body.leftFold #wsBox > :not(h2[data-fold="coList"]):not(.railName), body.leftFold #wsBox h2[data-fold="coList"] > :not(#leftFold) { display:none; }
  body.leftFold #wsBox h2[data-fold="coList"] { justify-content:center; padding:var(--sp-2) 0; background:none; border-bottom:0; }
  body.leftFold #wsBox h2 #leftFold { margin:0; }
  body.leftFold #wsBox .railName { display:block; margin:var(--sp-4) auto 0; writing-mode:vertical-rl; color:var(--sub); font-size:var(--fs-sm); letter-spacing:0.1em; }
  /* 가볍게(2026-11-27 사용자 요청: 왼쪽 칸과 그 항목이 투박하고 두껍다). 위 규칙을 덮어쓴다.
     머리글의 등록·추가는 테두리 없는 글자 단추, 줄의 ⋯ 는 마우스를 올린 줄과 고른 줄에만 보인다. 색 띠와 겹친 바탕을 빼고 고른 줄은 옅은 바탕만,
     가지선은 1px 옅은 선, 줄 높이와 글자를 한 단계 줄인다 */
  #wsBox > h2 { min-height:28px; padding:0 var(--sp-3) 0 var(--sp-4); background:var(--panel); }
  #wsBox h2 button, #wsBox h2 label.btn { height:20px; padding:0 var(--sp-3); border-color:transparent; background:none; color:var(--accent2); font-size:var(--fs-sm); }
  #wsBox h2 button:hover, #wsBox h2 label.btn:hover { border-color:transparent; background:var(--accent-bg); }
  #coAdd::before, #planAdd::before, #drAdd::before { content:"+"; margin-right:3px; }
  #coList > li[data-co] { padding:var(--sp-2) var(--sp-4); }
  #coList > li[data-co].on, #coList > li.coKids, #coList > li.coKids:hover { background:none; box-shadow:none; }
  #coList > li[data-co].on > b { color:var(--accent2); }
  #coList > li.coKids { padding:0 0 var(--sp-2); border-bottom:1px solid var(--line2); }
  #coBox { margin:0 var(--sp-3) 0 calc(var(--sp-4) + var(--fold-w) / 2 - 1px); border-left:1px solid var(--line2); background:none; border-radius:0; }
  #coBox h2 { min-height:20px; padding:0 var(--sp-3); color:var(--sub); font-size:var(--fs-sm); font-weight:600; }
  #coBox h2[data-fold]:hover { background:none; color:var(--ink); }
  #coBox ul.rows2 { margin:0 0 var(--sp-1) calc(var(--sp-3) + 4px); border-left:1px solid var(--line); }
  #coBox ul.rows2 > li { padding:1px var(--sp-3) 1px 18px; }
  #coBox ul.rows2 > li::before { top:calc(1px + 0.68em); width:10px; border-top:1px solid var(--line); }
  #coBox ul.rows2 > li > b { font-weight:normal; }
  #coBox ul.rows2 li small { font-size:var(--fs-xs); line-height:1.25; }
  #wsBox ul.rows2 li.on, #coBox ul.rows2 > li.on { background:var(--accent-bg); box-shadow:none; border-radius:var(--r-sm); }
  #wsBox ul.rows2 li:hover { border-radius:var(--r-sm); }
  #coBox ul.rows2.solo { margin:var(--sp-2) 0 0; }
  #coBox ul.rows2.solo > li { padding:1px var(--sp-3) 1px calc(var(--sp-3) + var(--fold-w)); }
  #coBox ul.rows2.solo > li > b { font-weight:600; font-size:var(--fs-sm); color:var(--sub); }
  #coBox ul.rows2.solo > li.on > b { color:var(--accent2); }
  #drList ul.views { margin:2px 0 0; padding-left:var(--sp-3); border-left:1px solid var(--line); }
  #drList ul.views li { padding:1px var(--sp-3) 1px var(--sp-5); font-size:var(--fs-sm); }
  #drList ul.views li::before { width:8px; border-top:1px solid var(--line); }
  #drList ul.views li.on { background:none; color:var(--accent2); }
  #drList ul.views li.on::before { border-top-color:var(--accent); }
  #wsBox #coList > li[data-co].on { background:none; }
  #wsBox li.hasMore { padding-right:calc(var(--sp-3) + 24px); }
  #wsBox li.hasMore > .more { top:1px; right:var(--sp-2); width:22px; height:18px; border-color:transparent; background:none; color:var(--sub); opacity:0; }
  #wsBox li.hasMore:hover > .more, #wsBox li.hasMore.on > .more, #wsBox li.hasMore > .more:focus-visible, #wsBox li.hasMore > .more[aria-expanded="true"] { opacity:1; }
  #wsBox li.hasMore > .more:hover, #wsBox li.hasMore > .more[aria-expanded="true"] { border-color:transparent; background:var(--line2); }
  /* 고객사 찾기 칸과 그룹(2026-11-27 사용자 요청) */
  #coFindBox { padding:var(--sp-2) var(--sp-3) var(--sp-3); border-bottom:1px solid var(--line2); }
  #coFind { width:100%; height:22px; padding:0 var(--sp-4); border:1px solid var(--line2); border-radius:var(--r-pill); background:var(--panel2); font-size:var(--fs-sm); }
  #coFind:focus { background:var(--panel); border-color:var(--accent); outline:none; }
  #wsBox h2[data-fold="coList"].folded ~ #coFindBox { display:none; }
  #coList > li.coGroup { padding:var(--sp-3) var(--sp-4) var(--sp-2); border-bottom:0; color:var(--sub); cursor:pointer; }
  #coList > li.coGroup > b { font-size:var(--fs-sm); font-weight:600; }
  #coList > li.coGroup > b::before { content:"▾"; display:inline-block; width:var(--fold-w); font-size:var(--fs-xs); font-weight:normal; }
  #coList > li.coGroup.shut > b::before { content:"▸"; }
  #coList > li.coGroup .cnt { margin-left:var(--sp-3); font-weight:normal; color:var(--mute); }
  #coList > li.coGroup.none > b { font-weight:normal; }
  #coList > li.coGroup:hover { background:none; color:var(--ink); }
  #coList > li.coGroup + li.coGroup { border-top:1px solid var(--line2); }
  #coList > li[data-co].inGroup { padding-left:calc(var(--sp-4) + var(--fold-w)); }
  #coList > li[data-co] > b, #coList > li[data-co] > small { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  #coList > li.coKids.inGroup { padding-left:var(--fold-w); }
  #memDlg { width:min(560px, calc(100vw - 24px)); }
  #memTools { display:flex; gap:var(--sp-3); align-items:center; margin-bottom:var(--sp-4); }
  #memFind { flex:1; height:var(--h-sm); padding:0 var(--sp-4); border:1px solid var(--line); border-radius:var(--r-pill); font-size:var(--fs-md); }
  #memTools button { height:var(--h-sm); padding:0 var(--sp-4); border-color:transparent; background:none; color:var(--accent2); font-size:var(--fs-sm); }
  #memTools button:hover { background:var(--accent-bg); }
  #memList { list-style:none; margin:0; padding:0; max-height:min(52vh, 460px); overflow:auto; border:1px solid var(--line2); border-radius:var(--r); }
  #memList li + li { border-top:1px solid var(--line2); }
  #memList label { display:flex; gap:var(--sp-4); align-items:flex-start; padding:var(--sp-3) var(--sp-4); cursor:pointer; }
  #memList label:hover { background:var(--hover); }
  #memList input { margin-top:2px; flex:none; }
  #memList span { min-width:0; }
  #memList b, #memList small { display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  #memList b { font-size:var(--fs-md); font-weight:500; }
  #memList small { color:var(--sub); font-size:var(--fs-xs); }
  #memList li.empty { padding:var(--sp-4); color:var(--sub); font-size:var(--fs-sm); }
  #coList mark, #memList mark { background:#ffe58a; color:inherit; border-radius:2px; }   /* 찾은 글자 */
  #fundBox { margin-top:var(--sp-5); }
  #fundHead { margin:0 0 var(--sp-2); font-weight:bold; }
  #fundTbl { border-collapse:collapse; width:100%; font-size:var(--fs-sm); }
  #fundBox #fundTbl td { text-align:right; vertical-align:top; }
  #fundTbl input { width:100%; box-sizing:border-box; height:var(--h-xs); text-align:right; }
  #fundTbl small { display:block; margin-top:2px; color:var(--sub); }
  #fundBox .sub { margin:var(--sp-2) 0 0; }
  #fundMsg:empty { display:none; }
  /* 등록 고르기 창 */
  #memNameRow { margin-bottom:var(--sp-5); }
  #coList > li.empty.inGroup { padding:var(--sp-2) var(--sp-4) var(--sp-3) calc(var(--sp-4) + var(--fold-w) * 2); font-size:var(--fs-xs); }
  /* 고객사 아래 두 단(2026-11-30): 입력 자료(사업계획서, 도면), 결과물(설치 위치도·집계 포인트, HW 구성도. 2.8 표준연계는 HW 구성도 도구 줄의 단추, 2026-12-01). 단 이름은 그룹 머리 줄과 같은 모양 */
  #coBox .coSec { padding:var(--sp-2) var(--sp-3) 0; color:var(--mute); font-size:var(--fs-xs); font-weight:600; letter-spacing:0.02em; cursor:pointer; user-select:none; }
  #coBox .coSec::before { content:"▾"; display:inline-block; width:var(--fold-w); font-weight:normal; }
  #coBox .coSec.shut::before { content:"▸"; }
  #coBox .coSec:hover { color:var(--ink); }
  #coBox .coSec:first-child { padding-top:var(--sp-2); }
  #coBox ul.rows2.figs { margin:0 0 0 calc(var(--sp-3) + 4px); }
  #coBox ul.rows2.figs + ul.rows2.figs { margin-bottom:var(--sp-2); }
  #coBox ul.rows2.figs > li > b { font-weight:normal; }
  #coBox ul.rows2.figs > li.on > b { color:var(--accent2); font-weight:600; }
  /* 단계 탭과 보기 필터(2026-11-30) */
  #drTabs.steps button { font-weight:600; }
  #viewOpts { display:inline-flex; gap:var(--sp-4); align-items:center; }
  #viewOpts .vopt { display:inline-flex; align-items:center; gap:var(--sp-2); font-size:var(--fs-sm); color:var(--sub); cursor:pointer; user-select:none; }
  #viewOpts .vopt[hidden] { display:none; }
  #svg .ovlZone { fill:var(--accent); fill-opacity:0.08; stroke:var(--accent); stroke-opacity:0.45; stroke-width:1.5; stroke-dasharray:6 4; }
  #figList li .pl { display:flex; align-items:center; gap:var(--sp-3); font-size:var(--fs-xs); line-height:1.25; color:var(--sub); }
  #figList li .pl .bar { flex:0 0 56px; height:4px; border-radius:2px; background:var(--line2); overflow:hidden; }
  #figList li .pl .bar i { display:block; height:100%; background:var(--warn-line); }
  #figList li .pl[data-st="ok"] .bar i { background:var(--ok); }
  #figList li .pl[data-st="warn"] .t { color:var(--warn); }
  #wsBox #drList > li.on { background:none; }                              /* 지금 도면: 바탕 없이 글자만(열린 그림은 결과물 쪽에 표시) */
  #drList > li.on > b { color:var(--accent2); font-weight:600; }
  #grpChips { display:flex; flex-wrap:wrap; gap:var(--sp-2); margin-top:var(--sp-4); }
  #grpChips button { height:var(--h-xs); padding:0 var(--sp-4); border-radius:var(--r-pill); font-size:var(--fs-sm); }
  /* 파일 끌어 놓기: 놓을 수 있는 곳 위에 파일을 끌고 오면 테두리로 알린다 */
  .dropping { outline:2px dashed var(--accent) !important; outline-offset:-3px; background:var(--accent-bg) !important; }

</style>
