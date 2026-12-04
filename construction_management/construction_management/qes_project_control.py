from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import cint, now_datetime, nowdate

from construction_management.construction_management.qes_calculation import decimal, money


SENIOR_ROLES = {"System Manager", "QES Senior Management"}
PROJECT_ROLES = {"System Manager", "QES Project Manager", "QES Senior Management"}
EXCEPTION_APPROVERS = {"System Manager", "QES Senior Management"}
CATEGORY_MAP = {
	"Material": "Material", "Labour": "Labour", "Equipment": "Equipment",
	"Subcontract": "Subcontract", "Consumable": "Consumables",
	"Allowance": "Other Site Costs", "Temporary Works": "Other Site Costs",
}


def _require_role(roles, message):
	if not set(frappe.get_roles()).intersection(roles):
		frappe.throw(message, frappe.PermissionError)


def _hash(value):
	payload = json.dumps(value, default=str, sort_keys=True, separators=(",", ":"))
	return hashlib.sha256(payload.encode()).hexdigest()


def po_fingerprint(doc):
	return _hash({
		"company": doc.company,
		"currency": doc.currency,
		"conversion_rate": doc.conversion_rate,
		"items": [{
			"name": row.name, "item": row.item_code, "project": row.project or doc.project,
			"qty": row.qty, "stock_qty": row.stock_qty, "uom": row.uom,
			"base_net_amount": row.base_net_amount,
		} for row in doc.items],
	})


def get_controlled_budget(project):
	if not project:
		return None
	baseline = frappe.db.get_value(
		"QES Awarded Baseline",
		{"project": project, "status": "Approved", "budget_control_enabled": 1},
		["name", "company"], as_dict=True, order_by="approval_date desc",
	)
	if not baseline:
		return None
	budget = frappe.db.get_value(
		"QES Execution Budget",
		{"awarded_baseline": baseline.name, "status": "Approved", "is_current": 1},
		["name", "currency", "conversion_rate"], as_dict=True,
	)
	return budget


def get_item_mapping(item_code):
	rows = frappe.get_all(
		"QES Resource Item Mapping",
		filters={"item": item_code, "active": 1, "parenttype": "QES Estimating Resource"},
		fields=["parent as resource", "stock_uom", "resource_base_uom", "conversion_factor", "specification_equivalence"],
		limit=2,
	)
	if len(rows) != 1:
		return None, _("No unique active QES Resource mapping exists.")
	row = rows[0]
	if row.stock_uom != row.resource_base_uom and (
		decimal(row.conversion_factor) <= 0
		or (decimal(row.conversion_factor) == 1 and not row.specification_equivalence)
	):
		return None, _("The cross-UOM mapping has no evidenced conversion.")
	return row, None


def _approved_lines(budget):
	return frappe.get_all(
		"QES Execution Budget Item",
		filters={"parent": budget, "parenttype": "QES Execution Budget", "parentfield": "items"},
		fields=["name", "resource", "erpnext_item", "budget_category", "uom", "approved_quantity", "approved_amount"],
	)


def _invoice_actuals(project=None, po_detail=None):
	conditions = ["pi.docstatus = 1", "pii.docstatus = 1"]
	values = {}
	if project:
		conditions.append("COALESCE(pii.project, pi.project) = %(project)s")
		values["project"] = project
	if po_detail:
		conditions.append("pii.po_detail = %(po_detail)s")
		values["po_detail"] = po_detail
	rows = frappe.db.sql(
		f"""SELECT pii.name, pi.name AS purchase_invoice, pii.item_code, COALESCE(pii.project, pi.project) AS project, pii.purchase_order, pii.po_detail,
			COALESCE(pii.base_net_amount, 0) AS base_net_amount
		FROM `tabPurchase Invoice Item` pii
		INNER JOIN `tabPurchase Invoice` pi ON pi.name = pii.parent
		WHERE {' AND '.join(conditions)}""",
		values, as_dict=True,
	)
	return rows


