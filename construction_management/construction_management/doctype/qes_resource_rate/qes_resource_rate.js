frappe.ui.form.on("QES Resource Rate", {
	estimating_resource(frm) {
		if (!frm.doc.estimating_resource) return;
		frappe.db.get_value("QES Estimating Resource", frm.doc.estimating_resource, ["base_uom", "default_currency"]).then((r) => {
			frm.set_value("uom", r.message.base_uom);
			frm.set_value("currency", r.message.default_currency);
		});
	},
});
