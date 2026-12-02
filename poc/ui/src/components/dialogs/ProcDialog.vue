<!-- 공정 창(#procDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="procDlg">
  <h2>공정</h2>
  <div class="qbody">
    <p class="sub">고객사의 공정 목록입니다. 수집 그룹의 공정으로 선택하고, 공정별 그림에는 그룹이 쓰는 공정이 이 순서로 나옵니다. 왼쪽 손잡이를 끌어 순서를 바꿉니다.</p>
    <ul id="procList"></ul>
    <div class="row"><button id="procAdd" title="공정을 추가합니다">공정 추가</button></div>
  </div>
  <div class="foot"><span id="procMsg" class="msgtxt"></span><button id="procSave" class="primary">저장</button><button id="procClose">닫기</button></div>
</dialog>
</template>
