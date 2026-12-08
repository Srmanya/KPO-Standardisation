<template>
	<div class="overlay" @mousedown.self="$emit('close')">
		<div class="modal" :class="{ wide }" @keydown.esc="$emit('close')">
			<div class="modal-h"><h3>{{ title }}</h3><button class="btn ghost sm" @click="$emit('close')"><Icon name="x" /></button></div>
			<div class="modal-b"><slot /></div>
			<div class="modal-f" v-if="$slots.footer"><slot name="footer" /></div>
		</div>
	</div>
</template>
<script setup>
import Icon from "./Icon.vue";
defineProps({ title: String, wide: Boolean });
defineEmits(["close"]);
</script>
