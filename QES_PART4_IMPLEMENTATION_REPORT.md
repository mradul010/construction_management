# QES Part 4 Implementation Report

## Outcome

Part 4 adds the post-award cost-control layer to the existing `construction_management` application. It preserves separate identities for the issued tender, awarded contract, operational BOQ, execution budget, ERPNext procurement and actual costs, original RA Bills, and Variation RA Bills.

No existing record is backfilled or changed by installation. Procurement enforcement applies only when an approved `QES Awarded Baseline` has **Enable QES Procurement Budget Control** selected.

## New DocTypes

- `QES Awarded Baseline`: issued tender reference, negotiated award, Project, contract BOQ, frozen scope/cost payloads and hash. Immutable after approval.
- `QES Contract BOQ Mapping`: child mapping from payable tender rows to ERPNext Items and existing BOQ Categories.
- `QES Execution Budget`: versioned execution budget; an approved revision is immutable and only one is current.
- `QES Execution Budget Item`: resource/category/work-package budget line.
- `QES PO Budget Exception`: PO-specific exception bound to a PO fingerprint.

Budget revisions are separate `QES Execution Budget` documents linked through `previous_budget`; no approved budget is overwritten.

## Existing components extended

- `QES Estimate Revision`: **Mark as Awarded** action for current issued revisions.
- Purchase Order: narrow budget validation hook and exception-request action.
- Project dashboard: awarded baseline, budget and exception links; RA Bill and Variation RA Bill remain separate.
- Role setup: QES Project Manager, QES Purchasing and QES Finance.
- Existing Construction Management sidebar: Part 4 navigation under Estimation.

## Award workflow and baseline

Only `issue_status = Issued` revisions enter the normal award workflow. A revision can have one award record. The workflow requires an award reference/date, ERPNext Project and awarded value; a changed value requires an adjustment reason. Backend support can explicitly create a standard Project using its native naming rules. Customers and Cost Centers are not created automatically.

Project Company and Customer must match. Senior Management approval prevents self-approval, freezes the baseline and creates the initial Draft budget from the issued cost snapshot. The issued tender is never edited.

## Contract BOQ mapping

Only payable issued-tender BOQ snapshot rows are mapped. Each requires an ERPNext Item, an existing BOQ Category, target quantity/UOM and Ready status. Cross-UOM mappings need a positive conversion and evidence when the factor is 1.

Explicit confirmation creates one Draft existing `BOQ`; it never changes submitted/active BOQs. Client references remain in BOQ notes. RA Bill calculation code is untouched.

## Execution budget methodology

Resource lines aggregate the immutable issued `activity_resource_cost_snapshot`, using estimated resource quantity and calculated cost—not tender selling rates. Categories are Material, Labour, Equipment, Subcontract, Consumables and Other Site Costs. Included Site Preliminaries and Site Indirect costs come from issued pricing assumptions. Corporate overhead and profit are not converted into procurement budgets.

The current approved budget can be copied to a Draft revision. A reason is mandatory. Senior approval prevents self-approval, supersedes the prior current revision and preserves history. Draft revisions never affect controls.

## Procurement controls

The PO hook resolves line/header Project and does nothing for unrelated projects. A controlled project requires a current approved budget. Items resolve through `QES Resource Item Mapping`; unsafe or ambiguous mappings are reported rather than guessed. Draft POs warn. Submission of an over-budget PO requires an approved exception for the same Project, PO and current PO fingerprint.

The recognition basis is:

`Exposure = submitted Purchase Invoice actual + remaining submitted PO commitment`

For each PO item, linked submitted Purchase Invoice Item `base_net_amount` is subtracted from PO Item `base_net_amount`, floored at zero. The invoice is recognized as actual, preventing double counting. Draft/cancelled documents are excluded; ERPNext signed return/credit values are respected.

Purchase Receipts are not treated as financial actuals. Stock Ledger and GL allocation is not inferred without reliable resource attribution. Unmapped transactions are reported for review. No ERPNext ledger or submitted transaction is modified.

## Exception workflow

Purchasing/Project users create an exception from a saved Draft PO with justification. Live metrics are captured. Senior Management approves or rejects; the requester cannot approve. A material PO change invalidates the fingerprint. Approval authorizes that PO only and does not increase budget.

## Reports and dashboard

1. QES Awarded Tender vs Execution Budget
2. QES Resource Budget vs Actual
3. QES Procurement Commitment
4. QES Budget Exception
5. QES Budget Revision History
6. QES Project Cost Variance
7. QES Unallocated Cost Missing Mapping
8. QES Project Commercial Overview

The Project Commercial Overview is the cost-control dashboard entry. It separates contract, budget, commitment and actual cost, and shows original/variation bill counts independently. It does not present current spend subtracted from full contract value as realized profit.

## Permissions

- QES Project Manager: prepare awards/budgets and request revisions.
- QES Purchasing: view budgets and request PO exceptions.
- QES Finance: read reconciliation and reports.
- QES Senior Management: approve awards, budgets/revisions and exceptions.

Backend role checks, self-approval prevention, timestamps, mandatory reasons, immutable approvals and fingerprint-bound exceptions are enforced server-side.

## Changed file groups

- `construction_management/qes_project_control.py`
- `construction_management/qes_project_reports.py`
- new Part 4 directories under `construction_management/doctype/`
- eight new directories under `construction_management/report/`
- `hooks.py`, `setup.py`, `public/js/purchase_order.js`
- `qes_estimate_revision.js`, `integrations/project_dashboard.py`
- source and fixture Workspace Sidebar JSON
- this report and `QES_FINAL_ARCHITECTURE.md`

## Known limitations and verification status

- Functional browser/database testing was not performed, as instructed.
- Actual cost uses submitted Purchase Invoice item base-net amounts. Purchase Receipt, Stock Ledger and GL allocation is deliberately not inferred.
- Transactions without reliable Project/resource mapping remain unallocated.
- Landed costs, taxes and header-only charges are not resource-allocated.
- Forecast final cost is not invented; budget/exposure/variance are reported.
- Site-specific mandatory Project fields may require user input/configuration when creating a Project.
- The existing BOQ requires Item and BOQ Category; incompatible tender-only detail remains in QES.
- No historical project or transaction is activated/backfilled automatically.

## Required manual commands

```bash
bench --site qatra migrate
bench --site qatra clear-cache
bench restart
```

Then hard-refresh Desk and assign the new QES roles. No migration or deployment was run during implementation.
