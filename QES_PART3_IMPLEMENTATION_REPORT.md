# QES Part 3 Implementation Report

## Delivered workflow

Costed Estimate → Commercial Cost Heads → Pricing Scenario → BOQ Selling Rates → Internal Review → Senior Approval → Issued Tender → Frozen Revision → Client XLSX/PDF.

## New DocTypes

- `QES Pricing Scenario`
- `QES Pricing Cost Head` (child)
- `QES Scenario BOQ Pricing` (child)
- `QES Pricing Finding` (child)
- `QES Tender Approval`
- `QES Estimate Revision`
- `QES Tender BOQ Snapshot` (child)

## Existing records extended

- `QES Estimate` now links to scenarios/revisions and provides commercial-pricing form actions.
- `QES Senior Management` is ensured during install/migrate.
- The existing Estimation sidebar and Qatra Estimation Studio workspace expose implemented Part 3 records and reports.

## Changed file groups

- Commercial engine: `construction_management/construction_management/qes_commercial.py`
- New DocTypes: `doctype/qes_pricing_scenario`, `qes_pricing_cost_head`, `qes_scenario_boq_pricing`, `qes_pricing_finding`, `qes_tender_approval`, `qes_estimate_revision`, and `qes_tender_boq_snapshot`
- Estimate integration: `doctype/qes_estimate/qes_estimate.json` and `qes_estimate.js`
- Client output: `print_format/qes_tender_boq`
- Reports: `report/qes_tender_pricing_summary`, `qes_scenario_comparison`, `qes_tender_boq_pricing`, `qes_commercial_cost_allocation`, `qes_pricing_exception`, and `qes_tender_revision_comparison`
- Navigation: `workspace_sidebar/construction_management.json`, `fixtures/workspace_sidebar.json`, and `workspace/qatra_estimation_studio/qatra_estimation_studio.json`
- Role setup: `construction_management/setup.py`

## Pricing methodology

The backend service `qes_commercial.py` calculates configurable fixed, manual, percentage-base, monthly-duration, and quantity-unit cost heads. It keeps direct cost, tender cost, profit, selling value excluding VAT, VAT, and total including VAT distinct.

Markup uses `cost × (1 + markup/100)`. Target margin uses `cost ÷ (1 - margin/100)`. Invalid/negative inputs and target margins of 100% or more are rejected.

BOQ recovery supports proportional, uniform-percentage, section-weighted, and item-weighted allocation. Manual rates require reasons and either redistribute to preserve the tender target or explicitly adjust the tender total. Residuals reconcile deterministically.

## Approval and integrity

- Backend role checks enforce manager review and senior approval.
- Estimators cannot self-approve through UI or API workflow methods.
- Blocking findings stop review/approval/issue; warnings require explicit senior acknowledgement.
- Approval audit records store the scenario fingerprint and cannot be edited directly.
- Approved/issued scenarios and issued revisions are immutable.
- Source Estimate changes mark scenarios stale and invalidate approval/issue.
- Revision numbering uses per-estimate database locks and ordered ORM lookups, not SQL function strings.

## Issued snapshots

Issued revisions store approval details, totals, a client BOQ child snapshot, commercial assumptions, and complete activity/resource cost snapshots. A SHA-256 hash records snapshot integrity. New client changes start a new Draft scenario linked to the previous revision.

## Outputs

- Client XLSX download from an issued revision.
- Standard Jinja Print Format: `QES Tender BOQ`.
- Internal reports:
  - QES Tender Pricing Summary
  - QES Scenario Comparison
  - QES Tender BOQ Pricing
  - QES Commercial Cost Allocation
  - QES Pricing Exception
  - QES Tender Revision Comparison

## Security

Permissions reuse QES Estimator and QES Estimation Manager, add QES Senior Management, and retain System Manager administration. Approval and issue authorization is rechecked server-side. Client exports are sourced only from issued snapshots and omit internal costs and profitability.

## Known limitations

- Section allocation weights are entered on BOQ pricing rows; there is no separate section-weight master.
- VAT is an explicit scenario assumption (5% is displayed as the initial rate but is applied only when `Apply VAT` is selected); no Sales Taxes template is posted or modified.
- The PDF uses the site's selected/default letterhead at print time; no signature or registration details are fabricated.
- Browser behavior and production readiness require the user's functional verification after migration.

## Migration

No migration or deployment was run during implementation. Apply with:

```bash
bench --site qatra migrate
bench --site qatra clear-cache
```

Then restart the relevant Frappe processes if they do not auto-reload and hard-refresh/log back into Desk.

## Part 4 dependencies

Part 4 may consume only approved `QES Estimate Revision` snapshots to generate an awarded execution budget. It should not recalculate issued tender history or use mutable draft scenarios as an award baseline.
