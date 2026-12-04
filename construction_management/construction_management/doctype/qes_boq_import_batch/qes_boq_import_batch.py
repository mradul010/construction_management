from __future__ import annotations

import csv
import hashlib
import html
import json
import os
import re
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime
from openpyxl import load_workbook


TARGET_FIELD_MAP = {
	"Item Code": "item_code",
	"Description": "description",
	"UOM": "uom",
	"Quantity": "quantity",
	"Client Reference Rate": "client_reference_rate",
	"Client Reference Amount": "client_reference_amount",
	"Section": "section",
	"Sub Section": "sub_section",
	"Floor": "floor",
	"Zone": "zone",
	"Category": "category",
	"Sub Category": "sub_category",
	"Row Type": "row_type",
}
HEADER_ALIASES = {
	"itemcode": "Item Code", "itemno": "Item Code", "itemnumber": "Item Code", "boqref": "Item Code",
	"description": "Description", "descriptionofwork": "Description", "workdescription": "Description", "itemdescription": "Description",
	"uom": "UOM", "unit": "UOM", "units": "UOM",
	"qty": "Quantity", "quantity": "Quantity", "takeoffquantity": "Quantity",
	"rate": "Client Reference Rate", "unitrate": "Client Reference Rate",
	"amount": "Client Reference Amount", "total": "Client Reference Amount", "totalamount": "Client Reference Amount",
	"section": "Section", "boqsection": "Section", "subsection": "Sub Section",
	"floor": "Floor", "level": "Floor", "zone": "Zone", "area": "Zone",
	"category": "Category", "subcategory": "Sub Category", "rowtype": "Row Type", "type": "Row Type",
}
MAX_IMPORT_ROWS = 50000


class QESBOQImportBatch(Document):
	def validate(self):
		if self.header_row and self.header_row < 1:
			frappe.throw(_("Header Row must be 1 or greater."))
		if self.source_file and not self.source_file.lower().endswith((".csv", ".xlsx")):
			frappe.throw(_("Only .csv and .xlsx files are supported."))

	def on_trash(self):
		if self.import_status in ("Completed", "Replaced") and "System Manager" not in frappe.get_roles():
			frappe.throw(_("Completed import history can only be deleted by a System Manager."), frappe.PermissionError)


@frappe.whitelist()
def prepare_preview(batch, worksheet=None, header_row=1):
	doc = frappe.get_doc("QES BOQ Import Batch", batch)
	doc.check_permission("write")
	_, file_path = _get_file(doc.source_file)
	sheets, rows = _read_rows(file_path, worksheet)
	if len(rows) > MAX_IMPORT_ROWS + int(header_row or 1):
		frappe.throw(_("This file exceeds the Part 2 import limit of {0} data rows.").format(MAX_IMPORT_ROWS))
	header_index = int(header_row or 1) - 1
	if header_index >= len(rows):
		frappe.throw(_("Header Row is outside the uploaded data."))
	headers = _headers(rows[header_index])
	doc.worksheet = worksheet or (sheets[0] if sheets else "CSV")
	doc.header_row = header_index + 1
	doc.source_checksum = _checksum(file_path)
	doc.set("column_mappings", [])
	for index, header in enumerate(headers):
		doc.append("column_mappings", {"source_index": index + 1, "source_column": header, "target_field": HEADER_ALIASES.get(_normalize_header(header), "")})
	preview_rows = rows[header_index + 1:header_index + 11]
	doc.preview_data = json.dumps({"headers": headers, "rows": preview_rows}, default=str)
	doc.preview_html = _preview_html(headers, preview_rows)
	doc.import_status = "Previewed"
	doc.save()
	return {"worksheets": sheets, "worksheet": doc.worksheet, "headers": headers, "rows": preview_rows}


