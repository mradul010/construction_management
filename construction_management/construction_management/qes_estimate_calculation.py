from __future__ import annotations

import json
from collections import defaultdict
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from construction_management.construction_management.qes_calculation import decimal, money
from construction_management.construction_management.doctype.qes_estimating_resource.qes_estimating_resource import validate_category_pair


OVERRIDE_ROLES = {"System Manager", "QES Estimation Manager"}
CATEGORY_FIELD = {
	"Material": "material_cost",
	"Labour": "labour_cost",
	"Equipment": "equipment_cost",
	"Subcontract": "subcontract_cost",
	"Consumable": "consumable_cost",
	"Allowance": "allowance_cost",
}


def calculate_estimate(estimate):
	_prepare_keys(estimate)
	_sync_primary_allocations(estimate)
	_validate_links(estimate)
	_ensure_snapshots(estimate)
	_calculate_allocations(estimate)
	_calculate_boq_items(estimate)
	_calculate_summary(estimate)
	return estimate


def _prepare_keys(estimate):
	for sequence, row in enumerate(estimate.boq_items or [], 1):
		row.row_key = row.row_key or frappe.generate_hash(length=12)
		row.sequence = row.sequence or sequence
	for row in estimate.activity_allocations or []:
		row.allocation_key = row.allocation_key or frappe.generate_hash(length=12)
	for row in estimate.resource_costs or []:
		row.component_key = row.component_key or frappe.generate_hash(length=12)
	valid_items = {row.row_key for row in estimate.boq_items or []}
	valid_allocations = {row.allocation_key for row in estimate.activity_allocations or [] if row.boq_item_key in valid_items}
	estimate.activity_allocations = [row for row in estimate.activity_allocations or [] if row.boq_item_key in valid_items]
	estimate.resource_costs = [row for row in estimate.resource_costs or [] if row.allocation_key in valid_allocations]


def _sync_primary_allocations(estimate):
	by_item = defaultdict(list)
	for allocation in estimate.activity_allocations or []:
		by_item[allocation.boq_item_key].append(allocation)
	for item in estimate.boq_items or []:
		if item.row_type != "Item" or item.costing_method != "Activity Based" or not item.activity:
			continue
		if len(by_item.get(item.row_key, [])) == 1:
			allocation = by_item[item.row_key][0]
			selected_version = item.activity_version or frappe.db.get_value("QES Activity", item.activity, "current_version")
			if allocation.activity != item.activity or (selected_version and allocation.activity_version != selected_version):
				allocation.activity = item.activity
				allocation.activity_version = selected_version
			continue
		if by_item.get(item.row_key):
			continue
		version = item.activity_version or frappe.db.get_value("QES Activity", item.activity, "current_version")
		if not version:
			item.calculation_warning = _("No released Activity Version is selected.")
			continue
		allocation = estimate.append(
			"activity_allocations",
			{
				"allocation_key": frappe.generate_hash(length=12),
				"boq_item_key": item.row_key,
				"activity": item.activity,
				"activity_version": version,
				"internal_description": item.description,
				"allocation_type": "BOQ Quantity",
				"activity_quantity": item.quantity,
				"included_in_client_boq_amount": 1,
				"floor": item.floor,
				"zone": item.zone,
			},
		)
		item.activity_version = version
		by_item[item.row_key].append(allocation)


