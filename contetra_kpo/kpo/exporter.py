"""Builds ERP import files from approved packets using an export template."""
import csv
import io
from datetime import date, datetime

import frappe
from frappe.utils import flt, getdate

from contetra_kpo.kpo.canonical import Resolver, kind_of

DATE_FORMATS = {
	"dd-mm-yyyy": "%d-%m-%Y",
	"dd/mm/yyyy": "%d/%m/%Y",
	"yyyy-mm-dd": "%Y-%m-%d",
	"mm/dd/yyyy": "%m/%d/%Y",
	"dd-mmm-yyyy": "%d-%b-%Y",
}


def _fmt(value, kind, transform, date_format):
	if value is None:
		value = ""
	if kind == "amount" and value != "":
		value = flt(value, 2)
		if transform == "Absolute Value":
			value = abs(value)
		elif transform == "Negate":
			value = -value
	elif kind == "date" and value:
		d = value if isinstance(value, (date, datetime)) else getdate(value)
		value = d.strftime(DATE_FORMATS.get(date_format, "%d-%m-%Y"))
	if transform == "Uppercase" and isinstance(value, str):
		value = value.upper()
	return value


def build_table(template, packets):
	t = frappe.get_doc("KPO Export Template", template) if isinstance(template, str) else template
	if not t.get("fields"):
		frappe.throw(f"Template {t.name} has no columns. Open the Template Designer to add them.")
	resolver = Resolver(frappe)
	header = [c.column_header for c in t.fields]
	data = []
	for p in packets:
		for row in resolver.rows(p, t.row_level):
			out = []
			for c in t.fields:
				if c.source_field == "__fixed__":
					out.append(c.fixed_value or "")
				elif c.source_field == "__blank__":
					out.append("")
				else:
					out.append(_fmt(row.get(c.source_field), kind_of(c.source_field), c.transform, t.date_format))
			data.append(out)
	return header, data


def to_file_bytes(template_doc, header, data):
	if template_doc.file_format == "csv":
		buf = io.StringIO()
		w = csv.writer(buf)
		if template_doc.include_header:
			w.writerow(header)
		w.writerows(data)
		return buf.getvalue().encode("utf-8-sig"), "csv"
	from openpyxl import Workbook
	from openpyxl.styles import Font

	wb = Workbook()
	ws = wb.active
	ws.title = "Import"
	if template_doc.include_header:
		ws.append(header)
		for cell in ws[1]:
			cell.font = Font(bold=True)
	for r in data:
		ws.append(r)
	for i, h in enumerate(header, start=1):
		width = max([len(str(h))] + [len(str(r[i - 1])) for r in data[:200]] + [8])
		ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(width + 2, 50)
	buf = io.BytesIO()
	wb.save(buf)
	return buf.getvalue(), "xlsx"
