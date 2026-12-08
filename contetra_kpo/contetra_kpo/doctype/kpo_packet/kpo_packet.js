frappe.ui.form.on("KPO Packet", {
	setup(frm) {
		contetra_kpo.client_filter(
			frm,
			[["party"]],
			[["items", "ledger"], ["lines", "ledger"], ["lines", "party"]]
		);
	},

	refresh(frm) {
		const s = frm.doc.status;
		const colour = contetra_kpo.status_colour[s] || "grey";
		frm.page.set_indicator(__(s), colour);

		if (["Ready for Review", "Approved", "Exported"].includes(s)) {
			frm.disable_form();
		}

		if (frm.doc.error_count) {
			frm.dashboard.set_headline(
				`<span class="text-danger">${frm.doc.error_count} open error(s). See the Checks section.</span>`
			);
		} else if (s === "Checked") {
			frm.dashboard.set_headline(`<span class="text-success">All checks passed. Ready to submit for review.</span>`);
		}
		if (s === "Returned" && frm.doc.return_reason) {
			frm.dashboard.add_comment(__("Returned by checker: {0}", [frm.doc.return_reason]), "orange", true);
		}

		if (!frm.is_new() && ["Draft", "Exceptions", "Checked", "Returned"].includes(s)) {
			frm.add_custom_button(__("Run Checks"), () => frm.save());
			frm.add_custom_button(__("Submit for Review"), () =>
				frm.call("submit_for_review").then(() => frm.reload_doc())
			).addClass("btn-primary");
		}

		if (s === "Ready for Review" && contetra_kpo.is_checker() && frm.doc.maker !== frappe.session.user) {
			frm.add_custom_button(__("Approve"), () =>
				frm.call("approve").then(() => frm.reload_doc())
			).addClass("btn-primary");
			frm.add_custom_button(__("Return to Maker"), () => {
				frappe.prompt(
					{ fieldname: "reason", fieldtype: "Small Text", label: __("What needs fixing?"), reqd: 1 },
					(v) => frm.call("return_to_maker", { reason: v.reason }).then(() => frm.reload_doc()),
					__("Return to Maker")
				);
			});
		}

		if (!frm.is_new() && frm.doc.attachment && !(frm.doc.items || []).length && ["Draft", "Exceptions"].includes(s)) {
			frappe.db.get_single_value("KPO AI Settings", "enabled").then((on) => {
				if (on) frm.add_custom_button(__("AI: Read Document"), () =>
					frappe.call("contetra_kpo.kpo.ai.extract_packet", { packet: frm.doc.name }).then(() => frm.reload_doc())
				);
			});
		}

		if (s === "Approved" && contetra_kpo.has_role("Vertical Head", "System Manager")) {
			frm.add_custom_button(__("Reopen"), () => frm.call("reopen").then(() => frm.reload_doc()));
		}
	},

	client(frm) {
		frm.set_value("party", null);
	},
});

frappe.ui.form.on("KPO Packet Item", {
	qty: (frm, cdt, cdn) => compute_line(frm, cdt, cdn),
	rate: (frm, cdt, cdn) => compute_line(frm, cdt, cdn),
});

function compute_line(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (row.qty && row.rate) {
		frappe.model.set_value(cdt, cdn, "taxable_value", flt(row.qty * row.rate, 2));
	}
}
