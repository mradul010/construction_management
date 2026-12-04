import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Estimate", "report", throw=True)
	filters = frappe._dict(filters or {})
	conditions, values = ["item.row_type = 'Item'", "item.included_in_total = 1"], {}
	if filters.get("estimate"):
		conditions.append("item.parent = %(estimate)s")
		values["estimate"] = filters.estimate
	data = frappe.db.sql(
		f"""select item.parent as estimate, coalesce(nullif(item.section, ''), 'Unsectioned') as section,
			sum(item.material_cost) as material_cost, sum(item.labour_cost) as labour_cost,
			sum(item.equipment_cost) as equipment_cost, sum(item.subcontract_cost) as subcontract_cost,
			sum(item.consumable_cost) as consumable_cost, sum(item.allowance_cost) as allowance_cost,
			sum(item.total_direct_cost) as total_direct_cost, estimate.currency
		from `tabQES Estimate BOQ Item` item inner join `tabQES Estimate` estimate on estimate.name = item.parent
		where {' and '.join(conditions)} group by item.parent, section, estimate.currency order by item.parent, min(item.sequence)""",
		values, as_dict=True,
	)
	columns = [{"label": _("Estimate"), "fieldname": "estimate", "fieldtype": "Link", "options": "QES Estimate", "width": 140}, {"label": _("Section"), "fieldname": "section", "fieldtype": "Data", "width": 170}]
	for field, label in (("material_cost", "Material"), ("labour_cost", "Labour"), ("equipment_cost", "Equipment"), ("subcontract_cost", "Subcontract"), ("consumable_cost", "Consumables"), ("allowance_cost", "Allowances"), ("total_direct_cost", "Total Direct Cost")):
		columns.append({"label": _(label), "fieldname": field, "fieldtype": "Currency", "options": "currency", "width": 120})
	return columns, data
