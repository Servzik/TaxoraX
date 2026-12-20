"""Residential status (section 6) and the non-resident / RNOR rules — worked by hand."""
from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.rules import load_pack
from engine.compute import compute
from engine.guided import steps
from engine.models import Entry, Evidence, ReturnData
from engine.planner import plan
from engine.residency import ResidencyFacts, decide

PACK = load_pack('ay2026-27')
T = date(2026, 7, 20)


# ------------------------------------------------------------------ section 6

@pytest.mark.parametrize('facts,status', [
    ({'days_this_year': 200}, 'ROR'),
    ({'days_this_year': 200, 'days_prev7': 700}, 'RNOR'),                                      # 729 days or fewer in 7 years
    ({'days_this_year': 100, 'days_prev4': 400}, 'ROR'),                                       # 60 + 365
    ({'days_this_year': 100, 'days_prev4': 400, 'nr_9_of_10': True}, 'RNOR'),
    ({'days_this_year': 100, 'days_prev4': 300}, 'NR'),
    ({'days_this_year': 100, 'days_prev4': 400, 'citizen': True, 'left_for_employment': True}, 'NR'),   # 60 becomes 182
    ({'days_this_year': 130, 'days_prev4': 400, 'citizen': True, 'visiting': True, 'indian_income_over_15l': True}, 'RNOR'),   # 120-day rule → 6(6)(c)
    ({'days_this_year': 110, 'days_prev4': 400, 'pio': True, 'visiting': True, 'indian_income_over_15l': True}, 'NR'),
    ({'days_this_year': 130, 'days_prev4': 400, 'citizen': True, 'visiting': True}, 'NR'),     # income ≤ ₹15 lakh: 182 days
    ({'days_this_year': 30, 'citizen': True, 'indian_income_over_15l': True, 'taxed_elsewhere': False}, 'RNOR'),   # deemed resident 6(1A)
    ({'days_this_year': 30, 'citizen': True, 'indian_income_over_15l': True, 'taxed_elsewhere': True}, 'NR'),
    ({'days_this_year': 30, 'pio': True, 'indian_income_over_15l': True, 'taxed_elsewhere': False}, 'NR'),          # 6(1A) is for citizens only
])
def test_residency_tests(facts, status):
    out = decide(ResidencyFacts(**facts))
    assert out['status'] == status and out['reasons']


def test_residency_endpoint_and_limits(tmp_path):
    c = TestClient(create_app(tmp_path / 'v.vault'), base_url='http://127.0.0.1:8765')
    assert c.post('/api/residency', json={'days_this_year': 200}).status_code == 403     # same token rule as every API call
    c.headers['X-ITR-Token'] = c.get('/api/session').json()['token']
    r = c.post('/api/residency', json={'days_this_year': 130, 'days_prev4': 400, 'citizen': True, 'visiting': True, 'indian_income_over_15l': True})
    assert r.status_code == 200 and r.json()['status'] == 'RNOR'
    assert c.post('/api/residency', json={'days_this_year': 400}).status_code == 422
    assert c.post('/api/residency', json={'days_this_year': 10, 'evil': 1}).status_code == 422


# ------------------------------------------------------------------ computation

def ret(entries, residency='NR', age='under60'):
    d = ReturnData(entries=[Entry(category=k, amount=D(str(v)), evidence=Evidence(confirmed=True)) for k, v in entries.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.age, p.income_complete, p.reconciliation_complete = residency, True, age, True, True
    p.filing_required, p.return_kind, p.filing_date = 'yes', 'original', T
    return d


def tax(d, regime='new'):
    return compute(d, PACK, T)['regimes'][regime]['annual_tax']


def test_no_87a_rebate_for_a_non_resident():
    # 10,00,000 of Indian deposit interest: 4–8 lakh 5% = 20,000 + 8–10 lakh 10% = 20,000 → 40,000 + 4% cess
    assert tax(ret({'deposit_interest': 1000000})) == D('41600')
    assert tax(ret({'deposit_interest': 1000000}, 'ROR')) == 0
    assert tax(ret({'deposit_interest': 1000000}, 'RNOR')) == 0                     # RNOR is resident: rebate allowed


def test_basic_exemption_not_used_against_share_gains_for_a_non_resident():
    # 3,00,000 short-term gain on listed shares: 20% = 60,000 + cess; a resident uses the unused ₹4 lakh first
    assert tax(ret({'stcg_111a': 300000})) == D('62400')
    assert tax(ret({'stcg_111a': 300000}, 'ROR')) == 0


def test_senior_slabs_are_for_residents():
    # Old regime, age 65, 3,00,000 deposit interest: NR uses the ₹2.5 lakh exemption → 2,500 + cess, no rebate
    assert tax(ret({'deposit_interest': 300000}, 'NR', 'senior'), 'old') == D('2600')
    assert tax(ret({'deposit_interest': 300000}, 'ROR', 'senior'), 'old') == 0     # ₹3 lakh senior exemption


def test_80ttb_is_for_resident_seniors():
    d = ret({'deposit_interest': 400000, 'savings_interest': 20000}, 'NR', 'senior')
    comp = next(x for x in compute(d, PACK, T)['regimes']['old']['trace'] if x['id'] == 'deductions')['inputs']
    assert comp['80TTA/TTB'] == D('10000')                                         # 80TTA on savings only, not 50,000 under 80TTB


def test_non_resident_senior_pays_advance_tax():
    nr = compute(ret({'deposit_interest': 2000000}, 'NR', 'senior'), PACK, T)['regimes']['new']
    ror = compute(ret({'deposit_interest': 2000000}, 'ROR', 'senior'), PACK, T)['regimes']['new']
    assert nr['annual_tax'] == ror['annual_tax'] == D('208000')
    assert nr['interest'] > 0 and ror['interest'] == 0                              # 207(2) exempts resident seniors only


def test_rnor_leaves_out_foreign_income_and_schedule_fa():
    d = ret({'salary': 1000000, 'foreign_dividends': 50000, 'foreign_ltcg': 200000}, 'RNOR')
    d.guide.sources = ['salary', 'foreign']
    d.guide.started = True
    d.profile.foreign_assets = True
    r = compute(d, PACK, T)
    assert r['regimes']['new']['total_income'] == D('925000') and r['regimes']['new']['annual_tax'] == 0
    assert r['outside_scope'] == {'foreign_dividends': D('50000'), 'foreign_ltcg': D('200000')}
    assert not any('Schedule FA' in b for b in r['blockers']) and any('Left out as foreign income' in w for w in r['warnings'])
    assert 'assets' not in steps(d) and 'foreign' in steps(d)
    ror = ret({'salary': 1000000, 'foreign_dividends': 50000, 'foreign_ltcg': 200000}, 'ROR')
    assert compute(ror, PACK, T)['regimes']['new']['total_income'] == D('1175000')


def test_non_resident_portal_rows_and_treaty_caution():
    d = ret({'deposit_interest': 1000000})
    r = compute(d, PACK, T)
    assert any('Tax-treaty (DTAA) rates are not applied' in c for c in r['cautions'])
    assert not any('assume ROR' in b for b in r['blockers'])
    p = plan(d, r, PACK, T)
    row = next(x for x in p['portal_values'] if x['item'] == 'Residential status')
    assert row['text'] == 'Non-resident' and 'country of residence' in row['note']
    assert r['form'] == 'ITR-2'
