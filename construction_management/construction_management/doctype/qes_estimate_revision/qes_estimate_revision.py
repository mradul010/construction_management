import frappe
import json
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint
from frappe.utils.xlsxutils import make_xlsx


class QESEstimateRevision(Document):
	def before_insert(self):
		if not self.flags.from_qes_issue:
			frappe.throw(_("Tender revisions must be created through approved tender issuance."), frappe.PermissionError)
		if not self.estimate:
			return
		frappe.db.get_value("QES Estimate", self.estimate, "name", for_update=True)
		latest = frappe.db.get_value("QES Estimate Revision", {"estimate": self.estimate}, "revision_number", order_by="revision_number desc", for_update=True)
		self.revision_number = cint(latest) + 1

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Issued tender revisions are immutable."))
		if not self.snapshot_hash or not self.boq_snapshot:
			frappe.throw(_("A complete immutable tender snapshot is required."))

	def after_insert(self):
		if self.issued_tender_number != self.name:
			self.db_set("issued_tender_number", self.name, update_modified=False)


@frappe.whitelist()
def download_tender_excel(revision):
	doc = frappe.get_doc("QES Estimate Revision", revision)
	doc.check_permission("read")
	if doc.issue_status not in ("Issued", "Superseded"):
		frappe.throw(_("Only issued tender revisions can be exported."))
	details = (json.loads(doc.calculation_assumptions or "{}").get("tender_details") or {})
	rows = [[_("Tender Number"), doc.issued_tender_number], [_("Revision"), doc.revision_number], [_("Customer"), doc.customer], [_("Tender Reference"), details.get("tender_reference")], [_("Tender Date"), details.get("tender_date")], [_("Tender Description"), details.get("description")], [_("Issued On"), doc.issued_on], []]
	rows.append([_("Item Code"), _("Section"), _("Description"), _("UOM"), _("Quantity"), _("Selling Rate"), _("Selling Amount")])
	sections = {}
	for row in doc.boq_snapshot:
		sections.setdefault(row.section or _("Unsectioned"), []).append(row)
	for section, section_rows in sections.items():
		for row in section_rows:
			rows.append([row.item_code, section, row.description, row.uom, row.quantity, row.selling_rate, row.selling_amount])
		rows.append([_("Section Total"), section, "", "", "", "", sum(row.selling_amount for row in section_rows)])
	rows.extend([[], [_("Grand Total Excluding VAT"), "", "", "", "", "", doc.tender_selling_amount], [_("VAT"), "", "", "", "", "", doc.vat_amount], [_("Grand Total Including VAT"), "", "", "", "", "", doc.tender_amount_including_vat]])
	xlsx = make_xlsx(rows, "Tender BOQ")
	frappe.response.filename = f"{doc.issued_tender_number}-Rev-{doc.revision_number}.xlsx"
	frappe.response.filecontent = xlsx.getvalue()
	frappe.response.type = "binary"
