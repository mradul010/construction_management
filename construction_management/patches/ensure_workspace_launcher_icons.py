import frappe


APP_NAME = "construction_management"
ICONS = (
	{
		"label": "Material Consumption",
		"workspace": "Material Consumption",
		"logo_url": "/assets/construction_management/images/material_consumption.svg",
		"icon": "box",
		"idx": 31,
	},
	{
		"label": "Construction Activity",
		"workspace": "Construction Activity",
		"logo_url": "/assets/construction_management/images/construction_activity.svg",
		"icon": "hard-hat",
		"idx": 32,
	},
)


def execute():
	for config in ICONS:
		ensure_workspace_sidebar(config)
		ensure_icon(config)
	frappe.cache.delete_key("desktop_icons")


def ensure_workspace_sidebar(config):
	values = {
		"title": config["workspace"],
		"module": "Construction Activity" if config["workspace"] == "Construction Activity" else "Construction Management",
		"app": APP_NAME,
		"header_icon": config["icon"],
		"standard": 1,
	}
	if frappe.db.exists("Workspace Sidebar", config["workspace"]):
		frappe.db.set_value("Workspace Sidebar", config["workspace"], values, update_modified=False)
		return

	frappe.get_doc({
			"doctype": "Workspace Sidebar",
			"name": config["workspace"],
			**values,
			"items": [
				{
					"label": "Home",
					"link_to": config["workspace"],
					"link_type": "Workspace",
					"type": "Link",
				}
			],
		}
	).insert(ignore_permissions=True)


def ensure_icon(config):
	values = {
		"label": config["label"],
		"app": APP_NAME,
		"icon_type": "Link",
		"link_type": "Workspace Sidebar",
		"link_to": config["workspace"],
		"icon": config["icon"],
		"logo_url": config["logo_url"],
		"hidden": 0,
		"standard": 1,
		"idx": config["idx"],
		"parent_icon": "",
	}

	icon_name = frappe.db.exists("Desktop Icon", config["label"])
	if icon_name:
		frappe.db.set_value("Desktop Icon", icon_name, values, update_modified=False)
		return

	frappe.get_doc({"doctype": "Desktop Icon", **values}).insert(ignore_permissions=True)
