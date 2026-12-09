<template>
	<TopBar title="Export Templates" :show-client="false">
		<template v-if="T">
			<button class="btn" @click="preview"><Icon name="file" />Preview</button>
			<button class="btn" @click="saveAs">Save as copy</button>
			<button class="btn primary" @click="save" :disabled="!canWrite || busy"><span v-if="busy" class="spin"></span>Save</button>
		</template>
	</TopBar>
	<div class="tp">
		<aside class="tp-list">
			<div class="tp-list-h"><b>Templates</b><div class="grow"></div><button class="btn sm" @click="newTpl" v-if="canWrite"><Icon name="plus" />New</button></div>
			<div v-for="g in grouped" :key="g.erp">
				<div class="tp-grp">{{ g.erp || "Other" }}</div>
				<router-link v-for="t in g.items" :key="t.name" :to="'/templates/' + encodeURIComponent(t.name)" class="tp-item" :class="{ on: T && T.name === t.name }">
					<div class="ell">{{ t.name }}</div><div class="muted" style="font-size:11.5px">One row per {{ t.row_level.toLowerCase() }} · {{ t.client || "all clients" }}</div>
				</router-link>
			</div>
		</aside>

		<section class="tp-main" v-if="T">
			<div class="card">
				<div class="card-b grid g4">
					<div class="field" style="grid-column: span 2"><label>Template name</label><input class="input" v-model="T.name" :readonly="!T.__new" /></div>
					<div class="field"><label>ERP</label><select class="select" v-model="T.erp_system"><option v-for="e in ERPS" :key="e">{{ e }}</option></select></div>
					<div class="field"><label>Client</label><select class="select" v-model="T.client"><option :value="null">All clients</option><option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option></select></div>
					<div class="field"><label>Applies to</label><select class="select" v-model="T.packet_type"><option>All Packet Types</option><option v-for="p in store.boot.packet_types" :key="p">{{ p }}</option></select></div>
					<div class="field"><label>One row per</label>
						<div class="seg"><button v-for="l in ['Document', 'Item', 'Journal Line']" :key="l" :class="{ on: T.row_level === l }" @click="setLevel(l)">{{ l === 'Journal Line' ? 'Line' : l }}</button></div></div>
					<div class="field"><label>File</label><div class="seg"><button v-for="ff in ['xlsx', 'csv']" :key="ff" :class="{ on: T.file_format === ff }" @click="T.file_format = ff">{{ ff }}</button></div></div>
					<div class="field"><label>Date format</label><select class="select" v-model="T.date_format"><option v-for="x in DATEF" :key="x">{{ x }}</option></select></div>
				</div>
			</div>

			<div class="designer mt">
				<div class="card pal">
					<div class="card-h"><h3>Standard fields</h3></div>
					<div style="padding:8px 10px"><input class="input" v-model="q" placeholder="Search fields" /></div>
					<div class="pal-b">
						<template v-for="g in palette" :key="g.level">
							<div class="tp-grp">{{ g.level === "Any" ? "Special" : g.level }}</div>
							<div v-for="f in g.items" :key="f.key" class="chipf" :class="{ special: g.level === 'Any', used: used.has(f.key) }" draggable="true"
								@dragstart="(e) => dragNew(e, f.key)" @dblclick="add(f.key, cols.length)" :title="'Drag, or double click to add'">
								{{ f.label }}<span class="k">{{ f.kind }}</span></div>
						</template>
					</div>
				</div>
				<div class="card cols" :class="{ over: overZone }" @dragover.prevent="dragOver" @dragleave="leave" @drop.prevent="dropIt">
					<div class="card-h"><h3>{{ T.erp_system }} import columns</h3><span class="muted">{{ cols.length }} columns, left to right</span><div class="grow"></div>
						<button class="btn sm ghost" @click="cols.splice(0)" v-if="cols.length">Clear</button></div>
					<div ref="colBox" class="cols-b">
						<div v-if="!cols.length" class="empty">Drag fields here in the order the {{ T.erp_system }} import expects</div>
						<template v-for="(c, i) in cols" :key="c._id">
							<div v-if="phIndex === i" class="ph"></div>
							<div class="colrow" draggable="true" @dragstart="(e) => dragMove(e, i)" @dragend="phIndex = -1">
								<Icon name="grip" class="grip" />
								<span class="idx">{{ letter(i) }}</span>
								<input class="input hdr" v-model="c.column_header" placeholder="Header in ERP file" />
								<span class="src">← {{ label(c.source_field) }}</span>
								<input v-if="c.source_field === '__fixed__'" class="input fx" v-model="c.fixed_value" placeholder="Value" />
								<select class="select tr" v-model="c.transform"><option value="">As is</option><option>Uppercase</option><option>Absolute Value</option><option>Negate</option></select>
								<button class="btn ghost sm" @click="cols.splice(i, 1)"><Icon name="x" /></button>
							</div>
						</template>
						<div v-if="phIndex === cols.length && cols.length" class="ph"></div>
					</div>
				</div>
			</div>

			<div class="card mt" v-if="pv">
				<div class="card-h"><h3>Preview</h3><span class="muted">latest packets, as the file will look</span></div>
				<div style="overflow:auto;max-height:340px">
					<table class="tbl dense"><thead><tr><th v-for="(h, i) in pv.header" :key="i">{{ h }}</th></tr></thead>
						<tbody><tr v-for="(r, i) in pv.rows" :key="i"><td v-for="(v, j) in r" :key="j" style="white-space:nowrap">{{ v }}</td></tr></tbody></table>
					<div v-if="!pv.rows.length" class="empty">No packets yet to preview with</div>
				</div>
			</div>
		</section>
		<section v-else class="tp-main"><div class="empty" style="padding-top:120px"><div class="big">Pick a template</div><div>or create one for a client's import format</div></div></section>
	</div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import TopBar from "../components/TopBar.vue";
