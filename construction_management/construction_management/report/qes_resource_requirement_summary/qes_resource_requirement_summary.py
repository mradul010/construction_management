import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Estimate", "report", throw=True)
	filters = frappe._dict(filters or {})
	conditions, values = ["cost.resource is not null", "cost.resource != ''"], {}
	for field in ("estimate", "resource"):
		if filters.get(field):
			column = "cost.parent" if field == "estimate" else "cost.resource"
			conditions.append(f"{column} = %({field})s")
			values[field] = filters[field]
	data = frappe.db.sql(
		f"""select cost.parent as estimate, cost.resource, master.category, master.sub_category,
			cost.uom, cost.applied_rate, sum(cost.estimated_resource_quantity) as estimated_quantity,
			sum(cost.calculated_cost) as estimated_cost, estimate.currency
		from `tabQES Estimate Resource Cost` cost
		inner join `tabQES Estimate` estimate on estimate.name = cost.parent
		inner join `tabQES Estimating Resource` master on master.name = cost.resource
		where {' and '.join(conditions)}
		group by cost.parent, cost.resource, master.category, master.sub_category, cost.uom, cost.applied_rate, estimate.currency
		order by cost.parent, master.category, cost.resource, cost.applied_rate""",
		values, as_dict=True,
	)
	return [
		{"label": _("Estimate"), "fieldname": "estimate", "fieldtype": "Link", "options": "QES Estimate", "width": 140},
		{"label": _("Resource"), "fieldname": "resource", "fieldtype": "Link", "options": "QES Estimating Resource", "width": 175},
		{"label": _("Category"), "fieldname": "category", "fieldtype": "Link", "options": "BOQ Category", "width": 120},
		{"label": _("Sub Category"), "fieldname": "sub_category", "fieldtype": "Link", "options": "BOQ Category", "width": 120},
		{"label": _("Estimated Quantity"), "fieldname": "estimated_quantity", "fieldtype": "Float", "width": 135},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 80},
		{"label": _("Rate Bucket"), "fieldname": "applied_rate", "fieldtype": "Currency", "options": "currency", "width": 110},
		{"label": _("Estimated Cost"), "fieldname": "estimated_cost", "fieldtype": "Currency", "options": "currency", "width": 125},
	], data
