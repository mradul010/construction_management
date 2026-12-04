from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import frappe
from frappe import _


MONEY_QUANTUM = Decimal("0.000001")
MAX_CHILD_DEPTH = 3
CATEGORY_KEYS = {
	"Material": "material_cost",
	"Labour": "labour_cost",
	"Equipment": "equipment_cost",
	"Subcontract": "subcontract_cost",
	"Fixed Allowance": "allowance_cost",
	"Percentage Allowance": "allowance_cost",
	"Child Activity": "allowance_cost",
}


def decimal(value, label="Value"):
	try:
		result = Decimal(str(value or 0))
	except (InvalidOperation, TypeError, ValueError):
		frappe.throw(_("{0} must be numeric.").format(label))
	if not result.is_finite():
		frappe.throw(_("{0} must be finite.").format(label))
	return result


def money(value):
	return decimal(value).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def normalize_resource_rate(rate, source_uom, target_uom, conversion_factor=None):
	"""Return a rate per target UOM.

	conversion_factor is target-UOM units represented by one source-UOM unit.
	"""
	rate = decimal(rate, "Rate")
	if rate < 0:
		frappe.throw(_("Rate cannot be negative."))
	if source_uom == target_uom:
		return money(rate)
	factor = decimal(conversion_factor, "Conversion Factor")
	if factor <= 0:
		frappe.throw(_("A positive UOM conversion factor is required for {0} to {1}.").format(source_uom, target_uom))
	return money(rate / factor)


def calculate_productivity_cost(crew_cost, productivity):
	productivity = decimal(productivity, "Productivity")
	if productivity <= 0:
		frappe.throw(_("Productivity must be greater than zero."))
	return money(decimal(crew_cost, "Crew Cost") / productivity)


def calculate_allowance(percentage, base_amount):
	percentage = decimal(percentage, "Allowance Percentage")
	if percentage < 0:
		frappe.throw(_("Allowance percentage cannot be negative."))
	return money(decimal(base_amount) * percentage / Decimal("100"))


def calculate_resource_component(component, percentage_base=Decimal("0"), child_cost=None):
	method = component.calculation_method or "Direct"
	quantity = decimal(component.quantity, "Quantity")
	rate = decimal(component.rate, "Rate")
	wastage = decimal(component.wastage_percent, "Wastage")
	if quantity < 0 or rate < 0 or wastage < 0:
		frappe.throw(_("Quantity, rate, and wastage cannot be negative."))

	adjusted_quantity = quantity
	if component.component_type == "Material":
		adjusted_quantity = quantity * (Decimal("1") + wastage / Decimal("100"))
	base_cost = adjusted_quantity * rate

	if component.component_type == "Percentage Allowance" or method == "Percentage":
		cost = calculate_allowance(component.allowance_percent, percentage_base)
		base_cost = percentage_base
	elif component.component_type == "Child Activity":
		if child_cost is None:
			frappe.throw(_("A released child activity version is required."))
		cost = money(adjusted_quantity * decimal(child_cost))
		base_cost = cost
	elif method == "Fixed" or component.component_type == "Fixed Allowance":
		cost = money(rate)
		base_cost = rate
	elif method == "Productivity":
		cost = money(adjusted_quantity * calculate_productivity_cost(rate, component.productivity))
		base_cost = cost
	elif method in ("Contact Area", "Reusable Formwork"):
		area = decimal(component.contact_area, "Contact Area")
		if area < 0:
			frappe.throw(_("Contact Area cannot be negative."))
		base_cost = area * rate
		if method == "Reusable Formwork":
			reuse_count = decimal(component.reuse_count, "Reuse Count")
			if reuse_count <= 0:
				frappe.throw(_("Reuse Count must be greater than zero for reusable formwork."))
			cost = money(base_cost / reuse_count)
		else:
			cost = money(base_cost)
	else:
		cost = money(adjusted_quantity * rate)

	return {
		"adjusted_quantity": money(adjusted_quantity),
		"base_cost": money(base_cost),
		"total_cost": cost,
	}


