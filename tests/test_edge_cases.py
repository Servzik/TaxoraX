"""Boundaries of the AY 2026-27 rules, each worked by hand (synthetic figures)."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute
from engine.models import Entry, Evidence, ReturnData

PACK = load_pack('ay2026-27')


def ret(entries, filing=date(2026, 7, 20), **profile):
    d = ReturnData(entries=[Entry(category=k, amount=D(str(v)), evidence=Evidence(confirmed=True)) for k, v in entries.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.audit, p.filing_required, p.filing_date = 'no', 'yes', filing
    p.return_kind = 'original' if filing <= date(2026, 8, 31) else 'belated'
    for k, v in profile.items():
        setattr(p, k, v)
    return d


def run(d, regime='new'):
    r = compute(d, PACK, max(d.profile.filing_date, date(2026, 7, 20)))
    return r, r['regimes'][regime]


def lines(res):
    return {l['id']: l['amount'] for l in res['trace']}


# ------------------------------------------------------------------ the ₹12 lakh rebate edge (new regime)

@pytest.mark.parametrize('salary,tax', [
    (1275000, 0),          # taxable exactly 12,00,000: 60,000 slab tax, all rebated
    (1275010, 10),         # 12,00,010: tax may not exceed the 10 rupees above 12 lakh (cess on 10 rounds to 0)
    (1300000, 26000),      # 12,25,000: 63,750 capped at 25,000 + 4% cess
    (1350000, 74100),      # 12,75,000: 71,250 < 75,000 above 12 lakh, so no relief; + 2,850 cess
])
def test_rebate_and_marginal_relief_at_12_lakh(salary, tax):
    _, res = run(ret({'salary': salary}))
    assert res['annual_tax'] == D(tax)


def test_old_regime_rebate_has_no_marginal_relief():
    _, res = run(ret({'salary': 550000}), 'old')
    assert res['annual_tax'] == 0                     # 5,00,000: 12,500 fully rebated
    _, res = run(ret({'salary': 550010}), 'old')
    assert res['annual_tax'] == D('13002')            # 5,00,010: 12,502 + 500 cess, no rebate


# ------------------------------------------------------------------ special rates

def test_rebate_does_not_cover_tax_on_short_term_equity_gains():
    _, res = run(ret({'salary': 775000, 'stcg_111a': 300000}))
    # total 10,00,000 ≤ 12 lakh: slab tax 15,000 rebated; 20% of 3,00,000 = 60,000 stays; + 2,400 cess
    assert res['annual_tax'] == D('62400') and lines(res)['rebate'] == D('15000')


def test_long_term_gain_uses_unspent_basic_exemption_then_the_125_lakh_exemption():
    _, new = run(ret({'ltcg_112a': 600000}))
    assert new['annual_tax'] == D('9750')             # 6L − 4L unused exemption = 2L; −1.25L = 75,000 × 12.5% = 9,375 + 375
    _, old = run(ret({'ltcg_112a': 600000}), 'old')
    assert old['annual_tax'] == D('29250')            # 6L − 2.5L = 3.5L; −1.25L = 2.25L × 12.5% = 28,125 + 1,125


def test_winnings_are_taxed_flat_without_exemption_or_rebate():
    _, res = run(ret({'winnings': 1000000}))
    assert res['annual_tax'] == D('312000')


# ------------------------------------------------------------------ surcharge

def test_six_crore_salary_surcharge_capped_at_25_percent_in_new_regime():
    r, new = run(ret({'salary': 60000000}))
    # 5,99,25,000: 3,00,000 + 30% of 5,75,25,000 = 1,75,57,500; +25% = 2,19,46,875; +4% = 2,28,24,750
    assert new['annual_tax'] == D('22824750')
    old = r['regimes']['old']
    # 5,99,50,000: 1,12,500 + 30% of 5,89,50,000 = 1,77,97,500; ×1.37 = 2,43,82,575; +4% = 2,53,57,878
    assert old['annual_tax'] == D('25357878')


def test_marginal_relief_just_above_50_lakh():
    _, res = run(ret({'salary': 5075010}))
    # 50,00,010: tax 10,80,003; tax + surcharge may not exceed 10,80,000 + 10 → surcharge 7; + 43,200 cess
    assert res['annual_tax'] == D('1123210')


# ------------------------------------------------------------------ age and pensions

def test_senior_and_super_senior_old_regime_slabs():
    _, s = run(ret({'salary': 800000}, age='senior'), 'old')
    assert s['annual_tax'] == D('62400')              # 7,50,000: 10,000 + 50,000 + 4%
    _, ss = run(ret({'salary': 800000}, age='super_senior'), 'old')
    assert ss['annual_tax'] == D('52000')             # 7,50,000: 50,000 + 4%
    _, n = run(ret({'salary': 800000}, age='senior'))
    assert n['annual_tax'] == 0


def test_family_pension_deduction():
    _, res = run(ret({'family_pension': 1500000}))
    # 15,00,000 − 25,000 = 14,75,000 → 60,000 + 41,250 = 1,01,250 + 4,050
    assert res['annual_tax'] == D('105300')


# ------------------------------------------------------------------ house property

def test_house_property_loss_cap_and_new_regime_rules():
    d = ret({'salary': 1500000, 'self_interest': 250000, 'rent_annual_value': 300000, 'let_interest': 500000}, self_loan_eligible=True)
    r, new = run(d)
    old = r['regimes']['old']
    assert lines(old)['house_property'] == D('-490000') and lines(old)['hp_allowed'] == D('-200000')
    assert old['annual_tax'] == D('195000')           # 12,50,000: 1,12,500 + 75,000 + 7,500
    assert lines(new)['hp_allowed'] == 0 and new['annual_tax'] == D('97500')   # 14,25,000: 93,750 + 3,750


# ------------------------------------------------------------------ interest and fees

def test_late_freelancer_without_advance_tax():
    d = ret({'freelance_receipts': 3000000}, filing=date(2026, 10, 15), business_mode='44ada', eligible_profession_confirmed=True)
    _, res = run(d)
    t = lines(res)
    assert res['annual_tax'] == D('109200')           # 15,00,000: 1,05,000 + 4,200
    assert t['interest_234a'] == D('2184')            # Sep + Oct after the 31 Aug due date: 1% × 2
    assert t['interest_234b'] == D('7644')            # April to October: 1% × 7
    assert t['interest_234c'] == D('1092')            # 44ADA: one instalment, 15 March, 1 month
    assert t['fees'] == D('5000')
    assert res['estimated_balance'] == D('125120')


def test_filing_on_the_due_date_versus_one_day_late():
    _, on = run(ret({'salary': 1500000}, filing=date(2026, 7, 31)))
    t = lines(on)
    assert on['annual_tax'] == D('97500') and t['interest_234a'] == 0 and t['fees'] == 0
    assert t['interest_234b'] == D('3900')            # April–July on 97,500
    assert t['interest_234c'] == D('4920')            # 438 + 1,314 + 2,193 + 975
    _, late = run(ret({'salary': 1500000}, filing=date(2026, 8, 1)))
    t = lines(late)
    assert t['interest_234a'] == D('975') and t['interest_234b'] == D('4875') and t['fees'] == D('5000')


# ------------------------------------------------------------------ which form

@pytest.mark.parametrize('entries,form', [
    ({'salary': 5000000}, 'ITR-1 candidate'),                     # 49,25,000 ≤ 50 lakh
    ({'salary': 5075010}, 'ITR-2'),                               # 50,00,010 > 50 lakh
    ({'salary': 900000, 'ltcg_112a': 100000}, 'ITR-1 candidate'), # 112A up to 1.25 lakh is allowed in ITR-1
    ({'salary': 900000, 'ltcg_112a': 130000}, 'ITR-2'),
    ({'salary': 900000, 'stcg_111a': 1000}, 'ITR-2'),
    ({'salary': 900000, 'winnings': 1000}, 'ITR-2'),
])
def test_form_boundaries(entries, form):
    r, _ = run(ret(entries))
    assert r['form'] == form


# ------------------------------------------------------------------ amounts as people type them

from engine.amounts import AmountError, parse_amount  # noqa: E402


@pytest.mark.parametrize('raw,value', [('₹5,00,000', 500000), ('Rs. 500000', 500000), ('INR 5,00,000', 500000), ('5000/-', 5000),
                                       ('5 lakh', 500000), ('5L', 500000), ('1.2 crore', 12000000), ('1.2cr', 12000000), ('50k', 50000),
                                       ('12,00,000.50', D('1200000.50')), ('1,234,567', 1234567), ('-0', 0), ('', None), ('  7,00,000 ', 700000)])
def test_amounts_people_type(raw, value):
    assert parse_amount(raw) == (D(value) if value is not None else None)


@pytest.mark.parametrize('raw', ['(2,000)', '−2,000', '- 2000', '-₹2,000', '₹-2,000', '-2,000'])
def test_losses_people_type(raw):
    assert parse_amount(raw, signed=True) == D('-2000')


@pytest.mark.parametrize('raw,reason', [('1e5', 'like 5,00,000'), ('NaN', 'like 5,00,000'), ('five lakh', 'like 5,00,000'), ('12,0', 'like 5,00,000'),
                                        ('1,00,000.555', 'two decimal places'), ('-5,00,000', 'Remove the minus'), ('9' * 16, 'too large')])
def test_amounts_refused_with_a_reason(raw, reason):
    with pytest.raises(AmountError, match=reason):
        parse_amount(raw)
