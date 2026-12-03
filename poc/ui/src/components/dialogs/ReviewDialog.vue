<!-- 설비 부분 찾기 창(#reviewDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="reviewDlg">
  <h2>설비 부분 찾기</h2>
  <div class="qbody">
    <p class="sub"><span id="rvSends">'찾기 실행'은 사업계획서 PDF(글자와 쪽 그림)를 Claude(이 PC의 Claude Code 구독)로 보냅니다.</span>
      수정할 곳을 선택해 "수정 결과 보기"로 확인한 뒤 새 버전으로 등록합니다.</p>
    <p id="rvDoc" class="sub"></p>
    <p id="rvStep"></p>
    <ul id="rvList" class="rv"></ul>
    <h3>도구 대조</h3>
    <p class="sub">기준정보와 사업계획서의 설비 표를 규칙으로 대조한 결과입니다(몇 초, 비용 없음). Claude가 짚지 않은 차이는 "도구 대조만"으로 표시합니다.</p>
    <div id="rvForm" class="formLine"></div>
    <p id="rvCheckNote" class="sub"></p>
    <ul id="rvCheck" class="rv"></ul>
    <div id="rvPreview" hidden>
      <h3>수정 전과 후</h3>
      <ul id="rvPairs" class="rv"></ul>
      <h3>알림</h3>
      <ul id="rvNotes" class="msg"></ul>
      <div class="row"><label for="rvVersion">새 버전</label><input id="rvVersion"></div>
    </div>
  </div>
  <div class="foot"><span id="rvMsg"></span><button id="rvAnalyze" title="Claude로 찾습니다(수 분 걸림)">찾기 실행</button>
    <button id="rvPreviewBtn" class="primary" title="선택한 곳을 수정해 전후를 봅니다">수정 결과 보기</button>
    <button id="rvAdopt" class="primary" title="수정 결과를 새 버전으로 등록">새 버전으로 등록</button>
    <button id="rvClose">닫기</button></div>
</dialog>
</template>
