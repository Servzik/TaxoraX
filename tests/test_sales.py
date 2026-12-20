"""Capital gains entered sale by sale (synthetic figures, worked by hand)."""
from datetime import date
from decimal import Decimal as D

import pytest

from api.rules import load_pack
from engine.compute import compute
from engine.guided import GuidedUpdate, apply, describe
from engine.models import Entry, Evidence, ReturnData, Sale
from engine.planner import plan
from engine.sales import evaluate

PACK = load_pack('ay2026-27')
TODAY = date(2026, 3, 1)


def sale(**kw):
    base = {'asset': 'house', 'description': 'Flat in Pune', 'bought': date(2010, 6, 15), 'sold': date(2025, 9, 10),
            'sale_value': D('5000000'), 'cost': D('2000000'), 'expenses': D('50000')}
    base.update(kw)
    return Sale(**base)


def ret(*sales):
    d = ReturnData(sales=list(sales))
    d.profile.residency, d.profile.residency_confirmed = 'ROR', True
    return d


def tax(d, regime='new', today=TODAY):
    r = compute(d, PACK, today)
    return r, {l['id']: l for l in r['regimes'][regime]['trace']}


def test_house_sale_uses_the_cheaper_indexation_option():
    x = evaluate(sale(), PACK)
    assert x['term'] == 'long' and x['category'] == 'ltcg_other'
    assert x['gain'] == D('2950000')                                       # 50L − 20L − 0.5L
    assert x['indexed']['cost'] == D('4502994')                            # 20L × 376 / 167
    assert x['option']['taxable_indexed'] == D('447006') and x['option']['better'] == 'indexed'
    r, t = tax(ret(sale()))
    special = t['special_tax']['inputs']
    # New regime: ₹4L unused basic exemption comes off both computations.
    # 12.5% × 25.5L = 3,18,750 vs 20% × (4,47,006 − 4,00,000) = 9,401 → the lower applies.
    assert special['tax_by_category']['112'] == D('9401')
    assert r['regimes']['new']['annual_tax'] == D('9777')                  # + 4% cess (376)
    _, old = tax(ret(sale()), 'old')
    assert old['special_tax']['inputs']['tax_by_category']['112'] == D('39401')   # 20% × (4,47,006 − 2,50,000)
    assert r['form'].startswith('ITR-2')


def test_54ec_bonds_and_the_six_month_idea():
    r, _ = tax(ret(sale(bonds_54ec=D('1000000'))))
    row = r['sales'][0]
    assert row['exemptions']['54EC'] == D('1000000') and row['taxable'] == D('1950000')
    assert row['option']['taxable_indexed'] == 0
    assert r['regimes']['new']['annual_tax'] == 0
    # Without bonds, sold 1 Dec 2025: on 1 Mar 2026 the 6-month window is still open.
    d = ret(sale(sold=date(2025, 12, 1), sale_value=D('9000000')))
    r = compute(d, PACK, TODAY)
    ideas = {i['id'].split('_' + d.sales[0].id[:8])[0]: i for i in plan(d, r, PACK, TODAY)['savings']}
    assert 'bonds_54ec' in ideas and ideas['bonds_54ec']['saving'] > 0 and '1 Jun 2026' in ideas['bonds_54ec']['title']
    assert 'new_house' in ideas


def test_section_54_house_for_house_and_54f_for_other_assets():
    x = evaluate(sale(new_house=D('2000000')), PACK)
    assert x['exemptions']['54'] == D('2000000') and x['taxable'] == D('950000')
    gold = sale(asset='other', description='Gold coins', bought=date(2015, 4, 1), sale_value=D('2500000'), cost=D('500000'),
                expenses=D('0'), new_house=D('1250000'))
    x = evaluate(gold, PACK)
    assert x['exemptions']['54F'] == D('1000000') and x['taxable'] == D('1000000')   # 20L × 12.5L / 25L
    assert x['option'] is None                                                        # indexation only for land / buildings
    x = evaluate(gold.model_copy(update={'owns_other_houses': True}), PACK)
    assert x['exemptions']['54F'] == 0 and any('54F is not available' in n for n in x['notes'])


def test_stamp_duty_value_replaces_a_low_price_only_above_110_percent():
    plot = dict(asset='land', bought=date(2020, 1, 1), sold=date(2025, 6, 1), sale_value=D('2000000'), cost=D('1000000'), expenses=D('0'))
    assert evaluate(sale(**plot, stamp_value=D('2300000')), PACK)['full_value'] == D('2300000')
    assert evaluate(sale(**plot, stamp_value=D('2150000')), PACK)['full_value'] == D('2000000')


