"""Manual interview facts. Money is parsed/aggregated here with Decimal, never in JS.

Applying a step is pure: the API previews it, and the existing revision-checked
vault endpoint commits it. Annual inputs cannot replace dated or imported rows.
"""
from decimal import Decimal, InvalidOperation
from .models import ReturnData, Entry, Evidence, Model, ParkedIncome
from .catalog import SIGNED
from .period import info as period_info, valid as period_valid
from .where import guides as where_guides
from .amounts import AmountError, parse_amount
from pydantic import Field

SOURCES = {
    'freelance': ('Freelance work', 'Independent professional services, including overseas clients'),
    'business': ('A shop, business or goods vehicles', 'Selling goods or running a business that is not a profession: shop, trader, reseller, contractor (44AD), or trucks and tempos you run for hire (44AE)'),
    'salary': ('Salary or my own pension', 'An employer pays me as an employee'),
    'india': ('Indian shares or equity funds', 'Share sales, equity-fund sales or Indian dividends'),
    'sales': ('Sold a house, land, gold or a fund', 'Property, plots, gold, debt / liquid funds or unlisted shares: entered sale by sale'),
    'foreign': ('US / other foreign investments', 'Foreign shares, dividends or an overseas account—even without a sale'),
    'interest': ('Bank interest', 'Savings accounts, fixed deposits or other interest'),
    'trading': ('Crypto, intraday or F&O', 'Crypto (VDA) sales, intraday share trades, or futures & options'),
    'property': ('Rent or a home loan', 'Rent from a property you own, or interest on a home loan'),
    'other': ('Pension, gifts or winnings', 'Family pension, taxable gifts, lottery or online-game winnings, or anything else'),
}
# (plain label, source/calculation help, portal destination)
FIELDS = {
 'freelance_receipts': ('How much did clients pay you for the year?', 'Add your gross professional receipts for {range}, before platform/bank fees or withholding. Use your invoice ledger and bank receipts together. Exclude separately collected GST and your own transfers. For foreign currency, use the applicable tax conversion, not today’s rate. Independent software work is professional income, not salary.', 'ITR-3 → Part A P&L → presumptive profession (44ADA), item 62; then Schedule BP. Eligible simple cases may use ITR-4.'),
 'cash_receipts': ('Of that total, how much was received in cash?', 'This is part of your receipts, not extra income. For the 44ADA threshold include non-account-payee cheques/drafts here. Needed above ₹50 lakh to check the enhanced ₹75 lakh limit; cash must not exceed 5%.', '44ADA gross receipts → cash / non-account-payee split'),
 'presumptive_profit': ('Higher profit you want to declare (optional)', 'The app uses at least 50% of receipts. Enter a higher total professional profit only if you are declaring more. Leave blank for the statutory minimum. Do not enter expenses here.', '44ADA → presumptive income'),
 'freelance_expenses': ('Allowable business expenses', 'Actual-profit method only: enter tax-deductible expenses after reviewing depreciation and disallowances. Do not deduct expenses again under 44ADA.', 'Schedule BP / profit and loss account'),
 'salary': ('Your gross salary for the year', 'Use Form 16 Part B, gross salary under section 17, before exemptions and standard deduction. Add all employers. Include taxable perquisites and employer NPS where applicable. Not your CTC: CTC also counts the employer’s PF, gratuity and insurance, which are not your taxable salary. Not your take-home pay either. The app subtracts the standard deduction.', 'Schedule S → gross salary'),
 'employer_nps': ('NPS paid by your employer (optional)', 'Use the employer contribution to NPS in Form 16 / payroll. It must also be included in gross salary. Your own NPS contributions belong in the old-regime comparison.', 'Schedule VI-A → 80CCD(2)'),
 'nps_salary': ('Basic salary + eligible DA for that NPS (optional)', 'Use payroll’s eligible basic salary plus dearness allowance for the contribution period. Other allowances are excluded. Required when claiming employer NPS.', '80CCD(2) salary base'),
 'stcg_111a': ('Profit or loss on Indian shares held up to 12 months', 'Broker → Reports → Tax P&L → short-term capital gains, for {range}. Use eligible STT-paid listed equity / equity-oriented funds only. Enter net gain, not sale value; use a minus sign for loss. Exclude F&O, intraday, debt funds and unlisted shares.', 'Schedule CG → 111A'),
 'ltcg_112a': ('Profit or loss on Indian shares held over 12 months', 'Use the long-term equity total in your broker Tax P&L for the financial year. Enter the gain before the ₹1.25 lakh annual exemption; the app applies it. Check grandfathered cost for older holdings. Keep individual sale details for Schedule 112A.', 'Schedule CG + Schedule 112A (sale-wise details)'),
 'dividends': ('Dividends from Indian companies', 'The most complete figure is in your AIS: it lists every company that paid you a dividend, whichever demat account holds the shares. Broker reports only cover shares held with that broker. Use the amount before any TDS, and don’t add AIS and broker totals together.', 'Schedule OS → dividends (with the quarter-wise split)'),
 'foreign_stcg': ('Profit or loss on foreign shares held up to 24 months', 'Use an India-tax computation from your broker or prepare sale proceeds less eligible cost/transfer expenses in INR. US short/long classifications and a single USD net gain × today’s rate are not suitable. Shares held up to 24 months use this box. Enter a minus sign for loss.', 'Schedule CG → other short-term gains; FSI where applicable'),
 'foreign_ltcg': ('Profit or loss on foreign shares held over 24 months', 'Use the INR gain on foreign shares held more than 24 months. For this year the supported computation applies 12.5% without indexation; the Indian-equity ₹1.25 lakh exemption does not apply. Keep acquisition dates, sale dates, costs and conversion working.', 'Schedule CG → section 112; FSI where applicable'),
 'foreign_dividends': ('US / foreign dividends (before US tax)', 'The full dividend for {range}, before the US kept its 25% tax, in rupees. Most India-tax reports (INDmoney’s Dividend sheet, Form 1042-S box 2) already show this gross figure: enter it as it is. Only if your statement shows what reached your account after tax, add the US tax back. Example: $100 declared, $25 US tax, $75 received → enter $100.', 'Schedule OS + Schedule FSI; Schedule TR and Form 67 for the credit'),
 'savings_interest': ('Interest from savings accounts', 'Bank annual interest certificate or account statement → savings interest for the financial year. Include all banks and reconcile with AIS. Do not include deposit principal.', 'Schedule OS → savings interest'),
 'deposit_interest': ('Interest from fixed / recurring deposits', 'Use gross deposit interest from the bank annual interest certificate, before TDS. Include interest credited/accrued under your consistent accounting method; TDS goes into taxes paid.', 'Schedule OS → deposit interest'),
 'other_interest': ('Other taxable interest (optional)', 'Interest on loans, bonds or securities, excluding amounts already in the savings / deposit boxes. Do not put tax-exempt interest here.', 'Schedule OS → other interest'),
 'tds': ('Total tax already deducted from your income (TDS)', 'TDS is tax someone took out before paying you: an employer from salary, a client from fees (10%), a bank from interest, a company from dividends, or a crypto exchange from each sale (1%). Form 26AS lists all of them in one place; add the “Total tax deducted” of every deductor. It reduces what you still have to pay. Tax deducted in the US goes in the foreign question instead.', 'Schedule TDS1 / TDS2 / TDS3, filled from 26AS'),
 'tcs': ('Indian tax collected (TCS)', 'Use Form 26AS TCS for the same year. This can include eligible TCS collected on overseas remittances. A remittance is not income, and TCS is a credit, not a deduction.', 'Schedule TCS → collector-wise details from 26AS'),
 '80c': ('Eligible EPF, PPF, insurance, tuition and similar savings', 'For an optional old-regime comparison: add eligible 80C / 80CCC / 80CCD(1) payments. The app caps the combined deduction. Do not double count NPS in the separate box.', 'Schedule VI-A → 80C / 80CCC / 80CCD(1)'),
 '80ccd1b': ('Additional personal NPS', 'Personal NPS eligible for 80CCD(1B), excluding any amount already included above. The app applies the ₹50,000 cap. Usually unavailable under the new regime.', 'Schedule VI-A → 80CCD(1B)'),
 '80d_self': ('Eligible health insurance for you / family', 'Use eligible premiums and preventive check-up amounts after checking payment-mode and sub-limits. The app applies its age-based cap; do not put the full hospital bill here.', 'Schedule VI-A → 80D'),
 '80d_parents': ('Eligible health insurance for parents', 'Enter the already-reviewed allowable deduction, after checking parents’ age, payment-mode and sub-limits. This amount is not automatically validated against each parent’s age.', 'Schedule VI-A → 80D'),
}
FIELDS['stcg_other'] = ('Debt / liquid fund and other slab-rate gains (optional)', 'Gains on debt funds, liquid ETFs/funds (for example LIQUIDBEES or a “LiquidCase” ETF), gold/international funds bought after 1 Apr 2023, and unlisted shares held up to 24 months. Since FY 2025–26, units of funds that invest over 65% in debt are always short-term (section 50AA), whatever the holding period. Broker P&L reports often mix these into equity totals: take them out of the equity boxes above. Minus sign for a loss.', 'Schedule CG → A6 (short-term gains taxed at slab rates)')
FIELDS['business_turnover'] = ('Total sales / turnover for the year', 'Everything customers paid you for goods and services in {range}, before expenses: your sales register, GST returns (GSTR-3B / GSTR-1 total taxable value) and bank credits. Include cash sales. Leave out GST collected, loans and your own money put in.', 'ITR-4 → Schedule BP → 44AD gross turnover (E1 digital + E2 cash); ITR-3 → Part A-P&L presumptive 44AD')
FIELDS['business_cash_turnover'] = ('Of that, how much came in cash?', 'The part of the turnover received in cash or by bearer / non-account-payee cheque. UPI, card, bank transfer and account-payee cheques count as digital. Digital receipts are taxed on 6% profit, cash on 8%, and keeping cash at 5% or less raises the limit from ₹2 crore to ₹3 crore.', 'Schedule BP → 44AD → receipts in cash / other modes')
FIELDS['vehicle_profit_offered'] = ('Profit you declare from the vehicles (optional)', 'The app uses ₹1,000 per ton a month for each vehicle above 12 tons and ₹7,500 a month for each other vehicle. Enter a different total only if your real profit is higher. Declaring less than the 44AE amount means keeping books of account and a tax audit (section 44AB(c)).', 'ITR-4 → Schedule BP → 44AE → presumptive income; ITR-3 → Part A-P&L → 44AE')
FIELDS['business_profit_offered'] = ('Higher profit you want to declare (optional)', 'The app uses at least 6% of digital and 8% of cash turnover. Enter a higher total profit only if your real profit is higher and you want to declare it. Declaring less than 6% / 8% means keeping books and usually a tax audit, and you cannot use 44AD again for 5 years.', 'Schedule BP → 44AD → presumptive income')
FIELDS['agri_income'] = ('Agricultural income, net (optional)', 'Income from farming land in India: crop sales less cultivation costs, or rent for farmland. It is not taxed, but above ₹5,000 it raises the rate on your other income, and the return must show it (Schedule EI). Not agricultural: dairy, poultry, or interest on farm loans.', 'Schedule EI → net agricultural income (ITR-2 / ITR-3)')
FIELDS['vda_profit'] = ('Crypto profit on sales (VDA)', 'From your exchange’s “Schedule VDA” / tax report for {range}: add the gain on each sale that made a profit (sale value minus purchase cost). Fees, and losses on other sales, cannot be deducted, and no crypto loss reduces any other income. Enter 0 if you only had losses. The 1% TDS (section 194S) shown in the report goes under Taxes already paid.', 'Schedule VDA (one row per sale) → taxed at 30% under 115BBH')
FIELDS['intraday_profit'] = ('Intraday share trading profit or loss', 'Broker P&L → Intraday (same-day buy and sell of shares). This is speculative business income, which needs ITR-3 even for a few rupees. Minus sign for a loss. Speculative losses can only be set off against speculative profits.', 'ITR-3 → Part A-P&L item 65 (speculative activity) and Schedule BP')
FIELDS['fno_profit'] = ('Futures & options profit or loss', 'Broker F&O P&L for the year, net of brokerage and charges. This is non-speculative business income. Minus sign for a loss. A loss, or high turnover, may need books of account or a tax audit; this app does not calculate those.', 'ITR-3 → Part A-P&L (F&O, item 12c/12d) and Schedule BP')
FIELDS['fno_turnover'] = ('F&O turnover', 'Add up the profit or loss of every F&O contract as positive numbers: a ₹500 loss and a ₹300 profit make ₹800 of turnover. Option premium is not added (ICAI Guidance Note, 2022). Your broker’s tax P&L usually prints it. It decides whether a tax audit applies.', 'ITR-3 → Part A-P&L → turnover from F&O; Schedule BP')
FIELDS['intraday_turnover'] = ('Intraday turnover', 'Add up the profit or loss of each intraday stock as positive numbers (Zerodha and others print it in the tax P&L). Needed for the return and for the audit check.', 'ITR-3 → Part A-P&L → speculative turnover (item 65)')
FIELDS['trading_expenses'] = ('Other trading expenses (optional)', 'Costs of trading that are not already inside the broker’s P&L: internet and phone share, paid advisory or software, a share of computer depreciation. Brokerage, STT and exchange charges are usually already deducted in the F&O figure, so do not add them twice. Keep bills.', 'ITR-3 → Part A-P&L → expenses')
FIELDS['bf_business_loss'] = ('Business (F&O) loss carried forward', 'From last year’s ITR → Schedule CFL → business loss (other than speculative). Only losses from returns filed on time, not older than 8 years. It reduces this year’s business income only.', 'Schedule BFLA / CFL → business loss')
FIELDS['bf_speculative_loss'] = ('Intraday loss carried forward', 'From last year’s ITR → Schedule CFL → speculative business loss. Only from returns filed on time, not older than 4 years. It reduces intraday profit only.', 'Schedule BFLA / CFL → speculative loss')
FIELDS['bf_stcl'] = ('Short-term capital loss carried forward', 'From last year’s ITR → Schedule CFL → “Total of earlier year losses” plus “current year losses”, short-term column. Your 143(1) intimation shows it as “Losses of current year to be carried forward”. Add every year’s balance that is not older than 8 years and was not used since. Enter the loss as a positive number.', 'Schedule BFLA (set off this year) and Schedule CFL (balance carried on)')
FIELDS['bf_ltcl'] = ('Long-term capital loss carried forward', 'Same as above, long-term column of Schedule CFL. Long-term losses only reduce long-term gains. Enter the loss as a positive number.', 'Schedule BFLA and Schedule CFL')
FIELDS['rent_annual_value'] = ('Rent you received for the year (optional)', 'Total rent your tenant paid for 1 Apr–31 Mar, from your rent agreement and bank credits. If the property was empty part of the year, enter the rent actually received. Leave blank if you do not let out a property.', 'Schedule HP → gross rent received / receivable')
FIELDS['municipal_tax'] = ('Municipal / property tax you paid on it (optional)', 'Only the property tax you actually paid to the municipality during the year for the rented property. It is deducted from the rent.', 'Schedule HP → municipal taxes paid')
FIELDS['let_interest'] = ('Home-loan interest on the rented property (optional)', 'Interest part only (not principal), from the lender’s interest certificate for the year. Allowed in both regimes against rent; a loss from it cannot reduce other income in the new regime.', 'Schedule HP → interest on borrowed capital (let-out)')
FIELDS['self_interest'] = ('Home-loan interest on the home you live in (optional)', 'Interest part only, from the lender’s certificate. Deductible only in the old regime: up to ₹2 lakh if the loan was taken after 1 April 1999 to buy or build the house (finished within 5 years), otherwise up to ₹30,000. The principal goes in 80C.', 'Schedule HP → interest on borrowed capital (self-occupied), old regime only')
FIELDS['family_pension'] = ('Family pension (optional)', 'Pension received as the family member of an employee who has died (not your own pension, which is salary). The app deducts one-third, capped at ₹15,000 (old) or ₹25,000 (new).', 'Schedule OS → family pension, with deduction under 57(iia)')
FIELDS['other_income'] = ('Other income taxed at your slab rate (optional)', 'For example: gifts over ₹50,000 in the year from non-relatives, interest on an income-tax refund, or other income not covered elsewhere. Gifts from close relatives or on your wedding are not taxed. Do not enter lottery winnings or crypto here.', 'Schedule OS → any other income')
FIELDS['winnings'] = ('Lottery, game-show or online-game winnings (optional)', 'Gross winnings before TDS. Taxed at a flat 30% with no basic exemption or rebate; the TDS deducted goes under Taxes already paid.', 'Schedule OS → winnings (115BB / 115BBJ)')
FIELDS['hra_received'] = ('HRA received from your employer (optional)', 'House rent allowance for the year, from your salary slips or Form 16 (Part B). It is already part of your gross salary. Only matters in the old regime.', 'Schedule S → allowances exempt under 10(13A)')
FIELDS['hra_salary'] = ('Basic salary + DA for the same months', 'Basic pay plus dearness allowance (if it counts for retirement benefits) for the months you received HRA and paid rent. From salary slips.', 'HRA working (not entered in the ITR)')
FIELDS['rent_paid'] = ('Rent you paid for those months', 'Total rent paid to your landlord for the same months. Keep rent receipts; if rent is over ₹1 lakh a year you need the landlord’s PAN.', 'HRA working (not entered in the ITR)')
FIELDS['professional_tax'] = ('Professional tax deducted from salary (optional)', 'From Form 16 Part B (“tax on employment”) or salary slips, usually up to ₹2,500 a year. Old regime only.', 'Schedule S → deduction under 16(iii)')
FIELDS['80e'] = ('Interest on an education loan (optional)', 'Interest paid in the year on a loan for higher education for you, your spouse or children, from a bank or approved institution. Allowed for 8 years, no upper limit.', 'Schedule VI-A → 80E')
FIELDS['80g'] = ('Donations: the deductible amount (optional)', 'Enter the deduction you can claim, not just the amount given: many funds allow 50%, some 100%, and cash over ₹2,000 is not allowed. The donation receipt (Form 10BE) shows the details.', 'Schedule 80G')
FIELDS['foreign_tax_withheld'] = ('US tax taken from your dividends (optional)', 'Usually 25% of each US dividend. INDmoney: “Schedule FSI” or “Form 67” sheet → Tax paid outside India. Form 1042-S: box 7a. In rupees (SBI TT buying rate, last day of the month before the deduction). Recording it here does not by itself give a credit: that needs Form 67, explained below.', 'Form 67 and Schedule FSI → tax paid outside India; Schedule TR → relief claimed')
GROUPS = {
 'freelance': ['freelance_receipts','cash_receipts','presumptive_profit','freelance_expenses'],
 'business': ['business_turnover','business_cash_turnover','business_profit_offered','vehicle_profit_offered'],
 'salary': ['salary','employer_nps','nps_salary'],
 'india': ['stcg_111a','ltcg_112a','dividends','stcg_other'],
 'trading': ['vda_profit','intraday_profit','fno_profit','intraday_turnover','fno_turnover','trading_expenses'],
 'foreign': ['foreign_stcg','foreign_ltcg','foreign_dividends'],
 'interest': ['savings_interest','deposit_interest','other_interest'],
 'payments': ['tds','tcs'],
 'deductions': ['80c','80ccd1b','80d_self','80d_parents','80e','80g','hra_received','hra_salary','rent_paid','professional_tax'],
 'property': ['rent_annual_value','municipal_tax','let_interest','self_interest'],
 'other': ['family_pension','other_income','winnings','agri_income'],
 'losses': ['bf_stcl','bf_ltcl','bf_business_loss','bf_speculative_loss'],
 'sales': [],
}
REQUIRED = {'business':['business_turnover'], 'freelance':['freelance_receipts'], 'salary':['salary'], 'india':['stcg_111a','ltcg_112a','dividends'], 'trading':['vda_profit','intraday_profit','fno_profit'], 'foreign':GROUPS['foreign'], 'interest':['savings_interest','deposit_interest'], 'payments':GROUPS['payments']}
CHOICES = {
 'sources': {'residency': {'ROR','RNOR','NR','UNCONFIRMED'}, 'age': {'under60','senior','super_senior'}},
 'property': {'loan_after_1999': {'yes','no','unknown'}},
 'deductions': {'hra_city': {'Delhi','Mumbai','Kolkata','Chennai','Bengaluru','Hyderabad','Pune','Ahmedabad','Other'}, 'hra_same_period': {'yes','no'}, 'landlord': {'unrelated','relative'}},
 'business': {'biz_kind': {'shop','vehicles','both'}, 'ad_eligible': {'yes','unknown'}, 'cash_share': {'low','high','unknown'}, 'ad_optout': {'no','yes'}},
 'trading': {'ad_optout': {'no','yes'}},
 'freelance': {'method': {'44ada','actual'}, 'eligible': {'yes','unknown'}, 'expenses_reviewed': {'yes','unknown'}},
 'foreign': {'fx_reviewed': {'yes','unknown'}, 'withholding': {'none','yes','unknown'}, 'credit_reviewed': {'yes','unknown'}, 'form67': {'yes','no','unknown'}},
 # 'holdings_2025' is the stored answer key for 'held foreign assets in the Schedule FA calendar year' (any year).
 'assets': {'assets_reviewed': {'yes','unknown','broker'}, 'holdings_2025': {'yes','no','unknown'}},
 'other': {'other_description': None},
 'sales': {'sales_complete': {'yes','unknown'}},
 'salary': {'arrears': {'no','yes'}, 'form10e': {'yes','no','unknown'}},
 'losses': {'has_bf_losses': {'yes','no','unknown'}, 'bf_on_time': {'yes','no','unknown'}},
 'payments': {'extra_payments': {'no','yes','unknown'}, 'deducted': {'no','yes','unknown'}, 'collected': {'no','yes','unknown'}},
 'finish': {'regime': {'new','old'}, 'form10iea': None, 'already_filed': {'yes','no'}, 'income_complete': {'yes','no'}, 'reconciled': {'yes','no'}, 'audit': {'no','yes','unconfirmed'}, 'filing_required': {'yes','no','unconfirmed'}, 'return_kind': {'original','belated','revised','updated'}, 'filing_date': None, 'compare_old': {'yes','no'}},
}

