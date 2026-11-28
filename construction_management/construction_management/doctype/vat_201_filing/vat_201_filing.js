frappe.ui.form.on("VAT 201 Filing", {
	refresh(frm) {
		if (frm.is_new()) {
			frm.get_field("vat_return_preview").$wrapper.html(
				`<p class="text-muted">${__("Save the Draft to generate the VAT 201 form preview.")}</p>`
			);
			return;
		}
		frappe.call({
			method: "construction_management.construction_management.report.uae_vat_201_return.filing.preview",
			args: {name: frm.doc.name},
		}).then(({message}) => {
			if (frm.doc.name)
				frm.get_field("vat_return_preview").$wrapper.html(message);
		});
		if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_amount) > 0) {
			frm.add_custom_button(__("VAT Payment"), () => {
				frappe.new_doc("VAT 201 Payment", {
					filing: frm.doc.name,
					company: frm.doc.company,
					from_date: frm.doc.from_date,
					to_date: frm.doc.to_date,
					outstanding_before_payment: frm.doc.outstanding_amount,
					payment_amount: frm.doc.outstanding_amount,
				});
			}, __("Create"));
		}
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Adjust Filed Purchase Values"), () => adjust_purchase_values(frm));
		}
	},
});

function filed_row(frm, box, component) {
	return (frm.doc.filed_values || []).find(row => row.box === box && row.component === component);
}

function set_filed_value(frm, box, component, value, evidence) {
	let row = filed_row(frm, box, component);
	if (!row) row = frappe.model.add_child(frm.doc, "VAT 201 Filed Value", "filed_values");
	frappe.model.set_value(row.doctype, row.name, {box, component, value, evidence_reference: evidence});
}

function recalculate_totals(frm) {
	const number = (box, component) => flt(filed_row(frm, box, component)?.value);
	const evidence = __("Calculated from filed VAT box values");
	for (const [total, boxes] of [["8", ["1a", "1b", "1c", "1d", "1e", "1f", "1g", "2", "3", "4", "5", "6", "7"]], ["11", ["9", "10"]]]) {
		for (const component of ["amount", "vat_amount", "adjustment"])
			set_filed_value(frm, total, component, boxes.reduce((sum, box) => sum + number(box, component), 0), evidence);
	}
	const due = number("8", "vat_amount") + number("8", "adjustment");
	const recoverable = number("11", "vat_amount") + number("11", "adjustment");
	const liability = flt(due - recoverable, 2);
	set_filed_value(frm, "12", "amount", due, evidence);
	set_filed_value(frm, "13", "amount", recoverable, evidence);
	set_filed_value(frm, "14", "amount", liability, evidence);
	frm.set_value({filed_liability_known: 1, filed_liability: liability, amount_due_known: 1, amount_due: Math.max(0, liability)});
	frm.refresh_field("filed_values");
}

function adjust_purchase_values(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Adjust Filed Purchase Values"),
		fields: [
			{fieldname: "purchase_amount", label: __("Purchase Amount (Box 9)"), fieldtype: "Currency", options: "AED", reqd: 1,
				default: filed_row(frm, "9", "amount")?.value || 0},
			{fieldname: "purchase_vat", label: __("Recoverable VAT (Box 9)"), fieldtype: "Currency", options: "AED", reqd: 1,
				default: filed_row(frm, "9", "vat_amount")?.value || 0},
			{fieldname: "evidence_reference", label: __("Adjustment Evidence / Reference"), fieldtype: "Data", reqd: 1,
				description: __("Reference the submitted VAT return or supporting reconciliation.")},
		],
		primary_action_label: __("Apply Adjustment"),
		primary_action(values) {
			set_filed_value(frm, "9", "amount", values.purchase_amount, values.evidence_reference);
			set_filed_value(frm, "9", "vat_amount", values.purchase_vat, values.evidence_reference);
			recalculate_totals(frm);
			if (!frm.doc.reason)
				frm.set_value("reason", __("Filed purchase values adjusted to match the submitted VAT return."));
			dialog.hide();
			frappe.show_alert({message: __("Filed values recalculated. Save the draft to update the preview."), indicator: "blue"});
		},
	});
	dialog.show();
}
