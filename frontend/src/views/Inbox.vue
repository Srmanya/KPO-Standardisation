<template>
	<TopBar v-if="!embedded" title="Inbox">
		<button class="btn" @click="process" :disabled="busy"><Icon name="refresh" />Process now</button>
	</TopBar>
	<div :class="embedded ? '' : 'content'">
		<div class="grid" style="grid-template-columns: 1fr 340px">
			<div class="card">
				<div class="card-b">
					<div class="row" style="margin-bottom:14px">
						<div class="field grow"><label>Client</label>
							<select class="select" v-model="client"><option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select></div>
						<button v-if="embedded" class="btn" style="align-self:flex-end" @click="process" :disabled="busy"><Icon name="refresh" />Process now</button>
					</div>
					<div class="drop" :class="{ over }" @click="pick" @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="drop">
						<input ref="inp" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.webp,.zip" hidden @change="(e) => send([...e.target.files])" />
						<template v-if="uploading"><span class="spin"></span><div class="mt">Uploading {{ uploading }}</div></template>
						<template v-else><b>Drop invoices, bills or a zip here</b><span>PDF and images. Each file becomes a draft entry for {{ clientName(client) }}.</span></template>
					</div>
				</div>
			</div>
			<div class="card">
				<div class="card-b">
					<div class="overline">How it works</div>
					<ol class="t2" style="padding-left:18px;margin:8px 0 0;line-height:1.9">
						<li>Files land here, one inbox per client.</li>
						<li>Every 5 minutes the system picks them up. Duplicates are caught by file fingerprint.</li>
						<li v-if="aiOn">Claude reads each document, detects the module and creates a checked draft entry.</li>
						<li v-else>AI is off: each file becomes an entry with the document attached, for keying.</li>
						<li>The entry appears under To do in My work, with its checks.</li>
					</ol>
				</div>
			</div>
		</div>

		<div class="tabs mt2">
			<a v-for="t in TABS" :key="t.key" class="tab" :class="{ on: tab === t.key }" @click="tab = t.key">{{ t.label }}<span class="n">{{ count(t) }}</span></a>
		</div>
		<div class="card" style="overflow:hidden">
			<div v-if="loading" class="loading"><span class="spin"></span></div>
			<div v-else-if="!visible.length" class="empty"><div class="big">Nothing here</div></div>
			<table v-else class="tbl">
				<thead><tr><th>Document</th><th>Client</th><th>Status</th><th>Module</th><th>Result</th><th class="w1"></th></tr></thead>
				<tbody>
					<tr v-for="r in visible" :key="r.name" :class="{ click: r.packet }" @click="r.packet && $router.push('/packet/' + r.packet)">
						<td><div class="cellmain">{{ r.file_name }}</div><div class="cellsub">{{ datetime(r.creation) }}<span v-if="r.ai_used"> · read by Claude</span></div></td>
						<td class="t2">{{ clientName(r.client) }}</td>
						<td><StatusPill :status="r.status" /></td>
						<td class="t2">{{ r.module || "" }}</td>
						<td class="t2" style="font-size:12.5px;max-width:360px">{{ r.message }}</td>
						<td class="w1"><a :href="r.file" target="_blank" class="btn ghost sm" @click.stop><Icon name="file" /></a></td>
					</tr>
				</tbody>
			</table>
		</div>
	</div>
</template>
<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from "vue";
import { call, upload } from "../api";
import { store, toast } from "../store";
import { datetime } from "../format";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
defineProps({ embedded: Boolean });
const TABS = [
	{ key: "keying", label: "Needs keying", st: ["Needs Keying", "Failed"] },
	{ key: "waiting", label: "Being read", st: ["New", "Processing"] },
	{ key: "created", label: "Created", st: ["Created"] },
	{ key: "dup", label: "Duplicates", st: ["Duplicate"] },
	{ key: "all", label: "All" },
];
const rows = ref([]), loading = ref(true), busy = ref(false), aiOn = ref(false), tab = ref("keying");
const client = ref(store.client || store.boot.clients[0]?.name), over = ref(false), uploading = ref(""), inp = ref(null);
const clientName = (c) => store.boot.clients.find((x) => x.name === c)?.client_name || c;
const count = (t) => (t.st ? rows.value.filter((r) => t.st.includes(r.status)).length : rows.value.length);
const visible = computed(() => { const t = TABS.find((x) => x.key === tab.value); return t.st ? rows.value.filter((r) => t.st.includes(r.status)) : rows.value; });
async function load() {
	try { const r = await call("inbox_list", { client: store.client || null }); rows.value = r.rows; aiOn.value = !!r.ai_enabled; }
	catch (e) { toast(e.message, "err"); } finally { loading.value = false; }
}
const pick = () => inp.value.click();
const drop = (e) => { over.value = false; send([...e.dataTransfer.files]); };
async function send(files) {
	if (!files.length || !client.value) return;
	const urls = [];
	try {
		for (let i = 0; i < files.length; i++) {
			uploading.value = `${i + 1} of ${files.length}`;
			const f = await upload(files[i]);
			urls.push(f.file_url);
		}
		const r = await call("inbox_add", { client: client.value, file_urls: urls });
		toast(`${r.added} document(s) added. Processing has started.`);
		load();
	} catch (e) { toast(e.message, "err", 7000); } finally { uploading.value = ""; }
}
async function process() {
	busy.value = true;
	try { await call("inbox_process", { client: store.client || null }); toast("Processing started"); setTimeout(load, 3000); }
	catch (e) { toast(e.message, "err"); } finally { busy.value = false; }
}
let timer;
watch(() => store.client, () => { client.value = store.client || client.value; load(); });
onMounted(() => { load(); timer = setInterval(load, 8000); });
onUnmounted(() => clearInterval(timer));
</script>
<style scoped>
.overline { font-size: 11px; font-weight: 600; letter-spacing: .6px; text-transform: uppercase; color: var(--muted-foreground); }
.drop { padding: 48px 24px; }
@media (max-width: 1000px) { .grid { grid-template-columns: 1fr !important; } }
</style>
