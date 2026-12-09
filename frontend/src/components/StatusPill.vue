<template><span class="pill" :class="tone">{{ label }}</span></template>
<script setup>
import { computed } from "vue";
import { store } from "../store";
const props = defineProps({ status: String, kind: { type: String, default: "" } });
const MAP = {
	Draft: "grey", Exceptions: "red", Checked: "blue", "Ready for Review": "navy", Returned: "amber",
	Approved: "green", Exported: "grey", Reconciled: "blue", Generated: "green", "Uploaded to ERP": "grey",
	Matched: "green", Mismatch: "red", "Probable Match": "amber", "Missing in 2B": "violet", "Missing in Books": "red",
	Unmatched: "red", Probable: "amber", "Processed": "green", "Processed with Errors": "amber",
	"Uploaded to Bank": "navy", Paid: "green", "Partly Paid": "amber", Cancelled: "grey", Proposed: "grey", Failed: "red",
	"Needs Keying": "amber", Created: "green", Duplicate: "grey", New: "grey", Processing: "blue",
};
// Makers see four plain words for entry statuses
const SIMPLE = { Draft: "To do", Checked: "To do", Exceptions: "Needs fixing", Returned: "Needs fixing", "Ready for Review": "With checker", Approved: "Done", Exported: "Done" };
const SIMPLE_TONE = { "To do": "blue", "Needs fixing": "red", "With checker": "navy", Done: "green" };
const simple = computed(() => store.boot?.simple_status && props.kind !== "batch" && SIMPLE[props.status]);
const label = computed(() => simple.value || props.status);
const tone = computed(() => (simple.value ? SIMPLE_TONE[simple.value] : MAP[props.status] || "grey"));
</script>
