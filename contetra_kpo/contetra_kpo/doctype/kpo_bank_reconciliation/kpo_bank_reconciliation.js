frappe.ui.form.on("KPO Bank Reconciliation", {
	setup(frm) {
		frm.set_query("bank_ledger", () => ({ filters: { client: frm.doc.client, ledger_type: "Bank" } }));
	},
	refresh(frm) {
		contetra_kpo.review_buttons(frm);
		if (frm.is_new() || ["Ready for Review", "Approved"].includes(frm.doc.status)) return;
		frm.add_custom_button(__("Load Files and Match"), () =>
			frm.call("load_and_match").then((r) => {
				frappe.show_alert(
					__("{0} matched, {1} bank and {2} book items open", [r.message.matched, r.message.bank_open, r.message.book_open])
				);
				frm.reload_doc();
			})
		).addClass("btn-primary");
		if (frm.doc.bank_lines && frm.doc.bank_lines.length) {
			frm.add_custom_button(__("Rematch"), () => frm.call("rematch").then(() => frm.reload_doc()));
			if (frm.doc.unmatched_bank_count) {
				frm.add_custom_button(__("Create Journal Packets for Bank Only Items"), () =>
					frm.call("create_packets").then((r) => {
						frappe.msgprint(__("{0} draft Journal packets created.", [(r.message || []).length]));
						frm.reload_doc();
					})
				);
			}
		}
		if (frm.doc.bank_lines && frm.doc.bank_lines.length) {
			const ok = Math.abs(frm.doc.difference || 0) < 1;
			frm.dashboard.set_headline(
				ok
					? `<span class="text-success">${__("Reconciled: no unexplained difference.")}</span>`
					: `<span class="text-danger">${__("Unexplained difference: {0}", [format_currency(frm.doc.difference)])}</span>`
			);
		}
	},
});