import Icon from "../components/Icon.vue";
const M = "contetra_kpo.contetra_kpo.doctype.kpo_export_template.kpo_export_template.";
const ERPS = ["Tally Prime", "Zoho Books", "ERPNext", "Business Central", "SAP", "NetSuite", "Other"];
const DATEF = ["dd-mm-yyyy", "dd/mm/yyyy", "yyyy-mm-dd", "mm/dd/yyyy", "dd-mmm-yyyy"];
const route = useRoute(), router = useRouter();
const list = ref([]), catalogue = ref({}), T = ref(null), cols = reactive([]), q = ref(""), pv = ref(null), busy = ref(false), canWrite = ref(false);
const overZone = ref(false), phIndex = ref(-1), colBox = ref(null);
let uid = 0;
const used = computed(() => new Set(cols.map((c) => c.source_field)));
const grouped = computed(() => { const g = {}; list.value.forEach((t) => (g[t.erp_system] = g[t.erp_system] || []).push(t)); return Object.entries(g).map(([erp, items]) => ({ erp, items })); });
const palette = computed(() => {
	const fs = (catalogue.value[T.value?.row_level || "Journal Line"] || []).filter((f) => !q.value || f.label.toLowerCase().includes(q.value.toLowerCase()));
	const order = ["Any", "Document", "Item", "Journal Line"];
	return order.map((level) => ({ level, items: fs.filter((f) => f.level === level) })).filter((g) => g.items.length);
});
const label = (k) => { for (const l of Object.values(catalogue.value)) { const f = l.find((x) => x.key === k); if (f) return f.label; } return k; };
const letter = (i) => (i >= 26 ? String.fromCharCode(64 + Math.floor(i / 26)) : "") + String.fromCharCode(65 + (i % 26));

