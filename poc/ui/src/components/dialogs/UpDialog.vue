<!-- 상위 시스템 창(#upDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="upDlg">
  <h2>상위 시스템</h2>
  <div class="qbody">
    <div class="cgrid">
      <label for="upName">명칭</label><input id="upName" maxlength="60">
      <label>이미지</label><div class="row"><img id="upPic" alt="" style="max-height:72px;max-width:180px"><label class="btn" title="PNG·JPG 이미지를 선택합니다">이미지 선택<input id="upFile" type="file" accept=".png,.jpg,.jpeg" hidden></label><button id="upClear" type="button" title="이미지를 삭제합니다">삭제</button></div>
    </div>
  </div>
  <div class="foot"><span id="upMsg" class="msgtxt"></span><button id="upOk" class="primary">저장</button><button id="upClose">닫기</button></div>
</dialog>
</template>