@frappe.whitelist()
def validate_import(batch):
	doc = frappe.get_doc("QES BOQ Import Batch", batch)
	doc.check_permission("write")
	parsed, issues = _parse_batch(doc)
	errors = [issue for issue in issues if issue["severity"] == "Error"]
	doc.number_of_rows = len(parsed)
	doc.number_of_rejected_rows = len({issue["row"] for issue in errors})
	doc.validation_results = json.dumps(issues, default=str)
	doc.error_summary = "\n".join(f'Row {issue["row"]}: {issue["message"]}' for issue in issues[:100])
	doc.import_status = "Validation Failed" if errors else "Validated"
	doc.mapping_configuration = json.dumps({str(row.source_index): TARGET_FIELD_MAP.get(row.target_field) for row in doc.column_mappings if row.target_field}, sort_keys=True)
	doc.save()
	return {"status": doc.import_status, "rows": len(parsed), "errors": len(errors), "warnings": len(issues) - len(errors), "issues": issues[:100]}


@frappe.whitelist()
def execute_import(batch):
	doc = frappe.get_doc("QES BOQ Import Batch", batch)
	doc.check_permission("write")
	if doc.import_status == "Completed":
		frappe.throw(_("This import batch is already completed."))
	if doc.import_status != "Validated":
		frappe.throw(_("Validate the current mapping before importing."))
	parsed, issues = _parse_batch(doc)
	errors = [issue for issue in issues if issue["severity"] == "Error"]
	if errors:
		frappe.throw(_("Resolve import validation errors before importing."))
	estimate = frappe.get_doc("QES Estimate", doc.estimate)
	estimate.check_permission("write")
	if estimate.status == "Costing Completed":
		frappe.throw(_("Set the Estimate back to Draft or Costing In Progress before importing."))
	duplicates = frappe.get_all("QES BOQ Import Batch", filters={"estimate": doc.estimate, "source_checksum": doc.source_checksum, "import_status": "Completed", "name": ("!=", doc.name)}, pluck="name")
	if duplicates and not doc.replace_existing_rows:
		frappe.throw(_("This file was already imported in batch {0}. Enable controlled replacement to continue.").format(duplicates[0]))
	savepoint = "qes_boq_import"
	frappe.db.savepoint(save_point=savepoint)
	try:
		if duplicates and doc.replace_existing_rows:
			removed_keys = {row.row_key for row in estimate.boq_items if row.import_batch in duplicates}
			estimate.boq_items = [row for row in estimate.boq_items if row.row_key not in removed_keys]
			removed_allocations = {row.allocation_key for row in estimate.activity_allocations if row.boq_item_key in removed_keys}
			estimate.activity_allocations = [row for row in estimate.activity_allocations if row.boq_item_key not in removed_keys]
			estimate.resource_costs = [row for row in estimate.resource_costs if row.allocation_key not in removed_allocations]
		for index, values in enumerate(parsed, len(estimate.boq_items) + 1):
			values.update({"sequence": index, "source_file": doc.source_file, "import_batch": doc.name, "costing_method": "Unpriced"})
			estimate.append("boq_items", values)
		estimate.save()
		for previous_batch in duplicates:
			frappe.db.set_value("QES BOQ Import Batch", previous_batch, "import_status", "Replaced", update_modified=False)
		doc.number_of_rows = len(parsed)
		doc.number_of_imported_items = len(parsed)
		doc.number_of_rejected_rows = 0
		doc.mapping_configuration = json.dumps({str(row.source_index): TARGET_FIELD_MAP.get(row.target_field) for row in doc.column_mappings if row.target_field}, sort_keys=True)
		doc.import_date = now_datetime()
		doc.imported_by = frappe.session.user
		doc.import_status = "Completed"
		doc.error_summary = None
		doc.save()
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise
	return {"estimate": estimate.name, "imported": len(parsed), "batch": doc.name}


