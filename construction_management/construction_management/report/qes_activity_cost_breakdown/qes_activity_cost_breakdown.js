frappe.query_reports["QES Activity Cost Breakdown"] = {
	filters: [
		{ fieldname: "activity", label: __("Activity"), fieldtype: "Link", options: "QES Activity" },
		{ fieldname: "version", label: __("Version"), fieldtype: "Link", options: "QES Activity Version", get_query() { return { filters: { activity: frappe.query_report.get_filter_value("activity") || "__none" } }; } },
	],
};
