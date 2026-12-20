"""Random returns (fixed seed) through the whole calculation and plan: no crash, and rules that must always hold.

Checks: no negative tax or income; the rebate never exceeds the tax; the CA-style statement adds up to
total income and to the tax; Fill-the-portal keys are unique; more income never means less tax;
₹1,000 more TDS lowers the balance by about ₹1,000; an 80C deduction never raises old-regime tax.
"""
import random
from datetime import date, timedelta
from decimal import Decimal as D

from api.rules import load_pack
from engine.compute import compute
from engine.models import AlProperty, AssetsLiabilities, Arrear, Entry, Evidence, ReturnData, Sale, UpdatedReturn, Vehicle
from engine.planner import plan

PACK = load_pack('ay2026-27')
CATS = {  # category: (probability, low, high, signed)
    'salary': (.6, 100000, 8000000, False), 'employer_nps': (.15, 10000, 300000, False), 'professional_tax': (.2, 2400, 2500, False),
    'hra_received': (.15, 50000, 600000, False), 'rent_paid': (.15, 60000, 900000, False), 'hra_salary': (.15, 200000, 2000000, False),
    'freelance_receipts': (.3, 100000, 9000000, False), 'business_turnover': (.15, 500000, 35000000, False), 'business_cash_turnover': (.1, 0, 3000000, False),
    'fno_profit': (.15, -800000, 800000, True), 'intraday_profit': (.15, -100000, 100000, True),
    'savings_interest': (.5, 0, 200000, False), 'deposit_interest': (.3, 0, 800000, False), 'dividends': (.3, 0, 500000, False),
    'foreign_dividends': (.1, 0, 200000, False), 'stcg_111a': (.3, -300000, 900000, True), 'ltcg_112a': (.3, -300000, 1500000, True),
    'stcg_other': (.15, -50000, 300000, True), 'foreign_stcg': (.1, -50000, 200000, True), 'foreign_ltcg': (.1, -50000, 400000, True),
    'vda_profit': (.15, 0, 500000, False), 'winnings': (.08, 0, 1000000, False), 'family_pension': (.05, 0, 400000, False),
    'other_income': (.1, 0, 300000, False), 'agri_income': (.08, 0, 600000, False), 'rent_annual_value': (.15, 60000, 1200000, False), 'municipal_tax': (.08, 0, 20000, False),
    'let_interest': (.1, 0, 400000, False), 'self_interest': (.15, 0, 350000, False), '80c': (.3, 0, 250000, False), '80d_self': (.2, 0, 60000, False),
    'fno_turnover': (.12, 100000, 150000000, False), 'intraday_turnover': (.12, 10000, 5000000, False), 'trading_expenses': (.05, 0, 100000, False),
    'bf_business_loss': (.04, 0, 500000, False), 'bf_speculative_loss': (.03, 0, 100000, False), 'vehicle_profit_offered': (.03, 50000, 2000000, False),
    'tds': (.5, 0, 1500000, False), 'tcs': (.05, 0, 100000, False), 'bf_stcl': (.05, 0, 300000, False), 'bf_ltcl': (.05, 0, 300000, False),
}


