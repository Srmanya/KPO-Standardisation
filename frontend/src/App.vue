<template>
	<div v-if="!store.boot" class="loading" style="height:100vh"><span class="spin"></span></div>
	<div v-else class="shell">
		<aside class="side">
			<div class="brand"><img :src="LOGO" alt="Contetra" /><small>KPO Workbench</small><div class="mark">C</div></div>
			<div v-if="can.work || can.review || can.pay" class="nav-h">Work</div>
			<router-link v-if="can.work" to="/queue" class="nav" active-class="active"><Icon name="inbox" /><span class="lbl">My work</span>
				<span class="badge" :class="{ hot: (store.counts.fix || 0) > 0 }" v-if="workCount">{{ workCount }}</span></router-link>
			<router-link v-if="can.review" to="/review" class="nav" active-class="active"><Icon name="checkcircle" /><span class="lbl">Review</span>
				<span class="badge hot" v-if="store.counts.review">{{ store.counts.review }}</span></router-link>
			<router-link v-if="can.work" to="/recon" class="nav" active-class="active"><Icon name="bank" /><span class="lbl">Reconciliations</span></router-link>
			<router-link v-if="can.pay" to="/payments" class="nav" active-class="active"><Icon name="send" /><span class="lbl">Payments</span></router-link>
			<router-link v-if="can.review" to="/exports" class="nav" active-class="active"><Icon name="download" /><span class="lbl">Exports</span>
				<span class="badge" v-if="store.counts.approved">{{ store.counts.approved }}</span></router-link>
			<router-link v-if="can.review" to="/close" class="nav" active-class="active"><Icon name="calendar" /><span class="lbl">Month close</span></router-link>
			<template v-if="can.manage">
				<div class="nav-h">Manage</div>
				<router-link v-if="can.overview" to="/overview" class="nav" active-class="active"><Icon name="chart" /><span class="lbl">Overview</span></router-link>
				<router-link to="/clients" class="nav" active-class="active"><Icon name="briefcase" /><span class="lbl">Clients</span></router-link>
				<router-link v-if="can.review" to="/templates" class="nav" active-class="active"><Icon name="layout" /><span class="lbl">Export Templates</span></router-link>
				<router-link v-if="can.resources" to="/resources" class="nav" active-class="active"><Icon name="users" /><span class="lbl">Resources</span></router-link>
				<a v-if="store.boot.is_admin" href="/desk" target="_blank" class="nav"><Icon name="settings" /><span class="lbl">Admin Desk</span><Icon name="external" style="margin-left:auto;width:13px" /></a>
			</template>
			<div class="spacer"></div>
			<div class="me">
				<div class="avatar">{{ store.boot.initials }}</div>
				<div class="who" style="cursor:pointer" title="What my role does" @click="showRole = true"><b>{{ store.boot.full_name }}</b><small>{{ store.boot.role }} <Icon name="info" style="width:12px;height:12px;vertical-align:-2px" /></small></div>
				<button class="btn ghost sm" style="margin-left:auto" @click="toggleTheme" :title="dark ? 'Light theme' : 'Dark theme'"><Icon :name="dark ? 'sun' : 'moon'" /></button>
				<button class="btn ghost sm" title="Log out" @click="logOut"><Icon name="logout" /></button>
			</div>
		</aside>
		<div class="main">
			<Setup v-if="!store.boot.clients.length && !['/resources', '/clients'].includes($route.path)" />
			<router-view v-else :key="$route.path.split('/').slice(0, 2).join('/') + ($route.params.name || '')" />
		</div>
	</div>
	<Modal v-if="showRole && store.boot" :title="'Your role: ' + store.boot.role" @close="showRole = false">
		<template v-if="R">
			<p class="t2" style="margin-top:0">{{ R.who }}</p>
			<div class="overline">Your menu</div>
			<div class="row wrap" style="gap:6px;margin:6px 0 14px"><span v-for="m in R.menu" :key="m" class="pill blue plain">{{ m }}</span></div>
			<div class="overline">What you do</div>
			<ol style="padding-left:18px;margin:6px 0 14px;line-height:1.8">
				<li v-for="d in R.daily" :key="d">{{ d }}</li>
			</ol>
			<template v-if="R.cannot.length"><div class="overline">Not part of your role</div>
				<ul class="t2" style="padding-left:18px;margin:6px 0 0;line-height:1.8"><li v-for="d in R.cannot" :key="d">{{ d }}</li></ul></template>
		</template>
		<p v-else class="t2">Full access.</p>
		<template #footer><button class="btn primary" @click="showRole = false">Got it</button></template>
	</Modal>
	<div class="toasts"><div v-for="t in store.toasts" :key="t.id" class="toast" :class="t.tone">{{ t.text }}</div></div>
</template>
<script setup>
import { onMounted, watch, ref, computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { store, toast } from "./store";
import { call } from "./api";

// Frappe accepts logout only as a POST, never as a plain link
async function logOut() {
	try {
		await call("frappe.handler.logout");
	} catch (e) {}
	window.location.href = "/login";
}
import Icon from "./components/Icon.vue";
import Setup from "./views/Setup.vue";
import Modal from "./components/Modal.vue";
import { ROLES } from "./roles";
const LOGO = "/assets/contetra_kpo/contetra-logo-white.png";
const route = useRoute(), router = useRouter();
const showRole = ref(false);
const R = computed(() => store.boot && ROLES[store.boot.role]);
const can = computed(() => {
	const b = store.boot || {};
	return {
		work: b.is_maker, review: b.is_checker, pay: (b.is_maker || b.is_vh) && (b.clients || []).some((c) => (c.modules || []).includes("Payments")),
		overview: b.is_vh || b.is_kpo_admin, resources: b.is_kpo_admin || b.is_vh,
		manage: b.is_checker || b.is_kpo_admin || b.is_vh,
	};
});
const workCount = computed(() => (store.counts.inbox || 0) + (store.counts.ready || 0) + (store.counts.fix || 0));
const home = () => { const b = store.boot; return b.role === "Vertical Head" ? "/overview" : b.role === "KPO Admin" ? "/resources" : b.role === "Project Owner" ? "/review" : "/queue"; };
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
		if (route.path === "/" || (route.path === "/queue" && !store.boot.is_maker)) router.replace(home());
		if (!localStorage.getItem("kpo_role_seen_" + store.boot.user)) { showRole.value = true; try { localStorage.setItem("kpo_role_seen_" + store.boot.user, "1"); } catch (e) {} }
		refreshCounts();
		setInterval(refreshCounts, 60000);
	} catch (e) { toast(e.message, "err", 8000); }
});
watch(() => store.client, refreshCounts);
watch(() => route.path, refreshCounts);
</script>
