import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Pricing Scenario", "report", throw=True)
	filters = frappe._dict(filters or {})
	db_filters = {key: filters[key] for key in ("estimate", "scenario_status") if filters.get(key)}
	if filters.get("scenario"):
		db_filters["name"] = filters.scenario
	if filters.get("status"):
		db_filters["scenario_status"] = filters.status
	fields = ["name", "scenario_name", "estimate", "scenario_status", "currency", "total_direct_cost", "site_preliminaries", "site_indirect_cost", "corporate_overhead", "contingency", "risk_allowance", "total_estimated_tender_cost", "total_profit", "total_selling_amount_excluding_vat", "calculated_gross_margin_percent", "calculated_markup_percent", "vat_amount", "total_tender_amount_including_vat"]
	data = frappe.get_list("QES Pricing Scenario", filters=db_filters, fields=fields, order_by="estimate, creation")
	columns = [{"label": _("Scenario"), "fieldname": "name", "fieldtype": "Link", "options": "QES Pricing Scenario", "width": 150}, {"label": _("Estimate"), "fieldname": "estimate", "fieldtype": "Link", "options": "QES Estimate", "width": 150}, {"label": _("Status"), "fieldname": "scenario_status", "width": 130}]
	for field, label in (("total_direct_cost", "Direct Cost"), ("site_preliminaries", "Preliminaries"), ("site_indirect_cost", "Site Indirect"), ("corporate_overhead", "Overhead"), ("contingency", "Contingency"), ("risk_allowance", "Risk"), ("total_estimated_tender_cost", "Tender Cost"), ("total_profit", "Profit"), ("total_selling_amount_excluding_vat", "Selling Excl. VAT"), ("vat_amount", "VAT"), ("total_tender_amount_including_vat", "Total Incl. VAT")):
		columns.append({"label": _(label), "fieldname": field, "fieldtype": "Currency", "options": "currency", "width": 120})
	columns.extend([{"label": _("Margin %"), "fieldname": "calculated_gross_margin_percent", "fieldtype": "Percent", "width": 90}, {"label": _("Markup %"), "fieldname": "calculated_markup_percent", "fieldtype": "Percent", "width": 90}])
	return columns, data