def _validate_links(estimate):
	items = {row.row_key: row for row in estimate.boq_items or []}
	for row in estimate.boq_items or []:
		if flt(row.quantity) < 0:
			frappe.throw(_("BOQ row {0}: Quantity cannot be negative.").format(row.idx))
		if row.sub_category and not row.category:
			frappe.throw(_("BOQ row {0}: Select Category before Sub Category.").format(row.idx))
		if row.category and row.sub_category:
			validate_category_pair(row.category, row.sub_category)
		elif row.category:
			category = frappe.db.get_value("BOQ Category", row.category, ["is_group", "active"], as_dict=True)
			if not category or not category.is_group or not category.active:
				frappe.throw(_("BOQ row {0}: Category must be an active group.").format(row.idx))
		if flt(row.direct_item_allowance) < 0:
			frappe.throw(_("BOQ row {0}: Direct Item Allowance cannot be negative.").format(row.idx))
	for allocation in estimate.activity_allocations or []:
		if allocation.boq_item_key not in items:
			frappe.throw(_("Activity allocation row {0} references an unknown BOQ Item Key.").format(allocation.idx))
		item = items[allocation.boq_item_key]
		allocation.boq_item_label = "{0} — {1}".format(item.item_code or item.sequence, item.description)
		if flt(allocation.activity_quantity) < 0:
			frappe.throw(_("Activity allocation row {0}: Quantity cannot be negative.").format(allocation.idx))
		version = frappe.db.get_value("QES Activity Version", allocation.activity_version, ["activity", "output_uom", "unit_cost", "currency", "docstatus", "status"], as_dict=True)
		if not version or version.docstatus != 1 or version.status != "Released":
			frappe.throw(_("Activity allocation row {0} requires a released Activity Version.").format(allocation.idx))
		if version.activity != allocation.activity:
			frappe.throw(_("Activity allocation row {0}: Version does not belong to the selected Activity.").format(allocation.idx))
		if version.currency != estimate.currency:
			frappe.throw(_("Activity allocation row {0}: Currency {1} does not match Estimate currency {2}.").format(allocation.idx, version.currency, estimate.currency))
		allocation.activity_uom = version.output_uom
		allocation.original_unit_cost = version.unit_cost
		if allocation.allocation_type == "BOQ Quantity":
			if item.uom and item.uom != version.output_uom:
				frappe.throw(_("BOQ row {0}: UOM {1} is incompatible with Activity output UOM {2}.").format(item.idx, item.uom, version.output_uom))
			allocation.activity_quantity = item.quantity
		if flt(allocation.additional_unit_cost) < 0:
			frappe.throw(_("Activity allocation row {0}: Additional Unit Cost cannot be negative.").format(allocation.idx))


def _ensure_snapshots(estimate):
	existing = defaultdict(list)
	for row in estimate.resource_costs or []:
		existing[row.allocation_key].append(row)
	valid_allocations = {row.allocation_key for row in estimate.activity_allocations or []}
	estimate.resource_costs = [row for row in estimate.resource_costs or [] if row.allocation_key in valid_allocations]
	for allocation in estimate.activity_allocations or []:
		rows = existing.get(allocation.allocation_key, [])
		if rows and all(row.allocation_activity_version == allocation.activity_version for row in rows):
			continue
		if rows and any(_is_resource_override(row) for row in rows):
			frappe.throw(_("Allocation {0} has estimate overrides. Clear them before changing its Activity Version.").format(allocation.boq_item_label))
		if rows:
			estimate.resource_costs = [row for row in estimate.resource_costs if row.allocation_key != allocation.allocation_key]
		for values in snapshot_activity_version(allocation.activity_version):
			values.update({"allocation_key": allocation.allocation_key, "boq_item_key": allocation.boq_item_key, "allocation_activity_version": allocation.activity_version})
			estimate.append("resource_costs", values)


