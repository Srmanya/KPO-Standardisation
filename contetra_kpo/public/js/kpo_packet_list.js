frappe.listview_settings["KPO Packet"] = {
	add_fields: ["status", "is_overdue", "error_count"],
	get_indicator(doc) {
		const colour = (contetra_kpo.status_colour || {})[doc.status] || "grey";
		if (doc.is_overdue && !["Approved", "Exported"].includes(doc.status)) {
			return [__("{0} (Overdue)", [__(doc.status)]), "red", "is_overdue,=,1"];
		}
		return [__(doc.status), colour, "status,=," + doc.status];
	},
	onload(listview) {
		const run = (action, reason) => {
			const names = listview.get_checked_items(true);
			if (!names.length) return frappe.msgprint(__("Select packets first."));
			frappe
				.call("contetra_kpo.contetra_kpo.doctype.kpo_packet.kpo_packet.bulk_action", { names, action, reason })
				.then((r) => {
					const m = r.message;
					let html = `<p>${m.done.length} done.</p>`;
					if (m.failed.length) html += `<p>${m.failed.length} not done:</p><ul><li>${m.failed.join("</li><li>")}</li></ul>`;
					frappe.msgprint(html);
					listview.refresh();
				});
		};
		listview.page.add_actions_menu_item(__("Submit for Review"), () => run("submit"));
		if (contetra_kpo.is_checker()) {
			listview.page.add_actions_menu_item(__("Approve"), () => run("approve"));
			listview.page.add_actions_menu_item(__("Return to Maker"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }, (v) =>
					run("return", v.reason)
				)
			);
		}
	},
};
