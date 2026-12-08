import frappe
from frappe.model.document import Document


class KPOLedger(Document):
	def validate(self):
		dup = frappe.db.get_value(
			"KPO Ledger", {"client": self.client, "ledger_name": self.ledger_name, "name": ["!=", self.name]}
		)
		if dup:
			frappe.throw(f"Ledger {self.ledger_name} already exists for this client.")
