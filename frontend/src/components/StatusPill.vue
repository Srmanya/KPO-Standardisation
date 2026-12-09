<template><span class="pill" :class="tone">{{ status }}</span></template>
<script setup>
import { computed } from "vue";
const props = defineProps({ status: String });
const MAP = {
	Draft: "grey", Exceptions: "red", Checked: "blue", "Ready for Review": "navy", Returned: "amber",
	Approved: "green", Exported: "grey", Reconciled: "blue", Generated: "green", "Uploaded to ERP": "grey",
	Matched: "green", Mismatch: "red", "Probable Match": "amber", "Missing in 2B": "violet", "Missing in Books": "red",
	Unmatched: "red", Probable: "amber", "Processed": "green", "Processed with Errors": "amber",
};
const tone = computed(() => MAP[props.status] || "grey");
</script>
