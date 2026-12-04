from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import cint, now_datetime, nowdate

from construction_management.construction_management.qes_calculation import decimal, money


EDITABLE_STATUSES = {"Draft", "Rejected"}
MANAGER_ROLES = {"System Manager", "QES Estimation Manager"}
SENIOR_ROLES = {"System Manager", "QES Senior Management"}
CATEGORY_FIELDS = {
	"Site Preliminaries": "site_preliminaries",
	"Site Indirect Cost": "site_indirect_cost",
	"Corporate Overhead": "corporate_overhead",
	"Contingency": "contingency",
	"Risk Allowance": "risk_allowance",
}
ALLOCATION_FIELDS = {
	"site_preliminaries": "allocated_preliminaries",
	"site_indirect_cost": "allocated_site_indirect",
	"corporate_overhead": "allocated_overhead",
	"contingency": "allocated_contingency",
	"risk_allowance": "allocated_risk",
}


def canonical_hash(value):
	payload = json.dumps(value, default=str, sort_keys=True, separators=(",", ":"))
	return hashlib.sha256(payload.encode()).hexdigest()


def estimate_cost_payload(estimate):
	return {
		"estimate": estimate.name,
		"currency": estimate.currency,
		"conversion_rate": estimate.conversion_rate,
		"total_direct_cost": estimate.total_direct_cost,
		"items": [
			{
				"key": row.row_key,
				"sequence": row.sequence,
				"type": row.row_type,
				"code": row.item_code,
				"description": row.description,
				"section": row.section,
				"uom": row.uom,
				"quantity": row.quantity,
				"costing_method": row.costing_method,
				"included": row.included_in_total,
				"unit_direct_cost": row.unit_direct_cost,
				"total_direct_cost": row.total_direct_cost,
				"status": row.cost_status,
			}
			for row in estimate.boq_items
		],
	}


def estimate_cost_fingerprint(estimate):
	return canonical_hash(estimate_cost_payload(estimate))


def sync_scenario_from_estimate(scenario, estimate=None):
	estimate = estimate or frappe.get_doc("QES Estimate", scenario.estimate)
	estimate.check_permission("read")
	scenario.estimate_reference = estimate.estimate_number or estimate.name
	scenario.customer = estimate.customer
	scenario.currency = estimate.currency
	scenario.total_direct_cost = estimate.total_direct_cost
	scenario.source_cost_fingerprint = estimate_cost_fingerprint(estimate)
	scenario.source_cost_out_of_date = 0
	old = {row.boq_item_key: row for row in scenario.boq_pricing or []}
	scenario.set("boq_pricing", [])
	for item in estimate.boq_items:
		previous = old.get(item.row_key)
		eligible = int(item.row_type == "Item" and item.included_in_total and item.costing_method not in ("Included", "Unpriced") and decimal(item.quantity) > 0)
		scenario.append(
			"boq_pricing",
			{
				"boq_item_key": item.row_key,
				"sequence": item.sequence,
				"row_type": item.row_type,
				"item_code": item.item_code,
				"section": item.section,
				"description": item.description,
				"uom": item.uom,
				"quantity": item.quantity,
				"eligible_for_pricing": previous.eligible_for_pricing if previous else eligible,
				"original_unit_direct_cost": item.unit_direct_cost,
				"direct_cost": item.total_direct_cost,
				"allocation_weight": previous.allocation_weight if previous else 1,
				"section_weight": previous.section_weight if previous else 1,
				"manual_selling_rate_override": previous.manual_selling_rate_override if previous else 0,
				"manual_selling_rate": previous.manual_selling_rate if previous else 0,
				"override_reason": previous.override_reason if previous else None,
			},
		)


def calculate_scenario(scenario):
	estimate = frappe.get_doc("QES Estimate", scenario.estimate)
	if not scenario.source_cost_fingerprint or not scenario.boq_pricing:
		sync_scenario_from_estimate(scenario, estimate)
	current_source = estimate_cost_fingerprint(estimate)
	scenario.source_cost_out_of_date = int(current_source != scenario.source_cost_fingerprint)
	scenario.estimate_reference = estimate.estimate_number or estimate.name
	scenario.customer = estimate.customer
	scenario.currency = estimate.currency
	scenario.total_direct_cost = float(money(estimate.total_direct_cost if not scenario.source_cost_out_of_date else sum(decimal(row.direct_cost) for row in scenario.boq_pricing if row.eligible_for_pricing)))
	_calculate_cost_heads(scenario)
	_calculate_selling_target(scenario)
	_allocate_boq_pricing(scenario)
	_build_findings(scenario, estimate)
	scenario.calculation_timestamp = now_datetime()
	scenario.calculation_fingerprint = scenario_fingerprint(scenario)
	return scenario


