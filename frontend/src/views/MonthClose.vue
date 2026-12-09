<template>
	<div class="top">
		<button v-if="M" class="btn ghost sm" @click="M = null; $router.push('/close')"><Icon name="left" /></button>
		<h1>{{ M ? `Month close · ${cname(d.client)} · ${period(d.period)}` : "Month close" }}</h1>
		<span v-if="M" class="pill" :class="d.status === 'Closed' ? 'green' : d.status === 'Ready for Sign Off' ? 'blue' : 'amber'">{{ d.status }}</span>
		<div class="grow"></div>
		<template v-if="M">
			<button v-if="d.status !== 'Closed'" class="btn" @click="refresh()"><Icon name="refresh" />Refresh checks</button>
			<button class="btn" @click="print"><Icon name="download" />Print pack</button>
			<button v-if="M.can_sign" class="btn primary" @click="showSign = true"><Icon name="check" />Sign off and lock period</button>
		</template>
		<template v-else>
			<select class="select clientpick" :value="store.client" @change="setClient($event.target.value)"><option value="">All clients</option><option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select>
			<button class="btn primary" @click="nw = { client: store.client || store.boot.clients[0]?.name, month: lastMonth() }"><Icon name="plus" />Start month close</button>
		</template>
	</div>
	<div class="content" id="pack">
		<!-- LIST -->
		<template v-if="!M">
			<div class="card" style="overflow:hidden">
				<table class="tbl" v-if="list.length">
					<thead><tr><th>Client</th><th>Period</th><th>Checklist</th><th>Status</th><th>Signed off</th></tr></thead>
					<tbody><tr v-for="r in list" :key="r.name" class="click" @click="open(r.name)">
						<td class="cellmain">{{ cname(r.client) }}</td><td>{{ period(r.period) }}</td>
						<td><span class="pill green plain">{{ r.pass_count || 0 }} pass</span> <span v-if="r.warn_count" class="pill amber plain">{{ r.warn_count }} warn</span> <span v-if="r.fail_count" class="pill red plain">{{ r.fail_count }} fail</span></td>
						<td><span class="pill" :class="r.status === 'Closed' ? 'green' : r.status === 'Ready for Sign Off' ? 'blue' : 'amber'">{{ r.status }}</span></td>
						<td class="t2">{{ r.signed_off_by ? userName(r.signed_off_by) : "" }}</td></tr></tbody>
				</table>
				<div v-else class="empty"><div class="big">No month close started</div><div>Start one for the month just ended.</div></div>
			</div>
		</template>

		<!-- PACK -->
		<template v-else>
			<div class="hero">
				<div><div class="overline">Gross profit</div><div class="kpi">{{ S ? money0(S.gross_profit) : "–" }}</div>
					<div class="sub" v-if="S">{{ S.gp_pct }}% of revenue {{ money0(S.revenue) }}</div></div>
				<div class="hero-r">
					<div class="overline">Checklist</div>
					<div class="row" style="gap:16px;margin-top:6px"><span><b>{{ d.pass_count }}</b> pass</span><span><b>{{ d.warn_count }}</b> warn</span><span><b>{{ d.fail_count }}</b> fail</span></div>
					<div class="bar mt" style="background:rgba(255,255,255,.18)"><i :style="{ width: pct + '%' }"></i></div>
				</div>
			</div>

			<div class="grid mt" style="grid-template-columns: 1.15fr 1fr">
				<div class="card">
					<div class="card-h"><h3>Closure checklist</h3><div class="grow"></div><span class="muted">checked by the system</span></div>
					<template v-for="g in groups" :key="g.area">
						<div class="area">{{ g.area }}</div>
						<div v-for="c in g.items" :key="c.check_name" class="ck">
							<span class="pill" :class="{ Pass: 'green', Warn: 'amber', Fail: 'red', 'Not applicable': 'grey' }[c.result]">{{ c.result }}</span>
							<div><div class="b">{{ c.check_name }}</div><div class="cellsub">{{ c.detail }}</div></div>
						</div>
					</template>
				</div>
				<div>
					<div class="card" v-if="d.status !== 'Closed'">
						<div class="card-h"><h3>Trial balance from {{ erp }}</h3></div>
						<div class="card-b">
							<FileDrop title="Drop the month end trial balance" hint="Ledger, debit, credit. Add a column per dimension for Gross profit by dimension." accept=".xlsx,.csv"
								:current="d.tb_file ? d.tb_file.split('/').pop() : null" @uploaded="(f) => refresh(f.file_url)" />
						</div>
					</div>
					<div class="card" :class="{ mt: d.status !== 'Closed' }" v-if="S">
						<div class="card-h"><h3>Profit and loss</h3><div class="grow"></div><span class="muted">{{ period(d.period) }}</span></div>
						<table class="tbl dense">
							<tbody>
								<tr v-for="r in S.pnl.filter((x) => x.direct)" :key="r.head"><td>{{ r.head }}</td><td class="num">{{ money0(r.amount) }}</td></tr>
								<tr class="gp"><td>Gross profit</td><td class="num">{{ money0(S.gross_profit) }}</td></tr>
							</tbody>
						</table>
						<div class="area" style="margin-top:6px">Below gross profit</div>
						<table class="tbl dense"><tbody>
							<tr v-for="r in S.pnl.filter((x) => !x.direct)" :key="r.head"><td class="t2">{{ r.head }}</td><td class="num t2">{{ money0(r.amount) }}</td></tr>
						</tbody></table>
					</div>
				</div>
			</div>

			<div v-if="S" class="grid mt" :style="{ gridTemplateColumns: dimNames.length ? '1fr 1fr' : '1fr' }">
				<div v-for="dn in dimNames" :key="dn" class="card">
					<div class="card-h"><h3>Gross profit by {{ dn }}</h3></div>
					<table class="tbl dense">
						<thead><tr><th>{{ dn }}</th><th class="num">Revenue</th><th class="num">Direct costs</th><th class="num">Gross profit</th><th style="width:28%">GP %</th></tr></thead>
						<tbody><tr v-for="r in S.by_dimension[dn]" :key="r.value"><td class="cellmain">{{ r.value }}</td><td class="num">{{ money0(r.revenue) }}</td><td class="num">{{ money0(r.direct_costs) }}</td><td class="num b">{{ money0(r.gross_profit) }}</td>
							<td><div class="row"><div class="bar grow"><i :style="{ width: Math.max(0, Math.min(100, r.gp_pct || 0)) + '%' }"></i></div><span class="nums" style="width:46px;text-align:right">{{ r.gp_pct ?? "–" }}%</span></div></td></tr></tbody>
					</table>
				</div>
				<div class="card">
					<div class="card-h"><h3>Balance sheet summary</h3></div>
					<table class="tbl dense"><thead><tr><th>Head</th><th class="num">Debit / (Credit)</th></tr></thead>
						<tbody><tr v-for="r in S.bs" :key="r.head"><td>{{ r.head }}<span class="cellsub" style="margin-left:6px">{{ r.section }}</span></td><td class="num">{{ r.amount < 0 ? "(" + money0(-r.amount) + ")" : money0(r.amount) }}</td></tr></tbody></table>
				</div>
			</div>
			<div v-if="d.status === 'Closed'" class="card mt"><div class="card-b t2">Signed off by {{ userName(d.signed_off_by) }} on {{ datetime(d.signed_off_on) }}. Books locked till {{ date(d.to_date) }}.</div></div>
		</template>
	</div>

	<Modal v-if="nw" title="Start month close" @close="nw = null">
		<div class="grid g2">
			<div class="field"><label>Client</label><select class="select" v-model="nw.client"><option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select></div>
			<div class="field"><label>Month</label><input type="month" class="input" v-model="nw.month" /></div>
		</div>
		<template #footer><button class="btn" @click="nw = null">Cancel</button><button class="btn primary" @click="start">Start</button></template>
	</Modal>
	<Modal v-if="showSign" title="Sign off the month" @close="showSign = false">
		<p class="t2" style="margin-top:0">Signing off locks {{ period(d.period) }}: no entry can be posted on or before {{ date(d.to_date) }}.</p>
		<div v-if="d.fail_count" class="field"><label>{{ d.fail_count }} check(s) failed. Why can the month close anyway?</label><textarea class="input" rows="3" v-model="signNote"></textarea></div>
		<template #footer><button class="btn" @click="showSign = false">Cancel</button><button class="btn primary" :disabled="d.fail_count && !signNote" @click="sign">Sign off</button></template>
	</Modal>
