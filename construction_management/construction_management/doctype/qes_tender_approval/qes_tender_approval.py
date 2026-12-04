import frappe
from frappe import _
from frappe.model.document import Document


class QESTenderApproval(Document):
	def before_insert(self):
		if not self.flags.from_qes_approval:
			frappe.throw(_("Tender approval records must be created through the controlled scenario workflow."), frappe.PermissionError)

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Tender approval audit records cannot be edited directly."))
