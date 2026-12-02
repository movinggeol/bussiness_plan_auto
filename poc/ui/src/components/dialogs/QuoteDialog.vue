<!-- 견적서 창(#quoteDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="quoteDlg">
  <h2>견적서</h2>
  <div class="qbody">
    <p class="sub">견적서를 수정한 뒤 기준정보를 다시 만들면 명칭·모델명·단가·규격이 바뀝니다. 수량·이미지는 그대로 둡니다.</p>
    <ul id="qtList" class="msg rows"></ul>
    <div class="row"><label class="btn" id="qtUp" title="H/W 견적서(엑셀·PDF)를 업로드합니다">견적서 업로드<input id="qtFile" type="file" accept=".xlsx,.xlsm,.pdf" hidden></label></div>
    <h3 id="qtHead" hidden></h3>
    <ul id="qtPreview" class="msg" hidden></ul>
  </div>
  <div class="foot"><span id="qtMsg" class="msgtxt"></span><button id="qtCheck" title="바뀔 내용을 먼저 보여 줍니다">기준정보 다시 만들기</button><button id="qtApply" class="primary" disabled>적용</button><button id="qtClose">닫기</button></div>
</dialog>
</template>
