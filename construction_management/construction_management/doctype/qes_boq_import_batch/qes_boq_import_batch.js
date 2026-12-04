frappe.ui.form.on("QES BOQ Import Batch", {
	refresh(frm) {
		render_preview(frm);
		if (frm.is_new()) return;
		if (frm.doc.source_file && frm.doc.import_status !== "Completed") {
			frm.add_custom_button(__("Load / Refresh Preview"), () => prepare_preview(frm), __("Import"));
			frm.add_custom_button(__("Validate"), () => validate_batch(frm), __("Import"));
		}
		if (frm.doc.import_status === "Validated") {
			frm.add_custom_button(__("Import BOQ"), () => import_batch(frm), __("Import"));
		}
		if (frm.doc.estimate) frm.add_custom_button(__("Open Estimate"), () => frappe.set_route("Form", "QES Estimate", frm.doc.estimate));
	},
	source_file(frm) {
		if (!frm.is_new()) frm.set_value("import_status", "Draft");
	},
	worksheet(frm) {
		if (frm.doc.import_status === "Validated") frm.set_value("import_status", "Previewed");
	},
	header_row(frm) {
		if (frm.doc.import_status === "Validated") frm.set_value("import_status", "Previewed");
	},
});

frappe.ui.form.on("QES Import Column Mapping", {
	target_field(frm) {
		if (frm.doc.import_status === "Validated") frm.set_value("import_status", "Previewed");
	},
});

async function prepare_preview(frm) {
	const result = await frappe.call({
		method: "construction_management.construction_management.doctype.qes_boq_import_batch.qes_boq_import_batch.prepare_preview",
		args: { batch: frm.doc.name, worksheet: frm.doc.worksheet, header_row: frm.doc.header_row || 1 },
		freeze: true,
		freeze_message: __("Reading BOQ file..."),
	});
	await frm.reload_doc();
	const sheets = result.message.worksheets || [];
	if (sheets.length > 1) {
		const dialog = new frappe.ui.Dialog({
			title: __("Select Worksheet"),
			fields: [{ fieldname: "worksheet", fieldtype: "Select", label: __("Worksheet"), options: sheets, default: result.message.worksheet, reqd: 1 }],
			primary_action_label: __("Preview Sheet"),
			primary_action: async (values) => {
				dialog.hide();
				await frm.set_value("worksheet", values.worksheet);
				await frm.save();
				await frappe.call({ method: "construction_management.construction_management.doctype.qes_boq_import_batch.qes_boq_import_batch.prepare_preview", args: { batch: frm.doc.name, worksheet: values.worksheet, header_row: frm.doc.header_row || 1 }, freeze: true });
				await frm.reload_doc();
			},
		});
		dialog.show();
	}
}

function render_preview(frm) {
	let preview = {};
	try { preview = JSON.parse(frm.doc.preview_data || "{}"); } catch (e) { preview = {}; }
	const headers = preview.headers || [];
	const rows = preview.rows || [];
	if (!headers.length) return frm.get_field("preview_html").$wrapper.empty();
	const head = headers.map((value) => `<th>${frappe.utils.escape_html(String(value || ""))}</th>`).join("");
	const body = rows.map((row) => `<tr>${headers.map((_, index) => `<td>${frappe.utils.escape_html(String((row || [])[index] ?? ""))}</td>`).join("")}</tr>`).join("");
	frm.get_field("preview_html").$wrapper.html(`<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`);
}

async function validate_batch(frm) {
	await frm.save();
	const result = await frappe.call({ method: "construction_management.construction_management.doctype.qes_boq_import_batch.qes_boq_import_batch.validate_import", args: { batch: frm.doc.name }, freeze: true, freeze_message: __("Validating BOQ rows...") });
	await frm.reload_doc();
	frappe.msgprint(__("Validation: {0} rows, {1} errors, {2} warnings.", [result.message.rows, result.message.errors, result.message.warnings]));
}

function import_batch(frm) {
	frappe.confirm(
		__("Import the validated rows into Estimate {0}? This does not modify the operational BOQ.", [frm.doc.estimate]),
		async () => {
			await frm.save();
			const result = await frappe.call({ method: "construction_management.construction_management.doctype.qes_boq_import_batch.qes_boq_import_batch.execute_import", args: { batch: frm.doc.name }, freeze: true, freeze_message: __("Importing BOQ in one transaction...") });
			await frm.reload_doc();
			frappe.show_alert({ message: __("Imported {0} rows.", [result.message.imported]), indicator: "green" });
		},
	);
}
