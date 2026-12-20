"""Synthetic interview regression cases; no personal-return figures or identifiers."""
from datetime import date
from decimal import Decimal as D
import pytest
from fastapi.testclient import TestClient
from api.app import create_app
from api.demo import demo
from api.rules import load_pack
from engine.guided import apply, describe, guide_blockers, GuidedUpdate
from engine.models import ReturnData, Entry, Evidence, ForeignAsset, ForeignTax
from engine.compute import compute


def step(data, name, values=None, answers=None, **kwargs):
    return apply(GuidedUpdate(data=data,step=name,values=values or {},answers=answers or {},**kwargs))


def test_fourteen_lakh_interview_and_equity_tax_are_distinct():
    d=step(ReturnData(),'sources',answers={'residency':'ROR'},sources=['freelance','india'])
    d=step(d,'freelance',{'freelance_receipts':'14,00,000.00'}, {'method':'44ada','eligible':'yes'})
    r=compute(d,load_pack('ay2026-27'),date(2026,9,28))
    assert r['regimes']['new']['total_income']==D('700000')
    assert r['regimes']['new']['annual_tax']==0
    d=step(d,'india',{'stcg_111a':'10000','ltcg_112a':'0','dividends':'0'})
    r=compute(d,load_pack('ay2026-27'),date(2026,9,28))
    assert r['regimes']['new']['annual_tax']==D('2080')
    assert r['regimes']['new']['final_payable_or_refund'] is None
    assert 'ITR-3' in r['form']


def test_blank_is_unanswered_and_zero_is_an_answer():
    d=step(ReturnData(),'payments',{'tds':'','tcs':'0'},{'extra_payments':'no'})
    assert describe(d)['missing']['payments']==['tds']
    assert 'payments' not in d.guide.completed
    d=step(d,'payments',{'tds':'0'},{'extra_payments':'no'})
    assert 'payments' in d.guide.completed
    d=step(d,'payments',{'tds':''})
    assert 'payments' not in d.guide.completed
    assert not any(e.category=='tds' for e in d.entries)


@pytest.mark.parametrize('value',['NaN','Infinity','-1','0.001','1e100','999999999999999','twelve'])
def test_bad_amount_cannot_enter_professional_receipts(value):
    with pytest.raises(ValueError): step(ReturnData(),'freelance',{'freelance_receipts':value})


def test_gain_loss_and_decimal_cents_round_trip_without_float():
    d=step(ReturnData(),'india',{'stcg_111a':'-101.23','ltcg_112a':'0.01','dividends':'0'})
    assert describe(d)['fields']['stcg_111a']['value']=='-101.23'
    assert d.entries[1].amount==D('.01')


@pytest.mark.parametrize('kind',['multiple','dated','imported','foreign'])
def test_annual_edit_cannot_destroy_detailed_evidence(kind):
    d=ReturnData(entries=[Entry(category='dividends',amount=15,evidence=Evidence(confirmed=True))])
    if kind=='multiple': d.entries.append(Entry(category='dividends',amount=10))
    if kind=='dated': d.entries[0].date=date(2025,5,1)
    if kind=='imported': d.entries[0].evidence.document_hash='a'*64
    if kind=='foreign': d.entries[0].currency='USD'
    before=d.model_dump()
    assert describe(d)['fields']['dividends']['locked']
    with pytest.raises(ValueError): step(d,'india',{'dividends':'20'})
    assert before==d.model_dump()


def test_no_double_count_observations_and_no_cross_group_mutation():
    d=ReturnData(entries=[Entry(category='dividends',amount=15),Entry(category='dividends',amount=15,role='observation')])
    d=step(d,'india',{'dividends':'18'})
    assert len(d.entries)==2 and describe(d)['fields']['dividends']['value']=='18'
    assert d.entries[1].amount==15
    with pytest.raises(ValueError): step(d,'payments',{'dividends':'1'})
    parked=step(d,'sources',sources=[])
    assert not parked.entries
    assert parked.guide.parked['india'].entries==d.entries
    restored=step(parked,'sources',sources=['india'])
    assert restored.entries==d.entries and not restored.guide.parked


