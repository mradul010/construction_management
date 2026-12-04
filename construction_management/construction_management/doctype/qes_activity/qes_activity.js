frappe.ui.form.on("QES Activity", {
	setup(frm) {
		frm.set_query("category", () => ({ filters: { is_group: 1, active: 1 } }));
		frm.set_query("sub_category", () => ({ filters: { parent_node: frm.doc.category || "__none", active: 1 } }));
	},
	category(frm) {
		if (frm.doc.sub_category) frm.set_value("sub_category", null);
	},
	refresh(frm) {
		if (!frm.is_new() && frappe.model.can_create("QES Activity Version")) {
			frm.add_custom_button(__("New Rate Build-up"), () => frappe.new_doc("QES Activity Version", { activity: frm.doc.name, output_uom: frm.doc.output_uom }));
		}
	},
});
