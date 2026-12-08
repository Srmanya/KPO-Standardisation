import frappe
from frappe.model.document import Document


class KPOAISettings(Document):
	def validate(self):
		from contetra_kpo.kpo.ai import month_spend

		self.month_spend_inr = month_spend()
		if self.enabled:
			if not self.get_password("api_key", raise_exception=False):
				frappe.throw("Enter the API key before enabling AI agents.")
			if not (self.light_input_usd_per_mtok and self.light_output_usd_per_mtok):
				frappe.throw("Enter the model prices so spend can be tracked against the cap.")
