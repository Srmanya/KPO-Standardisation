<template>
	<div class="top">
		<button class="btn ghost sm" @click="$router.push('/recon')"><Icon name="left" /></button>
		<h1>{{ R ? R.bank_ledger_name : "Bank reconciliation" }}</h1>
		<StatusPill v-if="R" :status="d.status" />
		<span class="muted" v-if="R">{{ cname(d.client) }} · {{ date(d.from_date) }} to {{ date(d.to_date) }}</span>
		<div class="grow"></div>
		<template v-if="R">
			<button v-if="R.actions.includes('run') && d.statement_file && d.books_file" class="btn" @click="act('run')" :disabled="!!busy"><span v-if="busy === 'run'" class="spin"></span><Icon name="refresh" />Match</button>
			<button v-if="d.unmatched_bank_count && R.actions.includes('run')" class="btn" @click="act('packets')" :disabled="!!busy">Book bank only items</button>
			<button v-if="R.actions.includes('submit')" class="btn primary" @click="act('submit')" :disabled="!!busy"><Icon name="send" />Submit for review</button>
			<template v-if="R.actions.includes('approve')">
				<button class="btn danger" @click="ret"><Icon name="undo" />Return</button>
				<button class="btn teal" @click="act('approve')"><Icon name="check" />Approve</button>
			</template>
		</template>
	</div>
	<div class="content">
		<div v-if="!R" class="loading"><span class="spin"></span></div>
		<template v-else>
			<div v-if="d.status === 'Returned' && d.return_reason" class="card" style="background:var(--violet-l);border-color:var(--border);margin-bottom:14px"><div class="card-b"><b>Returned:</b> {{ d.return_reason }}</div></div>

			<div class="grid g2" v-if="R.actions.includes('run')">
				<div class="field"><label>1. Bank statement (xlsx / csv from net banking)</label>
					<FileDrop :current="fname(d.statement_file)" title="Drop the bank statement" accept=".xlsx,.csv" :target="{ doctype: 'KPO Bank Reconciliation', docname: d.name, fieldname: 'statement_file' }" @uploaded="(x) => upd({ statement_file: x.file_url })" /></div>
				<div class="field"><label>2. Bank book from the client ERP (xlsx / csv)</label>
					<FileDrop :current="fname(d.books_file)" title="Drop the bank book" accept=".xlsx,.csv" :target="{ doctype: 'KPO Bank Reconciliation', docname: d.name, fieldname: 'books_file' }" @uploaded="(x) => upd({ books_file: x.file_url })" /></div>
			</div>

			<div class="grid g4 mt" v-if="d.bank_lines && d.bank_lines.length">
				<div class="card"><div class="card-b"><div class="muted" style="font-size:12px">Balance as per books</div>
					<input v-if="R.actions.includes('run')" class="input num b mt" type="number" step="0.01" :value="d.balance_as_per_books" @change="(e) => upd({ balance_as_per_books: +e.target.value })" />
					<div v-else class="big">{{ money(d.balance_as_per_books) }}</div></div></div>
				<div class="card"><div class="card-b"><div class="muted" style="font-size:12px">Balance as per bank</div>
					<input v-if="R.actions.includes('run')" class="input num b mt" type="number" step="0.01" :value="d.balance_as_per_bank" @change="(e) => upd({ balance_as_per_bank: +e.target.value })" />
					<div v-else class="big">{{ money(d.balance_as_per_bank) }}</div></div></div>
				<div class="card"><div class="card-b"><div class="muted" style="font-size:12px">Matched</div><div class="big">{{ d.matched_count }} <small class="muted" style="font-size:13px">of {{ d.bank_lines.length }} bank lines</small></div></div></div>
				<div class="card" :style="{ borderColor: ok ? 'var(--green)' : 'var(--red)' }"><div class="card-b"><div class="muted" style="font-size:12px">Unexplained difference</div>
					<div class="big" :style="{ color: ok ? 'var(--green-d)' : 'var(--red)' }">{{ ok ? "Nil" : money(d.difference) }}</div></div></div>
			</div>

			<div class="grid mt" style="grid-template-columns: 1fr 1.6fr" v-if="d.bank_lines && d.bank_lines.length">
				<div class="card">
					<div class="card-h"><h3>Reconciliation statement</h3></div>
					<div class="card-b">
						<dl class="kv">
							<dt>Balance as per books</dt><dd>{{ money(d.balance_as_per_books) }}</dd>
							<dt>Less: receipts not yet credited</dt><dd>− {{ money(d.deposits_not_credited) }}</dd>
							<dt>Add: payments not yet debited</dt><dd>+ {{ money(d.cheques_not_presented) }}</dd>
							<dt>Less: bank debits not in books</dt><dd>− {{ money(d.bank_debits_not_in_books) }}</dd>
							<dt>Add: bank credits not in books</dt><dd>+ {{ money(d.bank_credits_not_in_books) }}</dd>
						</dl>
						<div class="sep"></div>
						<dl class="kv"><dt class="b" style="color:var(--text)">Computed bank balance</dt><dd class="b">{{ money(d.computed_bank_balance) }}</dd>
							<dt>Balance as per bank</dt><dd>{{ money(d.balance_as_per_bank) }}</dd></dl>
					</div>
				</div>
				<div class="card">
					<div class="card-h"><h3>Open items</h3><div class="grow"></div>
						<div class="seg"><button :class="{ on: show === 'open' }" @click="show = 'open'">Open ({{ openCount }})</button><button :class="{ on: show === 'bank' }" @click="show = 'bank'">Bank lines</button><button :class="{ on: show === 'book' }" @click="show = 'book'">Book lines</button></div></div>
					<div style="max-height:460px;overflow:auto">
						<table class="tbl dense">
							<thead><tr><th>Side</th><th>Date</th><th>Particulars</th><th class="num">Out</th><th class="num">In</th><th>Match</th></tr></thead>
							<tbody>
								<tr v-for="(r, i) in visible" :key="i">
									<td><span class="pill plain" :class="r.side === 'Bank' ? 'blue' : 'grey'">{{ r.side }}</span></td>
									<td class="t2" style="white-space:nowrap">{{ date(r.date) }}</td>
									<td><div>{{ r.text }}</div><div class="cellsub" v-if="r.ref">Ref {{ r.ref }}</div>
										<div class="cellsub" v-if="r.packet"><router-link :to="'/packet/' + r.packet" style="color:var(--green-d);font-weight:600">→ {{ r.packet }}</router-link></div></td>
									<td class="num">{{ r.out ? money(r.out) : "" }}</td><td class="num">{{ r.in ? money(r.in) : "" }}</td>
									<td><StatusPill :status="r.status" /><div class="cellsub" v-if="r.rule">{{ r.rule }}</div></td>
								</tr>
								<tr v-if="!visible.length"><td colspan="6" class="muted">Nothing open. Everything matched.</td></tr>
							</tbody>
						</table>
					</div>
				</div>
			</div>
			<div v-else-if="!(d.statement_file && d.books_file)" class="empty mt"><div class="big">Add both files, then click Match</div><div>Headers like Date, Narration, Withdrawal, Deposit are picked up automatically.</div></div>
			<div v-else class="empty mt"><button class="btn primary" @click="act('run')"><Icon name="refresh" />Match now</button></div>
		</template>
	</div>
