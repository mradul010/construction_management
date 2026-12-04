import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from construction_management.construction_management.qes_calculation import normalize_resource_rate


class QESResourcePriceEvidence(Document):
	def validate(self):
		resource = frappe.db.get_value("QES Estimating Resource", self.resource, ["base_uom", "default_currency"], as_dict=True)
		if not resource:
			frappe.throw(_("Estimating Resource is required."))
		if self.item and not frappe.db.exists("QES Resource Item Mapping", {"parent": self.resource, "item": self.item, "active": 1}):
			frappe.throw(_("Item {0} is not an active mapping for Resource {1}.").format(self.item, self.resource))
		if self.valid_until and self.effective_date and self.valid_until < self.effective_date:
			frappe.throw(_("Valid Until cannot be before Effective Date."))
		for field in ("base_rate", "freight", "fabrication", "delivery", "other_charges"):
			if flt(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative.").format(self.meta.get_label(field)))
		total = sum(flt(self.get(field)) for field in ("base_rate", "freight", "fabrication", "delivery", "other_charges"))
		self.comparison_warning = None
		self.is_comparable = 1
		self.normalized_uom = resource.base_uom
		factor = self._get_conversion_factor(resource.base_uom)
		if self.currency != resource.default_currency:
			self.normalized_rate = 0
			self.is_comparable = 0
			self.comparison_warning = _("Currency {0} must be explicitly converted to the Resource currency {1} before comparison.").format(self.currency, resource.default_currency)
		elif self.uom != resource.base_uom and flt(factor) <= 0:
			self.normalized_rate = 0
			self.is_comparable = 0
			self.comparison_warning = _("No verified UOM conversion is configured from {0} to {1}.").format(self.uom, resource.base_uom)
		else:
			self.normalized_rate = float(normalize_resource_rate(total, self.uom, resource.base_uom, factor))

	def _get_conversion_factor(self, base_uom):
		if self.uom == base_uom:
			return 1
		if not self.item:
			return 0
		mapping = frappe.db.get_value("QES Resource Item Mapping", {"parent": self.resource, "item": self.item, "active": 1}, ["stock_uom", "conversion_factor"], as_dict=True)
		if not mapping:
			return 0
		if self.uom == mapping.stock_uom:
			return mapping.conversion_factor
		item_factor = frappe.db.get_value("UOM Conversion Detail", {"parent": self.item, "uom": self.uom}, "conversion_factor") or 0
		return flt(item_factor) * flt(mapping.conversion_factor)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def mapped_item_query(doctype, txt, searchfield, start, page_len, filters):
	resource = (filters or {}).get("resource")
	if not resource:
		return []
	if not frappe.has_permission("QES Estimating Resource", "read", doc=resource):
		return []
	return frappe.db.sql(
		"""
		select item.name, item.item_name
		from `tabQES Resource Item Mapping` mapping
		inner join `tabItem` item on item.name = mapping.item
		where mapping.parent = %(resource)s and mapping.active = 1 and item.disabled = 0
		and (item.name like %(txt)s or item.item_name like %(txt)s)
		order by mapping.preferred_source desc, item.name
		limit %(start)s, %(page_len)s
		""",
		{"resource": resource, "txt": f"%{txt}%", "start": start, "page_len": page_len},
	)
