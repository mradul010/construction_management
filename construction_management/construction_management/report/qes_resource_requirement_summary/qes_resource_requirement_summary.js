frappe.query_reports["QES Resource Requirement Summary"] = { filters: [
	{ fieldname: "estimate", label: __("Estimate"), fieldtype: "Link", options: "QES Estimate" },
	{ fieldname: "resource", label: __("Resource"), fieldtype: "Link", options: "QES Estimating Resource" },
] };
