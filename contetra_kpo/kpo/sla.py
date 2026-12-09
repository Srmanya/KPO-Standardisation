"""SLA due dates in working days (Monday to Friday)."""
import frappe
from frappe.utils import add_days, get_datetime, now_datetime

SLA_FIELD = {
	"Purchase Invoice": "sla_purchase_days",
	"Debit Note": "sla_purchase_days",
	"Sales Invoice": "sla_sales_days",
	"Credit Note": "sla_sales_days",
	"Expense Claim": "sla_expense_days",
	"Payroll JV": "sla_payroll_days",
	"Journal": "sla_payroll_days",
	"Payment": "sla_payroll_days",
	"KPO Bank Reconciliation": "sla_bank_days",
	"KPO GST Reconciliation": "sla_gst_days",
}

CLOSED = ("Approved", "Exported")


def add_working_days(start, days):
	dt = get_datetime(start)
	added = 0
	while added < max(int(days or 0), 0):
		dt = add_days(dt, 1)
		if dt.weekday() < 5:
			added += 1
	return dt


def sla_due(client, work_type, received_on):
	field = SLA_FIELD.get(work_type)
	days = frappe.db.get_value("KPO Client", client, field) if field else None
	if days is None:
		days = 2
	return add_working_days(received_on, days)


def flag_overdue():
	now = now_datetime()
	frappe.db.sql(
		"""update `tabKPO Packet` set is_overdue = 1
		where status not in %s and sla_due is not null and sla_due < %s and is_overdue = 0""",
		(CLOSED, now),
	)
	frappe.db.sql(
		"""update `tabKPO Packet` set is_overdue = 0
		where status in %s and is_overdue = 1""",
		(CLOSED,),
	)