class GuidedUpdate(Model):
    data: ReturnData
    step: str = Field(max_length=30)
    values: dict[str, str] = Field(default_factory=dict, max_length=12)
    answers: dict[str, str] = Field(default_factory=dict, max_length=12)
    sources: list[str] | None = Field(default=None, max_length=8)
    source: str | None = Field(default=None, max_length=200)  # where reviewed amounts came from, e.g. a Form 16

def records(data, key):
    return [e for e in data.entries if e.category == key and e.role == 'input']

def editable(rows):
    return not rows or (len(rows) == 1 and rows[0].currency == 'INR' and rows[0].date is None and not rows[0].evidence.document_hash)

def selected_sources(data):
    selected = set(data.guide.sources)
    for group, keys in GROUPS.items():
        if group in SOURCES and any(e.role == 'input' and e.category in keys and e.amount != 0 for e in data.entries):
            selected.add(group)
    if data.profile.business_mode != 'none': selected.add('freelance')
    if data.profile.foreign_assets or data.foreign_assets or data.foreign_taxes: selected.add('foreign')
    if data.profile.complexities: selected.add('other')
    if data.sales: selected.add('sales')
    return [key for key in SOURCES if key in selected]

def steps(data):
    selected = selected_sources(data)
    result = ['sources']
    for key in selected:
        result.append(key)
        if key == 'foreign' and data.profile.residency not in ('NR', 'RNOR'): result.append('assets')   # Schedule FA: ROR only
    investing = [k for k in ('india','sales','foreign','assets','trading','business','freelance') if k in result]
    if investing or any(records(data,k) for k in GROUPS['losses']):
        result.insert(result.index(investing[-1])+1 if investing else len(result), 'losses')
    result.append('payments')
    if data.guide.answers.get('compare_old') == 'yes' or any(records(data,k) for k in GROUPS['deductions']): result.append('deductions')
    return result + ['finish']

