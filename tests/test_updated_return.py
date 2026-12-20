"""Updated return, ITR-U (sections 139(8A) and 140B as amended to 2026) — worked by hand."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute
from engine.models import Entry, Evidence, ReturnData, UpdatedReturn
from engine.planner import plan

PACK = load_pack('ay2026-27')
FILE = date(2027, 6, 15)          # within 12 months after the assessment year ends (31 March 2027): 25%


def ret(entries, filed=FILE, **updated):
    d = ReturnData(entries=[Entry(category=k, amount=D(str(v)), evidence=Evidence(confirmed=True)) for k, v in entries.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.filing_required, p.return_kind, p.filing_date = 'yes', 'updated', filed
    d.updated = UpdatedReturn(**{'earlier_return': 'no', 'barred': 'no', 'reviewed': True, **updated})
    return d


def run(d):
    return compute(d, PACK, min(d.profile.filing_date, date(2027, 1, 31)))


def trace(r, key):
    return next(x for x in r['regimes']['new']['trace'] if x['id'] == key)['amount']


def test_never_filed_tax_interest_fee_and_25_percent():
    # Salary 15,00,000 → 14,25,000 → 20,000 + 40,000 + 33,750 = 93,750 + cess = 97,500; TDS 70,000 leaves 27,500
    r = run(ret({'salary': 1500000, 'tds': 70000}))
    up = r['updated_return']
    assert up['tax'] == D('27500') and up['rate'] == D('0.25') and up['fee'] == D('5000')
    assert trace(r, 'interest_234a') == D('3025')          # 1% × 11 months (Aug 2026 – Jun 2027)
    assert trace(r, 'interest_234b') == D('4125')          # 1% × 15 months (Apr 2026 – Jun 2027)
    interest = trace(r, 'interest_234a') + trace(r, 'interest_234b') + trace(r, 'interest_234c')
    assert up['interest'] == interest
    assert up['additional'] == ((D('27500') + interest) * D('0.25')).quantize(D('1'))
    total = D('27500') + interest + D('5000') + up['additional']
    assert abs(up['payable'] - total) <= 5 and r['regimes']['new']['estimated_balance'] == up['payable']
    assert not any('updated return' in b.lower() and 'only be filed after' in b for b in r['blockers'])


def test_earlier_return_adds_missed_income_and_the_refund_back():
    # Earlier return: salary only, tax 97,500, TDS 1,07,500 → refund 10,000 received.
    # Updated: + 3,00,000 interest → 17,25,000 → 1,45,000 + cess = 1,50,800; 1,50,800 − 1,07,500 + 10,000 = 53,300
    d = ret({'salary': 1500000, 'deposit_interest': 300000, 'tds': 107500}, earlier_return='yes', earlier_tax=D('97500'), refund_received=D('10000'))
    up = run(d)['updated_return']
    assert up['tax'] == D('53300') and up['fee'] == 0 and up['refund_added'] == D('10000')
    ia, ib = D('53300') * D('0.11'), D('53300') * D('0.15')        # 234A 11 months, 234B 15 months on the extra tax
    assert ia + ib <= up['interest'] <= ia + ib + D('3000')        # plus 234C on the updated income
    assert up['additional'] == ((up['tax'] + up['interest']) * D('0.25')).quantize(D('1'))


@pytest.mark.parametrize('filed,rate', [(date(2028, 3, 31), '0.25'), (date(2028, 6, 1), '0.50'), (date(2029, 5, 1), '0.60'), (date(2031, 3, 31), '0.70')])
def test_rate_by_months_after_the_assessment_year(filed, rate):
    assert run(ret({'salary': 1500000, 'tds': 70000}, filed))['updated_return']['rate'] == D(rate)


def test_after_48_months_it_is_too_late():
    r = run(ret({'salary': 1500000, 'tds': 70000}, date(2031, 4, 1)))
    assert any('48 months' in b for b in r['actions'])


def test_section_148_notice_adds_ten_percent():
    assert run(ret({'salary': 1500000, 'tds': 70000}, notice_148=True))['updated_return']['rate'] == D('0.35')


def test_too_early_while_belated_or_revised_window_is_open():
    r = run(ret({'salary': 1500000, 'tds': 70000}, date(2026, 12, 15)))
    assert any('only be filed after 31 December 2026' in b for b in r['actions'])
    r = run(ret({'salary': 1500000, 'tds': 70000}, date(2027, 2, 1), earlier_return='yes', earlier_tax=D('90000')))
    assert any('only be filed after 31 March 2027' in b and 'revised' in b for b in r['actions'])


def test_it_cannot_lower_tax_or_create_a_refund():
    r = run(ret({'salary': 1500000, 'tds': 120000}))
    assert any('must increase your tax' in b for b in r['actions'])
    r = run(ret({'salary': 1500000, 'tds': 70000}, earlier_return='yes', earlier_tax=D('120000')))
    assert any('cannot reduce the tax' in b for b in r['actions'])


def test_eligibility_bars():
    r = run(ret({'salary': 1500000, 'tds': 70000}, barred='yes'))
    assert any('cannot be filed once a search' in b for b in r['actions'])
    r = run(ret({'salary': 1500000, 'tds': 70000}, barred='yes', notice_148=True))   # Finance Act 2026: allowed after a 148 notice
    assert not any('cannot be filed once a search' in b for b in r['actions'])
    r = run(ret({'salary': 1500000, 'tds': 70000}, already_updated=True))
    assert any('Only one updated return' in b for b in r['actions'])
    d = ret({'salary': 1500000, 'tds': 70000}); d.updated.reviewed = False
    assert any('Fill the updated-return (ITR-U) details' in b for b in run(d)['actions'])


def test_portal_rows_and_filing_step():
    d = ret({'salary': 1500000, 'tds': 70000})
    r = run(d)
    p = plan(d, r, PACK, date(2027, 1, 31))
    rows = {x['item']: x for x in p['portal_values'] if x['schedule'] == 'Part B-ATI'}
    assert rows['Return filed earlier for this year?']['text'] == 'No'
    assert rows['Additional income-tax (section 140B, 25%)']['amount'] == r['updated_return']['additional']
    assert any(s['id'] == 'itru' for s in p['filing_steps'])