def _calculate_cost_heads(scenario):
	totals = {field: Decimal("0") for field in CATEGORY_FIELDS.values()}
	seen = set()
	direct = decimal(scenario.total_direct_cost)
	for row in scenario.cost_heads:
		row.computed_amount = 0
		if not row.include_in_tender:
			continue
		key = ((row.cost_head or "").strip().lower(), row.category)
		if key in seen:
			frappe.throw(_("Duplicate included commercial cost head: {0} ({1}).").format(row.cost_head, row.category))
		seen.add(key)
		values = _percentage_bases(direct, totals)
		method = row.calculation_method
		if method in ("Fixed Amount", "Manual Allowance"):
			amount = decimal(row.fixed_amount, row.cost_head)
		elif method == "Percentage of Selected Base":
			if not row.percentage_base:
				frappe.throw(_("Cost head {0} requires an explicit Percentage Base.").format(row.cost_head))
			amount = values.get(row.percentage_base, Decimal("0")) * decimal(row.percentage) / Decimal("100")
		elif method == "Monthly Rate × Duration":
			amount = decimal(row.monthly_rate) * decimal(row.duration)
		elif method == "Quantity × Unit Cost":
			amount = decimal(row.quantity) * decimal(row.unit_cost)
		else:
			frappe.throw(_("Unsupported calculation method for {0}.").format(row.cost_head))
		if amount < 0:
			frappe.throw(_("Commercial cost head {0} cannot be negative.").format(row.cost_head))
		row.computed_amount = float(money(amount))
		totals[CATEGORY_FIELDS[row.category]] += money(amount)
	for field, value in totals.items():
		scenario.set(field, float(money(value)))
	scenario.total_estimated_tender_cost = float(money(direct + sum(totals.values(), Decimal("0"))))


def _percentage_bases(direct, totals):
	p = totals["site_preliminaries"]
	i = totals["site_indirect_cost"]
	h = totals["corporate_overhead"]
	c = totals["contingency"]
	return {
		"Direct Cost": direct,
		"Site Preliminaries": p,
		"Site Indirect Cost": i,
		"Direct Cost + Site Preliminaries": direct + p,
		"Direct Cost + Site Preliminaries + Site Indirect Cost": direct + p + i,
		"Subtotal Before Corporate Overhead": direct + p + i,
		"Subtotal Before Contingency": direct + p + i + h,
		"Subtotal Before Risk": direct + p + i + h + c,
	}


def _calculate_selling_target(scenario):
	cost = decimal(scenario.total_estimated_tender_cost)
	if scenario.pricing_method == "Markup":
		markup = decimal(scenario.target_markup_percent)
		if markup < 0:
			frappe.throw(_("Target Markup cannot be negative."))
		selling = cost * (Decimal("1") + markup / Decimal("100"))
	else:
		margin = decimal(scenario.target_margin_percent)
		if margin < 0 or margin >= 100:
			frappe.throw(_("Target Gross Margin must be at least 0 and less than 100 percent."))
		selling = cost / (Decimal("1") - margin / Decimal("100"))
	scenario.total_selling_amount_excluding_vat = float(money(selling))
	_set_profit_and_tax(scenario, money(selling))


def _set_profit_and_tax(scenario, selling):
	cost = decimal(scenario.total_estimated_tender_cost)
	profit = selling - cost
	scenario.total_profit = float(money(profit))
	scenario.calculated_gross_margin_percent = float(money(profit / selling * 100)) if selling else 0
	scenario.calculated_markup_percent = float(money(profit / cost * 100)) if cost else 0
	vat_rate = decimal(scenario.vat_rate) if scenario.apply_vat else Decimal("0")
	if vat_rate < 0:
		frappe.throw(_("VAT Rate cannot be negative."))
	vat = money(selling * vat_rate / Decimal("100"))
	scenario.vat_amount = float(vat)
	scenario.total_tender_amount_including_vat = float(money(selling + vat))


