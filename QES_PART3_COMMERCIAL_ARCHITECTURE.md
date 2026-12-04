# QES Part 3 Commercial Architecture

## Boundary

Part 3 consumes saved `QES Estimate` direct costs. It does not change the estimate BOQ, activity/resource snapshots, Construction BOQ, RA Bills, stock, procurement, invoices, or the general ledger.

## Record graph

```text
QES Estimate (mutable direct-cost source)
  └─ QES Pricing Scenario (mutable only in Draft/Rejected)
       ├─ QES Pricing Cost Head (commercial assumptions)
       ├─ QES Scenario BOQ Pricing (selling-price distribution)
       ├─ QES Pricing Finding (server validation)
       └─ QES Tender Approval (immutable audit decisions)
            └─ QES Estimate Revision (immutable issued tender)
                 └─ QES Tender BOQ Snapshot (client BOQ snapshot)
```

## Mutability and authority

- `QES Estimate` remains authoritative for BOQ quantities and direct costs.
- Draft/Rejected scenarios are editable and refresh only through an explicit action. A source-cost fingerprint identifies stale scenarios.
- Internal Review and Senior Approval Pending scenarios can change only through workflow actions.
- Approved and Issued scenarios are immutable. Approval records bind the decision to the exact scenario fingerprint.
- `QES Estimate Revision` can only be created by the controlled issue service. It stores BOQ selling prices, commercial assumptions, approval identity, and activity/resource snapshots plus a SHA-256 snapshot hash.
- Later supplier prices or activity releases never recalculate an issued revision.

## Calculation flow

1. Read the estimate's saved direct-cost basis and stable BOQ row keys.
2. Calculate included cost heads by method: fixed/manual, explicit percentage base, monthly rate × duration, or quantity × unit cost.
3. Calculate tender cost: direct + preliminaries + site indirect + overhead + contingency + risk.
4. Calculate selling value using either markup or target gross margin.
5. Allocate commercial recovery and profit across eligible payable BOQ rows.
6. Apply explained manual rates using either target-preserving redistribution or tender-total adjustment.
7. Reconcile BOQ selling amounts to selling value and calculate VAT separately.
8. Generate blocking errors and warnings on the backend.

Money uses the existing QES Decimal/`ROUND_HALF_UP` six-decimal quantum. Rounding residuals are placed deterministically on the final eligible allocation row.

## Approval flow

```text
Draft/Rejected → Internal Review → Senior Approval Pending → Approved → Issued
                       └──────── request changes/reject ───────→ Rejected
```

- Estimators prepare and submit.
- QES Estimation Managers recommend or request changes.
- QES Senior Management approves/rejects and authorizes issue.
- A preparer cannot approve their own pricing unless acting as System Manager.
- Any source-cost or commercial fingerprint change invalidates the approval path.

## Revision flow

An issued revision cannot be edited. “Start New Tender Revision” creates a new Draft pricing scenario based on the prior assumptions, records the previous revision and reason, and requires a complete new approval/issue cycle. Previous revisions remain available for comparison.

## Exports and confidentiality

- Official XLSX and `QES Tender BOQ` PDF output are generated only from issued revisions.
- Client output contains quantities, selling rates, selling totals, VAT, and tender identity.
- Direct costs, margins, overhead detail, resource prices, and calculation formulas are excluded from client output.
- Internal reports remain permission-restricted to QES roles.

## Part 4 boundary

No execution budget, award baseline, procurement limit, commitment, actual-cost, stock, billing, or accounting integration is created by Part 3.
