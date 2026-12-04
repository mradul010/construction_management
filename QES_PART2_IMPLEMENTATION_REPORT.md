# Qatra Estimation Studio — Part 2 Implementation Report

## Delivered workflow

Part 2 implements the isolated estimating flow:

`Create Estimate → manually enter or import client BOQ → allocate released activities → snapshot activity resources → apply authorized estimate overrides → recalculate saved costs → review reports`

No operational BOQ, RA Bill, Variation RA Bill, purchasing, stock, accounting, Project, or Item transaction is created or changed by this flow.

## New DocTypes

- `QES Estimate`: estimate header, internal statuses, BOQ/costing grids, category totals, UOM-grouped quantity summary, section summary, source estimate, and calculated attention counts.
- `QES Estimate BOQ Item` (child): headings and cost-bearing client rows with original references, section/subsection/floor/zone, optional ERPNext Item reference, costing method, primary activity, source row, and calculated costs.
- `QES Estimate Activity Allocation` (child): multiple internal activities per client line. Allocations never create extra payable BOQ lines.
- `QES Estimate Resource Cost` (child): estimate-owned activity component snapshots and applied quantity/rate/wastage/productivity/percentage assumptions with override audit fields.
- `QES BOQ Import Batch`: File/worksheet/checksum/mapping/preview/validation/import traceability and controlled replacement.
- `QES Import Column Mapping` (child): uploaded-column to QES-field mapping.

## Existing DocTypes and services reused

- Part 1 `QES Activity`, submitted `QES Activity Version`, `QES Activity Component`, `QES Estimating Resource`, `QES Resource Rate`, and Decimal helpers in `qes_calculation.py`.
- Shared `BOQ Category` hierarchy with active category/direct-child validation.
- ERPNext `Company`, `Customer`, `Project`, `Item`, `UOM`, `Currency`, `User`, and Frappe `File` records as read-only masters/references.
- Project `customer` and `company` are fetched from the actual ERPNext Project fields and conflicting Estimate values are rejected.

## Estimate BOQ and activity integration

- BOQ headings preserve section order without quantity or independent cost.
- Measurable rows support Activity Based, Manual Direct Cost, Allowance / Lump Sum, Included, and Unpriced methods.
- A primary activity can be selected directly in the BOQ grid. The form also provides an Add Activity Allocation dialog for multiple internal activities.
- Direct primary allocation requires the BOQ UOM to equal the released activity output UOM. Different internal activities can use their own explicit quantities/UOMs.
- The selected released Activity Version is retained. Saving or recalculating does not resolve a newer master version.
- Nested activity resources are recursively snapshotted through the Part 1 maximum depth. A unique component path preserves percentage-calculation scope for repeated/nested child activities.

## Cost calculations

- Activity component cost uses the saved applied quantity/rate/wastage/productivity values and the released activity output quantity.
- Material and consumable requirement: `quantity × (1 + wastage / 100) × allocation multiplier`.
- Direct component cost: `adjusted quantity × rate × allocation multiplier`.
- Productivity cost: `quantity × rate ÷ productivity × allocation multiplier`.
- Fixed saved allowance: `saved fixed cost × allocation multiplier`.
- Percentage allowance: `selected category base within the same activity component path × applied percentage ÷ 100 × allocation multiplier`.
- Allocation additional location/handling cost: `additional unit cost × activity quantity`.
- BOQ activity cost: sum of included activity allocations plus direct item allowance.
- BOQ unit direct cost: `BOQ direct cost ÷ BOQ quantity`.
- Manual direct/lump-sum cost: `quantity × manual unit cost`, with mandatory reason.
- Estimate direct cost: sum of unique included/cost-bearing BOQ rows only. Heading, Included, allocation, and resource breakdown rows are not counted again.

All authoritative aggregation uses server-side `Decimal` helpers before values are written to Currency fields.

## Override behavior

- Estimation Manager/System Manager can change estimate snapshot quantity, rate, wastage, productivity, or allowance percentage; an override reason is mandatory.
- The system records override user/time and Frappe change tracking retains later edits.
- Allocation-level floor/zone/work-method and additional unit cost support lifting, handling, equipment, and location adjustments without editing the Activity Master.
- A final BOQ unit-cost override is also manager-controlled and reasoned; the adjustment is represented in the allowance category so the final total remains explainable.
- Ordinary **Recalculate Using Saved Rates** uses only estimate-owned snapshots.
- **Refresh Rates From Library** previews old/new Activity Versions, requires confirmation, and skips any allocation protected by resource, allocation, or BOQ-level overrides.

## BOQ import functionality

