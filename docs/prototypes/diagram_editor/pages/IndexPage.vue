<!-- 그림 편집 화면 시안 비교(원래 index.html). 시안 화면(docs/vue_ui.md 6장). -->
<script setup>
import { onMounted } from "vue";

// 미리 보기 그림을 누르면 크게 본다(Esc 나 다시 누르면 닫는다)
onMounted(() => {
  document.querySelectorAll(".thumbs img").forEach((im) => im.addEventListener("click", () => {
    const big = document.createElement("div");
    big.id = "big";
    big.innerHTML = `<img src="${im.src}" alt="">`;
    big.onclick = () => big.remove();
    document.body.append(big);
  }));
  document.addEventListener("keydown", (e) => { const b = document.getElementById("big"); if (e.key === "Escape" && b) b.remove(); });
});
</script>

<template>
<div class="wrap">
  <h1>그림 편집 화면 시안 비교</h1>
  <p class="lead">2.1 HW 구성도와 2.7.1 데이터 집계 포인트를 마우스로 쉽게 만들기 위한 화면 시안입니다. 조작 방식이 서로 다른 네 가지(가·나·다·라)와, 그중 좋은 점을 합친 추천안(마) 하나입니다. 모두 같은 예시 자료와 같은 그림 엔진을 쓰고, <b>조작 방식만</b> 다릅니다.</p>
  <p class="lead">예시 자료는 가상의 식품 공장입니다(실제 고객사 자료 아님). 설비 사진 자리에는 단순 아이콘을 넣었습니다. 시안은 실제 도구(poc/ui 화면)에 아직 넣지 않았습니다.</p>

  <h2 class="sec">비교하는 방법</h2>
  <ol class="steps">
    <li>아래 시안을 하나씩 열어, 화면 왼쪽의 <b>해 볼 일</b> 열 가지를 같은 순서로 해 봅니다. 끝낸 일은 자동으로 표시되고, 조작 횟수(마우스 누름과 글자 입력 확정)가 함께 세어집니다.</li>
    <li>완성된 모습부터 보고 싶으면 오른쪽 위 <b>예시 채우기</b>를, 다시 하려면 <b>처음부터</b>를 누릅니다. 실행 취소는 Ctrl+Z 입니다.</li>
    <li>각 시안의 작업 내용은 시안마다 따로 이 브라우저에 저장됩니다(다시 열어도 이어집니다).</li>
  </ol>

  <h2 class="sec">시안</h2>
  <div class="cards">
    <div class="card rec" style="grid-column:1 / -1">
      <div class="thumbs" style="grid-template-columns:repeat(4, 1fr)"><img src="shots/a_drag.png" alt="마안: 끌어 놓는 중"><img src="shots/e_hw.png" alt="마안: 그림에서 고르면 목록도 고른 상태"><img src="shots/e_list.png" alt="마안: 구성 목록 탭"><img src="shots/a_collect.png" alt="마안: 데이터 집계 포인트"></div>
      <div class="in">
        <h3>마안 · 틀에 끌어다 놓기 + 구성 목록 <span class="badge">추천</span></h3>
        <p>가안의 그림 조작(점선 자리에 끌어다 놓기, 그림에서 글자 고치기)을 기본으로 하고, 오른쪽 칸의 둘째 탭에 다안의 <b>구성 목록</b>을, 그 아래에 라안의 <b>빠진 것 확인</b>을 두었습니다. 그림에서 요소를 고르면 목록의 해당 줄도 함께 고른 상태가 됩니다.</p>
        <div class="pc">
          <div><b>좋은 점</b><ul><li>평소에는 그림에서 가장 적은 조작으로 만듭니다(16회).</li><li>전체를 점검하거나 여러 값을 연달아 고칠 때는 목록을 씁니다.</li><li>남은 일을 화면이 알려 줍니다.</li></ul></div>
          <div><b>부담되는 점</b><ul><li>같은 일을 하는 길이 둘(그림, 목록)이라 화면 요소가 조금 늘어납니다.</li><li>구현 범위는 가안 + 다안입니다.</li></ul></div>
        </div>
        <div class="foot"><a class="btn primary" style="background:var(--accent);color:#fff;border-color:var(--accent)" href="?p=e_combined">마안 열기</a><small>구현 부담: 중간(가안 뒤에 다안을 더하는 순서로 나눠 넣을 수 있습니다)</small></div>
      </div>
    </div>
    <div class="card">
      <div class="thumbs"><img src="shots/a_drag.png" alt="가안: 끌어 놓는 중"><img src="shots/a_hw.png" alt="가안: HW 구성도"><img src="shots/a_collect.png" alt="가안: 데이터 집계 포인트"></div>
      <div class="in">
        <h3>가안 · 틀에 끌어다 놓기</h3>
        <p>양식의 틀을 그림에 <b>점선 자리</b>로 미리 보여 주고, 설비 목록에서 끌어 그 자리에 놓습니다. 놓은 자리로 연결이 정해지므로 선은 자동으로 이어집니다. 글자와 선 표기는 그림에서 바로 눌러 고칩니다.</p>
        <div class="pc">
          <div><b>좋은 점</b><ul><li>조작이 가장 적습니다(16회).</li><li>무엇을 어디에 넣을 수 있는지 그림에 보입니다.</li><li>결과가 늘 양식 모양입니다.</li></ul></div>
          <div><b>부담되는 점</b><ul><li>작업 중에는 점선 자리가 그림에 섞여 보입니다('완성 그림 보기'로 숨김).</li><li>위치만 옮기려면 '위치 다듬기'로 바꿔야 합니다.</li></ul></div>
        </div>
        <div class="foot"><a class="btn" href="?p=a_slots">가안 열기</a><small>구현 부담: 중간</small></div>
      </div>
    </div>
    <div class="card">
      <div class="thumbs"><img src="shots/b_link.png" alt="나안: 선 잇는 중"><img src="shots/b_hw.png" alt="나안: 자유 배치"><img src="shots/b_tidy.png" alt="나안: 양식대로 정렬"></div>
      <div class="in">
        <h3>나안 · 자유 배치와 선 잇기</h3>
        <p>발표 자료를 만들 때처럼 요소를 <b>아무 곳에나</b> 놓고, 요소의 파란 점을 끌어 <b>선을 직접</b> 잇습니다. 이은 선으로 집계 장치·대상 설비·사무실 기기를 판단합니다. '양식대로 정렬'로 양식 자리에 맞춥니다.</p>
        <div class="pc">
          <div><b>좋은 점</b><ul><li>발표 자료 도구에 익숙하면 바로 씁니다.</li><li>양식과 다른 모양도 그릴 수 있습니다.</li></ul></div>
          <div><b>부담되는 점</b><ul><li>조작이 많습니다(24회). 선을 하나씩 이어야 합니다.</li><li>선을 빠뜨리면 표와 어긋납니다.</li><li>구현과 유지 부담이 가장 큽니다.</li></ul></div>
        </div>
        <div class="foot"><a class="btn" href="?p=b_free">나안 열기</a><small>구현 부담: 높음</small></div>
      </div>
    </div>
    <div class="card">
      <div class="thumbs"><img src="shots/c_hw.png" alt="다안: 구성 목록과 그림"><img src="shots/c_sort.png" alt="다안: 순서 바꾸기"><img src="shots/a_collect.png" alt="도면 그림은 같음" style="visibility:hidden"></div>
      <div class="in">
        <h3>다안 · 구성 목록과 그림</h3>
        <p>오른쪽 <b>구성 목록</b>에서 추가하고 고르면 그림이 바로 바뀝니다. 줄을 끌어 순서를 바꿉니다. 그림에서는 위치만 옮깁니다. 지금의 '데이터 수집 구성' 창을 화면 옆에 늘 붙여 둔 모양입니다.</p>
        <div class="pc">
          <div><b>좋은 점</b><ul><li>구성 전체가 한눈에 정리되어 보입니다.</li><li>지금 구조(서버가 그림을 그림)를 거의 그대로 씁니다.</li></ul></div>
          <div><b>부담되는 점</b><ul><li>그림이 아니라 목록을 보고 고칩니다(눈이 오갑니다).</li><li>설비가 많으면 목록이 길어집니다.</li></ul></div>
        </div>
        <div class="foot"><a class="btn" href="?p=c_outline">다안 열기</a><small>구현 부담: 낮음</small></div>
      </div>
    </div>
    <div class="card">
      <div class="thumbs"><img src="shots/d_step.png" alt="라안: 3단계"><img src="shots/d_collect.png" alt="라안: 집계 영역 단계"><img src="shots/a_collect.png" alt="" style="visibility:hidden"></div>
      <div class="in">
        <h3>라안 · 단계별 안내</h3>
        <p>그림 만드는 순서를 <b>단계</b>로 나누고, 단계마다 물음 하나에 답합니다. 지금 단계에 해당하는 부분만 그림에서 진하게 보입니다. 마지막 단계에서 빠진 것을 알려 줍니다.</p>
        <div class="pc">
          <div><b>좋은 점</b><ul><li>처음 쓰는 사람도 빠뜨리지 않고 끝까지 갑니다.</li><li>고를 것이 단추로 나와 있어 입력이 적습니다.</li></ul></div>
          <div><b>부담되는 점</b><ul><li>조작이 가장 많습니다(29회, 단계 이동 포함).</li><li>익숙해지면 단계가 번거롭습니다.</li></ul></div>
        </div>
        <div class="foot"><a class="btn" href="?p=d_steps">라안 열기</a><small>구현 부담: 낮음~중간</small></div>
      </div>
    </div>
  </div>

  <h2 class="sec">한눈에 비교</h2>
  <table class="cmp">
    <tr><th>항목</th><th>가안 · 틀에 끌어다 놓기</th><th>나안 · 자유 배치와 선 잇기</th><th>다안 · 구성 목록과 그림</th><th>라안 · 단계별 안내</th><th>마안 · 가안 + 구성 목록(추천)</th></tr>
    <tr><th>구성을 정하는 곳</th><td>그림(점선 자리)</td><td>그림(선)</td><td>오른쪽 목록</td><td>오른쪽 물음</td><td>그림, 필요하면 목록</td></tr>
    <tr><th>선</th><td>자동</td><td>직접 잇기</td><td>자동</td><td>자동</td><td>자동</td></tr>
    <tr><th>같은 과제 10가지의 조작 횟수</th><td class="n"><b>16회</b></td><td class="n">24회</td><td class="n">19회</td><td class="n">29회</td><td class="n"><b>16회</b>(그림으로)</td></tr>
    <tr><th>양식과 같은 모양이 나오는가</th><td>항상</td><td>'양식대로 정렬'을 눌러야</td><td>항상</td><td>항상</td><td>항상</td></tr>
    <tr><th>처음 쓰는 사람</th><td>점선 자리가 안내 역할</td><td>선으로 역할이 정해지는 규칙을 알아야 함</td><td>목록의 낱말을 알아야 함</td><td>가장 쉬움</td><td>점선 자리 + 빠진 것 확인</td></tr>
    <tr><th>익숙한 사람</th><td>가장 빠름</td><td>자유롭지만 손이 많이 감</td><td>빠름</td><td>단계 이동이 번거로움</td><td>가장 빠름</td></tr>
    <tr><th>문서의 표와 어긋날 위험</th><td>낮음(자리 = 구성)</td><td>있음(선을 빠뜨리면 어긋남)</td><td>낮음</td><td>낮음(빠진 것 확인)</td><td>낮음(빠진 것 확인)</td></tr>
    <tr><th>실제 도구에 넣는 부담</th><td>중간: 그림을 화면에서 그려야 함(자리 계산은 서버 그대로)</td><td>높음: 자유 배치 자료와 판단 규칙이 새로 필요</td><td>낮음: 지금 창을 옆 칸으로 옮김</td><td>낮음~중간: 다안에 단계 틀 추가</td><td>중간: 가안 + 다안</td></tr>
  </table>
  <p class="lead" style="margin-top:8px">조작 횟수는 점검 스크립트(<code>check.mjs</code>)가 실제 브라우저에서 마우스와 자판으로 열 가지 일을 끝냈을 때의 값입니다(제가 아는 가장 짧은 순서).</p>

  <h2 class="sec">추천</h2>
  <div class="note">
    <b>가안을 기본으로 하고 다안의 구성 목록을 보조 칸으로 두는 마안을 추천합니다.</b>
    <ul class="plain">
      <li>양식에 가깝게 만든다는 목표에는 "양식의 틀을 먼저 보여 주고 채운다"가 가장 잘 맞습니다. 사람이 선을 그리지 않아도 양식 모양이 나옵니다.</li>
      <li>조작이 가장 적고, 무엇을 넣을 수 있는지 그림에 보여 설명이 필요 없습니다.</li>
      <li>구성 목록(다안)은 전체를 한눈에 점검하거나 여러 값을 연달아 고칠 때 편하므로 보조로 남깁니다. 지금의 '데이터 수집 구성' 창은 이 칸으로 대신합니다.</li>
      <li>라안의 "빠진 것 확인"은 단계 없이도 쓸 수 있으므로 검증 결과 칸에 넣습니다.</li>
      <li>나안은 손이 많이 가고 표와 어긋날 위험이 있어 추천하지 않습니다. 자유롭게 옮기는 요구는 가안의 '위치 다듬기'가 맡습니다.</li>
    </ul>
  </div>

  <h2 class="sec">결정해 주실 것</h2>
  <table class="cmp">
    <tr><th>정할 것</th><th>선택지</th><th>추천</th></tr>
    <tr><td>기본 방식</td><td>가 / 나 / 다 / 라 / 마</td><td>마안(가안 + 다안 목록 + 빠진 것 확인)</td></tr>
    <tr><td>위치만 옮기는 방법(가안)</td><td>① '구성 / 위치 다듬기' 단추로 나눔(시안) ② 나누지 않고, 자리가 아닌 곳에 놓으면 위치만 옮김</td><td>①. 실수로 구성이 바뀌거나 상자가 어긋나는 일을 막습니다.</td></tr>
    <tr><td>도면에서 묶는 방법(2.7.1)</td><td>① 집계 장치 가까이에 놓으면 자동으로 묶음(가안) ② 목록에서 영역을 고름(다·라안) ③ 선으로 이음(나안)</td><td>① + 작은 도구줄의 '집계 영역 바꾸기'</td></tr>
    <tr><td>2.7.1 탭의 100% 크기 기준</td><td>① 작업판 너비에 맞춤, 세로는 스크롤(시안. 지금 도구의 2.1 작업판과 같음) ② 그림 전체가 보이게(지금 도구의 2.7.1 탭)</td><td>①. 글자를 읽을 수 있습니다. '전체' 단추를 함께 둡니다.</td></tr>
    <tr><td>양식에는 있고 도구에는 없는 요소</td><td>상위 시스템 옆 장치(GPU 서버), 노란 메모 상자</td><td>넣습니다(시안에 들어 있습니다). collection.json 에 항목 추가가 필요합니다.</td></tr>
  </table>

  <h2 class="sec">알아 두실 것</h2>
  <div class="note warn">
    <ul class="plain">
      <li>시안의 그림은 화면에서 그린 것(SVG)이고, 실제 도구의 그림(서버가 그린 PNG)과 글자 크기·간격이 조금 다릅니다. 양식의 요소와 배치 규칙은 같게 맞췄습니다.</li>
      <li>빨간색은 쓰지 않았습니다(신규 보라, 기존 파랑). 양식 원본의 빨간 점선은 보라 점선으로 그립니다.</li>
      <li>설계 내용과 실제 도구에 넣는 순서는 <code>docs/diagram_editor_design.md</code> 에 적었습니다.</li>
      <li>점검: 이 폴더에서 <code>node check.mjs "브라우저 실행 파일 경로"</code> 를 실행하면 다섯 화면의 열 가지 일을 실제 브라우저로 다시 해 봅니다.</li>
    </ul>
  </div>