def test_switch_freelance_example_to_salary_and_restore_without_double_count():
    original=demo('demo-simple')
    switched=step(original,'sources',sources=['salary'],answers={'residency':'ROR'})
    assert describe(switched)['steps']==['sources','salary','payments','finish']
    assert switched.profile.business_mode=='none'
    assert all(e.category!='freelance_receipts' for e in switched.entries)
    assert switched.guide.parked['freelance'].entries
    switched=step(switched,'salary',{'salary':'1800000'})
    result=compute(switched,load_pack('ay2026-27'),date(2026,7,31))['regimes']['new']
    assert result['total_income']==D('1725000') and result['annual_tax']==D('150800')
    restored=step(switched,'sources',sources=['freelance'],answers={'residency':'ROR'})
    assert restored.profile.business_mode=='44ada'
    assert len(records_for(restored,'freelance_receipts'))==1
    assert compute(restored,load_pack('ay2026-27'),date(2026,7,31))['regimes']['new']['total_income']==D('700000')
    assert original.entries[0].amount==D('1400000')


def records_for(data,key):
    return [e for e in data.entries if e.category==key and e.role=='input']


def test_no_tax_payment_answers_create_explicit_zero_and_unknown_stays_incomplete():
    d=step(ReturnData(),'payments',answers={'deducted':'no','collected':'no','extra_payments':'no'})
    assert 'payments' in d.guide.completed
    assert len(d.entries)==2 and all(e.amount==0 and e.evidence.confirmed for e in d.entries)
    d=step(d,'payments',answers={'deducted':'unknown'})
    assert 'payments' not in d.guide.completed
    d=step(d,'payments',{'tds':'100'},answers={'deducted':'yes'})
    with pytest.raises(ValueError,match='already saved'):
        step(d,'payments',answers={'deducted':'no'})
    assert records_for(d,'tds')[0].amount==100


def test_overseas_withholding_is_a_fact_not_an_automatic_credit():
    d=step(ReturnData(),'sources',sources=['foreign'],answers={'residency':'ROR'})
    d=step(d,'foreign',{'foreign_stcg':'0','foreign_ltcg':'0','foreign_dividends':'10000','foreign_tax_withheld':'2,500.00'},answers={'withholding':'yes','fx_reviewed':'yes'})
    assert d.guide.overseas_withholding==2500
    assert not d.foreign_taxes and all(e.category!='foreign_tax_withheld' for e in d.entries)
    assert describe(d)['fields']['foreign_tax_withheld']['value']=='2500'   # whole rupees are stored without .00
    result=compute(d,load_pack('ay2026-27'),date(2026,7,31))['regimes']['new']
    assert result['annual_tax']==result['foreign_credit']==0
    with pytest.raises(ValueError): step(d,'foreign',answers={'withholding':'none'})
    with pytest.raises(ValueError): step(d,'foreign',{'foreign_tax_withheld':'-1'})
    d=step(d,'sources',sources=['salary'],answers={'residency':'ROR'})
    assert not any('Foreign tax was withheld' in b for b in guide_blockers(d))


def test_foreign_records_restore_intact_and_never_count_while_set_aside():
    d=ReturnData(foreign_taxes=[ForeignTax(income_source='Synthetic dividends',foreign_tax_inr=100,treaty_cap_inr=100,indian_tax_new=40,indian_tax_old=50,attribution_evidence='Synthetic working',form67_ready=True,evidence=Evidence(confirmed=True))])
    d.foreign_assets=[ForeignAsset(name='Synthetic broker',opened=date(2024,1,1),calendar_year=2025,initial_value=0,peak_value=10000,closing_value=8000,fx_evidence='Synthetic conversion',evidence=Evidence(confirmed=True))]
    original=d.model_dump()
    d=step(d,'sources',sources=['salary'],answers={'residency':'ROR'})
    assert not d.foreign_taxes and not d.foreign_assets and not d.profile.foreign_assets
    d=step(d,'sources',sources=['foreign','salary'],answers={'residency':'ROR'})
    assert d.foreign_taxes[0].model_dump()==original['foreign_taxes'][0]
    assert d.foreign_assets[0].model_dump()==original['foreign_assets'][0]
    d=step(d,'sources',sources=['foreign','salary'],answers={'residency':'ROR'})
    assert len(d.foreign_assets)==len(d.foreign_taxes)==1


