"""Where each amount is found, platform by platform.

Each entry tells a first-time filer which report to download, where it is in
the app or website, and which row or column holds the number. Menu names are
as of 2026 and can move; the row names come from the reports themselves.

`{fy}` and `{range}` are filled in with the return's year.
"""

STOCKS = 'stocks'
CRYPTO = 'crypto'
FOREIGN = 'foreign'
BANK = 'bank'
TAXPAID = 'taxpaid'

_GROWW = ('groww', 'Groww', 'Groww app or website → Profile → Reports → under Tax filing, Capital gains (Stocks) → FY {fy} → download the Excel.')
_ZERODHA = ('zerodha', 'Zerodha', 'console.zerodha.com → Reports → Tax P&L → choose FY {fy} → download the Excel. On the Kite app: tap your user ID → Tax P&L.')
_INDMONEY = ('indmoney', 'INDmoney', 'INDmoney app → Tax Centre (or Profile → Tax report) → Consolidated tax report for FY {fy} → download the Excel. It has one sheet per item: LTCG, STCG, Intraday, F&O, Dividend, Schedule FA, Schedule FSI, Form 67.')
_LEMONN = ('lemonn', 'Lemonn', 'Lemonn app (CoinSwitch’s stock app) → its reports / tax section → “Tax statement for stocks” for FY {fy} → download the Excel.')
_UPSTOX = ('upstox', 'Upstox', 'Upstox app or website → Reports → Tax P&L (capital gains) → FY {fy} → download.')
_ANGEL = ('angelone', 'Angel One', 'Angel One app or website → Reports → Tax reports → Capital gains → FY {fy} → download (some reports are emailed to you).')
_OTHER = ('other', 'Other broker', 'Look for “Tax P&L”, “Capital gains statement” or “Tax report” under Reports, and pick FY {fy}.')
_AIS = ('ais', 'AIS', 'incometax.gov.in → Services → Annual Information Statement (AIS) → FY {fy}. Or let TaxoraX read the AIS PDF: “Read my AIS” in About your income.')

MULTI = 'Use more than one app? Add each app’s figure together. A loss is a minus number.'


def _e(platform, how, look, tip=''):
    pid, label, where = platform
    return {'platform': pid, 'label': label, 'where': where if how is None else how, 'look': look, 'tip': tip}