def missing(data, step):
    keys = list(REQUIRED.get(step, []))
    if step == 'freelance':
        total = sum((e.amount for e in records(data,'freelance_receipts')), Decimal(0))
        if data.profile.business_mode == '44ada' and total > Decimal('5000000'): keys.append('cash_receipts')
        if data.profile.business_mode == 'actual': keys.append('freelance_expenses')
    if step == 'salary' and any(e.amount > 0 for e in records(data,'employer_nps')): keys.append('nps_salary')
    if step == 'payments':
        keys = [k for k in keys if data.guide.answers.get('deducted' if k=='tds' else 'collected') != 'no']
    if step == 'losses' and data.guide.answers.get('has_bf_losses') == 'yes':
        chosen = selected_sources(data)
        keys = (['bf_stcl','bf_ltcl'] if any(k in chosen for k in ('india','sales','foreign')) else []) + (['bf_business_loss','bf_speculative_loss'] if any(k in chosen for k in ('trading','business','freelance')) else [])
    if step == 'foreign' and data.profile.residency in ('NR', 'RNOR'):
        keys = []   # not taxed in India for NR / RNOR: nothing is required
    if step == 'business' and data.guide.answers.get('biz_kind') == 'vehicles':
        keys = [k for k in keys if k != 'business_turnover']
    if step == 'trading':
        amounts = {k: sum((e.amount for e in records(data, k)), Decimal(0)) for k in ('fno_profit','intraday_profit')}
        keys += [t for k, t in (('fno_profit','fno_turnover'),('intraday_profit','intraday_turnover')) if amounts[k]]
    return [k for k in keys if not records(data,k) or any(not e.evidence.confirmed for e in records(data,k))]

