<template>
	<TopBar title="Clients" :show-client="false">
		<button v-if="store.boot.is_vh" class="btn" @click="confirm = true"><Icon name="refresh" />{{ store.boot.demo_loaded ? "Reload demo data" : "Load demo data" }}</button>
		<router-link v-if="store.boot.is_kpo_admin" to="/resources" class="btn"><Icon name="users" />Resources</router-link>
	</TopBar>
	<Modal v-if="confirm" :title="store.boot.demo_loaded ? 'Reload demo data' : 'Load demo data'" @close="confirm = false">
		<p style="margin-top:0">This {{ store.boot.demo_loaded ? "deletes and recreates" : "creates" }} the two fictional demo clients, ACME and BLUE, with their entries, reconciliations, payables and month close. Real clients are not touched.</p>
		<p class="t2">It also makes sure these tester logins exist (password <span class="mono">Demo@12345</span>):</p>
		<table class="tbl dense"><tbody><tr v-for="t in TESTERS" :key="t.email"><td class="mono">{{ t.email }}</td><td><b>{{ t.name }}</b></td><td>{{ t.role }}</td><td class="t2">{{ t.note }}</td></tr></tbody></table>
		<template #footer><button class="btn" @click="confirm = false">Cancel</button><button class="btn primary" :disabled="busy" @click="run">{{ store.boot.demo_loaded ? "Reload" : "Load" }}</button></template>
	</Modal>
	<div class="content">
		<div class="grid g3">
			<router-link v-for="c in store.boot.clients" :key="c.name" :to="'/setup/' + c.name" class="card cl">
				<div class="card-b">
					<div class="row"><b class="display" style="font-size:16px">{{ c.client_name }}</b><div class="grow"></div>
						<span class="pill" :class="c.setup_status === 'Live' ? 'green' : 'amber'">{{ c.setup_status || "Setup in progress" }}</span></div>
					<div class="cellsub">{{ c.erp_system }} · <span class="mono">{{ c.name }}</span><span v-if="c.is_lead"> · you are the lead</span></div>
					<div class="row wrap mt" style="gap:6px">
						<span v-for="m in (c.modules || []).filter((x) => !['Journal', 'Month Close'].includes(x))" :key="m" class="chip ok">{{ m }}</span>
						<span v-if="!(c.modules || []).length" class="t2">Modules appear once the chart of accounts is loaded.</span>
					</div>
				</div>
			</router-link>
		</div>
	</div>
</template>
<script setup>
import { ref } from "vue";
import { store, toast } from "../store";
import { call } from "../api";
import Modal from "../components/Modal.vue";
import { TESTERS } from "../roles";
const confirm = ref(false), busy = ref(false);
async function run() {
	busy.value = true;
	try { await call("load_demo", { reset: store.boot.demo_loaded ? 1 : 0 }); confirm.value = false; toast("Demo data is loading in the background. Refresh in a minute.", "ok", 8000); }
	catch (e) { toast(e.message, "err", 8000); } finally { busy.value = false; }
}
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
</script>
<style scoped>
.cl { display: block; transition: border-color .12s; }
.cl:hover { border-color: var(--secondary); }
</style>