def test_changed_money_and_eligibility_reset_final_attestations():
    d=step(demo('demo-simple'),'freelance',{'freelance_receipts':'1400000'}, {'eligible':'yes','method':'44ada'})
    d=step(d,'finish',answers={'income_complete':'yes','reconciled':'yes','audit':'no','filing_required':'yes'})
    assert 'finish' in d.guide.completed
    changed=step(d,'freelance',{'freelance_receipts':'1500000'})
    assert not changed.profile.income_complete and 'finish' not in changed.guide.completed
    changed=step(d,'freelance',answers={'eligible':'unknown'})
    assert not changed.profile.eligible_profession_confirmed and not changed.profile.income_complete
    assert 'freelance' not in changed.guide.completed


def test_actual_method_does_not_apply_the_presumptive_half_or_expense_twice():
    d=step(demo('demo-simple'),'freelance',{'freelance_receipts':'1400000','freelance_expenses':'300000'},{'method':'actual','expenses_reviewed':'yes'})
    r=compute(d,load_pack('ay2026-27'),date(2026,9,28))
    assert r['regimes']['new']['total_income']==D('1100000')
    d=step(d,'freelance',answers={'method':'44ada','eligible':'yes'})
    assert compute(d,load_pack('ay2026-27'),date(2026,9,28))['regimes']['new']['total_income']==D('700000')


def test_above_fifty_lakh_requires_explicit_cash_answer():
    d=step(ReturnData(),'freelance',{'freelance_receipts':'6000000'},{'method':'44ada','eligible':'yes'})
    assert 'cash_receipts' in describe(d)['missing']['freelance']
    d=step(d,'freelance',{'cash_receipts':'0'})
    assert 'cash_receipts' not in describe(d)['missing']['freelance']


def test_2026_acquisition_does_not_invent_2025_foreign_holdings():
    d=step(ReturnData(),'sources',sources=['foreign'],answers={'residency':'ROR'})
    d=step(d,'foreign',dict(foreign_stcg='0',foreign_ltcg='0',foreign_dividends='10'),dict(fx_reviewed='yes',withholding='none'))
    d=step(d,'assets',answers={'holdings_2025':'no'})
    assert 'assets' in d.guide.completed
    assert not any('Add foreign-account' in b for b in compute(d,load_pack('ay2026-27'),date(2026,9,28))['blockers'])
    d.foreign_assets.append(ForeignAsset(name='Synthetic holding',opened=date(2024,1,1),calendar_year=2025,initial_value=1,peak_value=2,closing_value=2))
    with pytest.raises(ValueError): step(d,'assets',answers={'holdings_2025':'no'})


def test_foreign_withholding_does_not_become_a_credit():
    d=step(ReturnData(),'foreign',dict(foreign_stcg='0',foreign_ltcg='0',foreign_dividends='20000'),dict(fx_reviewed='unknown',withholding='yes'))
    assert not d.profile.foreign_tax_reviewed
    # one plain to-do (from the calculation), not a second guide-level duplicate
    assert any('claim it back with Form 67' in x for x in compute(d,load_pack('ay2026-27'),date(2026,7,31))['blockers'])
    assert not any('Form 67' in x for x in guide_blockers(d))
    assert compute(d,load_pack('ay2026-27'),date(2026,9,28))['regimes']['new']['foreign_credit']==0


def test_guided_vault_save_encrypted_and_revision_conflict_preserves_first_writer(tmp_path):
    path=tmp_path/'test.vault'
    with TestClient(create_app(path),base_url='http://127.0.0.1') as c:
        headers={'X-ITR-Token':c.get('/api/session').json()['token']}
        c.post('/api/unlock',json={'passphrase':'synthetic test passphrase','create':True},headers=headers).raise_for_status()
        initial=c.post('/api/returns',json={'name':'Synthetic guided profile'},headers=headers).json()
        updated=c.post('/api/guided/apply',json={'data':initial['data'],'step':'sources','sources':['salary'],'answers':{'residency':'ROR'}},headers=headers).json()
        assert 'guide' in updated and updated['guide']['steps']==['sources','salary','payments','finish']
        body={'data':updated['data'],'revision':initial['revision']}
        url='/api/returns/'+initial['data']['profile']['id']
        saved=c.put(url,json=body,headers=headers)
        assert saved.status_code==200
        assert c.put(url,json=body,headers=headers).status_code==409
        assert c.get(url,headers=headers).json()['data']['guide']['sources']==['salary']
        assert b'Synthetic guided profile' not in path.read_bytes()
        assert b'"sources"' not in path.read_bytes()