def _allocation_weights(scenario, rows):
	if scenario.allocation_method in ("Proportional Allocation", "Uniform Percentage"):
		weights = [max(decimal(row.direct_cost), Decimal("0")) for row in rows]
	elif scenario.allocation_method == "Weighted Allocation":
		weights = [max(decimal(row.allocation_weight), Decimal("0")) for row in rows]
	else:
		sections = defaultdict(list)
		for row in rows:
			sections[row.section or ""].append(row)
		section_weights = {section: max((decimal(row.section_weight) for row in members), default=Decimal("0")) for section, members in sections.items()}
		total_section_weight = sum(section_weights.values(), Decimal("0"))
		weights = []
		for row in rows:
			members = sections[row.section or ""]
			section_direct = sum(decimal(member.direct_cost) for member in members)
			within = decimal(row.direct_cost) / section_direct if section_direct else Decimal("1") / Decimal(len(members))
			weights.append((section_weights[row.section or ""] / total_section_weight if total_section_weight else Decimal("0")) * within)
	if sum(weights, Decimal("0")) <= 0:
		weights = [Decimal("1") for _ in rows]
	total = sum(weights, Decimal("0"))
	return [weight / total for weight in weights]


def _split_amount(total, shares):
	if not shares:
		return []
	values = [money(total * share) for share in shares]
	values[-1] = money(values[-1] + money(total) - sum(values, Decimal("0")))
	return values


def _allocate_boq_pricing(scenario):
	all_rows = list(scenario.boq_pricing or [])
	rows = [row for row in all_rows if row.eligible_for_pricing and row.row_type == "Item" and decimal(row.quantity) > 0]
	for row in all_rows:
		for field in (*ALLOCATION_FIELDS.values(), "allocated_profit", "final_selling_rate", "final_selling_amount"):
			row.set(field, 0)
		row.below_cost = 0
		row.pricing_warnings = None
	if not rows:
		scenario.reconciliation_difference = scenario.total_selling_amount_excluding_vat
		return
	shares = _allocation_weights(scenario, rows)
	commercial_by_row = [Decimal("0") for _ in rows]
	for source, target in ALLOCATION_FIELDS.items():
		parts = _split_amount(decimal(scenario.get(source)), shares)
		for index, row in enumerate(rows):
			row.set(target, float(parts[index]))
			commercial_by_row[index] += parts[index]
	target = decimal(scenario.total_selling_amount_excluding_vat)
	base_amounts = [money(decimal(row.direct_cost) + commercial_by_row[index] + decimal(scenario.total_profit) * shares[index]) for index, row in enumerate(rows)]
	overrides = {index: money(decimal(row.quantity) * decimal(row.manual_selling_rate)) for index, row in enumerate(rows) if row.manual_selling_rate_override}
	if scenario.override_strategy == "Redistribute Difference" and overrides:
		remaining_indexes = [index for index in range(len(rows)) if index not in overrides]
		remaining = target - sum(overrides.values(), Decimal("0"))
		if remaining < 0:
			frappe.throw(_("Manual selling-rate overrides exceed the target tender selling amount."))
		remaining_shares = [shares[index] for index in remaining_indexes]
		share_total = sum(remaining_shares, Decimal("0"))
		if not remaining_indexes and remaining != 0:
			frappe.throw(_("Manual overrides do not reconcile to the target tender amount."))
		parts = _split_amount(remaining, [value / share_total for value in remaining_shares]) if remaining_indexes else []
		finals = [overrides.get(index) for index in range(len(rows))]
		for position, index in enumerate(remaining_indexes):
			finals[index] = parts[position]
	else:
		finals = [overrides.get(index, base_amounts[index]) for index in range(len(rows))]
	actual_selling = money(sum(finals, Decimal("0")))
	if scenario.override_strategy == "Adjust Tender Total" and overrides:
		scenario.total_selling_amount_excluding_vat = float(actual_selling)
		_set_profit_and_tax(scenario, actual_selling)
	for index, row in enumerate(rows):
		amount = money(finals[index])
		row.final_selling_amount = float(amount)
		row.final_selling_rate = float(money(amount / decimal(row.quantity)))
		row.allocated_profit = float(money(amount - decimal(row.direct_cost) - commercial_by_row[index]))
		row.below_cost = int(amount < decimal(row.direct_cost) + commercial_by_row[index])
		warnings = []
		if row.manual_selling_rate_override and not row.override_reason:
			warnings.append(_("Manual selling rate requires an override reason."))
		if row.below_cost:
			warnings.append(_("Selling amount is below allocated tender cost."))
		row.pricing_warnings = "\n".join(warnings)
	reconciled = sum(decimal(row.final_selling_amount) for row in rows)
	scenario.reconciliation_difference = float(money(decimal(scenario.total_selling_amount_excluding_vat) - reconciled))


