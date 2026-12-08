// Drag and drop designer for ERP import templates.
// Left: Contetra standard fields. Right: the client ERP's columns, in order.
frappe.pages["kpo-template-designer"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Template Designer"), single_column: true });
	wrapper.designer = new KPOTemplateDesigner(page, wrapper);
};

frappe.pages["kpo-template-designer"].on_page_show = function (wrapper) {
	const t = frappe.route_options && frappe.route_options.template;
	if (t && wrapper.designer) {
		frappe.route_options = null;
		wrapper.designer.load(t);
	}
};

class KPOTemplateDesigner {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.columns = [];
		this.catalogue = {};
		this.template = null;
		this.make_style();
		this.make_layout();
		this.make_controls();
		this.page.set_primary_action(__("Save"), () => this.save(), "save");
		this.page.add_inner_button(__("Preview"), () => this.preview());
		this.page.add_inner_button(__("New Template"), () => this.new_template());
		this.page.add_inner_button(__("Add All Fields"), () => this.add_all());
		this.page.add_inner_button(__("Clear Columns"), () => {
			this.columns = [];
			this.render_columns();
		});
		frappe
			.call("contetra_kpo.contetra_kpo.doctype.kpo_export_template.kpo_export_template.get_designer_data")
			.then((r) => {
				this.catalogue = r.message.catalogue;
				this.can_write = r.message.can_write;
				const t = frappe.route_options && frappe.route_options.template;
				frappe.route_options = null;
				if (t) this.load(t);
				else this.render_palette();
			});
	}

	make_style() {
		if (document.getElementById("kpo-designer-style")) return;
		const css = `
		.kpo-d-wrap{display:flex;gap:16px;align-items:flex-start;margin-top:12px}
		.kpo-d-pal{width:300px;flex:none;border:1px solid var(--border-color);border-radius:8px;padding:10px;max-height:70vh;overflow:auto;background:var(--fg-color)}
		.kpo-d-cols{flex:1;border:2px dashed var(--border-color);border-radius:8px;padding:10px;min-height:300px;background:var(--subtle-fg)}
		.kpo-d-cols.over{border-color:var(--primary)}
		.kpo-d-group{font-weight:600;font-size:11px;text-transform:uppercase;color:var(--text-muted);margin:10px 0 6px}
		.kpo-d-chip{display:block;padding:6px 10px;margin:4px 0;border:1px solid var(--border-color);border-radius:6px;cursor:grab;background:var(--card-bg);font-size:12px}
		.kpo-d-chip:hover{border-color:var(--primary)}
		.kpo-d-chip .k{float:right;color:var(--text-muted);font-size:10px}
		.kpo-d-chip.special{border-style:dashed}
		.kpo-d-col{display:flex;gap:8px;align-items:center;padding:6px 8px;margin:4px 0;border:1px solid var(--border-color);border-radius:6px;background:var(--card-bg)}
		.kpo-d-col.dragging{opacity:.4}
		.kpo-d-col .h{cursor:grab;color:var(--text-muted);font-size:14px;padding:0 4px}
		.kpo-d-col .n{width:26px;color:var(--text-muted);font-size:11px;text-align:right}
		.kpo-d-col input,.kpo-d-col select{height:28px;font-size:12px}
		.kpo-d-col .hdr{flex:2}.kpo-d-col .fx{flex:1.3}.kpo-d-col .tr{width:130px}
		.kpo-d-col .src{flex:1.6;font-size:11px;color:var(--text-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
		.kpo-d-col .x{cursor:pointer;color:var(--red-500);padding:0 6px;font-size:16px}
		.kpo-d-ph{height:4px;background:var(--primary);border-radius:2px;margin:2px 0}
		.kpo-d-empty{color:var(--text-muted);text-align:center;padding:60px 0}
		.kpo-d-settings{display:grid;grid-template-columns:repeat(4,1fr);gap:0 16px}
		.kpo-d-prev{margin-top:16px;overflow:auto;max-height:45vh}
		.kpo-d-prev table{font-size:12px}
		`;
		$(`<style id="kpo-designer-style">${css}</style>`).appendTo("head");
	}

	make_layout() {
		this.$body = $(`
			<div>
				<div class="kpo-d-settings"></div>
				<div class="kpo-d-wrap">
					<div class="kpo-d-pal">
						<input type="text" class="form-control input-sm kpo-d-search" placeholder="${__("Search fields")}">
						<div class="kpo-d-pal-list"></div>
					</div>
					<div class="kpo-d-cols"></div>
				</div>
				<div class="kpo-d-prev"></div>
			</div>`).appendTo(this.page.main);
		this.$settings = this.$body.find(".kpo-d-settings");
		this.$palette = this.$body.find(".kpo-d-pal-list");
		this.$cols = this.$body.find(".kpo-d-cols");
		this.$preview = this.$body.find(".kpo-d-prev");
		this.$body.find(".kpo-d-search").on("input", (e) => this.render_palette(e.target.value));
		this.bind_drop_zone();
	}

	make_controls() {
		const defs = [
			{ fieldname: "template", label: __("Template"), fieldtype: "Link", options: "KPO Export Template",
				change: () => { const v = this.c.template.get_value(); if (v && v !== (this.template && this.template.name)) this.load(v); } },
			{ fieldname: "erp_system", label: __("ERP"), fieldtype: "Select",
				options: ["", "Tally Prime", "Zoho Books", "ERPNext", "Business Central", "SAP", "NetSuite", "Other"] },
			{ fieldname: "client", label: __("Client (optional)"), fieldtype: "Link", options: "KPO Client" },
			{ fieldname: "packet_type", label: __("Applies To"), fieldtype: "Select",
				options: ["All Packet Types", "Purchase Invoice", "Sales Invoice", "Debit Note", "Credit Note", "Expense Claim", "Payroll JV", "Journal"], default: "All Packet Types" },
			{ fieldname: "row_level", label: __("One Row Per"), fieldtype: "Select", options: ["Journal Line", "Item", "Document"],
				default: "Journal Line", change: () => this.on_row_level() },
			{ fieldname: "file_format", label: __("File Format"), fieldtype: "Select", options: ["xlsx", "csv"], default: "xlsx" },
			{ fieldname: "date_format", label: __("Date Format"), fieldtype: "Select",
				options: ["dd-mm-yyyy", "dd/mm/yyyy", "yyyy-mm-dd", "mm/dd/yyyy", "dd-mmm-yyyy"], default: "dd-mm-yyyy" },
			{ fieldname: "include_header", label: __("Include Header Row"), fieldtype: "Check", default: 1 },
		];
		this.c = {};
		defs.forEach((df) => {
			const $w = $("<div>").appendTo(this.$settings);
			this.c[df.fieldname] = frappe.ui.form.make_control({ df, parent: $w, render_input: true });
			if (df.default !== undefined) this.c[df.fieldname].set_value(df.default);
		});
	}

	settings() {
		const s = {};
		["erp_system", "client", "packet_type", "row_level", "file_format", "date_format", "include_header"].forEach(
			(k) => (s[k] = this.c[k].get_value())
		);
		s.include_header = s.include_header ? 1 : 0;
		return s;
	}

	row_level() {
		return this.c.row_level.get_value() || "Journal Line";
	}

	field_meta(key) {
		for (const lvl of Object.keys(this.catalogue)) {
			const f = (this.catalogue[lvl] || []).find((x) => x.key === key);
			if (f) return f;
		}
		return { key, label: key, level: "?" };
	}

	allowed_keys() {
		return new Set((this.catalogue[this.row_level()] || []).map((f) => f.key));
	}

	// ------------------------------------------------------------ palette
	render_palette(filter) {
		filter = (filter || "").toLowerCase();
		const fields = this.catalogue[this.row_level()] || [];
		const groups = {};
		fields.forEach((f) => {
			if (filter && !f.label.toLowerCase().includes(filter) && !f.key.includes(filter)) return;
			(groups[f.level] = groups[f.level] || []).push(f);
		});
		this.$palette.empty();
		const order = ["Any", "Document", "Item", "Journal Line"];
		order.forEach((lvl) => {
			if (!groups[lvl]) return;
			const title = lvl === "Any" ? __("Special") : __("{0} fields", [__(lvl)]);
			this.$palette.append(`<div class="kpo-d-group">${title}</div>`);
			groups[lvl].forEach((f) => {
				const $chip = $(`<div class="kpo-d-chip ${lvl === "Any" ? "special" : ""}" draggable="true">
					${frappe.utils.escape_html(f.label)}<span class="k">${f.kind}</span></div>`);
				$chip.on("dragstart", (e) => {
					e.originalEvent.dataTransfer.setData("text/plain", JSON.stringify({ type: "new", key: f.key }));
					e.originalEvent.dataTransfer.effectAllowed = "copy";
				});
				$chip.on("dblclick", () => this.insert_field(f.key, this.columns.length));
				$chip.attr("title", __("Drag to the columns area, or double click to add at the end"));
				this.$palette.append($chip);
			});
		});
	}

	// ------------------------------------------------------------ columns
	render_columns() {
		this.$cols.empty();
		if (!this.columns.length) {
			this.$cols.append(`<div class="kpo-d-empty">${__("Drag fields here in the order the client ERP import expects")}</div>`);
			return;
		}
		this.columns.forEach((c, i) => {
			const meta = this.field_meta(c.source_field);
			const fixed = c.source_field === "__fixed__";
			const $row = $(`
				<div class="kpo-d-col" draggable="true" data-idx="${i}">
					<span class="h" title="${__("Drag to reorder")}">⋮⋮</span>
					<span class="n">${i + 1}</span>
					<input class="form-control hdr" placeholder="${__("Column header in ERP")}">
					<span class="src" title="${frappe.utils.escape_html(meta.label)}">← ${frappe.utils.escape_html(meta.label)}</span>
					${fixed ? `<input class="form-control fx" placeholder="${__("Fixed value")}">` : ""}
					<select class="form-control tr">
						<option value="">${__("No change")}</option>
						<option>Uppercase</option><option>Absolute Value</option><option>Negate</option>
					</select>
					<span class="x" title="${__("Remove")}">×</span>
				</div>`);
			$row.find(".hdr").val(c.column_header).on("input", (e) => (c.column_header = e.target.value));
			$row.find(".fx").val(c.fixed_value || "").on("input", (e) => (c.fixed_value = e.target.value));
			$row.find(".tr").val(c.transform || "").on("change", (e) => (c.transform = e.target.value));
			$row.find(".x").on("click", () => {
				this.columns.splice(i, 1);
				this.render_columns();
			});
			$row.on("dragstart", (e) => {
				if ($(e.target).is("input,select")) return;
				e.originalEvent.dataTransfer.setData("text/plain", JSON.stringify({ type: "move", index: i }));
				e.originalEvent.dataTransfer.effectAllowed = "move";
				$row.addClass("dragging");
			});
			$row.on("dragend", () => $row.removeClass("dragging"));
			this.$cols.append($row);
		});
	}

	drop_index(clientY) {
		const rows = this.$cols.find(".kpo-d-col").toArray();
		for (let i = 0; i < rows.length; i++) {
			const r = rows[i].getBoundingClientRect();
			if (clientY < r.top + r.height / 2) return i;
		}
		return rows.length;
	}

	bind_drop_zone() {
		const zone = this.$cols;
		zone.on("dragover", (e) => {
			e.preventDefault();
			zone.addClass("over");
			const idx = this.drop_index(e.originalEvent.clientY);
			zone.find(".kpo-d-ph").remove();
			const rows = zone.find(".kpo-d-col");
			const $ph = $('<div class="kpo-d-ph"></div>');
			if (idx < rows.length) $ph.insertBefore(rows.eq(idx));
			else zone.append($ph);
		});
		zone.on("dragleave", (e) => {
			if (!zone[0].contains(e.originalEvent.relatedTarget)) {
				zone.removeClass("over");
				zone.find(".kpo-d-ph").remove();
			}
		});
		zone.on("drop", (e) => {
			e.preventDefault();
			zone.removeClass("over");
			zone.find(".kpo-d-ph").remove();
			let data;
			try {
				data = JSON.parse(e.originalEvent.dataTransfer.getData("text/plain"));
			} catch (err) {
				return;
			}
			const idx = this.drop_index(e.originalEvent.clientY);
			if (data.type === "new") this.insert_field(data.key, idx);
			if (data.type === "move") {
				const [moved] = this.columns.splice(data.index, 1);
				this.columns.splice(data.index < idx ? idx - 1 : idx, 0, moved);
				this.render_columns();
			}
		});
	}

	insert_field(key, idx) {
		const meta = this.field_meta(key);
		const header = key === "__fixed__" ? __("Fixed Column") : key === "__blank__" ? __("Blank") : meta.label;
		this.columns.splice(idx, 0, { source_field: key, column_header: header, fixed_value: "", transform: "" });
		this.render_columns();
	}

	add_all() {
		const used = new Set(this.columns.map((c) => c.source_field));
		(this.catalogue[this.row_level()] || [])
			.filter((f) => f.level !== "Any" && !used.has(f.key))
			.forEach((f) => this.columns.push({ source_field: f.key, column_header: f.label, fixed_value: "", transform: "" }));
		this.render_columns();
	}

	on_row_level() {
		const allowed = this.allowed_keys();
		const dropped = this.columns.filter((c) => !allowed.has(c.source_field));
		if (dropped.length) {
			this.columns = this.columns.filter((c) => allowed.has(c.source_field));
			frappe.show_alert({
				message: __("{0} column(s) removed: not available at this row level", [dropped.length]),
				indicator: "orange",
			});
		}
		this.render_palette();
		this.render_columns();
	}

	// ------------------------------------------------------------ load / save
	load(name) {
		frappe
			.call("contetra_kpo.contetra_kpo.doctype.kpo_export_template.kpo_export_template.get_designer_data", { template: name })
			.then((r) => {
				this.catalogue = r.message.catalogue;
				const t = r.message.template;
				this.template = t;
				this.c.template.set_value(t.name);
				["erp_system", "client", "packet_type", "row_level", "file_format", "date_format", "include_header"].forEach((k) =>
					this.c[k].set_value(t[k])
				);
				this.columns = (t.fields || []).map((f) => ({
					source_field: f.source_field,
					column_header: f.column_header,
					fixed_value: f.fixed_value,
					transform: f.transform,
				}));
				this.page.set_title(__("Template Designer: {0}", [t.name]));
				this.render_palette();
				this.render_columns();
				this.$preview.empty();
			});
	}

	new_template() {
		frappe.prompt(
			{ fieldname: "name", fieldtype: "Data", label: __("Template name, e.g. ACME Tally Purchase"), reqd: 1 },
			(v) => {
				this.template = { name: v.name, __new: 1 };
				this.columns = [];
				this.c.template.set_value("");
				this.page.set_title(__("Template Designer: {0} (new)", [v.name]));
				this.render_palette();
				this.render_columns();
			}
		);
	}

	save() {
		if (!this.template) return frappe.msgprint(__("Pick a template or create a new one."));
		if (!this.columns.length) return frappe.msgprint(__("Add at least one column."));
		const blank = this.columns.findIndex((c) => !(c.column_header || "").trim());
		if (blank > -1) return frappe.msgprint(__("Column {0} has no header.", [blank + 1]));
		frappe
			.call("contetra_kpo.contetra_kpo.doctype.kpo_export_template.kpo_export_template.save_from_designer", {
				template: this.template.name,
				settings: this.settings(),
				columns: this.columns,
			})
			.then((r) => {
				frappe.show_alert({ message: __("Template saved"), indicator: "green" });
				this.load(r.message);
			});
	}

	preview() {
		if (!this.template || this.template.__new) return frappe.msgprint(__("Save the template first."));
		frappe
			.call("contetra_kpo.contetra_kpo.doctype.kpo_export_template.kpo_export_template.preview", {
				template: this.template.name,
			})
			.then((r) => {
				const m = r.message;
				if (!m.rows.length) {
					this.$preview.html(`<p class="text-muted">${__("No packets yet to preview with.")}</p>`);
					return;
				}
				const esc = frappe.utils.escape_html;
				const head = m.header.map((h) => `<th>${esc(String(h))}</th>`).join("");
				const body = m.rows
					.map((row) => `<tr>${row.map((v) => `<td>${esc(String(v ?? ""))}</td>`).join("")}</tr>`)
					.join("");
				this.$preview.html(
					`<h5>${__("Preview (latest packets)")}</h5><table class="table table-bordered table-sm"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`
				);
			});
	}
}
