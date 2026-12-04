import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime


APPROVER_ROLES = {"System Manager", "QES Approver"}


class QESResourceRate(Document):
	def before_insert(self):
		if self.amended_from:
			self.approval_status = "Proposed"
			self.approved_by = None
			self.approval_date = None

	def validate(self):
		if flt(self.rate) < 0:
			frappe.throw(_("Rate cannot be negative."))
		if self.effective_to and self.effective_to < self.effective_from:
			frappe.throw(_("Effective To cannot be before Effective From."))
		resource = frappe.db.get_value("QES Estimating Resource", self.estimating_resource, ["base_uom", "default_currency"], as_dict=True)
		if resource and (self.uom != resource.base_uom or self.currency != resource.default_currency):
			frappe.throw(_("Approved rates must use the Resource base UOM ({0}) and default currency ({1}).").format(resource.base_uom, resource.default_currency))
		if self.supporting_evidence:
			evidence_resource = frappe.db.get_value("QES Resource Price Evidence", self.supporting_evidence, "resource")
			if evidence_resource != self.estimating_resource:
				frappe.throw(_("Supporting Evidence must belong to the selected Estimating Resource."))

	def before_submit(self):
		if not APPROVER_ROLES.intersection(frappe.get_roles()):
			frappe.throw(_("Only a QES Approver or System Manager can approve a Resource Rate."), frappe.PermissionError)
		if self.owner == frappe.session.user and "System Manager" not in frappe.get_roles():
			frappe.throw(_("You cannot approve your own proposed Resource Rate."), frappe.PermissionError)
		self._validate_no_overlap()
		self.approval_status = "Approved"
		self.approved_by = frappe.session.user
		self.approval_date = now_datetime()

	def on_submit(self):
		resource = frappe.get_doc("QES Estimating Resource", self.estimating_resource)
		if resource.rate_selection_policy == "Approved":
			from construction_management.construction_management.doctype.qes_estimating_resource.qes_estimating_resource import get_effective_resource_rate
			current = get_effective_resource_rate(self.estimating_resource)
			if current:
				resource.db_set("default_rate", current.rate, update_modified=False)

	def on_cancel(self):
		resource = frappe.get_doc("QES Estimating Resource", self.estimating_resource)
		if resource.rate_selection_policy == "Approved":
			from construction_management.construction_management.doctype.qes_estimating_resource.qes_estimating_resource import get_effective_resource_rate
			current = get_effective_resource_rate(self.estimating_resource)
			resource.db_set("default_rate", current.rate if current else 0, update_modified=False)

	def _validate_no_overlap(self):
		existing = frappe.get_all("QES Resource Rate", filters={"estimating_resource": self.estimating_resource, "docstatus": 1, "name": ("!=", self.name)}, fields=["name", "effective_from", "effective_to"])
		for row in existing:
			if (not row.effective_to or row.effective_to >= self.effective_from) and (not self.effective_to or row.effective_from <= self.effective_to):
				frappe.throw(_("Approved rate period overlaps Resource Rate {0}.").format(row.name))