def project_exposure(project, budget=None):
	budget = budget or get_controlled_budget(project)
	if not budget:
		return {"budget": None, "lines": [], "unallocated": []}
	budget_name = budget.name if hasattr(budget, "name") else budget
	conversion_rate = decimal(getattr(budget, "conversion_rate", None) or frappe.db.get_value("QES Execution Budget", budget_name, "conversion_rate") or 1)
	if conversion_rate <= 0:
		frappe.throw(_("Execution Budget conversion rate must be greater than zero."))
	lines = _approved_lines(budget_name)
	by_resource = {row.resource: row for row in lines if row.resource}
	result = {row.name: {**row, "open_commitment": Decimal("0"), "actual": Decimal("0")} for row in lines}
	unallocated = []

	po_rows = frappe.db.sql(
		"""SELECT poi.name, poi.item_code, COALESCE(poi.project, po.project) AS project, poi.stock_qty, poi.stock_uom,
			COALESCE(poi.base_net_amount, 0) AS base_net_amount, po.name AS purchase_order
		FROM `tabPurchase Order Item` poi
		INNER JOIN `tabPurchase Order` po ON po.name = poi.parent
		WHERE po.docstatus = 1 AND poi.docstatus = 1 AND COALESCE(poi.project, po.project) = %s""",
		project, as_dict=True,
	)
	for row in po_rows:
		mapping, reason = get_item_mapping(row.item_code)
		line = by_resource.get(mapping.resource) if mapping else None
		actual_base = sum((decimal(x.base_net_amount) for x in _invoice_actuals(po_detail=row.name)), Decimal("0"))
		open_amount = max(decimal(row.base_net_amount) - actual_base, Decimal("0")) / conversion_rate
		if not line:
			unallocated.append({**row, "source_type": "Purchase Order", "source_name": row.purchase_order, "reason": reason or _("No matching resource budget line."), "amount": float(open_amount)})
			continue
		result[line.name]["open_commitment"] += open_amount

	for row in _invoice_actuals(project=project):
		mapping, reason = get_item_mapping(row.item_code)
		line = by_resource.get(mapping.resource) if mapping else None
		if not line:
			unallocated.append({**row, "source_type": "Purchase Invoice", "source_name": row.purchase_invoice, "reason": reason or _("No matching resource budget line."), "amount": float(decimal(row.base_net_amount) / conversion_rate)})
			continue
		result[line.name]["actual"] += decimal(row.base_net_amount) / conversion_rate

	output = []
	for value in result.values():
		exposure = value["actual"] + value["open_commitment"]
		approved = decimal(value["approved_amount"])
		value.update({"total_exposure": exposure, "remaining": approved - exposure, "variance": approved - exposure})
		output.append(value)
	return {"budget": budget_name, "lines": output, "unallocated": unallocated}


def validate_purchase_order_budget(doc, method=None):
	projects = {row.project or doc.project for row in doc.items if row.project or doc.project}
	for project in projects:
		controlled = frappe.db.exists("QES Awarded Baseline", {"project": project, "status": "Approved", "budget_control_enabled": 1})
		budget = get_controlled_budget(project)
		if not budget:
			if controlled:
				message = _("Project {0} has QES budget control enabled but no current approved Execution Budget.").format(project)
				if doc.docstatus == 1:
					frappe.throw(message)
				frappe.msgprint(message, title=_("QES Budget Missing"), indicator="orange")
			continue
		lines = _approved_lines(budget.name)
		by_resource = {row.resource: row for row in lines if row.resource}
		current = project_exposure(project, budget)
		current_by_line = {row["name"]: row for row in current["lines"]}
		proposed = defaultdict(Decimal)
		warnings = []
		for row in doc.items:
			if (row.project or doc.project) != project:
				continue
			mapping, reason = get_item_mapping(row.item_code)
			line = by_resource.get(mapping.resource) if mapping else None
			if not line:
				warnings.append(_("Item {0}: {1}").format(row.item_code, reason or _("No matching approved budget line.")))
				continue
			proposed[line.name] += decimal(row.base_net_amount) / decimal(budget.conversion_rate or 1)
		overruns = []
		for line_name, amount in proposed.items():
			line = current_by_line[line_name]
			overrun = decimal(line["total_exposure"]) + amount - decimal(line["approved_amount"])
			if overrun > 0:
				overruns.append((line, money(overrun)))
		if warnings:
			frappe.msgprint("<br>".join(warnings), title=_("QES Budget Mapping Review"), indicator="orange")
		if not overruns:
			continue
		message = "<br>".join(_("{0}: projected overrun {1}").format(row.get("resource") or row.get("budget_category"), amount) for row, amount in overruns)
		if doc.docstatus == 0:
			frappe.msgprint(message, title=_("QES Budget Overrun"), indicator="orange")
			continue
		approved = frappe.get_all(
			"QES PO Budget Exception",
			filters={"purchase_order": doc.name, "project": project, "approval_status": "Approved", "po_fingerprint": po_fingerprint(doc)},
			pluck="name", limit=1,
		)
		if not approved:
			frappe.throw(_("This QES-controlled Purchase Order exceeds its approved budget and requires an approved, current PO Budget Exception.<br>{0}").format(message))


