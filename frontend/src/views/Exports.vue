<template>
	<TopBar title="Exports" />
	<div class="content">
		<div v-if="!E" class="loading"><span class="spin"></span></div>
		<template v-else>
			<h3 class="sec">Ready to export</h3>
			<div class="grid g3" v-if="E.ready.length">
				<div v-for="r in E.ready" :key="r.client + r.packet_type" class="card">
					<div class="card-b">
						<div class="row"><b>{{ r.packet_type }}</b><div class="grow"></div><span class="pill green plain">{{ r.n }} approved</span></div>
						<div class="muted" style="margin-top:2px">{{ cname(r.client) }} · {{ erp(r.client) }}</div>
						<div class="row mt"><span class="big">{{ money0(r.amount) }}</span><div class="grow"></div>
							<button class="btn primary" @click="start(r)"><Icon name="download" />Export</button></div>
						<div class="muted" style="font-size:12px;margin-top:6px">{{ date(r.first) }} to {{ date(r.last) }}</div>
					</div>
				</div>
			</div>
			<div v-else class="card"><div class="empty"><div class="big">Nothing waiting</div><div>Approved entries show up here, grouped by client and type.</div></div></div>

			<h3 class="sec" style="margin-top:26px">History</h3>
			<div class="card" style="overflow:hidden">
				<table class="tbl">
					<thead><tr><th>Batch</th><th>Client</th><th>Module</th><th>Template</th><th class="num">Entries</th><th class="num">Amount</th><th>Status</th><th></th></tr></thead>
					<tbody>
						<tr v-for="b in E.batches" :key="b.name">
							<td><div class="mono">{{ b.name }}</div><div class="cellsub">{{ date(b.from_date) }} to {{ date(b.to_date) }} · {{ userName(b.owner) }}</div></td>
							<td>{{ cname(b.client) }}</td><td class="t2">{{ b.packet_type }}</td><td class="t2">{{ b.template }}</td>
							<td class="num">{{ b.packet_count }}</td><td class="num b">{{ money0(b.total_amount) }}</td>
							<td><StatusPill :status="b.status" /><div class="cellsub" v-if="b.erp_reference">ERP ref {{ b.erp_reference }}</div></td>
							<td class="w1"><div class="row">
								<a v-if="b.export_file" :href="b.export_file" class="btn sm"><Icon name="download" />File</a>
								<button v-if="b.status === 'Generated'" class="btn sm teal" @click="uploaded(b)">Mark uploaded</button>
								<button v-if="b.status === 'Generated' && store.boot.is_lead" class="btn sm ghost danger" @click="cancel(b)">Cancel</button>
							</div></td>
						</tr>
						<tr v-if="!E.batches.length"><td colspan="8" class="muted">No exports yet</td></tr>
					</tbody>
				</table>
			</div>
		</template>
	</div>

	<Modal v-if="nw" title="Export to ERP" @close="nw = null">
		<div v-if="!done" class="grid">
			<div class="t2">{{ nw.packet_type }} for <b>{{ cname(nw.client) }}</b> ({{ erp(nw.client) }})</div>
			<div class="field"><label>Import template</label>
				<select class="select" v-model="nw.template"><option v-for="t in templatesFor" :key="t.name" :value="t.name">{{ t.name }}{{ t.is_starter ? " (starter)" : "" }}</option></select>
				<span class="hint">Change columns under Export Templates.</span></div>
			<div class="grid g2"><div class="field"><label>Posting date from</label><input type="date" class="input" v-model="nw.from_date" /></div>
				<div class="field"><label>to</label><input type="date" class="input" v-model="nw.to_date" /></div></div>
			<div class="hint">Every approved entry in this range goes into one file and is locked as Exported, so nothing can go out twice.</div>
		</div>
		<div v-else class="empty" style="padding:20px">
			<div class="big" style="color:var(--green-d)">File ready: {{ done.packet_count }} entries</div>
			<a :href="done.export_file" class="btn primary mt"><Icon name="download" />Download</a>
			<div class="mt t2">Upload it in {{ erp(nw.client) }}, then mark the batch as uploaded with the ERP reference.</div>
		</div>
		<template #footer>
			<template v-if="!done"><button class="btn" @click="nw = null">Cancel</button><button class="btn primary" :disabled="!nw.template || busy" @click="generate"><span v-if="busy" class="spin"></span>Generate file</button></template>
			<button v-else class="btn" @click="nw = null; done = null; load()">Close</button>
		</template>
	</Modal>
</template>
<script setup>
import { ref, computed, watch, onMounted } from "vue";
import { call } from "../api";
import { store, toast } from "../store";
import { money0, date, userName } from "../format";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
import Modal from "../components/Modal.vue";
const E = ref(null), nw = ref(null), done = ref(null), busy = ref(false);
const cname = (x) => store.boot.clients.find((c) => c.name === x)?.client_name || x;
const erp = (x) => store.boot.clients.find((c) => c.name === x)?.erp_system || "";
const templatesFor = computed(() => {
	if (!nw.value || !E.value) return [];
	const e = erp(nw.value.client);
	return E.value.templates
		.filter((t) => (!t.client || t.client === nw.value.client) && ["All Packet Types", nw.value.packet_type].includes(t.packet_type))
		.sort((a, b) => (b.client === nw.value.client) - (a.client === nw.value.client) || (b.erp_system === e) - (a.erp_system === e) || (b.packet_type === nw.value.packet_type) - (a.packet_type === nw.value.packet_type));
});
async function load() { try { E.value = await call("export_list", { client: store.client || null }); } catch (e) { toast(e.message, "err"); } }
function start(r) {
	nw.value = { client: r.client, packet_type: r.packet_type, from_date: r.first, to_date: r.last, template: null };
	done.value = null;
	setTimeout(() => { nw.value.template = templatesFor.value[0]?.name || null; });
}
async function generate() {
	busy.value = true;
	try { done.value = await call("create_export", { data: nw.value }); } catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
async function uploaded(b) {
	const ref_ = prompt("ERP import or voucher reference (optional)") ?? null;
	if (ref_ === null) return;
	try { await call("export_action", { name: b.name, action: "uploaded", erp_reference: ref_ }); toast("Marked as uploaded"); load(); } catch (e) { toast(e.message, "err"); }
}
async function cancel(b) {
	if (!confirm("Release these entries back to Approved? Only do this if the upload failed.")) return;
	try { await call("export_action", { name: b.name, action: "cancel" }); toast("Batch cancelled"); load(); } catch (e) { toast(e.message, "err"); }
}
watch(() => store.client, load);
onMounted(load);
</script>
<style scoped>
.sec { font-family: var(--font-sans); font-size: 11px; line-height: 16.5px; font-weight: 600; text-transform: uppercase; letter-spacing: .6px; color: var(--muted-foreground); margin: 0 0 12px; }
.big { font-family: var(--font-display); color: var(--heading); font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; }
</style>
