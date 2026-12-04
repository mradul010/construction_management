frappe.query_reports["QES Detailed Estimate BOQ"] = { filters: [
	{ fieldname: "estimate", label: __("Estimate"), fieldtype: "Link", options: "QES Estimate" },
	{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
	{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
	{ fieldname: "section", label: __("Section"), fieldtype: "Data" },
] };
