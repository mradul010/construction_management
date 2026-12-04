import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate

from construction_management.construction_management.qes_estimate_calculation import calculate_estimate


class QESEstimate(Document):
	def before_insert(self):
		self.estimator = self.estimator or frappe.session.user

	def validate(self):
		self._validate_project_customer()
		if flt(self.conversion_rate) <= 0:
			frappe.throw(_("Conversion Rate must be greater than zero."))
		calculate_estimate(self)

	def after_insert(self):
		if self.estimate_number != self.name:
			self.db_set("estimate_number", self.name, update_modified=False)

	def _validate_project_customer(self):
		if not self.project:
			return
		project = frappe.db.get_value("Project", self.project, ["customer", "company"], as_dict=True)
		if not project:
			frappe.throw(_("Project {0} does not exist.").format(self.project))
		if project.customer and self.customer and project.customer != self.customer:
			frappe.throw(_("Customer must match the Customer linked to Project {0}.").format(self.project))
		if project.customer:
			self.customer = project.customer
		if project.company and self.company and project.company != self.company:
			frappe.throw(_("Company must match the Company linked to Project {0}.").format(self.project))
		if project.company:
			self.company = project.company


@frappe.whitelist()
def recalculate_estimate(estimate):
	doc = frappe.get_doc("QES Estimate", estimate)
	doc.check_permission("write")
	doc.save()
	return {"name": doc.name, "total_direct_cost": doc.total_direct_cost, "unpriced": doc.number_of_unpriced_items, "review": doc.number_of_items_requiring_review}


@frappe.whitelist()
def get_rate_refresh_preview(estimate):
	doc = frappe.get_doc("QES Estimate", estimate)
	doc.check_permission("write")
	changes = []
	resource_rows = {}
	item_overrides = {row.row_key for row in doc.boq_items if row.unit_cost_override}
	for row in doc.resource_costs:
		resource_rows.setdefault(row.allocation_key, []).append(row)
	for row in doc.activity_allocations:
		current = frappe.db.get_value("QES Activity", row.activity, "current_version")
		if not current or current == row.activity_version:
			continue
		has_override = row.boq_item_key in item_overrides or any(component.rate_override for component in resource_rows.get(row.allocation_key, [])) or bool(flt(row.additional_unit_cost))
		changes.append({"allocation_key": row.allocation_key, "boq_item": row.boq_item_label, "activity": row.activity, "from_version": row.activity_version, "to_version": current, "skipped": has_override, "reason": _("Estimate-specific overrides exist") if has_override else ""})
	return changes


@frappe.whitelist()
def refresh_rates_from_library(estimate, confirmed=0):
	if not int(confirmed):
		frappe.throw(_("Explicit confirmation is required to refresh Activity Versions."))
	doc = frappe.get_doc("QES Estimate", estimate)
	doc.check_permission("write")
	changes = get_rate_refresh_preview(estimate)
	changed_keys = set()
	for change in changes:
		if change["skipped"]:
			continue
		for row in doc.activity_allocations:
			if row.allocation_key == change["allocation_key"]:
				row.activity_version = change["to_version"]
				changed_keys.add(row.allocation_key)
				matching = [item for item in doc.boq_items if item.row_key == row.boq_item_key and item.activity == row.activity]
				if len([allocation for allocation in doc.activity_allocations if allocation.boq_item_key == row.boq_item_key]) == 1 and matching:
					matching[0].activity_version = change["to_version"]
	doc.resource_costs = [row for row in doc.resource_costs if row.allocation_key not in changed_keys]
	doc.save()
	return {"updated": len(changed_keys), "skipped": len([row for row in changes if row["skipped"]])}


@frappe.whitelist()
def duplicate_estimate(estimate):
	source = frappe.get_doc("QES Estimate", estimate)
	source.check_permission("read")
	if source.status == "Costing Completed":
		frappe.throw(_("Only a Draft or Costing In Progress estimate can be duplicated in Part 2."))
	frappe.has_permission("QES Estimate", "create", throw=True)
	copy = frappe.copy_doc(source)
	copy.name = None
	copy.estimate_number = None
	copy.status = "Draft"
	copy.source_estimate = source.name
	copy.estimate_date = nowdate()
	copy.estimator = frappe.session.user
	copy.insert()
	return copy.name
