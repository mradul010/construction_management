import frappe
from frappe import _


def execute(filters=None):
	filters = frappe._dict(filters or {})
	conditions = []
	values = {}
	for field in ("resource", "supplier", "source_type", "currency"):
		if filters.get(field):
			conditions.append(f"evidence.`{field}` = %({field})s")
			values[field] = filters[field]
	if filters.get("from_date"):
		conditions.append("evidence.effective_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		conditions.append("evidence.effective_date <= %(to_date)s")
		values["to_date"] = filters.to_date
	where = " and ".join(conditions) if conditions else "1=1"
	data = frappe.db.sql(
		f"""
		select evidence.effective_date as price_date, evidence.supplier, evidence.resource,
			evidence.item, evidence.base_rate as rate, evidence.uom, evidence.currency,
			evidence.normalized_rate, evidence.normalized_uom, evidence.source_type,
			evidence.source_document, evidence.evidence_status as approval_status,
			evidence.is_comparable, evidence.comparison_warning
		from `tabQES Resource Price Evidence` evidence
		where {where}
		order by evidence.effective_date desc, evidence.creation desc
		""",
		values,
		as_dict=True,
	)
	columns = [
		{"label": _("Price Date"), "fieldname": "price_date", "fieldtype": "Date", "width": 105},
		{"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 150},
		{"label": _("Resource"), "fieldname": "resource", "fieldtype": "Link", "options": "QES Estimating Resource", "width": 180},
		{"label": _("ERPNext Item"), "fieldname": "item", "fieldtype": "Link", "options": "Item", "width": 140},
		{"label": _("Rate"), "fieldname": "rate", "fieldtype": "Currency", "options": "currency", "width": 100},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 80},
		{"label": _("Normalized Rate"), "fieldname": "normalized_rate", "fieldtype": "Currency", "options": "currency", "width": 140},
		{"label": _("Normalized UOM"), "fieldname": "normalized_uom", "fieldtype": "Link", "options": "UOM", "width": 110},
		{"label": _("Source"), "fieldname": "source_type", "fieldtype": "Data", "width": 135},
		{"label": _("Evidence Reference"), "fieldname": "source_document", "fieldtype": "Data", "width": 160},
		{"label": _("Status"), "fieldname": "approval_status", "fieldtype": "Data", "width": 90},
		{"label": _("Comparable"), "fieldname": "is_comparable", "fieldtype": "Check", "width": 90},
		{"label": _("Warning"), "fieldname": "comparison_warning", "fieldtype": "Data", "width": 220},
	]
	return columns, data