def _build_findings(scenario, estimate):
	acknowledged = {(row.code, row.boq_item_key): row.acknowledged for row in scenario.findings or []}
	scenario.set("findings", [])
	def add(severity, code, message, key=None):
		scenario.append("findings", {"severity": severity, "code": code, "message": message, "boq_item_key": key, "acknowledged": acknowledged.get((code, key), 0)})
	if scenario.source_cost_out_of_date:
		add("Blocking Error", "STALE_SOURCE", _("The source Estimate changed after this scenario was calculated. Refresh its cost basis."))
	if estimate.number_of_unpriced_items:
		add("Blocking Error", "UNPRICED_ESTIMATE", _("The source Estimate contains {0} unpriced BOQ item(s).").format(estimate.number_of_unpriced_items))
	if estimate.number_of_items_requiring_review:
		add("Blocking Error", "ESTIMATE_REVIEW", _("The source Estimate contains {0} item(s) requiring cost review.").format(estimate.number_of_items_requiring_review))
	eligible = [row for row in scenario.boq_pricing if row.eligible_for_pricing]
	if not eligible:
		add("Blocking Error", "NO_PAYABLE_ITEMS", _("No payable BOQ items are eligible for selling-price allocation."))
	for row in eligible:
		if decimal(row.quantity) <= 0:
			add("Blocking Error", "INVALID_QUANTITY", _("BOQ item {0} has no positive quantity.").format(row.item_code or row.sequence), row.boq_item_key)
		if decimal(row.direct_cost) <= 0:
			add("Blocking Error", "MISSING_DIRECT_COST", _("BOQ item {0} has no direct cost.").format(row.item_code or row.sequence), row.boq_item_key)
		if row.manual_selling_rate_override and not row.override_reason:
			add("Blocking Error", "OVERRIDE_REASON", _("BOQ item {0} requires an override reason.").format(row.item_code or row.sequence), row.boq_item_key)
		if row.below_cost:
			add("Warning", "BELOW_COST", _("BOQ item {0} is priced below its allocated tender cost.").format(row.item_code or row.sequence), row.boq_item_key)
	if decimal(scenario.total_profit) < 0:
		add("Blocking Error", "NEGATIVE_PROFIT", _("The scenario produces a negative profit."))
	if abs(decimal(scenario.reconciliation_difference)) > Decimal("0.000001"):
		add("Blocking Error", "RECONCILIATION", _("Client BOQ selling amounts do not reconcile to the tender selling amount."))
	if scenario.pricing_method == "Target Gross Margin" and abs(decimal(scenario.calculated_gross_margin_percent) - decimal(scenario.target_margin_percent)) > Decimal("0.01"):
		add("Warning", "MARGIN_DEVIATION", _("Manual overrides changed the achieved gross margin from its target."))
	scenario.blocking_error_count = len([row for row in scenario.findings if row.severity == "Blocking Error"])
	scenario.warning_count = len([row for row in scenario.findings if row.severity == "Warning"])
	scenario.pricing_warnings = "\n".join("{0}: {1}".format(row.severity, row.message) for row in scenario.findings)


def scenario_fingerprint(scenario):
	return canonical_hash({
		"estimate": scenario.estimate,
		"source": scenario.source_cost_fingerprint,
		"cost_heads": [{key: row.get(key) for key in ("cost_head", "category", "calculation_method", "percentage_base", "fixed_amount", "percentage", "duration", "monthly_rate", "quantity", "unit_cost", "computed_amount", "include_in_tender")} for row in scenario.cost_heads],
		"strategy": {key: scenario.get(key) for key in ("pricing_method", "target_markup_percent", "target_margin_percent", "allocation_method", "override_strategy", "apply_vat", "vat_rate")},
		"boq": [{key: row.get(key) for key in ("boq_item_key", "quantity", "direct_cost", "eligible_for_pricing", "allocation_weight", "section_weight", "manual_selling_rate_override", "manual_selling_rate", "override_reason", "final_selling_amount")} for row in scenario.boq_pricing],
		"totals": {key: scenario.get(key) for key in ("total_direct_cost", "total_estimated_tender_cost", "total_profit", "total_selling_amount_excluding_vat", "vat_amount")},
	})


def require_no_blocking_findings(scenario):
	if scenario.blocking_error_count:
		frappe.throw(_("Resolve all blocking pricing findings before continuing."))


