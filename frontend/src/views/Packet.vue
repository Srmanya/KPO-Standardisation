<template>
	<div class="top">
		<button class="btn ghost sm" @click="back" title="Back to queue (Esc)"><Icon name="left" /></button>
		<div style="min-width:0">
			<h1 style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{{ heading }}</h1>
		</div>
		<StatusPill v-if="P" :status="d.status" />
		<span v-if="P && d.error_count" class="count-err">{{ d.error_count }}</span>
		<span class="mono muted" v-if="d.name">{{ d.name }}</span>
		<div class="grow"></div>
		<span v-if="dirty" class="chip warn">Unsaved changes</span>
		<template v-if="P && !isNew">
			<button class="btn ghost sm" :disabled="!nav.prev" @click="go(nav.prev)" title="Previous (Alt+←)"><Icon name="left" /></button>
			<button class="btn ghost sm" :disabled="!nav.next" @click="go(nav.next)" title="Next (Alt+→)"><Icon name="right" /></button>
		</template>
	</div>

	<div v-if="!P" class="loading"><span class="spin"></span></div>
	<div v-else class="pk" :class="{ nodoc: !attachment && !docOpen, hidedoc: docHidden }">
		<!-- LEFT: the source document -->
		<section class="pk-doc">
			<div class="pk-doc-h">
				<Icon name="file" style="width:16px" /><b>Source document</b>
				<div class="grow"></div>
				<a v-if="attachment" :href="attachment.url" target="_blank" class="btn ghost sm"><Icon name="external" />Open</a>
				<button v-if="attachment" class="btn ghost sm" @click="docHidden = true" title="Hide document"><Icon name="left" /></button>
				<button v-if="attachment && P.editable" class="btn ghost sm" @click="f.attachment = null">Remove</button>
			</div>
			<div class="pk-doc-b">
				<iframe v-if="attachment && isPdf" :src="attachment.url" class="viewer"></iframe>
				<img v-else-if="attachment && isImg" :src="attachment.url" class="viewer img" />
				<div v-else-if="attachment" class="empty"><div class="big">{{ attachment.name }}</div><a :href="attachment.url" target="_blank" class="btn mt">Open file</a></div>
				<div v-else class="pk-drop">
					<FileDrop v-if="P.editable" title="Drop the invoice here" hint="PDF or image. It stays with this entry for the checker." accept=".pdf,image/*"
						:target="d.name ? { doctype: 'KPO Packet', docname: d.name, fieldname: 'attachment' } : {}" @uploaded="(x) => (f.attachment = x.file_url)" />
					<div v-else class="empty"><div class="big">No document attached</div></div>
				</div>
			</div>
		</section>

		<button v-if="docHidden" class="pk-show" @click="docHidden = false" title="Show document"><Icon name="file" /><span>Document</span></button>

		<!-- RIGHT: entry -->
		<section class="pk-form">
			<div class="pk-scroll">
				<!-- banner -->
				<div v-if="d.status === 'Returned' && d.return_reason" class="banner violet"><Icon name="undo" /><div><b>Returned by {{ userName(d.checker) }}</b><div>{{ d.return_reason }}</div></div></div>
				<div v-else-if="d.status === 'Ready for Review'" class="banner navy"><Icon name="info" /><div><b>Waiting for review</b><div>Submitted by {{ userName(d.maker) }} {{ ago(d.submitted_on) }}.</div></div></div>
				<div v-else-if="d.status === 'Approved'" class="banner green"><Icon name="check" /><div><b>Approved by {{ userName(d.checker) }}</b><div>Ready to export to {{ P.client?.erp_system }}.</div></div></div>
				<div v-else-if="d.status === 'Exported'" class="banner navy"><Icon name="download" /><div><b>Exported</b><div>In batch {{ d.export_batch }}.</div></div></div>

				<!-- CHECKS -->
				<div v-if="checks.length" class="card checks">
					<div class="card-h"><h3>Checks</h3>
						<span v-if="openErrors.length" class="pill red plain">{{ openErrors.length }} to fix</span>
						<span v-else class="pill green plain">All clear</span>
						<div class="grow"></div><span class="muted" style="font-size:12px">Rerun on every save</span></div>
					<div class="chk" v-for="c in mustSee" :key="c.check_code + c.message" :class="c.overridden ? 'ov' : c.severity.toLowerCase()">
						<Icon :name="c.severity === 'Error' ? 'alert' : 'info'" />
						<div class="grow">
							<div>{{ c.message }}</div>
							<div v-if="c.overridden" class="muted" style="font-size:12px">Overridden by {{ userName(c.overridden_by) }}: {{ c.override_note }}</div>
						</div>
						<button v-if="c.severity === 'Error' && !c.overridden && P.can_override" class="btn sm" @click="override(c)">Override</button>
					</div>
					<div v-if="!mustSee.length" class="chk info"><Icon name="checkcircle" /><div class="grow">No errors. Ready to submit.</div></div>
					<div v-if="lookAt.length" class="chk more" @click="showMore = !showMore">
						<Icon :name="showMore ? 'left' : 'right'" style="transform:rotate(-90deg)" />
						<div class="grow"><b>{{ lookAt.length }} thing{{ lookAt.length > 1 ? "s" : "" }} to look at</b> <span class="muted">· not blocking</span></div>
					</div>
					<template v-if="showMore">
						<div class="chk" v-for="c in lookAt" :key="'w' + c.check_code + c.message" :class="c.severity.toLowerCase()">
							<Icon :name="c.severity === 'Warning' ? 'alert' : 'info'" /><div class="grow">{{ c.message }}</div>
						</div>
					</template>
				</div>

				<!-- DOCUMENT -->
				<div class="card">
					<div class="card-h"><h3>{{ d.packet_type }}</h3><span class="muted">{{ P.client?.client_name }}</span></div>
					<div class="card-b grid g3">
						<div class="field" style="grid-column: span 2" v-if="!isJV">
							<label>{{ partyLabel }}</label>
							<Combo ref="partyRef" v-model="f.party" :label="partyName" :fetcher="fetchParty" :readonly="!P.editable" :error="bad('party')"
								placeholder="Type name or GSTIN" allow-create @picked="pickParty" @create="createParty" />
						</div>
						<div v-if="P.new_party && !f.party" class="newparty" style="grid-column: 1 / -1">
							<Icon name="alert" />
							<div class="grow">
								<b>{{ P.new_party.name || P.new_party.gstin }} is not in the {{ P.client?.erp_system }} {{ partyLabel.toLowerCase() }} list.</b>
								Create it in {{ P.client?.erp_system }} with these details, then confirm here.
								<div class="kv"><span>Name <b>{{ P.new_party.name || "?" }}</b></span><span>GSTIN <b class="mono">{{ P.new_party.gstin || "None" }}</b></span>
									<span v-if="P.new_party.pan">PAN <b class="mono">{{ P.new_party.pan }}</b></span><span v-if="P.new_party.state">State <b>{{ P.new_party.state }}</b></span></div>
							</div>
							<button class="btn sm" @click="copyNew"><Icon name="file" />Copy</button>
							<button v-if="P.editable" class="btn primary sm" @click="createdInErp" :disabled="!!busy">Created in {{ P.client?.erp_system }}</button>
						</div>
						<div v-if="P.party && P.party.erp_status !== 'In ERP'" class="t2" style="grid-column: 1 / -1; font-size:12.5px">
							<span class="pill amber plain">{{ P.party.erp_status }}</span> {{ P.party.erp_status === 'Confirmed by maker' ? 'Created in the ERP by ' + userName(P.party.confirmed_by) + '; the next party list upload confirms it.' : 'Not in the last party list upload. Check the name and GSTIN in the ERP.' }}
						</div>
						<div class="field" v-if="!isJV"><label>GSTIN on document</label>
							<input class="input mono" v-model="f.party_gstin" :readonly="!P.editable" :class="{ err: bad('party_gstin') }" placeholder="Optional" /></div>
						<div class="field"><label>Document no</label>
							<input class="input" v-model="f.document_no" :readonly="!P.editable" :class="{ err: bad('document_no') }" /></div>
						<div class="field"><label>Document date</label>
							<input type="date" class="input" v-model="f.document_date" :readonly="!P.editable" :class="{ err: bad('document_date') }" /></div>
						<div class="field"><label>Posting date</label>
							<input type="date" class="input" v-model="f.posting_date" :readonly="!P.editable" :class="{ err: bad('posting_date') }" /></div>
						<template v-if="!isJV">
							<div class="field"><label>Place of supply</label>
								<select class="select" v-model="f.place_of_supply" :disabled="!P.editable">
									<option :value="null">Auto ({{ autoPos }})</option>
									<option v-for="(n, c) in STATES" :key="c" :value="c">{{ c }} {{ n }}</option>
								</select></div>
							<div class="field" v-if="d.packet_type === 'Purchase Invoice'"><label>TDS section</label>
								<select class="select" v-model="f.tds_section" :disabled="!P.editable">
									<option :value="null">{{ P.party?.tds_section ? 'From party (' + P.party.tds_section + ')' : 'None' }}</option>
									<option v-for="t in tdsList" :key="t.name" :value="t.name">{{ t.name }} · {{ t.nature }}</option>
								</select></div>
							<div class="field" v-if="hasPO"><label>PO no</label>
								<input class="input" v-model="f.po_no" :readonly="!P.editable" :class="{ err: bad('po_no') }" placeholder="For PO and GRN match" /></div>
							<div class="field" style="justify-content:flex-end"><label class="check"><input type="checkbox" v-model="f.reverse_charge" :true-value="1" :false-value="0" :disabled="!P.editable" />Reverse charge</label></div>
						</template>
					</div>
				</div>

				<!-- ITEMS -->
				<div class="card" v-if="!isJV">
					<div class="card-h"><h3>Lines</h3><span class="muted">Leave tax blank to compute from GST %</span><div class="grow"></div>
						<button v-if="P.editable" class="btn sm" @click="addItem"><Icon name="plus" />Add line</button></div>
					<div class="items-wrap"><table class="tbl dense items" :style="{ minWidth: 880 + (hasPO ? 184 : 0) + dims.length * 150 + 'px' }">
						<colgroup><col style="width:auto;min-width:160px" /><col style="width:96px" /><template v-if="hasPO"><col style="width:84px" /><col style="width:100px" /></template><col style="width:120px" /><col style="width:78px" /><col style="width:100px" /><col style="width:100px" /><col style="width:100px" /><col style="width:200px" /><col v-for="dm in dims" :key="dm.name" style="width:150px" /><col style="width:40px" /></colgroup>
						<thead><tr><th>Description</th><th>HSN/SAC</th><template v-if="hasPO"><th class="num">Qty</th><th class="num">Rate</th></template><th class="num">Taxable</th><th class="num">GST %</th>
							<th class="num">CGST</th><th class="num">SGST</th><th class="num">IGST</th><th>Ledger</th><th v-for="dm in dims" :key="dm.name">{{ dm.name }}</th><th></th></tr></thead>
						<tbody>
							<tr v-for="(it, i) in f.items" :key="i" :class="{ rowbad: badLine(i + 1) }">
								<td><input class="input" v-model="it.description" :readonly="!P.editable" /></td>
								<td><input class="input" v-model="it.hsn_sac" :readonly="!P.editable" /></td>
								<template v-if="hasPO">
									<td><input class="input num" type="number" step="0.001" v-model.number="it.qty" :readonly="!P.editable" @change="lineAmt(it)" /></td>
									<td><input class="input num" type="number" step="0.01" v-model.number="it.rate" :readonly="!P.editable" @change="lineAmt(it)" /></td>
								</template>
								<td><input class="input num" type="number" step="0.01" v-model.number="it.taxable_value" :readonly="!P.editable" /></td>
								<td><select class="select" v-model.number="it.gst_rate" :disabled="!P.editable"><option v-for="r in RATES" :key="r" :value="r">{{ r }}</option></select></td>
								<td><input class="input num" type="number" step="0.01" v-model.number="it.cgst" :readonly="!P.editable" :class="{ err: badTax(i + 1) }" /></td>
								<td><input class="input num" type="number" step="0.01" v-model.number="it.sgst" :readonly="!P.editable" :class="{ err: badTax(i + 1) }" /></td>
								<td><input class="input num" type="number" step="0.01" v-model.number="it.igst" :readonly="!P.editable" :class="{ err: badTax(i + 1) }" /></td>
								<td><Combo v-model="it.ledger" :label="ledgerLabel(it.ledger)" :fetcher="fetchLedger" :readonly="!P.editable" :error="badLedger(i + 1)" placeholder="Auto from rules"
									@picked="(o) => { if (o) { labels[o.value] = o.label; it.coding_source = 'Manual'; } }" />
									<div class="src" v-if="it.coding_source && it.ledger">{{ it.coding_source }}</div></td>
								<td v-for="dm in dims" :key="dm.name"><select class="select" v-model="it._dims[dm.name]" :disabled="!P.editable" :class="{ err: badDim(i + 1, dm.name) }">
									<option :value="undefined">{{ dm.required_for === 'Not mandatory' ? '' : 'Select' }}</option><option v-for="v in dm.values" :key="v" :value="v">{{ v }}</option></select></td>
								<td class="w1"><button v-if="P.editable && f.items.length > 1" class="btn ghost sm" @click="f.items.splice(i, 1)"><Icon name="trash" /></button></td>
							</tr>
						</tbody>
					</table></div>
				</div>

				<!-- JOURNAL LINES for JV -->
				<div class="card" v-if="isJV">
					<div class="card-h"><h3>Journal lines</h3><div class="grow"></div>
						<span class="nums" :class="Math.abs(jvDr - jvCr) < 0.01 ? 'pill green plain' : 'pill red plain'">Dr {{ money(jvDr) }} · Cr {{ money(jvCr) }}</span>
						<button v-if="P.editable" class="btn sm" @click="f.lines.push({ ledger: null, debit: 0, credit: 0, narration: '' })"><Icon name="plus" />Add line</button></div>
					<table class="tbl dense items">
						<thead><tr><th style="width:34%">Ledger</th><th class="num" style="width:15%">Debit</th><th class="num" style="width:15%">Credit</th><th v-for="dm in dims" :key="dm.name">{{ dm.name }}</th><th>Narration</th><th class="w1"></th></tr></thead>
						<tbody>
							<tr v-for="(ln, i) in f.lines" :key="i" :class="{ rowbad: badLine(i + 1) }">
								<td><Combo v-model="ln.ledger" :label="ledgerLabel(ln.ledger)" :fetcher="fetchLedger" :readonly="!P.editable" :error="badLedger(i + 1)" @picked="(o) => o && (labels[o.value] = o.label)" /></td>
								<td><input class="input num" type="number" step="0.01" v-model.number="ln.debit" :readonly="!P.editable" /></td>
								<td><input class="input num" type="number" step="0.01" v-model.number="ln.credit" :readonly="!P.editable" /></td>
								<td v-for="dm in dims" :key="dm.name"><select class="select" v-model="ln._dims[dm.name]" :disabled="!P.editable" :class="{ err: badDim(i + 1, dm.name) }">
									<option :value="undefined"></option><option v-for="v in dm.values" :key="v" :value="v">{{ v }}</option></select></td>
								<td><input class="input" v-model="ln.narration" :readonly="!P.editable" /></td>
								<td class="w1"><button v-if="P.editable && f.lines.length > 2" class="btn ghost sm" @click="f.lines.splice(i, 1)"><Icon name="trash" /></button></td>
							</tr>
						</tbody>
					</table>
					<div class="card-b" style="padding-top:0"><div class="field"><label>Narration</label><input class="input" v-model="f.narration" :readonly="!P.editable" /></div></div>
				</div>

				<!-- TOTALS + JOURNAL -->
				<div class="grid g2" v-if="!isJV">
					<div class="card">
						<div class="card-h"><h3>Totals</h3><div class="grow"></div>
							<span v-if="d.computed_total" :class="ties ? 'pill green plain' : 'pill red plain'">{{ ties ? 'Ties to document' : 'Does not tie' }}</span></div>
						<div class="card-b">
							<dl class="kv">
								<dt>Taxable</dt><dd>{{ money(d.taxable_total) }}</dd>
								<template v-if="d.igst_total"><dt>IGST</dt><dd>{{ money(d.igst_total) }}</dd></template>
								<template v-else><dt>CGST</dt><dd>{{ money(d.cgst_total) }}</dd><dt>SGST</dt><dd>{{ money(d.sgst_total) }}</dd></template>
								<template v-if="d.round_off"><dt>Round off</dt><dd>{{ money(d.round_off) }}</dd></template>
								<dt class="b" style="color:var(--text)">Computed total</dt><dd class="b">{{ money(d.computed_total) }}</dd>
							</dl>
							<div class="sep"></div>
							<div class="field"><label>Total printed on document</label>
								<input class="input num b" type="number" step="0.01" v-model.number="f.document_total" :readonly="!P.editable" :class="{ err: bad('document_total') }" style="font-size:15px;height:38px" /></div>
							<template v-if="d.tds_amount">
								<div class="sep"></div>
								<dl class="kv"><dt>TDS {{ d.tds_section }} @ {{ d.tds_rate }}%</dt><dd>− {{ money(d.tds_amount) }}</dd>
									<dt class="b" style="color:var(--text)">Net payable</dt><dd class="b">{{ money(d.net_payable) }}</dd></dl>
							</template>
						</div>
					</div>
					<div class="card">
						<div class="card-h"><h3>Accounting entry</h3><div class="grow"></div>
							<span class="muted" style="font-size:12px">Built by the rules engine</span></div>
						<table class="tbl dense" v-if="d.lines && d.lines.length">
							<thead><tr><th>Ledger</th><th class="num">Debit</th><th class="num">Credit</th></tr></thead>
							<tbody><tr v-for="(l, i) in d.lines" :key="i"><td>{{ ledgerLabel(l.ledger) || '—' }}</td>
								<td class="num">{{ l.debit ? money(l.debit) : '' }}</td><td class="num">{{ l.credit ? money(l.credit) : '' }}</td></tr></tbody>
							<tfoot><tr><td class="b">Total</td><td class="num b">{{ money(d.total_debit) }}</td><td class="num b">{{ money(d.total_credit) }}</td></tr></tfoot>
						</table>
						<div v-else class="empty" style="padding:26px">Save to see the entry.</div>
					</div>
				</div>

				<div class="card" v-if="P.events.length">
					<div class="card-h"><h3>History</h3></div>
					<div class="card-b" style="padding:10px 16px">
						<div v-for="(e, i) in P.events" :key="i" class="row" style="padding:4px 0;font-size:12.5px"><span class="b">{{ userName(e.user) }}</span><span class="t2">{{ e.text }}</span><span class="grow"></span><span class="muted">{{ datetime(e.at) }}</span></div>
					</div>
				</div>
				<div style="height:70px"></div>
			</div>

			<!-- ACTION BAR -->
			<div class="pk-actions">
				<template v-if="P.editable">
					<button class="btn" @click="save()" :disabled="busy"><span v-if="busy === 'save'" class="spin"></span>Save &amp; check <kbd>Ctrl S</kbd></button>
					<button v-if="!isNew" class="btn ghost danger" @click="del" :disabled="busy"><Icon name="trash" /></button>
					<div class="grow"></div>
					<span v-if="openErrors.length && !dirty" class="muted" style="font-size:12px">Fix {{ openErrors.length }} error{{ openErrors.length > 1 ? 's' : '' }} to submit</span>
					<button class="btn primary" @click="submit" :disabled="busy"><span v-if="busy === 'submit'" class="spin"></span><Icon name="send" />Submit for review <kbd>Ctrl ↵</kbd></button>
				</template>
				<template v-else-if="P.actions.includes('approve')">
					<button class="btn danger" @click="showReturn = true" :disabled="busy"><Icon name="undo" />Return <kbd>R</kbd></button>
					<div class="grow"></div>
					<button class="btn teal" @click="approve" :disabled="busy"><span v-if="busy === 'approve'" class="spin"></span><Icon name="check" />Approve &amp; next <kbd>A</kbd></button>
				</template>
				<template v-else>
					<span class="muted">{{ lockText }}</span><div class="grow"></div>
					<button v-if="P.actions.includes('reopen')" class="btn" @click="act('reopen')">Reopen</button>
					<button class="btn" @click="back">Back to list</button>
				</template>
			</div>
		</section>
	</div>

	<Modal v-if="showReturn" title="Return to maker" @close="showReturn = false">
		<div class="field"><label>What needs fixing?</label>
			<textarea ref="reasonRef" class="input" rows="4" v-model="reason" placeholder="Be specific so it is fixed first time"></textarea>
			<div class="row wrap mt"><button v-for="q in QUICK" :key="q" class="btn sm" @click="reason = q">{{ q }}</button></div></div>
		<template #footer><button class="btn" @click="showReturn = false">Cancel</button><button class="btn danger" :disabled="!reason" @click="doReturn">Return</button></template>
	</Modal>

	<Modal v-if="ovr" title="Override check" @close="ovr = null">
		<p class="t2" style="margin-top:0">{{ ovr.message }}</p>
		<div class="field"><label>Why is it fine to proceed? (kept in the audit trail)</label><textarea class="input" rows="3" v-model="ovrNote"></textarea></div>
		<template #footer><button class="btn" @click="ovr = null">Cancel</button><button class="btn primary" :disabled="!ovrNote" @click="applyOverride">Override and save</button></template>
	</Modal>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, nextTick } from "vue";
