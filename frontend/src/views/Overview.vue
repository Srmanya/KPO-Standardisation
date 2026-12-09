<template>
	<TopBar title="Overview"><button class="btn ghost sm" @click="load"><Icon name="refresh" /></button></TopBar>
	<div class="content">
		<div v-if="!D" class="loading"><span class="spin"></span></div>
		<template v-else>
			<div class="stats">
				<div class="stat" @click="goQ('todo')"><div class="v">{{ c.open }}</div><div class="l">Open entries</div></div>
				<div class="stat" :class="c.overdue ? 'danger' : 'good'" @click="goQ('overdue')"><div class="v">{{ c.overdue }}</div><div class="l">Past SLA</div></div>
				<div class="stat" :class="c.exceptions ? 'warn' : ''" @click="goQ('exceptions')"><div class="v">{{ c.exceptions }}</div><div class="l">With errors</div></div>
				<div class="stat" @click="$router.push('/review')"><div class="v">{{ c.awaiting_review }}</div><div class="l">Awaiting review</div></div>
				<div class="stat" @click="$router.push('/exports')"><div class="v">{{ c.approved_not_exported }}</div><div class="l">Approved, not exported</div></div>
				<div class="stat" :class="tone(c.first_time_right_pct)"><div class="v">{{ pct(c.first_time_right_pct) }}</div><div class="l">First time right</div></div>
				<div class="stat" :class="tone(c.sla_met_pct)"><div class="v">{{ pct(c.sla_met_pct) }}</div><div class="l">Approved within SLA</div></div>
				<div class="stat"><div class="v">{{ c.avg_turnaround_hours ?? "–" }}<small style="font-size:13px;color:var(--subtle)"> h</small></div><div class="l">Avg turnaround</div></div>
			</div>

			<div class="grid g2">
				<div class="card">
					<div class="card-h"><h3>By client</h3></div>
					<table class="tbl">
						<thead><tr><th>Client</th><th class="num">Open</th><th class="num">Errors</th><th class="num">Review</th><th class="num">Past SLA</th><th class="num">To export</th></tr></thead>
						<tbody>
							<tr v-for="r in D.by_client" :key="r.client" class="click" @click="pickClient(r.client)">
								<td class="cellmain">{{ cname(r.client) }}</td><td class="num">{{ r.open }}</td>
								<td class="num"><span :class="r.exceptions ? 'pill red plain' : 'muted'">{{ r.exceptions }}</span></td>
								<td class="num">{{ r.review }}</td>
								<td class="num"><span :class="r.overdue ? 'pill red plain' : 'muted'">{{ r.overdue }}</span></td>
								<td class="num">{{ r.approved }}</td>
							</tr>
							<tr v-if="!D.by_client.length"><td colspan="6" class="muted">No work yet</td></tr>
						</tbody>
					</table>
				</div>
				<div class="card">
					<div class="card-h"><h3>By person</h3></div>
					<table class="tbl">
						<thead><tr><th>Maker</th><th class="num">Prepared</th><th class="num">Approved</th><th class="num">Returned</th><th style="width:30%">First time right</th></tr></thead>
						<tbody>
							<tr v-for="r in D.by_maker" :key="r.user">
								<td><div class="row"><div class="avatar" style="width:26px;height:26px;font-size:11px">{{ initials(r.user) }}</div><span class="cellmain">{{ userName(r.user) }}</span></div></td>
								<td class="num">{{ r.prepared }}</td><td class="num">{{ r.approved }}</td><td class="num">{{ r.returned }}</td>
								<td><div class="row"><div class="bar grow"><i :style="{ width: (r.ftr_pct || 0) + '%' }"></i></div><span class="nums" style="width:44px;text-align:right">{{ pct(r.ftr_pct) }}</span></div></td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>

			<div class="grid g3 mt">
				<div class="card">
					<div class="card-h"><h3>Open work by age</h3></div>
					<div class="card-b">
						<div v-for="(v, k) in D.ageing" :key="k" class="row" style="margin-bottom:10px">
							<span style="width:70px" class="t2">{{ k }}</span>
							<div class="bar grow"><i :style="{ width: (maxAge ? v / maxAge * 100 : 0) + '%', background: k.startsWith('8') ? 'var(--red)' : k.startsWith('4') ? 'var(--amber)' : 'var(--green)' }"></i></div>
							<b class="nums" style="width:30px;text-align:right">{{ v }}</b>
						</div>
					</div>
				</div>
				<div class="card">
					<div class="card-h"><h3>By module</h3></div>
					<table class="tbl dense"><thead><tr><th>Module</th><th class="num">Open</th><th class="num">Total</th></tr></thead>
						<tbody><tr v-for="r in D.by_type" :key="r.packet_type"><td>{{ r.packet_type }}</td><td class="num">{{ r.open }}</td><td class="num">{{ r.total }}</td></tr></tbody></table>
				</div>
				<div class="card">
					<div class="card-h"><h3>Reconciliations open</h3></div>
					<table class="tbl dense"><tbody>
						<tr v-for="r in D.recon" :key="r.name" class="click" @click="$router.push(`/recon/${r.doctype.includes('Bank') ? 'bank' : 'gst'}/${r.name}`)">
							<td><div class="cellmain">{{ r.doctype.includes("Bank") ? "Bank" : "GST 2B" }} · {{ cname(r.client) }}</div><div class="cellsub mono">{{ r.name }}</div></td>
							<td class="w1"><StatusPill :status="r.status" /></td><td class="w1"><span v-if="r.overdue" class="chip danger">overdue</span></td></tr>
						<tr v-if="!D.recon.length"><td class="muted">None open</td></tr>
					</tbody></table>
				</div>
			</div>

			<div class="card mt" v-if="D.overdue.length">
				<div class="card-h"><h3>Past SLA</h3><span class="pill red plain">{{ D.overdue.length }}</span></div>
				<table class="tbl dense"><thead><tr><th>Entry</th><th>Client</th><th>Module</th><th>Status</th><th>Due</th></tr></thead>
					<tbody><tr v-for="r in D.overdue" :key="r.name" class="click" @click="$router.push('/packet/' + r.name)">
						<td class="mono">{{ r.name }}</td><td>{{ cname(r.client) }}</td><td>{{ r.packet_type }}</td><td><StatusPill :status="r.status" /></td><td class="t2">{{ datetime(r.sla_due) }}</td></tr></tbody></table>
			</div>

			<div class="card mt" v-if="D.ai">
				<div class="card-b row"><Icon name="zap" style="width:18px;color:var(--amber)" />
					<b>AI agents</b><span class="muted">{{ D.ai.enabled ? `₹${D.ai.spend.toFixed(0)} of ₹${D.ai.cap.toFixed(0)} used this month` : "Switched off. Everything runs on rules." }}</span>
					<div class="grow"></div><div class="bar" style="width:200px" v-if="D.ai.enabled"><i :style="{ width: Math.min(D.ai.spend / D.ai.cap * 100, 100) + '%' }"></i></div></div>
			</div>
		</template>
	</div>
</template>
<script setup>
import { ref, computed, watch, onMounted } from "vue";
import { useRouter } from "vue-router";
import { call } from "../api";
import { store, toast, setClient } from "../store";
import { datetime, userName } from "../format";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
const router = useRouter();
const D = ref(null);
const c = computed(() => D.value?.cards || {});
const maxAge = computed(() => Math.max(...Object.values(D.value?.ageing || { a: 0 })));
const tone = (v) => (v === null || v === undefined ? "" : v >= 90 ? "good" : v >= 70 ? "warn" : "danger");
const pct = (v) => (v === null || v === undefined ? "–" : v + "%");
const cname = (x) => store.boot.clients.find((c) => c.name === x)?.client_name || x;
const initials = (u) => userName(u).split(" ").map((p) => p[0]).join("").slice(0, 2);
const goQ = (v) => router.push({ path: "/queue", query: { view: v } });
const pickClient = (cl) => setClient(cl);
async function load() { try { D.value = await call("overview", { client: store.client || null }); } catch (e) { toast(e.message, "err"); } }
watch(() => store.client, load);
onMounted(load);
</script>
