frappe.ui.form.on("QES Execution Budget", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (["Draft","Rejected"].includes(frm.doc.status)) frm.add_custom_button(__("Submit for Approval"), async()=>{await frappe.call({method:"construction_management.construction_management.doctype.qes_execution_budget.qes_execution_budget.submit_for_approval",args:{name:frm.doc.name},freeze:true});frm.reload_doc();});
		if (frm.doc.status==="Pending Approval") frm.add_custom_button(__("Approve"),async()=>{await frappe.call({method:"construction_management.construction_management.doctype.qes_execution_budget.qes_execution_budget.approve",args:{name:frm.doc.name},freeze:true});frm.reload_doc();});
		if (frm.doc.status==="Approved"&&frm.doc.is_current) frm.add_custom_button(__("Create Budget Revision"),()=>frappe.prompt([{fieldname:"reason",fieldtype:"Small Text",label:__("Revision Reason"),reqd:1}],async(v)=>{const r=await frappe.call({method:"construction_management.construction_management.doctype.qes_execution_budget.qes_execution_budget.create_revision",args:{name:frm.doc.name,reason:v.reason},freeze:true});frappe.set_route("Form","QES Execution Budget",r.message);},__("Budget Revision")));
		frm.add_custom_button(__("Review Live Exposure"),async()=>{const r=await frappe.call({method:"construction_management.construction_management.doctype.qes_execution_budget.qes_execution_budget.refresh_exposure",args:{name:frm.doc.name},freeze:true});frappe.msgprint(__("Live exposure calculated from submitted Purchase Orders and Purchase Invoices. Unallocated rows: {0}",[r.message.unallocated.length]));});
	}
});
