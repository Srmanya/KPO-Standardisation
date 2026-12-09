<template>
	<!-- ============ LIST: open payables and batches ============ -->
	<template v-if="!route.params.name">
		<div class="top">
			<h1>Payments</h1><div class="grow"></div>
			<select class="select clientpick" v-model="client" @change="loadAll"><option v-for="c in payClients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select>
			<button class="btn primary" :disabled="!A || !A.items.length || A.stale" :title="A && A.stale ? 'Load fresh open payables first' : ''" @click="openNew"><Icon name="plus" />New payment batch</button>
		</div>
		<div class="content">
			<div v-if="!A" class="loading"><span class="spin"></span></div>
			<template v-else>
				<div class="grid" style="grid-template-columns: 1fr 320px">
					<div class="stats" style="margin:0">
						<div class="stat"><div class="v">{{ money0(A.payable) }}</div><div class="l">Payable</div></div>
						<div class="stat warn"><div class="v">{{ money0(A.overdue) }}</div><div class="l">Overdue</div></div>
						<div class="stat" :class="A.msme_breaches.length ? 'danger' : 'good'"><div class="v">{{ money0(A.msme_breach_amount) }}</div><div class="l">MSME past limit</div></div>
						<div class="stat"><div class="v">{{ money0(A.advances) }}</div><div class="l">Advances to adjust</div></div>
					</div>
					<FileDrop :title="A.file_as_of ? 'Open payables as of ' + date(A.file_as_of) : 'Upload open payables'" :hint="A.file_as_of ? 'Drop a newer bill wise payables report to replace' : 'Bill wise payables report from ' + erp + ' (xlsx or csv)'" accept=".xlsx,.csv" @uploaded="apUpload" />
				</div>

				<div v-if="A.stale" class="alert warn mt"><Icon name="alert" /><div><b>{{ A.file_as_of ? 'Open payables are as of ' + date(A.file_as_of) + '.' : 'No open payables loaded yet.' }}</b>
					{{ A.erp_system }} is the master for what is still unpaid. Upload the bill wise payables report from {{ A.erp_system }} (valid for {{ A.max_days }} days) before starting a batch.</div></div>
				<div v-if="A.msme_breaches.length" class="alert danger mt"><Icon name="alert" /><div><b>{{ A.msme_breaches.length }} MSME bill(s) past the payment limit.</b>
					{{ A.msme_breaches.map((r) => r.party_name + ' ' + r.bill_no).join(', ') }}. Interest is payable under the MSMED Act and the amount is disallowed for tax if unpaid at year end. New batches put these first.</div></div>
				<div v-if="A.unknown_parties.length" class="alert warn mt"><Icon name="info" /><div><b>Not in the supplier master:</b> {{ A.unknown_parties.join(', ') }}. Add them before paying.</div></div>

				<div class="card mt" style="overflow:hidden">
					<div class="card-h"><h3>Payment batches</h3></div>
					<table class="tbl" v-if="batches.length">
						<thead><tr><th>Batch</th><th>Pay from</th><th>Payment date</th><th class="num">Total</th><th class="num">Bills</th><th>Status</th></tr></thead>
						<tbody><tr v-for="b in batches" :key="b.name" class="click" @click="$router.push('/payments/' + b.name)">
							<td class="cellmain mono">{{ b.name }}</td><td class="t2">{{ b.bank_ledger_name }}</td><td>{{ date(b.payment_date) }}</td>
							<td class="num b">{{ money0(b.total_amount) }}</td><td class="num">{{ b.line_count }}</td>
							<td><StatusPill :status="b.status" kind="batch" /> <span v-if="b.error_count && ['Draft','Exceptions'].includes(b.status)" class="count-err">{{ b.error_count }}</span></td></tr></tbody>
					</table>
					<div v-else class="empty"><div class="big">No payment batches yet</div><div>Upload open payables, then start a batch.</div></div>
				</div>

				<div class="card mt" style="overflow:hidden" v-if="A.by_party.length">
					<div class="card-h"><h3>Open payables by supplier</h3><div class="grow"></div><span class="muted">as of {{ date(A.as_of) }}</span></div>
					<div style="overflow:auto">
					<table class="tbl dense">
						<thead><tr><th>Supplier</th><th v-for="k in A.buckets" :key="k" class="num">{{ k === 'Not due' ? 'Not due' : k + ' days' }}</th><th class="num">Total</th><th>Bank details</th></tr></thead>
						<tbody><tr v-for="p in A.by_party" :key="p.party_name">
							<td><span class="cellmain">{{ p.party_name }}</span> <span v-if="p.msme" class="pill amber plain">MSME</span>
								<div v-if="p.advance" class="cellsub">Advance {{ money0(p.advance) }} to adjust</div></td>
							<td v-for="k in A.buckets" :key="k" class="num" :class="{ t2: !p[k] }">{{ p[k] ? money0(p[k]) : '·' }}</td>
							<td class="num b">{{ money0(p.total) }}</td>
							<td><template v-if="p.party"><span v-if="verified[p.party]" class="pill green plain">Verified</span>
								<button v-else class="btn sm" @click="editBank(p.party)">{{ store.boot.is_checker ? 'Verify' : 'View' }}</button></template>
								<span v-else class="pill red plain">Not in master</span></td></tr></tbody>
					</table></div>
				</div>
			</template>
		</div>
	</template>

	<!-- ============ ONE BATCH ============ -->
	<template v-else>
		<div class="top">
			<button class="btn ghost sm" @click="$router.push('/payments')"><Icon name="left" /></button>
			<h1>{{ B ? `${B.name} · ${cname(B.client)}` : "Payment batch" }}</h1>
			<StatusPill v-if="B" :status="B.status" kind="batch" />
			<div class="grow"></div>
			<template v-if="B">
				<template v-if="editable">
					<button class="btn" @click="save()" :disabled="busy"><Icon name="refresh" />Save and recheck</button>
					<button class="btn primary" @click="act('submit')" :disabled="busy || B.error_count > 0"><Icon name="send" />Submit for review</button>
				</template>
				<template v-if="B.status === 'Ready for Review' && B.can_review">
					<button class="btn" @click="ask = { kind: 'return', reason: '' }"><Icon name="undo" />Return</button>
					<button class="btn primary" @click="act('approve')" :disabled="busy"><Icon name="check" />Approve and create bank file</button>
				</template>
				<template v-if="B.status === 'Approved'">
					<a class="btn" :href="B.bank_file" download><Icon name="download" />Bank file</a>
					<button class="btn primary" @click="ask = { kind: 'uploaded', bank_reference: '' }"><Icon name="upload" />Mark uploaded to bank</button>
				</template>
				<template v-if="['Uploaded to Bank', 'Partly Paid'].includes(B.status)">
					<a v-if="B.bank_file" class="btn" :href="B.bank_file" download><Icon name="download" />Bank file</a>
					<button class="btn primary" @click="ask = { kind: 'result', all: false, file: null, paid_on: today() }"><Icon name="check" />Record bank result</button>
				</template>
				<button v-if="!['Paid', 'Partly Paid', 'Cancelled'].includes(B.status)" class="btn ghost" @click="ask = { kind: 'cancel', reason: '' }"><Icon name="x" /></button>
			</template>
		</div>
		<div class="content">
			<div v-if="!B" class="loading"><span class="spin"></span></div>
			<template v-else>
				<div class="hero">
					<div><div class="overline">Batch total</div><div class="kpi">{{ money0(B.total_amount) }}</div>
						<div class="sub">{{ B.line_count }} bill(s) · from {{ B.bank_ledger_name }} · pay on {{ date(B.payment_date) }}</div></div>
					<div class="steps">
						<div v-for="(s, i) in STEPS" :key="s" class="st" :class="{ done: i < stepAt, now: i === stepAt }"><i>{{ i < stepAt ? '✓' : i + 1 }}</i><span>{{ s }}</span></div>
					</div>
				</div>
				<div class="alert info mt" v-if="B.status === 'Uploaded to Bank'"><Icon name="info" /><div><b>Waiting for the client to approve the batch in the bank portal.</b> Once the bank processes it, download the status file from the bank and record the result here. Paid bills become payment entries for the ERP.</div></div>

				<div class="grid mt" style="grid-template-columns: minmax(0, 1fr) 300px; align-items:start">
					<div class="card" style="overflow:hidden">
						<div class="card-h"><h3>Bills in this batch</h3><div class="grow"></div>
							<button v-if="editable && addable.length" class="btn sm" @click="adding = true"><Icon name="plus" />Add bills</button></div>
						<div style="overflow:auto">
						<table class="tbl dense lines">
							<thead><tr><th>Supplier / bill</th><th>Due</th><th class="num">Outstanding</th><th class="num">Pay</th><th>Mode</th><th>Bank</th><th>Result</th><th v-if="editable"></th></tr></thead>
							<tbody><tr v-for="l in lines" :key="l.name">
								<td><div class="cellmain">{{ l.party_name }} <span v-if="l.msme" class="pill amber plain">MSME</span></div><div class="cellsub">{{ l.bill_no }} · {{ date(l.bill_date) }}</div></td>
								<td class="t2">{{ date(l.due_date) }}</td>
								<td class="num">{{ money0(l.outstanding) }}</td>
								<td class="num"><input v-if="editable" class="input num" style="width:120px;height:32px" type="number" v-model.number="l.pay_amount" /><b v-else>{{ money0(l.pay_amount) }}</b></td>
								<td><select v-if="editable" class="select" style="width:90px;height:32px" v-model="l.payment_mode"><option>NEFT</option><option>RTGS</option><option>IMPS</option><option>IFT</option></select><span v-else class="t2">{{ l.payment_mode }}</span></td>
								<td><span v-if="l.bank_verified" class="pill green plain">Verified</span><button v-else-if="l.party" class="btn sm" @click="editBank(l.party)">{{ store.boot.is_checker ? 'Verify' : 'View' }}</button></td>
								<td><StatusPill v-if="l.line_status !== 'Proposed'" :status="l.line_status" kind="batch" />
									<div v-if="l.utr" class="cellsub mono">{{ l.utr }}</div>
									<router-link v-if="l.packet" :to="'/packet/' + l.packet" class="cellsub">Entry {{ l.packet }}</router-link>
									<div v-if="l.remark" class="cellsub" style="color:var(--destructive)">{{ l.remark }}</div></td>
								<td v-if="editable" class="w1"><button class="btn ghost sm" @click="remove(l)"><Icon name="trash" /></button></td></tr></tbody>
						</table></div>
					</div>

					<div>
						<div class="card checks">
							<div class="card-h"><h3>Checks</h3><span v-if="errors.length" class="pill red plain">{{ errors.length }} to fix</span><span v-else class="pill green plain">All clear</span></div>
							<div v-for="c in errors" :key="c.name" class="chk error"><Icon name="alert" /><div class="grow">{{ c.message }}</div></div>
							<div v-if="!errors.length" class="chk info"><Icon name="checkcircle" /><div class="grow">No errors.</div></div>
							<div v-if="others.length" class="chk more" @click="more = !more"><Icon name="right" :style="{ transform: more ? 'rotate(90deg)' : '' }" /><div class="grow"><b>{{ others.length }} thing{{ others.length > 1 ? 's' : '' }} to look at</b></div></div>
							<template v-if="more"><div v-for="c in others" :key="c.name" class="chk" :class="c.severity.toLowerCase()"><Icon :name="c.severity === 'Warning' ? 'alert' : 'info'" /><div class="grow">{{ c.message }}</div></div></template>
						</div>
						<div class="card mt" v-if="editable">
							<div class="card-b grid">
								<div class="field"><label>Payment date</label><input type="date" class="input" v-model="B.payment_date" /></div>
								<div class="field"><label>Bank file format</label><select class="select" v-model="B.bank_template"><option v-for="t in B.templates" :key="t.name" :value="t.name">{{ t.name }}</option></select>
									<span class="hint">Match the columns to the client's bank in Export Templates.</span></div>
								<div class="field"><label>Available bank balance (optional)</label><input type="number" class="input" v-model.number="B.bank_balance" /></div>
							</div>
						</div>
						<div class="card mt"><div class="card-b t2" style="font-size:13px;line-height:1.7">
							Prepared by <b>{{ userName(B.prepared_by) }}</b><span v-if="B.approved_by"> · reviewed by <b>{{ userName(B.approved_by) }}</b></span>
							<div v-if="B.bank_reference">Bank reference {{ B.bank_reference }}</div>
						</div></div>
					</div>
				</div>
			</template>
		</div>
	</template>

	<!-- ============ MODALS ============ -->
	<Modal v-if="nw" title="New payment batch" @close="nw = null">
		<div class="grid">
			<div class="field"><label>Pay from</label><select class="select" v-model="nw.bank_ledger"><option v-for="b in A.banks" :key="b.name" :value="b.name">{{ b.ledger_name }}</option></select>
				<span class="hint" v-if="!A.banks.length">No bank ledger for this client.</span></div>
			<div class="grid g2">
				<div class="field"><label>Payment date</label><input type="date" class="input" v-model="nw.payment_date" /></div>
				<div class="field"><label>Include bills due by</label><input type="date" class="input" v-model="nw.due_by" /></div>
			</div>
			<div class="field"><label>Available bank balance (optional)</label><input type="number" class="input" v-model.number="nw.bank_balance" /><span class="hint">The batch cannot exceed it.</span></div>
			<span class="hint">MSME bills past their limit go first, then the oldest due. Bills on hold are left out.</span>
		</div>
		<template #footer><button class="btn" @click="nw = null">Cancel</button><button class="btn primary" :disabled="busy || !nw.bank_ledger" @click="create">Propose batch</button></template>
	</Modal>

	<Modal v-if="adding" title="Add bills" @close="adding = false">
		<div style="max-height:360px;overflow:auto">
			<label v-for="i in addable" :key="i.name" class="check" style="display:flex;padding:6px 0"><input type="checkbox" :value="i.name" v-model="picked" />
				<span class="grow">{{ i.party_name }} · {{ i.bill_no }}</span><span class="nums">{{ money0(i.outstanding) }}</span></label>
		</div>
		<template #footer><button class="btn" @click="adding = false">Cancel</button><button class="btn primary" :disabled="!picked.length" @click="addBills">Add {{ picked.length }}</button></template>
	</Modal>

	<Modal v-if="bank" :title="'Bank details · ' + bank.party_name" @close="bank = null">
		<div class="alert info" style="margin-bottom:14px"><Icon name="info" /><div>From the {{ bank.erp_system }} supplier list<span v-if="bank.parties_as_of"> as of {{ date(bank.parties_as_of) }}</span>. To change them, change them in {{ bank.erp_system }} and reload the supplier list in client setup.</div></div>
		<table class="tbl dense"><tbody>
			<tr><td class="t2">Beneficiary</td><td><b>{{ bank.beneficiary_name || "Missing" }}</b></td></tr>
			<tr><td class="t2">Account number</td><td class="mono">{{ bank.bank_account_no || "Missing" }}</td></tr>
			<tr><td class="t2">IFSC</td><td class="mono">{{ bank.ifsc || "Missing" }}</td></tr>
			<tr><td class="t2">MSME</td><td>{{ bank.msme_registered ? (bank.msme_category || "Registered") : "No" }}<span v-if="bank.udyam_no" class="t2"> · {{ bank.udyam_no }}</span></td></tr>
			<tr><td class="t2">Credit days</td><td>{{ bank.credit_days || "Not set" }}</td></tr>
			<tr v-if="bank.erp_status !== 'In ERP'"><td class="t2">In {{ bank.erp_system }}</td><td><span class="pill amber plain">To create in ERP</span></td></tr>
		</tbody></table>
		<div class="alert mt" :class="bank.bank_verified ? 'ok' : 'warn'"><Icon :name="bank.bank_verified ? 'checkcircle' : 'alert'" />
			<div v-if="bank.bank_verified"><b>Verified</b> by {{ userName(bank.bank_verified_by) }} on {{ date(bank.bank_verified_on) }}. A change in the ERP clears this.</div>
			<div v-else><b>{{ bank.bank_changed_on ? 'Changed in ' + bank.erp_system + ' on ' + date(bank.bank_changed_on) + '.' : 'Not verified.' }}</b> A Project Owner checks these details against a cancelled cheque or bank letter before any payment.</div></div>
		<template #footer>
			<button class="btn" @click="bank = null">Close</button>
			<button v-if="store.boot.is_checker && !bank.bank_verified && bank.bank_account_no && bank.ifsc" class="btn primary" @click="verifyBank" :disabled="busy"><Icon name="check" />Mark verified</button>
		</template>
	</Modal>

	<Modal v-if="ask" :title="{ return: 'Return to maker', uploaded: 'Uploaded to bank', result: 'Record bank result', cancel: 'Cancel batch' }[ask.kind]" @close="ask = null">
		<div class="grid">
			<div v-if="ask.kind === 'return' || ask.kind === 'cancel'" class="field"><label>Reason</label><textarea class="input" rows="3" v-model="ask.reason"></textarea></div>
			<div v-if="ask.kind === 'uploaded'" class="field"><label>Bank batch reference</label><input class="input" v-model="ask.bank_reference" /><span class="hint">Shown by the bank portal after upload. The client then approves the batch there.</span></div>
			<template v-if="ask.kind === 'result'">
				<FileDrop title="Drop the bank's status file" hint="xlsx or csv with reference, amount, status and UTR" accept=".xlsx,.csv" :current="ask.fileName" @uploaded="(f) => { ask.file = f.file_url; ask.fileName = f.file_name; ask.all = false; }" />
				<label class="check"><input type="checkbox" v-model="ask.all" :disabled="!!ask.file" />No status file: mark every bill paid</label>
				<div class="field"><label>Paid on</label><input type="date" class="input" v-model="ask.paid_on" /></div>
			</template>
		</div>
		<template #footer><button class="btn" @click="ask = null">Back</button><button class="btn primary" :disabled="busy || (ask.kind === 'result' && !ask.file && !ask.all)" @click="confirmAsk">Confirm</button></template>
	</Modal>
