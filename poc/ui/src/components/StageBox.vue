<!-- 가운데 작업판: 도구 줄과 그림(설치 위치도, 데이터 집계 포인트, HW 구성도) 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
  <section id="stageBox">
    <div id="tools">
      <span id="boardName"></span>
      <!-- 도면 작업판 하나에 두 단계(2026-11-30 사용자 결정: 설치 위치도와 데이터 집계 포인트를 하나로. 먼저 설치 위치, 다음에 집계 포인트).
           고른 단계의 것만 고친다(편집 필터). 보기 필터: ① 에서 집계 원을 흐리게 겹쳐 보기, ② 에서 설비 표시를 끄고 집계 원만 보기 -->
      <span id="drTabs" class="tabs steps"><button id="tabLayout" class="on" title="도면에 설비를 배치합니다">① 설치 위치</button><button id="tabCollect" title="집계 포인트와 연결을 봅니다(변경은 '수정')">② 집계 포인트</button></span>
      <span id="viewOpts"><label class="vopt" id="viewZonesRow" title="집계 포인트를 흐리게 겹쳐 봅니다(보기 전용)"><input type="checkbox" id="viewZones"> 집계 보기</label></span>
      <!-- 도구 줄(2026-11-26 사용자 요청: 단추가 흩어져 처음 쓰는 사람이 불편하다. 모을 것은 모으고, 묶음 단추를 누르면 세부 단추가 뜨게).
           한 줄: 이름, 탭(또는 구성·위치 다듬기), 편집(실행 취소·다시 실행), 그 작업판의 도구, 오른쪽 끝 "그림 ▾"(새 창으로 띄우기, 버전, 이미지 파일 다운로드·업로드).
           PPT 다운로드·업로드는 화면에서 뺐다(2026-12-04 사용자 지시: PPT 는 빼고 이미지 파일로만. docs/figure_image.md).
           설치 위치도의 표시 방식·지시선·크기는 "표시 ▾" 안에, HW 구성도의 자동 정렬은 "자동 정렬 ▾" 안에 둔다. 장소로 놓기는 설비 표 아래(수량을 넣은 다음 단계)로 옮겼다 -->
      <span id="hwTools" class="tgrp" hidden>
      <span class="grp edit"><button id="hwUndo" title="실행 취소 (Ctrl+Z)" disabled>↶ 실행 취소</button><button id="hwRedo" title="다시 실행 (Ctrl+Y)" disabled>↷ 다시 실행</button></span>
      <!-- "공정" 단추는 '수정' 창의 "공정 목록"으로 옮겼다(2026-12-01 사용자 요청) -->
      <!-- 2.8 표준연계는 HW 구성도 제목 옆 단추로 연다(2026-12-01 사용자 요청: 왼쪽 목록에 따로 두지 않는다) -->
      <button id="stdBtn" title="2.8 표준연계 그림을 수정합니다">표준연계</button>
      <!-- 이름 "수정"(2026-11-26 사용자 요청: "데이터 수집 구성"은 창 이름이라 단추에 맞지 않는다). 좌표 방식('수정2', 2026-12-02, docs/hw_canvas_plan.md)으로 연다.
           위치 조정 방식의 기존 '수정'은 없앴다(2026-12-04 사용자 지시: '수정'을 없애고 '수정2'를 '수정'으로) -->
      <button id="colBtn" title="수집 그룹과 그림 구성을 수정합니다">수정</button>
      <span class="mnu files"><button class="mbtn" title="그림 보기·버전, 이미지 주고받기" aria-haspopup="true" aria-expanded="false">그림 ▾</button><div class="mpop" hidden>
        <div class="msec">그림</div><button id="hwRenderLay" title="설치 위치도를 새 창에 엽니다" hidden>새 창으로 띄우기 · 설치 위치도</button><button id="hwRender" title="그림을 만들어 새 창에 엽니다">새 창으로 띄우기</button><button class="verBtn" title="이 그림의 버전을 봅니다">버전</button>
        <div class="msec">이미지 파일</div><button class="figDown" title="이 그림을 PNG로 받습니다">다운로드</button><button class="figUp" title="고친 그림을 사업계획서에 넣습니다">업로드</button>
        <!-- 넣을 그림 고르기(2026-12-07 사용자 요청: 자동 그림과 올린 그림을 함께 관리). 올린 그림이 있을 때만 보이고, 골라도 올린 그림은 지우지 않는다 -->
        <div class="figUse" hidden><div class="figHead">사업계획서에 넣을 그림</div><label title="작업판에서 그린 그림을 넣습니다"><input type="radio" name="figUseHw" value="auto">자동 그림</label><label title="올린 그림 파일을 넣습니다"><input type="radio" name="figUseHw" value="up">올린 그림</label></div>
        <div class="figNow" hidden></div><button class="figShow" title="올린 그림을 작업판에 띄웁니다" hidden>올린 그림 보기</button><button class="figRevert" title="올린 그림 파일을 지웁니다" hidden>올린 그림 지우기</button></div></span>
      </span>
      <span id="layTools" class="tgrp">
      <span class="grp edit"><button id="undo" title="실행 취소 (Ctrl+Z)" disabled>↶ 실행 취소</button><button id="redo" title="다시 실행 (Ctrl+Y)" disabled>↷ 다시 실행</button></span>
      <span class="mnu keep"><button class="mbtn" title="설비 표시 방식과 크기를 정합니다" aria-haspopup="true" aria-expanded="false">표시 ▾</button><div class="mpop form" hidden>
        <label>표시 방식 <select id="style" title="도면 위 설비 표시 방식">
          <option value="dot">번호 표시</option>
          <option value="photo">번호+이미지</option>
          <option value="card">번호+이미지(지시선)</option>
        </select></label>
        <label>지시선 <select id="leader" title="지시선 모양">
          <option value="dash">지시선 점선</option>
          <option value="solid">지시선 직선</option>
        </select></label>
        <label class="rng" title="도면 위 설비 표시 크기">크기 <input type="range" id="cardSize" min="20" max="240" step="2"><button id="cardAuto" title="도면·방 크기에 맞춘 크기로 되돌립니다">자동</button></label></div></span>
      <select id="addEl" title="제목, 색 설명, 설비 목록을 도면에 배치합니다">
        <option value="">도면 요소 추가</option>
        <option value="text">제목</option>
        <option value="key">신규·기존 범례</option>
        <option value="list">설치 장비 목록</option>
      </select>
      <span class="mnu files"><button class="mbtn" title="그림 보기·버전, 이미지 주고받기" aria-haspopup="true" aria-expanded="false">그림 ▾</button><div class="mpop" hidden>
        <div class="msec">그림</div><button id="render" title="설치 위치도를 새 창에 엽니다">새 창으로 띄우기 · 설치 위치도</button><button id="renderCol" title="데이터 집계 포인트를 새 창에 엽니다">새 창으로 띄우기 · 데이터 집계 포인트</button><button class="verBtn" title="이 그림의 버전을 봅니다">버전</button>
        <div class="msec">이미지 파일</div><button class="figDown" title="이 그림을 PNG로 받습니다">다운로드</button><button class="figUp" title="고친 그림을 사업계획서에 넣습니다">업로드</button>
        <!-- 넣을 그림 고르기(2026-12-07 사용자 요청: 자동 그림과 올린 그림을 함께 관리). 올린 그림이 있을 때만 보이고, 골라도 올린 그림은 지우지 않는다 -->
        <div class="figUse" hidden><div class="figHead">사업계획서에 넣을 그림</div><label title="작업판에서 그린 그림을 넣습니다"><input type="radio" name="figUseLay" value="auto">자동 그림</label><label title="올린 그림 파일을 넣습니다"><input type="radio" name="figUseLay" value="up">올린 그림</label></div>
        <div class="figNow" hidden></div><button class="figShow" title="올린 그림을 작업판에 띄웁니다" hidden>올린 그림 보기</button><button class="figRevert" title="올린 그림 파일을 지웁니다" hidden>올린 그림 지우기</button></div></span>
      </span>
    </div>
    <div id="stageWrap">
      <div id="stage"><svg id="svg" xmlns="http://www.w3.org/2000/svg"></svg></div>
      <div id="hwStage" hidden><div id="hwCanvas"><img id="hwImg" alt="HW 구성도" draggable="false"><svg id="hwSvg" xmlns="http://www.w3.org/2000/svg"></svg><div id="colBeforeView" hidden><img alt="수정 전 그림"><span>수정 전</span></div></div><p id="hwEmpty" hidden></p></div>
      <div id="zoom">
        <button id="zoomOut" title="축소">−</button>
        <button id="zoomReset" title="화면에 맞춤">100%</button>
        <button id="zoomIn" title="확대">+</button>
      </div>
      <!-- 올린 그림 보기(2026-12-04 사용자 요청: 업로드한 그림을 흰 도화지에 띄워 본다). 올린 그림이 있으면 작업판 위에 덮어 보이고,
           "자동 그림 보기"로 작업판(도구가 그린 그림)으로 돌아간다. 휠로 확대·축소, 끌어서 이동 -->
      <div id="figView" hidden><div id="figViewBar"><span id="figViewName"></span><button id="figViewAuto" title="도구가 그린 그림을 봅니다">자동 그림 보기</button></div>
        <div id="figViewPane"><img id="figViewImg" alt="올린 그림" draggable="false"></div></div>
      <div id="placeHint" hidden></div>
      <div id="notice" hidden></div>
    </div>
  </section>
