import frappe
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from contetra_kpo.kpo import exporter
from contetra_kpo.kpo.files import save_file


class KPOExportBatch(Document):
	def validate(self):
		t = frappe.get_cached_doc("KPO Export Template", self.template)
		if t.client and t.client != self.client:
			frappe.throw("This template belongs to another client.")
		if t.packet_type not in ("All Packet Types", self.packet_type):
			frappe.throw(f"Template {t.name} is for {t.packet_type}, not {self.packet_type}.")

	@frappe.whitelist()
	def generate(self):
		"""Collects every Approved packet in range not yet exported, writes the file and locks them as Exported."""
		self.check_permission("write")
		if self.status != "Draft":
			frappe.throw("File already generated for this batch.")
		names = frappe.get_all(
			"KPO Packet",
			filters={
				"client": self.client,
				"packet_type": self.packet_type,
				"status": "Approved",
				"posting_date": ["between", [self.from_date, self.to_date]],
			},
			pluck="name",
			order_by="posting_date asc, name asc",
		)
		if not names:
			frappe.throw("No approved packets in this range that are waiting for export.")
		packets = [frappe.get_doc("KPO Packet", n) for n in names]
		t = frappe.get_doc("KPO Export Template", self.template)
		header, data = exporter.build_table(t, packets)
		content, ext = exporter.to_file_bytes(t, header, data)
		filename = f"{self.client} {self.packet_type} {self.from_date} to {self.to_date} {self.name}.{ext}"
		self.export_file = save_file(self.doctype, self.name, filename, content, "export_file")
		self.set("packets", [])
		for p in packets:
			self.append("packets", {"packet": p.name})
			p.flags.workflow_action = True
			p.status = "Exported"
			p.export_batch = self.name
			p.save(ignore_permissions=True)
			p.flags.workflow_action = False
		self.packet_count = len(packets)
		self.total_amount = flt(sum(flt(p.document_total) for p in packets), 2)
		self.status = "Generated"
		self.save()
		return self.export_file

	@frappe.whitelist()
	def mark_uploaded(self, erp_reference=None):
		self.check_permission("write")
		if self.status != "Generated":
			frappe.throw("Generate the file first.")
		self.status = "Uploaded to ERP"
		self.uploaded_by = frappe.session.user
		self.uploaded_on = now_datetime()
		if erp_reference:
			self.erp_reference = erp_reference
		self.save()

	@frappe.whitelist()
	def cancel_batch(self):
		"""Vertical Head only: release packets back to Approved if the upload failed."""
		if not set(frappe.get_roles()).intersection({"Vertical Head", "System Manager"}):
			frappe.throw("Only the Vertical Head can cancel an export batch.")
		if self.status == "Uploaded to ERP":
			frappe.throw("Already uploaded to the ERP. Reverse it in the ERP first, then contact the Vertical Head.")
		for row in self.packets:
			p = frappe.get_doc("KPO Packet", row.packet)
			p.flags.workflow_action = True
			p.status = "Approved"
			p.export_batch = None
			p.save(ignore_permissions=True)
			p.flags.workflow_action = False
		self.status = "Draft"
		self.export_file = None
		self.set("packets", [])
		self.packet_count = 0
		self.total_amount = 0
		self.save()
