"""Install time setup: roles, TDS master, starter export templates, workspace."""
import json

import frappe

ROLES = ["Junior Accountant", "Project Owner", "Vertical Head", "KPO Admin"]

# Master data only. Review section codes, rates and thresholds against the
# Income Tax Act in force for the period before go live; they are editable.
TDS_SECTIONS = [
	("194C", "Payment to contractors", 1, 2, 30000, 100000),
	("194J", "Professional / technical fees", 10, 10, 0, 50000),
	("194H", "Commission or brokerage", 2, 2, 0, 20000),
	("194I(b)", "Rent: land, building, furniture", 10, 10, 50000, 0),
	("194I(a)", "Rent: plant and machinery", 2, 2, 50000, 0),
	("194Q", "Purchase of goods", 0.1, 0.1, 0, 5000000),
]

STARTER_TEMPLATES = [
	{
		"template_name": "Bank bulk payment (generic NEFT RTGS)",
		"erp_system": "Other",
		"packet_type": "All Packet Types",
		"row_level": "Bank Payment",
		"date_format": "dd/mm/yyyy",
		"cols": [
			("pay_mode", "Transaction Type"), ("pay_debit_account", "Debit Account No"), ("pay_amount", "Amount"),
			("pay_beneficiary", "Beneficiary Name"), ("pay_account", "Beneficiary Account No"), ("pay_ifsc", "IFSC Code"),
			("pay_date", "Value Date"), ("pay_reference", "Customer Reference"), ("pay_narration", "Remarks"), ("pay_party_code", "Beneficiary Code"),
		],
	},
	{
		"template_name": "Tally Prime Journal (one row per line)",
		"erp_system": "Tally Prime",
		"packet_type": "All Packet Types",
		"row_level": "Journal Line",
		"cols": [
			("posting_date", "Date"), ("__fixed__", "Voucher Type", "Journal"), ("packet_id", "Voucher Number"),
			("document_no", "Reference No"), ("line_ledger", "Ledger Name"), ("line_dr_cr", "Dr/Cr"),
			("line_amount", "Amount"), ("narration", "Narration"),
		],
	},
	{
		"template_name": "Tally Prime Purchase (one row per item)",
		"erp_system": "Tally Prime",
		"packet_type": "Purchase Invoice",
		"row_level": "Item",
		"cols": [
			("posting_date", "Date"), ("__fixed__", "Voucher Type", "Purchase"), ("document_no", "Supplier Invoice No"),
			("document_date", "Supplier Invoice Date"), ("party_ledger", "Party Ledger"), ("party_gstin", "Party GSTIN"),
			("place_of_supply_name", "Place of Supply"), ("item_ledger", "Purchase Ledger"), ("item_description", "Item Description"),
			("item_hsn_sac", "HSN/SAC"), ("item_qty", "Quantity"), ("item_rate", "Rate"), ("item_taxable_value", "Taxable Value"),
			("item_gst_rate", "GST Rate"), ("item_cgst", "CGST"), ("item_sgst", "SGST"), ("item_igst", "IGST"),
			("document_total", "Invoice Total"), ("tds_amount", "TDS Amount"), ("narration", "Narration"),
		],
	},
	{
		"template_name": "Zoho Books Bills (one row per item)",
		"erp_system": "Zoho Books",
		"packet_type": "Purchase Invoice",
		"row_level": "Item",
		"cols": [
			("document_date", "Bill Date"), ("document_no", "Bill Number"), ("party_name", "Vendor Name"),
			("party_gstin", "GST Identification Number (GSTIN)"), ("place_of_supply_name", "Destination of Supply"),
			("item_ledger", "Account"), ("item_description", "Description"), ("item_hsn_sac", "HSN/SAC"),
			("item_qty", "Quantity"), ("item_rate", "Rate"), ("item_gst_rate", "Tax Percentage"),
			("__fixed__", "Is Inclusive Tax", "false"), ("reverse_charge", "Reverse Charge"),
		],
	},
	{
		"template_name": "ERPNext Journal Entry (one row per line)",
		"erp_system": "ERPNext",
		"packet_type": "All Packet Types",
		"row_level": "Journal Line",
		"date_format": "yyyy-mm-dd",
		"cols": [
			("posting_date", "Posting Date"), ("__fixed__", "Entry Type", "Journal Entry"), ("document_no", "Reference Number"),
			("document_date", "Reference Date"), ("narration", "User Remark"), ("line_ledger", "Account (Accounts)"),
			("line_debit", "Debit (Accounts)"), ("line_credit", "Credit (Accounts)"), ("line_party", "Party (Accounts)"),
		],
	},
	{
		"template_name": "Business Central General Journal (one row per line)",
		"erp_system": "Business Central",
		"packet_type": "All Packet Types",
		"row_level": "Journal Line",
		"date_format": "dd/mm/yyyy",
		"cols": [
			("posting_date", "Posting Date"), ("packet_id", "Document No."), ("document_no", "External Document No."),
			("__fixed__", "Account Type", "G/L Account"), ("line_ledger_code", "Account No."), ("line_narration", "Description"),
			("line_debit", "Debit Amount"), ("line_credit", "Credit Amount"),
		],
	},
	{
		"template_name": "Contetra Standard Register (one row per document)",
		"erp_system": "Other",
		"packet_type": "All Packet Types",
		"row_level": "Document",
		"cols": [
			("packet_id", "Packet ID"), ("packet_type", "Type"), ("party_name", "Party"), ("party_gstin", "GSTIN"),
			("document_no", "Document No"), ("document_date", "Document Date"), ("taxable_total", "Taxable"),
			("cgst_total", "CGST"), ("sgst_total", "SGST"), ("igst_total", "IGST"), ("document_total", "Total"),
			("tds_amount", "TDS"), ("net_payable", "Net Payable"), ("maker", "Prepared By"), ("checker", "Approved By"),
		],
	},
]


