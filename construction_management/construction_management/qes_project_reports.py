from collections import defaultdict
from decimal import Decimal

import frappe
from frappe import _

from construction_management.construction_management.qes_calculation import decimal
from construction_management.construction_management.qes_project_control import _invoice_actuals, get_controlled_budget, get_item_mapping, project_exposure


REPORT_ROLES={"System Manager","QES Project Manager","QES Purchasing","QES Finance","QES Senior Management","QES Estimator"}


def _permission():
	if not REPORT_ROLES.intersection(frappe.get_roles()): frappe.throw(_("Not permitted"),frappe.PermissionError)


def _cols(*values):
	return [{"fieldname":x[0],"label":x[1],"fieldtype":x[2],"options":x[3] if len(x)>3 else None,"width":x[4] if len(x)>4 else 140} for x in values]


def awarded_vs_budget(filters):
	cols=_cols(("project","Project","Link","Project"),("baseline","Awarded Baseline","Link","QES Awarded Baseline"),("awarded_contract_amount","Awarded Contract","Currency"),("direct_cost","Awarded Direct Cost","Currency"),("original_budget","Original Budget","Currency"),("current_budget","Current Budget","Currency"))
	rows=[]
	for b in frappe.get_all("QES Awarded Baseline",filters={"status":"Approved",**({"project":filters.get("project")} if filters.get("project") else {})},fields=["name","project","awarded_contract_amount","awarded_direct_cost_baseline"]):
		budgets=frappe.get_all("QES Execution Budget",filters={"awarded_baseline":b.name,"status":["in",["Approved","Superseded"]]},fields=["revision_number","total_execution_budget","is_current"],order_by="revision_number asc")
		rows.append({"project":b.project,"baseline":b.name,"awarded_contract_amount":b.awarded_contract_amount,"direct_cost":b.awarded_direct_cost_baseline,"original_budget":budgets[0].total_execution_budget if budgets else 0,"current_budget":next((x.total_execution_budget for x in budgets if x.is_current),0)})
	return cols,rows


def resource_actual(filters):
	project=filters.get("project")
	cols=_cols(("project","Project","Link","Project"),("resource","Resource","Link","QES Estimating Resource"),("budget_category","Category","Data"),("approved_quantity","Approved Qty","Float"),("approved_amount","Approved Budget","Currency"),("open_commitment","Open Commitment","Currency"),("actual","Actual Recognized Cost","Currency"),("total_exposure","Total Exposure","Currency"),("remaining","Remaining","Currency"))
	if not project:return cols,[]
	return cols,[{"project":project,**x} for x in project_exposure(project)["lines"]]


def procurement(filters):
	project=filters.get("project"); cols=_cols(("project","Project","Link","Project"),("purchase_order","Purchase Order","Link","Purchase Order"),("po_item","PO Item","Data"),("supplier","Supplier","Link","Supplier"),("item_code","Item","Link","Item"),("resource","Resource","Link","QES Estimating Resource"),("ordered_qty","Ordered Qty","Float"),("received_qty","Received Qty","Float"),("committed_value","PO Base Value","Currency"),("mapping_status","Mapping Status","Data"))
	conditions=" AND COALESCE(poi.project,po.project)=%(project)s" if project else ""; values={"project":project}
	rows=frappe.db.sql(f"""SELECT po.name purchase_order,po.supplier,poi.name po_item,poi.item_code,COALESCE(poi.project,po.project) AS project,poi.qty AS ordered_qty,poi.received_qty,poi.base_net_amount FROM `tabPurchase Order Item` poi INNER JOIN `tabPurchase Order` po ON po.name=poi.parent WHERE po.docstatus=1 AND poi.docstatus=1{conditions}""",values,as_dict=True)
	for r in rows:
		mapping,reason=get_item_mapping(r.item_code); r.resource=mapping.resource if mapping else None; r.committed_value=max(decimal(r.base_net_amount)-sum((decimal(x.base_net_amount) for x in _invoice_actuals(po_detail=r.po_item)),Decimal("0")),Decimal("0")); r.mapping_status="Mapped" if mapping else reason
	return cols,rows


