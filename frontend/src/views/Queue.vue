<template>
	<TopBar title="My work">
		<div class="search"><Icon name="search" /><input class="input" v-model="search" placeholder="Search party, invoice no, entry" @input="debounced" /></div>
		<button class="btn" @click="showBulk = true"><Icon name="upload" />Bulk upload</button>
		<button class="btn primary" @click="showNew = true"><Icon name="plus" />New entry <kbd>N</kbd></button>
	</TopBar>
	<div class="content">
		<div class="stats">
			<div v-for="s in statCards" :key="s.key" class="stat" :class="[s.tone, { on: view === s.key }]" @click="setView(s.key)">
				<div class="v">{{ store.counts[s.count] ?? "–" }}</div><div class="l">{{ s.label }}</div>
			</div>
		</div>

		<template v-if="view === 'inbox'"><Inbox embedded /></template>
		<template v-else>
		<div class="row" style="margin-bottom:12px">
			<span class="t2">{{ hint }}</span>
			<div class="grow"></div>
			<label v-if="store.counts.overdue" class="check" style="color:var(--destructive)"><input type="checkbox" v-model="lateOnly" @change="load" />Past SLA only ({{ store.counts.overdue }})</label>
			<select class="select" style="width:180px" v-model="ptype" @change="load">
				<option value="">All modules</option>
				<option v-for="t in store.boot.packet_types" :key="t">{{ t }}</option>
			</select>
		</div>
		<div class="card" style="overflow:hidden">
			<div v-if="loading" class="loading"><span class="spin"></span></div>
			<div v-else-if="!rows.length" class="empty">
				<div class="big">{{ emptyText.big }}</div><div>{{ emptyText.sub }}</div>
			</div>
			<table v-else class="tbl">
				<thead><tr>
					<th class="w1" v-if="selectable"><input type="checkbox" class="check" :checked="allSel" @change="toggleAll" /></th>
					<th>Party / Document</th><th>Module</th><th>Client</th><th class="num">Amount</th><th>Status</th><th>SLA</th><th class="w1"></th>
				</tr></thead>
				<tbody>
					<tr v-for="r in rows" :key="r.name" class="click" :class="{ sel: sel.has(r.name) }" @click="open(r)">
						<td class="w1" v-if="selectable" @click.stop><input type="checkbox" :checked="sel.has(r.name)" @change="toggle(r.name)" /></td>
						<td>
							<div class="cellmain">{{ r.party_name || r.document_no || r.packet_type }}</div>
							<div class="cellsub">{{ r.document_no || "No number" }} · {{ date(r.document_date) }} · <span class="mono">{{ r.name }}</span></div>
							<div v-if="r.status === 'Returned' && r.return_reason" class="cellsub" style="color:var(--amber)">↩ {{ r.return_reason }}</div>
						</td>
						<td class="t2">{{ r.packet_type }}</td>
						<td class="t2">{{ clientName(r.client) }}</td>
						<td class="num b">{{ money(r.document_total) }}</td>
						<td class="w1"><StatusPill :status="r.status" /> <span v-if="r.error_count" class="count-err" :title="r.error_count + ' errors'">{{ r.error_count }}</span></td>
						<td><Sla :hours="r.hours_left" :overdue="r.overdue" /></td>
						<td class="w1 muted"><Icon name="right" style="width:16px" /></td>
					</tr>
				</tbody>
			</table>
		</div>

		</template>

		<div class="floatbar" v-if="sel.size">
			<b>{{ sel.size }} selected</b><div class="grow"></div>
			<button class="btn teal" @click="bulkSubmit" :disabled="busy"><Icon name="send" />Submit for review</button>
			<button class="btn ghost" style="color:#fff" @click="sel.clear()">Clear</button>
		</div>
	</div>

	<Modal v-if="showNew" title="New entry" @close="showNew = false">
		<div class="grid">
			<div class="field"><label>Client</label>
				<select class="select" v-model="nw.client"><option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select></div>
			<div class="field"><label>Module</label>
				<div class="row wrap"><button v-for="t in entryModules(nw.client)" :key="t" class="btn sm" :class="{ primary: nw.type === t }" @click="nw.type = t">{{ t }}</button></div>
				<span class="hint">Modules are detected from the client's chart of accounts.</span></div>
		</div>
		<template #footer><button class="btn" @click="showNew = false">Cancel</button><button class="btn primary" :disabled="!nw.client" @click="createNew">Start</button></template>
	</Modal>

	<Modal v-if="showBulk" title="Bulk upload" wide @close="closeBulk">
		<div v-if="!bulkResult" class="grid">
			<div class="grid g2">
				<div class="field"><label>Client</label>
					<select class="select" v-model="bk.client"><option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select></div>
				<div class="field"><label>Module</label>
					<select class="select" v-model="bk.type"><option v-for="t in ['Purchase Invoice','Sales Invoice','Debit Note','Credit Note','Expense Claim']" :key="t">{{ t }}</option></select></div>
			</div>
			<FileDrop title="Drop the filled upload file (xlsx or csv)" hint="One row per invoice line. Rows with the same party and invoice no become one entry." accept=".xlsx,.csv" :current="bk.fileName" @uploaded="(f) => { bk.file = f.file_url; bk.fileName = f.file_name; }" />
			<a class="btn sm" style="width:max-content" href="/api/method/contetra_kpo.kpo.bulk_upload.download_format"><Icon name="download" />Download the standard format</a>
		</div>
		<div v-else>
			<div class="row" style="margin-bottom:12px"><StatusPill :status="bulkResult.status" /><b>{{ bulkResult.created }} entries created</b><span class="muted" v-if="bulkResult.skipped">· {{ bulkResult.skipped }} rows skipped</span></div>
			<pre class="mono" style="background:var(--row-hover);border:1px solid var(--line);border-radius:8px;padding:12px;max-height:300px;overflow:auto;white-space:pre-wrap">{{ bulkResult.log }}</pre>
		</div>
		<template #footer>
			<template v-if="!bulkResult"><button class="btn" @click="closeBulk">Cancel</button><button class="btn primary" :disabled="!bk.file || !bk.client || busy" @click="runBulk"><span v-if="busy" class="spin"></span>Create packets</button></template>
			<button v-else class="btn primary" @click="closeBulk">Done</button>
		</template>
	</Modal>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted } from "vue";
