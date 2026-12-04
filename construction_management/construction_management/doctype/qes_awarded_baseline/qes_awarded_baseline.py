import json

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, now_datetime, nowdate

from construction_management.construction_management.qes_project_control import PROJECT_ROLES, SENIOR_ROLES, _hash, _require_role, create_initial_budget


class QESAwardedBaseline(Document):
	def before_insert(self):
		if not self.flags.from_tender_award:
			frappe.throw(_("Awarded Baselines must be created from an issued tender revision."), frappe.PermissionError)
		self.prepared_by = frappe.session.user

	def validate(self):
		if not self.is_new() and frappe.db.get_value(self.doctype, self.name, "status") == "Approved":
			frappe.throw(_("Approved awarded baselines are immutable."))
		if flt(self.currency_conversion_rate) <= 0 or flt(self.awarded_contract_amount) < 0:
			frappe.throw(_("Award amount and conversion rate are invalid."))
		if abs(flt(self.awarded_contract_amount) - flt(self.tender_selling_amount)) > 0.01 and not self.award_adjustment_reason:
			frappe.throw(_("A controlled award adjustment reason is required when the awarded amount differs from the issued tender."))
		project = frappe.db.get_value("Project", self.project, ["company", "customer"], as_dict=True)
		if not project or (project.company and project.company != self.company) or (project.customer and project.customer != self.customer):
			frappe.throw(_("Project Company and Customer must match the awarded baseline."))
		other = frappe.db.exists(self.doctype, {"project": self.project, "status": "Approved", "name": ("!=", self.name or "")})
		if other:
			frappe.throw(_("Project {0} already has approved QES Awarded Baseline {1}.").format(self.project, other))

	def on_trash(self):
		if self.status not in ("Draft", "Cancelled"):
			frappe.throw(_("Only Draft or Cancelled baselines can be deleted."))


@frappe.whitelist()
def create_award_draft(revision, award_reference, award_date=None, project=None, create_project=0, awarded_contract_amount=None, adjustment_reason=None):
	_require_role(PROJECT_ROLES, _("A Project Manager role is required to create an award."))
	rev = frappe.get_doc("QES Estimate Revision", revision)
	rev.check_permission("read")
	if rev.issue_status != "Issued":
		frappe.throw(_("Only the current issued tender revision can be awarded."))
	if frappe.db.exists("QES Awarded Baseline", {"issued_tender_revision": rev.name}):
		frappe.throw(_("This tender revision already has an award record."))
	assumptions = json.loads(rev.calculation_assumptions or "{}")
	company = (assumptions.get("tender_details") or {}).get("company")
	if cint(create_project):
		frappe.has_permission("Project", "create", throw=True)
		p = frappe.get_doc({"doctype":"Project", "project_name": award_reference, "company": company, "customer": rev.customer, "expected_start_date": award_date or nowdate()})
		p.insert()
		project = p.name
	if not project:
		frappe.throw(_("Select an existing Project or explicitly create one."))
	doc = frappe.new_doc("QES Awarded Baseline")
	doc.update({"qes_estimate":rev.estimate,"issued_tender_revision":rev.name,"tender_number":rev.issued_tender_number,"tender_revision_number":rev.revision_number,"company":company,"customer":rev.customer,"project":project,"award_reference":award_reference,"award_date":award_date or nowdate(),"tender_selling_amount":rev.tender_selling_amount,"awarded_contract_amount":awarded_contract_amount if awarded_contract_amount is not None else rev.tender_selling_amount,"contract_currency":rev.currency,"currency_conversion_rate":1,"awarded_direct_cost_baseline":rev.direct_cost_snapshot,"awarded_commercial_cost_baseline":rev.commercial_cost_snapshot,"awarded_profit_expectation":rev.profit_snapshot,"award_adjustment_reason":adjustment_reason,"status":"Draft","contract_scope_snapshot":rev.calculation_assumptions,"original_boq_snapshot":json.dumps([r.as_dict(no_nulls=True) for r in rev.boq_snapshot],default=str,sort_keys=True),"awarded_boq_snapshot":json.dumps([r.as_dict(no_nulls=True) for r in rev.boq_snapshot],default=str,sort_keys=True),"direct_cost_snapshot":rev.activity_resource_cost_snapshot})
	for row in rev.boq_snapshot:
		doc.append("boq_mappings", {"source_boq_item_key":row.boq_item_key,"source_item_code":row.item_code,"source_description":row.description,"source_quantity":row.quantity,"source_uom":row.uom,"awarded_selling_rate":row.selling_rate,"awarded_selling_amount":row.selling_amount,"section":row.section,"target_quantity":row.quantity,"target_uom":row.uom,"conversion_factor":1,"mapping_status":"Unmapped"})
	doc.snapshot_hash = _hash({"revision":rev.snapshot_hash,"award":doc.awarded_contract_amount,"project":project,"boq":doc.awarded_boq_snapshot,"cost":doc.direct_cost_snapshot})
	doc.flags.from_tender_award = True
	doc.insert()
	return doc.name


