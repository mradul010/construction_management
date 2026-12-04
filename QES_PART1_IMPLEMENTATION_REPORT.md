# Qatra Estimation Studio — Part 1 Implementation Report

## Implemented functionality

- Dedicated **Qatra Estimation Studio** workspace with resource, evidence, rates, activities, version builder, and report navigation.
- Resource library with stable code/name, type, active status, BOQ classification, UOM/currency, rate policy, technical details, and many-to-one ERPNext Item mappings.
- Category-dependent subcategory filtering, clearing on category change, and server validation of active direct-parent relationships.
- Item mappings with code/name search, fetched Item name/group/stock UOM, explicit conversion factors, duplicate prevention, and one preferred mapping.
- Manual price evidence plus an in-form importer that reads submitted Supplier Quotations, Purchase Orders, and Purchase Invoices for mapped Items.
- Evidence normalization including commercial add-ons. Missing UOM conversions or differing currencies produce a visible non-comparable warning rather than an assumed factor/rate.
- Submitted standard resource-rate approvals with evidence references, segregation of proposal/approval, effective periods, overlap rejection, and historical retention.
- Activity library and versioned rate builder supporting materials, labour, equipment, subcontract, fixed allowances, percentage allowances, and child activities.
- Server-side `Decimal` calculation service, saved component/rate snapshots, category totals, unit cost, calculation warnings, rate overrides with reasons, and released-version protection.
- Released nested activity references with currency checks, cycle detection, and a three-level nesting limit.
- Resource Price History and Activity Cost Breakdown script reports.
- QES Estimator, QES Estimation Manager, and QES Approver role creation during install/migrate, with DocType/report/workspace permissions.

## Existing DocTypes reused

- `BOQ Category`: shared hierarchy for QES category/subcategory. An additive `active` field was introduced; existing BOQ relationships and logic are unchanged.
- ERPNext `Item`, `Item Group`, `UOM`, `Currency`, `Supplier`, `Supplier Quotation`, `Purchase Order`, and `Purchase Invoice`.
- `BOQ`, `BOQ Item`, and `BOQ Cost Component` were inspected but not modified or integrated by QES Part 1.

## New DocTypes

- `QES Estimating Resource`
- `QES Resource Item Mapping` (child)
- `QES Resource Price Evidence`
- `QES Resource Rate` (submittable approval)
- `QES Activity`
- `QES Activity Version` (submittable release)
- `QES Activity Component` (child)

## Master relationships

`BOQ Category group → direct child BOQ Category → QES Estimating Resource → ERPNext Item mapping(s)`

`QES Estimating Resource → price evidence → submitted approved resource rate`

`QES Activity → QES Activity Version → component rows → resource/rate or released child activity version`

Purchasing documents remain authoritative. QES stores references and normalized evidence only; it does not create or alter purchasing, stock, valuation, accounting, BOQ, or RA Bill transactions.

## Calculation formulas

- Direct: `adjusted quantity × rate`.
- Material wastage: `adjusted quantity = quantity × (1 + wastage / 100)`; applied once.
- Fixed allowance: the row rate is the cost.
- Percentage allowance: `selected non-allowance category base × percentage / 100`. Percentage rows run after all direct rows, so results do not depend on grid order.
- Productivity: `quantity × (crew/period cost ÷ productivity per period)`.
- Contact-area formwork: `contact area × rate`; reusable formwork: `contact area × rate ÷ reuse count`.
- Child activity: `quantity × released child-version unit cost`.
- Unit activity cost: `sum of all component costs ÷ output quantity`.
- Evidence normalization: `sum(base rate + freight + fabrication + delivery + other charges) ÷ conversion factor`.

For an Item mapping, the conversion factor is the number of resource-base-UOM units represented by one Item stock-UOM unit. ERPNext Item UOM conversion is combined with the mapping factor when evidence uses a configured purchase UOM.

## UI behavior

- Resource and Activity category selectors show active group categories; subcategory selectors show only active direct children and clear when category changes.
- Resource links search by readable name and stable code. Item links use ERPNext Item titles while retaining Item codes.
- Resource forms open price history and can import valid purchasing rows into a new evidence document for review.
- New activity versions fetch the effective approved resource rate as a suggestion. A saved selected rate remains pinned; later master-rate changes do not silently replace it.
- Rate overrides require an Estimation Manager/System Manager and a reason.
- Saving a draft recalculates component and summary values on the server. Submitting releases and freezes the version.
- Activity forms provide a New Rate Build-up action; version forms link to their cost-breakdown report.

## Exact QES files changed

Modified existing files:

- `construction_management/construction_management/doctype/boq_category/boq_category.json`
- `construction_management/construction_management/setup.py`

Added documentation and service:

- `QES_PART1_ARCHITECTURE.md`
- `QES_PART1_IMPLEMENTATION_REPORT.md`
- `construction_management/construction_management/qes_calculation.py`

Added DocType directories (each includes `__init__.py`, JSON metadata, Python controller where applicable, and form JavaScript where applicable):

- `construction_management/construction_management/doctype/qes_estimating_resource/`
- `construction_management/construction_management/doctype/qes_resource_item_mapping/`
- `construction_management/construction_management/doctype/qes_resource_price_evidence/`
- `construction_management/construction_management/doctype/qes_resource_rate/`
- `construction_management/construction_management/doctype/qes_activity/`
- `construction_management/construction_management/doctype/qes_activity_version/`
- `construction_management/construction_management/doctype/qes_activity_component/`

Added reports and workspace:

- `construction_management/construction_management/report/qes_resource_price_history/`
- `construction_management/construction_management/report/qes_activity_cost_breakdown/`
- `construction_management/construction_management/workspace/qatra_estimation_studio/`

Pre-existing uncommitted RA Bill, Variation RA Bill, fixture, hook, and Construction Management workspace changes were preserved and not incorporated into QES.

## Known limitations

- Currency exchange is intentionally not guessed. Every component and nested activity must already be rated in the activity-version currency; create an explicitly converted resource rate when needed.
- Component quantities must be entered in the resource base UOM. Evidence can normalize configured Item purchase/stock UOMs, but the activity builder does not infer geometric or density conversions.
- Formwork supports direct/fixed rows, contact-area costing, and `contact area × rate ÷ reuse count` amortization; reusable formwork inventory/asset movements are outside Part 1.
- Nested activities are limited to three child levels.
- Approval/release uses Frappe submit permissions and controller checks, not a separately configured Workflow document.
- No Estimate, Tender, BOQ import/insertion, project budget, actual-cost, or RA Bill integration is included.

## Part 2 dependency

Part 2 should reference and snapshot a submitted `QES Activity Version`, copying its component breakdown into the future estimate staging model. It must not resolve old estimate rows against the newest resource rate. BOQ insertion should remain a later explicit operation and must not update original BOQ totals implicitly.

## Required site synchronization

No migration, deployment, build, restart, or production data change was run. In the intended deployment window:

1. Back up the site and review the worktree so unrelated pending changes are handled separately.
2. Run `bench --site qatra migrate` to sync DocTypes, reports, workspace, the additive category field, and QES roles.
3. Run `bench build --app construction_management` if production assets are not built by the deployment process.
4. Clear cache/restart processes according to the normal deployment procedure.
5. Assign the QES roles to the intended users and verify the workspace is visible.

Runtime behavior still requires the user-requested functional verification after synchronization. Only non-runtime syntax, import, JSON parsing, JavaScript parsing, and changed-file consistency checks were performed during development.
