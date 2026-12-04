import frappe
from frappe import _
from frappe.model.document import Document

from construction_management.construction_management.doctype.qes_estimating_resource.qes_estimating_resource import validate_category_pair


class QESActivity(Document):
	def validate(self):
		if not self.is_new() and self.activity_code != self.name:
			frappe.throw(_("Activity Code is permanent after the Activity is created."))
		validate_category_pair(self.category, self.sub_category)