</template>
<script setup>
import { ref, computed, onMounted } from "vue";
import { useRoute } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money, date } from "../format";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
import FileDrop from "../components/FileDrop.vue";
const route = useRoute();
const R = ref(null), busy = ref(false), show = ref("open");
const d = computed(() => R.value?.doc || {});
const ok = computed(() => Math.abs(d.value.difference || 0) < 1);
const cname = (x) => store.boot.clients.find((c) => c.name === x)?.client_name || x;
const fname = (u) => (u ? decodeURIComponent(u.split("/").pop()) : null);
const all = computed(() => [
	...(d.value.bank_lines || []).map((b) => ({ side: "Bank", date: b.txn_date, text: b.description, ref: b.reference, out: b.withdrawal, in: b.deposit, status: b.match_status, rule: b.match_rule, packet: b.packet })),
	...(d.value.book_lines || []).map((k) => ({ side: "Books", date: k.posting_date, text: [k.voucher_no, k.particulars].filter(Boolean).join(" · "), ref: k.reference, out: k.credit, in: k.debit, status: k.match_status })),
]);
const openCount = computed(() => all.value.filter((r) => r.status !== "Matched").length);
const visible = computed(() => (show.value === "open" ? all.value.filter((r) => r.status !== "Matched") : all.value.filter((r) => r.side === (show.value === "bank" ? "Bank" : "Books"))).sort((a, b) => String(a.date).localeCompare(String(b.date))));
async function load() { R.value = await call("get_recon", { kind: "bank", name: route.params.name }); }
async function upd(data) { try { R.value = await call("update_recon", { kind: "bank", name: d.value.name, data }); } catch (e) { toast(e.message, "err"); } }
async function act(action, reason) {
	busy.value = action;
	try {
		R.value = await call("recon_action", { kind: "bank", name: d.value.name, action, reason });
		toast({ run: "Matched", packets: "Journal entries created in the queue", submit: "Submitted for review", approve: "Approved", return: "Returned" }[action]);
	} catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
function ret() { const r = prompt("What needs fixing?"); if (r) act("return", r); }
onMounted(() => load().catch((e) => toast(e.message, "err")));
</script>
<style scoped>.big { font-family: var(--font-display); color: var(--heading); font-size: 22px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }</style>
