"""Tax audit (44AB), books (44AA), F&O turnover and expenses, brought-forward business losses — worked by hand."""
from datetime import date
from decimal import Decimal as D

from api.rules import load_pack
from engine.compute import compute
from engine.models import Entry, Evidence, ReturnData
from engine.planner import plan

PACK = load_pack('ay2026-27')
T = date(2026, 7, 20)


def ret(entries, answers=None, **profile):
    d = ReturnData(entries=[Entry(category=k, amount=D(str(v)), evidence=Evidence(confirmed=True)) for k, v in entries.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.filing_required, p.return_kind, p.filing_date = 'yes', 'original', T
    for k, v in profile.items():
        setattr(p, k, v)
    d.guide.answers.update(answers or {})
    return d


def run(d):
    r = compute(d, PACK, T)
    return r, plan(d, r, PACK, T)


def items_add_up(p, r):
    rows = p['statement']
    total = sum((x['amount'] for x in rows if x['section'] == 'income' and x['kind'] == 'item'), D(0))
    assert abs(total - D(r['regimes']['new']['total_income'])) <= 10


# ------------------------------------------------------------------ audit decision

def test_fno_turnover_above_10_crore_needs_an_audit():
    r, p = run(ret({'salary': 1200000, 'fno_profit': 400000, 'fno_turnover': 120000000}))
    assert r['audit']['applies'] and '44AB(a)' in r['audit']['reasons'][0]
    assert r['due_date'] == PACK['rules']['audit_due']['value']                      # 31 October
    assert any('A tax audit applies' in c for c in r['cautions']) and r['status'] == 'INCOMPLETE'
    by = {x['item']: x for x in p['portal_values']}
    assert by['Liable for audit (section 44AB)?']['text'] == 'Yes' and by['F&O turnover']['amount'] == D('120000000')
    assert any('audit' in x.lower() for s in p['filing_steps'] for x in s['items'])


def test_fno_turnover_below_10_crore_no_audit_even_with_a_loss():
    r, _ = run(ret({'salary': 1200000, 'fno_profit': -400000, 'fno_turnover': 50000000}))
    assert r['audit']['applies'] is False and r['due_date'] == PACK['rules']['business_due']['value']
    assert not any('Confirm audit' in a for a in r['actions'])


def test_profession_on_actual_accounts_above_50_lakh():
    r, _ = run(ret({'freelance_receipts': 6000000, 'freelance_expenses': 2000000}, business_mode='actual', business_expenses_reviewed=True))
    assert r['audit']['applies'] and '44AB(b)' in r['audit']['reasons'][0]


def test_leaving_44ad_early_means_audit():
    r, _ = run(ret({'fno_profit': 600000, 'fno_turnover': 3000000}, {'ad_optout': 'yes'}))
    assert r['audit']['applies'] and '44AD(4)' in r['audit']['reasons'][0]


def test_missing_facts_become_a_to_do():
    r, _ = run(ret({'salary': 900000, 'fno_profit': 100000}))
    assert any('enter your F&O / intraday turnover' in a for a in r['actions'])
    d = ret({'business_turnover': 30000000, 'business_cash_turnover': 500000})   # 3 crore, not under 44AD: cash share decides
    r, _ = run(d)
    assert any('cash receipts and payments were 5% or less' in a for a in r['actions'])
    r, _ = run(ret({'business_turnover': 30000000, 'business_cash_turnover': 500000}, {'cash_share': 'low'}))
    assert r['audit']['applies'] is False                                           # 3 crore ≤ 10 crore digital limit
    r, _ = run(ret({'business_turnover': 30000000, 'business_cash_turnover': 5000000}, {'cash_share': 'high'}))
    assert r['audit']['applies'] is True                                            # above 1 crore with cash


def test_your_answer_is_kept_but_a_disagreement_is_flagged():
    r, _ = run(ret({'fno_profit': 400000, 'fno_turnover': 120000000}, audit='no'))
    assert r['audit']['applies'] is False and any('Check with a CA' in w for w in r['warnings'])


def test_books_of_account():
    r, _ = run(ret({'fno_profit': 300000, 'fno_turnover': 2000000}))
    assert r['audit']['books'] is True                                              # business income above 2.5 lakh
    r, _ = run(ret({'fno_profit': 50000, 'fno_turnover': 600000}))
    assert r['audit']['books'] is False


# ------------------------------------------------------------------ F&O figures

def test_trading_expenses_reduce_fno_profit():
    r, p = run(ret({'salary': 1000000, 'fno_profit': 500000, 'fno_turnover': 4000000, 'trading_expenses': 50000}))
    # 9,25,000 salary + (5,00,000 − 50,000) = 13,75,000 → 60,000 + 26,250 = 86,250 + 3,450
    assert r['regimes']['new']['annual_tax'] == D('89700') and r['form'] == 'ITR-3'
    items_add_up(p, r)


def test_brought_forward_business_loss_used_against_fno_profit():
    r, p = run(ret({'salary': 1275000, 'fno_profit': 300000, 'fno_turnover': 2000000, 'bf_business_loss': 200000}, {'bf_on_time': 'yes'}))
    # 12,00,000 + (3,00,000 − 2,00,000) = 13,00,000 → 75,000 + 3,000 (no marginal relief: 1 lakh above 12 lakh)
    assert r['regimes']['new']['annual_tax'] == D('78000')
    assert r['business_losses']['carried_forward'] == 0
    assert any(x['label'].startswith('Less: business losses of earlier years') and x['amount'] == D('-200000') for x in p['statement'])
    items_add_up(p, r)
    by = {x['item']: x for x in p['portal_values']}
    assert by['Earlier years’ business loss set off this year']['amount'] == D('200000')


def test_brought_forward_intraday_loss_only_against_intraday_profit():
    r, p = run(ret({'salary': 900000, 'intraday_profit': 50000, 'intraday_turnover': 400000, 'bf_speculative_loss': 80000}, {'bf_on_time': 'yes'}))
    assert r['business_losses']['speculative_carried_forward'] == D('30000')
    assert r['regimes']['new']['total_income'] == D('825000')                       # intraday profit fully absorbed
    items_add_up(p, r)


def test_losses_from_late_returns_are_not_used():
    r, _ = run(ret({'salary': 900000, 'fno_profit': 300000, 'fno_turnover': 2000000, 'bf_business_loss': 200000}, {'bf_on_time': 'no'}))
    assert r['regimes']['new']['total_income'] == D('1125000')                      # 8,25,000 + 3,00,000, nothing set off
