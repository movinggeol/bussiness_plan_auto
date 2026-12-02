<!-- 설비 표 창(#eqFullDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 설비 표 자세히(2026-11-26 사용자 요청: 오른쪽 칸이 좁아 다 보여 주려 하지 말고 창으로 띄워 자세히 보고 장소마다 배정한다).
     오른쪽 설비 표는 No.·설비·놓기만 보이고, 이 창에 같은 표 전체(단가, 위치별 신규·기존, 합계, 금액)를 그린다. 칸 처리는 같다(drawFullTable) -->
<!-- 크기(2026-12-02 사용자 요청): 높이는 도면과 설비 표 중 긴 쪽에 맞추고(늘린 높이는 기억하지 않는다, data-auto-height), 도면은 설비 15개
     높이를 넘지 않게 줄인다. 설비가 15개를 넘으면 표 아래에서 쪽을 넘긴다. '자동 배치'는 아래 단추 줄의 '설비 추가' 왼쪽 -->
<template>
<dialog id="eqFullDlg" data-auto-height>
  <h2>설비 표 <small id="eqFullCount"></small></h2>
  <div class="qbody">
    <!-- 2026-11-27 시연 회의: "이 창에서 설비 추가, 위치 추가까지 다 끝내고 싶다. 위치 추가는 도면이랑 같이 보여야 한다".
         왼쪽은 지금 도면과 놓인 설비(점). 자동 배치는 도면을 읽어 찾은 방 안에 놓는다. 도면을 눌러 위치를 더하거나 자리를 옮기는 기능은
         2026-12-02 사용자 지시로 뺐다(쓸모가 없다) -->
    <div id="eqFullWrap">
      <div id="locPane">
        <div class="lpHead"><b>설치 위치</b><small id="lpDrawing"></small></div>
        <div id="lpMap"><img id="lpImg" alt="도면" draggable="false"><svg id="lpRooms" xmlns="http://www.w3.org/2000/svg"></svg><div id="lpDots"></div></div>
      </div>
      <div id="eqFullRight">
        <p class="sub">합계 칸에 수량을 넣고 위치 칸에 나눕니다. 남은 수량은 '미정'에 표시되고, 다 나누면 ✓가 됩니다. 설비 이름을 누르면 설비 정보가 열립니다.</p>
        <div id="eqFull"></div>
        <div id="eqFullPager" class="pager" hidden><button id="eqFullPrev" type="button" title="앞 쪽의 설비를 봅니다">‹ 이전</button><span id="eqFullPageNo"></span><button id="eqFullNext" type="button" title="다음 쪽의 설비를 봅니다">다음 ›</button></div>
      </div>
    </div>
  </div>
  <div class="foot"><span class="msgtxt" id="lpMsg"></span><button id="lpPlace" title="읽어 둔 방에 남은 수량을 배치합니다">자동 배치</button><button id="eqFullAdd" title="기준정보에 설비를 추가합니다">설비 추가</button><button id="eqFullLoc" title="표의 설치 위치 열을 정합니다">설치 위치</button><button id="eqFullClose">닫기</button></div>
</dialog>
</template>