def snapshot_activity_version(version_name, scale=Decimal("1"), path=None, depth=0):
	if depth > 3:
		frappe.throw(_("Activity snapshot nesting exceeds three child levels."))
	version = frappe.get_doc("QES Activity Version", version_name)
	path = list(path or []) + [version.activity]
	result = []
	for component in version.components:
		if component.component_type == "Child Activity":
			child = frappe.get_doc("QES Activity Version", component.child_activity_version)
			child_scale = scale * decimal(component.quantity) / decimal(child.output_quantity or 1)
			result.extend(snapshot_activity_version(child.name, child_scale, path + ["row-{0}".format(component.idx)], depth + 1))
			continue
		component_type = component.component_type
		category = _cost_category(component_type, component.resource)
		method = component.calculation_method or "Direct"
		quantity = decimal(component.quantity) * scale
		rate = decimal(component.rate)
		original_cost = decimal(component.total_cost) * scale
		if method == "Percentage" or component_type == "Percentage Allowance":
			method = "Percentage"
			quantity = Decimal("1")
			rate = Decimal("0")
		elif method == "Fixed" or component_type == "Fixed Allowance":
			method = "Fixed Snapshot"
			quantity = Decimal("1")
			rate = original_cost
		elif method in ("Contact Area", "Reusable Formwork"):
			area = decimal(component.contact_area) * scale
			quantity = area
			rate = original_cost / area if area else Decimal("0")
			method = "Direct"
		result.append(
			{
				"component_key": frappe.generate_hash(length=12),
				"activity": version.activity,
				"activity_version": version.name,
				"component_path": " / ".join(path),
				"component_type": component_type,
				"cost_category": category,
				"resource": component.resource,
				"description": component.description,
				"calculation_method": method,
				"original_quantity": float(quantity),
				"applied_quantity": float(quantity),
				"uom": component.uom,
				"original_rate": float(rate),
				"applied_rate": float(rate),
				"original_wastage_percent": component.wastage_percent,
				"applied_wastage_percent": component.wastage_percent,
				"original_productivity": component.productivity,
				"applied_productivity": component.productivity,
				"original_allowance_percent": component.allowance_percent,
				"applied_allowance_percent": component.allowance_percent,
				"percentage_base": component.percentage_base,
				"original_component_cost": float(original_cost),
			}
		)
	return result


def _calculate_allocations(estimate):
	resources = defaultdict(list)
	for row in estimate.resource_costs or []:
		resources[row.allocation_key].append(row)
	for allocation in estimate.activity_allocations or []:
		version_output = decimal(frappe.db.get_value("QES Activity Version", allocation.activity_version, "output_quantity") or 1)
		multiplier = decimal(allocation.activity_quantity) / version_output
		totals = defaultdict(lambda: Decimal("0"))
		base_costs = {}
		path_totals = defaultdict(lambda: defaultdict(lambda: Decimal("0")))
		allocation_rows = resources.get(allocation.allocation_key, [])
		for row in allocation_rows:
			_validate_resource_override(row)
			if row.calculation_method == "Percentage":
				continue
			base_cost, resource_quantity = _calculate_resource_row(row)
			base_costs[row.component_key] = base_cost
			path_totals[row.component_path][row.cost_category] += base_cost
			row.estimated_resource_quantity = float(money(resource_quantity * multiplier)) if row.resource else 0
		for row in allocation_rows:
			if row.calculation_method != "Percentage":
				continue
			if decimal(row.applied_allowance_percent, "Applied Allowance Percentage") < 0:
				frappe.throw(_("Allowance percentage cannot be negative for {0}.").format(row.description))
			base = _estimate_percentage_base(row.percentage_base, path_totals[row.component_path])
			base_costs[row.component_key] = base * decimal(row.applied_allowance_percent) / Decimal("100")
			row.estimated_resource_quantity = 0
		for row in allocation_rows:
			base_cost = base_costs.get(row.component_key, Decimal("0"))
			row.calculated_cost = float(money(base_cost * multiplier))
			totals[CATEGORY_FIELD[row.cost_category]] += decimal(row.calculated_cost)
		_validate_allocation_override(allocation)
		additional = decimal(allocation.additional_unit_cost) * decimal(allocation.activity_quantity)
		totals["allowance_cost"] += additional
		for field in CATEGORY_FIELD.values():
			allocation.set(field, float(money(totals[field])))
		allocation.activity_total_cost = float(money(sum(totals.values(), Decimal("0"))))
		allocation.calculated_unit_cost = float(money(decimal(allocation.activity_total_cost) / decimal(allocation.activity_quantity))) if decimal(allocation.activity_quantity) > 0 else 0


