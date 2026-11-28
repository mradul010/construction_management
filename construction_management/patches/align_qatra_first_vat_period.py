import frappe


def execute():
	"""Align QATRA's still-open first VAT return with its extended initial period."""
	periods = frappe.get_all(
		"VAT 201 Filing Period",
		filters={
			"parent": "QATRA BUILDING CONTG LLC",
			"parenttype": "UAE VAT Settings",
			"label": "First VAT Return",
			"from_date": "2026-05-01",
			"to_date": "2026-07-31",
			"status": ["!=", "Filed"],
		},
		pluck="name",
	)
	for period in periods:
		frappe.db.set_value(
			"VAT 201 Filing Period",
			period,
			"from_date",
			"2026-04-01",
			update_modified=False,
		)