def after_install():
	after_migrate()


def after_migrate():
	make_roles()
	make_tds_sections()
	make_reporting_heads()
	make_starter_templates()
	make_workspace()
	make_v16_navigation()
	frappe.db.commit()


def make_roles():
	for r in ROLES:
		if not frappe.db.exists("Role", r):
			frappe.get_doc({"doctype": "Role", "role_name": r, "desk_access": 1}).insert(ignore_permissions=True)


def make_tds_sections():
	for code, nature, ind, comp, single, annual in TDS_SECTIONS:
		if frappe.db.exists("KPO TDS Section", code):
			continue
		frappe.get_doc(
			{
				"doctype": "KPO TDS Section",
				"section_code": code,
				"nature": nature,
				"rate_individual": ind,
				"rate_company": comp,
				"rate_no_pan": 20,
				"threshold_single": single,
				"threshold_annual": annual,
				"notes": "Seeded default. Verify section reference, rate and threshold for the applicable year before use.",
			}
		).insert(ignore_permissions=True)


def make_reporting_heads():
	from contetra_kpo.kpo.coa import REPORTING_HEADS

	for i, (head, statement, section, ltype, direct, keywords) in enumerate(REPORTING_HEADS, start=1):
		values = {"statement": statement, "section": section, "ledger_type": ltype, "is_direct": direct, "sequence": i * 10, "keywords": keywords}
		if frappe.db.exists("KPO Reporting Head", head):
			frappe.db.set_value("KPO Reporting Head", head, values)
		else:
			frappe.get_doc(dict(doctype="KPO Reporting Head", head=head, **values)).insert(ignore_permissions=True)


def make_starter_templates():
	for t in STARTER_TEMPLATES:
		if frappe.db.exists("KPO Export Template", t["template_name"]):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "KPO Export Template",
				"template_name": t["template_name"],
				"erp_system": t["erp_system"],
				"packet_type": t["packet_type"],
				"row_level": t["row_level"],
				"date_format": t.get("date_format", "dd-mm-yyyy"),
				"file_format": t.get("file_format", "xlsx"),
				"include_header": 1,
				"is_starter": 1,
				"fields": [
					{"source_field": c[0], "column_header": c[1], "fixed_value": c[2] if len(c) > 2 else None}
					for c in t["cols"]
				],
			}
		)
		doc.insert(ignore_permissions=True)


SHORTCUTS = [
	("Open KPO Workbench", "URL", "/kpo", "Green"),
	("KPO Control Tower", "Page", "kpo-control-tower", "Blue"),
	("Packets", "DocType", "KPO Packet", "Orange"),
	("Bulk Upload", "DocType", "KPO Bulk Upload", "Grey"),
	("Bank Reconciliation", "DocType", "KPO Bank Reconciliation", "Green"),
	("GST Reconciliation", "DocType", "KPO GST Reconciliation", "Green"),
	("Export Batches", "DocType", "KPO Export Batch", "Purple"),
	("Template Designer", "Page", "kpo-template-designer", "Purple"),
	("Clients", "DocType", "KPO Client", "Cyan"),
]

CARDS = [
	("Client Playbook", ["KPO Client", "KPO Ledger", "KPO Party", "KPO Coding Rule", "KPO TDS Section"]),
	("Daily Work", ["KPO Packet", "KPO Bulk Upload", "KPO Bank Reconciliation", "KPO GST Reconciliation"]),
	("Export to ERP", ["KPO Export Template", "KPO Export Batch"]),
	("AI (off by default)", ["KPO AI Settings", "KPO Token Ledger"]),
]


