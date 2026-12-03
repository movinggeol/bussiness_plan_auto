<!-- 사업계획서 반영선택한 항목을 최신 기준정보로 맞춰 새 파일로 저장합니다(원본 유지). 창(#syncDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="syncDlg">
  <h2>사업계획서 반영<small>선택한 항목을 최신 기준정보로 맞춰 새 파일로 저장합니다(원본 유지).</small></h2>
  <ol id="syncSteps" class="steps" aria-label="반영 단계">          <!-- 화면 개편(2026-11-25): 단계 요약. 값은 스크립트 끝의 syncUpdate 가 넣는다 -->
    <li data-step="1"><i>1</i><span><b>문서와 양식</b><small id="stepV1"></small></span></li>
    <li data-step="2"><i>2</i><span><b>반영 항목</b><small id="stepV2"></small></span></li>
    <li data-step="3"><i>3</i><span><b>선택 사항</b><small id="stepV3"></small></span></li>
    <li data-step="4"><i>4</i><span><b>결과</b><small id="stepV4"></small></span></li>
  </ol>
  <div class="syncCols">
    <div class="qbody syncIn">
      <div class="step">
        <h3 class="stepHead"><i>1</i>문서와 양식</h3>
        <div class="row"><label for="syncDoc">문서</label><select id="syncDoc"></select></div>
        <div id="syncForm" class="formLine"></div>
        <p id="syncImport" hidden><span id="syncImportText"></span><button id="syncImportBtn" title="수정한 값을 기준정보로 가져옵니다">사업계획서 값 가져오기</button></p>
      </div>
      <div class="step">
        <h3 class="stepHead"><i>2</i>반영 항목</h3>
        <p id="syncLast" class="sub"></p>
        <ul id="syncItems"></ul>
        <h3 id="syncCheckHead"></h3>
        <ul id="syncCheck" class="msg"></ul>
      </div>
      <div class="step">
        <h3 class="stepHead"><i>3</i>선택 사항</h3>
        <label class="chk"><input type="checkbox" id="syncPdf"> <span id="syncPdfText">PDF로도 저장(한글 필요, 1~2분)</span></label>
        <label class="chk"><input type="checkbox" id="syncCt"> <span id="syncCtText">수정전후 대비표 초안 만들기(원본·결과 PDF 변환, 2~4분)</span></label>
        <!-- 결과물 저장(docs/nas_store.md): 반영이 끝나면 고른 분류의 파일 목록을 보이고, 파일을 골라 NAS 에 저장하거나 이 PC 에 내려받는다 -->
        <p class="sub">저장할 결과물(반영 후 파일을 선택해 NAS 저장 또는 다운로드)</p>
        <div id="nasCats">
          <label class="chk"><input type="checkbox" value="doc"> 수정본(.hwpx)</label>
          <label class="chk"><input type="checkbox" value="pdf"> PDF</label>
          <label class="chk"><input type="checkbox" value="report"> 변경 내역</label>
          <label class="chk"><input type="checkbox" value="change_table"> 수정전후 대비표</label>
          <label class="chk"><input type="checkbox" value="drawings"> 도면·구성도 그림·PPT</label>
          <label class="chk"><input type="checkbox" value="master"> 견적서·기준정보</label>
          <label class="chk"><input type="checkbox" value="assets"> 설비 그림</label>
          <label class="chk"><input type="checkbox" value="common"> 공용 자료(양식·아이콘)</label>
        </div>
        <div class="nasPaths">
          <label for="nasRoot">NAS 기본 경로</label><input id="nasRoot" type="text" spellcheck="false">
          <span class="nasAct"><button id="nasPathCopy" title="경로를 복사합니다">경로 복사</button><button id="nasPathSave" title="이 PC의 기본 경로로 둡니다">경로 설정 저장</button><span id="nasPathMsg" class="msgtxt"></span></span>
        </div>
        <!-- 4.1 설비 행의 재원(2026-11-27 시연 회의: 전부 정부지원금으로 들어간다. 현금·현물·정부지원금을 정할 수 있게). 고객사 기준정보에 저장한다.
             2026-11-30 사용자 요청: 비율 대신 지금 H/W 금액과 문서의 이전 값을 보이고 금액을 직접 적는다. 문서를 고르면 채운다(showFunding) -->
        <div id="fundBox" hidden>
          <p id="fundHead"></p>
          <table id="fundTbl"><thead><tr><th>천원</th><th>정부지원금</th><th>현금</th><th>현물</th><th>합계</th></tr></thead><tbody></tbody></table>
          <p class="sub">정부지원금·현금·현물의 합이 이 행의 금액과 같아야 저장됩니다. 비워 두면 문서의 현금·현물을 그대로 두고 나머지를 정부지원금으로 넣습니다.</p>
          <p id="fundMsg" class="msgtxt"></p>
        </div>
      </div>
    </div>
    <div class="qbody syncOut">
      <h3 class="stepHead"><i>4</i>결과</h3>
      <p id="syncStep"></p>
      <p id="syncEmpty">반영 실행을 누르면 결과가 여기에 나옵니다.</p>
      <div id="syncSum" hidden>
        <div class="tile" id="tileApplied" hidden><small>반영한 항목</small><b></b></div>
        <button class="tile" type="button" id="tileChanges" title="변경 목록을 봅니다"><small>변경</small><b></b></button>
        <button class="tile" type="button" id="tileNeed" title="확인 필요 알림을 봅니다"><small>확인 필요</small><b></b></button>
        <button class="tile" type="button" id="tileInfo" title="그 밖의 알림을 봅니다"><small>그 밖의 알림</small><b></b></button>
      </div>
      <div id="syncResult" hidden>
        <div id="syncFiles"></div>
        <div id="nasBox" hidden>
          <h3>결과물 저장</h3>
          <p id="nasFolder" class="sub"></p>
          <ul id="nasList" class="msg"></ul>
          <p class="nasAct"><button id="nasPut">NAS에 저장</button><button id="nasPc">이 PC에 다운로드</button><span id="nasMsg" class="msgtxt"></span><button id="nasMsgCopy" title="저장한 경로를 복사합니다" hidden>경로 복사</button></p>
        </div>
        <h3>사업비</h3>
        <table id="syncBudget"><thead><tr><th>항목</th><th>반영 전</th><th>반영 후</th></tr></thead><tbody></tbody></table>
        <h3 id="syncCount"></h3>
        <ul id="syncChanges" class="msg"></ul>
        <h3>알림</h3>
        <ul id="syncNotes" class="msg"></ul>
      </div>
    </div>
  </div>
  <div class="foot"><span id="syncMsg"></span><button id="syncRun" class="primary">반영 실행</button><button id="syncClose">닫기</button></div>
</dialog>
</template>