def test_fund_terms_and_section_50aa():
    new_debt = evaluate(sale(asset='debt_fund', bought=date(2023, 6, 1), sold=date(2025, 12, 1), sale_value=D('550000'), cost=D('500000'), expenses=D('0')), PACK)
    assert new_debt['term'] == 'short' and new_debt['deemed_short'] and new_debt['category'] == 'stcg_other'
    old_debt = evaluate(sale(asset='debt_fund', bought=date(2022, 5, 1), sold=date(2025, 6, 1), sale_value=D('550000'), cost=D('500000'), expenses=D('0')), PACK)
    assert old_debt['term'] == 'long' and old_debt['category'] == 'ltcg_other' and old_debt['option'] is None
    equity = evaluate(sale(asset='listed_equity', bought=date(2024, 5, 1), sold=date(2025, 5, 2), sale_value=D('120000'), cost=D('100000'), expenses=D('0')), PACK)
    assert equity['term'] == 'long' and equity['category'] == 'ltcg_112a'          # just over 12 months


def test_grandfathered_equity_needs_and_uses_the_2018_value():
    old = dict(asset='listed_equity', bought=date(2017, 1, 10), sold=date(2025, 5, 5), sale_value=D('400000'), cost=D('100000'), expenses=D('0'))
    x = evaluate(sale(**old), PACK)
    assert x['issues'] and '31 Jan 2018' in x['issues'][0]
    x = evaluate(sale(**old, fmv=D('250000')), PACK)
    assert x['cost_used'] == D('250000') and x['taxable'] == D('150000')
    d = ret(sale(**old, fmv=D('250000')))
    d.entries.append(Entry(category='salary', amount=D('1500000'), evidence=Evidence(confirmed=True)))   # uses up the basic exemption
    r, t = tax(d)
    assert t['special_tax']['inputs']['tax_by_category']['112A'] == D('3125')       # 12.5% × (1.5L − 1.25L)


def test_losses_and_dates_outside_the_year():
    loss = sale(asset='other', description='Unlisted shares', bought=date(2024, 1, 1), sold=date(2025, 7, 1), sale_value=D('100000'), cost=D('300000'), expenses=D('0'))
    gain = sale(asset='debt_fund', bought=date(2024, 1, 1), sold=date(2025, 7, 1), sale_value=D('300000'), cost=D('100000'), expenses=D('0'))
    r, t = tax(ret(loss, gain))
    assert t['capital_gains']['amount'] == 0                                          # 2L short-term loss absorbs 2L short-term gain
    late = sale(sold=date(2026, 4, 2))
    r, _ = tax(ret(late))
    assert any('outside this income year' in a for a in r['actions'])


def test_sales_step_parks_and_restores_with_its_source():
    d = apply(GuidedUpdate(data=ret(sale()), step='sources', answers={'residency': 'ROR'}, sources=['sales']))
    assert 'sales' in describe(d)['steps'] and 'losses' in describe(d)['steps']
    d = apply(GuidedUpdate(data=d, step='sales', answers={'sales_complete': 'yes'}))
    assert 'sales' in d.guide.completed
    d = apply(GuidedUpdate(data=d, step='sources', answers={'residency': 'ROR'}, sources=['salary']))
    assert d.sales == [] and len(d.guide.parked['sales'].sales) == 1
    d = apply(GuidedUpdate(data=d, step='sources', answers={'residency': 'ROR'}, sources=['salary', 'sales']))
    assert len(d.sales) == 1 and 'sales' not in d.guide.parked


def test_fill_the_portal_lists_each_property_sale():
    d = ret(sale(bonds_54ec=D('500000')), sale(description='Flat in Pune', sold=date(2025, 10, 1)))
    r = compute(d, PACK, TODAY)
    rows = plan(d, r, PACK, TODAY)['portal_values']
    items = [x['item'] for x in rows if x['schedule'].startswith('Schedule CG · B1')]
    assert 'Flat in Pune: full value of consideration' in items
    assert 'Flat in Pune: cost of acquisition' in items
    cost = next(x for x in rows if x['item'] == 'Flat in Pune: cost of acquisition')
    assert cost['amount'] == D('2000000') and '₹45,02,994' in cost['note']
    assert 'Flat in Pune: exemption under section 54EC' in items
    assert len({x['key'] for x in rows}) == len(rows)                                # two sales with one name stay distinct


@pytest.mark.parametrize('field', ['sale_value', 'cost'])
def test_negative_amounts_are_rejected(field):
    with pytest.raises(ValueError):
        sale(**{field: D('-1')})


def test_non_resident_property_sale_has_no_indexation_option():
    d = ret(sale())
    d.profile.residency = 'NR'
    r, t = tax(d)
    row = r['sales'][0]
    assert row['option'] is None and any('only for residents' in n for n in row['notes'])
    assert t['special_tax']['inputs']['indexation_relief'] == 0
    # No basic exemption against the gain for a non-resident: 12.5% of the whole 29.5L gain.
    assert t['special_tax']['inputs']['tax_by_category']['112'] == D('368750')
