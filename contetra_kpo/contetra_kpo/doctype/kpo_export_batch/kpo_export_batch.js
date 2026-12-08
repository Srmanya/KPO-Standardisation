frappe.ui.form.on("KPO Export Batch", {
	setup(frm) {
		frm.set_query("template", () => ({
			filters: [["KPO Export Template", "packet_type", "in", ["All Packet Types", frm.doc.packet_type]]],
		}));
	},
	refresh(frm) {
		frm.page.set_indicator(__(frm.doc.status), contetra_kpo.status_colour[frm.doc.status] || "grey");
		if (frm.is_new()) return;
		if (frm.doc.status === "Draft") {
			frm.add_custom_button(__("Generate Import File"), () =>
				frm.call("generate").then((r) => {
					frm.reload_doc().then(() => r.message && window.open(r.message));
				})
			).addClass("btn-primary");
		}
		if (frm.doc.status === "Generated") {
			frm.add_custom_button(__("Download File"), () => window.open(frm.doc.export_file));
			frm.add_custom_button(__("Mark Uploaded to ERP"), () =>
				frappe.prompt(
					{ fieldname: "erp_reference", fieldtype: "Data", label: __("ERP import / voucher reference") },
					(v) => frm.call("mark_uploaded", v).then(() => frm.reload_doc())
				)
			).addClass("btn-primary");
			if (contetra_kpo.has_role("Vertical Head", "System Manager")) {
				frm.add_custom_button(__("Cancel Batch"), () =>
					frappe.confirm(__("Release these packets back to Approved?"), () =>
						frm.call("cancel_batch").then(() => frm.reload_doc())
					)
				);
			}
		}
	},
});
