const CONSTRUCTION_PO_METHOD =
	"construction_management.construction_management.purchase_order";

frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Request QES Budget Exception"), () => {
				frappe.prompt([{fieldname:"justification",fieldtype:"Small Text",label:__("Business Justification"),reqd:1}], async values => {
					const r=await frappe.call({method:"construction_management.construction_management.doctype.qes_po_budget_exception.qes_po_budget_exception.create_from_purchase_order",args:{purchase_order:frm.doc.name,justification:values.justification},freeze:true});
					if (r.message && r.message.length) frappe.set_route("Form","QES PO Budget Exception",r.message[0]);
				}, __("QES Budget Exception"));
			}, __("QES Cost Control"));
		}
		if (!frm.doc.sc_work_order || frm.doc.docstatus !== 1 || frm.doc.status === "Cancelled") {
			return;
		}

		frm.add_custom_button(
			__("SC Bill"),
			function () {
				frappe.model.open_mapped_doc({
					method: `${CONSTRUCTION_PO_METHOD}.make_sc_bill`,
					frm: frm,
				});
			},
			__("Create"),
		);
	},
});