- Supports `.csv` and `.xlsx` through Frappe File permissions; the original file is never modified.
- Multi-sheet workbooks expose worksheet selection.
- Header row is configurable and the first ten data rows are displayed before import.
- Arbitrary columns can map to Item Code, Description, UOM, Quantity, reference rate/amount, section/subsection, floor/zone, category/subcategory, and row type.
- Common PlanSwift/client header names are suggested but remain editable.
- Validation detects missing descriptions, invalid/negative quantities, unsupported UOMs, duplicate codes, headings, empty rows, invalid reference numbers, inconsistent `quantity × rate` amounts, duplicate target mappings, and category hierarchy errors.
- Source item code, description, quantities, reference values, file row, file URL, section hierarchy, import order, mapping JSON, user/date, and SHA-256 checksum are retained.
- Import requires a currently validated mapping and unchanged source checksum.
- The Estimate is saved once inside a database savepoint. Errors roll back the whole import.
- The same checksum cannot be imported again into the same Estimate unless controlled replacement is explicitly enabled. Replacement removes only rows and internal breakdowns created by prior completed matching batches and marks their history `Replaced`.
- A 50,000-data-row Part 2 limit prevents unreasonable synchronous imports.

## Reports

- `QES Detailed Estimate BOQ`
- `QES BOQ Item Cost Breakdown`
- `QES Resource Requirement Summary` — grouped by resource, UOM, and applied-rate bucket so unlike quantities/rates are not blended.
- `QES Section-wise Cost Summary`
- `QES Incomplete Items`

Reports require QES Estimate report permission and the configured confidential-cost roles. Physical-quantity reports deliberately omit a generic total row that would sum unlike UOMs.

## Workspace and user interface

The existing Qatra Estimation Studio workspace now includes Estimates, New Estimate, BOQ Import, Estimate Cost Breakdown, Resource Requirement Summary, and Incomplete Estimates alongside Part 1 links.

The Estimate form uses native Frappe tabs for General Information, BOQ, Costing, Cost Summary, and Source & History. It provides actions for recalculation, explicit library refresh, adding allocations, creating an import batch, and duplicating a non-completed estimate. Section and UOM summaries render from server-calculated JSON.

## Files added

Documentation and calculation service:

- `QES_PART2_ARCHITECTURE.md`
- `QES_PART2_IMPLEMENTATION_REPORT.md`
- `construction_management/construction_management/qes_estimate_calculation.py`

DocType directories:

- `construction_management/construction_management/doctype/qes_estimate/`
- `construction_management/construction_management/doctype/qes_estimate_boq_item/`
- `construction_management/construction_management/doctype/qes_estimate_activity_allocation/`
- `construction_management/construction_management/doctype/qes_estimate_resource_cost/`
- `construction_management/construction_management/doctype/qes_boq_import_batch/`
- `construction_management/construction_management/doctype/qes_import_column_mapping/`

Report directories:

- `construction_management/construction_management/report/qes_detailed_estimate_boq/`
- `construction_management/construction_management/report/qes_boq_item_cost_breakdown/`
- `construction_management/construction_management/report/qes_resource_requirement_summary/`
- `construction_management/construction_management/report/qes_section_wise_cost_summary/`
- `construction_management/construction_management/report/qes_incomplete_items/`

## Files modified

- `construction_management/construction_management/workspace/qatra_estimation_studio/qatra_estimation_studio.json`

Part 1 files and the pre-existing unrelated RA Bill, Variation RA Bill, hook, fixture, and Construction Management workspace changes were preserved.

## Known limitations

- Import supports `.xlsx` and `.csv`, not legacy `.xls`, drawings, CAD, or takeoff generation.
- UOM compatibility is exact for direct activity assignment. Geometric/density conversions are never inferred.
- Activity Version currency must match Estimate currency. `conversion_rate` is stored for later commercial/base-currency use, but Part 2 does not guess or fetch foreign exchange rates.
- Percentage allowances recalculate within their saved activity scope; fixed allowances remain saved fixed snapshots.
- Synchronous import is limited to 50,000 data rows.
- Part 2 statuses are internal preparation states and are not tender approvals, issued snapshots, or formal revisions.
- No profit, margin, selling rate, corporate overhead, tender issuance, execution/procurement budget, actual cost, or RA integration is included.

## Part 3 dependencies

Part 3 should treat a Costing Completed Estimate as the source for explicit commercial pricing scenarios. It should snapshot the direct-cost BOQ and estimate-owned resource assumptions before applying overhead/profit/tender pricing. Issuance and formal revision controls must not mutate this Part 2 draft costing history silently.

## Required site synchronization

No migration, asset build, restart, test suite, or deployment was run. During the approved deployment window:

1. Back up `qatra` and review the dirty worktree so unrelated pending changes are handled separately.
2. Run `bench --site qatra migrate`.
3. Run `bench build --app construction_management` if the deployment process does not build assets automatically.
4. Clear cache/restart Frappe processes according to the normal deployment procedure.
5. Assign QES roles and perform the requested functional verification of forms, imports, calculations, permissions, and reports.

Only syntax/import, JSON metadata, JavaScript parsing, field-order, and changed-file consistency checks were performed during development.
