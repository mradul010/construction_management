frappe.query_reports["QES Resource Price History"] = {
	filters: [
		{ fieldname: "resource", label: __("Resource"), fieldtype: "Link", options: "QES Estimating Resource" },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date" },
		{ fieldname: "source_type", label: __("Price Source"), fieldtype: "Select", options: "\nSupplier Quotation\nPurchase Order\nPurchase Invoice\nHistorical Purchase\nManually Entered Estimate\nApproved Standard Rate" },
		{ fieldname: "currency", label: __("Currency"), fieldtype: "Link", options: "Currency" },
	],
};
