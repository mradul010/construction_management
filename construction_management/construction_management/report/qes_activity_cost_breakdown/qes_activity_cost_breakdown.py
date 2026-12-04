import frappe
from frappe import _


def execute(filters=None):
	filters = frappe._dict(filters or {})
	conditions = []
	values = {}
	if filters.get("activity"):
		conditions.append("version.activity = %(activity)s")
		values["activity"] = filters.activity
	if filters.get("version"):
		conditions.append("version.name = %(version)s")
		values["version"] = filters.version
	where = " and ".join(conditions) if conditions else "1=1"
	data = frappe.db.sql(
		f"""
		select version.activity, version.name as version, component.idx, component.component_type,
			component.resource, component.child_activity, component.description, component.quantity,
			component.adjusted_quantity, component.uom, component.rate, component.wastage_percent,
			component.allowance_percent, component.total_cost, version.unit_cost, version.currency
		from `tabQES Activity Version` version
		inner join `tabQES Activity Component` component on component.parent = version.name
		where {where}
		order by version.activity, version.version_number desc, component.idx
		""",
		values,
		as_dict=True,
	)
	columns = [
		{"label": _("Activity"), "fieldname": "activity", "fieldtype": "Link", "options": "QES Activity", "width": 150},
		{"label": _("Version"), "fieldname": "version", "fieldtype": "Link", "options": "QES Activity Version", "width": 130},
		{"label": _("Cost Category"), "fieldname": "component_type", "fieldtype": "Data", "width": 130},
		{"label": _("Resource"), "fieldname": "resource", "fieldtype": "Link", "options": "QES Estimating Resource", "width": 150},
		{"label": _("Component"), "fieldname": "description", "fieldtype": "Data", "width": 190},
		{"label": _("Quantity"), "fieldname": "quantity", "fieldtype": "Float", "width": 90},
		{"label": _("Adjusted Qty"), "fieldname": "adjusted_quantity", "fieldtype": "Float", "width": 105},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 75},
		{"label": _("Rate"), "fieldname": "rate", "fieldtype": "Currency", "options": "currency", "width": 100},
		{"label": _("Wastage %"), "fieldname": "wastage_percent", "fieldtype": "Percent", "width": 90},
		{"label": _("Allowance %"), "fieldname": "allowance_percent", "fieldtype": "Percent", "width": 100},
		{"label": _("Calculated Cost"), "fieldname": "total_cost", "fieldtype": "Currency", "options": "currency", "width": 125},
		{"label": _("Total Unit Cost"), "fieldname": "unit_cost", "fieldtype": "Currency", "options": "currency", "width": 125},
	]
	return columns, data