</template>

<script setup>
import { ref, computed, watch, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money0, date, today, addDays, userName } from "../format";
import Icon from "../components/Icon.vue";
import Modal from "../components/Modal.vue";
import FileDrop from "../components/FileDrop.vue";
import StatusPill from "../components/StatusPill.vue";

const route = useRoute(), router = useRouter();
const payClients = computed(() => store.boot.clients.filter((c) => (c.modules || []).includes("Payments")));
const client = ref((payClients.value.find((c) => c.name === store.client) || payClients.value[0])?.name);
const A = ref(null), batches = ref([]), B = ref(null), lines = ref([]), suppliers = ref([]);
const nw = ref(null), bank = ref(null), ask = ref(null), adding = ref(false), picked = ref([]), busy = ref(false), more = ref(false);
const STEPS = ["Prepared", "Reviewed", "Uploaded to bank", "Paid"];
const cname = (x) => store.boot.clients.find((c) => c.name === x)?.client_name || x;
const erp = computed(() => store.boot.clients.find((c) => c.name === client.value)?.erp_system || "the ERP");
const verified = computed(() => Object.fromEntries(suppliers.value.map((s) => [s.name, s.bank_verified])));
const editable = computed(() => B.value && ["Draft", "Exceptions", "Checked"].includes(B.value.status));
const errors = computed(() => (B.value?.checks || []).filter((c) => c.severity === "Error" && !c.overridden));
const others = computed(() => (B.value?.checks || []).filter((c) => c.severity !== "Error"));
const stepAt = computed(() => ({ Draft: 0, Exceptions: 0, Checked: 0, "Ready for Review": 1, Approved: 2, "Uploaded to Bank": 3, "Partly Paid": 3, Paid: 4 }[B.value?.status] ?? 0));
const addable = computed(() => { const have = new Set(lines.value.map((l) => l.ap_item)); return (A.value?.items || []).filter((i) => i.outstanding > 0 && !i.on_hold && !have.has(i.name) && !i.proposed); });

