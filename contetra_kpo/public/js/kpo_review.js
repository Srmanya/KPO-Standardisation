// Review buttons shared by the reconciliation forms
frappe.provide("contetra_kpo");

contetra_kpo.review_buttons = function (frm) {
	const s = frm.doc.status;
	frm.page.set_indicator(__(s), contetra_kpo.status_colour[s] || "grey");
	if (["Ready for Review", "Approved"].includes(s)) frm.disable_form();
	if (s === "Returned" && frm.doc.return_reason) {
		frm.dashboard.add_comment(__("Returned by checker: {0}", [frm.doc.return_reason]), "orange", true);
	}
	if (["Reconciled", "Returned"].includes(s)) {
		frm.add_custom_button(__("Submit for Review"), () =>
			frm.call("submit_for_review").then(() => frm.reload_doc())
		);
	}
	if (s === "Ready for Review" && contetra_kpo.is_checker() && frm.doc.maker !== frappe.session.user) {
		frm.add_custom_button(__("Approve"), () => frm.call("approve").then(() => frm.reload_doc())).addClass(
			"btn-primary"
		);
		frm.add_custom_button(__("Return to Maker"), () =>
			frappe.prompt(
				{ fieldname: "reason", fieldtype: "Small Text", label: __("What needs fixing?"), reqd: 1 },
				(v) => frm.call("return_to_maker", { reason: v.reason }).then(() => frm.reload_doc())
			)
		);
	}
};
