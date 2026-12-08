import frappe
from frappe.model.document import Document

from contetra_kpo.kpo import gst


class KPOClient(Document):
	def validate(self):
		self.client_code = (self.client_code or "").strip().upper()
		if self.gstin:
			self.gstin = gst.normalise_gstin(self.gstin)
			if not gst.is_valid_gstin(self.gstin):
				frappe.throw(f"Client GSTIN {self.gstin} is not valid.")
			self.state_code = gst.state_from_gstin(self.gstin)
			self.pan = self.pan or gst.pan_from_gstin(self.gstin)
		for ledger_field in [f.fieldname for f in self.meta.fields if f.options == "KPO Ledger"]:
			ledger = self.get(ledger_field)
			if ledger and frappe.db.get_value("KPO Ledger", ledger, "client") != self.name:
				frappe.throw(f"{self.meta.get_label(ledger_field)} must be a ledger of this client.")
		if self.project_owner and "Project Owner" not in frappe.get_roles(self.project_owner):
			frappe.msgprint(f"{self.project_owner} does not have the Project Owner role yet.", indicator="orange")
