<!-- 사업계획서 등록 창(#planDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="planDlg">
  <h2 id="planTitle">사업계획서 등록</h2>
  <div class="qbody">
    <div class="mgrid1">
      <label>버전 <input id="planVer" maxlength="60" placeholder="예: v5.0 협약변경"></label>
      <label>메모 <input id="planNote" maxlength="200"></label>
      <label id="planFileRow">파일 <input id="planFile" type="file" accept=".hwpx,.hwp"></label>
    </div>
    <p id="planHint" class="sub">.hwp는 .hwpx로 변환합니다(1~2분). 파일을 이 창에 끌어 놓아도 됩니다.</p>
  </div>
  <div class="foot"><span id="planMsg" class="msgtxt"></span><button id="planOk" class="primary">저장</button><button id="planClose">닫기</button></div>
</dialog>
</template>
