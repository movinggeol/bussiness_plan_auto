// 사업계획서 설비 편집 화면의 진입점. 구성과 단계는 docs/vue_ui.md.
import "./styles/base.css";
import "./busy_buttons.js";   // 주 실행 단추의 처리 중 표시. 단추의 처리기를 감싸므로 기존 화면 스크립트보다 먼저 읽는다
import { createApp } from "vue";
import App from "./App.vue";

// 양식이 body 의 바로 아래 요소(header, main)를 쓰므로 body 에 붙인다
createApp(App).mount(document.body);

// 기존 화면 스크립트(src/legacy)는 화면 요소가 모두 생기고 양식을 읽은 뒤에 실행한다(원래 body 끝의 <script> 와 같은 때).
const sheets = [...document.querySelectorAll('link[rel="stylesheet"]')].filter((l) => !l.sheet);
Promise.all(sheets.map((l) => new Promise((done) => { l.addEventListener("load", done); l.addEventListener("error", done); })))
  .then(() => import("virtual:bpa-legacy"));
