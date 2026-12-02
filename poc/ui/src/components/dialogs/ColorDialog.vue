<!-- 설비 색상 창(#colorDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="colorDlg">
  <h2>설비 색상</h2>
  <div class="cbody">
    <div>
      <div id="swatches"></div>
      <div id="presets"></div>
    </div>
    <!-- 색상 코드는 기존·신규 칸의 #RRGGBB 하나로 적는다(2026-12-01: 같은 값을 적던 R·G·B 칸은 뺐다) -->
    <div id="targets">
      <label class="target"><input type="radio" name="ctarget" value="existing"><span>기존</span><i id="barExisting"></i><input type="text" id="hexExisting" maxlength="7" spellcheck="false"></label>
      <label class="target"><input type="radio" name="ctarget" value="new"><span>신규</span><i id="barNew"></i><input type="text" id="hexNew" maxlength="7" spellcheck="false"></label>
      <p>바꿀 대상(기존·신규)을 선택한 뒤 색을 누르거나 코드를 입력하십시오. 빨간색 계열은 도면에 쓰지 않는 색이라, 선택하면 옆에 알림이 뜹니다.</p>
    </div>
  </div>
  <div class="foot"><span id="colorMsg"></span><button id="colorApply" class="primary">저장</button><button id="colorClose">닫기</button></div>
</dialog>
</template>
