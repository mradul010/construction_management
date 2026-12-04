import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from construction_management.construction_management.qes_project_control import EXCEPTION_APPROVERS, _require_role, get_controlled_budget, get_item_mapping, po_fingerprint, project_exposure
from construction_management.construction_management.qes_calculation import decimal, money


class QESPOBudgetException(Document):
	def before_insert(self):
		self.requested_by=frappe.session.user; self.request_date=now_datetime()
	def validate(self):
		po=frappe.get_doc("Purchase Order",self.purchase_order)
		if po.company!=self.company: frappe.throw(_("Purchase Order Company does not match."))
		if self.project not in {r.project or po.project for r in po.items}: frappe.throw(_("Purchase Order is not attributed to this Project."))
		if self.approval_status=="Approved" and self.po_fingerprint!=po_fingerprint(po): frappe.throw(_("The Purchase Order changed after exception approval."))
	def after_insert(self):
		if self.exception_number!=self.name: self.db_set("exception_number",self.name,update_modified=False)
	def on_trash(self):
		if self.approval_status not in ("Draft","Cancelled"): frappe.throw(_("Only Draft or Cancelled exceptions can be deleted."))


@frappe.whitelist()
def submit_for_approval(name):
	doc=frappe.get_doc("QES PO Budget Exception",name); doc.check_permission("write")
	if doc.approval_status!="Draft": frappe.throw(_("Only Draft exceptions can be submitted."))
	doc.po_fingerprint=po_fingerprint(frappe.get_doc("Purchase Order",doc.purchase_order)); doc.approval_status="Pending Approval"; doc.save(); return doc.name


@frappe.whitelist()
def decide(name, decision, comments=None):
	_require_role(EXCEPTION_APPROVERS, _("Senior Management approval is required."))
	if decision not in ("Approved","Rejected"): frappe.throw(_("Invalid decision."))
	doc=frappe.get_doc("QES PO Budget Exception",name)
	if doc.approval_status!="Pending Approval": frappe.throw(_("Exception is not pending approval."))
	if doc.requested_by==frappe.session.user: frappe.throw(_("You cannot approve your own exception."))
	if doc.po_fingerprint!=po_fingerprint(frappe.get_doc("Purchase Order",doc.purchase_order)): frappe.throw(_("The Purchase Order changed after this exception was requested."))
	doc.db_set({"approval_status":decision,"approved_by":frappe.session.user,"approval_date":now_datetime(),"approval_comments":comments})
	return doc.name


@frappe.whitelist()
def create_from_purchase_order(purchase_order, justification):
	if not justification: frappe.throw(_("Business justification is required."))
	frappe.has_permission("QES PO Budget Exception","create",throw=True)
	po=frappe.get_doc("Purchase Order",purchase_order); po.check_permission("read")
	if po.docstatus!=0: frappe.throw(_("Create an exception against a saved Draft Purchase Order."))
	created=[]
	for project in {r.project or po.project for r in po.items if r.project or po.project}:
		budget=get_controlled_budget(project)
		if not budget: continue
		lines=project_exposure(project,budget)["lines"]; by_resource={x.get("resource"):x for x in lines if x.get("resource")}
		proposed={}
		for row in po.items:
			if (row.project or po.project)!=project: continue
			mapping,_=get_item_mapping(row.item_code)
			if mapping and mapping.resource in by_resource: proposed[mapping.resource]=proposed.get(mapping.resource,0)+decimal(row.base_net_amount)/decimal(budget.conversion_rate or 1)
		for resource,amount in proposed.items():
			line=by_resource[resource]; existing=decimal(line["total_exposure"]); approved=decimal(line["approved_amount"]); overrun=existing+amount-approved
			if overrun<=0: continue
			doc=frappe.get_doc({"doctype":"QES PO Budget Exception","company":po.company,"project":project,"execution_budget":budget.name,"purchase_order":po.name,"resource":resource,"budget_category":line.get("budget_category"),"approved_budget":float(approved),"existing_exposure":float(existing),"proposed_po_amount":float(money(amount)),"estimated_overrun":float(money(overrun)),"overrun_percentage":float(money(overrun/approved*100)) if approved else 100,"justification":justification,"approval_status":"Draft","po_fingerprint":po_fingerprint(po)})
			doc.insert(); created.append(doc.name)
	if not created: frappe.throw(_("No mapped QES budget overrun was found for this Purchase Order."))
	return created
