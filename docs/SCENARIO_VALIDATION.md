# Convenience and computation checks — 28 September 2026

These are synthetic, hand-worked examples. Expected amounts are constants in
`tests/test_life_scenarios.py`, independently written from the tax engine.
Every row is checked both by the engine and through the HTTP preview endpoint.
They are **not live runs of the Income Tax portal utility** and do not establish
filing readiness. No private return figures or documents are in these fixtures.

Assumptions: FY 2025–26 / AY 2026–27, resident individual under 60, new regime,
only the listed income, eligible 44ADA work where stated. Annual tax below
includes cess but precedes credit, interest and fees. Foreign gains are already
computed under Indian rules in INR. No foreign-tax credit is assumed here.

| Example | Taxable income | Hand-worked annual tax | App |
|---|---:|---:|---:|
| Freelance receipts ₹14 lakh; 44ADA | ₹7,00,000 | ₹0 | ₹0 |
| Salary ₹12.75 lakh | ₹12,00,000 | ₹0 | ₹0 |
| Salary ₹8 lakh; savings ₹10,000; deposit interest ₹20,000 | ₹7,55,000 | ₹0 | ₹0 |
| Salary ₹18 lakh | ₹17,25,000 | ₹1,50,800 | ₹1,50,800 |
| Freelance receipts ₹26 lakh; 44ADA | ₹13,00,000 | ₹78,000 | ₹78,000 |
| Freelance receipts ₹24.2 lakh; rebate marginal relief | ₹12,10,000 | ₹10,400 | ₹10,400 |
| Freelance receipts ₹14 lakh; eligible short-term equity gain ₹50,000 | ₹7,50,000 | ₹10,400 | ₹10,400 |
| Salary ₹9.75 lakh; short-term equity gain ₹1 lakh; long-term ₹2 lakh | ₹12,00,000 | ₹30,550 | ₹30,550 |
| Salary ₹10 lakh; eligible long-term equity gain ₹1 lakh | ₹10,25,000 | ₹0 | ₹0 |
| Ordinary income ₹7 lakh; foreign long-term gain ₹1 lakh | ₹8,00,000 | ₹13,000 | ₹13,000 |
| Ordinary ₹7 lakh; short-term loss ₹60,000/gain ₹20,000; long-term gain ₹1 lakh/loss ₹30,000 | ₹7,30,000 | ₹3,900 | ₹3,900 |
| Salary ₹15 lakh; foreign dividends ₹20,000 | ₹14,45,000 | ₹1,00,620 | ₹1,00,620 |
| Ordinary ₹7 lakh; taxable crypto gains ₹50,000 | ₹7,50,000 | ₹15,600 | ₹15,600 |
| Ordinary ₹7 lakh; taxable crypto gains ₹1,232 | ₹7,01,230 | ₹385 | ₹385 |
| Salary ₹15 lakh; TDS ₹1 lakh | ₹14,25,000 | ₹97,500 | ₹97,500 |
| Freelance ₹14 lakh; TCS ₹20,000 | ₹7,00,000 | ₹0 | ₹0 |

Selected working:

- Salary ₹18 lakh: ₹75,000 standard deduction leaves ₹17.25 lakh;
  slab tax ₹1,45,000 plus ₹5,800 cess.
- At ₹12.10 lakh ordinary taxable income, marginal relief leaves ₹10,000
  tax before ₹400 cess.
- The two-equity-rate case retains ₹20,000 short-term tax and ₹9,375
  long-term tax after the annual exemption. Ordinary tax is rebated;
  cess is ₹1,175.
- In the loss example, the long-term loss absorbs ₹30,000 of long-term
  gains. The short-term loss absorbs ₹20,000 short-term and ₹40,000
  long-term gains. Remaining long-term gain ₹30,000 produces ₹3,900 tax.
- Salary ₹15 lakh with TDS ₹1 lakh gives an estimated ₹2,500 refund.
  Zero-tax freelance income with TCS ₹20,000 gives an estimated ₹20,000 refund.

## Rounding regression

For the synthetic crypto gain of ₹1,232, 30% is ₹369.60. The Schedule SI
tax field is ₹370; cess is ₹15; annual tax is ₹385. With TDS ₹240,
₹145 rounds to a ₹150 balance. After a dated ₹150 self-assessment payment,
the ₹5 excess rounds to a ₹10 refund. Paise must not silently carry through
whole-rupee ITR tax fields and move a final ₹10 rounding boundary.

Normal-rate tax, each supported special-rate category, surcharge and cess
now use nearest-rupee half-up rounding. The bundled official AY 2026–27
ITR-3 schema defines the relevant tax fields as integers. This is a portal
compatibility convention tested here; exhaustive portal rounding behavior
has not been independently certified.

## Workflow and privacy checks

- Switching the freelance example to salary works; excluded income is visibly
  set aside and can be restored. Amounts, detailed evidence and foreign records
  survive encrypted saving; restored rows are not counted twice.
- No-tax-payment answers create explicit zeros. Unknown remains unfinished;
  selecting No cannot erase an existing positive TDS or TCS amount.
- Overseas withholding is stored as a separate fact. It does not become TDS or
  an automatic foreign-tax credit. A zero Indian liability cannot generate a
  refund of overseas tax. Reviewed source/country allocations remain optional.
- Yes/unknown foreign-holdings answers without supporting records keep a
  disclosure reminder. No 2025 holdings does not erase January–March 2026 income.
- Browser checks: salary switch, salary rebate ceiling, TDS Help, salary refund,
  freelance with Indian/foreign investments, overseas withholding, conditional
  holdings guidance, incomplete-disclosure reminder and automatic tax breakdown.
- API scenarios run with socket connection creation disabled. This does not
  establish offline installation on a fresh computer. No user vault is used.

These scenarios were written for an early version. Newer cases live in
`tests/`, and [VERIFICATION.md](VERIFICATION.md) lists the independent checks.

## Public references

- [Income Tax Department: AY 2026–27 rates and business returns](https://www.incometax.gov.in/iec/foportal/help/individual-business-profession?mobile-app=1)
- [Income Tax Department: AY 2026–27 ITR-3 schema](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-07/ITR-3_2026_Main_V1.1.json)
- [Income Tax Department: foreign-assets filing guide](https://www.incometax.gov.in/iec/foportal/nudge/nudge-schedule-fa)