GUIDES = {
    'stcg_111a': (STOCKS, [
        _e(_GROWW, None, 'Summary at the top → “Realised P&L” → Short Term P&L.'),
        _e(_ZERODHA, None, 'The Equity sheet’s short-term total (listed shares and equity funds).'),
        _e(_INDMONEY, None, 'Sheet “STCG” → Short Term Capital Gains Summary → row “Equity” (Schedule CG u/s STCG-111A) → Taxable Gains/Losses.',
           'US stocks in the same sheet (“Non-Equity”) go in the foreign-investments question, not here.'),
        _e(_LEMONN, None, '“Realized P&L” → Short Term P&L.'),
        _e(_UPSTOX, None, 'The short-term total for equity (STT paid).'),
        _e(_ANGEL, None, 'The short-term capital gain total for equity.'),
        _e(_OTHER, None, 'The short-term total for listed shares and equity mutual funds held 12 months or less.'),
    ], MULTI),
    'ltcg_112a': (STOCKS, [
        _e(_GROWW, None, 'Summary at the top → “Realised P&L” → Long Term P&L.'),
        _e(_ZERODHA, None, 'The Equity sheet’s long-term total. For shares bought before 1 Feb 2018 the report already uses the 31 Jan 2018 price.'),
        _e(_INDMONEY, None, 'Sheet “LTCG” → Long Term Capital Gains Summary → row “Equity” (Schedule CG u/s LTCG-112A) → Taxable Gains/Losses.',
           '“Non-Equity (Others)” in that sheet is US stocks: it goes in the foreign-investments question.'),
        _e(_LEMONN, None, '“Realized P&L” → Long Term P&L.'),
        _e(_UPSTOX, None, 'The long-term total for equity (STT paid).'),
        _e(_ANGEL, None, 'The long-term capital gain total for equity.'),
        _e(_OTHER, None, 'The long-term total for listed shares and equity mutual funds held more than 12 months, before the ₹1.25 lakh exemption.'),
    ], MULTI + ' Enter the gain before the ₹1.25 lakh exemption; we apply it.'),
    'dividends': (STOCKS, [
        _e(_AIS, None, 'Add every “Dividend” row. AIS lists every company that paid you, whichever demat account the shares are in, so it is the most complete source.',
           'Broker reports only cover shares held with that broker; your AIS can show more.'),
        _e(_GROWW, None, 'Same capital-gains report, Summary → “Others” → Dividends.'),
        _e(_ZERODHA, None, 'console.zerodha.com → Reports → Tax P&L → Dividends total.'),
        _e(_INDMONEY, None, 'Sheet “Dividend” → Dividend Summary → row “Indian Stocks” (plus “Mutual Funds” if any).',
           'The “US Stocks” row goes in the foreign-investments question.'),
        _e(_OTHER, None, 'The dividend report for FY {fy}. Use the amount before tax deducted.'),
    ], 'Enter dividends before any TDS. Don’t add the AIS total and broker totals together: that counts the same dividend twice.'),
    'stcg_other': (STOCKS, [
        _e(('cams', 'CAMS / KFintech', ''), 'mfcentral.com (or camsonline.com / kfintech.com) → Capital gains statement → FY {fy}. One statement covers mutual funds bought through every app.',
           'The debt, liquid, gold and international fund rows (not equity funds).'),
        _e(_GROWW, 'Groww → Profile → Reports → Tax filing → Capital gains (Mutual funds) → FY {fy}.', 'The gains on debt / liquid funds.'),
        _e(_INDMONEY, None, 'Sheet “STCG” or “LTCG” → mutual fund rows that are not equity.'),
    ], 'Debt funds bought on or after 1 April 2023 are always taxed this way, however long you held them.'),
    'intraday_profit': (STOCKS, [
        _e(_GROWW, None, 'Summary → “Realised P&L” → Intraday P&L. Also note “Turnover → Intraday” for the return.'),
        _e(_ZERODHA, None, 'The Intraday / speculative profit total and its turnover.'),
        _e(_INDMONEY, None, 'Sheet “Intraday” → Taxable Gains/Losses (a − b); Turnover is just below.'),
        _e(_LEMONN, None, '“Realized P&L” → Intraday P&L.'),
        _e(_OTHER, None, 'The intraday (speculative) profit or loss and its turnover.'),
    ], 'Even ₹3 of intraday profit counts, and it means filing ITR-3.'),
    'fno_profit': (STOCKS, [
        _e(_ZERODHA, 'console.zerodha.com → Reports → Tax P&L → F&O → FY {fy}.', 'The F&O realised profit after charges, and the turnover.'),
        _e(_GROWW, 'Groww → Profile → Reports → the F&O P&L report for FY {fy}.', 'Net realised profit or loss after charges.'),
        _e(_INDMONEY, None, 'Sheet “F&O” → F&O Summary → Total → Taxable Gains/Losses (a − b), and Turnover.'),
        _e(_OTHER, None, 'Net F&O profit or loss after brokerage and charges.'),
    ], ''),
    'fno_turnover': (STOCKS, [
        _e(_ZERODHA, None, 'Tax P&L → the F&O section: the turnover Zerodha prints (absolute sum of profit and loss per contract).'),
        _e(_INDMONEY, None, 'Sheet “F&O” → F&O Summary → Total → Turnover.'),
        _e(_GROWW, 'Groww → Profile → Reports → the F&O P&L report for FY {fy}.', 'The turnover line, if shown; otherwise use the method below.'),
        _e(('icai', 'Work it out', ''), 'Your contract-wise P&L for {range}.', 'Add every contract’s profit or loss as a positive number. Option premium is not added.'),
    ], 'Turnover decides whether a tax audit applies (above ₹10 crore for digital trading).'),
    'intraday_turnover': (STOCKS, [
        _e(_ZERODHA, None, 'Tax P&L → “Equity - Intraday”: the turnover Zerodha prints (absolute sum of profit and loss per stock).'),
        _e(_GROWW, None, 'Summary → “Turnover” → Intraday.'),
        _e(_INDMONEY, None, 'Sheet “Intraday” → Turnover.'),
        _e(('icai', 'Work it out', ''), 'Your intraday P&L for {range}.', 'Add each stock’s intraday profit or loss as a positive number.'),
    ], ''),
    'trading_expenses': (STOCKS, [
        _e(('bills', 'Your bills', ''), 'Internet and phone bills, advisory or software subscriptions, computer purchase for {range}.', 'Only the part used for trading. Brokerage, STT and exchange charges are already inside the broker’s F&O P&L.'),
    ], ''),
    'vda_profit': (CRYPTO, [
        _e(('coinswitch', 'CoinSwitch', ''), 'CoinSwitch app → Profile → Reports / Tax report → the P&L statement for FY {fy} (Excel).',
           'Sheet “Schedule VDA” → column 8 “Income from transfer of Virtual Digital Asset”. Add only the rows that are positive.',
           'Column 9 “TDS Deducted” is the 1% TDS: enter it under Taxes already paid → TDS.'),
        _e(('coindcx', 'CoinDCX', ''), 'CoinDCX → Reports / Tax reports → FY {fy} → download.', 'The profit on each sale (sale value − cost). Add only the profitable sales.'),
        _e(('wazirx', 'WazirX', ''), 'WazirX → Reports / Tax report → FY {fy}.', 'The profit on each sale. Add only the profitable sales.'),
        _e(('othercrypto', 'Other exchange', ''), 'Look for a “Tax report” or “Schedule VDA” statement for FY {fy}.', 'Profit per sale = sale value − purchase cost. Fees and losses are not deducted.'),
    ], 'Crypto losses never reduce crypto profit or any other income, so add only the profitable sales.'),
    'foreign_stcg': (FOREIGN, [
        _e(_INDMONEY, None, 'Sheet “STCG” → row “Non - Equity” (US stocks held 24 months or less) → Taxable Gains/Losses.'),
        _e(('vested', 'Vested', ''), 'Vested → Tax documents → the capital gains report in INR for FY {fy}.', 'Short-term gains (held up to 24 months).'),
        _e(('otherus', 'Other US broker', ''), 'Your broker’s India-tax capital gains report, in rupees.', 'Gains on shares held 24 months or less. A US “short-term” figure (under 1 year) is not the same thing.'),
    ], 'Indian rules: US shares are short-term if held up to 24 months.'),
    'foreign_ltcg': (FOREIGN, [
        _e(_INDMONEY, None, 'Sheet “LTCG” → row “Non-Equity (Others)” (US stocks held more than 24 months) → Taxable Gains/Losses.'),
        _e(('vested', 'Vested', ''), 'Vested → Tax documents → capital gains report in INR for FY {fy}.', 'Long-term gains (held more than 24 months).'),
        _e(('otherus', 'Other US broker', ''), 'Your broker’s India-tax capital gains report, in rupees.', 'Gains on shares held more than 24 months.'),
    ], ''),
    'foreign_dividends': (FOREIGN, [
        _e(_INDMONEY, None, 'Sheet “Dividend” → row “US Stocks”. This is already the full dividend before US tax: enter it as it is.',
           'The “Schedule FSI” sheet shows the same income next to the US tax taken from it.'),
        _e(('vested', 'Vested', ''), 'Vested → Tax documents → dividend statement / Form 1042-S for {fy}.', 'The gross dividend (before US tax), in rupees.'),
        _e(('form1042s', 'Form 1042-S', ''), 'Form 1042-S is the US tax slip your US broker issues each year (often in the Tax documents section).',
           'Box 2 “Gross income” is the dividend before US tax; box 7a is the US tax withheld. Convert to rupees at the SBI TT buying rate.'),
    ], 'Enter the dividend before US tax. If your report already shows that “gross” figure, do not add the tax back on top.'),
    'foreign_tax_withheld': (FOREIGN, [
        _e(_INDMONEY, None, 'Sheet “Schedule FSI” → “Tax paid outside India”, or the “Form 67” sheet → “Tax paid outside India”.'),
        _e(('form1042s', 'Form 1042-S', ''), 'The US tax slip from your US broker.', 'Box 7a “Federal tax withheld”, converted to rupees.'),
    ], 'Usually 25% of the US dividend.'),
    'savings_interest': (BANK, [
        _e(('bank', 'Your bank', ''), 'Net banking → Statements / Tax → Interest certificate for FY {fy}.', 'The savings-account interest for the year. Each bank separately, then add them.'),
        _e(_AIS, None, 'Rows “Interest from savings bank”, one per bank. AIS catches small accounts you might forget.'),
    ], ''),
    'deposit_interest': (BANK, [
        _e(('bank', 'Your bank', ''), 'Net banking → Interest certificate for FY {fy}.', 'Interest on fixed and recurring deposits, before TDS.'),
        _e(_AIS, None, 'Rows “Interest from deposit”, one per bank.'),
    ], 'Use the interest before TDS; the TDS goes in Taxes already paid.'),
    'tds': (TAXPAID, [
        _e(('26as', 'Form 26AS', ''), 'incometax.gov.in → e-File → Income Tax Returns → View Form 26AS → FY {fy} → Part I.',
           'Add “Total tax deducted” for every deductor: employer (192), clients for fees (194J), banks (194A), companies paying dividends (194), crypto exchange (194S).'),
        _e(_AIS, None, 'Part B → TDS/TCS information: the same deductors, with the section number.'),
        _e(('crypto', 'Crypto exchange', ''), 'Your exchange’s tax report.', 'The “TDS deducted” column (1% of each sale). It appears in 26AS under the exchange’s company name, e.g. Bitcipher Labs LLP for CoinSwitch.'),
    ], 'Only tax deducted on income in this return. Tax deducted abroad (US) does not go here.'),
    'freelance_receipts': ('work', [
        _e(('invoices', 'Invoices + bank', ''), 'Your invoices for {range} and the bank credits for them.', 'Add what clients paid for the year. For foreign clients, the rupees credited to your bank (the FIRA / bank advice shows it).'),
        _e(_AIS, None, '“Receipt of professional fees” rows (Indian clients that deducted TDS under 194J). Foreign clients usually don’t appear here.'),
    ], 'Don’t include GST you collected or money moved between your own accounts.'),
    'business_turnover': ('work', [
        _e(('gst', 'GST returns', ''), 'gst.gov.in → Returns → GSTR-3B / GSTR-1 for each month of {range}.', 'Add the taxable value of outward supplies (sales), without the GST itself.',
           'Not registered for GST? Use your sales register or billing app’s yearly sales report.'),
        _e(('billing', 'Billing / accounting app', ''), 'Vyapar, Tally, Khatabook, Zoho Books and similar → Reports → Sales report for {range}.', 'Total sales for the year, before GST.'),
        _e(_AIS, None, '“GST turnover” and “Business receipts” rows show what your GST returns and payers reported.'),
    ], 'Count sales received by UPI, card or bank transfer as digital; the rest is cash.'),
    'vehicle_profit_offered': ('work', [
        _e(('books', 'Your own records', ''), 'Freight bills, bank credits and vehicle expense receipts for {range}.', 'Freight received minus diesel, driver wages, tolls, repairs, insurance, loan interest and depreciation.'),
    ], 'Leave this empty to use the 44AE amount. Enter it only if your real profit is higher, or if you will keep books and get a tax audit.'),
    'salary': ('work', [
        _e(('form16', 'Form 16', ''), 'From your employer (usually by June).', 'Part B → “Gross salary” (section 17(1) + perquisites + profits in lieu). Add all employers if you changed jobs.'),
        _e(_AIS, None, '“Salary” row under each employer’s TAN.'),
    ], ''),
}


def guides(year):
    fy = f'{year["fy0"]}-{str(year["fy1"])[2:]}'
    fill = lambda s: s.replace('{fy}', fy).replace('{range}', year['range'])
    return {key: {'group': group, 'tip': fill(tip),
                  'entries': [{**e, 'where': fill(e['where']), 'look': fill(e['look']), 'tip': fill(e['tip'])} for e in entries]}
            for key, (group, entries, tip) in GUIDES.items()}
