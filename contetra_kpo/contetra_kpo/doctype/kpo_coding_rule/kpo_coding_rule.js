frappe.ui.form.on("KPO Coding Rule", {
	setup(frm) {
		["ledger", "party"].forEach((f) => frm.set_query(f, () => ({ filters: { client: frm.doc.client } })));
	},
});
