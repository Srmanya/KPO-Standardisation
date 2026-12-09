import json

import frappe
from frappe.model.document import Document

from contetra_kpo.kpo import canonical


class KPOExportTemplate(Document):
	def validate(self):
		allowed = {f["key"] for f in canonical.catalogue(self.row_level)}
		for c in self.fields:
			if c.source_field not in allowed:
				frappe.throw(
					f"Column '{c.column_header}': field {canonical.label_of(c.source_field)} is not available when exporting one row per {self.row_level}."
				)
			if c.source_field == "__fixed__" and c.fixed_value is None:
				c.fixed_value = ""


@frappe.whitelist()
def get_designer_data(template=None):
	data = {"catalogue": {}, "template": None}
	for level in ("Document", "Item", "Journal Line", "Bank Payment"):
		data["catalogue"][level] = canonical.catalogue(level)
	if template:
		t = frappe.get_doc("KPO Export Template", template)
		t.check_permission("read")
		data["template"] = t.as_dict()
	data["can_write"] = frappe.has_permission("KPO Export Template", "write")
	return data


@frappe.whitelist()
def save_from_designer(template, settings, columns):
	"""Saves template settings and the dragged column order in one go."""
	settings = json.loads(settings) if isinstance(settings, str) else settings
	columns = json.loads(columns) if isinstance(columns, str) else columns
	if frappe.db.exists("KPO Export Template", template):
		t = frappe.get_doc("KPO Export Template", template)
	else:
		t = frappe.new_doc("KPO Export Template")
		t.template_name = template
	t.check_permission("write" if not t.is_new() else "create")
	for k in ("erp_system", "client", "packet_type", "row_level", "file_format", "date_format", "include_header"):
		if k in settings:
			t.set(k, settings[k])
	t.set("fields", [])
	for c in columns:
		t.append(
			"fields",
			{
				"source_field": c.get("source_field"),
				"column_header": (c.get("column_header") or canonical.label_of(c.get("source_field"))).strip(),
				"fixed_value": c.get("fixed_value"),
				"transform": c.get("transform") or "",
			},
		)
	t.save()
	return t.name


@frappe.whitelist()
def preview(template, client=None, limit=10):
	"""Preview using the latest approved packets, or a built in sample if none exist."""
	from contetra_kpo.kpo import exporter

	t = frappe.get_doc("KPO Export Template", template)
	if t.row_level == "Bank Payment":
		from contetra_kpo.kpo import payments

		f = {"client": client or t.client} if (client or t.client) else {}
		b = frappe.get_all("KPO Payment Batch", filters=f, pluck="name", order_by="modified desc", limit=1)
		if not b:
			return {"header": [c.column_header for c in t.fields], "rows": [], "source": "none"}
		header, data = payments.bank_table(t, frappe.get_doc("KPO Payment Batch", b[0]))
		return {"header": header, "rows": data[:50], "source": "payments"}
	filters = {"status": ["in", ["Approved", "Exported"]]}
	if t.packet_type and t.packet_type != "All Packet Types":
		filters["packet_type"] = t.packet_type
	if client or t.client:
		filters["client"] = client or t.client
	names = frappe.get_all("KPO Packet", filters=filters, pluck="name", order_by="modified desc", limit=int(limit))
	if not names:
		names = frappe.get_all(
			"KPO Packet", filters={k: v for k, v in filters.items() if k != "status"}, pluck="name", order_by="modified desc", limit=int(limit)
		)
	packets = [frappe.get_doc("KPO Packet", n) for n in names]
	header, data = exporter.build_table(t, packets)
	return {"header": header, "rows": data[:50], "source": "packets" if packets else "none"}