import { useRoute, useRouter } from "vue-router";
import { call } from "../api";
import { store, toast } from "../store";
import { money, datetime, ago, userName } from "../format";
import Icon from "../components/Icon.vue";
import StatusPill from "../components/StatusPill.vue";
import Combo from "../components/Combo.vue";
import FileDrop from "../components/FileDrop.vue";
import Modal from "../components/Modal.vue";

const RATES = [0, 0.25, 3, 5, 12, 18, 28, 40];
const STATES = { "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat", "27": "Maharashtra", "29": "Karnataka", "30": "Goa", "32": "Kerala", "33": "Tamil Nadu", "36": "Telangana", "37": "Andhra Pradesh" };
const QUICK = ["Attach the supporting document", "Wrong ledger: please recode", "Amounts do not match the invoice", "Check GST treatment", "Check TDS section"];
const route = useRoute(), router = useRouter();
const P = ref(null), busy = ref(false), labels = reactive({}), nav = reactive({ prev: null, next: null });
const f = reactive({}), snapshot = ref(""), tdsList = ref([]);
const showReturn = ref(false), reason = ref(""), reasonRef = ref(null), ovr = ref(null), ovrNote = ref(""), overrides = ref([]);
const partyRef = ref(null), partyName = ref(""), docHidden = ref(false), docOpen = ref(false);
const view = route.query.view || (store.boot.is_checker ? "review" : "todo");

