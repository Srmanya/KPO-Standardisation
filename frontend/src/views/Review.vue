<template>
	<TopBar title="Review">
		<span class="muted" style="font-size:12px"><kbd>J</kbd> <kbd>K</kbd> move · <kbd>A</kbd> approve · <kbd>R</kbd> return · <kbd>↵</kbd> open</span>
	</TopBar>
	<div class="rv">
		<aside class="rv-list">
			<div class="rv-list-h">
				<label class="check"><input type="checkbox" :checked="allSel" @change="toggleAll" :disabled="!rows.length" />{{ rows.length }} waiting</label>
				<div class="grow"></div>
				<button v-if="sel.size" class="btn teal sm" @click="bulkApprove" :disabled="busy"><Icon name="check" />Approve {{ sel.size }}</button>
			</div>
			<div v-if="loading" class="loading"><span class="spin"></span></div>
			<div v-else-if="!rows.length" class="empty"><div class="big">All reviewed</div><div>Nothing is waiting for you.</div></div>
			<div v-for="(r, i) in rows" :key="r.name" class="rv-item" :class="{ on: i === idx }" @click="pick(i)">
				<input type="checkbox" :checked="sel.has(r.name)" @click.stop="toggle(r.name)" />
				<div class="grow" style="min-width:0">
					<div class="row"><b class="ell">{{ r.party_name || r.packet_type }}</b><div class="grow"></div><span class="nums b">{{ money0(r.document_total) }}</span></div>
					<div class="row" style="margin-top:3px"><span class="muted ell" style="font-size:12px">{{ r.packet_type }} · {{ r.document_no }} · {{ clientName(r.client) }}</span><div class="grow"></div><Sla :hours="r.hours_left" :overdue="r.overdue" /></div>
					<div class="muted" style="font-size:11.5px;margin-top:2px">by {{ userName(r.maker) }} · {{ ago(r.modified) }}</div>
				</div>
			</div>
		</aside>

		<section class="rv-panel">
			<div v-if="!cur" class="empty" style="padding-top:120px"><div class="big">Pick an item</div></div>
			<div v-else-if="!P" class="loading"><span class="spin"></span></div>
			<template v-else>
				<div class="rv-scroll">
					<div class="row" style="margin-bottom:4px">
						<h2 style="margin:0;font-size:19px">{{ P.party?.party_name || d.packet_type }}</h2>
						<StatusPill :status="d.status" /><div class="grow"></div>
						<a v-if="P.attachment" :href="P.attachment.url" target="_blank" class="btn sm"><Icon name="file" />Document</a>
						<router-link :to="{ path: '/packet/' + d.name, query: { view: 'review' } }" class="btn sm"><Icon name="external" />Open full</router-link>
					</div>
					<div class="muted">{{ d.packet_type }} {{ d.document_no }} · {{ date(d.document_date) }} · {{ P.client?.client_name }} · <span class="mono">{{ d.name }}</span></div>

					<div class="grid g4 mt">
						<div class="mini"><div class="l">Taxable</div><div class="v">{{ money(d.taxable_total) }}</div></div>
						<div class="mini"><div class="l">Tax</div><div class="v">{{ money(d.tax_total) }}</div></div>
						<div class="mini"><div class="l">Document total</div><div class="v">{{ money(d.document_total) }}</div></div>
						<div class="mini"><div class="l">{{ d.tds_amount ? 'Net after TDS ' + d.tds_section : 'Net payable' }}</div><div class="v">{{ money(d.net_payable || d.document_total) }}</div></div>
					</div>

					<div class="card mt" v-if="interesting.length">
						<div class="card-h"><h3>Points to note</h3></div>
						<div v-for="c in interesting" :key="c.message" class="note" :class="c.overridden ? 'ov' : c.severity.toLowerCase()">
							<Icon :name="c.severity === 'Info' ? 'info' : 'alert'" /><div>{{ c.message }}<div v-if="c.overridden" class="muted" style="font-size:12px">Overridden by {{ userName(c.overridden_by) }}: {{ c.override_note }}</div></div>
						</div>
					</div>

					<div class="card mt" v-if="d.items && d.items.length">
						<div class="card-h"><h3>Lines</h3></div>
						<table class="tbl dense"><thead><tr><th>Description</th><th>Ledger</th><th class="num">Taxable</th><th class="num">GST</th><th class="num">Tax</th></tr></thead>
							<tbody><tr v-for="(it, i) in d.items" :key="i"><td>{{ it.description }}</td><td>{{ lbl(it.ledger) }}<div class="src" v-if="it.coding_source">{{ it.coding_source }}</div></td>
								<td class="num">{{ money(it.taxable_value) }}</td><td class="num">{{ it.gst_rate }}%</td><td class="num">{{ money((it.cgst || 0) + (it.sgst || 0) + (it.igst || 0)) }}</td></tr></tbody></table>
					</div>

					<div class="card mt">
						<div class="card-h"><h3>Accounting entry</h3><div class="grow"></div><span class="muted" style="font-size:12px">{{ P.client?.erp_system }}</span></div>
						<table class="tbl dense"><thead><tr><th>Ledger</th><th class="num">Debit</th><th class="num">Credit</th></tr></thead>
							<tbody><tr v-for="(l, i) in d.lines" :key="i"><td>{{ lbl(l.ledger) }}</td><td class="num">{{ l.debit ? money(l.debit) : '' }}</td><td class="num">{{ l.credit ? money(l.credit) : '' }}</td></tr></tbody></table>
					</div>
					<div style="height:70px"></div>
				</div>
				<div class="rv-actions">
					<template v-if="P.actions.includes('approve')">
						<button class="btn danger" @click="openReturn"><Icon name="undo" />Return <kbd>R</kbd></button>
						<div class="grow"></div>
						<button class="btn teal" @click="approve" :disabled="busy"><span v-if="busy" class="spin"></span><Icon name="check" />Approve <kbd>A</kbd></button>
					</template>
					<span v-else class="muted">You prepared this one, so another checker must approve it.</span>
				</div>
			</template>
		</section>
	</div>

	<Modal v-if="showReturn" title="Return to maker" @close="showReturn = false">
		<div class="field"><label>What needs fixing?</label>
			<textarea ref="reasonRef" class="input" rows="4" v-model="reason"></textarea>
			<div class="row wrap mt"><button v-for="q in QUICK" :key="q" class="btn sm" @click="reason = q">{{ q }}</button></div></div>
		<template #footer><button class="btn" @click="showReturn = false">Cancel</button><button class="btn danger" :disabled="!reason" @click="doReturn">Return</button></template>
	</Modal>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted, nextTick } from "vue";
