import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Pricing Scenario", "report", throw=True)
	scenario = (filters or {}).get("scenario")
	if scenario:
		frappe.get_doc("QES Pricing Scenario", scenario).check_permission("read")
	fields = ["item_code", "description", "direct_cost", "allocated_preliminaries", "allocated_site_indirect", "allocated_overhead", "allocated_contingency", "allocated_risk", "allocated_profit", "final_selling_amount"]
	data = frappe.get_all("QES Scenario BOQ Pricing", filters={"parent": scenario, "eligible_for_pricing": 1}, fields=fields, order_by="sequence, idx") if scenario else []
	columns = [{"label": _("Item"), "fieldname": "item_code", "width": 100}, {"label": _("Description"), "fieldname": "description", "width": 250}]
	for field, label in (("direct_cost", "Direct Cost"), ("allocated_preliminaries", "Preliminaries"), ("allocated_site_indirect", "Site Indirect"), ("allocated_overhead", "Overhead"), ("allocated_contingency", "Contingency"), ("allocated_risk", "Risk"), ("allocated_profit", "Profit"), ("final_selling_amount", "Selling Amount")):
		columns.append({"label": _(label), "fieldname": field, "fieldtype": "Currency", "width": 115})
	return columns, data
