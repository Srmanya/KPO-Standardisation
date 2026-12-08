frappe.pages["kpo-control-tower"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("KPO Control Tower"), single_column: true });
	wrapper.tower = new KPOControlTower(page);
};

frappe.pages["kpo-control-tower"].on_page_show = function (wrapper) {
	if (frappe.route_options && frappe.route_options.client && wrapper.tower) {
		wrapper.tower.client.set_value(frappe.route_options.client);
		frappe.route_options = null;
	}
	wrapper.tower && wrapper.tower.refresh();
};

class KPOControlTower {
	constructor(page) {
		this.page = page;
		this.client = page.add_field({ fieldname: "client", label: __("Client"), fieldtype: "Link", options: "KPO Client", change: () => this.refresh() });
		this.from = page.add_field({ fieldname: "from_date", label: __("Received From"), fieldtype: "Date", change: () => this.refresh() });
		this.to = page.add_field({ fieldname: "to_date", label: __("Received To"), fieldtype: "Date", change: () => this.refresh() });
		page.set_primary_action(__("Refresh"), () => this.refresh(), "refresh");
		page.add_inner_button(__("New Packet"), () => frappe.new_doc("KPO Packet", { client: this.client.get_value() }));
		page.add_inner_button(__("Bulk Upload"), () => frappe.new_doc("KPO Bulk Upload", { client: this.client.get_value() }));
		page.add_inner_button(__("Export Batch"), () => frappe.new_doc("KPO Export Batch", { client: this.client.get_value() }));
		this.$body = $('<div class="kpo-tower"></div>').appendTo(page.main);
		$(`<style>
			.kpo-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px;margin:12px 0}
			.kpo-card{border:1px solid var(--border-color);border-radius:8px;padding:12px;background:var(--card-bg);cursor:pointer}
			.kpo-card .v{font-size:26px;font-weight:600}.kpo-card .l{color:var(--text-muted);font-size:12px}
			.kpo-card.red .v{color:var(--red-500)}.kpo-card.green .v{color:var(--green-600)}.kpo-card.orange .v{color:var(--orange-500)}
			.kpo-grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
			.kpo-tower h5{margin-top:18px}
			.kpo-tower table{font-size:12px}
		</style>`).appendTo(this.$body);
		this.$content = $("<div></div>").appendTo(this.$body);
	}

	refresh() {
		frappe
			.call("contetra_kpo.kpo.dashboard.get_control_tower", {
				client: this.client.get_value(),
				from_date: this.from.get_value(),
				to_date: this.to.get_value(),
			})
			.then((r) => this.render(r.message));
	}

	go(filters) {
		const client = this.client.get_value();
		if (client) filters.client = client;
		frappe.set_route("List", "KPO Packet", filters);
	}

	render(d) {
		const c = d.cards;
		const pct = (v) => (v === null || v === undefined ? "–" : v + "%");
		const card = (label, value, colour, filters) =>
			`<div class="kpo-card ${colour || ""}" data-f='${JSON.stringify(filters || {})}'><div class="v">${value ?? "–"}</div><div class="l">${label}</div></div>`;
		const esc = frappe.utils.escape_html;
		const table = (cols, rows) =>
			`<table class="table table-bordered table-sm"><thead><tr>${cols.map((x) => `<th>${x[1]}</th>`).join("")}</tr></thead><tbody>${
				rows.length
					? rows.map((r) => `<tr>${cols.map((x) => `<td>${x[2] ? x[2](r) : esc(String(r[x[0]] ?? ""))}</td>`).join("")}</tr>`).join("")
					: `<tr><td colspan="${cols.length}" class="text-muted">${__("Nothing here")}</td></tr>`
			}</tbody></table>`;

		let ai = "";
		if (d.ai) {
			ai = card(
				__("AI spend this month (₹)"),
				d.ai.enabled ? `${format_number(d.ai.spend, null, 0)} / ${format_number(d.ai.cap, null, 0)}` : __("Off"),
				d.ai.enabled && d.ai.spend >= d.ai.cap * 0.8 ? "red" : ""
			);
		}

		const html = `
			<div class="kpo-cards">
				${card(__("Open packets"), c.open, "", { status: ["in", ["Draft", "Exceptions", "Checked", "Ready for Review", "Returned"]] })}
				${card(__("Overdue vs SLA"), c.overdue, c.overdue ? "red" : "green", { is_overdue: 1 })}
				${card(__("Exceptions"), c.exceptions, c.exceptions ? "orange" : "", { status: "Exceptions" })}
				${card(__("Awaiting review"), c.awaiting_review, "", { status: "Ready for Review" })}
				${card(__("Returned to maker"), c.returned, "", { status: "Returned" })}
				${card(__("Approved, not exported"), c.approved_not_exported, "", { status: "Approved" })}
				${card(__("First time right"), pct(c.first_time_right_pct), "green")}
				${card(__("SLA met"), pct(c.sla_met_pct), "green")}
				${card(__("Avg turnaround (hrs)"), c.avg_turnaround_hours)}
				${ai}
			</div>
			<div class="kpo-grid2">
				<div><h5>${__("By client")}</h5>${table(
					[["client", __("Client"), (r) => `<a href="/app/kpo-client/${encodeURIComponent(r.client)}">${esc(r.client)}</a>`],
					 ["open", __("Open")], ["exceptions", __("Exceptions")], ["review", __("In review")], ["overdue", __("Overdue")],
					 ["approved", __("To export")], ["exported", __("Exported")]],
					d.by_client)}</div>
				<div><h5>${__("By person (maker)")}</h5>${table(
					[["user", __("User")], ["prepared", __("Prepared")], ["approved", __("Approved")], ["returned", __("Returned")],
					 ["ftr_pct", __("First time right"), (r) => pct(r.ftr_pct)], ["open", __("Open")]],
					d.by_maker)}</div>
			</div>
			<div class="kpo-grid2">
				<div><h5>${__("Open work ageing")}</h5>${table([["k", __("Age")], ["v", __("Packets")]],
					Object.entries(d.ageing).map(([k, v]) => ({ k, v })))}</div>
				<div><h5>${__("By process")}</h5>${table([["packet_type", __("Packet type")], ["total", __("Total")], ["open", __("Open")]], d.by_type)}</div>
			</div>
			<h5>${__("Overdue packets")}</h5>
			${table([["name", __("Packet"), (r) => `<a href="/app/kpo-packet/${r.name}">${r.name}</a>`], ["client", __("Client")],
				["packet_type", __("Type")], ["status", __("Status")], ["sla_due", __("SLA due"), (r) => frappe.datetime.str_to_user(r.sla_due)]], d.overdue)}
			<h5>${__("Reconciliations in progress")}</h5>
			${table([["name", __("Document"), (r) => `<a href="/app/${frappe.router.slug(r.doctype)}/${r.name}">${r.name}</a>`],
				["doctype", __("Type"), (r) => r.doctype.replace("KPO ", "")], ["client", __("Client")], ["status", __("Status")],
				["sla_due", __("SLA due"), (r) => (r.sla_due ? frappe.datetime.str_to_user(r.sla_due) : "") + (r.overdue ? ' <span class="text-danger">overdue</span>' : "")]],
				d.recon)}
		`;
		this.$content.html(html);
		this.$content.find(".kpo-card[data-f]").on("click", (e) => {
			const f = JSON.parse($(e.currentTarget).attr("data-f") || "{}");
			if (Object.keys(f).length) this.go(f);
		});
	}
}