</template>

<style>
  /* ---- 가운데: 위쪽에 작업판 도구 줄, 아래에 도면 ---- */
  #stageBox { position:relative; overflow:hidden; display:flex; flex-direction:column; }
  /* 올린 그림 보기(2026-12-04): 작업판 위에 흰 도화지로 덮는다. 위쪽 띠에 파일 이름과 "자동 그림 보기" */
  #figView { position:absolute; inset:0; z-index:15; display:flex; flex-direction:column; background:var(--panel2); }
  #figView[hidden] { display:none; }
  #figViewBar { display:flex; align-items:center; gap:var(--sp-3); padding:var(--sp-1) var(--sp-4); border-bottom:1px solid var(--line2); background:var(--panel); font-size:var(--fs-md); }
  #figViewPane { position:relative; flex:1; overflow:hidden; cursor:grab; background:#fff; }
  #figViewPane.drag { cursor:grabbing; }
  #figViewImg { position:absolute; left:0; top:0; max-width:none; user-select:none; box-shadow:0 0 0 1px var(--line2); image-rendering:auto; }
  /* 도구 줄은 두 줄이다. 첫 줄: 작업판 이름, 탭, 오른쪽에 그림 메뉴. 둘째 줄: 편집 도구(실행 취소, 표시 방식, 요소 배치 등) */
  #tools { display:flex; flex-wrap:wrap; align-items:center; column-gap:var(--sp-3); row-gap:0; padding:var(--sp-1) var(--sp-4); border-bottom:1px solid var(--line2); background:var(--panel2); }
  #tools > *, #tools .tgrp > * { margin-block:1px; }
  #tools { position:relative; z-index:20; }
  #listBox h2 .mnu .mpop { left:auto; right:0; }
  #listBox h2 .mpop > button { justify-content:flex-start; text-align:left; border:0; background:none; height:var(--h); padding:0 var(--sp-4); font-size:var(--fs-md); }
  #listBox h2 .mpop > button:hover { background:var(--hover); }
  /* 도구 줄은 한 줄(2026-11-26 사용자 요청): 묶음 단추(▾)를 누르면 아래로 세부 단추가 뜬다. 바깥을 누르거나 Esc 로 닫는다 */
  #tools .grp.edit { display:none; }   /* 실행 취소·다시 실행은 Ctrl+Z·Ctrl+Y 로 한다(2026-11-26 사용자 요청: 단추를 없앤다). 상태는 단추에 그대로 둔다 */
  #tools .grp.edit > button:first-child { border-radius:var(--r) 0 0 var(--r); }
  #tools .grp.edit > button:last-child { border-radius:0 var(--r) var(--r) 0; margin-left:-1px; }
  .mnu { position:relative; display:inline-flex; }
  .mnu.files { margin-left:auto; }
  .mnu:not(:has(.mpop > button:not([hidden]), .mpop label)) { display:none; }   /* 세부 단추가 모두 숨으면 묶음 단추도 숨긴다 */
  .mbtn[aria-expanded="true"] { background:var(--pick); border-color:var(--accent); }
  .mpop { position:absolute; top:calc(100% + 4px); left:0; z-index:40; display:flex; flex-direction:column; gap:var(--sp-1); min-width:180px; padding:var(--sp-3);
    background:var(--panel); border:1px solid var(--line); border-radius:var(--r-lg); box-shadow:var(--sh-2); }
  .mpop[hidden] { display:none; }
  .mnu.files .mpop { left:auto; right:0; }
  .mpop > button { justify-content:flex-start; text-align:left; border:0; background:none; height:var(--h); padding:0 var(--sp-4); }
  .mpop > button:hover { background:var(--hover); }
  .mpop .msec { padding:var(--sp-2) var(--sp-4) var(--sp-1); color:var(--sub); font-size:var(--fs-sm); }
  .mpop .msec:not(:first-child) { border-top:1px solid var(--line2); margin-top:var(--sp-2); padding-top:var(--sp-3); }
  .mpop .figNow { max-width:240px; padding:var(--sp-1) var(--sp-4); color:var(--sub); font-size:var(--fs-sm); overflow-wrap:anywhere; }   /* 올린 그림 안내 */
  .mpop .figUse { display:flex; flex-direction:column; }                      /* 넣을 그림 고르기(2026-12-07) */
  .mpop .figUse[hidden] { display:none; }
  .mpop .figHead { padding:var(--sp-1) var(--sp-4); color:var(--sub); font-size:var(--fs-sm); }
  .mpop .figUse label { display:flex; align-items:center; gap:var(--sp-3); height:var(--h); padding:0 var(--sp-4); cursor:pointer; }
  .mpop .figUse label:hover { background:var(--hover); }
  .mpop.form { min-width:260px; gap:var(--sp-3); }
  .mpop.form label { display:flex; align-items:center; justify-content:space-between; gap:var(--sp-4); color:var(--sub); font-size:var(--fs-md); }
  .mpop.form label:has(> select[hidden]) { display:none; }       /* 지시선은 번호+사진(지시선) 방식에서만 */
  .mpop.form select { min-width:150px; }
  #tools button, #tools select { height:var(--h-sm); padding:0 var(--sp-4); font-size:var(--fs-md); }
  #tools select { padding:0 var(--sp-3); }
  #tools label.rng { display:inline-flex; align-items:center; gap:var(--sp-3); color:var(--sub); font-size:var(--fs-md); }
  #tools label.rng input { width:84px; accent-color:var(--accent); }
  #cardAuto { padding:0 var(--sp-4); }
  #style, #addEl, #stdBtn { margin-left:var(--sp-3); }                               /* 도구 묶음 사이를 조금 띄운다(HW 는 제목 옆 '표준연계'부터) */
  .tgrp:not([hidden]) { display:contents; }
  #boardName { font-weight:bold; font-size:var(--fs); margin-right:var(--sp-2); }
  /* 작업판의 탭(설치 위치도 | 데이터 집계 포인트, 구성 | 위치 다듬기): 붙은 단추 두 개, 고른 탭은 on */
  .tabs { display:inline-flex; }
  .tabs button { border-radius:0; }
  .tabs button:first-child { border-radius:var(--r) 0 0 var(--r); }
  .tabs button:last-child { border-radius:0 var(--r) var(--r) 0; margin-left:-1px; }
  .tabs button.on { position:relative; }
  #stageWrap { flex:1; min-height:0; position:relative; background:var(--panel); }   /* 그림 밖도 배경색(회색으로 칠하지 않는다, 2026-11-24 사용자 요청) */
  #stage { position:absolute; inset:0; overflow:auto; display:flex; }
  /* 흰 바탕: 도면과 기본 여백(그림판의 캔버스). 작업판보다 작으면 가로·세로 가운데에 두고, 크면 auto 여백이 0 이 되어 위·왼쪽부터 스크롤된다 */
  #svg { display:block; flex:none; margin:auto; background:var(--paper); touch-action:none; overflow:visible; }   /* 배경에 놓을 때의 미리 보기가 캔버스 밖에도 보인다 */
  /* 도면 여러 장(2026-12-02): 고르지 않은 도면 틀(누르면 그 도면 편집), 이름표(왼쪽 위, 끌어 옮김), 끄는 동안의 지금 도면 윤곽 */
  #svg .frBox { fill:transparent; stroke:#9aa0aa; stroke-dasharray:6 4; vector-effect:non-scaling-stroke; cursor:pointer; }
  #svg .frBox:hover { stroke:var(--accent); }
  #svg .frLabel { fill:var(--sub); cursor:move; user-select:none; }
  #svg .frLabel.cur { fill:var(--accent); font-weight:bold; }
  #svg .frGhost { fill:none; stroke:none; pointer-events:none; }
  #svg .moving .frGhost { stroke:var(--accent); stroke-dasharray:6 4; vector-effect:non-scaling-stroke; }
  #svg .moving { opacity:0.85; }
  #zoom { position:absolute; right:var(--sp-6); bottom:var(--sp-6); display:flex; z-index:2; border-radius:var(--r); box-shadow:var(--sh-2); }
  #zoom button { min-width:var(--h); padding:0 var(--sp-4); border-radius:0; }
  #zoom button:first-child { border-radius:var(--r) 0 0 var(--r); }
  #zoom button:last-child { border-radius:0 var(--r) var(--r) 0; }
  #zoom button + button { margin-left:-1px; }
  #zoom button:hover { position:relative; }
  #zoomReset { min-width:60px; font-size:var(--fs-md); }
  #notice { position:absolute; left:50%; transform:translateX(-50%); bottom:60px; max-width:calc(100% - 40px); padding:var(--sp-4) var(--sp-6); background:var(--warn-bg);
    border:1px solid var(--warn-line); border-radius:var(--r); font-size:var(--fs-md); line-height:1.5; box-shadow:var(--sh-2); pointer-events:none; }
  #placeHint { position:absolute; left:var(--sp-5); top:var(--sp-5); max-width:calc(100% - 40px); padding:var(--sp-3) var(--sp-5); background:var(--panel); border:2px solid var(--accent);
    border-radius:var(--r); font-size:var(--fs-md); line-height:1.5; box-shadow:var(--sh-2); pointer-events:none; }
  /* 구성도(와 수집 그룹이 없을 때의 안내)를 가로·세로 가운데에 둔다. safe: 작업판보다 크면 위·왼쪽부터 끝까지 스크롤된다(설치 위치도의 #stage 와 같은 동작) */
  #hwStage { position:absolute; inset:0; overflow:auto; background:var(--panel); display:flex; flex-direction:column; justify-content:safe center; align-items:safe center; }
  #hwCanvas { position:relative; flex:none; }
  #hwCanvas.framed { outline:1px dashed var(--frame); }   /* 데이터 집계 포인트: 설치 위치도의 그림 영역(회색 점선)과 같게 */
  #hwImg, #hwSvg { position:absolute; left:0; top:0; width:100%; height:100%; user-select:none; }
  #hwSvg .hb { fill:transparent; stroke:transparent; cursor:move; }
  /* 수집 그룹 번호(화면에만, 수정 창의 그룹 카드와 같은 번호) */
  .zhint { fill:var(--sub); }   /* 빈 구역 안내(화면에만) */
  .gno { pointer-events:none; } .gno rect, #colPrevMark .gno rect { fill:var(--ink); stroke:none; opacity:0.85; } .gno text { fill:var(--on-ink); font-weight:700; }
  #hwSvg .hb:hover { stroke:#9aa0aa; stroke-dasharray:8 6; }
  #hwSvg .hb.on { stroke:#2e75b6; stroke-width:4; stroke-dasharray:12 6; fill:rgba(46,117,182,0.06); }
  #hwSvg .hb.part:hover { stroke:#2e75b6; stroke-dasharray:4 4; }
  #hwSvg .hi { fill:transparent; stroke:transparent; cursor:move; }
  #hwSvg { overflow:visible; }                     /* 데이터 집계 포인트: 그림 밖으로 옮긴 설비도 보인다 */
  #hwCanvas.framed.svgFrame { outline:none; }      /* 경계선은 작업판 위 #cFrame 이 그린다(설비가 나가면 넓어진다) */
  #cFrame { fill:none; stroke:#9aa0aa; stroke-dasharray:6 4; pointer-events:none; }
  #hwSvg .hi:hover, #hwSvg .hi.drag { stroke:#2e75b6; stroke-width:3; stroke-dasharray:8 5; }
  #hwSvg .hi.seg { fill:none; stroke-width:20; stroke:transparent; }
  #hwSvg .hi.seg:hover, #hwSvg .hi.seg.drag { stroke:rgba(46,117,182,0.35); stroke-dasharray:none; }
  #hwSvg .hi.on { stroke:#2e75b6; stroke-width:4; stroke-dasharray:none; fill:rgba(46,117,182,0.12); }   /* 데이터 집계 포인트: 고른 설비 */
  #hwSvg .hi.mate { stroke:#2e75b6; stroke-width:2; stroke-dasharray:4 3; }                                /* 고른 설비와 같은 영역의 설비 */
  #colZones li.on { box-shadow:inset 3px 0 0 var(--accent); }
  #hwSvg .hb.wr { cursor:ns-resize; } #hwSvg .hb.wr.ax-x { cursor:ew-resize; }
  #hwSvg .zr { fill:#fff; stroke:#2e75b6; stroke-width:2; vector-effect:non-scaling-stroke; }   /* 고른 틀의 크기 점(오른쪽·아래·모서리) */   /* 집계 원 선의 꺾이는 자리(끌어 옮긴다) */
  #hwSvg .hb.wr:hover, #hwSvg .hb.wr.on { stroke:#2e75b6; stroke-width:3; stroke-dasharray:none; fill:rgba(46,117,182,0.18); }
  #hwSvg .rs { fill:#fff; stroke:#2e75b6; stroke-width:3; vector-effect:non-scaling-stroke; }   /* 수정 창: 고른 집계 원의 크기 점 */
  #hwSvg .rs.e, #hwSvg .rs.w { cursor:ew-resize; } #hwSvg .rs.n, #hwSvg .rs.s { cursor:ns-resize; } #hwSvg .rs.se { cursor:nwse-resize; }
  #colZones li { flex-wrap:wrap; gap:var(--sp-2); }                 /* 좁은 왼쪽 칸: 원 이름은 한 줄, 그 아래 연결·단추 */
  #colZones li > span:first-child { flex:1 1 100%; }
  #colZones li select { flex:1 1 auto; min-width:0; }
  #colZoneBox .row { flex-wrap:wrap; gap:var(--sp-2); }
  #colZoneBox #colZoneNote { flex:1 1 100%; }
  #colZoneStyle { margin:var(--sp-2) 0 var(--sp-3); }                /* 고른 원의 모양: 색·투명도·외곽선 */
  #colZones li > #colZoneStyle { flex:1 1 100%; margin:var(--sp-2) 0 0; padding-top:var(--sp-3); border-top:1px dashed var(--line2); }   /* 고른 포인트 행 안에 펼친다(2026-12-01) */
  #colZoneStyle > span { display:flex; align-items:center; gap:var(--sp-3); min-width:0; }
  #colZoneStyle input[type=color] { width:44px; height:var(--h-xs); padding:0 2px; flex:none; }
  #colZoneStyle input[type=range] { flex:1 1 auto; min-width:0; }
  input[type=text].hexIn { width:92px; height:var(--h-xs); padding:0 var(--sp-3); flex:none; font:var(--fs-md) Consolas,monospace; text-transform:uppercase; }   /* 색 칸 옆 HEX 칸(공용, 설비 색상 창의 코드 칸과 같은 규격. .cgrid input 의 폭 100% 보다 앞선다) */
  input[type=text].hexIn:disabled { background:var(--panel2); color:var(--sub); }
  #colZoneStyle small { flex:none; color:var(--sub); white-space:nowrap; }
  #hwSvg .hb.lk { cursor:pointer; }
  #hwSvg .hb.ilk { cursor:pointer; fill:none; stroke:transparent; stroke-width:14px; vector-effect:non-scaling-stroke; pointer-events:stroke; stroke-linejoin:round; }   /* 지시선: 선 어디를 눌러도 고른다(2026-12-03) */
  #hwSvg .hb.ilk:hover, #hwSvg .hb.ilk.on { stroke:rgba(46,117,182,0.35); stroke-dasharray:none; fill:none; }                                                                       /* 누르면 고치는 통신 표기 */
  #hwSvg .hb.lk:hover { stroke:#2e75b6; stroke-dasharray:none; stroke-width:3; }
  #hwEmpty { padding:var(--sp-7); color:var(--sub); }
  #colDlg .colRight h3 { flex-wrap:wrap; white-space:nowrap; }
  #colDlg .colRight h3 .acts { margin-left:auto; display:flex; gap:var(--sp-2); }
  #colDlg .colRight h3 .acts button { height:var(--h-xs); padding:0 var(--sp-3); font-size:var(--fs-sm); font-weight:normal; }
  /* 메모 ▾(2026-12-02, docs/hw_notes.md): 미리 보기 머리의 펼침 메뉴(메모 추가·메모 관리) */
  #colNoteMnu .mpop { left:auto; right:0; min-width:140px; font-weight:normal; }
  #colDlg .colRight h3 .acts #colNoteMnu .mpop > button { height:var(--h); justify-content:flex-start; border:0; background:none; font-size:var(--fs-md); }
  #colDlg .colRight h3 .acts #colNoteMnu .mpop > button:hover { background:var(--hover); }
  #hwStage.notePlace #hwSvg, #hwStage.linkPick #hwSvg .hb { cursor:crosshair; }   /* 메모 둘 자리·지시선 이을 상자를 누르는 동안 */
  /* 메모 글 편집(2026-12-02 사용자 결정: 고른 글자만 색·굵게): 메모 위에 겹친 편집 칸과 그 위의 색 막대 */
  .noteRich { position:fixed; z-index:41; box-sizing:border-box; padding:6px 8px; border:2px solid var(--accent); outline:none; overflow:auto;
              text-align:center; line-height:1.25; white-space:pre-wrap; }
  .noteBar { position:fixed; z-index:42; display:flex; align-items:center; gap:var(--sp-1); padding:var(--sp-1); background:var(--ink); border-radius:var(--r); box-shadow:var(--sh-2); }
  .noteBar button { height:var(--h-sm); padding:0 var(--sp-3); border:0; border-radius:var(--r-sm); background:transparent; color:var(--on-ink); font-size:var(--fs-sm); }
  .noteBar button:hover { background:var(--ink2); }
  .noteBar button.sw { width:20px; padding:0; border:2px solid var(--on-ink); }
  .noteBar .hexIn { width:78px; height:var(--h-sm); box-sizing:border-box; padding:0 var(--sp-2); border:1px solid var(--ink2); border-radius:var(--r-sm); font-size:var(--fs-sm); }
  .noteBar .lbl { padding:0 var(--sp-2); color:var(--on-ink); opacity:0.75; font-size:var(--fs-sm); }
  #noteMgrDlg { width:min(860px, calc(100vw - 24px)); }
  #noteMgrTbl { width:100%; border-collapse:collapse; font-size:var(--fs-md); }
  #noteMgrTbl th, #noteMgrTbl td { padding:var(--sp-2) var(--sp-3); border-bottom:1px solid var(--line2); text-align:left; vertical-align:top; }
  #noteMgrTbl th { color:var(--sub); font-weight:600; background:var(--panel2); }
  #noteMgrTbl td.txt button { height:auto; padding:0; border:0; background:none; color:var(--accent2); text-align:left; white-space:normal; }
  #noteMgrTbl .lk { display:inline-flex; align-items:center; gap:2px; margin:0 var(--sp-2) var(--sp-1) 0; padding:0 var(--sp-2); border:1px solid var(--line); border-radius:var(--r-pill); }
  #noteMgrTbl .lk button { height:18px; padding:0 4px; border:0; background:none; color:var(--sub); }
  #colDlg .colRight h3 .tabs button { height:var(--h-xs); font-size:var(--fs-sm); font-weight:normal; }
  #colDlg .colRight > #colMoveBox { flex:1 1 auto; min-height:360px; display:flex; }
  #colDlg .colRight > #colMoveBox[hidden] { display:none; }
  #colDlg #colMoveBox #hwStage { position:relative; flex:1 1 auto; height:auto; min-height:0; border:1px solid var(--line2); background:var(--panel); }   /* 작업판 그림을 창 안에 옮겨 와서 다듬는다(남은 높이를 다 쓴다) */
  #hwMini { position:fixed; z-index:30; display:flex; gap:var(--sp-1); padding:var(--sp-1); background:var(--ink); border-radius:var(--r); box-shadow:var(--sh-2); }
  #hwMini button { height:var(--h-sm); padding:0 var(--sp-4); border:0; border-radius:var(--r-sm); background:transparent; color:var(--on-ink); font-size:var(--fs-md); white-space:nowrap; }
  #hwMini button:hover { background:var(--ink2); }
  .eqTable.compact { width:100%; }
  .eqTable.compact .nmc { white-space:normal; width:99%; }
  .eqTable.compact .use { display:block; color:var(--sub); font-size:var(--fs-xs, 11px); font-weight:normal; }
  .eqTable.compact .use.none { color:var(--warn, #b26a00); }
  .eqTable.compact tr.eq.armed td { background:var(--accent-bg, #eef4fb); }
  #hwMini button.danger { color:var(--bad-on-ink); }
  #hwMini button.sep { margin-left:var(--sp-4); }   /* 빨간 단추(제외·삭제)는 다른 단추와 떼어 둔다(2026-12-01) */
  #hwMini button:focus-visible { outline-color:var(--on-ink); outline-offset:-2px; }
  .noteEdit { position:fixed; z-index:41; box-sizing:border-box; padding:4px; border:2px solid var(--accent); border-radius:0; resize:none; text-align:center;
    font-family:inherit; line-height:1.25; outline:none; overflow:auto; }   /* 메모 글을 그 자리에서 고치는 칸(2026-12-01 사용자 요청) */
  .sideNote { position:fixed; z-index:41; max-width:240px; width:max-content; padding:var(--sp-2) var(--sp-4); background:var(--warn-bg); border:1px solid var(--warn-line); border-radius:var(--r);
    color:var(--warn); font-size:var(--fs-sm); line-height:1.4; box-shadow:var(--sh-2); pointer-events:none; }   /* 화면 요소 옆 작은 알림(sideNote) */
  .hwPop { position:fixed; z-index:40; min-width:220px; max-width:360px; background:var(--panel); border:1px solid var(--line); border-radius:var(--r-lg);
           box-shadow:var(--sh-2); padding:var(--sp-4); font-size:var(--fs-md); }
  .hwPop h4 { margin:0 0 var(--sp-4); font-size:var(--fs-md); }
  /* 팝업 머리(2026-12-02 사용자 요청: 메모 형태 같은 팝업이 미리 보기를 가린다): 제목이 있는 팝업은 제목 줄을 창 머리글처럼 두고 끌어 옮긴다(hwPopDrag).
     내용이 길어 팝업 안이 스크롤되어도 머리는 위에 남는다 */
  .hwPop > h4.popHead { position:sticky; top:calc(-1 * var(--sp-4)); z-index:1; margin:calc(-1 * var(--sp-4)) calc(-1 * var(--sp-4)) var(--sp-4);
                        padding:var(--sp-3) var(--sp-4); background:var(--panel2); border-bottom:1px solid var(--line2); border-radius:var(--r-lg) var(--r-lg) 0 0;
                        cursor:move; user-select:none; touch-action:none; }
  /* 도구줄 묶음 메뉴(추가 ▾·원복 ▾): 도구줄과 같은 어두운 바탕과 단추로 누른 단추 바로 아래에 펼친다(2026-12-02 사용자 지적: 흰 팝업이 도구줄과
     어울리지 않았다). 제목은 누른 단추가 대신하므로 두지 않는다 */
  .hwPop.menu { display:flex; flex-direction:column; gap:var(--sp-1); min-width:0; padding:var(--sp-1); background:var(--ink); border:0; border-radius:var(--r); }
  .hwPop.menu .opt { height:var(--h-sm); padding:0 var(--sp-5) 0 var(--sp-4); border:0; border-radius:var(--r-sm); background:transparent; color:var(--on-ink);
                     justify-content:flex-start; text-align:left; white-space:nowrap; }
  .hwPop.menu .opt:hover { background:var(--ink2); }
  .hwPop.menu .opt:focus-visible { outline-color:var(--on-ink); outline-offset:-2px; }
  #hwMini button[aria-expanded="true"] { background:var(--ink2); }
  .hwPop .opts { display:flex; flex-wrap:wrap; gap:var(--sp-3); margin-bottom:var(--sp-4); }
  .hwPop .opt { height:var(--h-sm); padding:0 var(--sp-4); border-radius:var(--r-pill); font-size:var(--fs-md); }
  .hwPop .opt.on { background:var(--accent); color:var(--on-accent); border-color:var(--accent); }
  .hwPop .row { display:flex; gap:var(--sp-3); }
  .hwPop .row input { flex:1; min-width:0; height:var(--h); padding:0 var(--sp-4); border:1px solid var(--line); border-radius:var(--r-sm); font:inherit; }
  .hwPop textarea { width:100%; height:150px; resize:vertical; font:inherit; padding:var(--sp-3) var(--sp-4); border:1px solid var(--line); border-radius:var(--r-sm); box-sizing:border-box; }
  .hwPop ul { list-style:none; margin:0 0 var(--sp-4); padding:0; max-height:260px; overflow:auto; }
  .hwPop li { display:flex; align-items:center; gap:var(--sp-4); padding:var(--sp-2) var(--sp-3); border-radius:var(--r-sm); cursor:pointer; }
  .hwPop li:hover { background:var(--pick); }
  .hwPop li.off { opacity:.45; cursor:default; }
  .hwPop li.off:hover { background:none; }
  .hwPop li img { width:28px; height:22px; object-fit:contain; }
  .hwPop li small { margin-left:auto; color:var(--sub); white-space:nowrap; }
  .hwPop .foot { display:flex; justify-content:flex-end; gap:var(--sp-3); margin-top:var(--sp-4); padding:0; border:0; background:none; }
  .hwPop .sub { margin:0 0 var(--sp-3); color:var(--sub); font-size:var(--fs-sm); }
  /* 묶음별 단추 팝업(연결 기기 붙일 곳 등, 2026-11-30): 묶음 제목, 그룹 이름 아래 단추 줄 */
  .hwPop.wide { max-width:480px; max-height:70vh; overflow:auto; }
  .hwPop .sec { margin:var(--sp-4) 0 var(--sp-3); color:var(--sub); font-size:var(--fs-sm); font-weight:600; }
  .hwPop .grp { margin:0 0 var(--sp-3); }
  .hwPop .grp > span { display:block; margin-bottom:var(--sp-2); font-size:var(--fs-sm); }
  .hwPop .grp .opts { margin-bottom:0; }
  .hwPop select.place { width:100%; height:var(--h); margin-bottom:var(--sp-2); }
  /* 연결 기기 팝업(2026-12-02): 붙일 곳·배치할 자리·선 붙는 쪽을 한 줄의 칸으로, 고치기의 묶음 단추는 아래에 하위 단추를 펼친다 */
  /* 메모 형태 창(2026-12-02): 항목 이름 | 종류(붙은 단추) | 색 의 세 열로 줄을 맞춘다 */
  .hwPop.shape { max-width:560px; }
  .hwPop .shapeGrid { display:grid; grid-template-columns:max-content max-content max-content; gap:var(--sp-4) var(--sp-6); align-items:center; }
  .hwPop .shapeGrid .hd { color:var(--sub); font-size:var(--fs-sm); }
  .hwPop .shapeGrid .lb { font-size:var(--fs-sm); font-weight:600; }
  .hwPop .shapeGrid .tabs .opt { border-radius:0; }
  .hwPop .shapeGrid .tabs .opt:first-child { border-radius:var(--r) 0 0 var(--r); }
  .hwPop .shapeGrid .tabs .opt:last-child { border-radius:0 var(--r) var(--r) 0; }
  .hwPop .shapeGrid .tabs .opt + .opt { margin-left:-1px; }
  .hwPop .shapeGrid .clr { display:flex; align-items:center; gap:var(--sp-3); }
  .hwPop .shapeGrid .clr input[type="color"] { width:32px; height:var(--h-sm); padding:0 var(--sp-1); }
  .hwPop .shapeGrid .clr.on input[type="color"] { outline:2px solid var(--accent); outline-offset:1px; }
  .hwPop .shapeGrid .clr .hexIn { width:84px; }
  .hwPop .pair { display:grid; grid-template-columns:minmax(0, 3fr) minmax(0, 2fr) minmax(0, 1.4fr); gap:var(--sp-4); }
  .hwPop .pair label { display:flex; flex-direction:column; min-width:0; }
  .hwPop .pair .sec { margin:0 0 var(--sp-2); }
  .hwPop .pair.q4 { grid-template-columns:minmax(0, 2.4fr) minmax(0, 2.4fr) minmax(0, 1fr) minmax(0, 0.8fr); }   /* 연결 기기: 붙일 곳·자리·선·수량(가장 긴 항목 폭에 맞춘 비율) */
  .hwPop.wide:has(> .pair.q4) { max-width:560px; }   /* 네 칸이면 넓힌다(480px 에서 '틀 아래(틀은 감싸지 않음)'이 잘렸다, 2026-12-02 화면 확인) */
  .hwPop .pair.q2 { grid-template-columns:minmax(0, 3fr) minmax(0, 2fr); }   /* 사람 입력 그룹: 붙일 곳·자리 */
  .hwPop .pair small { margin-top:calc(-1 * var(--sp-1)); color:var(--sub); font-size:var(--fs-sm); }
  .hwPop .grpBtn[aria-expanded="true"] { background:var(--pick); border-color:var(--accent); }
  .hwPop .opts.sub { margin-top:calc(-1 * var(--sp-2)); padding:var(--sp-3); border-radius:var(--r-sm); background:var(--panel2); }

</style>
