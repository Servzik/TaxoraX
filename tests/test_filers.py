"""Typical Indian filers, end to end, with every figure worked by hand (synthetic numbers, AY 2026-27 rules)."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute
from engine.guided import GuidedUpdate, apply
from engine.models import Entry, Evidence, ReturnData
from engine.planner import plan

PACK = load_pack('ay2026-27')
T = date(2026, 7, 20)


def ret(entries, **profile):
    d = ReturnData(entries=[Entry(category=k, amount=D(str(v)), evidence=Evidence(confirmed=True)) for k, v in entries.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.audit, p.filing_required, p.return_kind, p.filing_date = 'no', 'yes', 'original', T
    for k, v in profile.items():
        setattr(p, k, v)
    return d


def run(d, today=T):
    r = compute(d, PACK, today)
    return r, plan(d, r, PACK, today)


def tax(r, regime='new'):
    return r['regimes'][regime]['annual_tax']


def statement_adds_up(p, r):
    rows = p['statement']
    items = sum((x['amount'] for x in rows if x['section'] == 'income' and x['kind'] == 'item'), D(0))
    assert abs(items - D(r['regimes']['new']['total_income'])) <= 10, (items, r['regimes']['new']['total_income'])


# ------------------------------------------------------------------ salaried

def test_central_government_employee_with_14_percent_nps():
    r, _ = run(ret({'salary': 1500000, 'employer_nps': 100800, 'nps_salary': 720000}, employer_government=True))
    # new: 15,00,000 − 75,000 − 1,00,800 = 13,24,200 → 20,000 + 40,000 + 18,630 = 78,630 + 4% = 81,775
    assert r['regimes']['new']['total_income'] == D('1324200') and tax(r) == D('81775')
    # old: 15,00,000 − 50,000 − 1,00,800 (14% for government) = 13,49,200 → 12,500 + 1,00,000 + 1,04,760 = 2,17,260 + 4% = 2,25,950
    assert tax(r, 'old') == D('225950')


def test_it_engineer_salary_from_form16_not_ctc():
    r, _ = run(ret({'salary': 2798300, 'tds': 400000}))
    # 27,98,300 − 75,000 = 27,23,300 → 3,00,000 up to 24L + 30% of 3,23,300 (96,990) = 3,96,990 + 4% = 4,12,870
    assert tax(r) == D('412870') and r['form'] == 'ITR-1 candidate'


def test_senior_pensioner_with_deposits_pays_nothing_new_regime():
    r, _ = run(ret({'salary': 700000, 'deposit_interest': 300000, 'savings_interest': 20000}, age='senior'))
    assert tax(r) == 0
    # old: 6,50,000 + 3,20,000 − 50,000 (80TTB) = 9,20,000 → 10,000 + 84,000 = 94,000 + 4% = 97,760
    assert tax(r, 'old') == D('97760')


# ------------------------------------------------------------------ small business (44AD)

def kirana(cash=1000000, turnover=25000000, confirmed=True, **extra):
    return ret({'business_turnover': turnover, 'business_cash_turnover': cash, **extra}, business_44ad_confirmed=confirmed)


def test_kirana_shop_on_44ad():
    r, p = run(kirana())
    # 6% of 2.40 crore digital (14,40,000) + 8% of 10 lakh cash (80,000) = 15,20,000
    assert r['regimes']['new']['total_income'] == D('1520000')
    # 20,000 + 40,000 + 15% of 3,20,000 (48,000) = 1,08,000 + 4% = 1,12,320
    assert tax(r) == D('112320') and r['form'] == 'ITR-4 candidate' and not r['actions']
    assert r['due_date'] == PACK['rules']['business_due']['value']
    assert [i['due'][5:] for i in r['regimes']['new']['instalments']] == ['03-15']      # one instalment, 15 March
    ideas = {i['id']: i for i in p['savings']}
    # all digital: 15,00,000 → 1,05,000 + 4,200 = 1,09,200, i.e. 3,120 less
    assert ideas['digital_sales']['saving'] == D('3120')
    statement_adds_up(p, r)
    assert any(x['label'].startswith('Shop / business income') and '8% of cash sales' in x['note'] for x in p['statement'])


def test_44ad_limits_and_eligibility():
    r, _ = run(kirana(cash=2000000))                 # 8% cash → limit stays 2 crore
    assert any('above the 44AD limit' in a for a in r['actions'])
    r, _ = run(kirana(cash=1000000, turnover=29000000))   # cash 3.4% → 3 crore limit
    assert not any('44AD limit' in a for a in r['actions'])
    r, _ = run(kirana(confirmed=False))
    assert any('eligible for the 44AD' in a for a in r['actions'])
    r, _ = run(kirana(cash=26000000))
    assert any('cannot be more than the total turnover' in a for a in r['actions'])


def test_declaring_more_than_the_44ad_minimum():
    r, _ = run(kirana(business_profit_offered=1800000))
    assert r['regimes']['new']['total_income'] == D('1800000')


def test_44ad_through_the_interview():
    d = apply(GuidedUpdate(data=ReturnData(), step='sources', answers={'residency': 'ROR'}, sources=['business']))
    d = apply(GuidedUpdate(data=d, step='business', values={'business_turnover': '5000000', 'business_cash_turnover': '500000'}, answers={'ad_eligible': 'yes'}))
    assert 'business' in d.guide.completed and d.profile.business_44ad_confirmed
    with pytest.raises(ValueError, match='Form 10-IEA'):
        apply(GuidedUpdate(data=d, step='finish', answers={'regime': 'old'}))


# ------------------------------------------------------------------ traders and losses

def test_professional_with_fno_loss_sets_it_off_inside_business():
    r, p = run(ret({'freelance_receipts': 4000000, 'fno_profit': -300000}, business_mode='44ada', eligible_profession_confirmed=True))
    # 50% of 40L = 20,00,000 − 3,00,000 F&O loss = 17,00,000 → 1,40,000 + 4% = 1,45,600
    assert r['regimes']['new']['total_income'] == D('1700000') and tax(r) == D('145600')
    assert r['business_losses']['carried_forward'] == 0 and r['form'] == 'ITR-3'
    statement_adds_up(p, r)


def test_salaried_fno_loss_reduces_interest_never_salary():
    r, p = run(ret({'salary': 1200000, 'fno_profit': -200000, 'savings_interest': 100000}))
    # salary 11,25,000 untouched; 1,00,000 of the loss wipes the interest; 1,00,000 carries forward
    assert r['regimes']['new']['total_income'] == D('1125000') and tax(r) == 0
    assert r['business_losses']['carried_forward'] == D('100000')
    statement_adds_up(p, r)
    assert any(x['label'] == 'Business losses carried forward' and '8 years' in x['note'] for x in p['statement'])


def test_intraday_loss_only_against_intraday_profit():
    r, p = run(ret({'salary': 2000000, 'intraday_profit': -50000, 'fno_profit': 100000}))
    # F&O 1,00,000 stays taxable: 19,25,000 + 1,00,000 = 20,25,000 → 2,00,000 + 25% of 25,000 = 2,06,250 + 4% = 2,14,500
    assert tax(r) == D('214500') and r['business_losses']['speculative_carried_forward'] == D('50000')
    statement_adds_up(p, r)
    r, _ = run(ret({'salary': 900000, 'intraday_profit': 50000, 'fno_profit': -100000}))
    # an F&O loss may absorb intraday profit: 50,000 of loss left to carry forward, nothing added to income
    assert r['business_losses']['carried_forward'] == D('50000') and r['business_losses']['speculative_carried_forward'] == 0
    assert r['regimes']['new']['total_income'] == D('825000')


def test_late_return_loses_the_carry_forward_warning():
    d = ret({'salary': 900000, 'fno_profit': -100000}, filing_date=date(2026, 10, 10), return_kind='belated')
    r = compute(d, PACK, date(2026, 10, 10))
    assert any('section 80' in w for w in r['warnings'])
