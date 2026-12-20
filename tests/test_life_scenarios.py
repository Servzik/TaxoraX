"""Independent arithmetic examples, not taken from any person's return.

Expected constants are hand-worked from published AY 2026-27 rates. These
compare engine and HTTP results, not an automated run of the portal utility.
"""
from datetime import date
from decimal import Decimal as D
import pytest
from fastapi.testclient import TestClient
from api.app import create_app
from engine.compute import compute
from engine.models import Entry, Evidence
from conftest import case

# name, entered facts, profile, taxable income, annual tax including cess
SCENARIOS = [
    ('freelancer_14_lakh', {'freelance_receipts':1400000}, {'business_mode':'44ada','eligible_profession_confirmed':True}, 700000, 0),
    ('salary_rebate_ceiling', {'salary':1275000}, {}, 1200000, 0),
    ('salary_and_bank_interest', {'salary':800000,'savings_interest':10000,'deposit_interest':20000}, {}, 755000, 0),
    ('salary_18_lakh', {'salary':1800000,'tds':150800}, {}, 1725000, 150800),
    ('freelancer_above_rebate', {'freelance_receipts':2600000}, {'business_mode':'44ada','eligible_profession_confirmed':True}, 1300000, 78000),
    ('rebate_marginal_relief', {'freelance_receipts':2420000}, {'business_mode':'44ada','eligible_profession_confirmed':True}, 1210000, 10400),
    ('freelancer_with_share_gain', {'freelance_receipts':1400000,'stcg_111a':50000}, {'business_mode':'44ada','eligible_profession_confirmed':True}, 750000, 10400),
    ('salary_and_two_share_rates', {'salary':975000,'stcg_111a':100000,'ltcg_112a':200000}, {}, 1200000, 30550),
    ('equity_annual_exemption', {'salary':1000000,'ltcg_112a':100000}, {}, 1025000, 0),
    ('foreign_long_term_gain', {'other_income':700000,'foreign_ltcg':100000}, {}, 800000, 13000),
    ('losses_offset_eligible_gains', {'other_income':700000,'stcg_111a':-60000,'foreign_stcg':20000,'foreign_ltcg':100000,'ltcg_112a':-30000}, {}, 730000, 3900),
    ('salary_and_foreign_dividends', {'salary':1500000,'foreign_dividends':20000}, {}, 1445000, 100620),
    ('crypto_tax_survives_rebate', {'other_income':700000,'vda_profit':50000}, {}, 750000, 15600),
    ('whole_rupee_before_final_rounding', {'other_income':700000,'vda_profit':1232,'tds':240}, {}, 701230, 385),
    ('tds_refund', {'salary':1500000,'tds':100000}, {}, 1425000, 97500),
    ('remittance_tcs_refund', {'freelance_receipts':1400000,'tcs':20000}, {'business_mode':'44ada','eligible_profession_confirmed':True}, 700000, 0),
]


@pytest.mark.parametrize('name,values,profile,income,tax',SCENARIOS,ids=[c[0] for c in SCENARIOS])
def test_realistic_arithmetic(name,values,profile,income,tax,pack):
    full=compute(case(values,**profile),pack,date(2026,7,31))
    result=full['regimes']['new']
    assert result['total_income']==D(income)
    assert result['annual_tax']==D(tax)
    # A final figure is released only for an approved pack with no open checks.
    expected=result['estimated_balance'] if not full['blockers'] else None
    if pack['manifest']['status']!='verified': assert expected is None
    assert result['final_payable_or_refund']==expected
    lines={r['id']:r['amount'] for r in result['trace']}
    assert all(lines[k]==lines[k].to_integral_value() for k in ('normal_tax','special_tax','rebate','surcharge','cess'))
    if name=='tds_refund': assert result['estimated_balance']==-2500
    if name=='remittance_tcs_refund': assert result['estimated_balance']==-20000
    if name=='salary_18_lakh': assert result['estimated_balance']==0
    if name=='whole_rupee_before_final_rounding':
        assert lines['special_tax']==370 and lines['cess']==15
        assert result['estimated_balance']==150


def test_payment_and_refund_rounding_boundary(pack):
    data=case({'other_income':700000,'vda_profit':1232,'tds':240})
    before=compute(data,pack,date(2026,7,31))['regimes']['new']
    assert before['estimated_balance']==150
    data.entries.append(Entry(category='self_assessment',amount=150,date=date(2026,7,15),evidence=Evidence(source='Synthetic challan',confirmed=True)))
    after=compute(data,pack,date(2026,7,31))['regimes']['new']
    assert after['annual_tax']==before['annual_tax']==385
    assert after['estimated_balance']==-10


def test_all_scenarios_through_api_without_network(tmp_path,monkeypatch):
    import socket
    def deny(*args,**kwargs): raise AssertionError('Unexpected network connection')
    monkeypatch.setattr(socket,'create_connection',deny)
    with TestClient(create_app(tmp_path/'scenario.vault'),base_url='http://127.0.0.1') as client:
        headers={'X-ITR-Token':client.get('/api/session').json()['token']}
        for name,values,profile,income,tax in SCENARIOS:
            response=client.post('/api/preview',headers=headers,json=case(values,**profile).model_dump(mode='json'))
            assert response.status_code==200, name
            result=response.json()['result']['regimes']['new']
            assert D(result['annual_tax'])==tax, name
            assert D(result['total_income'])==income, name
