<!-- 범례: 번호 순서와 모양 창(#legendDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="legendDlg">
  <h2>범례: 번호 순서와 모양</h2>
  <div class="lbody">
    <div class="lgSide">
      <h3>번호 순서</h3>
      <ul id="lgList"></ul>
      <p class="lgNote">번호는 고객사 안의 모든 도면·버전에서 같습니다. 도면에 배치된 설비는 범례에서 제외할 수 없습니다.</p>
      <h3>모양</h3>
      <div class="lgform">
        <label for="lgCols">표 단 수</label><select id="lgCols"><option value="1">1단</option><option value="2">2단</option></select>
        <label for="lgHeader">머리줄 색</label><span><input type="color" id="lgHeader"></span>
        <label for="lgBadge">번호 원 색</label><span class="lgBadgeRow"><select id="lgBadge"><option value="kind">신규·기존 색</option><option value="single">한 가지 색</option></select><input type="color" id="lgBadgeColor"></span>
        <label for="lgSpace">수량 표기</label><select id="lgSpace"><option value="0">2(1)</option><option value="1">2 (1)</option></select>
        <label for="lgKind">신규·기존</label><label class="lgCheck"><input type="checkbox" id="lgKind"> 표시 넣기</label>
      </div>
    </div>
    <figure class="lgpic"><figcaption>문서의 범례 <select id="lgPlan" title="범례를 볼 사업계획서 버전"></select><button id="lgTake" title="문서 범례의 표 모양·색을 가져옵니다">모양 가져오기</button></figcaption><img id="lgDoc" alt="문서의 범례"></figure>
    <figure class="lgpic"><figcaption>미리 보기</figcaption><img id="lgPreview" alt="범례 미리 보기"></figure>
  </div>
  <div class="foot"><span id="lgMsg" class="msgtxt"></span><button id="lgReset" title="기본 모양으로 되돌립니다">기본 모양</button><button id="lgSave" class="primary">저장</button><button id="lgClose">닫기</button></div>
</dialog>
</template>