</div>
</template>

<style>
  body { display:block; overflow:auto; }
  .wrap { max-width:1280px; margin:0 auto; padding:18px 20px 60px; }
  h1 { font-size:22px; margin:6px 0 4px; }
  h2.sec { font-size:17px; margin:30px 0 10px; padding-bottom:6px; border-bottom:2px solid var(--line); }
  p.lead { color:var(--sub); margin:0 0 6px; line-height:1.6; }
  .cards { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:16px; }
  .card { background:#fff; border:1px solid var(--line); border-radius:8px; overflow:hidden; display:flex; flex-direction:column; }
  .card.rec { border-color:var(--accent); box-shadow:0 0 0 2px var(--accent); }
  .card img { width:100%; display:block; border-bottom:1px solid var(--line); background:#f4f5f7; }
  .card .in { padding:12px 14px 14px; display:flex; flex-direction:column; gap:8px; flex:1; }
  .card h3 { margin:0; font-size:17px; display:flex; align-items:center; gap:8px; }
  .badge { font-size:12px; font-weight:normal; color:#fff; background:var(--accent); border-radius:10px; padding:1px 9px; }
  .card p { margin:0; line-height:1.55; }
  .card ul { margin:0; padding-left:18px; line-height:1.6; font-size:13px; }
  .card .pc { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  .card .pc b { font-size:13px; }
  .card .foot { display:flex; gap:8px; align-items:center; margin-top:auto; padding-top:6px; }
  .card .foot small { color:var(--sub); }
  .thumbs { display:grid; grid-template-columns:repeat(3, 1fr); gap:6px; padding:6px; border-bottom:1px solid var(--line); background:#f4f5f7; }
  .thumbs img { border:1px solid var(--line); border-radius:4px; cursor:zoom-in; }
  table.cmp { border-collapse:collapse; width:100%; background:#fff; font-size:13px; }
  table.cmp th, table.cmp td { border:1px solid var(--line); padding:7px 10px; text-align:left; vertical-align:top; line-height:1.5; }
  table.cmp th { background:#fafbfc; white-space:nowrap; }
  table.cmp td.n { text-align:center; white-space:nowrap; }
  table.cmp tr.rec td { background:#f3f8fd; }
  ol.steps, ul.plain { line-height:1.75; margin:6px 0; padding-left:22px; }
  .note { background:#fff; border:1px solid var(--line); border-left:4px solid var(--accent); border-radius:4px; padding:10px 14px; line-height:1.65; }
  .note.warn { border-left-color:#a15c00; }
  #big { position:fixed; inset:0; background:rgba(0,0,0,0.75); display:flex; align-items:center; justify-content:center; z-index:99; cursor:zoom-out; }
  #big img { max-width:94vw; max-height:92vh; background:#fff; border-radius:4px; }
  code { background:#eef0f3; padding:1px 5px; border-radius:3px; font-size:12px; }
</style>
