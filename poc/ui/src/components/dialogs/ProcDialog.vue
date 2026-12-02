<!-- 공정 창(#procDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="procDlg">
  <h2>공정</h2>
  <div class="qbody">
    <p class="sub">HW 구성도를 공정별 열로 그릴 때의 열입니다. 공정마다 '+ 집계 장치'·'+ 입력 장치' 자리가 생깁니다. 왼쪽 손잡이를 끌어 순서를 바꿉니다.</p>
    <ul id="procList"></ul>
    <div class="row"><button id="procAdd" title="공정을 추가합니다">공정 추가</button></div>
  </div>
  <div class="foot"><span id="procMsg" class="msgtxt"></span><button id="procSave" class="primary">저장</button><button id="procClose">닫기</button></div>
</dialog>
</template>
