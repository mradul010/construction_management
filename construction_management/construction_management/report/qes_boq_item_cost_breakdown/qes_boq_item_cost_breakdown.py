import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Estimate", "report", throw=True)
	filters = frappe._dict(filters or {})
	conditions, values = ["1=1"], {}
	if filters.get("estimate"):
		conditions.append("resource.parent = %(estimate)s")
		values["estimate"] = filters.estimate
	if filters.get("boq_item_key"):
		conditions.append("resource.boq_item_key = %(boq_item_key)s")
		values["boq_item_key"] = filters.boq_item_key
	if filters.get("activity"):
		conditions.append("resource.activity = %(activity)s")
		values["activity"] = filters.activity
	data = frappe.db.sql(
		f"""select resource.parent as estimate, item.item_code, item.description as boq_description,
			allocation.internal_description, resource.activity, resource.activity_version, resource.component_path,
			resource.resource, resource.description, resource.cost_category, resource.estimated_resource_quantity,
			resource.uom, resource.applied_rate, resource.applied_wastage_percent, resource.calculated_cost,
			resource.rate_override, estimate.currency
		from `tabQES Estimate Resource Cost` resource
		inner join `tabQES Estimate` estimate on estimate.name = resource.parent
		left join `tabQES Estimate Activity Allocation` allocation on allocation.parent = resource.parent and allocation.allocation_key = resource.allocation_key
		left join `tabQES Estimate BOQ Item` item on item.parent = resource.parent and item.row_key = resource.boq_item_key
		where {' and '.join(conditions)} order by resource.parent, item.sequence, allocation.idx, resource.idx""",
		values, as_dict=True,
	)
	return [
		{"label": _("Estimate"), "fieldname": "estimate", "fieldtype": "Link", "options": "QES Estimate", "width": 140},
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Data", "width": 90},
		{"label": _("BOQ Item"), "fieldname": "boq_description", "fieldtype": "Data", "width": 190},
		{"label": _("Internal Activity"), "fieldname": "activity", "fieldtype": "Link", "options": "QES Activity", "width": 140},
		{"label": _("Activity Version"), "fieldname": "activity_version", "fieldtype": "Link", "options": "QES Activity Version", "width": 130},
		{"label": _("Component Path"), "fieldname": "component_path", "fieldtype": "Data", "width": 160},
		{"label": _("Resource"), "fieldname": "resource", "fieldtype": "Link", "options": "QES Estimating Resource", "width": 150},
		{"label": _("Component"), "fieldname": "description", "fieldtype": "Data", "width": 170},
		{"label": _("Category"), "fieldname": "cost_category", "fieldtype": "Data", "width": 95},
		{"label": _("Resource Qty"), "fieldname": "estimated_resource_quantity", "fieldtype": "Float", "width": 105},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Applied Rate"), "fieldname": "applied_rate", "fieldtype": "Currency", "options": "currency", "width": 105},
		{"label": _("Wastage %"), "fieldname": "applied_wastage_percent", "fieldtype": "Percent", "width": 90},
		{"label": _("Direct Cost"), "fieldname": "calculated_cost", "fieldtype": "Currency", "options": "currency", "width": 110},
		{"label": _("Override"), "fieldname": "rate_override", "fieldtype": "Check", "width": 75},
	], data