@frappe.whitelist()
def submit_for_approval(name):
	doc = frappe.get_doc("QES Awarded Baseline", name); doc.check_permission("write")
	if doc.status != "Draft": frappe.throw(_("Only a Draft baseline can be submitted."))
	doc.db_set("status", "Pending Approval")
	return doc.name


@frappe.whitelist()
def approve(name):
	_require_role(SENIOR_ROLES, _("Senior Management approval is required."))
	doc = frappe.get_doc("QES Awarded Baseline", name)
	if doc.status != "Pending Approval": frappe.throw(_("The baseline is not pending approval."))
	if doc.prepared_by == frappe.session.user: frappe.throw(_("You cannot approve your own awarded baseline."))
	doc.db_set({"status":"Approved","approved_by":frappe.session.user,"approval_date":now_datetime()})
	budget = create_initial_budget(doc)
	return {"baseline":doc.name,"budget":budget.name}


@frappe.whitelist()
def create_contract_boq(name, confirmed=0):
	if not cint(confirmed): frappe.throw(_("Explicit confirmation is required before creating an operational BOQ."))
	doc = frappe.get_doc("QES Awarded Baseline", name); doc.check_permission("write")
	if doc.status != "Approved" or doc.contract_boq: frappe.throw(_("An approved, unmapped baseline is required."))
	for row in doc.boq_mappings:
		if not row.target_item or not row.target_boq_category or flt(row.target_quantity) <= 0 or row.mapping_status not in ("Ready", "Mapped"):
			frappe.throw(_("Complete and mark every payable BOQ mapping Ready before generation."))
		stock_uom = frappe.db.get_value("Item", row.target_item, "stock_uom")
		if row.target_uom != stock_uom:
			frappe.throw(_("Target UOM for {0} must match the selected ERPNext Item Stock UOM {1}.").format(row.source_item_code, stock_uom))
		if row.target_uom != row.source_uom and (flt(row.conversion_factor) <= 0 or (flt(row.conversion_factor) == 1 and not row.mapping_remarks)):
			frappe.throw(_("Cross-UOM mapping for {0} requires an evidenced conversion and remarks.").format(row.source_item_code))
		if abs(flt(row.target_quantity) - flt(row.source_quantity) * flt(row.conversion_factor)) > 0.0001:
			frappe.throw(_("Target quantity for {0} must reconcile to source quantity × conversion factor.").format(row.source_item_code))
	boq = frappe.get_doc({"doctype":"BOQ","project":doc.project,"company":doc.company,"client":doc.customer,"currency":doc.contract_currency,"conversion_rate":doc.currency_conversion_rate,"status":"Draft"})
	for row in doc.boq_mappings:
		boq.append("items", {"boq_category":row.target_boq_category,"item":row.target_item,"qty":row.target_quantity,"uom":row.target_uom,"unit_cost":row.awarded_selling_rate,"margin_percent":0,"notes":_("From QES award {0}; client reference {1}").format(doc.name,row.source_item_code)})
	boq.insert()
	doc.db_set("contract_boq", boq.name)
	for source, target in zip(doc.boq_mappings, boq.items):
		frappe.db.set_value("QES Contract BOQ Mapping", source.name, {"mapping_status":"Mapped","target_contract_boq_item":target.name}, update_modified=False)
	return boq.name
