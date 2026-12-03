<!-- 데이터 관리 창(#manageDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="manageDlg">
  <h2>데이터 관리</h2>
  <div class="qbody">
    <h3>변경 기록(지운 것, 누가·어느 창에서)</h3>
    <ul id="mgHistory" class="msg rows"></ul>
    <h3>삭제한 설비</h3>
    <ul id="mgRemoved" class="msg rows"></ul>
    <h3>설비 이미지</h3>
    <ul id="mgImages" class="msg rows"></ul>
    <h3>기준정보 백업(기준정보를 바꾸기 전에 자동 저장)</h3>
    <ul id="mgBackups" class="msg rows"></ul>
  </div>
  <div class="foot"><span id="manageMsg"></span><button id="manageClose">닫기</button></div>
</dialog>
</template>