def _calculate_resource_row(row):
	quantity = decimal(row.applied_quantity, "Applied Quantity")
	rate = decimal(row.applied_rate, "Applied Rate")
	wastage = decimal(row.applied_wastage_percent, "Applied Wastage")
	if quantity < 0 or rate < 0 or wastage < 0:
		frappe.throw(_("Estimate resource quantities, rates, and wastage cannot be negative."))
	adjusted_quantity = quantity * (Decimal("1") + wastage / Decimal("100")) if row.cost_category in ("Material", "Consumable") else quantity
	if row.calculation_method == "Fixed Snapshot":
		return rate, Decimal("0")
	if row.calculation_method == "Productivity":
		productivity = decimal(row.applied_productivity, "Applied Productivity")
		if productivity <= 0:
			frappe.throw(_("Productivity must be greater than zero for {0}.").format(row.description))
		return adjusted_quantity * rate / productivity, adjusted_quantity
	return adjusted_quantity * rate, adjusted_quantity


def _estimate_percentage_base(base_name, totals):
	material = totals["Material"] + totals["Consumable"]
	base_map = {
		"Material Cost": material,
		"Labour Cost": totals["Labour"],
		"Equipment Cost": totals["Equipment"],
		"Subcontract Cost": totals["Subcontract"],
		"Direct Cost Excluding Allowances": material + totals["Labour"] + totals["Equipment"] + totals["Subcontract"],
	}
	return base_map.get(base_name, Decimal("0"))


def _calculate_boq_items(estimate):
	allocations = defaultdict(list)
	for row in estimate.activity_allocations or []:
		if row.included_in_client_boq_amount:
			allocations[row.boq_item_key].append(row)
	for item in estimate.boq_items or []:
		_reset_item_costs(item)
		warnings = []
		if item.row_type == "Heading":
			item.cost_status = "Heading"
			item.included_in_total = 0
			continue
		if item.costing_method == "Included":
			item.cost_status = "Included"
			item.included_in_total = 0
			continue
		item.included_in_total = 1
		quantity = decimal(item.quantity)
		if quantity <= 0:
			warnings.append(_("Quantity must be greater than zero."))
		if item.costing_method == "Activity Based":
			rows = allocations.get(item.row_key, [])
			if not rows:
				warnings.append(_("No included activity allocation is assigned."))
			for allocation in rows:
				for field in CATEGORY_FIELD.values():
					item.set(field, float(money(decimal(item.get(field)) + decimal(allocation.get(field)))))
		elif item.costing_method in ("Manual Direct Cost", "Allowance / Lump Sum"):
			if flt(item.manual_unit_cost) < 0:
				frappe.throw(_("BOQ row {0}: Manual Unit Cost cannot be negative.").format(item.idx))
			if flt(item.manual_unit_cost) == 0:
				warnings.append(_("Manual Unit Cost is missing or zero."))
			category = "Allowance" if item.costing_method == "Allowance / Lump Sum" else (item.manual_cost_category or "Allowance")
			item.set(CATEGORY_FIELD[category], float(money(quantity * decimal(item.manual_unit_cost))))
		elif item.costing_method == "Unpriced":
			warnings.append(_("Item is intentionally unpriced."))
		if not item.uom:
			warnings.append(_("UOM is missing."))

		if (item.costing_method in ("Manual Direct Cost", "Allowance / Lump Sum") or flt(item.direct_item_allowance)) and not item.manual_cost_reason:
			frappe.throw(_("BOQ row {0}: Manual Cost / Allowance Reason is required.").format(item.idx))
		item.allowance_cost = float(money(decimal(item.allowance_cost) + decimal(item.direct_item_allowance)))
		total = sum(decimal(item.get(field)) for field in CATEGORY_FIELD.values())
		if item.unit_cost_override:
			_validate_item_override(item)
			overridden_total = quantity * decimal(item.override_unit_cost)
			item.allowance_cost = float(money(decimal(item.allowance_cost) + overridden_total - total))
			total = overridden_total
		item.total_direct_cost = float(money(total))
		if item.costing_method == "Activity Based" and total <= 0:
			warnings.append(_("Assigned activities have no calculated direct cost."))
		item.unit_direct_cost = float(money(total / quantity)) if quantity > 0 else 0
		item.calculation_warning = "\n".join(warnings)
		item.requires_review = int(bool(warnings))
		item.cost_status = "Unpriced" if item.costing_method == "Unpriced" else ("Review Required" if item.requires_review else "Costed")


