<template>
	<div class="top"><h1>Welcome to the KPO Workbench</h1></div>
	<div class="content">
		<div class="setup">
			<template v-if="store.boot.is_lead">
				<p class="t2" style="font-size:14.5px;margin:0 0 18px">There are no clients on this site yet. Start with demo data to try every screen, or set up your first real client.</p>
				<div class="grid g2">
					<div class="card">
						<div class="card-b">
							<div class="ic"><Icon name="zap" /></div>
							<h3>Load demo data</h3>
							<p class="t2">Two fictional clients (ACME on Tally Prime, BLUE on Zoho Books) with invoices that pass and fail checks, a bank reconciliation, a GST 2B reconciliation and four demo users.</p>
							<ul class="t2">
								<li><span class="mono">ja1@contetra.test</span> Junior Accountant</li>
								<li><span class="mono">po1@contetra.test</span> Project Owner</li>
								<li><span class="mono">vh@contetra.test</span> Vertical Head</li>
								<li>Password for all: <span class="mono">Demo@12345</span></li>
							</ul>
							<button class="btn primary mt" @click="loadDemo" :disabled="!!state">
								<span v-if="state" class="spin"></span>{{ state || "Load demo data" }}
							</button>
							<div v-if="state" class="muted mt" style="font-size:12px">Takes about a minute. This page refreshes on its own.</div>
						</div>
					</div>
					<div class="card">
						<div class="card-b">
							<div class="ic"><Icon name="users" /></div>
							<h3>Set up a real client</h3>
							<ol class="t2">
								<li>Create the client: ERP, GSTIN, Project Owner, team, SLA days.</li>
								<li>Import the chart of accounts as Ledgers (Data Import from the ERP export).</li>
								<li>Set the GST, TDS and round off ledgers on the client.</li>
								<li>Import suppliers and customers as Parties.</li>
								<li>Copy the closest export template and match it to the client's import file.</li>
							</ol>
							<a class="btn mt" href="/desk/kpo-client/new" target="_blank"><Icon name="plus" />Create client</a>
						</div>
					</div>
				</div>
			</template>
			<div v-else class="card"><div class="empty">
				<div class="big">You are not on any client yet</div>
				<div>Ask your Project Owner or Vertical Head to add you to a client's team. Your work appears here once you are.</div>
			</div></div>
		</div>
	</div>
</template>
<script setup>
import { ref, onUnmounted } from "vue";
import { call } from "../api";
import { store, toast } from "../store";
import Icon from "../components/Icon.vue";
const state = ref("");
let timer = null;
async function loadDemo() {
	state.value = "Loading demo data";
	try {
		await call("load_demo");
		timer = setInterval(async () => {
			const b = await call("boot").catch(() => null);
			if (b && b.clients.length) {
				clearInterval(timer);
				store.boot = b;
				toast("Demo data loaded");
				location.hash = "#/overview";
			}
		}, 4000);
	} catch (e) { state.value = ""; toast(e.message, "err", 8000); }
}
onUnmounted(() => clearInterval(timer));
</script>
<style scoped>
.setup { max-width: 980px; }
.ic { width: 38px; height: 38px; border-radius: var(--radius-lg); background: var(--green-l); color: var(--green-d); display: grid; place-items: center; margin-bottom: 10px; }
.ic svg { width: 20px; height: 20px; }
h3 { margin: 0 0 6px; font-size: 15px; }
ul, ol { padding-left: 18px; line-height: 1.8; margin: 10px 0 0; }
</style>
