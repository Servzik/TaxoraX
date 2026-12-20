"""Help that says where each number is, a statement that adds up, and plain advice on Form 67."""
from datetime import date
from decimal import Decimal as D

from api.rules import load_pack
from engine.compute import compute
from engine.guided import GROUPS, GuidedUpdate, apply, describe
from engine.models import Entry, Evidence, ReturnData
from engine.planner import plan

PACK = load_pack('ay2026-27')
TODAY = date(2026, 7, 20)


def entry(category, amount):
    return Entry(category=category, amount=D(amount), evidence=Evidence(confirmed=True))


def freelancer_with_investments(**answers):
    """44ADA professional with equity losses, US shares, crypto and dividends (synthetic)."""
    d = ReturnData(entries=[entry(k, v) for k, v in {
        'freelance_receipts': '1600000', 'stcg_111a': '-9000', 'ltcg_112a': '-12000', 'dividends': '6000',
        'foreign_stcg': '2500', 'foreign_ltcg': '1000', 'foreign_dividends': '3000', 'savings_interest': '4000',
        'vda_profit': '3000', 'intraday_profit': '500'}.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.business_mode, p.eligible_profession_confirmed = 'ROR', True, '44ada', True
    p.filing_date, p.return_kind, p.audit, p.filing_required = date(2026, 7, 13), 'original', 'no', 'yes'
    d.guide.overseas_withholding = D('750')
    d.guide.answers.update({'withholding': 'yes', **answers})
    return d


def run(d):
    r = compute(d, PACK, TODAY)
    return r, plan(d, r, PACK, TODAY)


def test_every_investment_and_tax_paid_amount_says_where_to_find_it():
    w = describe(ReturnData())['where']
    for step in ('india', 'trading', 'foreign', 'interest', 'payments'):
        for key in GROUPS[step]:
            if key in ('other_interest', 'tcs'):
                continue
            assert key in w, key
    for key, g in w.items():
        assert g['entries'], key
        for e in g['entries']:
            assert e['where'] and e['look'] and '{fy}' not in e['where'] + e['look'], (key, e['platform'])
    groww = next(e for e in w['stcg_111a']['entries'] if e['platform'] == 'groww')
    assert 'Short Term P&L' in groww['look'] and 'FY 2025-26' in groww['where']
    indmoney = next(e for e in w['foreign_dividends']['entries'] if e['platform'] == 'indmoney')
    assert 'US Stocks' in indmoney['look'] and 'as it is' in indmoney['look']


def test_statement_adds_up_to_the_balance():
    for d in (freelancer_with_investments(form67='no'), freelancer_with_investments(form67='yes')):
        r, p = run(d)
        rows = p['statement']
        res = r['regimes']['new']
        income = sum((x['amount'] for x in rows if x['section'] == 'income' and x['kind'] == 'item'), D(0))
        total = next(x for x in rows if x['label'] == 'Total income')
        assert abs(income - D(total['amount'])) <= 10 and total['amount'] == res['total_income']
        tax = [x for x in rows if x['section'] == 'tax']
        bands = sum((x['amount'] for x in tax if x['kind'] == 'band'), D(0))
        slab = next(x for x in tax if x['kind'] == 'subtotal')
        assert abs(bands - slab['amount']) <= 1
        parts = sum((x['amount'] for x in tax if x['kind'] in ('subtotal', 'item')), D(0))
        assert parts == next(x for x in tax if x['label'] == 'Tax for the year')['amount'] == res['annual_tax'] == D('936')
        credits = sum((x['amount'] for x in rows if x['section'] == 'credits' and x['kind'] == 'item'), D(0))
        assert abs(D(res['annual_tax']) + credits - abs(D(res['estimated_balance']))) <= 5
        assert rows[-1]['amount'] == abs(D(res['estimated_balance']))


def test_form67_advice_is_honest_about_what_it_is_worth():
    _, p = run(freelancer_with_investments(form67='no'))
    f = p['ftc']
    assert f['credit'] < 100 and not f['worth_it'] and 'Skipping Form 67 is fine' in f['advice']
    assert not any(i['id'] == 'ftc' for i in p['savings'])                          # a ₹4 credit is not a saving idea
    big = ReturnData(entries=[entry('salary', '3000000'), entry('foreign_dividends', '200000')])
    big.profile.residency, big.profile.residency_confirmed = 'ROR', True
    big.guide.overseas_withholding = D('50000')
    big.guide.answers['withholding'] = 'yes'
    _, p = run(big)
    # capped at the Indian tax on that income: ₹2L × average rate (~17.2%) ≈ ₹34,445, below the ₹50,000 withheld
    assert p['ftc']['worth_it'] and D('34000') < p['ftc']['credit'] < D('50000')


def test_crypto_tds_reminder_only_when_tds_is_missing():
    _, p = run(freelancer_with_investments())
    assert any(i['id'] == 'crypto_tds' for i in p['savings'])
    d = freelancer_with_investments()
    d.entries.append(entry('tds', '400'))
    _, p = run(d)
    assert not any(i['id'] == 'crypto_tds' for i in p['savings'])


def test_copying_the_brokers_schedule_fa_sheet_completes_holdings():
    d = apply(GuidedUpdate(data=ReturnData(), step='sources', answers={'residency': 'ROR'}, sources=['foreign']))
    d = apply(GuidedUpdate(data=d, step='assets', answers={'holdings_2025': 'yes', 'assets_reviewed': 'unknown'}))
    assert 'assets' not in d.guide.completed
    d = apply(GuidedUpdate(data=d, step='assets', answers={'holdings_2025': 'yes', 'assets_reviewed': 'broker'}))
    assert 'assets' in d.guide.completed
    r = compute(d, PACK, TODAY)
    assert not any('Schedule FA' in b for b in r['blockers'])
