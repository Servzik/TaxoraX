from datetime import date
from decimal import Decimal as D
from pathlib import Path
import json
import pytest
from hypothesis import given,settings,strategies as st
from engine.compute import compute,slab_tax,round_step,capital_setoff
from engine.models import Entry,Evidence,ForeignTax
from api.rules import load_pack
from conftest import case

GOLDEN=[(folder.name,c) for folder in sorted((Path(__file__).parent/'golden').iterdir()) if (folder/'cases.json').exists()
        for c in json.loads((folder/'cases.json').read_text(encoding='utf-8'))['cases']]

# Real intimations stay out of the repository: tests/private/ is ignored by git. A contributor can add their own there.
GOLDEN+=[(c['period'],c) for c in (json.loads(f.read_text(encoding='utf-8')) for f in sorted((Path(__file__).parent/'private').glob('*.json')))]

@pytest.mark.parametrize('period,c',GOLDEN,ids=lambda x:x if isinstance(x,str) else x['id'])
def test_golden(period,c):
    from engine.period import info
    filing=date(info(period)['fy1'],7,31)
    result=compute(case(c['values'],period=period,filing_date=filing,**c.get('profile',{})),load_pack(period),filing)
    for regime in ['new','old']:
        if regime+'_tax' in c:
            assert result['regimes'][regime]['annual_tax']==D(c[regime+'_tax'])
    if 'total_income' in c:
        assert result['regimes']['new']['total_income']==D(c['total_income'])
    if 'short_loss' in c:
        losses=result['capital_losses']
        assert (losses['short_term_unabsorbed'],losses['long_term_unabsorbed'])==(D(c['short_loss']),D(c['long_loss']))

def test_rebate_special_not_erased(pack):
    r=compute(case({'salary':'975000','stcg_111a':'100000','ltcg_112a':'200000'}),pack,date(2026,7,31))
    assert r['regimes']['new']['annual_tax']==D('30550')
    assert next(x['amount'] for x in r['regimes']['new']['trace'] if x['id']=='rebate')==D('30000')

def test_unconfirmed_and_observations_never_count(pack):
    data=case({'salary':'1200000'})
    data.entries.append(Entry(category='salary',amount=D('1000000')))
    data.entries.append(Entry(category='salary',amount=D('1300000'),role='observation',evidence=Evidence(confirmed=True)))
    result=compute(data,pack,date(2026,7,31))
    assert result['regimes']['new']['total_income']==D('1125000')
    assert result['pending_count']==1
    assert result['reconciliation'][0]['difference']==D('100000')
    assert result['regimes']['new']['final_payable_or_refund'] is None

def test_hra_effective_dates():
    values={'salary':'2000000','hra_salary':'1000000','hra_received':'600000','rent_paid':'600000'}
    common=dict(hra_city='Bengaluru',hra_same_period_confirmed=True,landlord_relationship='unrelated')
    old=compute(case(values,**common),load_pack('ay2026-27'),date(2026,7,31))
    future=compute(case(values,period='ty2026-27',**common),load_pack('ty2026-27'),date(2027,7,31))
    assert old['regimes']['old']['trace'][0]['inputs']['HRA_exemption']==D('400000')
    assert future['regimes']['old']['trace'][0]['inputs']['HRA_exemption']==D('500000')
    assert future['status']=='INCOMPLETE'

def test_house_property_limits(pack):
    result=compute(case({'salary':'1200000','rent_annual_value':'300000','municipal_tax':'20000','let_interest':'500000'},house_count=1),pack,date(2026,7,31))
    old={x['id']:x['amount'] for x in result['regimes']['old']['trace']}
    new={x['id']:x['amount'] for x in result['regimes']['new']['trace']}
    assert old['house_property']==D('-304000')
    assert old['hp_allowed']==D('-200000')
    assert new['hp_allowed']==0
    assert result['regimes']['old']['house_loss_unabsorbed']==D('104000')

