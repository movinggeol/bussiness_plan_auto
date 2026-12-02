<!-- 시안 화면 틀: 머리줄, 사용법, 해 볼 일, 작업판, 오른쪽 칸(원래 shared.js 의 P.page 가 만들던 HTML). docs/vue_ui.md 6장 -->
<script setup>
import { onMounted, ref } from "vue";

// cfg: P.page 가 받는 설정(title, how, tools, below, right 는 시안마다 다른 HTML 문자열)
const props = defineProps({ cfg: { type: Object, required: true } });
const tools = ref(null);
// 시안마다 다른 도구 단추(cfg.tools)는 고정 단추 뒤에, 도구 줄 아래 내용(cfg.below)은 도구 줄 바로 뒤에 원래 HTML 그대로 넣는다
onMounted(() => {
  if (props.cfg.tools) tools.value.insertAdjacentHTML("beforeend", props.cfg.tools);
  if (props.cfg.below) tools.value.insertAdjacentHTML("afterend", props.cfg.below);
});
</script>

<template>
<header>
  <a class="btn" href="./" title="시안 목록으로 돌아갑니다">← 시안 목록</a>
  <h1>{{ cfg.title }}</h1>
  <span class="tabs"><button id="tabHW" class="on" title="2.1 HW 구성도를 만듭니다">HW 구성도 (2.1)</button><button id="tabCollect" title="2.7.1 그림을 만듭니다">데이터 집계 포인트 (2.7.1)</button></span>
  <span class="fill"></span>
  <button id="taskShow" title="해 볼 일 칸을 다시 폅니다" hidden>해 볼 일</button>
  <button id="btnSample" title="양식과 같은 예시로 채웁니다">예시 채우기</button>
  <button id="btnBlank" title="빈 양식에서 다시 시작합니다">처음부터</button>
</header>
<div id="how" v-html="cfg.how"></div>
<main>
  <div id="left"><section id="tasks"><h2>해 볼 일 <button id="taskHide" class="small" title="이 칸을 접어 그림을 넓힙니다">접기</button></h2><ol></ol><div id="taskSum"></div><div class="hint">시안마다 같은 일을 해 보고 비교합니다. 조작 횟수는 마우스 누름과 글자 입력 확정을 셉니다.</div></section></div>
  <section id="stageBox">
    <div id="tools" ref="tools"><button id="undo" title="실행 취소 (Ctrl+Z)">실행 취소</button><button id="redo" title="다시 실행 (Ctrl+Y)">다시 실행</button></div>
    <div id="stage"><svg id="canvas" xmlns="http://www.w3.org/2000/svg" font-family="Malgun Gothic, sans-serif"></svg></div>
    <div id="zoom"><button id="zoomOut" title="축소">−</button><button id="zoomFit" title="작업판 너비에 맞춤">100%</button><button id="zoomIn" title="확대">+</button><button id="zoomAll" title="그림 전체가 보이게 줄입니다">전체</button></div>
  </section>
  <div id="right" v-html="cfg.right || ''"></div>
</main>
</template>
