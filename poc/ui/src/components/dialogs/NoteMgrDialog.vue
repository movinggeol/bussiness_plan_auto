<!-- 메모 관리 창(#noteMgrDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 메모 관리(2026-12-02 사용자 지시, docs/hw_notes.md 5장): 도면에서 추가한 메모의 글·그림·형태·지시선을 한꺼번에 본다 -->
<template>
<dialog id="noteMgrDlg">
  <h2>메모 관리</h2>
  <div class="qbody">
    <p class="sub">도면에서 추가한 메모입니다. 글을 누르면 창을 닫고 미리 보기에서 그 메모를 선택합니다.</p>
    <table id="noteMgrTbl"><thead><tr><th>No.</th><th>글</th><th>그림</th><th>형태</th><th>지시선</th><th></th></tr></thead><tbody></tbody></table>
    <p id="noteMgrEmpty" class="sub" hidden>메모가 없습니다. 미리 보기 머리의 '메모 ▾ › 메모 추가'로 도면에 둡니다.</p>
  </div>
  <div class="foot"><span id="noteMgrMsg" class="msgtxt"></span><button id="noteMgrClose">닫기</button></div>
</dialog>
</template>
