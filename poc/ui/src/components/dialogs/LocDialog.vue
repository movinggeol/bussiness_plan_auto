<!-- 설치 위치 창(#locDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="locDlg">
  <h2>설치 위치</h2>
  <div class="qbody">
    <p class="sub">설비 표의 위치 열입니다. 왼쪽 손잡이를 끌어 순서를 바꿉니다. 삭제한 위치의 수량은 '미정'이 됩니다.
      '도면 읽기'는 도면 그림과 위치 이름을 Claude로 보내 읽은 장소를 위치마다 선택할 수 있게 합니다.</p>
    <div class="row" id="locReadRow"><button id="locRead" title="도면을 Claude로 읽어 장소 이름을 찾습니다">도면 읽기</button> <span id="locReadStep"></span></div>
    <ul id="locList"></ul>
    <div class="row"><button id="locAdd" title="위치를 추가합니다">위치 추가</button></div>
    <!-- '장소별 배치' 창은 뺐다(2026-12-01 사용자 지시: 쓸데없는 기능을 없앤다). 위치별 수량은 자세히 창 도면의 '자동 배치'로 놓는다 -->
  </div>
  <div class="foot"><span id="locMsg" class="msgtxt"></span><button id="locSave" class="primary">저장</button><button id="locClose">닫기</button></div>
  <!-- 이름 칸 아래에 뜨는 읽은 장소 목록(2026-12-02 사용자 요청: 글을 치면 맞는 장소만 남는다, 15_locations.js locDropShow) -->
  <ul id="locDrop" class="locDrop" role="listbox" aria-label="도면에서 읽은 장소" hidden></ul>
</dialog>
</template>