def _calculate_summary(estimate):
	totals = {field: Decimal("0") for field in CATEGORY_FIELD.values()}
	quantity_summary = defaultdict(lambda: Decimal("0"))
	estimate.number_of_boq_items = 0
	estimate.number_of_costed_items = 0
	estimate.number_of_unpriced_items = 0
	estimate.number_of_items_requiring_review = 0
	section_totals = defaultdict(lambda: Decimal("0"))
	for item in estimate.boq_items or []:
		if item.row_type != "Item":
			continue
		estimate.number_of_boq_items += 1
		if item.uom and decimal(item.quantity) > 0:
			quantity_summary[item.uom] += decimal(item.quantity)
		if item.cost_status == "Unpriced" or item.costing_method == "Unpriced":
			estimate.number_of_unpriced_items += 1
		if item.cost_status == "Costed":
			estimate.number_of_costed_items += 1
		if item.requires_review:
			estimate.number_of_items_requiring_review += 1
		if item.included_in_total:
			for field in CATEGORY_FIELD.values():
				totals[field] += decimal(item.get(field))
			section_totals[item.section or _("Unsectioned")] += decimal(item.total_direct_cost)
	for field, value in totals.items():
		estimate.set(f"total_{field}", float(money(value)))
	estimate.total_direct_cost = float(money(sum(totals.values(), Decimal("0"))))
	estimate.total_boq_quantity_summary = json.dumps({uom: float(money(qty)) for uom, qty in sorted(quantity_summary.items())}, sort_keys=True)
	estimate.section_cost_summary = json.dumps({section: float(money(cost)) for section, cost in sorted(section_totals.items())}, sort_keys=True)
	if estimate.status == "Costing Completed" and (estimate.number_of_unpriced_items or estimate.number_of_items_requiring_review):
		frappe.throw(_("Resolve all unpriced and review-required BOQ items before marking Costing Completed."))


def _reset_item_costs(item):
	for field in (*CATEGORY_FIELD.values(), "unit_direct_cost", "total_direct_cost"):
		item.set(field, 0)
	item.calculation_warning = None
	item.requires_review = 0


def _cost_category(component_type, resource=None):
	if component_type == "Material" and resource and frappe.db.get_value("QES Estimating Resource", resource, "resource_type") == "Consumable":
		return "Consumable"
	return component_type if component_type in ("Material", "Labour", "Equipment", "Subcontract") else "Allowance"


def _is_resource_override(row):
	return any(
		flt(row.get(applied)) != flt(row.get(original))
		for original, applied in (
			("original_quantity", "applied_quantity"),
			("original_rate", "applied_rate"),
			("original_wastage_percent", "applied_wastage_percent"),
			("original_productivity", "applied_productivity"),
			("original_allowance_percent", "applied_allowance_percent"),
		)
	)


def _validate_resource_override(row):
	overridden = _is_resource_override(row)
	row.rate_override = int(overridden)
	if not overridden:
		return
	_require_override_permission()
	if not row.override_reason:
		frappe.throw(_("Resource component {0} requires an Override Reason.").format(row.description))
	row.override_by = row.override_by or frappe.session.user
	row.override_on = row.override_on or now_datetime()


def _validate_allocation_override(row):
	if not flt(row.additional_unit_cost):
		return
	_require_override_permission()
	if not row.additional_cost_reason:
		frappe.throw(_("Allocation {0} requires an Additional Cost / Override Reason.").format(row.boq_item_label))
	row.override_by = row.override_by or frappe.session.user
	row.override_on = row.override_on or now_datetime()


def _validate_item_override(row):
	_require_override_permission()
	if flt(row.override_unit_cost) < 0:
		frappe.throw(_("Override Unit Cost cannot be negative."))
	if not row.override_reason:
		frappe.throw(_("BOQ row {0} requires an Override Reason.").format(row.idx))
	row.override_by = row.override_by or frappe.session.user
	row.override_on = row.override_on or now_datetime()


def _require_override_permission():
	if not OVERRIDE_ROLES.intersection(frappe.get_roles()):
		frappe.throw(_("Only a QES Estimation Manager or System Manager can apply estimate-specific overrides."), frappe.PermissionError)
