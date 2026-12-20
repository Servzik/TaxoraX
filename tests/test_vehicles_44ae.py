"""Goods vehicles under the presumptive scheme (section 44AE) — worked by hand."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute
from engine.guided import GuidedUpdate, apply
from engine.models import Entry, Evidence, ReturnData, Vehicle
from engine.planner import plan

PACK = load_pack('ay2026-27')
T = date(2026, 7, 20)


def ret(vehicles, entries=None, answers=None):
    d = ReturnData(entries=[Entry(category=k, amount=D(str(v)), evidence=Evidence(confirmed=True)) for k, v in (entries or {}).items()],
                   vehicles=[Vehicle(**v) for v in vehicles])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.filing_required, p.return_kind, p.filing_date = 'yes', 'original', T
    d.guide.answers.update(answers or {})
    return d


def run(d):
    r = compute(d, PACK, T)
    return r, plan(d, r, PACK, T)


FIVE_TRUCKS = [{'reg_no': f'MH12AB000{i}', 'tons': '25', 'months': 12} for i in range(1, 6)]


def test_heavy_and_light_vehicles():
    # 16.2 t × ₹1,000 × 12 = 1,94,400; a 7.5 t tempo is not heavy: ₹7,500 × 8 months = 60,000
    r, _ = run(ret([{'tons': '16.2', 'months': 12}, {'tons': '7.5', 'months': 8}]))
    v = r['vehicles']
    assert [x['amount'] for x in v['rows']] == [D('194400'), D('60000')] and v['rows'][0]['heavy'] and not v['rows'][1]['heavy']
    assert v['deemed'] == D('254400') and r['regimes']['new']['total_income'] == D('254400')


def test_exactly_12_tons_is_not_heavy():
    r, _ = run(ret([{'tons': '12', 'months': 3}]))
    assert r['vehicles']['deemed'] == D('22500')                                   # ₹7,500 × 3, not ₹1,000 × 12 × 3


def test_five_trucks_tax_form_and_no_audit():
    r, p = run(ret(FIVE_TRUCKS))
    # 5 × 25 t × ₹1,000 × 12 = 15,00,000 → 20,000 + 40,000 + 45,000 = 1,05,000 + 4% cess
    assert r['regimes']['new']['total_income'] == D('1500000') and r['regimes']['new']['annual_tax'] == D('109200')
    assert r['form'] == 'ITR-4 candidate' and r['audit']['applies'] is False and r['audit']['books'] is False
    assert r['due_date'] == PACK['rules']['business_due']['value']
    assert len(r['regimes']['new']['instalments']) == 4                            # 44AE is not in the one-instalment rule
    line = next(x for x in p['statement'] if x['label'].startswith('Goods vehicles'))
    assert line['amount'] == D('1500000') and '5 goods vehicles' in line['note']
    rows = [x for x in p['portal_values'] if x['schedule'] == 'Schedule BP · 44AE']
    assert len(rows) == 6 and rows[0]['item'].startswith('Vehicle 1: MH12AB0001 · owned · 25 tons · 12 months') and rows[0]['amount'] == D('300000')
    assert rows[-1]['item'] == 'Presumptive income under 44AE (total)' and rows[-1]['amount'] == D('1500000')


def test_declaring_more_is_allowed():
    r, p = run(ret(FIVE_TRUCKS, {'vehicle_profit_offered': 1600000}))
    assert r['regimes']['new']['total_income'] == D('1600000') and r['audit']['applies'] is False
    assert 'declared above the 44AE amount' in next(x for x in p['statement'] if x['label'].startswith('Goods vehicles'))['note']


def test_declaring_less_needs_books_an_audit_and_itr3():
    r, _ = run(ret(FIVE_TRUCKS, {'vehicle_profit_offered': 1000000}))
    assert r['regimes']['new']['total_income'] == D('1000000')
    assert r['audit']['applies'] and '44AB(c)' in r['audit']['reasons'][0] and r['audit']['books']
    assert r['form'] == 'ITR-3' and r['due_date'] == PACK['rules']['audit_due']['value']


def test_more_than_ten_vehicles_is_blocked():
    r, _ = run(ret([{'tons': '8', 'months': 12}] * 11))
    assert any('up to 10 goods vehicles' in b for b in r['blockers']) and r['form'] == 'ITR-3'


def test_profit_without_vehicles_is_blocked():
    r, _ = run(ret([], {'vehicle_profit_offered': 200000}))
    assert any('no vehicles' in b for b in r['blockers'])


def test_vehicles_with_salary_and_a_shop():
    d = ret([{'tons': '7', 'months': 12}], {'salary': 600000, 'business_turnover': 2000000, 'business_cash_turnover': 0})
    d.profile.business_44ad_confirmed = True
    r, _ = run(d)
    # salary 6,00,000 − 75,000 + 44AD 6% of 20,00,000 = 1,20,000 + 44AE 90,000 = 7,35,000
    assert r['regimes']['new']['total_income'] == D('735000') and r['form'] == 'ITR-4 candidate'


def test_bad_vehicle_rows_are_refused():
    for bad in ({'tons': '0', 'months': 12}, {'tons': '20', 'months': 13}, {'tons': '20', 'months': 0}, {'tons': '20', 'months': 5, 'reg_no': 'MH12<script>'}):
        with pytest.raises(ValueError):
            Vehicle(**bad)


# ------------------------------------------------------------------ guided flow

def step(data, name, values=None, answers=None, **kw):
    return apply(GuidedUpdate(data=data, step=name, values=values or {}, answers=answers or {}, **kw))


def test_vehicles_only_business_needs_no_turnover_but_needs_a_vehicle():
    d = step(ReturnData(), 'sources', sources=['business'], answers={'residency': 'ROR'})
    d = step(d, 'business', answers={'biz_kind': 'vehicles'})
    assert 'business' not in d.guide.completed                                     # no vehicle yet
    d.vehicles = [Vehicle(tons='20', months=12)]
    d = step(d, 'business', answers={'biz_kind': 'vehicles'})
    assert 'business' in d.guide.completed


def test_switching_kind_does_not_lose_data_silently():
    d = step(ReturnData(), 'sources', sources=['business'], answers={'residency': 'ROR'})
    d = step(d, 'business', values={'business_turnover': '500000'}, answers={'biz_kind': 'shop', 'ad_eligible': 'yes'})
    with pytest.raises(ValueError, match='Shop or trade sales are still entered'):
        step(d, 'business', answers={'biz_kind': 'vehicles'})
    d.vehicles = [Vehicle(tons='20', months=12)]
    with pytest.raises(ValueError, match='goods vehicles entered'):
        step(d, 'business', answers={'biz_kind': 'shop'})
    assert 'business' in step(d, 'business', answers={'biz_kind': 'both', 'ad_eligible': 'yes'}).guide.completed


def test_vehicles_are_set_aside_with_the_business_source_and_come_back():
    d = step(ReturnData(), 'sources', sources=['business', 'salary'], answers={'residency': 'ROR'})
    d.vehicles = [Vehicle(tons='20', months=12)]
    d = step(d, 'sources', sources=['salary'], answers={'residency': 'ROR'})
    assert d.vehicles == [] and len(d.guide.parked['business'].vehicles) == 1
    assert compute(d, PACK, T).get('vehicles') is None
    d = step(d, 'sources', sources=['salary', 'business'], answers={'residency': 'ROR'})
    assert len(d.vehicles) == 1 and 'business' not in d.guide.parked
