import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Estimate", "report", throw=True)
	filters = frappe._dict(filters or {})
	conditions = ["item.row_type = 'Item'", "(item.cost_status in ('Unpriced', 'Review Required') or item.requires_review = 1)"]
	values = {}
	if filters.get("estimate"):
		conditions.append("item.parent = %(estimate)s")
		values["estimate"] = filters.estimate
	data = frappe.db.sql(
		f"""select item.parent as estimate, item.section, item.item_code, item.description, item.uom,
			item.quantity, item.costing_method, item.activity, item.activity_version, item.cost_status,
			item.calculation_warning, item.source_file_row, item.import_batch
		from `tabQES Estimate BOQ Item` item where {' and '.join(conditions)}
		order by item.parent, item.sequence, item.idx""",
		values, as_dict=True,
	)
	batch_filters = {"import_status": "Validation Failed"}
	if filters.get("estimate"):
		batch_filters["estimate"] = filters.estimate
	for batch in frappe.get_all("QES BOQ Import Batch", filters=batch_filters, fields=["name", "estimate", "error_summary"]):
		data.append({"estimate": batch.estimate, "description": _("Unresolved BOQ import mapping / validation"), "cost_status": "Import Validation", "calculation_warning": batch.error_summary, "import_batch": batch.name})
	return [
		{"label": _("Estimate"), "fieldname": "estimate", "fieldtype": "Link", "options": "QES Estimate", "width": 140},
		{"label": _("Section"), "fieldname": "section", "fieldtype": "Data", "width": 120},
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Data", "width": 90},
		{"label": _("Description"), "fieldname": "description", "fieldtype": "Data", "width": 220},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Quantity"), "fieldname": "quantity", "fieldtype": "Float", "width": 90},
		{"label": _("Method"), "fieldname": "costing_method", "fieldtype": "Data", "width": 125},
		{"label": _("Activity"), "fieldname": "activity", "fieldtype": "Link", "options": "QES Activity", "width": 130},
		{"label": _("Status"), "fieldname": "cost_status", "fieldtype": "Data", "width": 100},
		{"label": _("Issue"), "fieldname": "calculation_warning", "fieldtype": "Data", "width": 240},
		{"label": _("Source Row"), "fieldname": "source_file_row", "fieldtype": "Int", "width": 85},
		{"label": _("Import Batch"), "fieldname": "import_batch", "fieldtype": "Link", "options": "QES BOQ Import Batch", "width": 120},
	], data
