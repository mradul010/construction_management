frappe.ui.form.on("QES Estimating Resource", {
	setup(frm) {
		frm.set_query("category", () => ({ filters: { is_group: 1, active: 1 } }));
		frm.set_query("sub_category", () => ({ filters: { parent_node: frm.doc.category || "__none", active: 1 } }));
		frm.set_query("item", "item_mappings", () => ({ filters: { disabled: 0 } }));
	},
	category(frm) {
		if (frm.doc.sub_category) frm.set_value("sub_category", null);
	},
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Price History"), () => frappe.set_route("query-report", "QES Resource Price History", { resource: frm.doc.name }));
		if (frappe.model.can_create("QES Resource Price Evidence")) {
			frm.add_custom_button(__("Import Purchase Evidence"), () => show_purchase_evidence_dialog(frm), __("Create"));
		}
	},
});

async function show_purchase_evidence_dialog(frm) {
	const response = await frappe.call({ method: "construction_management.construction_management.doctype.qes_estimating_resource.qes_estimating_resource.get_purchase_price_candidates", args: { resource: frm.doc.name }, freeze: true });
	const rows = response.message || [];
	if (!rows.length) return frappe.msgprint(__("No submitted purchasing rows were found for mapped Items."));
	const dialog = new frappe.ui.Dialog({
		title: __("Import Purchase Evidence"),
		fields: [{ fieldname: "row", fieldtype: "Select", label: __("Purchasing Row"), reqd: 1, options: rows.map((r, i) => `${i + 1}. ${r.source_type} ${r.source_document} — ${r.item} — ${r.currency} ${r.base_rate}/${r.uom}`) }],
		primary_action_label: __("Create Evidence"),
		primary_action: async (values) => {
			const index = Number(values.row.split(".")[0]) - 1;
			const created = await frappe.call({ method: "construction_management.construction_management.doctype.qes_estimating_resource.qes_estimating_resource.create_evidence_from_purchase", args: { resource: frm.doc.name, candidate: rows[index] }, freeze: true });
			dialog.hide();
			frappe.set_route("Form", "QES Resource Price Evidence", created.message);
		},
	});
	dialog.show();
}
