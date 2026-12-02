<!-- 라안 · 단계별 안내(원래 d_steps.html). 화면 틀은 ProtoFrame.vue, 동작은 shared.js, pages/d_steps.js(한 스코프로 묶는다). 시안 화면(docs/vue_ui.md 6장). -->
<script setup>
import ProtoFrame from "../ProtoFrame.vue";

defineProps({ cfg: { type: Object, required: true } });
</script>

<template>
<ProtoFrame :cfg="cfg" />
</template>

<style>
  main { grid-template-columns:250px 1fr 410px; }
  #panel { display:flex; flex-direction:column; }
  #panel .body { flex:1; overflow:auto; }
  .no { width:22px; height:22px; border-radius:50%; color:#fff; display:inline-flex; align-items:center; justify-content:center; font-weight:bold; font-size:12px; flex:none; }
</style>