def test_unconfirmed_detailed_values_keep_progress_incomplete():
    d=step(ReturnData(),'payments',{'tds':'0','tcs':'0'},dict(extra_payments='no'))
    d.entries[0].evidence.confirmed=False
    assert any('Taxes already paid' in b for b in guide_blockers(d))


def test_foreign_credit_requires_consistent_explicit_review():
    d=ReturnData(foreign_taxes=[ForeignTax(income_source='Synthetic dividends',foreign_tax_inr=100,treaty_cap_inr=100,indian_tax_new=40,indian_tax_old=50,attribution_evidence='Synthetic working',form67_ready=True,evidence=Evidence(confirmed=True))])
    with pytest.raises(ValueError): step(d,'foreign',answers={'withholding':'none'})
    d=step(d,'foreign',answers={'withholding':'yes','credit_reviewed':'unknown'})
    assert not d.profile.foreign_tax_reviewed
    d=step(d,'foreign',answers={'credit_reviewed':'yes'})
    assert d.profile.foreign_tax_reviewed


def test_manual_interview_endpoint_works_without_network(tmp_path,monkeypatch):
    import socket
    def deny(*args,**kwargs): raise AssertionError('Unexpected network call')
    monkeypatch.setattr(socket,'create_connection',deny)
    with TestClient(create_app(tmp_path/'test.vault'),base_url='http://127.0.0.1') as c:
        headers={'X-ITR-Token':c.get('/api/session').json()['token']}
        d=demo('demo-simple').model_dump(mode='json')
        reply=c.post('/api/guided/apply',json={'data':d,'step':'freelance','values':{'freelance_receipts':'1400000.00'},'answers':{'eligible':'yes','method':'44ada'}},headers=headers)
        assert reply.status_code==200
        assert D(reply.json()['result']['regimes']['new']['annual_tax'])==0


def test_set_aside_income_survives_encrypted_save_and_restoration(tmp_path):
    path=tmp_path/'switch.vault'
    with TestClient(create_app(path),base_url='http://127.0.0.1') as c:
        headers={'X-ITR-Token':c.get('/api/session').json()['token']}
        c.post('/api/unlock',json={'passphrase':'synthetic switching test','create':True},headers=headers).raise_for_status()
        initial=c.post('/api/returns',json={'name':'Synthetic switching profile'},headers=headers).json()
        data=ReturnData.model_validate(initial['data'])
        data=step(data,'sources',sources=['freelance'],answers={'residency':'ROR'})
        data=step(data,'freelance',{'freelance_receipts':'1800000','freelance_expenses':'600000'},answers={'method':'actual','expenses_reviewed':'yes'})
        data=step(data,'sources',sources=['salary'],answers={'residency':'ROR'})
        url='/api/returns/'+data.profile.id
        c.put(url,json={'data':data.model_dump(mode='json'),'revision':initial['revision']},headers=headers).raise_for_status()
        saved=ReturnData.model_validate(c.get(url,headers=headers).json()['data'])
        restored=step(saved,'sources',sources=['freelance'],answers={'residency':'ROR'})
        assert restored.profile.business_mode=='actual'
        assert records_for(restored,'freelance_receipts')[0].amount==1800000
        assert records_for(restored,'freelance_expenses')[0].amount==600000
        assert b'1800000' not in path.read_bytes() and b'parked' not in path.read_bytes()


@pytest.mark.parametrize('answer', ['yes','unknown'])
def test_missing_foreign_disclosure_never_marked_complete(answer):
    d=step(ReturnData(),'sources',sources=['foreign'],answers={'residency':'ROR'})
    d=step(d,'assets',answers={'holdings_2025':answer,'assets_reviewed':'unknown'})
    assert 'assets' not in d.guide.completed
    assert any('Foreign holdings' in b for b in guide_blockers(d))


def test_no_2025_holdings_does_not_remove_2026_foreign_income():
    d=step(ReturnData(),'sources',sources=['foreign'],answers={'residency':'ROR'})
    d=step(d,'foreign',{'foreign_stcg':'0','foreign_ltcg':'0','foreign_dividends':'10000'},answers={'withholding':'none','fx_reviewed':'yes'})
    d=step(d,'assets',answers={'holdings_2025':'no'})
    assert 'assets' in d.guide.completed
    assert records_for(d,'foreign_dividends')[0].amount==10000
    result=compute(d,load_pack('ay2026-27'),date(2026,7,31))
    assert result['regimes']['new']['total_income']==10000
    assert 'ITR-2' in result['form']


