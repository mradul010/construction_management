import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Pricing Scenario", "report", throw=True)
	filters = frappe._dict(filters or {})
	db_filters = {"parenttype": "QES Pricing Scenario"}
	allowed = frappe.get_list("QES Pricing Scenario", pluck="name")
	if filters.scenario:
		if filters.scenario not in allowed: raise frappe.PermissionError
		db_filters["parent"] = filters.scenario
	else:
		db_filters["parent"] = ("in", allowed or [""])
	if filters.severity: db_filters["severity"] = filters.severity
	data = frappe.get_all("QES Pricing Finding", filters=db_filters, fields=["parent as scenario", "severity", "code", "boq_item_key", "message", "acknowledged"], order_by="parent, idx")
	columns = [{"label": _("Scenario"), "fieldname": "scenario", "fieldtype": "Link", "options": "QES Pricing Scenario", "width": 150}, {"label": _("Severity"), "fieldname": "severity", "width": 110}, {"label": _("Code"), "fieldname": "code", "width": 120}, {"label": _("BOQ Key"), "fieldname": "boq_item_key", "width": 110}, {"label": _("Finding"), "fieldname": "message", "width": 420}, {"label": _("Acknowledged"), "fieldname": "acknowledged", "fieldtype": "Check", "width": 100}]
	return columns, data
