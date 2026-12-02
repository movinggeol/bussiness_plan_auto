<!-- 확인 창(#askDlg). 정적 템플릿이고 동작은 src/legacy/01_state.js 의 ask() 가 붙인다(docs/vue_ui.md 3장). -->
<!-- 브라우저 기본 확인창(confirm) 대신 쓴다(2026-12-02 사용자 점검: 앱에 내장된 브라우저에서는 기본 확인창이 저절로 취소되어 복원이 되지 않았다) -->
<template>
<dialog id="askDlg">
  <h2>확인</h2>
  <div class="qbody"><p id="askText"></p></div>
  <div class="foot"><span class="msgtxt"></span><button id="askOk" class="primary">확인</button><button id="askNo">취소</button></div>
</dialog>
</template>
