<!-- 수집 그룹 창(#cgDlg). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<!-- 수집 그룹 창(2026-11-27 사용자 요청: 그룹 수정·추가는 창으로). 수정 창 위 왼쪽에 띄워 오른쪽 미리 보기의 바뀌는 곳 강조가 보이게 한다 -->
<template>
<dialog id="cgDlg">
  <h2 id="cgTitle">수집 그룹</h2>
  <div class="qbody">
    <div id="colForm" hidden>
      <div class="cgrid">
        <!-- 칸 순서는 그림에서 놓이는 차례(위에서 아래, 2026-12-04 사용자 요청: 데이터 항목은 집계 장치 옆에 그려지는데 입력은 맨 아래라 불편했다) -->
        <label for="cgProcess">공정</label><select id="cgProcess"></select>
        <label for="cgLocation">설치 위치</label><input id="cgLocation" maxlength="60" placeholder="실 이름, 쉼표로 구분(예: 입고실). 공정별 그림의 공정명 아래에 적습니다">
        <!-- 빈 그룹(2026-12-03 사용자 결정): 집계 장치 '(없음)'이면 틀만 그린다. 상위 시스템 선은 그룹마다 켜고 끈다(기본: 집계 장치가 있으면 켬) -->
        <label>상위 시스템</label><div class="ticks"><label><input type="checkbox" id="cgUpper"> 상위 시스템 선 잇기</label></div>
        <label for="cgCollector">집계 장치</label><div class="pair"><select id="cgCollector"></select><select id="cgKind" title="집계 장치의 신규·기존"><option value="new">신규</option><option value="existing">기존</option></select></div>   <!-- 구분은 집계 장치의 신규·기존이므로 같은 줄 옆에(2026-11-27 사용자 요청) -->
        <label for="cgData">데이터 항목</label><textarea id="cgData" placeholder="한 줄에 하나씩"></textarea>
        <!-- PLC·통신 방식·PLC 아래 통신은 이어진 값이라 한 줄 세 칸(2026-12-03 사용자 요청). 통신 칸은 PLC 를 고를 때만 보인다(sub, applyColFields) -->
        <label>PLC</label><div class="plcRow"><div class="ticks"><label><input type="checkbox" id="cgPlc"> PLC를 거쳐 수집</label></div><div class="sub" title="집계 장치와 PLC 사이"><span>통신 방식</span><input id="cgPort" maxlength="60" placeholder="예: RS485"></div><div class="sub" title="PLC와 대상 설비 사이"><span>PLC 아래</span><input id="cgPortDown" maxlength="60" placeholder="예: RS232C"></div></div>
        <label>대상 설비</label><div class="chips" id="cgTargetChips"></div>
        <div hidden><div class="ticks" id="cgTargets"></div><input id="cgFree" maxlength="300"></div>   <!-- 값 보관(화면에는 cgTargetChips 만): 기준정보 설비는 체크, 그 밖은 쉼표 목록 -->
        <label>입력 방식</label><div class="ticks"><label><input type="checkbox" id="cgManual"> 사람이 입력(태블릿 등)</label></div>
        <label for="cgStandard">표준 연계</label><select id="cgStandard"><option value="">없음</option><option value="OPC-UA">OPC-UA(표준연계 대상)</option></select>
        <label for="cgLink">연결</label><select id="cgLink"><option value="유선">유선</option><option value="무선">무선</option></select>
        <label for="cgInputs">입력 장치</label><textarea id="cgInputs" placeholder="한 줄에 하나: 장치: 데이터, 데이터 (예: POP: 출하실적, 불량 수량)"></textarea>
        <label for="cgType">데이터 유형</label><input id="cgType" maxlength="60" placeholder="예: 수치 계측값">
        <label for="cgCycle">수집 주기</label><input id="cgCycle" maxlength="60" placeholder="예: 1분">
      </div>
      <div class="foot"><span id="cgMsg"></span><button id="cgApply" class="primary">그룹 적용</button><button id="cgCancel">취소</button></div>
    </div>
  </div>
</dialog>
</template>