async function apUpload(f) {
	try { const r = await call("ap_upload", { client: client.value, file_url: f.file_url }); toast(`${r.items} open item(s) loaded` + (r.unknown_parties.length ? `, ${r.unknown_parties.length} supplier(s) not in master` : ""), r.unknown_parties.length ? "warn" : "ok", 6000); loadAp(); }
	catch (e) { toast(e.message, "err", 8000); }
}
async function loadAp() { try { A.value = await call("ap_get", { client: client.value }); } catch (e) { toast(e.message, "err"); } }
async function loadAll() {
	A.value = null;
	try {
		[batches.value, suppliers.value] = await Promise.all([call("pay_list", { client: client.value }), call("suppliers", { client: client.value })]);
		await loadAp();
	} catch (e) { toast(e.message, "err"); }
}
function setB(d) { B.value = d; lines.value = d.lines.map((l) => ({ ...l })); }
async function loadOne(n) {
	try { setB(await call("pay_get", { name: n })); client.value = B.value.client; A.value = await call("ap_get", { client: B.value.client }); } catch (e) { toast(e.message, "err"); }
}
function openNew() { nw.value = { bank_ledger: A.value.banks[0]?.name, payment_date: addDays(1), due_by: addDays(3), bank_balance: null }; }
async function create() {
	busy.value = true;
	try { const d = await call("pay_new", { client: client.value, ...nw.value }); nw.value = null; router.push("/payments/" + d.name); }
	catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
async function save(extra = {}) {
	busy.value = true;
	try {
		setB(await call("pay_save", { name: B.value.name, data: { payment_date: B.value.payment_date, bank_template: B.value.bank_template, bank_balance: B.value.bank_balance || null,
			lines: lines.value.map((l) => ({ name: l.name, pay_amount: l.pay_amount, payment_mode: l.payment_mode })), ...extra } }));
		toast(B.value.error_count ? `${B.value.error_count} error(s) to fix` : "All checks pass", B.value.error_count ? "warn" : "ok");
	} catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
function remove(l) { lines.value = lines.value.filter((x) => x !== l); save(); }
async function addBills() { adding.value = false; await save({ add: picked.value }); picked.value = []; }
async function act(action, extra = {}) {
	busy.value = true;
	try { setB(await call("pay_action", { name: B.value.name, action, ...extra })); toast({ submit: "Sent for review", approve: "Approved. Bank file ready", return: "Returned to maker", uploaded: "Marked uploaded", result: "Bank result recorded", cancel: "Batch cancelled" }[action]); }
	catch (e) { toast(e.message, "err", 8000); if (B.value) loadOne(B.value.name); } finally { busy.value = false; }
}
async function confirmAsk() {
	const a = ask.value; ask.value = null;
	if (a.kind === "return") await act("return", { reason: a.reason });
	else if (a.kind === "cancel") await act("cancel", { reason: a.reason });
	else if (a.kind === "uploaded") await act("uploaded", { bank_reference: a.bank_reference });
	else await act("result", { response_file: a.file, all_paid: a.all ? 1 : 0, paid_on: a.paid_on });
}
async function editBank(party) { try { bank.value = await call("supplier_bank", { party }); } catch (e) { toast(e.message, "err"); } }
async function verifyBank() {
	busy.value = true;
	try {
		await call("supplier_bank", { party: bank.value.name, verify: 1 });
		toast("Bank details verified"); bank.value = null;
		if (B.value) { if (editable.value) await save(); else await loadOne(B.value.name); } else loadAll();
	} catch (e) { toast(e.message, "err", 8000); } finally { busy.value = false; }
}
watch(() => route.params.name, (n) => (n ? loadOne(n) : loadAll()));
watch(() => store.client, (c) => { if (c && !route.params.name && payClients.value.some((x) => x.name === c)) { client.value = c; loadAll(); } });
onMounted(() => (route.params.name ? loadOne(route.params.name) : loadAll()));
</script>

<style scoped>
.hero { background: linear-gradient(135deg, var(--brand-blue), var(--brand-blue-dark)); color: #fff; border-radius: var(--radius-2xl); padding: 24px 28px; display: flex; gap: 24px; align-items: center; flex-wrap: wrap; }
.hero .overline { color: rgba(255,255,255,.7); }
.hero .kpi { font-family: var(--font-display); font-size: 36px; line-height: 44px; font-weight: 700; }
.hero .sub { color: rgba(255,255,255,.75); }
.steps { margin-left: auto; display: flex; gap: 18px; }
.st { display: flex; align-items: center; gap: 8px; color: rgba(255,255,255,.6); font-size: 13px; }
.st i { font-style: normal; width: 24px; height: 24px; border-radius: 50%; border: 1.5px solid rgba(255,255,255,.4); display: grid; place-items: center; font-size: 12px; font-weight: 600; }
.st.done { color: #fff; } .st.done i { background: var(--brand-green); border-color: var(--brand-green); color: var(--brand-blue-dark); }
.st.now { color: #fff; } .st.now i { border-color: #fff; }
.lines { min-width: 860px; }
.lines td, .lines th { white-space: nowrap; }
.lines td:first-child { white-space: normal; min-width: 200px; }
.checks .chk { display: flex; gap: 10px; align-items: center; padding: 9px 16px; border-top: 1px solid var(--border); font-size: 13px; }
.checks .chk svg { width: 16px; height: 16px; flex: none; }
.checks .chk.error svg { color: var(--destructive); }
.checks .chk.warning svg { color: var(--amber); }
.checks .chk.more { cursor: pointer; color: var(--muted-foreground); }
.alert { display: flex; gap: 12px; align-items: flex-start; padding: 14px 16px; border-radius: var(--radius-lg); font-size: 13.5px; line-height: 1.55; }
.alert svg { width: 16px; height: 16px; flex: none; margin-top: 2px; }
.alert.danger { background: var(--destructive-tint); color: var(--destructive); }
.alert.warn { background: var(--amber-tint); color: var(--amber); }
.alert.info { background: var(--teal-tint); color: var(--teal); }
.alert.ok { background: var(--accent); color: var(--accent-foreground); }
@media (max-width: 1100px) { .grid { grid-template-columns: 1fr !important; } .steps { margin-left: 0; flex-wrap: wrap; } }
</style>