</template>
<script setup>
import { ref, computed, watch, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import { call } from "../api";
import { store, toast, setClient } from "../store";
import { money0, date, datetime, userName } from "../format";
import Icon from "../components/Icon.vue";
import Modal from "../components/Modal.vue";
import FileDrop from "../components/FileDrop.vue";
const route = useRoute(), router = useRouter();
const list = ref([]), M = ref(null), nw = ref(null), showSign = ref(false), signNote = ref("");
const d = computed(() => M.value?.doc || {});
const S = computed(() => d.value.summary);
const erp = computed(() => store.boot.clients.find((c) => c.name === d.value.client)?.erp_system || "the ERP");
const dimNames = computed(() => Object.keys(S.value?.by_dimension || {}));
const pct = computed(() => { const t = (d.value.pass_count || 0) + (d.value.warn_count || 0) + (d.value.fail_count || 0); return t ? Math.round((d.value.pass_count || 0) / t * 100) : 0; });
const groups = computed(() => { const g = []; for (const c of d.value.checklist || []) { let x = g.find((y) => y.area === c.area); if (!x) g.push((x = { area: c.area, items: [] })); x.items.push(c); } return g; });
const cname = (x) => store.boot.clients.find((c) => c.name === x)?.client_name || x;
const period = (p) => { if (!p || p.length !== 6) return p; const m = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][+p.slice(0, 2) - 1]; return `${m} ${p.slice(2)}`; };
const lastMonth = () => { const t = new Date(); t.setDate(1); t.setMonth(t.getMonth() - 1); return t.toISOString().slice(0, 7); };
async function loadList() { try { list.value = await call("close_list", { client: store.client || null }); } catch (e) { toast(e.message, "err"); } }
async function open(n) { router.push("/close/" + n); }
async function loadOne(n) { try { M.value = await call("close_get", { name: n }); } catch (e) { toast(e.message, "err"); } }
async function start() { try { const r = await call("close_new", { client: nw.value.client, month: nw.value.month }); nw.value = null; router.push("/close/" + r.doc.name); } catch (e) { toast(e.message, "err", 7000); } }
async function refresh(tb) { try { M.value = await call("close_refresh", { name: d.value.name, tb_file: tb || null }); toast("Checklist refreshed"); } catch (e) { toast(e.message, "err", 7000); } }
async function sign() { try { M.value = await call("close_signoff", { name: d.value.name, note: signNote.value || null }); showSign.value = false; toast("Month signed off and locked"); } catch (e) { toast(e.message, "err", 7000); } }
const print = () => window.print();
watch(() => route.params.name, (n) => (n ? loadOne(n) : ((M.value = null), loadList())));
watch(() => store.client, () => !M.value && loadList());
onMounted(() => (route.params.name ? loadOne(route.params.name) : loadList()));
</script>
<style scoped>
.hero { background: linear-gradient(135deg, var(--brand-blue), var(--brand-blue-dark)); color: #fff; border-radius: var(--radius-2xl); padding: 24px 28px; display: flex; gap: 24px; align-items: center; }
.hero .overline { font-size: 11px; font-weight: 600; letter-spacing: .6px; text-transform: uppercase; color: rgba(255,255,255,.7); }
.hero .kpi { font-family: var(--font-display); font-size: 36px; line-height: 44px; font-weight: 700; }
.hero .sub { color: rgba(255,255,255,.75); }
.hero-r { margin-left: auto; min-width: 280px; }
.hero-r b { font-family: var(--font-display); font-size: 20px; }
.hero .bar > i { background: var(--brand-green); }
.area { font-size: 11px; font-weight: 600; letter-spacing: .6px; text-transform: uppercase; color: var(--muted-foreground); padding: 14px 24px 4px; }
.ck { display: flex; gap: 12px; align-items: flex-start; padding: 10px 24px; border-top: 1px solid var(--border-soft); }
.ck .pill { min-width: 64px; justify-content: center; }
tr.gp td { font-family: var(--font-display); font-weight: 700; color: var(--heading); background: var(--accent); }
@media print { .top, .side { display: none !important; } .shell { display: block; } .content { overflow: visible; } }
@media (max-width: 1100px) { .grid { grid-template-columns: 1fr !important; } }
</style>
