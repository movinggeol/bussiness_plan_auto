<!-- 사업계획서 값 가져오기 창(#impDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="impDlg">
  <h2>사업계획서 값 가져오기</h2>
  <div class="qbody">
    <p class="sub">사업계획서에서 수정한 설비 값을 기준정보로 가져옵니다. 가져온 뒤 반영하면 다른 표와 그림도 맞춰집니다.</p>
    <p id="impBase" class="sub"></p>
    <ul id="impList" class="rv"></ul>
    <ul id="impNotes" class="msg"></ul>
  </div>
  <div class="foot"><span id="impMsg"></span><button id="impAll">모두 선택</button>
    <button id="impOk" class="primary">가져오기</button><button id="impClose">닫기</button></div>
</dialog>
</template>
