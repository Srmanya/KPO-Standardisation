frappe.ui.form.on("KPO GST Reconciliation", {
	refresh(frm) {
		contetra_kpo.review_buttons(frm);
		if (frm.is_new() || ["Ready for Review", "Approved"].includes(frm.doc.status)) return;
		frm.add_custom_button(__("Run Reconciliation"), () =>
			frm.call("run_reconciliation").then((r) => {
				const m = r.message;
				frappe.show_alert(
					__("Matched {0}, mismatch {1}, missing in 2B {2}, missing in books {3}", [m.matched, m.mismatch, m.missing_in_2b, m.missing_in_books])
				);
				frm.reload_doc();
			})
		).addClass("btn-primary");
	},
});