def _parse_batch(doc):
	if not doc.source_file:
		frappe.throw(_("Attach a source file first."))
	_, file_path = _get_file(doc.source_file)
	current_checksum = _checksum(file_path)
	if not doc.source_checksum or current_checksum != doc.source_checksum:
		frappe.throw(_("The source file changed after preview. Refresh the preview and validate again."))
	_, rows = _read_rows(file_path, doc.worksheet)
	if len(rows) > MAX_IMPORT_ROWS + int(doc.header_row or 1):
		frappe.throw(_("This file exceeds the Part 2 import limit of {0} data rows.").format(MAX_IMPORT_ROWS))
	header_index = int(doc.header_row or 1) - 1
	mapping = {int(row.source_index) - 1: TARGET_FIELD_MAP[row.target_field] for row in doc.column_mappings if row.target_field in TARGET_FIELD_MAP}
	targets = list(mapping.values())
	if len(targets) != len(set(targets)):
		frappe.throw(_("Each QES target field may be mapped only once."))
	if "description" not in mapping.values():
		frappe.throw(_("Map at least one uploaded column to Description."))
	parsed = []
	issues = []
	item_codes = set()
	existing_codes = set(frappe.get_all("QES Estimate BOQ Item", filters={"parent": doc.estimate}, pluck="item_code"))
	current_section = ""
	for source_index, source_row in enumerate(rows[header_index + 1:], header_index + 2):
		values = {target: _cell(source_row[index]) if index < len(source_row) else "" for index, target in mapping.items()}
		if not any(value not in (None, "") for value in values.values()):
			continue
		description = str(values.get("description") or "").strip()
		if not description:
			issues.append(_issue(source_index, "Error", _("Description is missing.")))
			continue
		quantity, quantity_error = _number(values.get("quantity"))
		rate, rate_error = _number(values.get("client_reference_rate"))
		amount, amount_error = _number(values.get("client_reference_amount"))
		if quantity_error:
			issues.append(_issue(source_index, "Error", _("Quantity has invalid numeric formatting.")))
		if rate_error or amount_error:
			issues.append(_issue(source_index, "Warning", _("Reference rate or amount has invalid numeric formatting.")))
		row_type = str(values.get("row_type") or "").strip().title()
		if row_type not in ("Heading", "Item"):
			row_type = "Heading" if quantity in (None, Decimal("0")) and not values.get("uom") else "Item"
		if row_type == "Heading":
			current_section = str(values.get("section") or description).strip()
			quantity = 0
		else:
			if quantity is None or quantity < 0:
				issues.append(_issue(source_index, "Error", _("A measurable item requires a non-negative Quantity.")))
			uom = str(values.get("uom") or "").strip()
			if not uom or not frappe.db.exists("UOM", uom):
				issues.append(_issue(source_index, "Error", _("UOM {0} is not supported.").format(uom or _("(blank)"))))
		item_code = str(values.get("item_code") or "").strip()
		if item_code and item_code in item_codes:
			issues.append(_issue(source_index, "Warning", _("Duplicate Item Code {0}.").format(item_code)))
		if item_code and item_code in existing_codes:
			issues.append(_issue(source_index, "Warning", _("Item Code {0} already exists in this Estimate.").format(item_code)))
		item_codes.add(item_code) if item_code else None
		if quantity is not None and rate is not None and amount is not None and abs(quantity * rate - amount) > max(Decimal("0.01"), abs(amount) * Decimal("0.001")):
			issues.append(_issue(source_index, "Warning", _("Reference amount is inconsistent with Quantity × Rate.")))
		category = _resolve_category(values.get("category"))
		sub_category = _resolve_category(values.get("sub_category"))
		if values.get("category") and not category:
			issues.append(_issue(source_index, "Warning", _("Category could not be resolved and was left blank.")))
		if values.get("sub_category") and not sub_category:
			issues.append(_issue(source_index, "Warning", _("Sub Category could not be resolved and was left blank.")))
		if category:
			category_values = frappe.db.get_value("BOQ Category", category, ["is_group", "active"], as_dict=True)
			if not category_values or not category_values.is_group or not category_values.active:
				issues.append(_issue(source_index, "Error", _("Category must be an active group.")))
		if sub_category and not frappe.db.get_value("BOQ Category", sub_category, "active"):
			issues.append(_issue(source_index, "Error", _("Sub Category must be active.")))
		if category and sub_category and frappe.db.get_value("BOQ Category", sub_category, "parent_node") != category:
			issues.append(_issue(source_index, "Error", _("Sub Category does not belong to Category.")))
		parsed.append({
			"row_type": row_type, "item_code": item_code, "description": description,
			"uom": str(values.get("uom") or "").strip() or None, "quantity": float(quantity or 0),
			"client_reference_rate": float(rate or 0), "client_reference_amount": float(amount or 0),
			"section": str(values.get("section") or current_section).strip(), "sub_section": str(values.get("sub_section") or "").strip(),
			"floor": str(values.get("floor") or "").strip(), "zone": str(values.get("zone") or "").strip(),
			"category": category, "sub_category": sub_category, "source_boq_reference": item_code,
			"source_file_row": source_index,
		})
	return parsed, issues


