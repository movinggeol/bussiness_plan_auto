<!-- 버전 창(#verDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="verDlg">
  <h2>버전</h2>
  <div class="qbody">
    <p class="sub" id="verSub"></p>
    <div class="row"><input id="verNote" maxlength="200" placeholder="메모(선택)"> <button id="verSave" title="지금 상태를 버전으로 남깁니다">지금 상태 저장</button></div>
    <table id="verTable"><thead><tr><th>버전</th><th>시각</th><th>출처</th><th>메모</th><th></th></tr></thead><tbody></tbody></table>
  </div>
  <div class="foot"><span id="verMsg" class="msgtxt"></span><button id="verClose">닫기</button></div>
</dialog>
</template>
