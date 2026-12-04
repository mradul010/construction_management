frappe.query_reports["QES BOQ Item Cost Breakdown"] = { filters: [
	{ fieldname: "estimate", label: __("Estimate"), fieldtype: "Link", options: "QES Estimate" },
	{ fieldname: "boq_item_key", label: __("BOQ Item Key"), fieldtype: "Data" },
	{ fieldname: "activity", label: __("Activity"), fieldtype: "Link", options: "QES Activity" },
] };
