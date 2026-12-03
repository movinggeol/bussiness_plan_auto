<!-- 다른 고객사에서 복사 창(#cpDlg). 정적 템플릿이고 동작은 src/legacy/34_company_copy.js 가 붙인다(docs/vue_ui.md 3장, docs/company_copy.md). -->
<!-- 2026-12-03 사용자 결정: 고객사 등록은 새 고객사만, 복사는 이미 만든 고객사에서 이 창으로 한다 -->
<template>
<dialog id="cpDlg">
  <h2>다른 고객사에서 복사</h2>
  <div class="qbody">
    <div class="cgrid">
      <!-- 원본 고객사는 선택 상자 대신 팝업에서 그룹별로 고른다(2026-12-03 사용자 요청: 고객사가 많아 긴 목록이 되었다) -->
      <label for="cpFromBtn">원본 고객사</label><button id="cpFromBtn" type="button" title="원본 고객사를 선택합니다"></button><input type="hidden" id="cpFrom">
      <label>가져올 것</label>
      <div class="ticks">
        <label><input type="checkbox" checked disabled> 설비 기준정보</label>
        <label><input type="checkbox" id="cpDrawings"> 도면(그림과 배치)</label>
        <label><input type="checkbox" id="cpHw"> HW 구성도·수집 구성</label>
      </div>
    </div>
    <ul id="cpPlan" class="msg"></ul>
  </div>
  <div class="foot"><span id="cpMsg" class="msgtxt"></span><button id="cpOk" class="primary">복사</button><button id="cpClose">닫기</button></div>
</dialog>
</template>

<style>
  #cpFromBtn { min-width:0; text-align:left; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  #cpFromBtn::after { content:" ▾"; color:var(--sub); }
  /* 원본 고객사 팝업(cpPickFrom): 왼쪽 고객사 목록처럼 그룹 머리(누르면 접고 편다)와 그 고객사 */
  .hwPop.coPick { width:min(460px, calc(100vw - 24px)); }
  .hwPop.coPick input[type=search] { width:100%; box-sizing:border-box; }
  .hwPop.coPick .coTree { display:flex; flex-direction:column; max-height:min(60vh, 420px); overflow:auto; margin-top:var(--sp-3); }
  .hwPop.coPick .coTree button { display:flex; flex-direction:column; align-items:flex-start; flex:none; height:auto; min-width:0; padding:var(--sp-2) var(--sp-4);
    border:0; border-radius:var(--r-sm); background:none; text-align:left; }
  .hwPop.coPick .coTree button:hover { background:var(--hover); }
  .hwPop.coPick .coTree .grp { flex-direction:row; align-items:baseline; color:var(--sub); font-size:var(--fs-sm); font-weight:600; }
  .hwPop.coPick .coTree .grp + .grp { border-top:1px solid var(--line2); }
  .hwPop.coPick .coTree .grp::before { content:"▾"; display:inline-block; width:var(--fold-w); font-size:var(--fs-xs); font-weight:normal; }
  .hwPop.coPick .coTree .grp.shut::before { content:"▸"; }
  .hwPop.coPick .coTree .grp .cnt { margin-left:var(--sp-3); font-weight:normal; color:var(--mute); }
  .hwPop.coPick .coTree .co { max-width:100%; }
  .hwPop.coPick .coTree .co.inGroup { padding-left:calc(var(--fold-w) + var(--sp-4)); }
  .hwPop.coPick .coTree .co.on { background:var(--pick); }
  .hwPop.coPick .coTree .co b, .hwPop.coPick .coTree .co small { max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .hwPop.coPick .coTree .co small { color:var(--sub); font-size:var(--fs-xs); }
  .hwPop.coPick .coTree .empty { margin:var(--sp-4); color:var(--sub); }
</style>
