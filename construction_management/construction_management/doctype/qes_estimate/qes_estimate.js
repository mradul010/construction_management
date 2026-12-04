frappe.ui.form.on("QES Estimate", {
	setup(frm) {
		frm.set_query("project", () => ({ filters: frm.doc.company ? { company: frm.doc.company } : {} }));
		frm.set_query("category", "boq_items", () => ({ filters: { is_group: 1, active: 1 } }));
		frm.set_query("sub_category", "boq_items", (doc, cdt, cdn) => ({ filters: { parent_node: locals[cdt][cdn].category || "__none", active: 1 } }));
		frm.set_query("erpnext_item", "boq_items", () => ({ filters: { disabled: 0 } }));
		frm.set_query("activity", "boq_items", () => ({ filters: { active: 1 } }));
		frm.set_query("activity_version", "boq_items", (doc, cdt, cdn) => ({ filters: { activity: locals[cdt][cdn].activity || "__none", docstatus: 1, status: "Released" } }));
		frm.set_query("activity", "activity_allocations", () => ({ filters: { active: 1 } }));
		frm.set_query("activity_version", "activity_allocations", (doc, cdt, cdn) => ({ filters: { activity: locals[cdt][cdn].activity || "__none", docstatus: 1, status: "Released" } }));
	},
	async project(frm) {
		if (!frm.doc.project) return;
		const result = await frappe.db.get_value("Project", frm.doc.project, ["customer", "company"]);
		if (result.message.customer) await frm.set_value("customer", result.message.customer);
		if (result.message.company) await frm.set_value("company", result.message.company);
	},
	refresh(frm) {
		render_summaries(frm);
		if (frm.is_new()) return;
		frm.add_custom_button(__("Recalculate Using Saved Rates"), () => recalculate(frm), __("Costing"));
		frm.add_custom_button(__("Refresh Rates From Library"), () => preview_refresh(frm), __("Costing"));
		frm.add_custom_button(__("Add Activity Allocation"), () => add_allocation(frm), __("Costing"));
		frm.add_custom_button(__("Import Client BOQ"), () => frappe.new_doc("QES BOQ Import Batch", { estimate: frm.doc.name }), __("BOQ"));
		frm.add_custom_button(__("Duplicate Draft Estimate"), () => duplicate_estimate(frm));
		frm.add_custom_button(__("Create Pricing Scenario"), () => create_pricing_scenario(frm), __("Commercial Pricing"));
		frm.add_custom_button(__("View Pricing Scenarios"), () => frappe.set_route("List", "QES Pricing Scenario", { estimate: frm.doc.name }), __("Commercial Pricing"));
		frm.add_custom_button(__("Review Tender Pricing"), () => frappe.set_route("query-report", "QES Tender Pricing Summary", { estimate: frm.doc.name }), __("Commercial Pricing"));
		frm.add_custom_button(__("View Issued Tender Revisions"), () => frappe.set_route("List", "QES Estimate Revision", { estimate: frm.doc.name }), __("Commercial Pricing"));
	},
});

frappe.ui.form.on("QES Estimate BOQ Item", {
	boq_items_add(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, { row_key: qes_key(), sequence: frm.doc.boq_items.length });
	},
	category(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "sub_category", null);
	},
	async erpnext_item(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.erpnext_item) return;
		const result = await frappe.db.get_value("Item", row.erpnext_item, ["item_name", "stock_uom"]);
		if (!row.description) await frappe.model.set_value(cdt, cdn, "description", result.message.item_name);
		if (!row.uom) await frappe.model.set_value(cdt, cdn, "uom", result.message.stock_uom);
	},
	async activity(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.activity) return;
		const result = await frappe.db.get_value("QES Activity", row.activity, ["current_version", "output_uom"]);
		await frappe.model.set_value(cdt, cdn, { activity_version: result.message.current_version, uom: row.uom || result.message.output_uom, costing_method: "Activity Based" });
	},
});

frappe.ui.form.on("QES Estimate Activity Allocation", {
	activity_allocations_add(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "allocation_key", qes_key());
	},
	async activity(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.activity) return;
		const result = await frappe.db.get_value("QES Activity", row.activity, "current_version");
		await frappe.model.set_value(cdt, cdn, "activity_version", result.message.current_version);
	},
});

async function recalculate(frm) {
	await frm.save();
	const result = await frappe.call({ method: "construction_management.construction_management.doctype.qes_estimate.qes_estimate.recalculate_estimate", args: { estimate: frm.doc.name }, freeze: true, freeze_message: __("Recalculating from saved snapshots...") });
	await frm.reload_doc();
	frappe.show_alert({ message: __("Direct cost recalculated: {0}", [format_currency(result.message.total_direct_cost, frm.doc.currency)]), indicator: "green" });
}

