<!-- 도면 추가 창(#drDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="drDlg">
  <h2 id="drTitle">도면 추가</h2>
  <div class="qbody">
    <div class="mgrid1">
      <label>이름 <input id="drName" maxlength="60" placeholder="예: 도면 (2)"></label>
      <label id="drFileRow">그림 <input id="drFile" type="file" accept=".png,.jpg,.jpeg,.pdf"></label>
    </div>
    <p class="sub" id="drDropHint">그림 파일을 이 창에 끌어 놓아도 됩니다.</p>
  </div>
  <div class="foot"><span id="drMsg" class="msgtxt"></span><button id="drOk" class="primary">저장</button><button id="drClose">닫기</button></div>
</dialog>
</template>