const isNew = computed(() => !route.params.name);
const d = computed(() => P.value?.doc || {});
const dims = computed(() => P.value?.dimensions || []);
const hasPO = computed(() => f.packet_type === "Purchase Invoice" && (store.boot.clients.find((c) => c.name === f.client)?.modules || []).includes("PO and GRN Matching"));
const isJV = computed(() => ["Payroll JV", "Journal"].includes(f.packet_type));
const checks = computed(() => [...(d.value.checks || [])].sort((a, b) => sev(a) - sev(b)));
const sev = (c) => (c.severity === "Error" && !c.overridden ? 0 : c.severity === "Warning" ? 1 : c.overridden ? 2 : 3);
const openErrors = computed(() => checks.value.filter((c) => c.severity === "Error" && !c.overridden));
const mustSee = computed(() => checks.value.filter((c) => c.severity === "Error"));
const lookAt = computed(() => checks.value.filter((c) => c.severity !== "Error"));
const showMore = ref(false);
const attachment = computed(() => (f.attachment ? { url: f.attachment, name: f.attachment.split("/").pop() } : null));
const isPdf = computed(() => /\.pdf$/i.test(f.attachment || ""));
const isImg = computed(() => /\.(png|jpe?g|webp|gif)$/i.test(f.attachment || ""));
const partyType = computed(() => (["Sales Invoice", "Credit Note"].includes(f.packet_type) ? "Customer" : f.packet_type === "Expense Claim" ? "Employee" : "Supplier"));
const partyLabel = computed(() => ({ Customer: "Customer", Employee: "Employee", Supplier: "Supplier" }[partyType.value]));
const autoPos = computed(() => (partyType.value === "Supplier" || partyType.value === "Employee" ? P.value?.client?.state_code : (f.party_gstin || "").slice(0, 2) || P.value?.client?.state_code) || "client state");
const heading = computed(() => (isNew.value ? `New ${f.packet_type || "entry"}` : [partyName.value || d.value.packet_type, d.value.document_no].filter(Boolean).join(" · ")));
const ties = computed(() => !openErrors.value.some((c) => c.check_code === "TOTAL_MISMATCH"));
const jvDr = computed(() => (f.lines || []).reduce((a, l) => a + (Number(l.debit) || 0), 0));
const jvCr = computed(() => (f.lines || []).reduce((a, l) => a + (Number(l.credit) || 0), 0));
const lockText = computed(() => ({ "Ready for Review": "Locked while with the checker", Approved: "Approved: locked", Exported: "Exported: locked" }[d.value.status] || ""));
const dirty = computed(() => P.value && P.value.editable && JSON.stringify(payload()) !== snapshot.value);

