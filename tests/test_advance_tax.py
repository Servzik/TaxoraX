"""Advance-tax plan for a year whose instalment dates are still running (synthetic figures)."""
from datetime import date
from decimal import Decimal as D

from api.rules import load_pack
from engine.compute import compute
from engine.models import Entry, Evidence, ReturnData
from engine.planner import advance_tax, plan

TY = load_pack('ty2026-27')
TODAY = date(2026, 12, 6)


def entry(category, amount, day=None):
    return Entry(category=category, amount=D(amount), date=day, evidence=Evidence(confirmed=True))


def ret(*entries, period='ty2026-27', **profile):
    d = ReturnData(entries=list(entries))
    d.profile.period, d.profile.residency, d.profile.residency_confirmed = period, 'ROR', True
    for k, v in profile.items():
        setattr(d.profile, k, v)
    return d


def run(d, pack=TY, today=TODAY):
    return advance_tax(d, compute(d, pack, today), pack, today)


def salaried(*extra, **profile):
    # 30L salary, new regime: tax 4,57,500 + cess 18,300 = 4,75,800; TDS 2,75,800 leaves 2,00,000.
    return ret(entry('salary', '3000000'), entry('tds', '275800'), *extra, **profile)


def test_instalments_targets_payments_and_interest():
    a = run(salaried(entry('advance_tax', '50000', date(2026, 6, 10))))
    assert a['needed'] and a['assessed'] == D('200000') and a['paid_total'] == D('50000')
    rows = {r['due']: r for r in a['instalments']}
    assert rows['2026-06-15']['status'] == 'done'                                   # 15% = 30,000, paid 50,000
    sep = rows['2026-09-15']
    assert sep['status'] == 'missed' and sep['target'] == D('90000') and sep['interest'] == D('1200')   # 40,000 × 1% × 3
    dec = rows['2026-12-15']
    assert dec is a['next'] and dec['pay'] == D('100000') and dec['interest'] == D('3000') and dec['days_left'] == 9
    mar = rows['2027-03-15']
    assert mar['status'] == 'later' and mar['pay'] == D('150000') and mar['interest'] == D('1500')
    assert a['missed_interest'] == D('1200')
    assert a['months_234b'] == 4 and a['interest_234b'] == D('6000')               # April–July on 1,50,000
    assert a['provisional']                                                          # Tax year 2026-27 rules not yet approved


def test_paid_up_means_nothing_due_now():
    a = run(salaried(entry('advance_tax', '30000', date(2026, 6, 10)), entry('advance_tax', '120000', date(2026, 9, 12))))
    assert a['next']['due'] == '2027-03-15' and a['next']['pay'] == D('50000')
    assert a['missed_interest'] == 0 and a['interest_234b'] == D('2000')           # 50,000 × 1% × 4 if never paid
    assert [r['status'] for r in a['instalments']] == ['done', 'done', 'done', 'next']


def test_presumptive_professional_pays_once_by_15_march():
    d = ret(entry('freelance_receipts', '4000000'), business_mode='44ada', eligible_profession_confirmed=True)
    a = run(d)
    assert a['presumptive'] and len(a['instalments']) == 1 and a['next']['due'] == '2027-03-15'
    assert a['next']['pay'] == a['assessed'] and any('one instalment' in n for n in a['notes'])


def test_no_advance_tax_for_small_balances_or_seniors():
    small = run(ret(entry('salary', '1300000'), entry('tds', '70000')))
    assert small['needed'] is False and 'below' in small['reason']
    senior = run(salaried(age='senior'))
    assert senior['needed'] is False and 'senior' in senior['reason']


def test_only_while_the_instalment_dates_are_running():
    ay = load_pack('ay2026-27')
    d = salaried(period='ay2026-27')
    assert run(d, ay, TODAY) is None                                                  # FY 2025-26 ended in March
    assert run(salaried(), TY, date(2027, 3, 16)) is None
    assert plan(salaried(), compute(salaried(), TY, TODAY), TY, TODAY)['advance']['needed']
