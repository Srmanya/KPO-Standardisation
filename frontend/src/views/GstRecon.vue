<template>
	<div class="top">
		<button class="btn ghost sm" @click="$router.push('/recon')"><Icon name="left" /></button>
		<h1>GSTR 2B · {{ period }}</h1>
		<StatusPill v-if="R" :status="d.status" />
		<span class="muted" v-if="R">{{ cname(d.client) }}</span>
		<div class="grow"></div>
		<template v-if="R">
			<button v-if="R.actions.includes('run') && d.gstr2b_file" class="btn" @click="act('run')" :disabled="!!busy"><span v-if="busy === 'run'" class="spin"></span><Icon name="refresh" />Reconcile</button>
			<button v-if="R.actions.includes('submit')" class="btn primary" @click="act('submit')"><Icon name="send" />Submit for review</button>
			<template v-if="R.actions.includes('approve')"><button class="btn danger" @click="ret"><Icon name="undo" />Return</button><button class="btn teal" @click="act('approve')"><Icon name="check" />Approve</button></template>
			<button v-if="d.results && d.results.length" class="btn" @click="csv"><Icon name="download" />Excel</button>
		</template>
	</div>
	<div class="content">
		<div v-if="!R" class="loading"><span class="spin"></span></div>
		<template v-else>
			<div class="grid g2" v-if="R.actions.includes('run')">
				<div class="field"><label>GSTR 2B (JSON downloaded from the GST portal, or xlsx / csv)</label>
					<FileDrop :current="fname(d.gstr2b_file)" title="Drop the GSTR 2B file" accept=".json,.xlsx,.csv" :target="{ doctype: 'KPO GST Reconciliation', docname: d.name, fieldname: 'gstr2b_file' }" @uploaded="(x) => upd({ gstr2b_file: x.file_url })" /></div>
				<div class="field"><label>Books side</label>
					<div class="seg" style="margin-bottom:8px"><button :class="{ on: d.books_source === 'Approved KPO Packets' }" @click="upd({ books_source: 'Approved KPO Packets' })">Approved packets</button><button :class="{ on: d.books_source !== 'Approved KPO Packets' }" @click="upd({ books_source: 'Uploaded Purchase Register' })">Upload purchase register</button></div>
					<FileDrop v-if="d.books_source !== 'Approved KPO Packets'" :current="fname(d.purchase_register_file)" title="Drop the purchase register" accept=".xlsx,.csv" :target="{ doctype: 'KPO GST Reconciliation', docname: d.name, fieldname: 'purchase_register_file' }" @uploaded="(x) => upd({ purchase_register_file: x.file_url })" />
					<div v-else class="card"><div class="card-b t2">Uses purchase invoices approved in this workbench, dated {{ date(d.from_date) }} to {{ date(d.to_date) }}.</div></div>
				</div>
			</div>

			<template v-if="d.results && d.results.length">
				<div class="stats mt">
					<div v-for="s in summary" :key="s.k" class="stat" :class="[s.tone, { on: filter === s.k }]" @click="filter = filter === s.k ? '' : s.k">
						<div class="v">{{ s.n }}</div><div class="l">{{ s.label }}</div></div>
					<div class="stat"><div class="v" style="font-size:18px">{{ money0(d.itc_as_per_2b) }}</div><div class="l">ITC as per 2B</div></div>
					<div class="stat"><div class="v" style="font-size:18px">{{ money0(d.itc_as_per_books) }}</div><div class="l">ITC as per books</div></div>
				</div>
				<div class="card" style="overflow:hidden">
					<table class="tbl">
						<thead><tr><th>Supplier</th><th>Invoice</th><th class="num">Books tax</th><th class="num">2B tax</th><th class="num">Difference</th><th>Result</th><th>Action</th></tr></thead>
						<tbody>
							<tr v-for="(r, i) in rows" :key="i">
								<td><div class="cellmain">{{ r.supplier_name }}</div><div class="cellsub mono">{{ r.supplier_gstin }}</div></td>
								<td><div>{{ r.invoice_no }}</div><div class="cellsub">{{ date(r.invoice_date) }}</div></td>
								<td class="num">{{ r.books_tax ? money(r.books_tax) : "–" }}</td>
								<td class="num">{{ r.gstr2b_tax ? money(r.gstr2b_tax) : "–" }}</td>
								<td class="num" :style="{ color: Math.abs(r.difference) >= 1 ? 'var(--red)' : '' }">{{ Math.abs(r.difference) >= 1 ? money(r.difference) : "" }}</td>
								<td><StatusPill :status="r.status" /></td>
								<td class="t2" style="font-size:12.5px;max-width:260px">{{ r.remarks }}<router-link v-if="r.packet" :to="'/packet/' + r.packet" style="color:var(--green-d);font-weight:600"> {{ r.packet }}</router-link></td>
							</tr>
						</tbody>
					</table>
				</div>
			</template>
			<div v-else class="empty mt"><div class="big">Add the 2B file, then Reconcile</div></div>
		</template>
	</div>
