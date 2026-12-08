frappe.ui.form.on("KPO Party", {
	setup(frm) {
		["party_ledger", "default_ledger"].forEach((f) =>
			frm.set_query(f, () => ({ filters: { client: frm.doc.client } }))
		);
	},
});
