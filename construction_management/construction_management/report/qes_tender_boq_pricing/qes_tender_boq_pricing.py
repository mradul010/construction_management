import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Pricing Scenario", "report", throw=True)
	scenario = (filters or {}).get("scenario")
	if scenario:
		frappe.get_doc("QES Pricing Scenario", scenario).check_permission("read")
	data = frappe.get_all("QES Scenario BOQ Pricing", filters={"parent": scenario, "parenttype": "QES Pricing Scenario", "eligible_for_pricing": 1}, fields=["item_code", "section", "description", "uom", "quantity", "original_unit_direct_cost", "direct_cost", "final_selling_rate", "final_selling_amount", "below_cost"], order_by="sequence, idx") if scenario else []
	columns = [{"label": _("Item"), "fieldname": "item_code", "width": 100}, {"label": _("Section"), "fieldname": "section", "width": 120}, {"label": _("Description"), "fieldname": "description", "width": 260}, {"label": _("UOM"), "fieldname": "uom", "width": 70}, {"label": _("Quantity"), "fieldname": "quantity", "fieldtype": "Float", "width": 90}, {"label": _("Unit Direct Cost"), "fieldname": "original_unit_direct_cost", "fieldtype": "Currency", "width": 120}, {"label": _("Direct Cost"), "fieldname": "direct_cost", "fieldtype": "Currency", "width": 120}, {"label": _("Selling Rate"), "fieldname": "final_selling_rate", "fieldtype": "Currency", "width": 120}, {"label": _("Selling Amount"), "fieldname": "final_selling_amount", "fieldtype": "Currency", "width": 130}, {"label": _("Below Cost"), "fieldname": "below_cost", "fieldtype": "Check", "width": 90}]
	return columns, data