def test_fno_forces_itr3_and_business_loss_carries_forward(pack):
    result=compute(case({'fno_profit':'-10000'},business_mode='actual'),pack,date(2026,7,31))
    assert result['form']=='ITR-3'
    assert not any('loss set-off' in x for x in result['blockers'])
    assert result['business_losses']['carried_forward']==D('10000')

def test_business_with_us_assets_not_itr4(pack):
    result=compute(case({'freelance_receipts':'2400000'},business_mode='44ada',eligible_profession_confirmed=True,foreign_assets=True),pack,date(2026,7,31))
    assert result['form']=='ITR-3'
    assert any('Foreign assets' in x for x in result['form_reasons'])

def test_itr1_candidate(pack):
    result=compute(case({'salary':'900000'},house_count=2),pack,date(2026,7,31))
    assert result['form']=='ITR-1 candidate'

def test_ada_threshold_and_cash_rules(pack):
    result=compute(case({'freelance_receipts':'6000000','cash_receipts':'400000'},business_mode='44ada',eligible_profession_confirmed=True),pack,date(2026,7,31))
    assert any('eligibility limit' in x for x in result['blockers'])


def test_fourteen_lakh_software_freelance_walkthrough(pack):
    from api.demo import demo
    data = demo('demo-simple')
    result = compute(data, pack, date(2026,7,31))
    new = result['regimes']['new']
    trace = {row['id']: row['amount'] for row in new['trace']}
    assert trace['salary'] == 0
    assert trace['business'] == D('700000')
    assert trace['total_income'] == D('700000')
    assert trace['normal_tax'] == D('15000')
    assert trace['rebate'] == D('15000')
    assert trace['cess'] == new['annual_tax'] == new['fees'] == 0
    # Final figure is released only for an approved pack (and no other open checks).
    assert new['final_payable_or_refund'] == (new['estimated_balance'] if not result['blockers'] else None)
    assert result['regimes']['old']['annual_tax'] == D('54600')
    assert result['form'] == 'ITR-4 candidate'


def test_simple_demo_late_filing_fee_is_separate_from_zero_income_tax(pack):
    from api.demo import demo
    data = demo('demo-simple')
    data.profile.filing_date = date(2026,9,27)
    data.profile.return_kind = 'belated'
    result = compute(data, pack, date(2026,9,27))['regimes']['new']
    assert result['annual_tax'] == 0
    assert result['fees'] == D('5000')  # Statutory date; extension review is separate.

def test_late_fee_and_interest(pack):
    data=case({'salary':'2075000'},filing_date=date(2026,9,1),return_kind='belated')
    result=compute(data,pack,date(2026,9,1))
    lines={x['id']:x['amount'] for x in result['regimes']['new']['trace']}
    assert lines['annual_tax']==D('208000')
    assert lines['interest_234a']==D('4160')
    assert lines['interest_234b']==D('12480')
    assert lines['interest_234c']==D('10504')
    assert lines['fees']==D('5000')

def test_senior_no_business_advance_exemption(pack):
    result=compute(case({'other_income':'2000000'},age='senior'),pack,date(2026,7,31))
    lines={x['id']:x['amount'] for x in result['regimes']['new']['trace']}
    assert lines['interest_234b']==lines['interest_234c']==0

def test_revision_fee_only_in_extended_window(pack):
    early=compute(case({'salary':'2000000'},return_kind='revised',filing_date=date(2026,12,31)),pack,date(2026,12,31))
    late=compute(case({'salary':'2000000'},return_kind='revised',filing_date=date(2027,1,1)),pack,date(2027,1,1))
    assert early['regimes']['new']['fees']==0
    assert late['regimes']['new']['fees']==D('5000')
    assert late['regimes']['new']['final_payable_or_refund'] is None

