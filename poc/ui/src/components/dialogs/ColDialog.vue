<!-- 데이터 수집 구성 창(#colDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<template>
<dialog id="colDlg">
  <h2 id="colTitle">데이터 수집 구성</h2>
  <div class="colWrap">
  <div class="qbody">
    <p id="colIntro">집계 장치 1대와 그 장치가 모으는 설비·데이터를 "수집 그룹"으로 정합니다. HW 구성도는 이 값으로 그려집니다.</p>
    <!-- 비슷한 설정끼리 묶음(csec)으로 둔다(2026-11-27 사용자 요청: 흩뿌리지 말고 묶고, 단추는 묶음 머리줄 오른쪽에 체계적으로).
         상위 시스템 / 연결 기기(이전 "사무실 기기": 사무실이라는 보장이 없다) / 열 구성(열 기준에 따라 그 아래 수집 그룹·라인 묶음 또는 공정별 그룹) -->
    <section class="csec" id="colSecUpper">
      <div class="csh"><h3>상위 시스템</h3></div>
      <div class="cgrid">
        <label for="colUpper">상위 시스템</label><input id="colUpper" maxlength="300" placeholder="위에서 아래 순서, 쉼표로 구분 (예: AI Server, MES, Edge PC)">
        <label for="colUpperLink">선 표기</label><input id="colUpperLink" maxlength="60" placeholder="예: OPC-UA">
      </div>
    </section>
    <section class="csec" id="colSecOffice">
      <div class="csh"><h3>연결 기기</h3><span class="hint">상위 시스템에 선으로 바로 잇는 기기(관제 모니터, PC 등). 붙일 곳을 정하지 않으면 그림 오른쪽 열에 배치됩니다.</span></div>
      <div class="cgrid">
        <label>기기</label><div class="chips" id="colOfficeChips"></div>
        <label for="colOfficeLink">선 표기</label><input id="colOfficeLink" maxlength="60" placeholder="예: TCP-IP">
      </div>
      <!-- 값 보관(화면에는 colOfficeChips 만 보인다): 기준정보 설비 식별자는 체크, 그 밖의 기기는 쉼표 목록 -->
      <div hidden><div class="ticks" id="colOffice"></div><input id="colOfficeFree" maxlength="300"></div>
    </section>
    <div id="colZoneBox" hidden>
      <h3>집계 포인트</h3>
      <p class="hint">도면에서 설비를 눌러 선택하고 상위 시스템을 정한 뒤 '포인트 만들기'를 누릅니다. 포인트를 선택한 상태에서 설비를 누르면 추가하거나 제외합니다. 테두리 점을 끌면 크기가 바뀌고, 수정하면 바로 저장됩니다.</p>
      <ul id="colZones" class="msg rows"></ul>
      <div id="colZoneStyle" class="cgrid" hidden title="선택한 포인트의 모양">
        <label for="colZoneColor">색</label><span><input type="color" id="colZoneColor"> <button id="colZoneColorAuto" title="신규·기존 색으로 되돌립니다">자동</button></span>
        <label for="colZoneAlpha">투명도</label><span><input type="range" id="colZoneAlpha" min="5" max="100" step="5"> <small id="colZoneAlphaV"></small></span>
        <label for="colZoneLine">외곽선</label><select id="colZoneLine"><option value="solid">실선</option><option value="dash">점선</option><option value="none">없음</option></select>
        <span></span><span><button id="colZoneReset" title="색·투명도·외곽선·크기·위치를 처음대로">기본으로</button></span>
      </div>
      <div class="row"><select id="colZoneTo" title="새 포인트를 이을 상위 시스템"></select><button id="colZoneMake" disabled>포인트 만들기</button><span id="colZoneNote" class="msgtxt"></span></div>
    </div>
    <section class="csec" id="colSecCols">
      <div class="csh"><h3>열 구성</h3></div>
      <div class="cgrid">
        <!-- 그룹별 그림과 공정별 그림은 서로 독립된 그림이다(2026-11-30 시연 회의 조치). 고르는 칸은 하나다(2026-11-30 사용자 요청: 고친 그림을
             저장하면 그 그림을 보고, 그 그림이 그대로 사업계획서 2.1 에 들어간다. 전에는 "그림"과 "문서에 넣기"를 따로 골랐다) -->
        <label for="colColumns">그림</label><select id="colColumns" title="수정하고 사업계획서에 넣을 그림"><option value="group">그룹별 그림(수집 그룹마다 묶음)</option><option value="process">공정별 그림(공정마다 묶음)</option></select>
        <!-- "공정 공간" 칸은 없앴다(2026-12-01 사용자 결정: 공간은 그룹이 쓰는 공정으로 자동으로 정한다, colSpaces) -->
        <label for="colBand" class="spaceRow">공정명 띠</label><select id="colBand" class="spaceRow" title="공정별 그림의 틀 위 분홍 공정명 띠"><option value="">보이기</option><option value="off">숨기기</option></select>
        <!-- 공정 순서 화살표(2026-12-02 사용자 요청, 담꽃 V3.1 2.1): 공정 목록 순서대로 이웃한 공정을 잇는다 -->
        <label for="colFlow" class="spaceRow">공정 순서 선</label><select id="colFlow" class="spaceRow" title="공정 목록 순서대로 공정을 화살표로 잇습니다"><option value="">없음</option><option value="on">화살표로 잇기</option></select>
        <label for="colPerRow">한 줄 칸 수</label><select id="colPerRow" title="HW 구성도 한 줄에 배치할 칸 수"><option value="">자동(그림 너비에 맞춤)</option><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option><option>7</option><option>8</option></select>
        <!-- 다음 줄 집계 장치로 가는 선의 길(2026-12-02 사용자 요청, 담꽃 V3.1 2.1): 왼쪽 여백 또는 윗줄 틀 사이로 내려와 줄 사이를 지난다 -->
        <label for="colRowLink">다음 줄 잇기</label><select id="colRowLink" title="다음 줄 집계 장치로 가는 선의 길"><option value="">왼쪽 여백</option><option value="gap">줄 사이(틀 사이로)</option></select>
      </div>
      <div class="csub">
        <div class="csh"><h4 id="colGroupsHead">수집 그룹</h4><span class="acts" id="colGroupRow"><button id="colProcEdit" title="공정 목록을 수정합니다" hidden>공정 목록</button><select id="colImportDoc" title="수집 표를 읽을 사업계획서 버전"></select><button id="colImport" title="수집 표에서 그룹 초안을 만듭니다">사업계획서에서 가져오기</button><button id="colAdd">그룹 추가</button></span></div>
        <ul id="colGroups" class="msg rows"></ul>
      </div>
    </section>
  </div>
  <aside class="colRight"><h3>미리 보기 <small id="colPrevNote">저장 전 내용으로 그립니다</small><span class="acts"><span class="mnu" id="colNoteMnu" hidden><button class="mbtn" id="colNoteBtn" title="메모를 추가하거나 관리합니다" aria-haspopup="true" aria-expanded="false">메모 ▾</button><div class="mpop" hidden><button id="colNoteAdd" type="button" title="도면을 눌러 그 자리에 둡니다">메모 추가</button><button id="colNoteMgr" type="button" title="모든 메모의 글·지시선을 봅니다">메모 관리</button></div></span><span class="mnu" id="colAlignMnu" hidden><button class="mbtn" title="선택한 상자를 맞춥니다" aria-haspopup="true" aria-expanded="false">정렬 ▾</button><div class="mpop" hidden><div class="msec">맞춤</div><button type="button" data-al="left">왼쪽</button><button type="button" data-al="center">가운데</button><button type="button" data-al="right">오른쪽</button><button type="button" data-al="top">위쪽</button><button type="button" data-al="middle">세로 가운데</button><button type="button" data-al="bottom">아래쪽</button><button type="button" data-al="spread">가로 같은 간격</button><div class="msec">순서</div><button type="button" data-al="front">맨 앞으로</button><button type="button" data-al="forward">앞으로</button><button type="button" data-al="backward">뒤로</button><button type="button" data-al="back">맨 뒤로</button><div class="msec">자동 정렬</div><button type="button" data-al="autoSel">선택 상자 자동 정렬</button><button type="button" data-al="autoAll">전체 자동 정렬</button></div></span><button id="colBeforeBtn" title="열었을 때 그림을 왼쪽에 보입니다" aria-pressed="false" hidden>수정 전</button><button id="colPicBtn" title="기준정보에 없는 설비의 이미지">설비 이미지</button><button id="colUndo" title="미리 보기의 수정을 되돌립니다" disabled>↶ 실행 취소</button><button id="colAutoAll" title="누르면 원복할 상자를 선택합니다" aria-pressed="false" hidden>원복 선택</button></span></h3>
  <div id="colMoveBox" hidden></div><div id="colPrevBox"><div id="colPrevInner"><img id="colPrev" alt="HW 구성도 미리 보기"><svg id="colPrevMark" xmlns="http://www.w3.org/2000/svg"></svg></div></div></aside>
  </div>
  <div class="foot"><span id="colMsg"></span><button id="colSave" class="primary">저장</button><button id="colClose">닫기</button></div>
</dialog>
</template>
