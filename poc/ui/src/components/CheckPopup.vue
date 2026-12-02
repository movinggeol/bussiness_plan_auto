<!-- 검증 결과 팝업 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 검증 결과(2026-11-26 사용자 요청: 오른쪽 아래에 늘 보이지 말고 머리 줄에서 따로 연다). 머리 요약 줄의 "확인 필요"를 누르면 그 아래에 뜬다.
     처리를 하지 못한 오류(저장 실패 등)는 스스로 연다 -->
<template>
<div id="checkPop" role="dialog" aria-label="검증 결과" hidden>
  <h2 id="checkHead"><span class="ttl">검증 결과</span><span id="checkBadge" class="badge" hidden></span><button id="checkFold" type="button" aria-expanded="true" aria-controls="checkBody" hidden>접기</button><button id="checkClose" type="button" title="검증 결과를 닫습니다">닫기</button></h2>
  <div id="checkCats" role="group" aria-label="검증 결과의 종류" hidden></div>
  <div id="checkBody"><ul id="checks" class="msg"></ul>
  <div class="hint" id="checkHint">수량은 설비 표에서 정합니다.</div></div>
</div>
</template>
