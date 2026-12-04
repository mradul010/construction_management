import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, now_datetime, nowdate

from construction_management.construction_management.qes_project_control import PROJECT_ROLES, SENIOR_ROLES, _require_role, project_exposure, recompute_budget


class QESExecutionBudget(Document):
	def before_insert(self):
		if not (self.flags.from_award or self.flags.from_budget_revision):
			frappe.throw(_("Execution Budgets must be created from an approved award or controlled revision."), frappe.PermissionError)
		self.prepared_by = frappe.session.user
		if not self.revision_number:
			frappe.db.get_value("QES Awarded Baseline", self.awarded_baseline, "name", for_update=True)
			latest = frappe.db.get_value(self.doctype, {"awarded_baseline":self.awarded_baseline}, "revision_number", order_by="revision_number desc", for_update=True)
			self.revision_number = cint(latest) + 1

	def validate(self):
		old_status = None if self.is_new() else frappe.db.get_value(self.doctype, self.name, "status")
		if old_status in ("Approved", "Superseded"):
			frappe.throw(_("Approved and superseded execution budgets are immutable."))
		if self.revision_number > 1 and not self.revision_reason:
			frappe.throw(_("A budget revision reason is required."))
		recompute_budget(self)

	def after_insert(self):
		if self.budget_number != self.name: self.db_set("budget_number", self.name, update_modified=False)

	def on_trash(self):
		if self.status not in ("Draft", "Rejected"): frappe.throw(_("Only Draft or Rejected budgets can be deleted."))


@frappe.whitelist()
def submit_for_approval(name):
	doc=frappe.get_doc("QES Execution Budget",name); doc.check_permission("write")
	if doc.status not in ("Draft","Rejected"): frappe.throw(_("Only a Draft or Rejected budget can be submitted."))
	doc.save(); doc.db_set("status","Pending Approval"); return doc.name


@frappe.whitelist()
def approve(name):
	_require_role(SENIOR_ROLES, _("Senior Management approval is required."))
	doc=frappe.get_doc("QES Execution Budget",name)
	if doc.status!="Pending Approval": frappe.throw(_("Budget is not pending approval."))
	if doc.prepared_by==frappe.session.user: frappe.throw(_("You cannot approve your own budget."))
	frappe.db.set_value("QES Execution Budget", {"awarded_baseline":doc.awarded_baseline,"status":"Approved","is_current":1,"name":("!=",doc.name)}, {"status":"Superseded","is_current":0}, update_modified=False)
	doc.db_set({"status":"Approved","is_current":1,"approved_by":frappe.session.user,"approval_date":now_datetime()})
	return doc.name


@frappe.whitelist()
def create_revision(name, reason):
	_require_role(PROJECT_ROLES, _("A Project Manager role is required."))
	source=frappe.get_doc("QES Execution Budget",name); source.check_permission("read")
	if source.status!="Approved" or not source.is_current: frappe.throw(_("Only the current approved budget can be revised."))
	if not reason: frappe.throw(_("Revision reason is required."))
	doc=frappe.copy_doc(source); doc.name=None; doc.budget_number=None; doc.status="Draft"; doc.is_current=0; doc.previous_budget=source.name; doc.revision_number=source.revision_number+1; doc.revision_reason=reason; doc.budget_date=nowdate(); doc.approved_by=None; doc.approval_date=None; doc.flags.from_budget_revision=True; doc.insert()
	return doc.name


@frappe.whitelist()
def refresh_exposure(name):
	doc=frappe.get_doc("QES Execution Budget",name); doc.check_permission("read")
	data=project_exposure(doc.project,doc.name); by_name={x.name:x for x in data["lines"]}
	for row in doc.items:
		value=by_name.get(row.name)
		if value:
			row.committed_amount=float(value.open_commitment); row.actual_cost=float(value.actual); row.remaining_budget=float(value.remaining); row.variance=float(value.variance)
	return {"budget":doc.as_dict(),"unallocated":data["unallocated"]}
