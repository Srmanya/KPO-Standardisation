<template>
	<div class="top">
		<button class="btn ghost sm" @click="$router.push('/clients')"><Icon name="left" /></button>
		<h1>{{ S ? S.client.client_name : "Client setup" }}</h1>
		<span v-if="S" class="pill" :class="S.client.setup_status === 'Live' ? 'green' : 'amber'">{{ S.client.setup_status }}</span>
		<div class="grow"></div>
		<button v-if="S && S.client.setup_status !== 'Live'" class="btn primary" @click="goLive" :disabled="!S.can_edit"><Icon name="check" />Complete setup</button>
	</div>
	<div v-if="!S" class="loading"><span class="spin"></span></div>
	<div v-else class="cs">
		<nav class="steps">
			<a v-for="(st, i) in STEPS" :key="st.key" class="step" :class="{ on: step === st.key, done: done(st.key) }" @click="step = st.key">
				<span class="num">{{ done(st.key) ? "✓" : i + 1 }}</span><span>{{ st.label }}</span>
			</a>
			<div class="hint" style="padding:16px 12px">A one time setup by the project lead. After going live only the Vertical Head or KPO Admin can change it.</div>
		</nav>
		<section class="pane">
			<!-- DETAILS -->
			<template v-if="step === 'details'">
				<h2>Client details</h2>
				<div class="card"><div class="card-b grid g3">
					<div class="field"><label>Client name</label><input class="input" v-model="c.client_name" :readonly="!S.can_edit" /></div>
					<div class="field"><label>Client ERP</label><select class="select" v-model="c.erp_system" :disabled="!S.can_edit"><option v-for="e in ERPS" :key="e">{{ e }}</option></select></div>
					<div class="field"><label>GSTIN</label><input class="input mono" v-model="c.gstin" :readonly="!S.can_edit" /></div>
					<div class="field"><label>Inbox alias</label><input class="input" v-model="c.email_alias" :readonly="!S.can_edit" placeholder="acme.kpo@contetra.com" /></div>
					<div class="field"><label>Amount tolerance (₹)</label><input class="input num" type="number" v-model.number="c.amount_tolerance" :readonly="!S.can_edit" /></div>
					<div class="field"><label>Learn coding after N approvals</label><input class="input num" type="number" v-model.number="c.learn_after" :readonly="!S.can_edit" /></div>
				</div></div>
				<h3 class="mt2">SLA (working days from receipt)</h3>
				<div class="card"><div class="card-b grid g3">
					<div class="field" v-for="s in SLA" :key="s[0]"><label>{{ s[1] }}</label><input class="input num" type="number" v-model.number="c[s[0]]" :readonly="!S.can_edit" /></div>
				</div></div>
				<div class="row mt"><div class="grow"></div><button class="btn primary" @click="saveDetails" :disabled="!S.can_edit">Save and continue</button></div>
			</template>

			<!-- CHART OF ACCOUNTS -->
			<template v-if="step === 'coa'">
				<h2>Chart of accounts</h2>
				<p class="t2">Upload the ledger list or trial balance exported from {{ c.erp_system }}. Ledgers are classified to Contetra reporting heads by rules on the name and parent group{{ aiOn ? ", and Claude suggests heads for the rest" : "" }}. Review, then save. This drives the checks, the modules and the month close pack.</p>
				<div class="grid g2" v-if="S.can_edit">
					<FileDrop title="Drop the ledger list or trial balance" hint="xlsx or csv: ledger name, parent group, code, balance" accept=".xlsx,.csv" :current="coaFile && coaFile.name" @uploaded="(f) => propose(f)" />
					<div class="card"><div class="card-b">
						<div class="row"><div class="stat-mini"><b>{{ S.ledgers.length }}</b><span>ledgers saved</span></div><div class="stat-mini"><b :class="{ bad: S.unmapped }">{{ S.unmapped }}</b><span>without a head</span></div></div>
						<label class="check mt"><input type="checkbox" :checked="useAi && aiOn" @change="useAi = $event.target.checked" :disabled="!aiOn" />Ask Claude for ledgers the rules can't place {{ aiOn ? "" : "(AI is off)" }}</label>
					</div></div>
				</div>
				<div v-if="busy" class="loading"><span class="spin"></span></div>
				<div v-if="proposal" class="card mt">
					<div class="card-h"><h3>Review mapping</h3><span class="muted">{{ proposal.rows.length }} ledgers · {{ proposal.rows.filter((r) => !r.reporting_head).length }} unmapped</span><div class="grow"></div>
						<div class="seg"><button :class="{ on: flt === 'all' }" @click="flt = 'all'">All</button><button :class="{ on: flt === 'todo' }" @click="flt = 'todo'">Unmapped</button><button :class="{ on: flt === 'ai' }" @click="flt = 'ai'">From Claude</button></div>
						<button class="btn primary" @click="saveCoa" :disabled="busy">Save chart</button></div>
					<div v-if="proposal.ai_note" class="note">{{ proposal.ai_note }}</div>
					<div style="max-height:520px;overflow:auto">
						<table class="tbl dense">
							<thead><tr><th>Ledger</th><th>Group in ERP</th><th class="num">Balance</th><th style="width:280px">Reporting head</th><th>Source</th></tr></thead>
							<tbody><tr v-for="r in shownRows" :key="r.ledger_name">
								<td class="cellmain">{{ r.ledger_name }}<div class="cellsub" v-if="r.ledger_code">{{ r.ledger_code }}</div></td>
								<td class="t2">{{ r.ledger_group }}</td><td class="num">{{ r.balance ? money(r.balance) : "" }}</td>
								<td><select class="select" v-model="r.reporting_head" :class="{ err: !r.reporting_head }" @change="r.source = 'Manual'"><option :value="null">Pick a head</option><option v-for="h in proposal.heads" :key="h">{{ h }}</option></select></td>
								<td><span class="pill plain" :class="r.source === 'AI' ? 'amber' : r.source === 'Manual' ? 'navy' : r.source ? 'green' : 'red'">{{ r.source || "None" }}</span></td>
							</tr></tbody>
						</table>
					</div>
				</div>
				<div v-else-if="S.ledgers.length" class="card mt">
					<div class="card-h"><h3>Saved chart</h3><div class="grow"></div><div class="seg"><button :class="{ on: flt === 'all' }" @click="flt = 'all'">All</button><button :class="{ on: flt === 'todo' }" @click="flt = 'todo'">Unmapped</button></div></div>
					<div style="max-height:520px;overflow:auto">
						<table class="tbl dense">
							<thead><tr><th>Ledger</th><th>Type</th><th style="width:280px">Reporting head</th><th>Source</th><th title="Only a Project Owner can post; a maker's entry needs an override with a reason">Restricted</th></tr></thead>
							<tbody><tr v-for="l in S.ledgers.filter((x) => flt !== 'todo' || !x.reporting_head)" :key="l.name">
								<td class="cellmain">{{ l.ledger_name }}<div class="cellsub" v-if="l.ledger_group">{{ l.ledger_group }}</div></td>
								<td class="t2">{{ l.ledger_type }}</td>
								<td><select class="select" :value="l.reporting_head" :disabled="!S.can_edit" @change="(e) => setHead(l, e.target.value)" :class="{ err: !l.reporting_head }"><option :value="''">Pick a head</option><option v-for="h in S.heads" :key="h">{{ h }}</option></select></td>
								<td><span class="pill plain" :class="l.mapping_source === 'AI' ? 'amber' : l.mapping_source === 'Manual' ? 'navy' : 'green'">{{ l.mapping_source || "Rule" }}</span></td>
								<td :title="l.restricted_reason || ''"><label class="check"><input type="checkbox" :checked="!!l.restricted" :disabled="!S.can_edit" @change="(e) => setRestricted(l, e.target.checked)" />
									<span class="t2" style="font-size:12px">{{ l.restricted ? (l.restricted_reason || "").replace("Auto: ", "") : "" }}</span></label></td>
							</tr></tbody>
						</table>
					</div>
				</div>
			</template>

			<!-- CONTROL LEDGERS -->
			<template v-if="step === 'controls'">
				<h2>Control ledgers</h2>
				<p class="t2">Picked automatically from ledger names when the chart was saved. Check each one.</p>
				<div class="card"><div class="card-b grid g3">
					<div class="field" v-for="(lbl, key) in CONTROLS" :key="key"><label>{{ lbl }}</label>
						<select class="select" v-model="ctl[key]" :disabled="!S.can_edit" :class="{ err: !ctl[key] && key.includes('gst') && c.gstin }">
							<option :value="null">Not set</option><option v-for="l in S.ledgers" :key="l.name" :value="l.name">{{ l.ledger_name }}</option></select></div>
				</div></div>
				<div class="row mt"><div class="grow"></div><button class="btn primary" @click="saveControls" :disabled="!S.can_edit">Save and continue</button></div>
			</template>

			<!-- DIMENSIONS -->
			<template v-if="step === 'dims'">
				<h2>Dimensions</h2>
				<p class="t2">How this client watches its business: cost centres, profit centres, branches, projects. Each line of an entry carries them, the checks enforce them, and the month close shows Gross profit by them.</p>
				<div v-for="(d, i) in dims" :key="i" class="card mt">
					<div class="card-b grid" style="grid-template-columns: 1fr 1fr auto; align-items:end">
						<div class="field"><label>Dimension</label><input class="input" v-model="d.dimension_name" placeholder="e.g. Cost Centre" :readonly="!S.can_edit" /></div>
						<div class="field"><label>Mandatory on</label><select class="select" v-model="d.required_for" :disabled="!S.can_edit"><option>Not mandatory</option><option>Expense ledgers</option><option>Income ledgers</option><option>All profit and loss ledgers</option></select></div>
						<button v-if="S.can_edit" class="btn ghost danger" @click="dims.splice(i, 1)"><Icon name="trash" /></button>
						<div class="field" style="grid-column: span 3"><label>Values (one per line)</label>
							<textarea class="input" rows="3" :value="d.values.join('\n')" @input="(e) => (d.values = e.target.value.split('\n'))" :readonly="!S.can_edit"></textarea></div>
					</div>
				</div>
				<div class="row mt" v-if="S.can_edit">
					<button class="btn" @click="dims.push({ dimension_name: '', required_for: 'Not mandatory', values: [] })"><Icon name="plus" />Add dimension</button>
					<div class="grow"></div><button class="btn primary" @click="saveDims">Save dimensions</button></div>
			</template>

			<!-- PARTIES -->
			<template v-if="step === 'parties'">
				<h2>Suppliers and customers</h2>
				<p class="t2">{{ S.parties }} parties<span v-if="S.client.parties_as_of">, as of {{ date(S.client.parties_as_of) }}</span>. {{ c.erp_system }} is the master. Upload its supplier and customer list (name, type or group, GSTIN, PAN, code, bank account, IFSC, MSME, credit days) and upload it again whenever it changes: existing parties are refreshed, and a bank detail change clears its verification. GSTIN is the key that links invoices to parties. A party missing from the list blocks its entries until the maker creates it in {{ c.erp_system }} and confirms; the next upload checks that it is there.</p>
				<div class="grid g2" v-if="S.can_edit">
					<FileDrop title="Drop the party list" accept=".xlsx,.csv" @uploaded="importParties" />
					<div v-if="partyLog" class="card"><div class="card-b"><b>{{ partyLog.created }} added, {{ partyLog.updated }} refreshed, {{ partyLog.skipped }} skipped</b>
						<div v-if="partyLog.no_gstin.length" class="t2" style="margin-top:8px;font-size:13px"><b style="color:var(--amber)">{{ partyLog.no_gstin.length }} without a GSTIN in {{ c.erp_system }}.</b>
							GSTIN is how invoices find their party. Add it in {{ c.erp_system }} where the party is registered, then upload again: {{ partyLog.no_gstin.slice(0, 15).join(", ") }}{{ partyLog.no_gstin.length > 15 ? " …" : "" }}</div>
						<ul class="t2" style="font-size:12.5px"><li v-for="l in partyLog.log" :key="l">{{ l }}</li></ul></div></div>
				</div>
				<a class="btn mt" :href="`/desk/kpo-party?client=${c.name}`" target="_blank"><Icon name="external" />Open party list</a>
			</template>

			<!-- PO GRN -->
			<template v-if="step === 'po'">
				<h2>Purchase order and GRN matching</h2>
				<p class="t2">Load the open PO register and the GRN register from {{ c.erp_system }}. Purchase invoices are then matched on supplier, received quantity and PO rate. Reload weekly or before month end. {{ S.po_lines }} PO lines loaded<span v-if="S.client.po_as_of">, as of {{ date(S.client.po_as_of) }}</span>. Entries warn when the register is more than 7 days old.</p>
				<div class="grid g2">
					<div class="field"><label>PO register</label><FileDrop title="Drop the PO register" accept=".xlsx,.csv" :current="po.name" @uploaded="(f) => { po.url = f.file_url; po.name = f.file_name; }" /></div>
					<div class="field"><label>GRN register</label><FileDrop title="Drop the GRN register" accept=".xlsx,.csv" :current="grn.name" @uploaded="(f) => { grn.url = f.file_url; grn.name = f.file_name; }" /></div>
				</div>
				<div class="card mt"><div class="card-b grid g3">
					<label class="check"><input type="checkbox" v-model="c.po_required" :true-value="1" :false-value="0" />Every purchase needs a PO</label>
					<div class="field"><label>Rate tolerance %</label><input class="input num" type="number" v-model.number="c.po_rate_tolerance" /></div>
					<div class="field"><label>Quantity tolerance %</label><input class="input num" type="number" v-model.number="c.po_qty_tolerance" /></div>
				</div></div>
				<div class="row mt"><div class="grow"></div><button class="btn" @click="saveDetails">Save rules</button><button class="btn primary" :disabled="!po.url && !grn.url" @click="loadPo">Load registers</button></div>
			</template>

			<!-- MODULES -->
			<template v-if="step === 'modules'">
				<h2>Modules</h2>
				<p class="t2">Detected from the chart of accounts, GSTIN and data. Nothing to switch on or off: they update as the setup changes.</p>
				<div class="grid g3">
					<div v-for="m in S.modules" :key="m.module" class="card"><div class="card-b">
						<div class="row"><Icon name="checkcircle" style="width:18px;color:var(--accent-foreground)" /><b class="display" style="font-size:15px">{{ m.module }}</b></div>
						<div class="cellsub mt">{{ m.detected_from }}</div></div></div>
				</div>
			</template>
		</section>
	</div>