def guide_blockers(data):
    if not data.guide.started: return []
    result=[]
    for step in steps(data):
        if step not in data.guide.completed or missing(data,step):
            result.append('Answer the remaining questions in: '+ {'sources':'About your income','assets':'Foreign holdings','finish':'Final checks',**{k:v[0] for k,v in SOURCES.items()},'payments':'Taxes already paid','deductions':'Old-regime deductions','losses':'Losses from earlier years'}.get(step,step)+'.')
    if 'foreign' in selected_sources(data) and data.guide.answers.get('fx_reviewed') != 'yes' and data.profile.residency not in ('NR', 'RNOR'): result.append('Confirm your foreign gains and dividends are in rupees, worked out the Indian way (the INR conversion of foreign gains and dividends): Foreign investments question.')
    if 'other' in selected_sources(data) and data.guide.answers.get('other_description','').strip(): result.append('You described something this app does not calculate, so check it separately: '+data.guide.answers['other_description'].strip()[:200]+'.')
    if data.guide.answers.get('extra_payments') in ('yes','unknown') and not any(e.category in ('advance_tax','self_assessment') for e in data.entries): result.append('Enter dated advance-tax / self-assessment challans before comparing the balance.')
    return result

def describe(data):
    fields={}
    year=period_info(data.profile.period)
    for key,(label,help_text,destination) in FIELDS.items():
        help_text=help_text.replace('{range}',year['range'])
        rows=records(data,key)
        fields[key]={'label':label,'help':help_text,'destination':destination,'value':str(sum((e.amount for e in rows),Decimal(0))) if rows else '', 'locked':not editable(rows),'count':len(rows),'confirmed':all(e.evidence.confirmed for e in rows),'signed':key in SIGNED}
    fields['foreign_tax_withheld']['value'] = str(data.guide.overseas_withholding) if data.guide.overseas_withholding is not None else ''
    return {'sources':[{'id':k,'label':v[0],'help':v[1]} for k,v in SOURCES.items()], 'selected':selected_sources(data),'steps':steps(data),'fields':fields,'groups':GROUPS,'missing':{step:missing(data,step) for step in steps(data)},'period':year,'where':where_guides(year)}

