# Example imports

All figures are synthetic. Do not mix these examples into your real return.

| File | Purpose | Handling |
|---|---|---|
| freelance-14-lakh.csv | One annual gross receipts amount | In Profile choose 44ADA only after reviewing eligibility. The engine calculates presumptive profit. |
| broker-gains.csv | Indian STCG/LTCG and US STCG/LTCG | Four independent INR gain totals, not sale proceeds. Review STT, holding periods, costs and corporate actions. |
| dividends.csv | Gross Indian and US dividends | Foreign row includes an explicitly fictitious FX rate. Replace it with supported, reviewed conversion evidence. |
| salary-and-interest.txt | Exact labelled-text example | Salary and interest are proposed inputs. TDS is a reconciliation observation, not automatically claimed credit. |
| portal-comparison-sample.json | Test the portal comparison | Synthetic partial ITR-3 shape, NOT a complete valid ITR. Use Computation > Compare with portal. It has no identity data. |

For the CSV files use Documents > Amounts / document totals. Every row is staged, excluded until confirmed. The same columns work in the active sheet of a values-only XLSX workbook. Formula cells are rejected.

Required columns: `category,amount`. Optional: `label,date,role,country,currency,foreign_amount,fx_rate,fx_date,fx_source`. Dates use YYYY-MM-DD; amounts have at most two decimal places. Comma-formatted amounts must be quoted in CSV. `role=observation` compares with inputs without adding taxable income.

The broker CSV is a normalized template, not a parser for Zerodha, Groww, INDmoney, Vested or another broker's original export. Start by copying reviewed tax P&L summary figures. When adding a broker-specific adapter, retain anonymized fixtures and check its output against the original report.

Do not count both lot-level trades and their gain summaries. Do not subtract the section 112A annual exemption from the imported LTCG total. Dividends need a separate total even when a broker's P&L omits them. Foreign shares require separate asset disclosures and foreign-tax review; a gains CSV does not complete Schedule FA.

Bank credits alone do not establish taxable receipts: transfers, fees, withholding and currency conversions can distort the total. Keep a receipts reconciliation.
