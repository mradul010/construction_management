frappe.ui.form.on("QES Awarded Baseline", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.status === "Draft") frm.add_custom_button(__("Submit for Approval"), async () => { await frappe.call({method:"construction_management.construction_management.doctype.qes_awarded_baseline.qes_awarded_baseline.submit_for_approval",args:{name:frm.doc.name},freeze:true}); frm.reload_doc(); });
		if (frm.doc.status === "Pending Approval") frm.add_custom_button(__("Approve & Create Initial Budget"), async () => { const r=await frappe.call({method:"construction_management.construction_management.doctype.qes_awarded_baseline.qes_awarded_baseline.approve",args:{name:frm.doc.name},freeze:true}); frappe.set_route("Form","QES Execution Budget",r.message.budget); });
		if (frm.doc.status === "Approved" && !frm.doc.contract_boq) frm.add_custom_button(__("Create Contract BOQ"), async () => { const r=await frappe.call({method:"construction_management.construction_management.doctype.qes_awarded_baseline.qes_awarded_baseline.create_contract_boq",args:{name:frm.doc.name,confirmed:1},freeze:true}); frappe.set_route("Form","BOQ",r.message); });
	}
});