def _get_file(file_url):
	if not file_url:
		frappe.throw(_("Attach a CSV or XLSX source file."))
	name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not name:
		frappe.throw(_("Attached File record was not found."))
	file_doc = frappe.get_doc("File", name)
	file_doc.check_permission("read")
	return file_doc, file_doc.get_full_path()


def _read_rows(file_path, worksheet=None):
	extension = os.path.splitext(file_path)[1].lower()
	if extension == ".csv":
		with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
			sample = handle.read(4096)
			handle.seek(0)
			try:
				dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
			except csv.Error:
				dialect = csv.excel
			return ["CSV"], [list(row) for row in csv.reader(handle, dialect)]
	if extension != ".xlsx":
		frappe.throw(_("Only .csv and .xlsx files are supported."))
	workbook = load_workbook(file_path, read_only=True, data_only=True)
	sheets = workbook.sheetnames
	selected = worksheet or sheets[0]
	if selected not in sheets:
		frappe.throw(_("Worksheet {0} does not exist in the workbook.").format(selected))
	rows = [list(row) for row in workbook[selected].iter_rows(values_only=True)]
	workbook.close()
	return sheets, rows


def _headers(row):
	seen = {}
	result = []
	for index, value in enumerate(row, 1):
		label = str(value or "Column {0}".format(index)).strip()
		seen[label] = seen.get(label, 0) + 1
		result.append(label if seen[label] == 1 else "{0} ({1})".format(label, seen[label]))
	return result


def _preview_html(headers, rows):
	parts = ["<div class='table-responsive'><table class='table table-bordered table-sm'><thead><tr>"]
	parts.extend("<th>{0}</th>".format(html.escape(str(value))) for value in headers)
	parts.append("</tr></thead><tbody>")
	for row in rows:
		parts.append("<tr>")
		parts.extend("<td>{0}</td>".format(html.escape(str(value or ""))) for value in row[:len(headers)])
		parts.append("</tr>")
	parts.append("</tbody></table></div>")
	return "".join(parts)


def _checksum(file_path):
	digest = hashlib.sha256()
	with open(file_path, "rb") as handle:
		for chunk in iter(lambda: handle.read(1024 * 1024), b""):
			digest.update(chunk)
	return digest.hexdigest()


def _normalize_header(value):
	return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _cell(value):
	return "" if value is None else value


def _number(value):
	if value in (None, ""):
		return None, False
	text = str(value).strip().replace(",", "")
	if text.startswith("(") and text.endswith(")"):
		text = "-" + text[1:-1]
	try:
		return Decimal(text), False
	except (InvalidOperation, ValueError):
		return None, True


def _resolve_category(value):
	value = str(value or "").strip()
	if not value:
		return None
	return frappe.db.get_value("BOQ Category", value, "name") or frappe.db.get_value("BOQ Category", {"category_code": value}, "name") or frappe.db.get_value("BOQ Category", {"category_name": value}, "name")


def _issue(row, severity, message):
	return {"row": row, "severity": severity, "message": message}