</template>
<script setup>
import { ref, computed, onMounted } from "vue";
import { useRoute } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money, money0, date } from "../format";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
import FileDrop from "../components/FileDrop.vue";
const route = useRoute();
const R = ref(null), busy = ref(false), filter = ref("");
const d = computed(() => R.value?.doc || {});
const period = computed(() => { const p = d.value.return_period || ""; return p.length === 6 ? `${p.slice(0, 2)}/${p.slice(2)}` : p; });
const cname = (x) => store.boot.clients.find((c) => c.name === x)?.client_name || x;
const fname = (u) => (u ? decodeURIComponent(u.split("/").pop()) : null);
const cnt = (s) => (d.value.results || []).filter((r) => r.status === s).length;
const summary = computed(() => [
	{ k: "Matched", label: "Matched", n: cnt("Matched"), tone: "good" },
	{ k: "Mismatch", label: "Amount mismatch", n: cnt("Mismatch"), tone: cnt("Mismatch") ? "danger" : "" },
	{ k: "Probable Match", label: "Probable match", n: cnt("Probable Match"), tone: cnt("Probable Match") ? "warn" : "" },
	{ k: "Missing in Books", label: "In 2B, not booked", n: cnt("Missing in Books"), tone: cnt("Missing in Books") ? "danger" : "" },
	{ k: "Missing in 2B", label: "Booked, not in 2B", n: cnt("Missing in 2B"), tone: cnt("Missing in 2B") ? "warn" : "" },
]);
const rows = computed(() => (d.value.results || []).filter((r) => !filter.value || r.status === filter.value));
async function load() { R.value = await call("get_recon", { kind: "gst", name: route.params.name }); }
async function upd(data) { try { R.value = await call("update_recon", { kind: "gst", name: d.value.name, data }); } catch (e) { toast(e.message, "err"); } }
async function act(action, reason) {
	busy.value = action;
	try { R.value = await call("recon_action", { kind: "gst", name: d.value.name, action, reason }); toast({ run: "Reconciled", submit: "Submitted for review", approve: "Approved", return: "Returned" }[action]); }
	catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
function ret() { const r = prompt("What needs fixing?"); if (r) act("return", r); }
function csv() {
	const head = ["Supplier GSTIN", "Supplier", "Invoice No", "Invoice Date", "Books Taxable", "Books Tax", "2B Taxable", "2B Tax", "Difference", "Result", "Remarks"];
	const lines = [head].concat((d.value.results || []).map((r) => [r.supplier_gstin, r.supplier_name, r.invoice_no, r.invoice_date, r.books_taxable, r.books_tax, r.gstr2b_taxable, r.gstr2b_tax, r.difference, r.status, r.remarks]));
	const text = lines.map((l) => l.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
	const a = document.createElement("a");
	a.href = URL.createObjectURL(new Blob(["﻿" + text], { type: "text/csv" }));
	a.download = `GSTR 2B Reconciliation ${d.value.client} ${d.value.return_period}.csv`;
	a.click();
}
onMounted(() => load().catch((e) => toast(e.message, "err")));
</script>
