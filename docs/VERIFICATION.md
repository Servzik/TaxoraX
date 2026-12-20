# What has been independently checked

"Independent" means a result this app did not produce: the Income Tax Department's own processing or calculator. Each item below is also an automated test, so a later change that breaks it fails the test suite.

## AY 2026-27 (FY 2025-26, Income-tax Act 1961)

| Evidence | What it confirms | Test |
|---|---|---|
| **CPC intimation u/s 143(1)** for one real ITR-3, the department's "As computed" column. The amounts are private, so the case is kept out of this repository | 44ADA income; intraday (speculative) income; interest and dividends; current-year capital loss set-off and the short- and long-term losses carried forward; crypto (VDA) at 30%; 87A rebate limited to slab tax; cess; total income and tax, to the rupee; ITR-3 due date 31 Aug 2026 | A made-up case with the same mix of income: `tests/golden/ay2026-27/cases.json` → `itr3_profession_losses_crypto`. Put your own intimation in `tests/private/` to run it locally |
| **Official Income & Tax Calculator** (Advance), ₹12.1 lakh filed 6 Dec 2026 | Slab tax; rebate marginal relief; cess; 234A ₹520, 234B ₹936, 234C ₹521, 234F ₹5,000; total ₹17,380; non-business due date 31 Jul 2026 | `tests/golden/ay2026-27/official_calculator.json` |
| **Filed ITR-3**, Schedule FA heading | Schedule FA covers the calendar year ending 31 Dec 2025 | (`fa_calendar_year` rule) |

## Tax Year 2026-27 (Income-tax Act 2025)

| Evidence | What it confirms | Test |
|---|---|---|
| **Official calculator** (Basic), 8 cases | Both regimes' slabs at ₹7L, ₹12L, ₹13L, ₹17.25L, ₹25L and ₹50.1L; old-regime senior and super-senior exemptions | `tests/golden/ty2026-27/official_calculator.json` |
| **Official calculator** (Advance), 3 cases | Section 156 rebate with marginal relief at ₹12.1L; surcharge with marginal relief at ₹50.1L and ₹1.001 crore | same file |
| Calculator form | Due date 31 Jul 2027 under section 263(1) | — |

The Basic calculator skips surcharge marginal relief at ₹1 crore, as its own note says: it shows ₹30,89,268. The Advance calculator applies it and gives ₹29,61,920, the same as this app.

## Not yet independently checked

- 111A / 112 / 112A positive gains, including the ₹1.25 lakh exemption and use of the basic exemption against gains.
- 44ADA limits and the cash-receipts test.
- Old-regime deductions (80C, 80D, NPS), HRA and house property.
- The foreign-tax credit cap. The app follows Rule 128's average-rate method, but no department-processed example exists yet.
- Updated-return (ITR-U) additional-tax tiers.
- Brought-forward loss set-off (Schedule BFLA). Next year's 143(1) will be the check.

## Approval record

- **AY 2026-27:** approved by the developer between 6 and 7 December 2026. All 102 rules are marked verified, and the approval is tied to the exact content of the rule files. An AI assistant (Claude) prepared the source checks, and approved some later rules on the developer's instruction. **No tax professional has reviewed the pack.**
- **Tax Year 2026-27:** not approved. Rates are copied from AY 2026-27 and need checking against the enacted law and the final forms.

## Approving a pack

When you are satisfied, record the review:

```powershell
.venv\Scripts\python cli.py rules-approve ay2026-27 --reviewer "Your name" --evidence "143(1) intimation + official calculator, see docs/VERIFICATION.md"
```

This marks the remaining rules verified and stores the exact content hash. The app then stops calling results a draft for that year. Any later rules update automatically returns the pack to unverified until it is reviewed again.
