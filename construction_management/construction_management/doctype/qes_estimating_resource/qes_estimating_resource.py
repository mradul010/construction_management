import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, today


class QESEstimatingResource(Document):
	def validate(self):
		if not self.is_new() and self.resource_code != self.name:
			frappe.throw(_("Resource Code is permanent after the Resource is created."))
		validate_category_pair(self.category, self.sub_category)
		seen = set()
		preferred = 0
		for row in self.item_mappings:
			if row.item in seen:
				frappe.throw(_("ERPNext Item {0} is mapped more than once.").format(row.item))
			seen.add(row.item)
			row.resource_base_uom = self.base_uom
			if flt(row.conversion_factor) <= 0:
				frappe.throw(_("Conversion Factor for Item {0} must be greater than zero.").format(row.item))
			preferred += int(row.preferred_source or 0)
		if preferred > 1:
			frappe.throw(_("Only one Item mapping can be the preferred source."))

	def on_update(self):
		if self.rate_selection_policy == "Approved":
			rate = get_effective_resource_rate(self.name)
			if rate and self.default_rate != rate.rate:
				frappe.db.set_value(self.doctype, self.name, "default_rate", rate.rate, update_modified=False)


def validate_category_pair(category, sub_category):
	if not category or not sub_category:
		return
	category_values = frappe.db.get_value("BOQ Category", category, ["is_group", "category_code", "active"], as_dict=True)
	subcategory_values = frappe.db.get_value("BOQ Category", sub_category, ["parent_node", "category_code", "active"], as_dict=True)
	if not category_values or not category_values.is_group or not category_values.active or not category_values.category_code:
		frappe.throw(_("Category must be an active BOQ Category group with a Category Code."))
	if not subcategory_values or not subcategory_values.active or not subcategory_values.category_code:
		frappe.throw(_("Sub Category must be active and have a Category Code."))
	if subcategory_values.parent_node != category:
		frappe.throw(_("Sub Category {0} must be a direct child of Category {1}.").format(sub_category, category))


def get_effective_resource_rate(resource, on_date=None):
	on_date = getdate(on_date or today())
	rates = frappe.get_all(
		"QES Resource Rate",
		filters={"estimating_resource": resource, "docstatus": 1, "approval_status": "Approved", "effective_from": ("<=", on_date)},
		fields=["name", "rate", "uom", "currency", "effective_from", "effective_to"],
		order_by="effective_from desc, creation desc",
	)
	for rate in rates:
		if not rate.effective_to or getdate(rate.effective_to) >= on_date:
			return rate
	return None


@frappe.whitelist()
def get_purchase_price_candidates(resource):
	frappe.has_permission("QES Resource Price Evidence", "create", throw=True)
	items = frappe.get_all("QES Resource Item Mapping", filters={"parent": resource, "active": 1}, pluck="item")
	if not items:
		return []
	result = []
	for doctype, child_dt, parent_field, date_field, rate_field in (
		("Supplier Quotation", "Supplier Quotation Item", "parent", "transaction_date", "rate"),
		("Purchase Order", "Purchase Order Item", "parent", "transaction_date", "rate"),
		("Purchase Invoice", "Purchase Invoice Item", "parent", "posting_date", "rate"),
	):
		rows = frappe.get_all(child_dt, filters={"item_code": ("in", items), "docstatus": 1}, fields=["name", parent_field, "item_code", "uom", rate_field], limit=100)
		for row in rows:
			parent = frappe.db.get_value(doctype, row[parent_field], ["supplier", "currency", date_field], as_dict=True)
			if parent:
				result.append({"source_type": doctype, "source_document_type": doctype, "source_document": row[parent_field], "source_row": row.name, "item": row.item_code, "supplier": parent.supplier, "effective_date": parent[date_field], "currency": parent.currency, "uom": row.uom, "base_rate": row[rate_field]})
	return sorted(result, key=lambda row: row["effective_date"] or "", reverse=True)


@frappe.whitelist()
def create_evidence_from_purchase(resource, candidate):
	import json
	frappe.has_permission("QES Resource Price Evidence", "create", throw=True)
	if isinstance(candidate, str):
		candidate = json.loads(candidate)
	allowed = {(row["source_document_type"], row["source_row"]): row for row in get_purchase_price_candidates(resource)}
	key = (candidate.get("source_document_type"), candidate.get("source_row"))
	if key not in allowed:
		frappe.throw(_("The selected purchasing row is not valid for this resource."))
	values = allowed[key]
	doc = frappe.get_doc({"doctype": "QES Resource Price Evidence", "resource": resource, **values})
	doc.insert()
	return doc.name
