<!-- PPT 업로드 창(#pptDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="pptDlg">
  <h2>PPT 업로드</h2>
  <div class="qbody">
    <p class="sub"><b id="pptFig"></b> 그림의 PPT를 PowerPoint에서 수정해 업로드하면 바뀐 곳을 보입니다. 선택한 것을 반영하면 새 버전이 됩니다.
      <span id="pptSends">'Claude로 읽기'를 누를 때만 슬라이드 그림과 도형 목록을 Claude로 보냅니다.</span></p>
    <div class="row"><label class="btn" title="수정한 PPT(.pptx)를 선택합니다">PPT 선택<input id="pptFile" type="file" accept=".pptx" hidden></label> <span id="pptName"></span></div>
    <div id="pptBody"></div>
  </div>
  <div class="foot"><span id="pptMsg" class="msgtxt"></span><button id="pptApply" class="primary" disabled>반영</button><button id="pptClose">닫기</button></div>
</dialog>
</template>
