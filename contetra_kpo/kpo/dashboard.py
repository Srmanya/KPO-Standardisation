"""Control tower metrics."""
import frappe
from frappe.utils import flt, now_datetime, time_diff_in_hours

from contetra_kpo.kpo.permissions import allowed_clients, is_unrestricted

OPEN = ("Draft", "Exceptions", "Checked", "Ready for Review", "Returned")


@frappe.whitelist()
def get_control_tower(client=None, from_date=None, to_date=None):
	clients = None if is_unrestricted() else allowed_clients()
	cond, args = ["1=1"], {}
	if client:
		cond.append("client = %(client)s")
		args["client"] = client
	elif clients is not None:
		cond.append("client in %(clients)s")
		args["clients"] = tuple(clients) or ("",)
	if from_date:
		cond.append("date(received_on) >= %(from_date)s")
		args["from_date"] = from_date
	if to_date:
		cond.append("date(received_on) <= %(to_date)s")
		args["to_date"] = to_date
	where = " and ".join(cond)
	now = now_datetime()

	rows = frappe.db.sql(
		f"""select name, client, packet_type, status, maker, owner, received_on, sla_due,
		approved_on, return_count, error_count from `tabKPO Packet` where {where}""",
		args,
		as_dict=True,
	)

	def is_open(r):
		return r.status in OPEN

	overdue = [r for r in rows if is_open(r) and r.sla_due and r.sla_due < now]
	approved = [r for r in rows if r.status in ("Approved", "Exported")]
	ftr = (sum(1 for r in approved if not r.return_count) / len(approved) * 100) if approved else None
	tat = [time_diff_in_hours(r.approved_on, r.received_on) for r in approved if r.approved_on and r.received_on]
	within_sla = sum(1 for r in approved if r.approved_on and r.sla_due and r.approved_on <= r.sla_due)

	cards = {
		"open": sum(1 for r in rows if is_open(r)),
		"exceptions": sum(1 for r in rows if r.status == "Exceptions"),
		"awaiting_review": sum(1 for r in rows if r.status == "Ready for Review"),
		"returned": sum(1 for r in rows if r.status == "Returned"),
		"overdue": len(overdue),
		"approved_not_exported": sum(1 for r in rows if r.status == "Approved"),
		"first_time_right_pct": round(ftr, 1) if ftr is not None else None,
		"avg_turnaround_hours": round(sum(tat) / len(tat), 1) if tat else None,
		"sla_met_pct": round(within_sla / len(approved) * 100, 1) if approved else None,
	}

	by_client = {}
	for r in rows:
		c = by_client.setdefault(r.client, {"client": r.client, "open": 0, "exceptions": 0, "review": 0, "overdue": 0, "approved": 0, "exported": 0})
		if is_open(r):
			c["open"] += 1
		if r.status == "Exceptions":
			c["exceptions"] += 1
		if r.status == "Ready for Review":
			c["review"] += 1
		if r.status == "Approved":
			c["approved"] += 1
		if r.status == "Exported":
			c["exported"] += 1
	for r in overdue:
		by_client[r.client]["overdue"] += 1

	by_maker = {}
	for r in rows:
		m = r.maker or r.owner
		x = by_maker.setdefault(m, {"user": m, "prepared": 0, "approved": 0, "returned": 0, "open": 0, "clean": 0})
		x["prepared"] += 1
		if r.status in ("Approved", "Exported"):
			x["approved"] += 1
			if not r.return_count:
				x["clean"] += 1
		if r.return_count:
			x["returned"] += 1
		if is_open(r):
			x["open"] += 1
	for x in by_maker.values():
		x["ftr_pct"] = round(x["clean"] / x["approved"] * 100, 1) if x["approved"] else None

	ageing = {"0-1 days": 0, "2-3 days": 0, "4-7 days": 0, "8+ days": 0}
	for r in rows:
		if not is_open(r) or not r.received_on:
			continue
		d = (now - r.received_on).days
		key = "0-1 days" if d <= 1 else "2-3 days" if d <= 3 else "4-7 days" if d <= 7 else "8+ days"
		ageing[key] += 1

	by_type = {}
	for r in rows:
		t = by_type.setdefault(r.packet_type, {"packet_type": r.packet_type, "total": 0, "open": 0})
		t["total"] += 1
		if is_open(r):
			t["open"] += 1

	recon = []
	for dt in ("KPO Bank Reconciliation", "KPO GST Reconciliation"):
		f = {"status": ["!=", "Approved"]}
		if client:
			f["client"] = client
		elif clients is not None:
			f["client"] = ["in", clients or [""]]
		for d in frappe.get_all(dt, filters=f, fields=["name", "client", "status", "sla_due"], order_by="sla_due asc", limit=20):
			d["doctype"] = dt
			d["overdue"] = bool(d.sla_due and d.sla_due < now)
			recon.append(d)

	ai_spend = None
	if frappe.has_permission("KPO AI Settings", "read"):
		ai_spend = {
			"enabled": frappe.db.get_single_value("KPO AI Settings", "enabled"),
			"spend": flt(frappe.db.get_single_value("KPO AI Settings", "month_spend_inr")),
			"cap": flt(frappe.db.get_single_value("KPO AI Settings", "monthly_cap_inr")),
		}

	return {
		"cards": cards,
		"by_client": sorted(by_client.values(), key=lambda x: -x["open"]),
		"by_maker": sorted(by_maker.values(), key=lambda x: -x["prepared"]),
		"by_type": sorted(by_type.values(), key=lambda x: -x["total"]),
		"ageing": ageing,
		"overdue": [{"name": r.name, "client": r.client, "packet_type": r.packet_type, "status": r.status, "sla_due": r.sla_due} for r in sorted(overdue, key=lambda r: r.sla_due)[:25]],
		"recon": recon,
		"ai": ai_spend,
	}