# --- Crypto / trading, slab-rate fund gains, Form 67 credit, already filed ----

def mixed_investor(form67='yes'):
    """Synthetic: 44ADA professional with Indian, US and crypto investments."""
    d=step(ReturnData(),'sources',answers={'residency':'ROR'},sources=['freelance','india','foreign','interest','trading'])
    d=step(d,'freelance',{'freelance_receipts':'1600000'},{'method':'44ada','eligible':'yes'})
    d=step(d,'india',{'stcg_111a':'-20000','ltcg_112a':'-5000','dividends':'5000','stcg_other':'1000'})
    d=step(d,'foreign',{'foreign_stcg':'4000','foreign_ltcg':'2000','foreign_dividends':'5000','foreign_tax_withheld':'1250'},
           {'fx_reviewed':'yes','withholding':'yes','form67':form67})
    d=step(d,'interest',{'savings_interest':'4000','deposit_interest':'0'})
    d=step(d,'trading',{'vda_profit':'10000','intraday_profit':'5','fno_profit':'0','intraday_turnover':'5'})
    return step(d,'payments',{'tds':'500','tcs':'0'},{'deducted':'yes','collected':'no','extra_payments':'no'})


def test_trading_step_and_slab_rate_fund_gains():
    d=mixed_investor()
    assert 'trading' in describe(d)['steps'] and 'trading' in d.guide.completed
    r=compute(d,load_pack('ay2026-27'),date(2026,7,1))
    n=r['regimes']['new']
    # 8L profession + 5 intraday + 14,000 OS; ST loss 20,000 absorbs 1,000 + 4,000 slab-rate gains;
    # LT loss 5,000 absorbs the 2,000 foreign LTCG. Crypto 10,000 at 30%.
    assert n['total_income']==D('824010')
    assert r['capital_losses']['short_term_unabsorbed']==D('15000') and r['capital_losses']['long_term_unabsorbed']==D('3000')
    line={l['id']:l['amount'] for l in n['trace']}
    assert line['rebate']==line['normal_tax'] and line['special_tax']==D('3000')
    assert r['form']=='ITR-3'
    assert not any('business computation method' in b for b in r['blockers'])


def test_form67_credit_is_capped_at_average_indian_rate():
    d=mixed_investor('yes')
    r=compute(d,load_pack('ay2026-27'),date(2026,7,1))
    n=r['regimes']['new']
    # Tax 3,120 (crypto only) / income 8,24,010 x foreign income 5,000 dividends = Rs 19, far below Rs 1,250 withheld.
    assert n['annual_tax']==D('3120')
    assert n['foreign_credit']==D('19')
    assert d.profile.foreign_tax_reviewed
    no_claim=compute(mixed_investor('no'),load_pack('ay2026-27'),date(2026,7,1))['regimes']['new']
    assert no_claim['foreign_credit']==0


def test_already_filed_return_stops_deadline_nagging():
    from engine.planner import plan
    d=mixed_investor()
    d=step(d,'finish',answers={'already_filed':'yes','income_complete':'yes','reconciled':'yes','compare_old':'no',
                                'filing_date':'2026-07-13','return_kind':'original','audit':'no','filing_required':'yes'})
    pack=load_pack('ay2026-27')
    r=compute(d,pack,date(2026,12,6))
    p=plan(d,r,pack,date(2026,12,6))
    assert p['deadline']['stage']=='filed' and 'before the due date' in p['deadline']['headline']
    assert [s['id'] for s in p['filing_steps']]==['after','revise']
    assert not any(i['id']=='file_now' for i in p['savings'])
    values={(v['schedule'],v['item']):v['amount'] for v in p['portal_values']}
    assert values[('Schedule VDA','Crypto gains (115BBH, 30%)')]==D('10000')
    assert values[('Schedule CG · A6','Short-term gain taxed at slab rates (debt/liquid funds, foreign shares)')]==D('5000')


# --- Brought-forward capital losses (Schedule BFLA / CFL) ---------------------