const FIELD_FOR = { PO_UNKNOWN: "po_no", PO_SUPPLIER: "po_no", PO_MISSING: "po_no", DATE_ORDER: "posting_date", PAN_GSTIN: "party_gstin", PARTY_MISSING: "party", PARTY_CLIENT: "party", GSTIN_INVALID: "party_gstin", GSTIN_MASTER: "party_gstin", DUPLICATE_DOC: "document_no", TOTAL_MISMATCH: "document_total", TOTAL_NOT_KEYED: "document_total", PERIOD_LOCKED: "posting_date", FUTURE_DATE: "posting_date", OLD_DOCUMENT: "document_date" };
const bad = (field) => openErrors.value.some((c) => FIELD_FOR[c.check_code] === field) || (field === "document_date" && openErrors.value.some((c) => c.message.startsWith("Document date")));
const lineNo = (c) => { const m = /^(?:Journal line|Line) (\d+):/.exec(c.message); return m ? Number(m[1]) : null; };
const badLine = (n) => openErrors.value.some((c) => lineNo(c) === n);
const badTax = (n) => openErrors.value.some((c) => lineNo(c) === n && ["TAX_TYPE", "GST_ARITH", "CGST_SGST"].includes(c.check_code));
const badDim = (n, name) => openErrors.value.some((c) => lineNo(c) === n && ["DIM_MISSING", "DIM_VALUE"].includes(c.check_code) && c.message.includes(name));
const badLedger = (n) => openErrors.value.some((c) => lineNo(c) === n && ["UNCODED", "LEDGER_NATURE", "LEDGER_INACTIVE", "SUSPENSE"].includes(c.check_code));
const ledgerLabel = (n) => (n ? labels[n] || n : "");

