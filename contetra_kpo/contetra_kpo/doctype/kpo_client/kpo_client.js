frappe.ui.form.on("KPO Client", {
	setup(frm) {
		frm.fields
			.filter((f) => f.df.fieldtype === "Link" && f.df.options === "KPO Ledger")
			.forEach((f) => frm.set_query(f.df.fieldname, () => ({ filters: { client: frm.doc.name } })));
		["project_owner", "vertical_head"].forEach((f) =>
			frm.set_query(f, () => ({ query: "frappe.core.doctype.user.user.user_query", filters: { ignore_user_type: 1 } }))
		);
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const go = (dt) => frappe.set_route("List", dt, { client: frm.doc.name });
		frm.add_custom_button(__("Ledgers"), () => go("KPO Ledger"), __("Playbook"));
		frm.add_custom_button(__("Parties"), () => go("KPO Party"), __("Playbook"));
		frm.add_custom_button(__("Coding Rules"), () => go("KPO Coding Rule"), __("Playbook"));
		frm.add_custom_button(__("Packets"), () => go("KPO Packet"), __("Work"));
		frm.add_custom_button(__("Control Tower"), () => frappe.set_route("kpo-control-tower", { client: frm.doc.name }), __("Work"));
	},
});