def test_brought_forward_losses_reduce_gains_and_carry_on():
    from engine.planner import plan
    d=step(ReturnData(),'sources',answers={'residency':'ROR'},sources=['salary','india','foreign'])
    d=step(d,'salary',{'salary':'1500000'})
    d=step(d,'india',{'stcg_111a':'30000','ltcg_112a':'200000','dividends':'0'})
    d=step(d,'foreign',{'foreign_stcg':'0','foreign_ltcg':'10000','foreign_dividends':'0'},{'fx_reviewed':'yes','withholding':'none'})
    assert 'losses' in describe(d)['steps'] and describe(d)['steps'].index('losses')==describe(d)['steps'].index('assets')+1
    pack=load_pack('ay2026-27')
    before=compute(d,pack,date(2026,7,1))['regimes']['new']
    d=step(d,'losses',{'bf_stcl':'6000','bf_ltcl':'11000'},{'has_bf_losses':'yes','bf_on_time':'yes'})
    assert 'losses' in d.guide.completed
    r=compute(d,pack,date(2026,7,1))
    bf=r['capital_losses']['brought_forward']
    # LT loss: 10,000 against foreign LTCG (no exemption) first, then 1,000 against 112A.
    # ST loss: 6,000 against 111A (20%).
    assert bf['long_used']==D('11000') and bf['short_used']==D('6000') and bf['short_remaining']==0
    after=r['regimes']['new']
    special={l['id']:l for l in after['trace']}['special_tax']['inputs']['tax_by_category']
    assert special['111A']==D('4800')          # (30,000 - 6,000) x 20%
    assert special['112']==0                   # foreign LTCG fully absorbed
    assert special['112A']==D('9250')          # (2,00,000 - 1,000 - 1,25,000) = 74,000 x 12.5% = 9,250
    assert before['annual_tax']-after['annual_tax']>0
    assert not any('Brought-forward loss vintage' in b for b in r['blockers'])
    values={(v['schedule'],v['item']):v['amount'] for v in plan(d,r,pack,date(2026,7,1))['portal_values']}
    assert values[('Schedule BFLA','Earlier years’ long-term loss set off this year')]==D('11000')


def test_brought_forward_losses_need_timely_returns():
    d=step(ReturnData(),'sources',answers={'residency':'ROR'},sources=['india'])
    d=step(d,'india',{'stcg_111a':'50000','ltcg_112a':'0','dividends':'0'})
    d=step(d,'losses',{'bf_stcl':'20000','bf_ltcl':'0'},{'has_bf_losses':'yes','bf_on_time':'no'})
    r=compute(d,load_pack('ay2026-27'),date(2026,7,1))
    assert r['capital_losses']['brought_forward']['short_used']==0
    assert any('section 80' in w for w in r['warnings'])
    d=step(d,'losses',answers={'has_bf_losses':'no'})
    assert all(e.amount==0 for e in d.entries if e.category in ('bf_stcl','bf_ltcl'))
    assert 'losses' in d.guide.completed


def test_checks_split_into_actions_and_cautions():
    d=mixed_investor()
    r=compute(d,load_pack('ay2026-27'),date(2026,7,1))
    assert set(r['actions'])|set(r['cautions'])==set(r['blockers']) and not set(r['actions'])&set(r['cautions'])
    from engine.compute import CAUTIONS
    assert all(any(c in x for c in CAUTIONS) for x in r['cautions'])
    assert not any(any(c in x for c in CAUTIONS) for x in r['actions'])
    unverified=load_pack('ay2026-27')['manifest']['status']!='verified'
    assert any('Rules pack is UNVERIFIED' in c for c in r['cautions'])==unverified
    assert any('Final checks' in a for a in r['actions'])


def test_past_filing_date_is_a_todo_unless_already_filed():
    d=mixed_investor()
    d=step(d,'finish',answers={'already_filed':'no','income_complete':'yes','reconciled':'yes','compare_old':'no',
                                'filing_date':'2026-07-13','return_kind':'original','audit':'no','filing_required':'yes'})
    pack=load_pack('ay2026-27')
    r=compute(d,pack,date(2026,12,6))
    assert any('has passed' in a for a in r['actions']) and r['regimes']['new']['final_payable_or_refund'] is None
    d=step(d,'finish',answers={'already_filed':'yes'})
    r=compute(d,pack,date(2026,12,6))
    assert not any('has passed' in a for a in r['actions'])
