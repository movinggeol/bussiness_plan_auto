// 시안 화면 틀을 붙인다. shared.js 의 P.page(cfg) 가 mountFrame(cfg) 를 부른다(원래는 body.innerHTML 에 틀 문자열을 넣었다).
import { createApp } from "vue";

let page = null;

/** 지금 시안의 페이지 컴포넌트(ProtoFrame 을 쓰고 그 시안의 양식을 가진다)를 정한다(main.js). */
export function setPage(component) { page = component; }

/** 페이지 컴포넌트를 body 에 붙인다. 붙이는 동안 틀이 모두 만들어지므로 돌아온 뒤 바로 틀 안의 요소를 찾을 수 있다. */
export function mountFrame(cfg) { createApp(page, { cfg }).mount(document.body); }