function payload() {
	const p = { name: d.value.name || null };
	for (const k of ["client", "packet_type", "party", "doc_party_name", "party_gstin", "place_of_supply", "reverse_charge", "document_no", "document_date", "posting_date", "narration", "document_total", "tds_section", "attachment", "po_no"]) p[k] = f[k] ?? null;
	p.items = (f.items || []).map((it) => ({ description: it.description || null, hsn_sac: it.hsn_sac || null, qty: it.qty || 1, rate: it.rate || null, taxable_value: num(it.taxable_value), gst_rate: num(it.gst_rate), cgst: num(it.cgst), sgst: num(it.sgst), igst: num(it.igst), ledger: it.ledger || null, cost_centre: it.cost_centre || null, coding_source: it.ledger ? it.coding_source || null : null, dims: dimsJson(it._dims), po_no: it.po_no || null, item_code: it.item_code || null }));
	if (isJV.value) p.lines = (f.lines || []).map((l) => ({ ledger: l.ledger || null, debit: num(l.debit), credit: num(l.credit), party: l.party || null, narration: l.narration || null, dims: dimsJson(l._dims) }));
	return p;
}
const num = (v) => (v === "" || v === null || v === undefined ? 0 : Number(v));

function hydrate(res) {
	P.value = res;
	const doc = res.doc;
	Object.assign(labels, Object.fromEntries(Object.entries(res.ledgers || {}).map(([k, v]) => [k, v.label])));
	for (const k of ["client", "packet_type", "party", "doc_party_name", "party_gstin", "place_of_supply", "reverse_charge", "document_no", "document_date", "posting_date", "narration", "document_total", "tds_section", "attachment"]) f[k] = doc[k] ?? null;
	f.items = (doc.items || []).map((it) => ({ ...it, _dims: parseDims(it.dims) }));
	if (!f.items.length && !["Payroll JV", "Journal"].includes(doc.packet_type)) f.items = [blankItem()];
	f.lines = (doc.lines || []).map((l) => ({ ...l, _dims: parseDims(l.dims) }));
	if (["Payroll JV", "Journal"].includes(doc.packet_type) && f.lines.length < 2) while (f.lines.length < 2) f.lines.push({ ledger: null, debit: 0, credit: 0, narration: "", _dims: {} });
	partyName.value = res.party?.party_name || doc.party_name || doc.doc_party_name || "";
	overrides.value = [];
	snapshot.value = JSON.stringify(payload());
}
const blankItem = () => {
	const last = (f.items || [])[f.items.length - 1];
	return { description: "", hsn_sac: "", qty: 1, rate: null, taxable_value: null, gst_rate: 18, cgst: null, sgst: null, igst: null, ledger: null, _dims: last ? { ...last._dims } : {} };
};
function parseDims(v) { try { return v ? JSON.parse(v) : {}; } catch (e) { return {}; } }
function dimsJson(o) { const c = Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v)); return Object.keys(c).length ? JSON.stringify(c) : null; }
function lineAmt(it) { if (it.qty && it.rate) it.taxable_value = Math.round(it.qty * it.rate * 100) / 100; }
const addItem = () => f.items.push(blankItem());

