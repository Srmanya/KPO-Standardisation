// Shared helpers for Contetra KPO forms
frappe.provide("contetra_kpo");

contetra_kpo.client_filter = function (frm, fields, child_tables) {
	// Restrict every Link to ledgers / parties of the selected client
	(fields || []).forEach(([fieldname, doctype]) => {
		frm.set_query(fieldname, () => ({ filters: { client: frm.doc.client } }));
	});
	(child_tables || []).forEach(([table, fieldname]) => {
		frm.set_query(fieldname, table, () => ({ filters: { client: frm.doc.client } }));
	});
};

contetra_kpo.has_role = (...roles) => roles.some((r) => frappe.user.has_role(r));
contetra_kpo.is_checker = () => contetra_kpo.has_role("Project Owner", "Vertical Head", "System Manager");

contetra_kpo.status_colour = {
	Draft: "grey",
	Exceptions: "red",
	Checked: "blue",
	"Ready for Review": "orange",
	Returned: "purple",
	Approved: "green",
	Exported: "darkgrey",
	Reconciled: "blue",
	Generated: "green",
	"Uploaded to ERP": "darkgrey",
};

// Team members (makers, checkers, leads) work only in the KPO Workbench.
// Anyone without an admin role who lands on the Frappe desk is sent to /kpo.
(function () {
	const ADMIN = ["System Manager", "KPO Admin", "Administrator"];
	const KPO = ["Junior Accountant", "Project Owner", "Vertical Head"];
	const roles = (frappe.boot && frappe.boot.user && frappe.boot.user.roles) || frappe.user_roles || [];
	const isAdmin = roles.some((r) => ADMIN.includes(r));
	const isKpo = roles.some((r) => KPO.includes(r));
	if (isKpo && !isAdmin && /^\/(app|desk)(\/|$)/.test(window.location.pathname)) {
		window.location.replace("/kpo");
	}
})();
