# Qatra Estimation Studio — Part 1 Architecture

## Existing records reused

- `BOQ Category` supplies the construction classification tree. A QES category is a group node; a QES subcategory is a direct child of the selected category. QES validates this relationship server-side and does not change BOQ behavior.
- ERPNext `Item`, `Item Group`, `UOM`, `Currency`, `Supplier`, `Supplier Quotation`, `Purchase Order`, `Purchase Invoice`, and `Project` remain authoritative.
- Existing `BOQ`, `BOQ Item`, and `BOQ Cost Component` are inspected but deliberately not connected in Part 1.

## New QES records

- `QES Estimating Resource`: stable resource master and embedded item mappings.
- `QES Resource Item Mapping`: child rows mapping one resource to several ERPNext Items.
- `QES Resource Price Evidence`: manual or imported purchasing evidence with comparable-rate normalization.
- `QES Resource Rate`: immutable submitted approvals with effective dates.
- `QES Activity`: reusable operation header.
- `QES Activity Version`: editable draft/released snapshot and calculated cost totals.
- `QES Activity Component`: version-owned calculation inputs and results.
- Script reports: `QES Resource Price History` and `QES Activity Cost Breakdown`.

## Relationships and ownership

An estimating resource owns its technical definition and Item equivalence mappings; ERPNext continues to own inventory and purchasing. Evidence points to, but never updates, purchasing documents. Approved resource-rate submissions retain history. Activity versions own copied component quantities, selected rates, override reasons, child-version references, and calculated totals. A released version is a submitted document and therefore frozen.

For a mapping, `conversion_factor` means the number of resource-base-UOM units represented by one mapped Item stock-UOM unit. A source rate is normalized as `source rate / conversion factor`. Missing UOM conversions or evidence in a different currency are marked non-comparable until an explicit conversion is supplied; neither is guessed.

## Calculation structure

All authoritative calculations run through `qes_calculation.py` using `Decimal`. It supports direct quantity/rate, one-time material wastage, fixed and percentage allowances, productivity division, equipment charging modes, and released child-activity versions. Percentage bases are explicit and calculated from non-percentage category totals, preventing circular references. Child nesting is limited to three activity levels with cycle detection.

## Part 2 dependency

Part 2 may snapshot a released `QES Activity Version` into an estimate/BOQ staging model. It should reference the released version and copy its breakdown; it must not recalculate old estimate rows against current resource rates. No Estimate, tender, BOQ-import, or project-budget document is introduced here.