def build_budget_items(revision):
	snapshot = json.loads(revision.activity_resource_cost_snapshot or "{}")
	resources = defaultdict(lambda: {"quantity": Decimal("0"), "amount": Decimal("0"), "rate_sum": Decimal("0")})
	for row in snapshot.get("resource_costs") or []:
		resource = row.get("resource")
		if not resource:
			continue
		bucket = resources[(resource, row.get("cost_category"), row.get("uom"))]
		bucket["quantity"] += decimal(row.get("estimated_resource_quantity"))
		bucket["amount"] += decimal(row.get("calculated_cost"))
	for (resource, category, uom), values in resources.items():
		amount = money(values["amount"])
		qty = values["quantity"]
		yield {
			"resource": resource, "budget_category": CATEGORY_MAP.get(category, "Other Site Costs"),
			"budget_quantity": float(qty), "uom": uom,
			"budget_unit_rate": float(money(amount / qty)) if qty else 0,
			"budget_amount": float(amount), "approved_quantity": float(qty), "approved_amount": float(amount),
		}

	assumptions = json.loads(revision.calculation_assumptions or "{}")
	for row in assumptions.get("cost_heads") or []:
		if row.get("include_in_tender") and row.get("category") in ("Site Preliminaries", "Site Indirect Cost"):
			amount = money(row.get("computed_amount"))
			yield {"work_package": row.get("category"), "budget_category": "Other Site Costs", "subcategory": row.get("cost_head"), "budget_amount": float(amount), "approved_amount": float(amount)}


def recompute_budget(doc):
	totals = defaultdict(Decimal)
	for row in doc.items:
		if decimal(row.approved_quantity) < 0 or decimal(row.approved_amount) < 0:
			frappe.throw(_("Approved budget quantities and amounts cannot be negative."))
		totals[row.budget_category] += money(row.approved_amount)
	doc.material_budget = float(money(totals["Material"]))
	doc.labour_budget = float(money(totals["Labour"]))
	doc.equipment_budget = float(money(totals["Equipment"]))
	doc.subcontract_budget = float(money(totals["Subcontract"]))
	doc.consumables_budget = float(money(totals["Consumables"]))
	doc.other_approved_cost_allowances = float(money(totals["Other Site Costs"]))
	doc.allocated_site_preliminaries = float(money(sum((decimal(row.approved_amount) for row in doc.items if row.work_package == "Site Preliminaries"), Decimal("0"))))
	doc.total_direct_budget = float(money(sum((totals[x] for x in ("Material", "Labour", "Equipment", "Subcontract", "Consumables")), Decimal("0"))))
	doc.total_execution_budget = float(money(sum(totals.values(), Decimal("0"))))
	doc.snapshot_hash = _hash({"baseline": doc.awarded_baseline, "revision": doc.revision_number, "items": [{"resource": r.resource, "category": r.budget_category, "qty": r.approved_quantity, "rate": r.budget_unit_rate, "amount": r.approved_amount} for r in doc.items]})


def create_initial_budget(baseline):
	revision = frappe.get_doc("QES Estimate Revision", baseline.issued_tender_revision)
	doc = frappe.new_doc("QES Execution Budget")
	doc.update({"company": baseline.company, "project": baseline.project, "customer": baseline.customer, "awarded_baseline": baseline.name, "revision_number": 1, "budget_date": nowdate(), "currency": baseline.contract_currency, "conversion_rate": baseline.currency_conversion_rate or 1, "prepared_by": frappe.session.user, "status": "Draft", "is_current": 0, "revision_reason": _("Initial execution budget generated from awarded cost snapshot.")})
	for item in build_budget_items(revision):
		doc.append("items", item)
	doc.flags.from_award = True
	doc.insert(ignore_permissions=True)
	return doc