def apply(update: GuidedUpdate):
    data=update.data.model_copy(deep=True)
    step=update.step
    if step not in set(GROUPS)|set(CHOICES): raise ValueError('Unknown question group.')
    if not period_valid(data.profile.period): raise ValueError('Unknown income period for this return.')
    fa_year=period_info(data.profile.period)['fa_year']
    if set(update.values)-(set(GROUPS.get(step,[]))|({'foreign_tax_withheld'} if step=='foreign' else set())): raise ValueError('Amount does not belong to this question.')
    allowed=CHOICES.get(step,{})
    for key,value in update.answers.items():
        if key not in allowed or len(value)>600 or (allowed[key] is not None and value not in allowed[key]): raise ValueError('Invalid answer to this question.')
    facts_changed = any(data.guide.answers.get(k)!=v for k,v in update.answers.items())
    if update.sources is not None and set(update.sources)!=set(data.guide.sources): facts_changed=True
    if facts_changed and step!='finish':
        data.profile.income_complete=False; data.profile.reconciliation_complete=False
        data.guide.completed=[s for s in data.guide.completed if s!='finish']
    if step == 'sources':
        if update.sources is None or set(update.sources)-set(SOURCES): raise ValueError('Choose the income types that apply.')
        chosen=set(update.sources)
        for source,keys in GROUPS.items():
            if source not in SOURCES: continue
            if source in chosen and source in data.guide.parked:
                saved=data.guide.parked.pop(source)
                existing={e.id for e in data.entries}
                data.entries.extend(e for e in saved.entries if e.id not in existing)
                if source=='foreign':
                    data.foreign_assets.extend(x for x in saved.foreign_assets if x.id not in {a.id for a in data.foreign_assets})
                    data.foreign_taxes.extend(x for x in saved.foreign_taxes if x.id not in {c.id for c in data.foreign_taxes})
                if source=='freelance': data.profile.business_mode=saved.business_mode
                if source=='sales': data.sales.extend(x for x in saved.sales if x.id not in {y.id for y in data.sales})
                if source=='salary': data.arrears.extend(x for x in saved.arrears if x.id not in {y.id for y in data.arrears})
                if source=='business': data.vehicles.extend(x for x in saved.vehicles if x.id not in {y.id for y in data.vehicles})
            if source not in chosen:
                rows=[e for e in data.entries if e.category in keys]
                if rows or (source=='foreign' and (data.foreign_assets or data.foreign_taxes)) or (source=='sales' and data.sales) or (source=='salary' and data.arrears) or (source=='business' and data.vehicles):
                    saved=data.guide.parked.setdefault(source,ParkedIncome())
                    existing={e.id for e in saved.entries}
                    saved.entries.extend(e for e in rows if e.id not in existing)
                    data.entries=[e for e in data.entries if e.category not in keys]
                    if source=='freelance': saved.business_mode=data.profile.business_mode
                    if source=='sales':
                        saved.sales.extend(data.sales); data.sales=[]
                    if source=='salary':
                        saved.arrears.extend(data.arrears); data.arrears=[]
                    if source=='business':
                        saved.vehicles.extend(data.vehicles); data.vehicles=[]
                    if source=='foreign':
                        saved.foreign_assets.extend(data.foreign_assets); data.foreign_assets=[]
                        saved.foreign_taxes.extend(data.foreign_taxes); data.foreign_taxes=[]
        data.guide.sources=[k for k in SOURCES if k in chosen]
        data.profile.foreign_assets='foreign' in chosen
        if 'freelance' not in chosen: data.profile.business_mode='none'
        elif data.profile.business_mode=='none': data.profile.business_mode='44ada'
        if update.answers.get('age'): data.profile.age=update.answers['age']
        residency=update.answers.get('residency','UNCONFIRMED')
        data.profile.residency=residency
        data.profile.residency_confirmed=residency!='UNCONFIRMED'
    elif update.sources is not None: raise ValueError('Income types belong to the first question.')
    changed=False
    values=dict(update.values)
    if step=='payments':
        for answer,key in [('deducted','tds'),('collected','tcs')]:
            if update.answers.get(answer)=='no':
                if any(e.amount != 0 for e in records(data,key)):
                    raise ValueError('A '+key.upper()+' amount is already saved. Keep Yes, or change that amount to 0 before choosing No.')
                if editable(records(data,key)): values[key]='0'
    if step=='losses' and update.answers.get('has_bf_losses')=='no':
        for key in GROUPS['losses']:
            if editable(records(data,key)): values[key]='0'
    for key,raw in values.items():
        rows=records(data,key)
        if not editable(rows): raise ValueError('Detailed records are already saved for this amount. Edit those records individually; the annual box cannot replace them.')
        try: value=parse_amount(raw,signed=key in SIGNED)
        except AmountError as exc: raise ValueError(f'{FIELDS.get(key,(key,))[0]}: {exc}') from None
        if value is not None:
            if key=='foreign_tax_withheld':
                changed=changed or data.guide.overseas_withholding!=value
                data.guide.overseas_withholding=value
                continue
            # Re-confirming a typed value is explicit on Continue. Never destroy its source.
            if len(rows)==1 and rows[0].amount==value and rows[0].evidence.confirmed: continue
            if rows:
                row=rows[0]
                row.amount=value
                row.evidence=Evidence(source=update.source or 'Manually reviewed annual total',location='Guided question: '+step,confirmed=True)
            else:
                data.entries.append(Entry(category=key,amount=value,label=FIELDS[key][0],country='US' if key.startswith('foreign_') else 'IN',evidence=Evidence(source=update.source or 'Manually reviewed annual total',location='Guided question: '+step,confirmed=True)))
            changed=True
        elif key=='foreign_tax_withheld':
            changed=changed or data.guide.overseas_withholding is not None
            data.guide.overseas_withholding=None
        elif rows:
            data.entries=[e for e in data.entries if e.id!=rows[0].id]
            changed=True
    if changed:
        data.profile.income_complete=False; data.profile.reconciliation_complete=False
        data.guide.completed=[s for s in data.guide.completed if s!='finish']
    data.guide.answers.update(update.answers)
    a=data.guide.answers; p=data.profile
    if step=='business':
        kind=a.get('biz_kind','shop')
        shop_rows=[e for e in data.entries if e.category in ('business_turnover','business_cash_turnover','business_profit_offered') and e.amount]
        if kind=='vehicles' and shop_rows:
            raise ValueError('Shop or trade sales are still entered. Choose “Both”, or choose “A shop, trade or contract work”, clear those amounts and save, then switch.')
        if kind=='shop' and data.vehicles:
            raise ValueError('You have goods vehicles entered. Choose “Both” or “Goods vehicles”, or remove the vehicles first.')
        p.business_44ad_confirmed=a.get('ad_eligible')=='yes' and kind!='vehicles'
    if step=='salary' and update.answers.get('arrears')=='no' and data.arrears:
        raise ValueError('You have salary arrears entered for earlier years. Remove those rows first, or keep the answer Yes.')
    if step=='freelance':
        p.business_mode=a.get('method',p.business_mode if p.business_mode!='none' else '44ada')
        p.eligible_profession_confirmed=a.get('eligible')=='yes'
        p.business_expenses_reviewed=a.get('expenses_reviewed')=='yes'
    if step=='foreign':
        if a.get('withholding')=='none' and (any(c.foreign_tax_inr>0 for c in data.foreign_taxes) or data.guide.overseas_withholding):
            raise ValueError('Your credit working already records overseas tax. Review those records before answering that no tax was deducted.')
        manual=a.get('credit_reviewed')=='yes' and bool(data.foreign_taxes) and all(c.evidence.confirmed for c in data.foreign_taxes)
        guided=bool(data.guide.overseas_withholding) and a.get('form67') in ('yes','no') and not data.foreign_taxes
        p.foreign_tax_reviewed=a.get('withholding')=='none' or (a.get('withholding')=='yes' and (manual or guided))
    if step=='assets' and a.get('holdings_2025')=='no' and any(x.calendar_year==fa_year for x in data.foreign_assets):
        raise ValueError(f'You have a {fa_year} foreign holding record. Check that record before answering no.')
    if step=='property':
        p.self_loan_eligible=a.get('loan_after_1999')=='yes'
        rows=[k for k in ('rent_annual_value','self_interest') if any(e.amount>0 for e in records(data,k))]
        p.house_count=len(rows)
    if step=='deductions':
        if a.get('hra_city'): p.hra_city=a['hra_city']
        p.hra_same_period_confirmed=a.get('hra_same_period')=='yes'
        p.landlord_relationship={'unrelated':'unrelated','relative':'relative (rent agreement, rent actually paid, landlord declares it)'}.get(a.get('landlord',''),'')
    if step=='finish':
        if update.answers.get('regime')=='old':
            business=p.business_mode!='none' or any(e.amount for e in data.entries if e.category in ('fno_profit','intraday_profit','business_turnover'))
            ack=update.answers.get('form10iea','').strip()
            if business and not ack:
                raise ValueError('With business or professional income, the old regime needs Form 10-IEA filed before the due date. Enter its acknowledgement number, or choose the new regime.')
            p.old_election_confirmed=True
            p.old_election_reference=ack[:120] if ack else 'Chosen in the return (no business income)'
        elif update.answers.get('regime')=='new':
            p.old_election_confirmed=False; p.old_election_reference=''
        from datetime import date
        p.income_complete=a.get('income_complete')=='yes'
        p.reconciliation_complete=a.get('reconciled')=='yes'
        for key in ('audit','filing_required','return_kind'):
            if key in update.answers: setattr(p,key,update.answers[key])
        if 'filing_date' in update.answers:
            try: p.filing_date=date.fromisoformat(update.answers['filing_date'])
            except ValueError: raise ValueError('Enter a valid calculation / filing date.') from None
    data.guide.started=True
    complete=not missing(data,step)
    if step=='sources': complete=p.residency_confirmed
    if step=='foreign': complete=complete and (p.residency in ('NR','RNOR') or (a.get('fx_reviewed')=='yes' and a.get('withholding') in ('yes','none')))
    if step=='assets': complete=a.get('holdings_2025')=='no' or (a.get('holdings_2025')=='yes' and (a.get('assets_reviewed')=='broker' or (a.get('assets_reviewed')=='yes' and bool(data.foreign_assets) and all(x.evidence.confirmed and x.fx_evidence and x.calendar_year==fa_year for x in data.foreign_assets))))
    if step=='other': complete=True
    if step=='sales': complete=a.get('sales_complete')=='yes' and bool(data.sales)
    if step=='losses': complete=complete and a.get('has_bf_losses') in ('yes','no') and (a.get('has_bf_losses')=='no' or a.get('bf_on_time') in ('yes','no'))
    if step=='business':
        kind=a.get('biz_kind','shop')
        complete=complete and (kind=='vehicles' or p.business_44ad_confirmed) and (kind=='shop' or bool(data.vehicles))
    if step=='salary' and a.get('arrears')=='yes': complete=complete and bool(data.arrears)
    if step=='freelance': complete=complete and (p.eligible_profession_confirmed if p.business_mode=='44ada' else p.business_expenses_reviewed)
    if step=='payments': complete=complete and a.get('extra_payments') in ('yes','no')
    if step=='payments' and any(a.get(k)=='unknown' for k in ('deducted','collected')): complete=False
    if step=='finish': complete=p.income_complete and p.reconciliation_complete and p.audit!='unconfirmed' and p.filing_required!='unconfirmed'
    data.guide.completed=[s for s in data.guide.completed if s!=step and s in steps(data)]
    if complete: data.guide.completed.append(step)
    return ReturnData.model_validate(data.model_dump())
