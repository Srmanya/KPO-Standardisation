<template><span class="chip" :class="s.tone">{{ s.text }}</span></template>
<script setup>
import { computed } from "vue";
import { sla } from "../format";
const props = defineProps({ hours: Number, overdue: Boolean });
const s = computed(() => sla(props.hours, props.overdue));
</script>
