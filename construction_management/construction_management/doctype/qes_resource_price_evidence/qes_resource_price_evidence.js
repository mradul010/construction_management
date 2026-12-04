frappe.ui.form.on("QES Resource Price Evidence", {
	setup(frm) {
		frm.set_query("item", () => ({
			query: "construction_management.construction_management.doctype.qes_resource_price_evidence.qes_resource_price_evidence.mapped_item_query",
			filters: { resource: frm.doc.resource },
		}));
	},
	async resource(frm) {
		if (frm.doc.item) await frm.set_value("item", null);
		if (!frm.doc.resource) return;
		const response = await frappe.db.get_value("QES Estimating Resource", frm.doc.resource, ["base_uom", "default_currency"]);
		await frm.set_value({ uom: response.message.base_uom, currency: response.message.default_currency });
	},
});
