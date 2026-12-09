<template>
	<TopBar title="Reconciliations">
		<button class="btn" @click="openNew('gst')"><Icon name="receipt" />New GST 2B reco</button>
		<button class="btn primary" @click="openNew('bank')"><Icon name="bank" />New bank reco</button>
	</TopBar>
	<div class="content">
		<div v-if="!L" class="loading"><span class="spin"></span></div>
		<template v-else>
			<h3 class="sec">Bank</h3>
			<div class="grid g3">
				<div v-for="b in L.bank" :key="b.name" class="card rc" @click="$router.push('/recon/bank/' + b.name)">
					<div class="card-b">
						<div class="row"><b>{{ b.bank_ledger_name }}</b><div class="grow"></div><StatusPill :status="b.status" /></div>
						<div class="muted" style="margin-top:2px">{{ cname(b.client) }} · {{ date(b.from_date) }} to {{ date(b.to_date) }}</div>
						<div class="row mt">
							<div class="grow"><div class="bar"><i :style="{ width: pctMatched(b) + '%' }"></i></div></div><span class="nums t2">{{ pctMatched(b) }}% matched</span>
						</div>
						<div class="row mt" style="font-size:12.5px">
							<span class="t2">{{ b.unmatched_bank_count || 0 }} bank · {{ b.unmatched_book_count || 0 }} book items open</span><div class="grow"></div>
							<span :class="Math.abs(b.difference || 0) < 1 ? 'pill green plain' : 'pill red plain'">{{ Math.abs(b.difference || 0) < 1 ? 'Ties' : 'Diff ' + money0(b.difference) }}</span>
						</div>
					</div>
				</div>
				<div v-if="!L.bank.length" class="card"><div class="empty">No bank reconciliations yet</div></div>
			</div>
			<h3 class="sec mt2">GST: GSTR 2B against books</h3>
			<div class="grid g3">
				<div v-for="g in L.gst" :key="g.name" class="card rc" @click="$router.push('/recon/gst/' + g.name)">
					<div class="card-b">
						<div class="row"><b>Period {{ period(g.return_period) }}</b><div class="grow"></div><StatusPill :status="g.status" /></div>
						<div class="muted" style="margin-top:2px">{{ cname(g.client) }}</div>
						<div class="row mt wrap" style="gap:6px">
							<span class="pill green plain">{{ g.matched_count || 0 }} matched</span>
							<span class="pill red plain" v-if="g.mismatch_count">{{ g.mismatch_count }} mismatch</span>
							<span class="pill red plain" v-if="g.missing_in_books_count">{{ g.missing_in_books_count }} not in books</span>
							<span class="pill violet plain" v-if="g.missing_in_2b_count">{{ g.missing_in_2b_count }} not in 2B</span>
						</div>
						<div class="row mt" style="font-size:12.5px"><span class="t2">ITC 2B {{ money0(g.itc_as_per_2b) }} · Books {{ money0(g.itc_as_per_books) }}</span></div>
					</div>
				</div>
				<div v-if="!L.gst.length" class="card"><div class="empty">No GST reconciliations yet</div></div>
			</div>
		</template>
	</div>

	<Modal v-if="nw" :title="nw.kind === 'bank' ? 'New bank reconciliation' : 'New GST 2B reconciliation'" @close="nw = null">
		<div class="grid">
			<div class="field"><label>Client</label><select class="select" v-model="nw.client"><option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select></div>
			<template v-if="nw.kind === 'bank'">
				<div class="field"><label>Bank account</label><select class="select" v-model="nw.bank_ledger"><option v-for="b in banks" :key="b.name" :value="b.name">{{ b.ledger_name }}</option></select>
					<span class="hint" v-if="!banks.length">No bank ledger for this client. Add one with type Bank in the playbook.</span></div>
				<div class="grid g2"><div class="field"><label>From</label><input type="date" class="input" v-model="nw.from_date" /></div><div class="field"><label>To</label><input type="date" class="input" v-model="nw.to_date" /></div></div>
			</template>
			<template v-else>
				<div class="field"><label>Return period</label><input type="month" class="input" v-model="nw.month" /></div>
				<div class="grid g2"><div class="field"><label>Books from</label><input type="date" class="input" v-model="nw.from_date" /></div><div class="field"><label>Books to</label><input type="date" class="input" v-model="nw.to_date" /></div></div>
			</template>
		</div>
		<template #footer><button class="btn" @click="nw = null">Cancel</button><button class="btn primary" @click="create" :disabled="busy">Create</button></template>
	</Modal>
</template>
<script setup>
import { ref, watch, onMounted } from "vue";
import { useRouter } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money0, date, addDays } from "../format";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
import Modal from "../components/Modal.vue";
const router = useRouter();
const L = ref(null), nw = ref(null), banks = ref([]), busy = ref(false);
const cname = (x) => store.boot.clients.find((c) => c.name === x)?.client_name || x;
const pctMatched = (b) => { const t = (b.matched_count || 0) + (b.unmatched_bank_count || 0); return t ? Math.round((b.matched_count || 0) / t * 100) : 0; };
const period = (p) => (p && p.length === 6 ? `${p.slice(0, 2)}/${p.slice(2)}` : p);
async function load() { try { L.value = await call("recon_list", { client: store.client || null }); } catch (e) { toast(e.message, "err"); } }
async function loadBanks() { banks.value = nw.value?.client ? await call("search_ledger", { client: nw.value.client, ledger_type: "Bank" }) : []; if (nw.value && banks.value[0]) nw.value.bank_ledger = banks.value[0].name; }
function openNew(kind) {
	const m = new Date(); m.setMonth(m.getMonth() - 1);
	nw.value = { kind, client: store.client || store.boot.clients[0]?.name, from_date: addDays(-30), to_date: addDays(0), month: m.toISOString().slice(0, 7), bank_ledger: null };
	if (kind === "bank") loadBanks();
}
watch(() => nw.value?.client, () => nw.value?.kind === "bank" && loadBanks());
async function create() {
	busy.value = true;
	try {
		const n = nw.value;
		const data = n.kind === "bank" ? { client: n.client, bank_ledger: n.bank_ledger, from_date: n.from_date, to_date: n.to_date }
			: { client: n.client, return_period: n.month.slice(5, 7) + n.month.slice(0, 4), from_date: n.from_date, to_date: n.to_date };
		const r = await call("new_recon", { kind: n.kind, data });
		router.push(`/recon/${n.kind}/${r.doc.name}`);
	} catch (e) { toast(e.message, "err", 6000); } finally { busy.value = false; }
}
watch(() => store.client, load);
onMounted(load);
</script>
<style scoped>
.sec { font-family: var(--font-sans); font-size: 11px; line-height: 16.5px; font-weight: 600; text-transform: uppercase; letter-spacing: .6px; color: var(--muted-foreground); margin: 0 0 12px; }
.rc { cursor: pointer; transition: border-color .12s; }
.rc:hover { border-color: var(--green); }
</style>
