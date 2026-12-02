<!-- 그룹 지정 창(#grpDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 고객사 그룹 지정·그룹 이름 바꾸기(2026-11-27 사용자 요청: 고객사끼리 자율적으로 묶는다). 그룹은 작업 폴더의 company_groups.json -->
<template>
<dialog id="grpDlg">
  <h2 id="grpTitle">그룹 지정</h2>
  <div class="qbody">
    <div class="mgrid1"><label>그룹 이름 <input id="grpName" maxlength="60" placeholder="새 그룹 이름"></label></div>
    <div id="grpChips"></div>
    <p class="sub" id="grpHint">있는 그룹을 누르거나 새 이름을 넣습니다. 비워 두면 그룹에서 제외합니다.</p>
  </div>
  <div class="foot"><span id="grpMsg" class="msgtxt"></span><button id="grpOk" class="primary">저장</button><button id="grpClose">닫기</button></div>
</dialog>
</template>