def calculate_activity_cost(version, activity_path=None, depth=0):
	if depth > MAX_CHILD_DEPTH:
		frappe.throw(_("Child activities may not exceed {0} levels.").format(MAX_CHILD_DEPTH))
	activity_path = list(activity_path or [])
	if version.activity in activity_path:
		frappe.throw(_("Circular child activity reference detected: {0}.").format(" → ".join(activity_path + [version.activity])))
	activity_path.append(version.activity)

	totals = {key: Decimal("0") for key in set(CATEGORY_KEYS.values())}
	warnings = []
	percentage_rows = []
	for row in version.components or []:
		if row.component_type == "Percentage Allowance" or row.calculation_method == "Percentage":
			percentage_rows.append(row)
			continue
		child_cost = None
		if row.component_type == "Child Activity":
			child = _get_released_child(row.child_activity_version, row.child_activity)
			child_result = calculate_activity_cost(child, activity_path, depth + 1)
			child_cost = child_result["unit_cost"]
			warnings.extend(child_result["warnings"])
		result = calculate_resource_component(row, Decimal("0"), child_cost)
		row.adjusted_quantity = float(result["adjusted_quantity"])
		row.base_cost = float(result["base_cost"])
		row.total_cost = float(result["total_cost"])
		key = CATEGORY_KEYS.get(row.component_type, "allowance_cost")
		totals[key] += result["total_cost"]

	# Percentage rows intentionally run after all non-percentage rows, so their
	# named base is stable and independent of grid order. Allowance totals are
	# never a permitted base, which also prevents circular calculations.
	for row in percentage_rows:
		result = calculate_resource_component(row, _percentage_base(row.percentage_base, totals))
		row.adjusted_quantity = float(result["adjusted_quantity"])
		row.base_cost = float(result["base_cost"])
		row.total_cost = float(result["total_cost"])
		totals["allowance_cost"] += result["total_cost"]

	direct = sum(totals.values(), Decimal("0"))
	output_quantity = decimal(version.output_quantity or 1, "Output Quantity")
	if output_quantity <= 0:
		frappe.throw(_("Output Quantity must be greater than zero."))
	unit_cost = money(direct / output_quantity)
	return {
		**{key: money(value) for key, value in totals.items()},
		"direct_cost": money(direct),
		"unit_cost": unit_cost,
		"output_uom": version.output_uom,
		"warnings": list(dict.fromkeys(warnings)),
	}


def get_activity_cost_breakdown(version_name):
	version = frappe.get_doc("QES Activity Version", version_name)
	version.check_permission("read")
	result = calculate_activity_cost(version)
	result["components"] = [
		{
			"component_type": row.component_type,
			"resource": row.resource,
			"description": row.description,
			"quantity": row.quantity,
			"uom": row.uom,
			"rate": row.rate,
			"total_cost": row.total_cost,
		}
		for row in version.components
	]
	return result


def _percentage_base(base, totals):
	base_map = {
		"Material Cost": totals["material_cost"],
		"Labour Cost": totals["labour_cost"],
		"Equipment Cost": totals["equipment_cost"],
		"Subcontract Cost": totals["subcontract_cost"],
		"Direct Cost Excluding Allowances": totals["material_cost"] + totals["labour_cost"] + totals["equipment_cost"] + totals["subcontract_cost"],
	}
	return base_map.get(base, Decimal("0"))


def _get_released_child(version_name, expected_activity):
	if not version_name:
		frappe.throw(_("Select a Child Activity Version."))
	child = frappe.get_doc("QES Activity Version", version_name)
	if child.docstatus != 1 or child.status != "Released":
		frappe.throw(_("Child Activity Version {0} must be released.").format(version_name))
	if expected_activity and child.activity != expected_activity:
		frappe.throw(_("Child Activity Version does not belong to the selected Child Activity."))
	return child