def make(rng):
    entries = []
    for k, (p, lo, hi, signed) in CATS.items():
        if rng.random() < p:
            entries.append(Entry(category=k, amount=D(rng.randint(lo, hi)), evidence=Evidence(confirmed=True)))
    amounts = {e.category: e.amount for e in entries}
    for k in ('employer_nps', 'hra_received'):  # keep inside salary
        if k in amounts and amounts[k] > amounts.get('salary', 0):
            entries = [e for e in entries if e.category != k]
    if rng.random() < .4:
        entries.append(Entry(category='advance_tax', amount=D(rng.randint(1000, 300000)), date=date(2025, rng.choice([6, 9, 12, 3]), 14) if rng.random() < .5 else date(2026, 3, 10), evidence=Evidence(confirmed=True)))
    d = ReturnData(entries=entries)
    p = d.profile
    p.residency, p.residency_confirmed = rng.choice(['ROR'] * 6 + ['RNOR', 'NR']), True
    if rng.random() < .12:
        d.vehicles = [Vehicle(tons=D(rng.randint(30, 400)) / 10, months=rng.randint(1, 12), reg_no=f'MH12AB{i:04d}') for i in range(rng.randint(1, 12))]
    if rng.random() < .2:
        d.al = AssetsLiabilities(properties=[AlProperty(description='Flat', cost=D(rng.randint(0, 50000000)))], bank=D(rng.randint(0, 9000000)), liabilities=D(rng.randint(0, 9000000)), reviewed=rng.random() < .7)
    p.age = rng.choice(['under60', 'under60', 'senior', 'super_senior'])
    p.business_mode = rng.choice(['none', '44ada', 'actual']) if 'freelance_receipts' in amounts else 'none'
    p.eligible_profession_confirmed = p.business_expenses_reviewed = rng.random() < .8
    p.business_44ad_confirmed = rng.random() < .8
    p.employer_government = rng.random() < .2
    p.self_loan_eligible = rng.random() < .5
    p.hra_city = rng.choice(['Mumbai', 'Other', 'Bengaluru'])
    p.hra_same_period_confirmed = True; p.landlord_relationship = 'unrelated'
    p.audit, p.filing_required = 'no', 'yes'
    p.filing_date = date(2026, 7, 1) + timedelta(days=rng.randint(0, 200))
    p.return_kind = 'original' if p.filing_date <= date(2026, 8, 31) else 'belated'
    if rng.random() < .12:
        p.return_kind, p.filing_date = 'updated', date(2027, 1, 2) + timedelta(days=rng.randint(0, 1600))
        earlier = rng.random() < .6
        d.updated = UpdatedReturn(earlier_return='yes' if earlier else 'no', earlier_tax=D(rng.randint(0, 300000)) if earlier else D(0),
                                  earlier_tax_paid=D(rng.randint(0, 50000)) if earlier else D(0), refund_received=D(rng.randint(0, 30000)) if earlier else D(0),
                                  barred=rng.choice(['no', 'no', 'yes']), notice_148=rng.random() < .2, reviewed=True)
    p.income_complete = p.reconciliation_complete = True
    if rng.random() < .3 and p.return_kind == 'original':
        p.old_election_confirmed, p.old_election_reference = True, 'Chosen in the return (no business income)'
    if rng.random() < .1:
        d.guide.overseas_withholding = D(rng.randint(0, 50000)); d.guide.answers['form67'] = rng.choice(['yes', 'no'])
    if rng.random() < .15:
        b = date(2025, 4, 1) - timedelta(days=rng.randint(10, 9000)); s = date(2025, 4, 1) + timedelta(days=rng.randint(0, 360))
        d.sales.append(Sale(asset=rng.choice(['house', 'land', 'listed_equity', 'debt_fund', 'other_fund', 'other']), bought=b, sold=s,
                            sale_value=D(rng.randint(100000, 30000000)), cost=D(rng.randint(50000, 20000000)), expenses=D(rng.randint(0, 200000)),
                            fmv=D(rng.randint(50000, 20000000)) if rng.random() < .5 else None,
                            new_house=D(rng.randint(0, 5000000)) if rng.random() < .3 else D(0), bonds_54ec=D(rng.randint(0, 5000000)) if rng.random() < .2 else D(0)))
    sal = next((e.amount for e in d.entries if e.category == 'salary'), D(0))
    if sal > 200000 and rng.random() < .15:
        fy = rng.randint(2015, 2024)
        d.arrears.append(Arrear(fy0=fy, amount=D(rng.randint(10000, int(sal) // 2)), income=D(rng.randint(0, 3000000)),
                                regime='new' if fy >= 2020 and rng.random() < .5 else 'old', age=rng.choice(['under60', 'senior'])))
        d.guide.answers['form10e'] = rng.choice(['yes', 'no', 'unknown'])
    return d


def with_extra(d, cat, amt):
    c = d.model_copy(deep=True)
    c.entries.append(Entry(category=cat, amount=D(amt), evidence=Evidence(confirmed=True)))
    return c


def check(d, today):
    r = compute(d, PACK, today)
    pl = plan(d, r, PACK, today)
    problems = []
    for reg in ('new', 'old'):
        x = r['regimes'][reg]
        if D(x['annual_tax']) < 0 or D(x['total_income']) < 0:
            problems.append(f'{reg}: negative tax or income')
        t = {l['id']: l for l in x['trace']}
        if D(t['rebate']['amount']) > D(t['normal_tax']['amount']) + D(t['special_tax']['amount']):
            problems.append(f'{reg}: rebate above tax')
    reg = 'old' if r['comparison_choice'] == 'old' else 'new'
    rows = pl['statement']
    items = sum((x['amount'] for x in rows if x['section'] == 'income' and x['kind'] == 'item'), D(0))
    if abs(items - D(r['regimes'][reg]['total_income'])) > 10:
        problems.append(f'statement income {items} vs total {r["regimes"][reg]["total_income"]}')
    taxrows = [x for x in rows if x['section'] == 'tax']
    tax_sum = sum((x['amount'] for x in taxrows if x['kind'] in ('subtotal', 'item')), D(0))
    if abs(tax_sum - D(r['regimes'][reg]['annual_tax'])) > 2:
        problems.append(f'statement tax {tax_sum} vs {r["regimes"][reg]["annual_tax"]}')
    keys = [x['key'] for x in pl['portal_values']]
    if len(keys) != len(set(keys)):
        problems.append('duplicate portal keys')
    # monotonic in income
    base = D(r['regimes']['new']['annual_tax'])
    more = D(compute(with_extra(d, 'other_income', 10000), PACK, today)['regimes']['new']['annual_tax'])
    if more < base:
        problems.append(f'more income, less tax: {base} -> {more}')
    # TDS lowers the balance one for one (±10 rounding)
    b0 = D(r['regimes'][reg]['estimated_balance'])
    b1 = D(compute(with_extra(d, 'tds', 1000), PACK, today)['regimes'][reg]['estimated_balance'])
    if b1 > b0 - 990:
        problems.append(f'TDS +1000 moved balance only {b0} -> {b1}')
    # an 80C deduction never raises old-regime tax
    o0 = D(r['regimes']['old']['annual_tax'])
    o1 = D(compute(with_extra(d, '80c', 20000), PACK, today)['regimes']['old']['annual_tax'])
    if o1 > o0:
        problems.append(f'80C raised old tax {o0} -> {o1}')
    up = r.get('updated_return')
    if up:
        agg = max(D(0), D(up['tax']) + D(up['interest']))
        if D(up['additional']) < 0 or abs(D(up['additional']) - agg * D(up['rate'])) > 1:
            problems.append(f'ITR-U additional tax {up["additional"]} vs {agg} x {up["rate"]}')
    if d.profile.residency == 'NR' and any(D(l['amount']) for l in r['regimes']['new']['trace'] if l['id'] == 'rebate'):
        problems.append('NR got a rebate')
    return problems




def test_random_returns_keep_every_invariant():
    rng = random.Random(20261207)
    for i in range(40):
        d = make(rng)
        today = max(d.profile.filing_date, date(2026, 7, 1))
        assert check(d, today) == [], f'random return #{i}'
