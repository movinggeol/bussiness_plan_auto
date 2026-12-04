<!-- 머리줄: 화면 이름, 지금 고객사 요약, 저장 상태, 머리줄 단추 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<header>
  <h1><svg viewBox="0 0 22 22" aria-hidden="true"><rect x="1" y="1" width="20" height="20" rx="5"/><path d="M6.5 7h9M6.5 11h9M6.5 15h5.5"/></svg><span class="t">사업계획서 설비 편집</span></h1>
  <!-- 지금 고객사 요약(2026-11-30: 머리줄 아래에 따로 있던 요약 줄을 머리줄에 합쳐 높이를 줄였다). 값은 스크립트 끝의 sumUpdate 가 넣는다.
       왼쪽 칸과 겹치는 정보·바로 가기(도면 배치, 수집 그룹, 사업계획서)는 두지 않는다(2026-11-30 사용자 요청, 도면 배치 진행은 '설치 위치도' 줄) -->
  <div id="sumBar" role="group" aria-label="지금 고객사 요약">
    <div id="sumCo" class="sumCo" hidden><b id="sumName"></b><span id="sumBiz"></span></div>
    <span class="sumNone">등록한 고객사가 없습니다. 왼쪽에서 고객사를 등록하십시오.</span>
    <div class="sumStats">
      <span id="sumEq" class="stat" hidden><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 5 8 2l5.5 3v6L8 14l-5.5-3zM2.5 5 8 8l5.5-3M8 8v6"/></svg><span class="k">설비</span><b class="v"></b><span class="d"></span></span>
      <button id="sumCheck" class="stat" type="button" title="검증 결과를 봅니다" hidden><svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="M8 4.8v3.9M8 11v.3"/></svg><span class="k">확인 필요</span><b class="v"></b></button>
    </div>
  </div>
  <span id="status"></span>
  <button id="colorBtn" title="신규·기존 설비 색을 정합니다">설비 색상</button>
  <button id="manageBtn" title="삭제한 설비, 백업, 이미지를 관리합니다">데이터 관리</button>
  <button id="exitBtn" title="실행 중인 프로그램을 끝냅니다">프로그램 끝내기</button>
  <button id="syncBtn" class="primary" title="기준정보와 배치를 문서에 반영합니다">사업계획서 반영</button>
</header>
</template>
