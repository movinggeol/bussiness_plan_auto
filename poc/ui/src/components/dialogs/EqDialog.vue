<!-- 설비 정보 창(#eqDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="eqDlg">
  <h2 id="eqTitle">설비 정보</h2>
  <div class="dbody eqWrap">
  <!-- 도면의 설치 위치 경계(2026-12-02 사용자 요청): 설치 위치가 표로만 있어 도면의 어디인지 모호했다. Claude 로 읽어 둔 장소를 그린다 -->
  <div id="eqMapBox" hidden>
    <div class="mapBar"><b>도면</b><select id="eqMapPick" title="경계를 볼 도면"></select><span id="eqMapName"></span></div>
    <div id="eqMap"><div id="eqMapIn"><img id="eqMapImg" alt="도면" draggable="false"><svg id="eqMapSvg" xmlns="http://www.w3.org/2000/svg"></svg></div></div>
    <p id="eqMapKey" hidden><i class="k"></i>배치된 자리<i class="k plan"></i>자동 배치 자리<span id="eqMapGone"></span></p>
    <p id="eqMapNote"></p>
  </div>
  <div class="eqMain">
  <div class="ebody">
    <div class="epic">
      <div id="eqPic"></div>
      <label class="btn" id="eqUp" title="PNG·JPG 이미지를 선택하거나 끌어 놓습니다">이미지 업로드<input id="eqFile" type="file" accept=".png,.jpg,.jpeg" hidden></label>
      <a class="btn" id="eqDown" title="업로드한 이미지를 다운로드합니다">이미지 다운로드</a>
      <button id="eqLibBtn" title="라이브러리·아이콘에서 선택합니다">이미지 선택</button>
      <p id="eqPicNote"></p>
    </div>
    <div class="eform">
      <label for="eqName">명칭</label><input id="eqName" maxlength="60" autocomplete="off"><datalist id="eqPresets"></datalist>
      <!-- 자주 쓰는 설비의 값이 고객사마다 다르면 어느 고객사 값으로 빈 칸을 채울지 고른다(2026-12-02 사용자 점검) -->
      <label for="eqPresetFrom" id="eqPresetLbl" hidden>값 출처</label><select id="eqPresetFrom" title="빈 칸을 채울 고객사의 값" hidden></select>
      <label for="eqGroup">구분</label><select id="eqGroup"></select>
      <label for="eqModel">모델명</label><input id="eqModel" maxlength="60" autocomplete="off">
      <label for="eqPrice">단가(원)</label><input id="eqPrice" type="number" min="0" step="1">
      <label for="eqMaker">제조사</label><input id="eqMaker" maxlength="60" autocomplete="off">
      <label for="eqSpec">규격</label><textarea id="eqSpec"></textarea>
      <p id="eqSrc"></p>
    </div>
  </div>
  <div id="eqLib" hidden>
    <div class="libBar"><input id="eqLibFind" type="search" placeholder="이름으로 찾기" autocomplete="off" spellcheck="false"><span id="eqLibNote"></span></div>
    <div id="eqLibList"></div>
    <!-- 아이콘 추가(library.add_icon, 2026-11-30): 명칭과 그림을 NAS 아이콘 폴더에 새 파일로 더한다. 같은 명칭은 "명칭 (2)" -->
    <div class="libAdd" id="eqLibAdd"><b>아이콘 추가</b><input id="eqLibName" placeholder="명칭" maxlength="60" autocomplete="off"><label class="btn" title="PNG·JPG 이미지를 선택해 추가합니다">이미지 선택해 추가<input id="eqLibFile" type="file" accept=".png,.jpg,.jpeg" hidden></label><span id="eqLibMsg"></span></div>
  </div>
  <table id="eqQty">
    <thead><tr><th id="eqQtyHead">설치 위치</th><th>신규 수량</th><th>기존 수량</th></tr></thead>
    <tbody></tbody>
    <!-- 신규 합계가 견적서 수량과 다르면 합계 옆에 주황 '!'(마우스를 대면 견적서·도면 비교, 2026-12-02 사용자 요청: 문구 줄은 여백이 많다) -->
    <tfoot><tr><th>합계</th><th><span class="sumMark"><span id="eqSumNew">0</span><span id="eqQuote" class="warnMark" tabindex="0" role="img" aria-label="견적서와 다릅니다" hidden>!</span></span></th><th id="eqSumOld">0</th></tr></tfoot>
  </table>
  </div>
  </div>
  <div class="foot"><span id="eqMsg"></span><button id="eqDelete" class="danger" title="기준정보에서 설비를 삭제합니다">삭제</button><button id="eqSave" class="primary">저장</button><button id="eqClose">닫기</button></div>
</dialog>
</template>