async function preview_refresh(frm) {
	await frm.save();
	const result = await frappe.call({ method: "construction_management.construction_management.doctype.qes_estimate.qes_estimate.get_rate_refresh_preview", args: { estimate: frm.doc.name } });
	const changes = result.message || [];
	if (!changes.length) return frappe.msgprint(__("All allocations already use the current released Activity Versions."));
	const rows = changes.map((row) => `<tr><td>${frappe.utils.escape_html(row.boq_item || "")}</td><td>${frappe.utils.escape_html(row.activity)}</td><td>${frappe.utils.escape_html(row.from_version)}</td><td>${frappe.utils.escape_html(row.to_version)}</td><td>${row.skipped ? __("Skipped — overrides exist") : __("Will update")}</td></tr>`).join("");
	frappe.confirm(
		`<div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("BOQ Item")}</th><th>${__("Activity")}</th><th>${__("From")}</th><th>${__("To")}</th><th>${__("Action")}</th></tr></thead><tbody>${rows}</tbody></table></div>`,
		async () => {
			const refreshed = await frappe.call({ method: "construction_management.construction_management.doctype.qes_estimate.qes_estimate.refresh_rates_from_library", args: { estimate: frm.doc.name, confirmed: 1 }, freeze: true });
			await frm.reload_doc();
			frappe.msgprint(__("Updated {0} allocations; skipped {1} overridden allocations.", [refreshed.message.updated, refreshed.message.skipped]));
		},
	);
}

function add_allocation(frm) {
	const items = (frm.doc.boq_items || []).filter((row) => row.row_type === "Item");
	if (!items.length) return frappe.msgprint(__("Add and save at least one measurable BOQ item first."));
	const options = items.map((row) => ({ label: `${row.item_code || row.sequence} — ${row.description}`, value: row.row_key }));
	const dialog = new frappe.ui.Dialog({
		title: __("Add Internal Activity Allocation"),
		fields: [
			{ fieldname: "boq_item_key", fieldtype: "Select", label: __("BOQ Item"), options, reqd: 1 },
			{ fieldname: "activity", fieldtype: "Link", label: __("Activity"), options: "QES Activity", reqd: 1, get_query: () => ({ filters: { active: 1 } }) },
			{ fieldname: "activity_version", fieldtype: "Link", label: __("Released Version"), options: "QES Activity Version", reqd: 1, get_query: () => ({ filters: { activity: dialog.get_value("activity") || "__none", docstatus: 1, status: "Released" } }) },
			{ fieldname: "activity_quantity", fieldtype: "Float", label: __("Activity Quantity"), default: 1, reqd: 1 },
			{ fieldname: "allocation_type", fieldtype: "Select", label: __("Allocation Type"), options: "Quantity\nBOQ Quantity\nFixed", default: "Quantity", reqd: 1 },
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			const item = items.find((row) => row.row_key === values.boq_item_key);
			frappe.model.set_value(item.doctype, item.name, "costing_method", "Activity Based");
			if (!item.activity) frappe.model.set_value(item.doctype, item.name, { activity: values.activity, activity_version: values.activity_version });
			frm.add_child("activity_allocations", { allocation_key: qes_key(), boq_item_key: item.row_key, boq_item_label: `${item.item_code || item.sequence} — ${item.description}`, activity: values.activity, activity_version: values.activity_version, activity_quantity: values.activity_quantity, allocation_type: values.allocation_type, included_in_client_boq_amount: 1, floor: item.floor, zone: item.zone });
			frm.refresh_field("activity_allocations");
			dialog.hide();
		},
	});
	dialog.show();
}

async function duplicate_estimate(frm) {
	const result = await frappe.call({ method: "construction_management.construction_management.doctype.qes_estimate.qes_estimate.duplicate_estimate", args: { estimate: frm.doc.name }, freeze: true });
	frappe.set_route("Form", "QES Estimate", result.message);
}

async function create_pricing_scenario(frm) {
	const values = await new Promise((resolve) => frappe.prompt([{ fieldname: "scenario_name", fieldtype: "Data", label: __("Scenario Name"), default: __("Standard Pricing"), reqd: 1 }], resolve, __("Create Pricing Scenario")));
	if (!values) return;
	const result = await frappe.call({ method: "construction_management.construction_management.doctype.qes_pricing_scenario.qes_pricing_scenario.create_pricing_scenario", args: { estimate: frm.doc.name, scenario_name: values.scenario_name }, freeze: true });
	frappe.set_route("Form", "QES Pricing Scenario", result.message);
}

function qes_key() {
	return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`.slice(0, 12);
}

function render_summaries(frm) {
	const parse = (value) => { try { return JSON.parse(value || "{}"); } catch (e) { return {}; } };
	const quantities = parse(frm.doc.total_boq_quantity_summary);
	const sections = parse(frm.doc.section_cost_summary);
	const table = (rows, headers) => `<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
	frm.get_field("quantity_summary_html").$wrapper.html(table(Object.entries(quantities).map(([uom, qty]) => `<tr><td>${frappe.utils.escape_html(uom)}</td><td>${format_number(qty)}</td></tr>`), [__("UOM"), __("Total Quantity")]));
	frm.get_field("section_summary_html").$wrapper.html(table(Object.entries(sections).map(([section, cost]) => `<tr><td>${frappe.utils.escape_html(section)}</td><td>${format_currency(cost, frm.doc.currency)}</td></tr>`), [__("Section"), __("Direct Cost")]));
}
