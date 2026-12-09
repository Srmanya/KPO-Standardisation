<template>
	<TopBar title="Resources" :show-client="false">
		<button class="btn" @click="showPerson = true"><Icon name="plus" />Add person</button>
		<button class="btn primary" @click="showClient = true"><Icon name="plus" />New client</button>
	</TopBar>
	<div class="content">
		<div v-if="!R" class="loading"><span class="spin"></span></div>
		<template v-else>
			<div class="stats">
				<div class="stat"><div class="v">{{ R.people.length }}</div><div class="l">People</div></div>
				<div class="stat"><div class="v">{{ R.clients.length }}</div><div class="l">Clients</div></div>
				<div class="stat" :class="over.length ? 'danger' : 'good'"><div class="v">{{ over.length }}</div><div class="l">Over allocated</div></div>
				<div class="stat" :class="bench.length ? 'warn' : ''"><div class="v">{{ bench.length }}</div><div class="l">Below 50% allocated</div></div>
				<div class="stat" :class="noLead.length ? 'danger' : 'good'"><div class="v">{{ noLead.length }}</div><div class="l">Clients without a lead</div></div>
			</div>

			<div class="card" style="overflow:auto">
				<div class="card-h"><h3>Allocation</h3><span class="muted">Click a cell to assign, change role or allocation</span></div>
				<table class="tbl matrix">
					<thead><tr><th style="min-width:200px">Person</th><th class="num">Load</th>
						<th v-for="c in R.clients" :key="c.name" class="cc"><div class="ell">{{ c.client_name }}</div><div class="cellsub">{{ c.erp_system }}</div></th></tr></thead>
					<tbody>
						<tr v-for="p in R.people" :key="p.user">
							<td><div class="row"><div class="avatar" style="width:28px;height:28px;font-size:11px">{{ ini(p) }}</div>
								<div><div class="cellmain">{{ p.full_name || p.user }}</div><div class="cellsub">{{ p.roles.join(", ") }}</div></div></div></td>
							<td class="num"><span class="pill plain" :class="p.load > 100 ? 'red' : p.load < 50 ? 'amber' : 'green'">{{ Math.round(p.load) }}%</span>
								<div class="cellsub">{{ p.open_work }} open</div></td>
							<td v-for="c in R.clients" :key="c.name" class="cell" @click="edit(p, c)">
								<template v-if="cell(p.user, c.name)">
									<div class="chipcell" :class="{ lead: cell(p.user, c.name).lead }">
										<b>{{ cell(p.user, c.name).lead ? "Lead" : short(cell(p.user, c.name).role) }}</b>
										<span v-if="cell(p.user, c.name).pct != null">{{ cell(p.user, c.name).pct }}%</span>
									</div>
								</template>
								<span v-else class="add">+</span>
							</td>
						</tr>
					</tbody>
				</table>
			</div>

			<div class="card mt">
				<div class="card-h"><h3>Clients</h3></div>
				<table class="tbl">
					<thead><tr><th>Client</th><th>ERP</th><th>Project lead</th><th>Team</th><th>Setup</th><th class="w1"></th></tr></thead>
					<tbody>
						<tr v-for="c in R.clients" :key="c.name">
							<td class="cellmain">{{ c.client_name }}<div class="cellsub mono">{{ c.name }}</div></td>
							<td class="t2">{{ c.erp_system }}</td>
							<td>{{ c.project_owner ? name(c.project_owner) : "" }}<span v-if="!c.project_owner" class="pill red">No lead</span></td>
							<td class="t2">{{ R.alloc.filter((a) => a.client === c.name).length }} people</td>
							<td><span class="pill" :class="c.setup_status === 'Live' ? 'green' : 'amber'">{{ c.setup_status || "Setup in progress" }}</span></td>
							<td class="w1"><router-link :to="'/setup/' + c.name" class="btn sm">Open setup</router-link></td>
						</tr>
					</tbody>
				</table>
			</div>
		</template>
	</div>

	<Modal v-if="ed" :title="`${ed.p.full_name || ed.p.user} on ${ed.c.client_name}`" @close="ed = null">
		<div class="grid g2">
			<div class="field"><label>Role on this client</label>
				<select class="select" v-model="ed.role"><option>Junior Accountant</option><option>Project Owner</option></select>
				<span class="hint" v-if="ed.role === 'Project Owner'">The Project Owner is the client's lead and checker. One per client.</span></div>
			<div class="field"><label>Allocation %</label><input class="input num" type="number" min="0" max="100" step="5" v-model.number="ed.pct" /></div>
		</div>
		<div class="hint mt">After this change {{ ed.p.full_name || ed.p.user }} is at {{ Math.round(ed.p.load - (ed.cur?.pct || 0) + (ed.pct || 0)) }}%.</div>
		<template #footer>
			<button v-if="ed.cur && !ed.cur.lead" class="btn danger" @click="remove">Remove from client</button>
			<div class="grow"></div>
			<button class="btn" @click="ed = null">Cancel</button><button class="btn primary" @click="save">Save</button>
		</template>
	</Modal>

	<Modal v-if="showPerson" title="Add person" @close="showPerson = false">
		<div class="grid">
			<div class="field"><label>Full name</label><input class="input" v-model="np.full_name" /></div>
			<div class="field"><label>Work email</label><input class="input" v-model="np.email" type="email" /></div>
			<div class="field"><label>Role</label><select class="select" v-model="np.role"><option>Junior Accountant</option><option>Project Owner</option><option>Vertical Head</option><option>KPO Admin</option></select></div>
			<div class="hint">They get a welcome email to set their password.</div>
		</div>
		<template #footer><button class="btn" @click="showPerson = false">Cancel</button><button class="btn primary" :disabled="!np.email || !np.full_name" @click="addPerson">Add</button></template>
	</Modal>

	<Modal v-if="showClient" title="New client" @close="showClient = false">
		<div class="grid g2">
			<div class="field" style="grid-column:span 2"><label>Client name</label><input class="input" v-model="nc.client_name" /></div>
			<div class="field"><label>Client code</label><input class="input" v-model="nc.client_code" placeholder="e.g. ACME" /></div>
			<div class="field"><label>Client ERP</label><select class="select" v-model="nc.erp_system"><option v-for="e in ERPS" :key="e">{{ e }}</option></select></div>
			<div class="field"><label>GSTIN</label><input class="input mono" v-model="nc.gstin" /></div>
			<div class="field"><label>Project lead</label><select class="select" v-model="nc.project_owner"><option v-for="p in leads" :key="p.user" :value="p.user">{{ p.full_name || p.user }}</option></select></div>
			<div class="field" style="grid-column:span 2"><label>Inbox alias (for later email intake)</label><input class="input" v-model="nc.email_alias" placeholder="acme.kpo@contetra.com" /></div>
		</div>
		<template #footer><button class="btn" @click="showClient = false">Cancel</button><button class="btn primary" :disabled="!nc.client_name || !nc.client_code || !nc.project_owner" @click="addClient">Create and open setup</button></template>
	</Modal>
