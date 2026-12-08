frappe.ui.form.on("KPO Export Template", {
	refresh(frm) {
		frm.add_custom_button(__("Open Template Designer"), () =>
			frappe.set_route("kpo-template-designer", { template: frm.doc.name || "" })
		).addClass("btn-primary");
	},
});