async function load() {
	if (isNew.value) {
		const client = route.query.client || store.client || store.boot.clients[0]?.name;
		const ptype = route.query.type || "Purchase Invoice";
		const cl = store.boot.clients.find((c) => c.name === client);
		const dimsDef = await call("client_dims", { client }).catch(() => []);
		hydrate({ doc: { client, packet_type: ptype, status: "Draft", items: [], lines: [], checks: [] }, ledgers: {}, party: null, editable: true, can_override: false, actions: [], events: [], dimensions: dimsDef, client: { client_name: cl?.client_name, erp_system: cl?.erp_system } });
		nextTick(() => partyRef.value?.focus());
	} else {
		hydrate(await call("get_packet", { name: route.params.name }));
		call("neighbours", { name: route.params.name, view, client: store.client || null }).then((n) => Object.assign(nav, n)).catch(() => {});
	}
}

const fetchParty = async (txt) => (await call("search_party", { client: f.client, txt, party_type: partyType.value })).map((p) => ({ value: p.name, label: p.party_name, sub: [p.gstin, p.tds_section && "TDS " + p.tds_section].filter(Boolean).join(" · "), gstin: p.gstin }));
const fetchLedger = async (txt) => (await call("search_ledger", { client: f.client, txt })).map((l) => ({ value: l.name, label: l.ledger_name, sub: [l.ledger_code, l.ledger_type].filter(Boolean).join(" · ") }));
function pickParty(o) { partyName.value = o?.label || ""; if (o?.gstin && !f.party_gstin) f.party_gstin = o.gstin; }
// Not in the ERP list: keep the name as on the document; the entry is blocked until it is created in the ERP
function createParty(name) { f.party = null; f.doc_party_name = name; partyName.value = name; save(true); }
async function createdInErp() {
	busy.value = "save";
	try {
		if (isNew.value || dirty.value) await save(true);
		await call("created_in_erp", { packet: d.value.name, party_name: f.doc_party_name, gstin: f.party_gstin || null });
		toast(`${partyType.value} linked. The next party list upload confirms it.`);
		await load();
	} catch (e) { toast(e.message, "err", 8000); } finally { busy.value = false; }
}
function copyNew() {
	const n = P.value.new_party;
	navigator.clipboard?.writeText([n.name, n.gstin, n.pan, n.state].filter(Boolean).join("\t"));
	toast("Copied");
}

