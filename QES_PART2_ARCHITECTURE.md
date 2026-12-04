# Qatra Estimation Studio — Part 2 Architecture

## Isolation model

`QES Estimate` is an independent planning document. It does not reuse or write to the operational `BOQ`, `BOQ Item`, purchasing, stock, accounting, RA Bill, or Variation RA Bill tables. ERPNext Company, Customer, Project, Item, UOM, Currency, User, and File records are referenced read-only.

## Estimate-owned costing structure

- `QES Estimate BOQ Item` stores client-facing headings and measurable/payable lines, original references, grouping, quantities, and calculated direct costs.
- `QES Estimate Activity Allocation` stores one or more internal Part 1 activity/version allocations against a BOQ row key. Allocations are cost components, not additional payable lines.
- `QES Estimate Resource Cost` stores estimate-owned snapshots of activity components. Applied quantities/rates/productivity/wastage can be overridden with authorization and audit fields without changing Part 1 masters.
- `QES BOQ Import Batch` and `QES Import Column Mapping` implement traceable, repeat-safe CSV/XLSX import through Frappe File records.

All three estimate grids live on the Estimate parent because Frappe does not support nested editable child tables. Stable row/allocation keys connect the grids. The Estimate form supplies focused actions for adding activity allocations to a selected BOQ row.

## Calculation ownership

Part 1 released activity versions are the immutable source. The first allocation snapshots their saved components into the estimate. Ordinary recalculation uses only those saved snapshots. A separate explicit refresh action previews newer released versions and skips manually overridden allocations/components unless the user resolves them.

Estimate totals count only unique cost-bearing BOQ lines. Heading and Included lines never add cost independently. Resource and allocation rows are breakdowns and are not summed again into the estimate total.

## Import transaction

The import batch reads an attached private/public Frappe File without changing it, exposes worksheets and preview data, stores column mapping JSON/rows and a SHA-256 checksum, validates all rows before mutation, then appends rows and saves the Estimate once inside a database savepoint. Duplicate completed checksums are rejected unless controlled replacement is explicitly selected.
