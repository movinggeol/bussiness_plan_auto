<!-- 다안 · 구성 목록과 그림(원래 c_outline.html). 화면 틀은 ProtoFrame.vue, 동작은 shared.js, pages/c_outline.js(한 스코프로 묶는다). 시안 화면(docs/vue_ui.md 6장). -->
<script setup>
import ProtoFrame from "../ProtoFrame.vue";

defineProps({ cfg: { type: Object, required: true } });
</script>

<template>
<ProtoFrame :cfg="cfg" />
</template>

<style>
  main { grid-template-columns:250px 1fr 410px; }
  #tree label { display:inline-flex; align-items:center; gap:4px; font-size:13px; }
  #tree .links { margin:2px 6px 0; padding:2px 8px 4px; }
  #tree .links .line { margin-left:26px; }
  .no { width:22px; height:22px; border-radius:50%; color:#fff; display:inline-flex; align-items:center; justify-content:center; font-weight:bold; font-size:12px; flex:none; }
  .chip.arm { cursor:pointer; }
</style>
