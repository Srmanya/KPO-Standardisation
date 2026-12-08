<template>
	<div class="drop" :class="{ over }" @click="pick" @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="drop">
		<input ref="inp" type="file" :accept="accept" hidden @change="(e) => send(e.target.files[0])" />
		<template v-if="busy"><span class="spin"></span></template>
		<template v-else-if="current"><b>{{ current }}</b><span>Click or drop to replace</span></template>
		<template v-else><b>{{ title || "Drop a file here" }}</b><span>{{ hint || "or click to browse" }}</span></template>
	</div>
</template>
<script setup>
import { ref } from "vue";
import { upload } from "../api";
import { toast } from "../store";
const props = defineProps({ title: String, hint: String, accept: String, current: String, target: Object });
const emit = defineEmits(["uploaded"]);
const over = ref(false), busy = ref(false), inp = ref(null);
const pick = () => inp.value.click();
const drop = (e) => { over.value = false; send(e.dataTransfer.files[0]); };
async function send(file) {
	if (!file) return;
	busy.value = true;
	try {
		const f = await upload(file, props.target || {});
		emit("uploaded", f);
	} catch (e) { toast(e.message, "err"); }
	finally { busy.value = false; }
}
</script>