</template>
<script setup>
import { ref, reactive, computed, onMounted, watch } from "vue";
import { useRouter } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
import Modal from "../components/Modal.vue";
import StatusPill from "../components/StatusPill.vue";
const ERPS = ["ERPNext", "Tally Prime", "Zoho Books", "Business Central", "SAP", "NetSuite", "Other"];
const router = useRouter();
const R = ref(null), ed = ref(null), showPerson = ref(false), showClient = ref(false);
const np = reactive({ full_name: "", email: "", role: "Junior Accountant" });
const nc = reactive({ client_name: "", client_code: "", erp_system: "ERPNext", gstin: "", project_owner: "", email_alias: "" });
const over = computed(() => (R.value?.people || []).filter((p) => p.load > 100));
const bench = computed(() => (R.value?.people || []).filter((p) => p.load < 50 && p.roles.includes("Junior Accountant")));
const noLead = computed(() => (R.value?.clients || []).filter((c) => !c.project_owner));
const leads = computed(() => (R.value?.people || []).filter((p) => p.roles.some((r) => ["Project Owner", "Vertical Head"].includes(r))));
watch(showClient, (v) => { if (v && !nc.project_owner) { const po = leads.value.find((p) => p.roles.includes("Project Owner")) || leads.value[0]; if (po) nc.project_owner = po.user; } });
const cell = (u, c) => R.value.alloc.find((a) => a.user === u && a.client === c);
const short = (r) => (r === "Junior Accountant" ? "Maker" : r === "Project Owner" ? "Checker" : r);
const ini = (p) => (p.full_name || p.user).split(" ").map((x) => x[0]).join("").slice(0, 2).toUpperCase();
const name = (u) => R.value.people.find((p) => p.user === u)?.full_name || u;
async function load() { try { R.value = await call("resources"); } catch (e) { toast(e.message, "err"); } }
function edit(p, c) { const cur = cell(p.user, c.name); ed.value = { p, c, cur, role: cur ? (cur.lead ? "Project Owner" : cur.role) : "Junior Accountant", pct: cur?.pct ?? 50 }; }
async function save() { try { R.value = await call("allocate", { client: ed.value.c.name, user: ed.value.p.user, role: ed.value.role, pct: ed.value.pct }); ed.value = null; toast("Allocation saved"); } catch (e) { toast(e.message, "err"); } }
async function remove() { try { R.value = await call("deallocate", { client: ed.value.c.name, user: ed.value.p.user }); ed.value = null; toast("Removed"); } catch (e) { toast(e.message, "err"); } }
async function addPerson() { try { R.value = await call("add_person", { ...np }); showPerson.value = false; toast("Person added"); } catch (e) { toast(e.message, "err"); } }
async function addClient() {
	try { const n = await call("create_client", { data: { ...nc } }); showClient.value = false; store.boot = await call("boot"); router.push("/setup/" + n); }
	catch (e) { toast(e.message, "err", 7000); }
}
onMounted(load);
</script>
<style scoped>
.matrix th.cc { min-width: 130px; text-align: center; }
.matrix td.cell { text-align: center; cursor: pointer; }
.matrix td.cell:hover { background: var(--row-hover); }
.chipcell { display: inline-flex; flex-direction: column; align-items: center; padding: 4px 10px; border-radius: var(--radius-md); background: var(--teal-tint); color: var(--teal); min-width: 70px; }
.chipcell.lead { background: var(--blue-tint); color: var(--blue-tint-foreground); }
.chipcell b { font-size: 11px; text-transform: uppercase; letter-spacing: .5px; }
.chipcell span { font-family: var(--font-display); font-weight: 700; }
.add { color: var(--subtle); font-size: 18px; }
.ell { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 150px; margin: 0 auto; }
</style>