</template>
<script setup>
import { ref, reactive, computed, onMounted } from "vue";
import { useRoute } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money, date } from "../format";
import Icon from "../components/Icon.vue";
import FileDrop from "../components/FileDrop.vue";
const ERPS = ["ERPNext", "Tally Prime", "Zoho Books", "Business Central", "SAP", "NetSuite", "Other"];
const STEPS = [
	{ key: "details", label: "Client details" }, { key: "coa", label: "Chart of accounts" }, { key: "controls", label: "Control ledgers" },
	{ key: "dims", label: "Dimensions" }, { key: "parties", label: "Suppliers and customers" }, { key: "po", label: "PO and GRN" }, { key: "modules", label: "Modules" },
];
const SLA = [["sla_purchase_days", "Purchase and debit notes"], ["sla_sales_days", "Sales and credit notes"], ["sla_expense_days", "Expense claims"], ["sla_payroll_days", "Payroll and journals"], ["sla_bank_days", "Bank reconciliation"], ["sla_gst_days", "GST reconciliation"]];
const CONTROLS = { input_cgst_ledger: "Input CGST", input_sgst_ledger: "Input SGST", input_igst_ledger: "Input IGST", output_cgst_ledger: "Output CGST", output_sgst_ledger: "Output SGST", output_igst_ledger: "Output IGST", tds_payable_ledger: "TDS payable", round_off_ledger: "Round off", employee_payable_ledger: "Employee reimbursement payable" };
const route = useRoute();
const S = ref(null), step = ref("details"), busy = ref(false), proposal = ref(null), coaFile = ref(null), useAi = ref(true), flt = ref("all");
const c = reactive({}), ctl = reactive({}), dims = ref([]), partyLog = ref(null), po = reactive({}), grn = reactive({});
const aiOn = computed(() => !!store.boot.ai_enabled);
const shownRows = computed(() => (proposal.value?.rows || []).filter((r) => flt.value === "all" || (flt.value === "todo" ? !r.reporting_head : r.source === "AI")));
function done(k) {
	const s = S.value; if (!s) return false;
	return { details: !!s.client.client_name, coa: s.ledgers.length && !s.unmapped, controls: s.ledgers.length > 0 && (!s.client.gstin || !!(s.controls.input_cgst_ledger.value || s.controls.input_igst_ledger.value)),
		dims: s.dimensions.length > 0, parties: s.parties > 0, po: s.po_lines > 0, modules: s.modules.length > 2 }[k];
}
function hydrate(s) {
	S.value = s;
	Object.assign(c, s.client);
	for (const k of Object.keys(CONTROLS)) ctl[k] = s.controls[k].value;
	dims.value = s.dimensions.map((d) => ({ ...d, values: [...d.values] }));
}
async function load() { try { hydrate(await call("setup_get", { client: route.params.name })); } catch (e) { toast(e.message, "err"); } }
async function saveDetails() {
	try { hydrate(await call("setup_update", { client: c.name, data: { ...c } })); toast("Saved"); if (step.value === "details") step.value = "coa"; }
	catch (e) { toast(e.message, "err", 7000); }
}
async function propose(f) {
	coaFile.value = { url: f.file_url, name: f.file_name }; busy.value = true; proposal.value = null;
	try { proposal.value = await call("coa_propose", { client: c.name, file_url: f.file_url, use_ai: useAi.value && aiOn.value ? 1 : 0 }); flt.value = proposal.value.unmapped ? "todo" : "all"; }
	catch (e) { toast(e.message, "err", 8000); } finally { busy.value = false; }
}
async function saveCoa() {
	busy.value = true;
	try {
		const r = await call("coa_save", { client: c.name, rows: proposal.value.rows });
		hydrate(r.setup); proposal.value = null;
		toast(`${r.created} ledgers created, ${r.updated} updated.` + (Object.keys(r.controls).length ? ` Picked ${Object.keys(r.controls).length} control ledgers.` : ""));
		store.boot = await call("boot"); step.value = "controls";
	} catch (e) { toast(e.message, "err", 8000); } finally { busy.value = false; }
}
async function setHead(l, head) { try { await call("ledger_update", { client: c.name, name: l.name, reporting_head: head }); l.reporting_head = head; l.mapping_source = "Manual"; S.value.unmapped = S.value.ledgers.filter((x) => !x.reporting_head).length; } catch (e) { toast(e.message, "err"); } }
async function setRestricted(l, on) {
	try { await call("ledger_update", { client: c.name, name: l.name, restricted: on ? 1 : 0 }); l.restricted = on ? 1 : 0; l.restricted_reason = on ? "set by hand" : null; toast(on ? `${l.ledger_name} restricted` : `${l.ledger_name} no longer restricted`); }
	catch (e) { toast(e.message, "err"); }
}
async function saveControls() { try { hydrate(await call("setup_update", { client: c.name, data: { ...ctl } })); toast("Control ledgers saved"); step.value = "dims"; } catch (e) { toast(e.message, "err", 7000); } }
async function saveDims() {
	try { hydrate(await call("dims_save", { client: c.name, dims: dims.value.filter((d) => d.dimension_name).map((d) => ({ ...d, values: d.values.map((v) => v.trim()).filter(Boolean) })) })); toast("Dimensions saved"); }
	catch (e) { toast(e.message, "err", 7000); }
}
async function importParties(f) { try { const r = await call("parties_import", { client: c.name, file_url: f.file_url }); partyLog.value = r; hydrate(r.setup); } catch (e) { toast(e.message, "err", 7000); } }
async function loadPo() {
	try { const r = await call("po_upload", { client: c.name, po_file: po.url || null, grn_file: grn.url || null }); toast(`${r.po_lines} PO lines and ${r.grn_lines} GRN lines loaded`); load(); store.boot = await call("boot"); }
	catch (e) { toast(e.message, "err", 7000); }
}
async function goLive() {
	try { hydrate(await call("complete_setup", { client: c.name })); toast("Client is live"); store.boot = await call("boot"); }
	catch (e) { toast(e.message, "err", 9000); }
}
onMounted(load);
</script>
<style scoped>
.cs { display: grid; grid-template-columns: 250px 1fr; flex: 1; min-height: 0; }
.steps { background: var(--card); border-right: 1px solid var(--border); padding: 16px 12px; overflow: auto; }
.step { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: var(--radius-lg); cursor: pointer; color: var(--muted-foreground); font-weight: 500; }
.step:hover { background: var(--muted); }
.step.on { background: var(--blue-tint); color: var(--heading); font-weight: 600; }
.step .num { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; font-size: 12px; font-weight: 700; box-shadow: inset 0 0 0 1.5px var(--input); }
.step.done .num { background: var(--secondary); color: var(--secondary-foreground); box-shadow: none; }
.pane { overflow: auto; padding: 24px 32px 48px; min-width: 0; }
.pane h2 { font-size: 24px; line-height: 30px; margin: 0 0 8px; }
.pane h3 { font-size: 15px; margin: 0 0 10px; }
.pane > p { max-width: 820px; margin: 0 0 18px; }
.stat-mini { display: flex; flex-direction: column; margin-right: 28px; }
.stat-mini b { font-family: var(--font-display); font-size: 26px; color: var(--heading); }
.stat-mini b.bad { color: var(--destructive); }
.stat-mini span { font-size: 12px; color: var(--muted-foreground); text-transform: uppercase; letter-spacing: .5px; font-weight: 600; }
.note { background: var(--amber-tint); color: var(--amber); padding: 12px 24px; }
@media (max-width: 1000px) { .cs { grid-template-columns: 1fr; } .steps { display: flex; overflow-x: auto; border-right: 0; border-bottom: 1px solid var(--border); } .steps .hint { display: none; } .step { white-space: nowrap; } }
</style>