def exceptions(filters):
	cols=_cols(("name","Exception","Link","QES PO Budget Exception"),("project","Project","Link","Project"),("purchase_order","Purchase Order","Link","Purchase Order"),("approval_status","Status","Data"),("estimated_overrun","Overrun","Currency"),("requested_by","Requested By","Link","User"),("approved_by","Approved By","Link","User"))
	f={};
	if filters.get("project"):f["project"]=filters.project
	if filters.get("status"):f["approval_status"]=filters.status
	return cols,frappe.get_all("QES PO Budget Exception",filters=f,fields=[x["fieldname"] for x in cols],order_by="creation desc")


def revision_history(filters):
	cols=_cols(("name","Budget","Link","QES Execution Budget"),("project","Project","Link","Project"),("revision_number","Revision","Int"),("status","Status","Data"),("total_execution_budget","Approved Budget","Currency"),("revision_reason","Reason","Data"),("approved_by","Approved By","Link","User"),("approval_date","Approval Date","Datetime"))
	f={"project":filters.get("project")} if filters.get("project") else {}; return cols,frappe.get_all("QES Execution Budget",filters=f,fields=[x["fieldname"] for x in cols],order_by="project, revision_number")


def variance(filters):
	cols,rows=resource_actual(filters); return cols,rows


def unallocated(filters):
	project=filters.get("project"); cols=_cols(("project","Project","Link","Project"),("source_type","Source Type","Data"),("source_name","Source","Dynamic Link","source_type"),("item_code","Item","Link","Item"),("amount","Amount","Currency"),("reason","Reason","Data"))
	if not project:return cols,[]
	return cols,[{"project":project,**x} for x in project_exposure(project)["unallocated"]]


def commercial(filters):
	cols=_cols(("project","Project","Link","Project"),("baseline","Awarded Baseline","Link","QES Awarded Baseline"),("contract_boq","Contract BOQ","Link","BOQ"),("awarded_contract","Awarded Contract","Currency"),("tender_expected_profit","Tender Expected Profit","Currency"),("current_budget","Current Budget","Currency"),("actual_cost","Actual Cost","Currency"),("open_commitment","Open Commitment","Currency"),("original_billed","Original RA Billed","Currency"),("variation_billed","Variation Billed","Currency"),("ra_bill_count","RA Bills","Int"),("variation_bill_count","Variation RA Bills","Int"))
	rows=[]; project=filters.get("project"); baselines=frappe.get_all("QES Awarded Baseline",filters={"status":"Approved",**({"project":project} if project else {})},fields=["name","project","contract_boq","awarded_contract_amount","awarded_profit_expectation"])
	for b in baselines:
		exposure=project_exposure(b.project); original=frappe.get_all("RA Bill",filters={"project":b.project,"docstatus":["!=",2]},pluck="gross_amount"); variations=frappe.get_all("Variation RA Bill",filters={"project":b.project,"docstatus":["!=",2]},pluck="gross_amount") if frappe.db.exists("DocType", "Variation RA Bill") else []; rows.append({"project":b.project,"baseline":b.name,"contract_boq":b.contract_boq,"awarded_contract":b.awarded_contract_amount,"tender_expected_profit":b.awarded_profit_expectation,"current_budget":sum(decimal(x["approved_amount"]) for x in exposure["lines"]),"actual_cost":sum(decimal(x["actual"]) for x in exposure["lines"]),"open_commitment":sum(decimal(x["open_commitment"]) for x in exposure["lines"]),"original_billed":sum(decimal(x) for x in original),"variation_billed":sum(decimal(x) for x in variations),"ra_bill_count":len(original),"variation_bill_count":len(variations)})
	return cols,rows


FUNCTIONS={"awarded_vs_budget":awarded_vs_budget,"resource_actual":resource_actual,"procurement":procurement,"exceptions":exceptions,"revision_history":revision_history,"variance":variance,"unallocated":unallocated,"commercial":commercial}


def execute_report(key,filters=None):
	_permission(); return FUNCTIONS[key](frappe._dict(filters or {}))
