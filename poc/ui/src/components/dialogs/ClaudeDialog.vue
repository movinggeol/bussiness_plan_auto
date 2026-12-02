<!-- Claude 로그인 창(#claudeDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- Claude 로그인(2026-12-01): Claude 기능을 누를 때 로그인이 없거나 곧 끝나면 띄운다(claudeReady). 각자 자기 계정으로 로그인한다 -->
<template>
<dialog id="claudeDlg">
  <h2>Claude 로그인</h2>
  <div class="qbody">
    <p id="clText"></p>
    <p id="clInstall" class="row" hidden><code id="clCmd"></code> <button id="clCopy" title="설치 명령을 복사합니다">명령 복사</button></p>
    <p class="sub">설비 찾기, 도면 읽기, PPT 'Claude로 읽기'는 이 PC에 로그인된 각자의 Claude 계정으로 처리합니다.</p>
  </div>
  <div class="foot"><span id="clMsg"></span><button id="clLogin" class="primary" title="브라우저에서 계정을 승인합니다">로그인</button>
    <button id="clRun" title="로그인하지 않고 실행합니다">그대로 실행</button><button id="clClose">닫기</button></div>
</dialog>
</template>
