frappe.ui.form.on("QES Pricing Scenario", {
	setup(frm) {
		frm.set_query("assigned_reviewer", () => ({ filters: { enabled: 1 } }));
		frm.set_query("assigned_senior_management", () => ({ filters: { enabled: 1 } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const roles = frappe.user_roles || [];
		if (["Draft", "Rejected"].includes(frm.doc.scenario_status)) {
			frm.add_custom_button(__("Recalculate"), () => frm.save(), __("Pricing"));
			frm.add_custom_button(__("Refresh Direct Costs"), () => call_action(frm, "refresh_cost_basis"), __("Pricing"));
			frm.add_custom_button(__("Submit for Internal Review"), () => call_action(frm, "submit_for_review"), __("Approval"));
		}
		frm.add_custom_button(__("Duplicate Scenario"), () => call_action(frm, "duplicate_scenario", true), __("Pricing"));
		frm.add_custom_button(__("Select Scenario"), () => call_action(frm, "select_scenario"), __("Pricing"));
		if (frm.doc.scenario_status === "Internal Review" && (roles.includes("QES Estimation Manager") || roles.includes("System Manager"))) {
			frm.add_custom_button(__("Recommend for Senior Approval"), () => decision_dialog(frm, "manager_decision", "Recommend"), __("Approval"));
			frm.add_custom_button(__("Request Changes"), () => decision_dialog(frm, "manager_decision", "Request Changes"), __("Approval"));
		}
		if (frm.doc.scenario_status === "Senior Approval Pending" && (roles.includes("QES Senior Management") || roles.includes("System Manager"))) {
			frm.add_custom_button(__("Approve"), () => senior_dialog(frm, "Approve"), __("Approval"));
			frm.add_custom_button(__("Reject"), () => senior_dialog(frm, "Reject"), __("Approval"));
			frm.add_custom_button(__("Request Changes"), () => senior_dialog(frm, "Request Changes"), __("Approval"));
		}
		if (frm.doc.scenario_status === "Approved" && (roles.includes("QES Senior Management") || roles.includes("System Manager"))) {
			frm.add_custom_button(__("Issue Tender"), () => frappe.confirm(__("Issue and permanently freeze this approved tender revision?"), () => call_action(frm, "issue_tender", true)), __("Tender"));
		}
		if (frm.doc.issued_revision) {
			frm.add_custom_button(__("Open Issued Revision"), () => frappe.set_route("Form", "QES Estimate Revision", frm.doc.issued_revision), __("Tender"));
		}
	},
});

async function call_action(frm, method, route_result = false) {
	const result = await frappe.call({ method: `construction_management.construction_management.doctype.qes_pricing_scenario.qes_pricing_scenario.${method}`, args: { scenario: frm.doc.name }, freeze: true });
	if (route_result && result.message) {
		const doctype = method === "issue_tender" ? "QES Estimate Revision" : "QES Pricing Scenario";
		return frappe.set_route("Form", doctype, result.message);
	}
	await frm.reload_doc();
}

function decision_dialog(frm, method, decision) {
	frappe.prompt([{ fieldname: "comments", fieldtype: "Small Text", label: __("Comments"), reqd: 1 }], async (values) => {
		await frappe.call({ method: `construction_management.construction_management.doctype.qes_pricing_scenario.qes_pricing_scenario.${method}`, args: { scenario: frm.doc.name, decision, comments: values.comments }, freeze: true });
		await frm.reload_doc();
	}, __(decision));
}

function senior_dialog(frm, decision) {
	frappe.prompt([
		{ fieldname: "comments", fieldtype: "Small Text", label: __("Decision Comments"), reqd: 1 },
		{ fieldname: "acknowledge_warnings", fieldtype: "Check", label: __("I acknowledge all pricing warnings") },
	], async (values) => {
		await frappe.call({ method: "construction_management.construction_management.doctype.qes_pricing_scenario.qes_pricing_scenario.senior_decision", args: { scenario: frm.doc.name, decision, comments: values.comments, acknowledge_warnings: values.acknowledge_warnings }, freeze: true });
		await frm.reload_doc();
	}, __(decision));
}
