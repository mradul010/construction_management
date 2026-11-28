import frappe


def execute():
	"""Enable the approved GL-dashboard purchase basis for QATRA VAT Box 9."""
	fieldname = "custom_vat201_use_recorded_purchases"
	if not frappe.db.has_column("UAE VAT Settings", fieldname):
		return

	settings = frappe.db.get_value(
		"UAE VAT Settings",
		{"company": "QATRA BUILDING CONTG LLC"},
		"name",
	)
	if settings:
		frappe.db.set_value(
			"UAE VAT Settings",
			settings,
			fieldname,
			1,
			update_modified=False,
		)
