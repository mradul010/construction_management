# Qatra Estimation Studio — Final Architecture

## End-to-end relationship

```text
QES Estimating Resource
  ├─ QES Resource Item Mapping ───────────────┐
  └─ QES Resource Rate                       │
          ↓                                  │
QES Activity Version                         │
          ↓                                  │
QES Estimate                                 │
          ↓                                  │
QES Pricing Scenario                         │
          ↓                                  │
QES Estimate Revision (issued tender)        │
          ↓ immutable source                 │
QES Awarded Baseline                         │
  ├─ ERPNext Project                         │
  ├─ QES Contract BOQ Mapping                │
  │      ↓                                   │
  │   Existing Construction BOQ              │
  └─ QES Execution Budget ← revisions        │
          ↓ resource/category limits         │
ERPNext Purchase Order Item ←────────────────┘
          ├─ open commitment
          ├─ Purchase Receipt (status only)
          └─ Purchase Invoice Item (recognized actual)
                    ↓
          Budget vs Actual / Variance Reports

Existing Construction BOQ → Original RA Bill → Sales Invoice
ERPNext Project → Variation RA Bill → separate variation billing
```

## Authority boundaries

| Layer | Authoritative record | QES behavior |
|---|---|---|
| Purchasing item | ERPNext Item plus QES resource mapping | Mapping and safe UOM normalization only |
| Estimating basis | QES Resource Rate and Activity Version | Versioned resource/activity cost |
| Cost estimate | QES Estimate | Planning cost, never overwritten by award/budget |
| Tender pricing | QES Pricing Scenario | Commercial recovery and profit |
| Issued tender | QES Estimate Revision | Immutable commercial, BOQ and cost snapshot |
| Awarded contract | QES Awarded Baseline | Immutable negotiated commercial/scope baseline |
| Operational scope | Existing Construction BOQ | Created only after explicit mapping/confirmation |
| Spending limit | QES Execution Budget | Immutable approved revisions |
| Procurement | ERPNext Purchase Order/Receipt/Invoice | Read/validate; never recreated |
| Accounting/inventory | ERPNext GL and Stock Ledger | Authoritative and unmodified |
| Original billing | Existing RA Bill | Linked/read only; calculations unchanged |
| Variation billing | Existing Variation RA Bill | Linked/read separately; never merged into original award |

## Financial separation

- Contract revenue: issued tender and awarded contract amounts.
- Planned cost: estimate direct cost and execution budgets.
- Commitment: unrecognized portion of submitted Purchase Orders.
- Actual: attributable submitted Purchase Invoice item base-net cost.
- Billing: original RA Bill and Variation RA Bill, shown independently.
- Profit: tender expectation is preserved; realized profit is not claimed without revenue recognition and forecast-complete cost.

## Control invariants

1. Only a current issued tender enters the normal award workflow.
2. Award adjustment never changes the issued tender.
3. Approved award and budget revisions are immutable.
4. Only one current approved budget governs an activated award.
5. PO enforcement applies only to explicitly enabled QES projects.
6. Cross-UOM quantities are not compared without evidenced conversion.
7. Actual invoices reduce originating PO commitment before exposure is totaled.
8. Exceptions are PO-specific and fingerprint-bound; they do not increase budget.
9. RA Bill and Variation RA Bill calculations remain outside QES cost control.
