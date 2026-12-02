<!-- 가안 · 틀에 끌어다 놓기(원래 a_slots.html). 화면 틀은 ProtoFrame.vue, 동작은 shared.js, pages/a_slots.js, a_core.js(한 스코프로 묶는다). 시안 화면(docs/vue_ui.md 6장). -->
<script setup>
import ProtoFrame from "../ProtoFrame.vue";

defineProps({ cfg: { type: Object, required: true } });
</script>

<template>
<ProtoFrame :cfg="cfg" />
</template>