async function save(quiet) {
	busy.value = "save";
	try {
		const p = payload();
		if (overrides.value.length) p.overrides = overrides.value;
		const res = await call("save_packet", { data: p });
		const wasNew = isNew.value;
		hydrate(res);
		if (wasNew) router.replace({ path: `/packet/${res.doc.name}`, query: { view } });
		if (!quiet) toast(res.doc.error_count ? `Saved · ${res.doc.error_count} error${res.doc.error_count > 1 ? "s" : ""} to fix` : "Saved · all checks pass", res.doc.error_count ? "warn" : "ok");
		return res;
	} catch (e) { toast(e.message, "err", 7000); throw e; } finally { busy.value = false; }
}
async function submit() {
	try {
		if (dirty.value || isNew.value) {
			const r = await save(true);
			if (r.doc.error_count) return toast(`${r.doc.error_count} error${r.doc.error_count > 1 ? "s" : ""} to fix before submitting`, "warn");
		}
		busy.value = "submit";
		await call("packet_action", { name: d.value.name, action: "submit" });
		toast("Submitted for review");
		next();
	} catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
async function approve() {
	busy.value = "approve";
	try { await call("packet_action", { name: d.value.name, action: "approve" }); toast("Approved"); next(); }
	catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
async function doReturn() {
	busy.value = "return";
	try { await call("packet_action", { name: d.value.name, action: "return", reason: reason.value }); showReturn.value = false; toast("Returned to maker"); next(); }
	catch (e) { toast(e.message, "err", 7000); } finally { busy.value = false; }
}
async function act(a) { try { hydrate(await call("packet_action", { name: d.value.name, action: a })); } catch (e) { toast(e.message, "err"); } }
async function del() {
	if (!confirm("Delete this entry? This cannot be undone.")) return;
	try { await call("packet_action", { name: d.value.name, action: "delete" }); toast("Deleted"); back(); } catch (e) { toast(e.message, "err"); }
}
function override(c) { ovr.value = c; ovrNote.value = ""; }
async function applyOverride() { overrides.value.push({ check_code: ovr.value.check_code, message: ovr.value.message, note: ovrNote.value }); ovr.value = null; await save(); }
function next() {
	if (nav.next && nav.next !== d.value.name) go(nav.next);
	else back();
}
const go = (n) => router.push({ path: `/packet/${n}`, query: { view } });
const back = () => router.push(store.boot.is_checker && view === "review" ? "/review" : { path: "/queue", query: { view: view === "review" ? "todo" : view } });

function key(e) {
	const inField = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
	if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); if (P.value?.editable) save(); }
	else if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); if (P.value?.editable) submit(); else if (P.value?.actions.includes("approve")) approve(); }
	else if (e.altKey && e.key === "ArrowRight" && nav.next) go(nav.next);
	else if (e.altKey && e.key === "ArrowLeft" && nav.prev) go(nav.prev);
	else if (!inField && !showReturn.value && P.value?.actions.includes("approve")) {
		if (e.key === "a" || e.key === "A") approve();
		if (e.key === "r" || e.key === "R") { e.preventDefault(); showReturn.value = true; nextTick(() => reasonRef.value?.focus()); }
	} else if (!inField && e.key === "Escape" && !showReturn.value && !ovr.value) back();
}
onMounted(async () => {
	window.addEventListener("keydown", key);
	call("tds_sections").then((r) => (tdsList.value = r)).catch(() => {});
	try { await load(); } catch (e) { toast(e.message, "err"); }
});
onUnmounted(() => window.removeEventListener("keydown", key));
</script>