import { useRouter } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money, money0, date, ago, userName } from "../format";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
import Sla from "../components/Sla.vue";
import Modal from "../components/Modal.vue";

const QUICK = ["Attach the supporting document", "Wrong ledger: please recode", "Amounts do not match the invoice", "Check GST treatment", "Check TDS section"];
const router = useRouter();
const rows = ref([]), idx = ref(0), P = ref(null), loading = ref(true), busy = ref(false);
const sel = reactive(new Set()), showReturn = ref(false), reason = ref(""), reasonRef = ref(null);
const cur = computed(() => rows.value[idx.value]);
const d = computed(() => P.value?.doc || {});
const allSel = computed(() => rows.value.length && rows.value.every((r) => sel.has(r.name)));
const interesting = computed(() => (d.value.checks || []).filter((c) => c.severity !== "Info" || /TDS|MSME|RCM/.test(c.check_code)));
const clientName = (c) => store.boot.clients.find((x) => x.name === c)?.client_name || c;
const lbl = (n) => (P.value?.ledgers?.[n]?.label) || n || "—";

async function load(keep) {
	loading.value = true;
	try {
		rows.value = await call("queue", { view: "review", client: store.client || null });
		if (!keep) idx.value = 0;
		if (idx.value >= rows.value.length) idx.value = Math.max(rows.value.length - 1, 0);
		await show();
	} catch (e) { toast(e.message, "err"); } finally { loading.value = false; }
}
async function show() {
	P.value = null;
	if (!cur.value) return;
	const name = cur.value.name;
	const res = await call("get_packet", { name });
	if (cur.value && cur.value.name === name) P.value = res;
}
function pick(i) { idx.value = i; show(); }
const toggle = (n) => (sel.has(n) ? sel.delete(n) : sel.add(n));
const toggleAll = () => (allSel.value ? sel.clear() : rows.value.forEach((r) => sel.add(r.name)));
async function approve() {
	busy.value = true;
	try { await call("packet_action", { name: cur.value.name, action: "approve" }); toast("Approved"); await load(true); }
	catch (e) { toast(e.message, "err", 6000); } finally { busy.value = false; }
}
function openReturn() { reason.value = ""; showReturn.value = true; nextTick(() => reasonRef.value?.focus()); }
async function doReturn() {
	try { await call("packet_action", { name: cur.value.name, action: "return", reason: reason.value }); showReturn.value = false; toast("Returned to maker"); await load(true); }
	catch (e) { toast(e.message, "err", 6000); }
}
async function bulkApprove() {
	busy.value = true;
	try {
		const r = await call("bulk", { names: [...sel], action: "approve" });
		toast(`${r.done.length} approved` + (r.failed.length ? `\n${r.failed.length} skipped: ${r.failed[0]}` : ""), r.failed.length ? "warn" : "ok", 6000);
		sel.clear(); await load();
	} catch (e) { toast(e.message, "err"); } finally { busy.value = false; }
}
function key(e) {
	if (showReturn.value || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
	if (e.key === "j" || e.key === "ArrowDown") { e.preventDefault(); if (idx.value < rows.value.length - 1) pick(idx.value + 1); }
	if (e.key === "k" || e.key === "ArrowUp") { e.preventDefault(); if (idx.value > 0) pick(idx.value - 1); }
	if ((e.key === "a" || e.key === "A") && P.value?.actions.includes("approve")) approve();
	if ((e.key === "r" || e.key === "R") && P.value?.actions.includes("approve")) { e.preventDefault(); openReturn(); }
	if (e.key === "Enter" && cur.value) router.push({ path: "/packet/" + cur.value.name, query: { view: "review" } });
	if (e.key === "x" && cur.value) toggle(cur.value.name);
}
watch(() => store.client, () => load());
onMounted(() => { load(); window.addEventListener("keydown", key); });
onUnmounted(() => window.removeEventListener("keydown", key));
</script>

<style scoped>
.rv { display: grid; grid-template-columns: 380px 1fr; flex: 1; min-height: 0; }
.rv-list { border-right: 1px solid var(--line); background: var(--card); overflow: auto; }
.rv-list-h { display: flex; align-items: center; gap: 8px; padding: 10px 14px; border-bottom: 1px solid var(--line); position: sticky; top: 0; background: var(--card); z-index: 2; height: 48px; }
.rv-item { display: flex; gap: 10px; align-items: flex-start; padding: 12px 14px; border-bottom: 1px solid var(--line-2); cursor: pointer; border-left: 3px solid transparent; }
.rv-item:hover { background: var(--row-hover); }
.rv-item.on { background: var(--accent); border-left-color: var(--green); }
.rv-item input { margin-top: 3px; accent-color: var(--green); }
.ell { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rv-panel { position: relative; display: flex; flex-direction: column; min-height: 0; min-width: 0; }
.rv-scroll { flex: 1; overflow: auto; padding: 20px 24px; }
.rv-actions { position: absolute; z-index: 5; left: 0; right: 0; bottom: 0; border-top: 1px solid var(--line); background: var(--card); padding: 10px 24px; display: flex; gap: 8px; align-items: center; }
.mini { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-xl); box-shadow: var(--shadow-xs); padding: 12px 14px; }
.mini .l { font-size: 11.5px; color: var(--subtle); font-weight: 600; }
.mini .v { font-family: var(--font-display); color: var(--heading); font-size: 17px; font-weight: 700; margin-top: 3px; font-variant-numeric: tabular-nums; }
.note { display: flex; gap: 10px; padding: 9px 16px; border-top: 1px solid var(--line-2); align-items: flex-start; }
.note svg { width: 16px; height: 16px; flex: none; margin-top: 1px; }
.note.error svg { color: var(--red); } .note.warning svg { color: var(--amber); } .note.info svg { color: var(--blue); } .note.ov svg { color: var(--subtle); }
.src { font-size: 10.5px; color: var(--green-d); font-weight: 600; }
@media (max-width: 1000px) { .rv { grid-template-columns: 1fr; grid-template-rows: 38% 1fr; } .rv-list { border-right: 0; border-bottom: 1px solid var(--line); } }
</style>