import { useRouter, useRoute } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money, date } from "../format";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
import Sla from "../components/Sla.vue";
import Modal from "../components/Modal.vue";
import FileDrop from "../components/FileDrop.vue";
import Inbox from "./Inbox.vue";

const router = useRouter(), route = useRoute();
const view = ref(["inbox", "ready", "fix", "submitted", "done"].includes(route.query.view) ? route.query.view : "ready"), ptype = ref(""), search = ref("");
const rows = ref([]), loading = ref(true), busy = ref(false);
const sel = reactive(new Set());
const showNew = ref(false), showBulk = ref(false), bulkResult = ref(null);
const nw = reactive({ client: store.client || store.boot.clients[0]?.name, type: "Purchase Invoice" });
const bk = reactive({ client: store.client || store.boot.clients[0]?.name, type: "Purchase Invoice", file: null, fileName: null });

const statCards = [
	{ key: "inbox", label: "New documents", count: "inbox" },
	{ key: "ready", label: "To do", count: "ready" },
	{ key: "fix", label: "Needs fixing", count: "fix", tone: "danger" },
	{ key: "submitted", label: "With checker", count: "submitted" },
	{ key: "done", label: "Done", count: "approved", tone: "good" },
];
const HINTS = {
	ready: "Complete each entry and submit it for review.",
	fix: "Errors to fix, or returned by the checker with a reason.",
	submitted: "Waiting for the checker. Nothing to do.",
	done: "Approved by the checker. The Project Owner sends these to the ERP.",
};
const hint = computed(() => HINTS[view.value] || "");
const lateOnly = ref(false);
const selectable = computed(() => ["ready", "fix"].includes(view.value));
const allSel = computed(() => rows.value.length && rows.value.every((r) => sel.has(r.name)));
const emptyText = computed(() => ({
	ready: { big: "Nothing to do", sub: "New documents become entries here. Press N to key one in." },
	fix: { big: "Nothing to fix", sub: "Every open entry passes its checks." },
	submitted: { big: "Nothing with the checker", sub: "Entries you submit for review appear here." },
	done: { big: "Nothing approved yet", sub: "" },
}[view.value] || { big: "Nothing here", sub: "" }));

function entryModules(client) {
	const c = store.boot.clients.find((x) => x.name === client);
	const mods = (c && c.modules) || [];
	const list = store.boot.packet_types.filter((t) => !mods.length || mods.includes(t));
	return list.length ? list : store.boot.packet_types;
}
const clientName = (c) => store.boot.clients.find((x) => x.name === c)?.client_name || c;
function setView(v) { view.value = v; sel.clear(); router.replace({ query: { view: v } }); load(); }
async function load() {
	loading.value = true;
	try {
		if (view.value === "inbox") return;
		let r = await call("queue", { view: lateOnly.value ? "overdue" : view.value, client: store.client || null, packet_type: ptype.value || null, search: search.value || null });
		if (lateOnly.value) { const keep = { ready: ["Draft", "Checked"], fix: ["Exceptions", "Returned"], submitted: ["Ready for Review"], done: [] }[view.value] || []; r = r.filter((x) => keep.includes(x.status)); }
		rows.value = r;
	} catch (e) { toast(e.message, "err"); } finally { loading.value = false; }
}
let t = null;
const debounced = () => { clearTimeout(t); t = setTimeout(load, 250); };
const open = (r) => router.push({ path: `/packet/${r.name}`, query: { view: view.value } });
const toggle = (n) => (sel.has(n) ? sel.delete(n) : sel.add(n));
const toggleAll = () => (allSel.value ? sel.clear() : rows.value.forEach((r) => sel.add(r.name)));
async function bulkSubmit() {
	busy.value = true;
	try {
		const r = await call("bulk", { names: [...sel], action: "submit" });
		toast(`${r.done.length} submitted` + (r.failed.length ? `, ${r.failed.length} still have errors` : ""), r.failed.length ? "warn" : "ok", 5000);
		sel.clear(); load();
	} catch (e) { toast(e.message, "err"); } finally { busy.value = false; }
}
function createNew() { showNew.value = false; router.push({ path: "/packet/new", query: { client: nw.client, type: nw.type } }); }
async function runBulk() {
	busy.value = true;
	try { bulkResult.value = await call("bulk_upload", { client: bk.client, packet_type: bk.type, file_url: bk.file }); }
	catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
function closeBulk() { const had = bulkResult.value; showBulk.value = false; bulkResult.value = null; bk.file = bk.fileName = null; if (had) load(); }
function key(e) {
	if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName) || showNew.value || showBulk.value) return;
	if (e.key === "n" || e.key === "N") { e.preventDefault(); showNew.value = true; }
}
watch(() => store.client, () => { nw.client = bk.client = store.client || store.boot.clients[0]?.name; load(); });
onMounted(() => { load(); window.addEventListener("keydown", key); });
onUnmounted(() => window.removeEventListener("keydown", key));
</script>
