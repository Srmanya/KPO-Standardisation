<template>
	<div class="combo">
		<input ref="inp" class="input" :class="{ err: error }" :placeholder="placeholder" v-model="text" :readonly="readonly"
			@focus="openList" @input="onInput" @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)"
			@keydown.enter.prevent="choose(opts[hi])" @keydown.esc="open = false" @blur="close" />
		<div class="combo-list" v-if="open && !readonly">
			<div v-if="loading" class="combo-opt muted">Searching…</div>
			<div v-for="(o, i) in opts" :key="o.value" class="combo-opt" :class="{ on: i === hi }" @mousedown.prevent="choose(o)">
				<div>{{ o.label }}</div><div class="s" v-if="o.sub">{{ o.sub }}</div>
			</div>
			<div v-if="!loading && !opts.length" class="combo-opt muted">No match</div>
			<div v-if="allowCreate && text" class="combo-opt combo-add" @mousedown.prevent="$emit('create', text); open = false">+ Create “{{ text }}”</div>
		</div>
	</div>
</template>
<script setup>
import { ref, watch } from "vue";
const props = defineProps({ modelValue: String, label: String, fetcher: Function, placeholder: String, allowCreate: Boolean, error: Boolean, readonly: Boolean });
const emit = defineEmits(["update:modelValue", "picked", "create"]);
const text = ref(props.label || ""), open = ref(false), opts = ref([]), hi = ref(0), loading = ref(false), inp = ref(null);
watch(() => props.label, (v) => { if (!open.value) text.value = v || ""; });
let t = null;
async function load(q) {
	loading.value = true;
	try { opts.value = await props.fetcher(q); hi.value = 0; } finally { loading.value = false; }
}
function openList() { open.value = true; load(""); inp.value.select(); }
function onInput() { open.value = true; clearTimeout(t); t = setTimeout(() => load(text.value), 160); }
function move(d) { if (!opts.value.length) return; hi.value = (hi.value + d + opts.value.length) % opts.value.length; }
function choose(o) {
	if (!o) return;
	text.value = o.label; open.value = false;
	emit("update:modelValue", o.value); emit("picked", o);
}
function close() {
	setTimeout(() => {
		open.value = false;
		if (!text.value && props.modelValue) { emit("update:modelValue", null); emit("picked", null); }
		else text.value = props.label || text.value;
	}, 120);
}
defineExpose({ focus: () => inp.value.focus() });
</script>
