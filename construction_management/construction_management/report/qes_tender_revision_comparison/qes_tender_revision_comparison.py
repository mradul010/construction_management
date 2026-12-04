import frappe
from frappe import _


def execute(filters=None):
	frappe.has_permission("QES Estimate Revision", "report", throw=True)
	filters = frappe._dict(filters or {})
	if not filters.revision_1 or not filters.revision_2: return [], []
	left, right = frappe.get_doc("QES Estimate Revision", filters.revision_1), frappe.get_doc("QES Estimate Revision", filters.revision_2)
	left.check_permission("read")
	right.check_permission("read")
	if left.estimate != right.estimate: frappe.throw(_("Select revisions of the same Estimate."))
	lrows, rrows = {row.boq_item_key: row for row in left.boq_snapshot}, {row.boq_item_key: row for row in right.boq_snapshot}
	data = []
	for key in sorted(set(lrows) | set(rrows), key=lambda value: (rrows.get(value) or lrows.get(value)).sequence):
		a, b = lrows.get(key), rrows.get(key)
		data.append({"item_code": (b or a).item_code, "description": (b or a).description, "quantity_1": a.quantity if a else 0, "quantity_2": b.quantity if b else 0, "quantity_change": (b.quantity if b else 0) - (a.quantity if a else 0), "direct_cost_1": a.direct_cost if a else 0, "direct_cost_2": b.direct_cost if b else 0, "selling_amount_1": a.selling_amount if a else 0, "selling_amount_2": b.selling_amount if b else 0, "selling_change": (b.selling_amount if b else 0) - (a.selling_amount if a else 0)})
	columns = [{"label": _("Item"), "fieldname": "item_code", "width": 100}, {"label": _("Description"), "fieldname": "description", "width": 240}]
	for field, label, kind in (("quantity_1", "Qty Rev 1", "Float"), ("quantity_2", "Qty Rev 2", "Float"), ("quantity_change", "Qty Change", "Float"), ("direct_cost_1", "Direct Rev 1", "Currency"), ("direct_cost_2", "Direct Rev 2", "Currency"), ("selling_amount_1", "Selling Rev 1", "Currency"), ("selling_amount_2", "Selling Rev 2", "Currency"), ("selling_change", "Selling Change", "Currency")):
		columns.append({"label": _(label), "fieldname": field, "fieldtype": kind, "width": 110})
	return columns, data
