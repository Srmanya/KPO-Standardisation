frappe.ui.form.on("KPO Bulk Upload", {
	refresh(frm) {
		frm.add_custom_button(__("Download Standard Format"), () =>
			window.open("/api/method/contetra_kpo.kpo.bulk_upload.download_format")
		);
		if (!frm.is_new() && frm.doc.status === "Draft") {
			frm.add_custom_button(__("Process File"), () =>
				frm.call("process").then((r) => {
					frappe.show_alert(__("{0} packets created", [(r.message || []).length]));
					frm.reload_doc();
				})
			).addClass("btn-primary");
		}
		if (frm.doc.created_count) {
			frm.add_custom_button(__("View Packets"), () =>
				frappe.set_route("List", "KPO Packet", { client: frm.doc.client, source: "Bulk Upload" })
			);
		}
	},
});
