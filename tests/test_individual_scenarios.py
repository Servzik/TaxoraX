"""Common individual filers end to end through the guided interview (synthetic figures)."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute
from engine.guided import GuidedUpdate, apply, describe
from engine.models import ReturnData
from engine.planner import plan

PACK = load_pack('ay2026-27')
ON_TIME = date(2026, 7, 20)


def step(data, name, values=None, answers=None, **kw):
    return apply(GuidedUpdate(data=data, step=name, values=values or {}, answers=answers or {}, **kw))


def finish(d, **answers):
    base = {'already_filed': 'no', 'income_complete': 'yes', 'reconciled': 'yes', 'compare_old': 'yes', 'filing_date': '2026-07-20',
            'return_kind': 'original', 'audit': 'no', 'filing_required': 'yes'}
    base.update(answers)
    return step(d, 'finish', answers=base)


def run(d, today=ON_TIME):
    r = compute(d, PACK, today)
    return r, plan(d, r, PACK, today)


def salaried_with_hra(city='Mumbai'):
    d = step(ReturnData(), 'sources', answers={'residency': 'ROR', 'age': 'under60'}, sources=['salary', 'property'])
    d = step(d, 'salary', {'salary': '2500000', 'employer_nps': '0'})
    d = step(d, 'property', {'self_interest': '200000'}, {'loan_after_1999': 'yes'})
    d = step(d, 'payments', {'tds': '300000', 'tcs': '0'}, {'deducted': 'yes', 'collected': 'no', 'extra_payments': 'no'})
    d = finish(d)
    assert 'deductions' in describe(d)['steps']
    return step(d, 'deductions', {'80c': '150000', '80d_self': '25000', '80d_parents': '50000', '80ccd1b': '50000',
                                  'hra_received': '600000', 'hra_salary': '1250000', 'rent_paid': '720000', 'professional_tax': '2500'},
                {'hra_city': city, 'hra_same_period': 'yes', 'landlord': 'unrelated'})


def test_salaried_comparison_recommends_old_and_choice_applies():
    d = salaried_with_hra()
    r, p = run(d)
    c = p['regimes']
    # HRA = min(6L received, 7.2L rent - 1.25L, 50% of 12.5L in Mumbai) = 5.95L
    assert c['old_items'][0] == {'label': 'HRA exemption', 'amount': D('595000'), 'note': 'Rent you pay, against the HRA in your salary'}
    assert c['cheaper'] == 'old' and c['old_tax'] < c['new_tax'] and c['eligible']
    assert c['chosen'] == 'new' and r['comparison_choice'] == 'new'          # nothing applied until the person chooses
    d = finish(d, regime='old')
    r, p = run(d)
    assert r['comparison_choice'] == 'old' and p['deadline']['regime'] == 'old'
    assert d.profile.old_election_reference == 'Chosen in the return (no business income)'
    values = {v['item']: v['amount'] for v in p['portal_values']}
    assert values['Gross tax liability'] == D(r['regimes']['old']['annual_tax'])


def test_bengaluru_is_not_a_metro_for_ay_2026_27():
    _, p = run(salaried_with_hra('Bengaluru'))
    assert p['regimes']['old_items'][0]['amount'] == D('500000')               # 40% of 12.5L is the limit


def test_old_regime_not_allowed_late_or_without_form_10iea():
    d = finish(salaried_with_hra(), regime='old', filing_date='2026-09-20', return_kind='belated')
    r, p = run(d, date(2026, 9, 20))
    assert r['comparison_choice'] == 'new' and any('only be used in a return filed by the due date' in a for a in r['actions'])
    assert p['regimes']['eligible'] is False
    f = step(ReturnData(), 'sources', answers={'residency': 'ROR'}, sources=['freelance'])
    f = step(f, 'freelance', {'freelance_receipts': '3000000'}, {'method': '44ada', 'eligible': 'yes'})
    with pytest.raises(ValueError, match='Form 10-IEA'):
        finish(f, regime='old')
    f = finish(f, regime='old', form10iea='123456789012345')
    assert f.profile.old_election_reference == '123456789012345'


def test_break_even_for_new_regime_winner():
    d = step(ReturnData(), 'sources', answers={'residency': 'ROR'}, sources=['salary'])
    d = step(d, 'salary', {'salary': '1800000', 'employer_nps': '0'})
    d = step(finish(d), 'deductions', {'80c': '150000'})
    _, p = run(d)
    c = p['regimes']
    assert c['cheaper'] == 'new' and c['break_even'] and c['break_even'] % 1000 == 0
    # adding the break-even amount really makes the old regime no dearer than the new
    d2 = step(d, 'deductions', {'80c': '150000', '80g': str(c['break_even'])})
    r2 = compute(d2, PACK, ON_TIME)['regimes']
    assert r2['old']['annual_tax'] <= r2['new']['annual_tax']


def test_senior_pensioner_with_deposits():
    d = step(ReturnData(), 'sources', answers={'residency': 'ROR', 'age': 'senior'}, sources=['salary', 'interest'])
    d = step(d, 'salary', {'salary': '600000', 'employer_nps': '0'})
    d = step(d, 'interest', {'savings_interest': '20000', 'deposit_interest': '200000'})
    r, p = run(d)
    assert d.profile.age == 'senior'
    old = {l['id']: l for l in r['regimes']['old']['trace']}
    assert old['deductions']['inputs']['80TTA/TTB'] == D('50000')             # 80TTB for seniors covers deposits
    assert r['regimes']['new']['annual_tax'] == 0                              # 7.45L, inside the 12L rebate


def test_landlord_rental_income():
    d = step(ReturnData(), 'sources', answers={'residency': 'ROR'}, sources=['property'])
    d = step(d, 'property', {'rent_annual_value': '360000', 'municipal_tax': '10000', 'let_interest': '100000'}, {'loan_after_1999': 'unknown'})
    r, _ = run(d)
    hp = {l['id']: l['amount'] for l in r['regimes']['new']['trace']}['house_property']
    assert hp == D('145000')                                                  # (3.6L - 10k) x 70% - 1L
    assert d.profile.house_count == 1 and 'property' in d.guide.completed


def test_winnings_and_other_income_without_blocking():
    d = step(ReturnData(), 'sources', answers={'residency': 'ROR'}, sources=['salary', 'other'])
    d = step(d, 'salary', {'salary': '900000', 'employer_nps': '0'})
    d = step(d, 'other', {'family_pension': '0', 'other_income': '20000', 'winnings': '100000'})
    r, _ = run(d)
    special = {l['id']: l for l in r['regimes']['new']['trace']}['special_tax']['inputs']['tax_by_category']
    assert special['winnings'] == D('30000')                                  # flat 30%, rebate does not cover it
    assert not any('does not calculate' in a for a in r['actions'])
    d = step(d, 'other', answers={'other_description': 'Agricultural land sale'})
    assert any('does not calculate' in a for a in compute(d, PACK, ON_TIME)['actions'])


def test_fill_the_portal_is_in_portal_order_with_sources():
    d = finish(salaried_with_hra(), regime='old')
    r, p = run(d)
    rows = p['portal_values']
    assert r['form'] == 'ITR-1 candidate'
    sections = list(dict.fromkeys(x['section'] for x in rows))
    assert sections == ['Personal information', 'Gross total income', 'Total deductions', 'Tax paid', 'Total tax liability']
    by = {x['item']: x for x in rows}
    assert by['Opting out of the new tax regime?']['text'] == 'Yes (old regime)'
    assert by['Gross salary']['source'] == 'prefilled' and by['TDS']['source'] == 'prefilled'
    assert by['HRA exempt under 10(13A)']['amount'] == D('595000') and by['HRA exempt under 10(13A)']['source'] == 'type'
    assert by['Interest on loan (self-occupied)']['amount'] == D('200000')
    assert by['Gross tax liability']['source'] == 'check'
    assert len({x['key'] for x in rows}) == len(rows)                          # stable, unique tick keys
