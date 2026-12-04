<!-- 사업계획서 설비 편집 화면의 틀. body 에 바로 붙인다(양식이 body > header, body > main 을 쓴다). 정적 템플릿이고 동작은 src/legacy 가 id 로 붙인다(docs/vue_ui.md 3장). -->
<script setup>
import AppHeader from "./components/AppHeader.vue";
import WorkspacePanel from "./components/WorkspacePanel.vue";
import StageBox from "./components/StageBox.vue";
import SidePanel from "./components/SidePanel.vue";
import CheckPopup from "./components/CheckPopup.vue";
import AppDialogs from "./components/dialogs/AppDialogs.vue";
</script>

<template>
<AppHeader />
<div id="ended" hidden>프로그램을 끝냈습니다. 이 탭은 닫아도 됩니다. 다시 쓰려면 설비편집을 실행하십시오.</div>
<!-- 이 창이 보던 고객사가 다른 창에서 삭제되었거나 프로그램 판이 바뀜(2026-12-04 기능 점검, 07_history_save.js aliveTick). 편집을 막는다 -->
<div id="stale" hidden><span id="staleText"></span><button id="staleReload" class="primary">새로 고침</button></div>
<div id="offline" hidden>서버에 연결하지 못해 변경 내용을 저장하지 못했습니다. 설비편집 프로그램이 실행 중인지 확인하십시오. 5초마다 다시 시도합니다.</div>
<main>
  <WorkspacePanel />
  <StageBox />
  <SidePanel />
</main>
<CheckPopup />
<AppDialogs />
</template>
