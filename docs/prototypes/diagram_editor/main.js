// 그림 편집 화면 시안의 진입점. 주소의 ?p= 로 시안을 고른다(없으면 시안 목록). 보기와 점검 방법은 docs/vue_ui.md 6장.
import "./shared.css";
import { createApp } from "vue";
import { setPage } from "./frame.js";

// 키: [제목, 페이지 컴포넌트, 동작 스크립트(shared.js 와 함께 묶은 모듈), 틀을 쓰는가]
const PAGES = {
  index: ["그림 편집 화면 시안 비교", () => import("./pages/IndexPage.vue"), null, false],
  smoke: ["그리기 확인", () => import("./pages/SmokePage.vue"), () => import("virtual:proto/smoke"), false],
  a_slots: ["가안 · 틀에 끌어다 놓기", () => import("./pages/ASlotsPage.vue"), () => import("virtual:proto/a_slots"), true],
  b_free: ["나안 · 자유 배치와 선 잇기", () => import("./pages/BFreePage.vue"), () => import("virtual:proto/b_free"), true],
  c_outline: ["다안 · 구성 목록과 그림", () => import("./pages/COutlinePage.vue"), () => import("virtual:proto/c_outline"), true],
  d_steps: ["라안 · 단계별 안내", () => import("./pages/DStepsPage.vue"), () => import("virtual:proto/d_steps"), true],
  e_combined: ["마안 · 틀에 끌어다 놓기와 구성 목록", () => import("./pages/ECombinedPage.vue"), () => import("virtual:proto/e_combined"), true],
};
const [title, page, scripts, frame] = PAGES[new URLSearchParams(location.search).get("p")] || PAGES.index;
document.title = title;
const Page = (await page()).default;
if (frame) {
  setPage(Page);                     // 틀은 스크립트가 P.page(cfg) 로 붙인다(frame.js)
} else {
  createApp(Page).mount(document.body);
}
if (scripts) await scripts();