async function loadList() { list.value = (await call("export_list", {})).templates; }
async function open(name) {
	pv.value = null;
	const r = await call(M + "get_designer_data", { template: name || null });
	catalogue.value = r.catalogue; canWrite.value = r.can_write;
	if (!name) return;
	const t = r.template;
	T.value = { name: t.name, erp_system: t.erp_system, client: t.client || null, packet_type: t.packet_type, row_level: t.row_level, file_format: t.file_format, date_format: t.date_format, include_header: t.include_header };
	cols.splice(0, cols.length, ...(t.fields || []).map((f) => ({ _id: ++uid, source_field: f.source_field, column_header: f.column_header, fixed_value: f.fixed_value || "", transform: f.transform || "" })));
}
function newTpl() {
	const n = prompt("Template name, for example: ACME Tally Purchase");
	if (!n) return;
	T.value = { __new: true, name: n, erp_system: store.boot.clients[0]?.erp_system || "Tally Prime", client: null, packet_type: "All Packet Types", row_level: "Journal Line", file_format: "xlsx", date_format: "dd-mm-yyyy", include_header: 1 };
	cols.splice(0); pv.value = null;
}
function saveAs() {
	const n = prompt("Name for the copy", T.value.name + " (copy)");
	if (!n) return;
	T.value = { ...T.value, name: n, __new: true };
	save();
}
function setLevel(l) {
	T.value.row_level = l;
	const allowed = new Set((catalogue.value[l] || []).map((f) => f.key));
	const before = cols.length;
	for (let i = cols.length - 1; i >= 0; i--) if (!allowed.has(cols[i].source_field)) cols.splice(i, 1);
	if (before !== cols.length) toast(`${before - cols.length} column(s) removed: not available one row per ${l.toLowerCase()}`, "warn");
}
function add(key, idx) {
	const hdr = key === "__fixed__" ? "Fixed column" : key === "__blank__" ? "Blank" : label(key);
	cols.splice(idx, 0, { _id: ++uid, source_field: key, column_header: hdr, fixed_value: "", transform: "" });
}
function dragNew(e, key) { e.dataTransfer.setData("text/plain", JSON.stringify({ t: "new", key })); e.dataTransfer.effectAllowed = "copy"; }
function dragMove(e, i) { if (["INPUT", "SELECT"].includes(e.target.tagName)) return; e.dataTransfer.setData("text/plain", JSON.stringify({ t: "move", i })); e.dataTransfer.effectAllowed = "move"; }
function indexAt(y) {
	const rows = [...colBox.value.querySelectorAll(".colrow")];
	for (let i = 0; i < rows.length; i++) { const r = rows[i].getBoundingClientRect(); if (y < r.top + r.height / 2) return i; }
	return rows.length;
}
function dragOver(e) { overZone.value = true; phIndex.value = indexAt(e.clientY); }
function leave(e) { if (!e.currentTarget.contains(e.relatedTarget)) { overZone.value = false; phIndex.value = -1; } }
function dropIt(e) {
	overZone.value = false;
	const idx = phIndex.value < 0 ? cols.length : phIndex.value; phIndex.value = -1;
	let d; try { d = JSON.parse(e.dataTransfer.getData("text/plain")); } catch (x) { return; }
	if (d.t === "new") add(d.key, idx);
	else { const [m] = cols.splice(d.i, 1); cols.splice(d.i < idx ? idx - 1 : idx, 0, m); }
}
async function save() {
	if (!cols.length) return toast("Add at least one column", "warn");
	const blank = cols.findIndex((c) => !c.column_header.trim());
	if (blank > -1) return toast(`Column ${letter(blank)} has no header`, "warn");
	busy.value = true;
	try {
		const { name, __new, ...settings } = T.value;
		const saved = await call(M + "save_from_designer", { template: name, settings, columns: cols.map(({ _id, ...c }) => c) });
		toast("Template saved"); await loadList();
		router.replace("/templates/" + encodeURIComponent(saved)); await open(saved); preview();
	} catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
async function preview() {
	if (T.value.__new) return toast("Save the template first", "warn");
	try { pv.value = await call(M + "preview", { template: T.value.name }); } catch (e) { toast(e.message, "err"); }
}
watch(() => route.params.name, (n) => n && open(decodeURIComponent(n)));
onMounted(async () => { await loadList(); await open(route.params.name ? decodeURIComponent(route.params.name) : null); });
</script>

<style scoped>
.tp { display: grid; grid-template-columns: 280px 1fr; flex: 1; min-height: 0; }
.tp-list { border-right: 1px solid var(--line); background: var(--card); overflow: auto; }
.tp-list-h { display: flex; align-items: center; padding: 12px 14px; border-bottom: 1px solid var(--line); position: sticky; top: 0; background: var(--card); }
.tp-grp { font-size: 10.5px; text-transform: uppercase; letter-spacing: .7px; color: var(--subtle); font-weight: 600; padding: 12px 14px 4px; }
.tp-item { display: block; padding: 8px 14px; border-left: 3px solid transparent; }
.tp-item:hover { background: var(--row-hover); }
.tp-item.on { background: var(--accent); border-left-color: var(--green); }
.ell { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-weight: 550; }
.tp-main { overflow: auto; padding: 18px 22px 40px; min-width: 0; }
.designer { display: grid; grid-template-columns: 290px 1fr; gap: 14px; align-items: start; }
.pal { position: sticky; top: 0; max-height: calc(100vh - 140px); display: flex; flex-direction: column; }
.pal-b { overflow: auto; padding: 0 10px 12px; }
.pal .tp-grp { padding: 10px 2px 4px; }
.chipf { padding: 7px 10px; margin: 4px 0; border: 1px solid var(--line); border-radius: var(--radius-md); cursor: grab; background: var(--card); font-size: 12.5px; font-weight: 500; display: flex; }
.chipf:hover { border-color: var(--green); background: var(--green-l); }
.chipf .k { margin-left: auto; color: var(--subtle); font-size: 10.5px; }
.chipf.special { border-style: dashed; }
.chipf.used { color: var(--subtle); }
.cols { min-height: 360px; transition: border-color .12s; }
.cols.over { border-color: var(--green); box-shadow: 0 0 0 3px rgba(19,202,154,.15); }
.cols-b { padding: 10px 12px; }
.colrow { display: flex; gap: 8px; align-items: center; padding: 6px 8px; margin: 4px 0; border: 1px solid var(--line); border-radius: var(--radius-lg); background: var(--row-hover); }
.colrow:hover { border-color: var(--input); }
.grip { width: 16px; height: 16px; color: var(--subtle); cursor: grab; flex: none; }
.idx { width: 24px; text-align: center; font-family: var(--mono); font-size: 11.5px; color: var(--navy); background: var(--blue-tint); border-radius: 5px; padding: 2px 0; flex: none; }
.hdr { flex: 2; height: 30px; font-weight: 600; }
.src { flex: 1.6; font-size: 12px; color: var(--subtle); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fx { flex: 1.2; height: 30px; }
.tr { width: 128px; height: 30px; flex: none; }
.ph { height: 3px; background: var(--green); border-radius: 2px; margin: 2px 0; }
@media (max-width: 1100px) { .tp { grid-template-columns: 1fr; } .tp-list { max-height: 180px; border-right: 0; border-bottom: 1px solid var(--line); } .designer { grid-template-columns: 1fr; } .pal { position: static; max-height: 320px; } }
</style>
