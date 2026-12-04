import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Estimate", "report", throw=True)
	filters = frappe._dict(filters or {})
	conditions, values = ["1=1"], {}
	for field in ("estimate", "customer", "project", "section"):
		if filters.get(field):
			alias = "item" if field == "section" else "estimate"
			conditions.append(f"{alias}.`{field}` = %({field})s")
			values[field] = filters[field]
	data = frappe.db.sql(
		f"""select estimate.name as estimate, estimate.customer, estimate.project, estimate.tender_reference,
			item.section, item.sub_section, item.floor, item.zone, item.row_type, item.item_code,
			item.description, item.uom, item.quantity, item.costing_method, item.unit_direct_cost,
			item.total_direct_cost, estimate.currency
		from `tabQES Estimate` estimate
		inner join `tabQES Estimate BOQ Item` item on item.parent = estimate.name
		where {' and '.join(conditions)} order by estimate.name, item.sequence, item.idx""",
		values, as_dict=True,
	)
	return [
		{"label": _("Estimate"), "fieldname": "estimate", "fieldtype": "Link", "options": "QES Estimate", "width": 145},
		{"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 140},
		{"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 130},
		{"label": _("Tender"), "fieldname": "tender_reference", "fieldtype": "Data", "width": 110},
		{"label": _("Section"), "fieldname": "section", "fieldtype": "Data", "width": 130},
		{"label": _("Sub Section"), "fieldname": "sub_section", "fieldtype": "Data", "width": 120},
		{"label": _("Floor"), "fieldname": "floor", "fieldtype": "Data", "width": 90},
		{"label": _("Zone"), "fieldname": "zone", "fieldtype": "Data", "width": 90},
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Data", "width": 100},
		{"label": _("Description"), "fieldname": "description", "fieldtype": "Data", "width": 240},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Quantity"), "fieldname": "quantity", "fieldtype": "Float", "width": 90},
		{"label": _("Costing Method"), "fieldname": "costing_method", "fieldtype": "Data", "width": 125},
		{"label": _("Unit Direct Cost"), "fieldname": "unit_direct_cost", "fieldtype": "Currency", "options": "currency", "width": 125},
		{"label": _("Total Direct Cost"), "fieldname": "total_direct_cost", "fieldtype": "Currency", "options": "currency", "width": 135},
	], data
