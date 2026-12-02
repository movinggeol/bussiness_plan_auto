<!-- 설비 표 창(#eqFullDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 설비 표 자세히(2026-11-26 사용자 요청: 오른쪽 칸이 좁아 다 보여 주려 하지 말고 창으로 띄워 자세히 보고 장소마다 배정한다).
     오른쪽 설비 표는 No.·설비·놓기만 보이고, 이 창에 같은 표 전체(단가, 위치별 신규·기존, 합계, 금액)를 그린다. 칸 처리는 같다(drawFullTable) -->
<template>
<dialog id="eqFullDlg">
  <h2>설비 표 <small id="eqFullCount"></small></h2>
  <div class="qbody">
    <!-- 2026-11-27 시연 회의: "이 창에서 설비 추가, 위치 추가까지 다 끝내고 싶다. 위치 추가는 도면이랑 같이 보여야 한다".
         왼쪽은 지금 도면: 누르면 그 자리에 설치 위치를 더하고, 위치를 고른 뒤 누르면 그 위치의 자리를 옮긴다. 자동 배치는 그 자리의 방 안에 놓는다 -->
    <div id="eqFullWrap">
      <div id="locPane">
        <div class="lpHead"><b>설치 위치</b><small id="lpDrawing"></small><span id="lpHint"></span></div>
        <div id="lpMap"><img id="lpImg" alt="도면" draggable="false"><div id="lpDots"></div><div id="lpSpots"></div></div>
        <div id="lpChips"></div>
        <div class="lpFoot"><button id="lpPlace" title="선택한 자리의 방에 남은 수량을 배치합니다">자동 배치</button><span id="lpMsg"></span></div>
      </div>
      <div id="eqFullRight">
        <p class="sub">합계 칸에 수량을 넣고 위치 칸에 나눕니다. 남은 수량은 '미정'에 표시되고, 다 나누면 ✓가 됩니다. 설비 이름을 누르면 설비 정보가 열립니다.</p>
        <div id="eqFull"></div>
      </div>
    </div>
  </div>
  <div class="foot"><span class="msgtxt"></span><button id="eqFullAdd" title="기준정보에 설비를 추가합니다">설비 추가</button><button id="eqFullLoc" title="표의 설치 위치 열을 정합니다">설치 위치</button><button id="eqFullClose">닫기</button></div>
</dialog>
</template>
