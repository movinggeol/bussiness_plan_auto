<!-- 표준연계 수정 창(#stdDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 2.8 표준연계(2026-11-30 사용자 요청: 완전 자동이 아니라 사용자가 고친다. Figma 표준연계_모음, 담꽃 V3.1 2.6).
     왼쪽: 위에서 아래 시스템(한 행에 하나, 명칭·사진은 상위 시스템 창, 표시 방식), 표준연계에 넣을 설비. 오른쪽: 미리 보기 -->
<template>
<dialog id="stdDlg">
  <h2>표준연계 수정 <small id="stdState"></small></h2>
  <div class="stdWrap">
    <div class="stdLeft">
      <div class="csh"><h3>시스템</h3><span class="acts"><button id="stdAddSys" title="시스템을 추가합니다">추가…</button></span><span class="hint">위에서 아래 순서입니다. 끌어 순서를 바꾸고, 명칭을 눌러 명칭·이미지를 수정합니다.</span></div>
      <ul id="stdChain" class="stdRows"></ul>
      <div class="csh"><h3>표준연계 설비</h3><span class="acts"><button id="stdAddEq" title="표준연계에 넣을 설비를 추가합니다">추가…</button></span><span class="hint">맨 아래에 나란히 배치됩니다.</span></div>
      <ul id="stdTargets" class="stdRows"></ul>
    </div>
    <div class="stdRight"><div id="stdPrevBox"><img id="stdPrev" alt="표준연계 미리 보기" draggable="false"></div></div>
  </div>
  <div class="foot"><span id="stdMsg" class="msgtxt"></span><button id="stdAuto" title="수집 그룹의 표준연계로 되돌립니다">자동 구성으로</button><button id="stdSave" class="primary">저장</button><button id="stdClose">닫기</button></div>
</dialog>
</template>
