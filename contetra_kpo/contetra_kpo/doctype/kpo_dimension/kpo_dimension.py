import frappe
from frappe.model.document import Document


class KPODimension(Document):
	def validate(self):
		self.dimension_name = (self.dimension_name or "").strip()
		dup = frappe.db.get_value("KPO Dimension", {"client": self.client, "dimension_name": self.dimension_name, "name": ["!=", self.name]})
		if dup:
			frappe.throw(f"Dimension {self.dimension_name} already exists for this client.")
		seen = set()
		for v in self.values:
			key = (v.value or "").strip().lower()
			if key in seen:
				frappe.throw(f"Value {v.value} is listed twice.")
			seen.add(key)
