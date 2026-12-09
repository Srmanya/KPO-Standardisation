<template>
	<TopBar title="Clients" :show-client="false">
		<router-link v-if="store.boot.is_kpo_admin" to="/resources" class="btn"><Icon name="users" />Resources</router-link>
	</TopBar>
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
import { store } from "../store";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
</script>
<style scoped>
.cl { display: block; transition: border-color .12s; }
.cl:hover { border-color: var(--secondary); }
</style>
