<template>
	<div v-if="!store.boot" class="loading" style="height:100vh"><span class="spin"></span></div>
	<div v-else class="shell">
		<aside class="side">
			<div class="brand"><img :src="LOGO" alt="Contetra" /><small>KPO Workbench</small><div class="mark">C</div></div>
			<div class="nav-h">Work</div>
			<router-link to="/inbox" class="nav" active-class="active"><Icon name="upload" /><span class="lbl">Inbox</span></router-link>
			<router-link to="/queue" class="nav" active-class="active"><Icon name="inbox" /><span class="lbl">My Queue</span>
				<span class="badge" :class="{ hot: (store.counts.returned || 0) > 0 }" v-if="store.counts.todo || store.counts.returned">{{ (store.counts.todo || 0) + (store.counts.returned || 0) }}</span></router-link>
			<router-link v-if="store.boot.is_checker" to="/review" class="nav" active-class="active"><Icon name="checkcircle" /><span class="lbl">Review</span>
				<span class="badge hot" v-if="store.counts.review">{{ store.counts.review }}</span></router-link>
			<router-link to="/recon" class="nav" active-class="active"><Icon name="bank" /><span class="lbl">Reconciliations</span></router-link>
			<router-link to="/exports" class="nav" active-class="active"><Icon name="download" /><span class="lbl">Exports</span>
				<span class="badge" v-if="store.counts.approved">{{ store.counts.approved }}</span></router-link>
			<router-link to="/close" class="nav" active-class="active"><Icon name="calendar" /><span class="lbl">Month close</span></router-link>
			<div class="nav-h">Manage</div>
			<router-link to="/overview" class="nav" active-class="active"><Icon name="chart" /><span class="lbl">Overview</span></router-link>
			<router-link to="/templates" class="nav" active-class="active"><Icon name="layout" /><span class="lbl">Export Templates</span></router-link>
			<router-link to="/clients" class="nav" active-class="active"><Icon name="briefcase" /><span class="lbl">Clients</span></router-link>
			<router-link v-if="store.boot.is_kpo_admin || store.boot.is_lead" to="/resources" class="nav" active-class="active"><Icon name="users" /><span class="lbl">Resources</span></router-link>
			<a v-if="store.boot.is_admin" href="/desk" target="_blank" class="nav"><Icon name="settings" /><span class="lbl">Admin Desk</span><Icon name="external" style="margin-left:auto;width:13px" /></a>
			<div class="spacer"></div>
			<div class="me">
				<div class="avatar">{{ store.boot.initials }}</div>
				<div class="who"><b>{{ store.boot.full_name }}</b><small>{{ store.boot.role }}</small></div>
				<button class="btn ghost sm" style="margin-left:auto" @click="toggleTheme" :title="dark ? 'Light theme' : 'Dark theme'"><Icon :name="dark ? 'sun' : 'moon'" /></button>
				<a href="/?cmd=web_logout" class="btn ghost sm" title="Log out"><Icon name="logout" /></a>
			</div>
		</aside>
		<div class="main">
			<Setup v-if="!store.boot.clients.length && !['/resources'].includes($route.path)" />
			<router-view v-else :key="$route.path.split('/').slice(0, 2).join('/') + ($route.params.name || '')" />
		</div>
	</div>
	<div class="toasts"><div v-for="t in store.toasts" :key="t.id" class="toast" :class="t.tone">{{ t.text }}</div></div>
</template>
<script setup>
import { onMounted, watch, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { store, toast } from "./store";
import { call } from "./api";
import Icon from "./components/Icon.vue";
import Setup from "./views/Setup.vue";
const LOGO = "/assets/contetra_kpo/contetra-logo-white.png";
const route = useRoute(), router = useRouter();
const dark = ref(localStorage.getItem("kpo_theme") === "dark");
const applyTheme = () => document.documentElement.setAttribute("data-theme", dark.value ? "dark" : "light");
applyTheme();
function toggleTheme() { dark.value = !dark.value; try { localStorage.setItem("kpo_theme", dark.value ? "dark" : "light"); } catch (e) {} applyTheme(); }
async function refreshCounts() {
	try { store.counts = await call("counts", { client: store.client || null }); } catch (e) {}
}
onMounted(async () => {
	try {
		store.boot = await call("boot");
		if (store.client && !store.boot.clients.find((c) => c.name === store.client)) store.client = "";
		if (route.path === "/") router.replace(store.boot.is_lead ? "/overview" : store.boot.is_checker ? "/review" : "/queue");
		refreshCounts();
		setInterval(refreshCounts, 60000);
	} catch (e) { toast(e.message, "err", 8000); }
});
watch(() => store.client, refreshCounts);
watch(() => route.path, refreshCounts);
</script>
