frappe.ui.form.on("QES Activity Version", {
	setup(frm) {
		frm.set_query("resource", "components", () => ({ filters: { active: 1 } }));
		frm.set_query("child_activity_version", "components", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			return { filters: { activity: row.child_activity || "__none", status: "Released", docstatus: 1 } };
		});
	},
	activity(frm) {
		if (!frm.doc.activity) return;
		frappe.db.get_value("QES Activity", frm.doc.activity, "output_uom").then((r) => frm.set_value("output_uom", r.message.output_uom));
	},
	refresh(frm) {
		frm.set_df_property("components", "read_only", frm.doc.docstatus === 1);
		if (!frm.is_new()) frm.add_custom_button(__("Cost Breakdown"), () => frappe.set_route("query-report", "QES Activity Cost Breakdown", { activity: frm.doc.activity, version: frm.doc.name }));
	},
});

frappe.ui.form.on("QES Activity Component", {
	async resource(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.resource) return;
		const response = await frappe.call({ method: "construction_management.construction_management.doctype.qes_activity_version.qes_activity_version.get_resource_suggestion", args: { resource: row.resource, effective_date: frm.doc.effective_date } });
		const value = response.message || {};
		await frappe.model.set_value(cdt, cdn, { description: value.description, uom: value.uom, rate: value.rate || 0, selected_resource_rate: value.resource_rate, rate_override: 0, override_reason: null });
	},
	component_type(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.component_type === "Fixed Allowance") frappe.model.set_value(cdt, cdn, "calculation_method", "Fixed");
		if (row.component_type === "Percentage Allowance") frappe.model.set_value(cdt, cdn, "calculation_method", "Percentage");
	},
	child_activity(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "child_activity_version", null);
	},
});
