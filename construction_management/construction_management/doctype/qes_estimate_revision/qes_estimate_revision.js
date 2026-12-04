frappe.ui.form.on("QES Estimate Revision", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Download Client BOQ Excel"), () => {
			window.open(`/api/method/construction_management.construction_management.doctype.qes_estimate_revision.qes_estimate_revision.download_tender_excel?revision=${encodeURIComponent(frm.doc.name)}`);
		}, __("Tender"));
		frm.add_custom_button(__("Print Client Tender BOQ"), () => frappe.set_route("print", frm.doctype, frm.doc.name), __("Tender"));
		frm.add_custom_button(__("Start New Tender Revision"), () => {
			frappe.prompt([{ fieldname: "reason", fieldtype: "Small Text", label: __("Revision Reason"), reqd: 1 }], async (values) => {
				const result = await frappe.call({ method: "construction_management.construction_management.doctype.qes_pricing_scenario.qes_pricing_scenario.create_scenario_from_revision", args: { revision: frm.doc.name, reason: values.reason }, freeze: true });
				frappe.set_route("Form", "QES Pricing Scenario", result.message);
			}, __("New Tender Revision"));
		}, __("Tender"));
		if (frm.doc.issue_status === "Issued") {
			frm.add_custom_button(__("Mark as Awarded"), () => {
				frappe.prompt([
					{fieldname:"award_reference",fieldtype:"Data",label:__("Award Reference"),reqd:1},
					{fieldname:"award_date",fieldtype:"Date",label:__("Award Date"),default:frappe.datetime.get_today(),reqd:1},
					{fieldname:"create_project",fieldtype:"Check",label:__("Create New ERPNext Project")},
					{fieldname:"project",fieldtype:"Link",options:"Project",label:__("Existing ERPNext Project")},
					{fieldname:"awarded_contract_amount",fieldtype:"Currency",label:__("Awarded Contract Amount"),default:frm.doc.tender_selling_amount,reqd:1},
					{fieldname:"adjustment_reason",fieldtype:"Small Text",label:__("Award Adjustment Reason")}
				], async values => {
					const r=await frappe.call({method:"construction_management.construction_management.doctype.qes_awarded_baseline.qes_awarded_baseline.create_award_draft",args:{revision:frm.doc.name,...values},freeze:true});
					frappe.set_route("Form","QES Awarded Baseline",r.message);
				}, __("Create Awarded Project"));
			}, __("Award"));
		}
	},
});
