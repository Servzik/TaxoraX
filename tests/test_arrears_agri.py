"""Salary arrears relief (section 89, Rule 21A) and agricultural income (partial integration), worked by hand."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute, history_tax
from engine.guided import GuidedUpdate, apply, describe
from engine.models import Arrear, Entry, Evidence, ReturnData
from engine.planner import plan

PACK = load_pack('ay2026-27')
T = date(2026, 7, 20)
HIST = PACK['rules']['arrears_history']['value']


def ret(entries, arrears=(), form10e='yes', **profile):
    d = ReturnData(entries=[Entry(category=k, amount=D(str(v)), evidence=Evidence(confirmed=True)) for k, v in entries.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.audit, p.filing_required, p.return_kind, p.filing_date = 'no', 'yes', 'original', T
    for k, v in profile.items():
        setattr(p, k, v)
    d.arrears = [Arrear(**x) for x in arrears]
    if form10e:
        d.guide.answers['form10e'] = form10e
    return d


def run(d):
    r = compute(d, PACK, T)
    return r, plan(d, r, PACK, T)


# ------------------------------------------------------------------ earlier years' tax

@pytest.mark.parametrize('fy,income,regime,age,tax', [
    (2023, 900000, 'new', 'under60', 46800),      # 15,000 + 30,000; above 7 lakh, no rebate; + 4%
    (2023, 1100000, 'new', 'under60', 78000),     # + 30,000 at 15%
    (2023, 720000, 'new', 'under60', 20800),      # 7,20,000: slab tax 27,000 capped at the 20,000 above 7 lakh (marginal relief); + 4%
    (2018, 350000, 'old', 'under60', 2600),       # 5,000 − 2,500 rebate (≤ 3.5 lakh in FY 2018-19) + 4%
    (2015, 600000, 'old', 'under60', 46350),      # 25,000 (10% band) + 20,000 = 45,000 + 3% cess
    (2020, 600000, 'new', 'under60', 23400),      # 12,500 + 10,000 (2.5-lakh steps) = 22,500 + 4%
    (2019, 450000, 'old', 'senior', 0),           # 7,500 for a senior, fully rebated
])
def test_history_tax(fy, income, regime, age, tax):
    assert history_tax(HIST[str(fy)], D(income), regime, age) == D(tax)


# ------------------------------------------------------------------ relief

def test_da_arrears_relief_for_one_year():
    d = ret({'salary': 1475000}, [{'fy0': 2023, 'amount': 200000, 'income': 900000, 'regime': 'new'}])
    r, p = run(d)
    n = r['regimes']['new']
    # this year: 14,00,000 → 93,600; without arrears 12,00,000 → 0. FY 2023-24: 78,000 − 46,800 = 31,200.
    assert n['annual_tax'] == D('93600') and n['relief_89'] == D('62400')
    assert r['relief_89']['years'][0]['extra'] == D('31200') and not any('10E' in a for a in r['actions'])
    rows = {x['label']: x for x in p['statement']}
    assert rows['Less: relief for salary arrears (section 89)']['amount'] == D('-62400')
    assert any(s['id'] == 'form10e' for s in p['filing_steps'])
    assert next(x for x in p['portal_values'] if x['item'] == 'Relief u/s 89 (salary arrears)')['amount'] == D('62400')


def test_relief_across_two_years_and_none_when_earlier_years_were_dearer():
    d = ret({'salary': 1675000}, [{'fy0': 2018, 'amount': 150000, 'income': 200000, 'regime': 'old'}])
    r, _ = run(d)
    # this year 16,00,000 → 1,24,800; without 15,25,000 → 1,01,400: extra 23,400. FY 2018-19: 2,600. Relief 20,800.
    assert r['regimes']['new']['relief_89'] == D('20800')
    d = ret({'salary': 1675000}, [{'fy0': 2018, 'amount': 150000, 'income': 600000, 'regime': 'old'}])
    r, _ = run(d)
    # FY 2018-19 extra 65,000 − 33,800 = 31,200 > 23,400: no relief
    assert r['regimes']['new']['relief_89'] == 0


def test_form10e_decides_whether_relief_is_claimed():
    arrears = [{'fy0': 2023, 'amount': 200000, 'income': 900000, 'regime': 'new'}]
    r, _ = run(ret({'salary': 1475000}, arrears, form10e='unknown'))
    assert r['regimes']['new']['relief_89'] == 0 and any('₹62,400' in a and 'Form 10E' in a for a in r['actions'])
    r, p = run(ret({'salary': 1475000}, arrears, form10e='no'))
    assert r['regimes']['new']['relief_89'] == 0 and not any('Form 10E' in a for a in r['actions'])
    assert 'Not claimed' in next(x for x in p['statement'] if 'section 89' in x['label'])['note']


def test_arrears_that_cannot_be_worked_out():
    r, _ = run(ret({'salary': 1000000}, [{'fy0': 2012, 'amount': 100000, 'income': 500000}]))
    assert any('not in the rules' in a for a in r['actions'])
    r, _ = run(ret({'salary': 1000000}, [{'fy0': 2019, 'amount': 100000, 'income': 500000, 'regime': 'new'}]))
    assert any('not in the rules' in a for a in r['actions'])            # no new regime before FY 2020-21
    r, _ = run(ret({'salary': 100000}, [{'fy0': 2023, 'amount': 200000, 'income': 500000}]))
    assert any('more than your salary' in a for a in r['actions'])
    r, _ = run(ret({'salary': 1000000}, [{'fy0': 2025, 'amount': 100000, 'income': 500000}]))
    assert any('not arrears of an earlier year' in a for a in r['actions'])


def test_arrears_in_the_interview():
    d = apply(GuidedUpdate(data=ReturnData(), step='sources', answers={'residency': 'ROR'}, sources=['salary']))
    d = apply(GuidedUpdate(data=d, step='salary', values={'salary': '1475000'}, answers={'arrears': 'yes'}))
    assert 'salary' not in d.guide.completed                           # yes, but no years entered yet
    d.arrears = [Arrear(fy0=2023, amount=D(200000), income=D(900000), regime='new')]
    d = apply(GuidedUpdate(data=d, step='salary', values={'salary': '1475000'}, answers={'arrears': 'yes', 'form10e': 'yes'}))
    assert 'salary' in d.guide.completed
    with pytest.raises(ValueError, match='Remove those rows'):
        apply(GuidedUpdate(data=d, step='salary', answers={'arrears': 'no'}))
    d = apply(GuidedUpdate(data=d, step='sources', answers={'residency': 'ROR'}, sources=['interest']))
    assert d.arrears == [] and len(d.guide.parked['salary'].arrears) == 1   # set aside with the salary
    d = apply(GuidedUpdate(data=d, step='sources', answers={'residency': 'ROR'}, sources=['salary', 'interest']))
    assert len(d.arrears) == 1


# ------------------------------------------------------------------ agricultural income

def test_agricultural_income_raises_the_rate_new_and_old():
    r, p = run(ret({'salary': 1575000, 'agri_income': 300000}))
    # tax on 18,00,000 (1,60,000) − tax on 3,00,000 + 4,00,000 (15,000) = 1,45,000 + 4% = 1,50,800
    assert r['regimes']['new']['annual_tax'] == D('150800') and r['form'] == 'ITR-2'
    tax = [x for x in p['statement'] if x['section'] == 'tax']
    assert sum((x['amount'] for x in tax if x['kind'] == 'band'), D(0)) == next(x for x in tax if x['kind'] == 'subtotal')['amount'] == D('145000')
    r, _ = run(ret({'salary': 1050000, 'agri_income': 200000}))
    # old: tax on 12,00,000 (1,72,500) − tax on 2,00,000 + 2,50,000 (10,000) = 1,62,500 + 4% = 1,69,000
    assert r['regimes']['old']['annual_tax'] == D('169000')


def test_agricultural_income_that_changes_nothing():
    r, _ = run(ret({'salary': 1575000, 'agri_income': 5000}))
    assert r['regimes']['new']['annual_tax'] == D('109200') and r['form'] == 'ITR-1 candidate'   # ₹5,000 or less
    r, _ = run(ret({'salary': 400000, 'agri_income': 900000}))
    assert r['regimes']['new']['annual_tax'] == 0                     # other income under the basic exemption


def test_agricultural_income_field_in_the_interview():
    d = apply(GuidedUpdate(data=ReturnData(), step='sources', answers={'residency': 'ROR'}, sources=['other']))
    d = apply(GuidedUpdate(data=d, step='other', values={'agri_income': '3 lakh'}))
    assert describe(d)['fields']['agri_income']['value'] == '300000'
