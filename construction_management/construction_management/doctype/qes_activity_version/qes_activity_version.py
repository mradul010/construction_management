import json

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from construction_management.construction_management.doctype.qes_estimating_resource.qes_estimating_resource import get_effective_resource_rate
from construction_management.construction_management.qes_calculation import calculate_activity_cost


RELEASE_ROLES = {"System Manager", "QES Estimation Manager", "QES Approver"}
OVERRIDE_ROLES = {"System Manager", "QES Estimation Manager"}


class QESActivityVersion(Document):
	def before_insert(self):
		if self.amended_from:
			self.version_number = None
			self.status = "Draft"
		self._assign_version_number()

	def validate(self):
		self._set_activity_defaults()
		self._validate_unique_version()
		self._validate_components()
		result = calculate_activity_cost(self)
		for field in ("material_cost", "labour_cost", "equipment_cost", "subcontract_cost", "allowance_cost", "direct_cost", "unit_cost"):
			self.set(field, float(result[field]))
		self.calculation_warnings = "\n".join(result["warnings"])
		self.component_snapshot = json.dumps([row.as_dict(no_nulls=True) for row in self.components], default=str, sort_keys=True)
		self.resource_rates_used = json.dumps([{"resource": row.resource, "resource_rate": row.selected_resource_rate, "rate": row.rate, "uom": row.uom, "override": bool(row.rate_override), "override_reason": row.override_reason} for row in self.components if row.resource], default=str, sort_keys=True)

	def before_submit(self):
		if not RELEASE_ROLES.intersection(frappe.get_roles()):
			frappe.throw(_("Only an Estimation Manager, QES Approver, or System Manager can release an Activity Version."), frappe.PermissionError)
		self.status = "Released"

	def on_submit(self):
		frappe.db.set_value("QES Activity", self.activity, "current_version", self.name, update_modified=False)

	def on_cancel(self):
		if frappe.db.get_value("QES Activity", self.activity, "current_version") == self.name:
			previous = frappe.get_all("QES Activity Version", filters={"activity": self.activity, "docstatus": 1, "status": "Released", "name": ("!=", self.name)}, pluck="name", order_by="effective_date desc, version_number desc", limit=1)
			frappe.db.set_value("QES Activity", self.activity, "current_version", previous[0] if previous else None, update_modified=False)

	def _set_activity_defaults(self):
		activity = frappe.db.get_value("QES Activity", self.activity, ["output_uom", "active"], as_dict=True)
		if not activity or not activity.active:
			frappe.throw(_("Select an active QES Activity."))
		if not self.output_uom:
			self.output_uom = activity.output_uom

	def _assign_version_number(self):
		if not self.activity:
			return

		# Serialize version allocation per Activity. The lock is held until the
		# current transaction commits, preventing concurrent inserts from reading
		# and assigning the same next version number.
		activity = frappe.db.get_value("QES Activity", self.activity, "name", for_update=True)
		if not activity:
			frappe.throw(_("Select a valid QES Activity."))

		if self.version_number:
			return

		latest_version = frappe.db.get_value(
			"QES Activity Version",
			{"activity": self.activity},
			"version_number",
			order_by="version_number desc",
			for_update=True,
		)
		self.version_number = cint(latest_version) + 1

	def _validate_unique_version(self):
		if not self.is_new():
			stored_version = frappe.db.get_value("QES Activity Version", self.name, "version_number")
			if stored_version is not None and int(stored_version) != int(self.version_number):
				frappe.throw(_("Version Number cannot be changed after creation."))
		duplicate = frappe.db.get_value(
			"QES Activity Version",
			{"activity": self.activity, "version_number": self.version_number, "name": ("!=", self.name or "")},
			"name",
			for_update=True,
		)
		if duplicate:
			frappe.throw(_("Version {0} already exists for this Activity.").format(self.version_number))

	def _validate_components(self):
		for row in self.components:
			if row.component_type in ("Material", "Labour", "Equipment", "Subcontract") and not row.resource:
				frappe.throw(_("Row {0}: Resource is required.").format(row.idx))
			if row.component_type == "Child Activity" and (not row.child_activity or not row.child_activity_version):
				frappe.throw(_("Row {0}: Child Activity and released Version are required.").format(row.idx))
			if row.component_type == "Child Activity" and row.child_activity_version:
				child_currency = frappe.db.get_value("QES Activity Version", row.child_activity_version, "currency")
				if child_currency and child_currency != self.currency:
					frappe.throw(_("Row {0}: Child Activity currency {1} does not match build-up currency {2}.").format(row.idx, child_currency, self.currency))
			if row.component_type == "Percentage Allowance" and not row.percentage_base:
				frappe.throw(_("Row {0}: Percentage Base is required.").format(row.idx))
			if row.calculation_method == "Productivity" and flt(row.productivity) <= 0:
				frappe.throw(_("Row {0}: Productivity must be greater than zero.").format(row.idx))
			if not row.resource:
				continue
			resource = frappe.db.get_value("QES Estimating Resource", row.resource, ["resource_name", "resource_type", "base_uom", "active"], as_dict=True)
			if not resource or not resource.active:
				frappe.throw(_("Row {0}: Select an active Resource.").format(row.idx))
			if not row.description:
				row.description = resource.resource_name
			if not row.uom:
				row.uom = resource.base_uom
			if row.uom != resource.base_uom:
				frappe.throw(_("Row {0}: Component UOM must match Resource base UOM ({1}); convert the quantity explicitly.").format(row.idx, resource.base_uom))
			approved = get_effective_resource_rate(row.resource, self.effective_date)
			selected = None
			if row.selected_resource_rate:
				selected = frappe.db.get_value("QES Resource Rate", row.selected_resource_rate, ["estimating_resource", "rate", "currency", "docstatus"], as_dict=True)
				if not selected or selected.estimating_resource != row.resource or selected.docstatus != 1:
					frappe.throw(_("Row {0}: Selected Resource Rate is not a released rate for this Resource.").format(row.idx))
			elif approved and not row.rate_override:
				row.selected_resource_rate = approved.name
				row.rate = approved.rate
				selected = approved
			rate_currency = selected.currency if selected else frappe.db.get_value("QES Estimating Resource", row.resource, "default_currency")
			if rate_currency and rate_currency != self.currency:
				frappe.throw(_("Row {0}: Resource currency {1} does not match build-up currency {2}. Add an explicitly converted Resource Rate before using it.").format(row.idx, rate_currency, self.currency))
			if selected and flt(row.rate) != flt(selected.rate):
				row.rate_override = 1
			elif selected:
				row.rate_override = 0
				row.override_reason = None
			if row.rate_override:
				if not row.override_reason:
					frappe.throw(_("Row {0}: Override Reason is required.").format(row.idx))
				if not OVERRIDE_ROLES.intersection(frappe.get_roles()):
					frappe.throw(_("Row {0}: You are not permitted to override an approved resource rate.").format(row.idx), frappe.PermissionError)


@frappe.whitelist()
def get_resource_suggestion(resource, effective_date=None):
	doc = frappe.get_doc("QES Estimating Resource", resource)
	doc.check_permission("read")
	rate = get_effective_resource_rate(resource, effective_date)
	return {"description": doc.resource_name, "uom": doc.base_uom, "resource_type": doc.resource_type, "rate": rate.rate if rate else doc.default_rate, "resource_rate": rate.name if rate else None, "currency": rate.currency if rate else doc.default_currency}


@frappe.whitelist()
def preview(version):
	if isinstance(version, str):
		version = json.loads(version)
	doc = frappe.get_doc(version)
	doc.check_permission("write")
	doc._set_activity_defaults()
	doc._validate_components()
	return calculate_activity_cost(doc)
