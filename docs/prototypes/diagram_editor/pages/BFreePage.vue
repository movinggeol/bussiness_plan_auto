<!-- 나안 · 자유 배치와 선 잇기(원래 b_free.html). 화면 틀은 ProtoFrame.vue, 동작은 shared.js, pages/b_free.js(한 스코프로 묶는다). 시안 화면(docs/vue_ui.md 6장). -->
<script setup>
import ProtoFrame from "../ProtoFrame.vue";

defineProps({ cfg: { type: Object, required: true } });
</script>

<template>
<ProtoFrame :cfg="cfg" />
</template>