<style scoped>
.pk { display: grid; grid-template-columns: minmax(340px, 38%) 1fr; flex: 1; min-height: 0; }
.pk.nodoc { grid-template-columns: 250px 1fr; }
.pk.nodoc .pk-drop { padding: 14px; }
.pk.nodoc .pk-drop .drop { padding: 40px 12px; }
.pk.hidedoc { grid-template-columns: 44px 1fr; }
.pk.hidedoc .pk-doc { display: none; }
.pk-show { border: none; border-right: 1px solid var(--line); background: var(--card); display: flex; flex-direction: column; align-items: center; gap: 8px; padding-top: 16px; color: var(--text-2); font-weight: 600; font-size: 11px; }
.pk-show svg { width: 18px; height: 18px; }
.pk-show span { writing-mode: vertical-rl; transform: rotate(180deg); }
.items-wrap { overflow-x: auto; }
.items { table-layout: fixed; min-width: 880px; }
.items .input, .items .select { padding: 0 7px; }
.pk-doc { border-right: 1px solid var(--line); display: flex; flex-direction: column; min-height: 0; min-width: 0; background: var(--muted); }
.pk-doc-h { display: flex; align-items: center; gap: 8px; padding: 8px 14px; background: var(--card); border-bottom: 1px solid var(--line); height: 44px; }
.pk-doc-b { flex: 1; min-height: 0; display: flex; }
.viewer { width: 100%; height: 100%; border: 0; background: #fff; }
.viewer.img { object-fit: contain; background: var(--muted); }
.pk-drop { flex: 1; padding: 22px; display: flex; flex-direction: column; justify-content: center; }
.pk-drop .drop { padding: 60px 20px; background: var(--card); }
.pk-form { display: flex; flex-direction: column; min-height: 0; min-width: 0; position: relative; }
.pk-scroll { flex: 1; overflow: auto; padding: 16px 18px; display: flex; flex-direction: column; gap: 14px; }
.pk-actions { position: absolute; z-index: 5; left: 0; right: 0; bottom: 0; background: var(--card); border-top: 1px solid var(--line); padding: 10px 18px; display: flex; align-items: center; gap: 8px; }
.banner { display: flex; gap: 12px; align-items: flex-start; padding: 14px 16px; border-radius: var(--radius-lg); }
.banner svg { width: 18px; height: 18px; flex: none; margin-top: 1px; }
.banner.violet { background: var(--amber-tint); color: var(--amber); }
.banner.green { background: var(--accent); color: var(--accent-foreground); }
.banner.navy { background: var(--blue-tint); color: var(--blue-tint-foreground); }
.checks .chk { display: flex; gap: 10px; align-items: center; padding: 9px 16px; border-top: 1px solid var(--line-2); }
.checks .chk svg { width: 16px; height: 16px; flex: none; }
.checks .chk.more { cursor: pointer; color: var(--muted-foreground); }
.newparty { display: flex; gap: 12px; align-items: flex-start; background: var(--amber-tint); color: var(--amber); border-radius: var(--radius-lg); padding: 12px 14px; font-size: 13.5px; line-height: 1.55; }
.newparty > svg { width: 16px; height: 16px; flex: none; margin-top: 3px; }
.newparty .kv { display: flex; flex-wrap: wrap; gap: 4px 18px; margin-top: 6px; color: var(--foreground); }
.checks .chk.more:hover { background: var(--row-hover); }
.chk.error { background: var(--destructive-tint); } .chk.error svg { color: var(--red); }
.chk.warning svg { color: var(--amber); }
.chk.info { color: var(--text-2); } .chk.info svg { color: var(--blue); }
.chk.ov { color: var(--subtle); } .chk.ov svg { color: var(--subtle); }
.items td { padding: 5px 6px; }
.items .input, .items .select { height: 32px; }
.items tr.rowbad td { background: var(--destructive-tint); }
.src { font-size: 10.5px; color: var(--green-d); margin-top: 2px; font-weight: 600; }
tfoot td { border-top: 1px solid var(--line); padding: 9px 12px; }
@media (max-width: 1000px) { .pk, .pk.nodoc { grid-template-columns: 1fr; grid-template-rows: auto 1fr; } .pk-doc { max-height: 280px; border-right: 0; border-bottom: 1px solid var(--line); } .pk.nodoc .pk-doc { max-height: 170px; } .pk.nodoc .pk-drop .drop { padding: 18px; } .pk.hidedoc { grid-template-columns: 1fr; } .pk-show { flex-direction: row; padding: 8px; } .pk-show span { writing-mode: initial; transform: none; } }
</style>