def make_workspace():
	name = "Contetra KPO"
	if frappe.db.exists("Workspace", name):
		frappe.delete_doc("Workspace", name, ignore_permissions=True, force=True)
	content = [{"id": "h1", "type": "header", "data": {"text": '<span class="h4"><b>Contetra KPO</b></span>', "col": 12}}]
	for i, (label, *_rest) in enumerate(SHORTCUTS):
		content.append({"id": f"s{i}", "type": "shortcut", "data": {"shortcut_name": label, "col": 3}})
	content.append({"id": "sp", "type": "spacer", "data": {"col": 12}})
	for i, (label, _links) in enumerate(CARDS):
		content.append({"id": f"c{i}", "type": "card", "data": {"card_name": label, "col": 4}})

	links = []
	for label, items in CARDS:
		links.append({"type": "Card Break", "label": label, "link_count": len(items)})
		for dt in items:
			links.append({"type": "Link", "label": dt.replace("KPO ", ""), "link_type": "DocType", "link_to": dt, "onboard": 0})

	ws = frappe.get_doc(
		{
			"doctype": "Workspace",
			"name": name,
			"label": name,
			"title": name,
			"module": "Contetra KPO",
			"public": 1,
			"icon": "accounting",
			"sequence_id": 1,
			"content": json.dumps(content),
			"shortcuts": [
				{"label": label, "type": typ, "link_to": link if typ != "URL" else None, "url": link if typ == "URL" else None,
					"color": colour, "doc_view": "List" if typ == "DocType" else ""}
				for label, typ, link, colour in SHORTCUTS
			],
			"links": links,
			"roles": [{"role": r} for r in ROLES + ["System Manager"]],
		}
	)
	ws.flags.ignore_links = True
	ws.insert(ignore_permissions=True)


SIDEBAR = [
	("Link", "Open KPO Workbench", "URL", "/kpo"),
	("Section Break", "Overview", None, None),
	("Link", "Home", "Workspace", "Contetra KPO"),
	("Link", "Control Tower", "Page", "kpo-control-tower"),
	("Section Break", "Daily Work", None, None),
	("Link", "Packets", "DocType", "KPO Packet"),
	("Link", "Bulk Upload", "DocType", "KPO Bulk Upload"),
	("Link", "Bank Reconciliation", "DocType", "KPO Bank Reconciliation"),
	("Link", "GST Reconciliation", "DocType", "KPO GST Reconciliation"),
	("Section Break", "Export", None, None),
	("Link", "Export Batches", "DocType", "KPO Export Batch"),
	("Link", "Export Templates", "DocType", "KPO Export Template"),
	("Link", "Template Designer", "Page", "kpo-template-designer"),
	("Section Break", "Client Playbook", None, None),
	("Link", "Clients", "DocType", "KPO Client"),
	("Link", "Ledgers", "DocType", "KPO Ledger"),
	("Link", "Parties", "DocType", "KPO Party"),
	("Link", "Coding Rules", "DocType", "KPO Coding Rule"),
	("Link", "TDS Sections", "DocType", "KPO TDS Section"),
	("Section Break", "AI", None, None),
	("Link", "AI Settings", "DocType", "KPO AI Settings"),
	("Link", "Token Ledger", "DocType", "KPO Token Ledger"),
]


def make_v16_navigation():
	"""Version 16 desk: sidebar and desktop icon. Skipped on version 15."""
	if frappe.db.exists("DocType", "Workspace Sidebar"):
		if frappe.db.exists("Workspace Sidebar", "Contetra KPO"):
			frappe.delete_doc("Workspace Sidebar", "Contetra KPO", ignore_permissions=True, force=True)
		items = []
		for typ, label, link_type, link_to in SIDEBAR:
			row = {"type": typ, "label": label}
			if typ == "Link" and link_type == "URL":
				row.update({"link_type": "URL", "url": link_to})
			elif typ == "Link":
				row.update({"link_type": link_type, "link_to": link_to, "child": 1})
				if link_to == "Contetra KPO":
					row["default_workspace"] = 1
			items.append(row)
		sb = frappe.get_doc(
			{
				"doctype": "Workspace Sidebar",
				"title": "Contetra KPO",
				"app": "contetra_kpo",
				"module": "Contetra KPO",
				"header_icon": "accounting",
				"items": items,
			}
		)
		sb.flags.ignore_links = True
		sb.insert(ignore_permissions=True)
	if frappe.db.exists("DocType", "Desktop Icon"):
		if frappe.db.exists("Desktop Icon", "Contetra KPO"):
			frappe.delete_doc("Desktop Icon", "Contetra KPO", ignore_permissions=True, force=True)
		icon = frappe.get_doc(
			{
				"doctype": "Desktop Icon",
				"label": "Contetra KPO",
				"app": "contetra_kpo",
				"icon_type": "App",
				"link_type": "External",
				"link": "/kpo",
				"logo_url": "/assets/contetra_kpo/kpo-logo.svg",
				"roles": [{"role": r} for r in ROLES + ["System Manager"]],
			}
		)
		icon.flags.ignore_links = True
		icon.insert(ignore_permissions=True)
