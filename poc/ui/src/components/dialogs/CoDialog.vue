<!-- 고객사 등록 창(#coDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="coDlg">
  <h2 id="coTitle">고객사 등록</h2>
  <div class="qbody">
    <div class="mgrid1">
      <label>고객사명 <input id="coName" maxlength="60"></label>
      <label>사업명 <span class="bizRow"><input id="coBiz" maxlength="100"><button id="coBizPick" type="button" title="NAS의 사업 폴더에서 선택합니다" aria-expanded="false">NAS에서 선택</button></span></label>
      <!-- 사업명과 양식(2026-11-26 사용자 요청: 사업명은 양식이 중요하다. NAS 의 사업명을 보고 그 양식을 내려받게, biz_forms.py) -->
      <div id="coBizBox" hidden><input id="coBizFind" placeholder="사업명으로 찾기 (예: 제조AI, 전북)"><ul id="coBizItems"></ul><small id="coBizNote"></small></div>
      <div id="coForms" hidden><span class="fl">양식</span><span id="coFormList"></span></div>
      <!-- 등록은 고객사명·사업명만(2026-11-26 사용자 요청). 공정은 HW 구성도의 "공정", 설치 위치는 설비 표·데이터 집계 포인트의 "설치 위치"에서 넣는다 -->
    </div>
  </div>
  <div class="foot"><span id="coMsg" class="msgtxt"></span><button id="coOk" class="primary">저장</button><button id="coClose">닫기</button></div>
</dialog>
</template>
