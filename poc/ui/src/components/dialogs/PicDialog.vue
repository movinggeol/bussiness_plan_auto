<!-- 설비 이미지 창(#picDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 설비 이미지(2026-11-27 사용자 요청: 수정 창 아래에 그림 목록을 늘어놓지 않고 단추로 연다). 기준정보에 없는 설비의 그림 유무와 올리기 -->
<template>
<dialog id="picDlg">
  <h2>설비 이미지</h2>
  <div class="qbody">
    <p class="sub">기준정보에 없는 설비의 이미지입니다(없으면 명칭만 그립니다). 기준정보 설비는 설비 정보에서 바꿉니다.</p>
    <ul id="colPics" class="msg rows"></ul>
    <!-- 이미지 선택(2026-12-03 사용자 요청): 설비 정보 창과 같은 라이브러리·아이콘 목록. 고르면 그 설비의 이미지로 올린다 -->
    <div id="picLib" class="libPick" hidden>
      <div class="libBar"><b id="picLibTitle"></b><input id="picLibFind" type="search" placeholder="이름으로 찾기" autocomplete="off" spellcheck="false"><span id="picLibNote"></span></div>
      <div id="picLibList"></div>
    </div>
    <input id="colPicFile" type="file" accept=".png,.jpg,.jpeg" hidden>
  </div>
  <div class="foot"><span id="picMsg" class="msgtxt"></span><button id="picClose">닫기</button></div>
</dialog>
</template>