def test_foreign_credit_per_source_and_no_disputed_credit(pack):
    data=case({'foreign_dividends':'1000000'})
    data.foreign_taxes=[ForeignTax(country='US',income_source='dividend',foreign_tax_inr=D('25000'),treaty_cap_inr=D('20000'),indian_tax_new=D('10000'),indian_tax_old=D('15000'),attribution_evidence='reviewed synthetic allocation',form67_ready=True,evidence=Evidence(confirmed=True))]
    result=compute(data,pack,date(2026,7,31))
    # New annual ordinary tax is rebated to zero; credit cannot create a refund.
    assert result['regimes']['new']['foreign_credit']==0
    assert result['regimes']['old']['foreign_credit']==D('15000')
    data.foreign_taxes[0].disputed=True
    assert compute(data,pack,date(2026,7,31))['regimes']['old']['foreign_credit']==0

def test_incomplete_fx_excluded(pack):
    data=case({})
    data.entries=[Entry(category='foreign_dividends',amount=D('10000'),currency='USD',evidence=Evidence(confirmed=True))]
    result=compute(data,pack,date(2026,7,31))
    assert result['regimes']['new']['total_income']==0
    assert any('exchange-rate evidence' in x for x in result['blockers'])

def test_nearest_ten_and_decimal_order():
    assert round_step(D('100004.99').quantize(D('1'),rounding='ROUND_DOWN'),'10')==D('100000')
    assert round_step(D('100005'),'10')==D('100010')
    assert round_step(D('-100005'),'10')==D('-100010')

@given(st.integers(min_value=0,max_value=100_000_000),st.integers(min_value=0,max_value=50000))
@settings(max_examples=80, deadline=None)  # correctness, not speed: a slow first run must not fail
def test_ordinary_tax_monotonic(income,increment):
    pack=load_pack('ay2026-27')
    r1=compute(case({'other_income':income}),pack,date(2026,7,31))
    r2=compute(case({'other_income':income+increment}),pack,date(2026,7,31))
    for regime in ('new','old'): assert r2['regimes'][regime]['annual_tax']>=r1['regimes'][regime]['annual_tax']

@given(st.integers(min_value=0,max_value=30000000))
@settings(max_examples=60, deadline=None)
def test_component_reconciliation(income):
    r=compute(case({'other_income':income}),load_pack('ay2026-27'),date(2026,7,31))
    for regime in r['regimes'].values():
        line={x['id']:x['amount'] for x in regime['trace']}
        assert line['annual_tax']==line['normal_tax']+line['special_tax']-line['rebate']+line['surcharge']+line['cess']

@given(st.integers(min_value=0,max_value=2000000),st.integers(min_value=0,max_value=2000000))
def test_capital_loss_does_not_create_income(gain,loss):
    from collections import defaultdict
    amounts=defaultdict(lambda:D('0'),{'foreign_stcg':D(gain),'ltcg_112a':-D(loss)})
    values,remaining=capital_setoff(amounts)
    assert sum(values.values())<=D(gain)
    assert values['foreign_stcg']==D(gain) # LT loss never offsets short-term gain.
    assert remaining['long_term_unabsorbed']==D(loss)

@pytest.mark.parametrize('threshold',[5000000,10000000,20000000])
def test_surcharge_marginal_relief_ceiling(pack,threshold):
    before=compute(case({'other_income':threshold}),pack,date(2026,7,31))['regimes']['new']
    after=compute(case({'other_income':threshold+10}),pack,date(2026,7,31))['regimes']['new']
    assert after['annual_tax']<=before['annual_tax']+D('10.4')

def test_regime_election_not_recommended_without_evidence(pack):
    r=compute(case({'salary':'1500000','80c':'150000','rent_paid':'500000','hra_received':'500000','hra_salary':'1000000'},hra_same_period_confirmed=True,hra_city='Delhi',landlord_relationship='unrelated'),pack,date(2026,9,23))
    assert not r['old_election_available']
    assert r['recommended_regime'] != 'old'  # old regime needs a confirmed election
