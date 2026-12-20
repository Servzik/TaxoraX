"""Schedule AL (assets and liabilities) above ₹1 crore of total income."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute
from engine.models import AlProperty, AssetsLiabilities, Entry, Evidence, ReturnData
from engine.planner import plan

PACK = load_pack('ay2026-27')
T = date(2026, 7, 20)


def ret(salary, **profile):
    d = ReturnData(entries=[Entry(category='salary', amount=D(salary), evidence=Evidence(confirmed=True))])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.filing_required, p.return_kind, p.filing_date = 'yes', 'original', T
    for k, v in profile.items():
        setattr(p, k, v)
    return d


def al_todo(r):
    return [b for b in r['actions'] if 'Schedule AL' in b]


def test_needed_only_above_one_crore():
    r = compute(ret('9000000'), PACK, T)
    assert not r['schedule_al']['needed'] and not al_todo(r)
    r = compute(ret('10075010'), PACK, T)                       # 1,00,00,010 after the standard deduction (income is rounded to ₹10)
    assert r['schedule_al']['needed'] and al_todo(r) and '31 March 2026' in al_todo(r)[0]
    r = compute(ret('10075000'), PACK, T)                       # exactly 1 crore: not "exceeds"
    assert not r['schedule_al']['needed']


def test_filled_schedule_clears_the_to_do_and_lists_portal_rows():
    d = ret('15000000')
    d.al = AssetsLiabilities(properties=[AlProperty(description='Flat, Pune', address='12 MG Road, Pune, Maharashtra', pin='411001', cost=D('8500000'))],
                             bank=D('1200000'), shares=D('3000000'), jewellery=D('400000'), liabilities=D('5000000'), reviewed=True)
    r = compute(d, PACK, T)
    assert not al_todo(r) and r['schedule_al']['assets'] == D('13100000') and r['schedule_al']['liabilities'] == D('5000000')
    rows = {x['item']: x for x in plan(d, r, PACK, T)['portal_values'] if x['schedule'].startswith('Schedule AL')}
    assert rows['Land or building 1: Flat, Pune']['amount'] == D('8500000') and '411001' in rows['Land or building 1: Flat, Pune']['note']
    assert rows['Bank balances, including all deposits']['amount'] == D('1200000')
    assert rows['Liabilities in relation to these assets']['amount'] == D('5000000')
    assert 'Cash in hand' not in rows                                       # zero rows are left out


def test_not_filled_shows_a_reminder_row():
    d = ret('15000000')
    r = compute(d, PACK, T)
    rows = [x for x in plan(d, r, PACK, T)['portal_values'] if x['schedule'] == 'Schedule AL']
    assert rows and rows[0]['text'] == 'Not filled yet'


def test_non_resident_is_told_only_indian_assets():
    d = ret('15000000', residency='NR')
    assert any('only assets in India' in b for b in compute(d, PACK, T)['blockers'])


def test_bad_rows_are_refused():
    with pytest.raises(ValueError):
        AlProperty(description='Flat', pin='4110', cost=D('1'))
    with pytest.raises(ValueError):
        AlProperty(description='', cost=D('1'))
    with pytest.raises(ValueError):
        AssetsLiabilities(bank=D('-1'))
