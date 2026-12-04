import json

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, nowdate

from construction_management.construction_management.qes_commercial import EDITABLE_STATUSES, MANAGER_ROLES, SENIOR_ROLES, calculate_scenario, create_approval, require_no_blocking_findings, snapshot_revision, sync_scenario_from_estimate


class QESPricingScenario(Document):
	def before_insert(self):
		self.scenario_status = "Draft"
		self.prepared_by = self.prepared_by or frappe.session.user
		self.pricing_date = self.pricing_date or nowdate()
		if self.estimate:
			sync_scenario_from_estimate(self)

	def validate(self):
		stored_status = frappe.db.get_value(self.doctype, self.name, "scenario_status") if not self.is_new() else None
		if stored_status in ("Approved", "Issued") and not self.flags.allow_commercial_transition:
			frappe.throw(_("Approved or issued pricing scenarios are immutable. Create a new scenario or tender revision."))
		if stored_status and stored_status not in EDITABLE_STATUSES and not self.flags.allow_commercial_transition:
			frappe.throw(_("Use the controlled review and approval actions to change this scenario."))
		if not self.flags.allow_commercial_transition and any(row.manual_selling_rate_override for row in self.boq_pricing) and not MANAGER_ROLES.intersection(_roles()):
			frappe.throw(_("Only an Estimation Manager can apply manual client selling-rate overrides."), frappe.PermissionError)
		calculate_scenario(self)

	def on_trash(self):
		if self.scenario_status not in EDITABLE_STATUSES or frappe.db.exists("QES Tender Approval", {"scenario": self.name}):
			frappe.throw(_("Reviewed, approved, or issued pricing scenarios cannot be deleted."))


def _roles():
	return set(frappe.get_roles())


def _user_has_any_role(user, roles):
	if not user:
		return True
	return bool(frappe.db.exists("Has Role", {"parent": user, "role": ("in", list(roles))}))


def _save_transition(doc):
	doc.flags.allow_commercial_transition = True
	doc.save(ignore_permissions=True)
	return doc


def _clear_selected(estimate, exclude=None):
	for name in frappe.get_all("QES Pricing Scenario", filters={"estimate": estimate, "is_selected_scenario": 1}, pluck="name"):
		if name != exclude:
			frappe.db.set_value("QES Pricing Scenario", name, "is_selected_scenario", 0, update_modified=False)


@frappe.whitelist()
def create_pricing_scenario(estimate, scenario_name=None):
	frappe.has_permission("QES Pricing Scenario", "create", throw=True)
	estimate_doc = frappe.get_doc("QES Estimate", estimate)
	estimate_doc.check_permission("read")
	doc = frappe.new_doc("QES Pricing Scenario")
	doc.estimate = estimate_doc.name
	doc.scenario_name = scenario_name or _("Standard Pricing")
	doc.insert()
	return doc.name


@frappe.whitelist()
def duplicate_scenario(scenario):
	source = frappe.get_doc("QES Pricing Scenario", scenario)
	source.check_permission("read")
	frappe.has_permission("QES Pricing Scenario", "create", throw=True)
	doc = frappe.copy_doc(source)
	doc.name = None
	doc.scenario_name = _("{0} Copy").format(source.scenario_name)
	doc.scenario_status = "Draft"
	doc.prepared_by = frappe.session.user
	doc.approval_reference = None
	doc.approved_by = None
	doc.approved_on = None
	doc.issued_revision = None
	doc.is_selected_scenario = 0
	doc.insert()
	return doc.name


@frappe.whitelist()
def refresh_cost_basis(scenario):
	doc = frappe.get_doc("QES Pricing Scenario", scenario)
	doc.check_permission("write")
	if doc.scenario_status not in EDITABLE_STATUSES:
		frappe.throw(_("Only Draft or Rejected scenarios can refresh their source cost basis."))
	sync_scenario_from_estimate(doc)
	doc.save()
	return doc.name


@frappe.whitelist()
def select_scenario(scenario):
	doc = frappe.get_doc("QES Pricing Scenario", scenario)
	doc.check_permission("write")
	_clear_selected(doc.estimate, doc.name)
	doc.db_set("is_selected_scenario", 1, update_modified=False)
	return doc.name


@frappe.whitelist()
def submit_for_review(scenario):
	doc = frappe.get_doc("QES Pricing Scenario", scenario)
	doc.check_permission("write")
	if doc.scenario_status not in EDITABLE_STATUSES:
		frappe.throw(_("Only Draft or Rejected scenarios can be submitted for review."))
	calculate_scenario(doc)
	require_no_blocking_findings(doc)
	if not _user_has_any_role(doc.assigned_reviewer, MANAGER_ROLES):
		frappe.throw(_("Assigned Reviewer must be an Estimation Manager or System Manager."))
	approval = create_approval(doc, "Internal Review", doc.assigned_reviewer)
	doc.scenario_status = "Internal Review"
	_save_transition(doc)
	return approval.name


