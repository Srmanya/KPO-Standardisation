import frappe
from frappe.model.document import Document


class KPOMonthClose(Document):
	def validate(self):
		p = (self.period or "").strip()
		if len(p) != 6 or not p.isdigit() or not 1 <= int(p[:2]) <= 12:
			frappe.throw("Period must be MMYYYY, for example 112026.")
		dup = frappe.db.get_value("KPO Month Close", {"client": self.client, "period": p, "name": ["!=", self.name]})
		if dup:
			frappe.throw(f"Month close for {p} already exists ({dup}).")
		before = self.get_doc_before_save()
		if before and before.status == "Closed" and not self.flags.reopen:
			frappe.throw("This month is closed.")