def create_approval(scenario, level, assigned_to=None):
	doc = frappe.get_doc({
		"doctype": "QES Tender Approval", "estimate": scenario.estimate, "scenario": scenario.name,
		"requested_by": frappe.session.user, "requested_on": now_datetime(), "approval_level": level,
		"assigned_approver": assigned_to, "decision": "Pending", "scenario_fingerprint": scenario.calculation_fingerprint,
		"approval_audit_details": json.dumps({"status": scenario.scenario_status, "fingerprint": scenario.calculation_fingerprint}, sort_keys=True),
	})
	doc.flags.from_qes_approval = True
	return doc.insert(ignore_permissions=True)


def snapshot_revision(scenario, approval):
	estimate = frappe.get_doc("QES Estimate", scenario.estimate)
	previous = frappe.db.get_value("QES Estimate Revision", {"estimate": estimate.name, "issue_status": "Issued"}, "name", order_by="revision_number desc", for_update=True)
	doc = frappe.new_doc("QES Estimate Revision")
	doc.update({
		"estimate": estimate.name, "selected_pricing_scenario": scenario.name, "approval_reference": approval.name,
		"approved_by": approval.decision_by, "approved_on": approval.decision_date, "issued_by": frappe.session.user,
		"issued_on": now_datetime(), "issue_status": "Issued", "customer": estimate.customer, "currency": scenario.currency,
		"direct_cost_snapshot": scenario.total_direct_cost,
		"commercial_cost_snapshot": float(money(decimal(scenario.total_estimated_tender_cost) - decimal(scenario.total_direct_cost))),
		"tender_selling_amount": scenario.total_selling_amount_excluding_vat, "vat_amount": scenario.vat_amount,
		"tender_amount_including_vat": scenario.total_tender_amount_including_vat, "profit_snapshot": scenario.total_profit,
		"gross_margin_percent": scenario.calculated_gross_margin_percent, "previous_revision": previous or scenario.source_revision,
		"revision_reason": scenario.revision_reason,
		"activity_resource_cost_snapshot": json.dumps({"activity_allocations": [row.as_dict(no_nulls=True) for row in estimate.activity_allocations], "resource_costs": [row.as_dict(no_nulls=True) for row in estimate.resource_costs]}, default=str, sort_keys=True),
		"calculation_assumptions": json.dumps({"scenario_fingerprint": scenario.calculation_fingerprint, "source_cost_fingerprint": scenario.source_cost_fingerprint, "pricing_method": scenario.pricing_method, "target_markup_percent": scenario.target_markup_percent, "target_margin_percent": scenario.target_margin_percent, "allocation_method": scenario.allocation_method, "vat_rate": scenario.vat_rate if scenario.apply_vat else 0, "tender_details": {"company": estimate.company, "tender_reference": estimate.tender_reference, "tender_date": estimate.tender_date, "description": estimate.estimate_title}, "cost_heads": [row.as_dict(no_nulls=True) for row in scenario.cost_heads]}, default=str, sort_keys=True),
	})
	for row in scenario.boq_pricing:
		if row.eligible_for_pricing:
			doc.append("boq_snapshot", {"boq_item_key": row.boq_item_key, "sequence": row.sequence, "item_code": row.item_code, "section": row.section or _("Unsectioned"), "description": row.description, "uom": row.uom, "quantity": row.quantity, "unit_direct_cost": row.original_unit_direct_cost, "direct_cost": row.direct_cost, "selling_rate": row.final_selling_rate, "selling_amount": row.final_selling_amount})
	doc.snapshot_hash = canonical_hash({
		"header": {key: doc.get(key) for key in ("estimate", "selected_pricing_scenario", "approval_reference", "customer", "currency", "direct_cost_snapshot", "commercial_cost_snapshot", "tender_selling_amount", "vat_amount", "profit_snapshot", "previous_revision")},
		"boq": [{key: row.get(key) for key in ("boq_item_key", "sequence", "item_code", "section", "description", "uom", "quantity", "unit_direct_cost", "direct_cost", "selling_rate", "selling_amount")} for row in doc.boq_snapshot],
		"assumptions": doc.calculation_assumptions,
		"costs": doc.activity_resource_cost_snapshot,
	})
	doc.flags.from_qes_issue = True
	doc.insert(ignore_permissions=True)
	if previous:
		frappe.db.set_value("QES Estimate Revision", previous, "issue_status", "Superseded", update_modified=False)
	return doc