@frappe.whitelist()
def manager_decision(scenario, decision, comments=None):
	if not MANAGER_ROLES.intersection(_roles()):
		frappe.throw(_("Only an Estimation Manager can complete internal review."), frappe.PermissionError)
	doc = frappe.get_doc("QES Pricing Scenario", scenario)
	doc.check_permission("write")
	if doc.scenario_status != "Internal Review":
		frappe.throw(_("Scenario is not awaiting internal review."))
	calculate_scenario(doc)
	require_no_blocking_findings(doc)
	approval_name = frappe.db.get_value("QES Tender Approval", {"scenario": doc.name, "approval_level": "Internal Review", "decision": "Pending"}, "name", order_by="creation desc")
	if not approval_name:
		frappe.throw(_("Pending internal review record was not found."))
	assigned_reviewer = frappe.db.get_value("QES Tender Approval", approval_name, "assigned_approver")
	if assigned_reviewer and assigned_reviewer != frappe.session.user and "System Manager" not in _roles():
		frappe.throw(_("This review is assigned to {0}.").format(assigned_reviewer), frappe.PermissionError)
	decision = "Recommended" if decision == "Recommend" else "Changes Requested"
	frappe.db.set_value("QES Tender Approval", approval_name, {"decision": decision, "decision_by": frappe.session.user, "decision_date": now_datetime(), "decision_comments": comments}, update_modified=False)
	if decision == "Recommended":
		if not _user_has_any_role(doc.assigned_senior_management, SENIOR_ROLES):
			frappe.throw(_("Assigned Senior Management user does not have the required role."))
		senior = create_approval(doc, "Senior Management", doc.assigned_senior_management)
		doc.scenario_status = "Senior Approval Pending"
	else:
		doc.scenario_status = "Rejected"
		doc.approval_reference = None
	_save_transition(doc)
	return senior.name if decision == "Recommended" else approval_name


@frappe.whitelist()
def senior_decision(scenario, decision, comments=None, acknowledge_warnings=0):
	if not SENIOR_ROLES.intersection(_roles()):
		frappe.throw(_("Only Senior Management can approve or reject tender pricing."), frappe.PermissionError)
	doc = frappe.get_doc("QES Pricing Scenario", scenario)
	doc.check_permission("write")
	if doc.scenario_status != "Senior Approval Pending":
		frappe.throw(_("Scenario is not awaiting senior approval."))
	if doc.prepared_by == frappe.session.user and "System Manager" not in _roles():
		frappe.throw(_("You cannot approve pricing that you prepared."), frappe.PermissionError)
	calculate_scenario(doc)
	require_no_blocking_findings(doc)
	if doc.warning_count and not int(acknowledge_warnings):
		frappe.throw(_("Explicit acknowledgement of pricing warnings is required."))
	if int(acknowledge_warnings):
		for finding in doc.findings:
			if finding.severity == "Warning":
				finding.acknowledged = 1
	approval_name = frappe.db.get_value("QES Tender Approval", {"scenario": doc.name, "approval_level": "Senior Management", "decision": "Pending"}, "name", order_by="creation desc")
	approval = frappe.get_doc("QES Tender Approval", approval_name)
	if approval.assigned_approver and approval.assigned_approver != frappe.session.user and "System Manager" not in _roles():
		frappe.throw(_("This approval is assigned to {0}.").format(approval.assigned_approver), frappe.PermissionError)
	if approval.scenario_fingerprint != doc.calculation_fingerprint:
		frappe.throw(_("Scenario content changed after approval was requested. Submit it again."))
	decision_map = {"Approve": "Approved", "Reject": "Rejected", "Request Changes": "Changes Requested"}
	if decision not in decision_map:
		frappe.throw(_("Invalid senior management decision."))
	stored_decision = decision_map[decision]
	frappe.db.set_value("QES Tender Approval", approval.name, {"decision": stored_decision, "decision_by": frappe.session.user, "decision_date": now_datetime(), "decision_comments": comments}, update_modified=False)
	if decision == "Approve":
		doc.scenario_status = "Approved"
		doc.approval_reference = approval.name
		doc.approved_by = frappe.session.user
		doc.approved_on = now_datetime()
	else:
		doc.scenario_status = "Rejected"
		doc.approval_reference = None
		doc.approved_by = None
		doc.approved_on = None
	_save_transition(doc)
	return approval.name


@frappe.whitelist()
def issue_tender(scenario):
	if not SENIOR_ROLES.intersection(_roles()):
		frappe.throw(_("Only Senior Management can authorize tender issuance."), frappe.PermissionError)
	doc = frappe.get_doc("QES Pricing Scenario", scenario)
	doc.check_permission("write")
	if doc.scenario_status != "Approved" or not doc.approval_reference:
		frappe.throw(_("Only an approved scenario can be issued."))
	calculate_scenario(doc)
	require_no_blocking_findings(doc)
	approval = frappe.get_doc("QES Tender Approval", doc.approval_reference)
	if approval.decision != "Approved" or approval.scenario_fingerprint != doc.calculation_fingerprint:
		frappe.throw(_("The senior approval does not match the current scenario calculation."))
	revision = snapshot_revision(doc, approval)
	_clear_selected(doc.estimate, doc.name)
	doc.scenario_status = "Issued"
	doc.is_selected_scenario = 1
	doc.issued_revision = revision.name
	_save_transition(doc)
	return revision.name


@frappe.whitelist()
def create_scenario_from_revision(revision, reason):
	if not reason:
		frappe.throw(_("Revision Reason is required."))
	source = frappe.get_doc("QES Estimate Revision", revision)
	source.check_permission("read")
	old = frappe.get_doc("QES Pricing Scenario", source.selected_pricing_scenario)
	doc = frappe.copy_doc(old)
	doc.name = None
	doc.scenario_name = _("Revision {0} Pricing").format(source.revision_number + 1)
	doc.scenario_status = "Draft"
	doc.source_revision = source.name
	doc.revision_reason = reason
	doc.prepared_by = frappe.session.user
	doc.approval_reference = doc.approved_by = doc.approved_on = doc.issued_revision = None
	doc.is_selected_scenario = 0
	doc.insert()
	return doc.name
