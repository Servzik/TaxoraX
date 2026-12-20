"""Deadline status, saving ideas and filing checklist derived from the engine."""
from datetime import date
from decimal import Decimal as D

from fastapi.testclient import TestClient

from api.app import create_app
from conftest import case
from engine.compute import compute
from engine.planner import plan

ADA = {'business_mode': '44ada', 'eligible_profession_confirmed': True}


def run(values, today, **profile):
    from api.rules import load_pack
    pack = load_pack('ay2026-27')
    data = case(values, **profile)
    result = compute(data, pack, today)
    return data, result, plan(data, result, pack, today)


def ideas(p):
    return {i['id']: i for i in p['savings']}


def test_on_time_has_no_late_consequences():
    _, _, p = run({'freelance_receipts': 1400000}, date(2026, 7, 1), **ADA)
    d = p['deadline']
    assert d['stage'] == 'on_time' and d['due_date'] == '2026-08-31'
    assert d['days_left'] == 61 and d['consequences'] == [] and d['if_filed_today'] is None


def test_belated_projects_fee_even_with_zero_tax_and_stale_date():
    # 7 lakh income, zero tax after rebate, but filing is mandatory: 234F is 5,000.
    _, _, p = run({'freelance_receipts': 1400000}, date(2026, 12, 6), **ADA)
    d = p['deadline']
    assert d['stage'] == 'belated' and d['days_left'] == 25 and d['last_day'] == '2026-12-31'
    assert d['if_filed_today']['fees'] == D('5000')
    assert d['if_filed_today']['estimated_balance'] == D('5000')
    assert any('belated return' in n for n in d['notes'])  # profile still says original
    assert any('has passed' in n for n in d['notes'])      # stale calculation date
    assert any('139(4)' in x for s in p['filing_steps'] for x in s['items'])


def test_belated_interest_per_month_uses_unpaid_tax():
    # 26 lakh receipts -> 13 lakh income -> 78,000 tax; nothing paid.
    _, _, p = run({'freelance_receipts': 2600000}, date(2026, 12, 6), **ADA)
    d = p['deadline']
    assert d['interest_per_month'] == D('780')
    # 234A Sep-Dec (4 months) + 234B Apr-Dec (9) + 234C March (1) = 14 months x 780.
    assert d['if_filed_today']['interest'] == D('10920')
    assert ideas(p)['file_now']['saving'] == D('780')
    assert ideas(p)['advance_tax']['horizon'] == 'next_year'


def test_updated_only_after_belated_window():
    _, _, p = run({'freelance_receipts': 1400000}, date(2027, 1, 5), **ADA)
    assert p['deadline']['stage'] == 'updated_only' and p['deadline']['days_left'] is None


def test_higher_presumptive_profit_saving_is_engine_difference():
    _, result, p = run({'freelance_receipts': 2600000, 'presumptive_profit': 1600000}, date(2026, 7, 1), **ADA)
    idea = ideas(p)['ada_minimum']
    # 16 lakh -> 1,20,000 + cess = 1,24,800; 13 lakh minimum -> 78,000.
    assert result['regimes']['new']['annual_tax'] == D('124800')
    assert idea['saving'] == D('46800')


def test_actual_method_with_low_expenses_suggests_44ada():
    _, _, p = run({'freelance_receipts': 3000000, 'freelance_expenses': 300000}, date(2026, 7, 1),
                  business_mode='actual', eligible_profession_confirmed=False)
    assert ideas(p)['use_44ada']['saving'] > 0


def test_high_expenses_suggest_actual_method_with_audit_caution():
    _, _, p = run({'freelance_receipts': 3000000, 'freelance_expenses': 2000000}, date(2026, 7, 1), **ADA)
    idea = ideas(p)['actual_method']
    assert idea['saving'] > 0 and '44AB' in idea['caution']


def test_employer_nps_example_for_salary():
    # 18 lakh salary: 1,50,800 tax. With 1.8 lakh employer NPS: 15.45 lakh -> 1,16,220.
    _, _, p = run({'salary': 1800000, 'tds': 150800}, date(2026, 7, 1))
    assert ideas(p)['employer_nps']['saving'] == D('34580')


def test_ltcg_harvest_and_regime_info():
    data, _, p = run({'salary': 1500000, 'ltcg_112a': 50000, '80c': 150000}, date(2026, 7, 1))
    harvest = ideas(p)['ltcg_harvest']
    assert harvest['saving'] == D('16250') and 'not a recommendation' in harvest['caution']
    assert ideas(p)['regime']['horizon'] == 'info'


def test_api_summary_exposes_plan(tmp_path):
    with TestClient(create_app(tmp_path / 'api.vault'), base_url='http://127.0.0.1:8765') as client:
        client.headers['X-ITR-Token'] = client.get('/api/session').json()['token']
        body = client.get('/api/returns/demo').json()
    assert {'deadline', 'savings', 'filing_steps'} <= set(body['result']['plan'])
    assert [s['id'] for s in body['result']['plan']['filing_steps']][:3] == ['gather', 'reconcile', 'pay']
