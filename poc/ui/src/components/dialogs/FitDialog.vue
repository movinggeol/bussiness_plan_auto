<!-- 도면 크기 변경 창(#fitDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="fitDlg">
  <h2>도면 크기 변경</h2>
  <div class="qbody">
    <p id="fitText"></p>
    <p id="fitWarn"></p>
  </div>
  <div class="foot"><span class="fill"></span><button id="fitOk" class="primary">크기에 맞춰 옮기기</button><button id="fitKeep">그대로 두기</button></div>
</dialog>
</template>
