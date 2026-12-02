<!-- 그룹 고객사 창(#memDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 고객사 머리글의 등록(2026-11-30 사용자 요청: 고객사와 그룹을 등록한다)은 2026-12-02 부터 고르는 창이 아니라 '등록 ▾' 펼침 메뉴(coAddMnu)다 -->
<!-- 그룹의 고객사 고르기(2026-11-27 사용자 요청: 그룹에 넣고 뺄 고객사를 체크 상자로 한 번에). 다른 그룹의 고객사를 고르면 이 그룹으로 옮긴다 -->
<template>
<dialog id="memDlg">
  <h2 id="memTitle">그룹 고객사</h2>
  <div class="qbody">
    <div class="mgrid1" id="memNameRow"><label>그룹 이름 <input id="memName" maxlength="60" placeholder="예: 2027 업종특화"></label></div>
    <div id="memTools"><input id="memFind" type="search" placeholder="고객사·사업명 찾기" aria-label="고객사 찾기" autocomplete="off">
      <button id="memAll" type="button" title="보이는 고객사를 모두 선택합니다">모두 선택</button><button id="memNone" type="button" title="보이는 고객사를 모두 해제합니다">모두 해제</button></div>
    <ul id="memList"></ul>
    <p class="sub"><span id="memCount"></span> 다른 그룹의 고객사를 선택하면 이 그룹으로 옮깁니다.</p>
  </div>
  <div class="foot"><span id="memMsg" class="msgtxt"></span><button id="memOk" class="primary">저장</button><button id="memClose">닫기</button></div>
</dialog>
</template>
