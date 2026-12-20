"""A house-property loss with nothing to absorb it carries forward (section 71B), and the statement still adds up."""
from datetime import date
from decimal import Decimal as D

from api.rules import load_pack
from engine.compute import compute
from engine.models import Entry, Evidence, ReturnData
from engine.planner import plan

PACK = load_pack('ay2026-27')
T = date(2026, 7, 20)


def test_home_loan_interest_with_no_other_income_is_carried_forward():
    d = ReturnData(entries=[Entry(category=k, amount=D(v), evidence=Evidence(confirmed=True)) for k, v in {'self_interest': '106498', 'tds': '5000'}.items()])
    p = d.profile
    p.residency, p.residency_confirmed, p.income_complete, p.reconciliation_complete = 'ROR', True, True, True
    p.filing_required, p.return_kind, p.filing_date, p.self_loan_eligible = 'yes', 'original', T, True
    p.old_election_confirmed, p.old_election_reference = True, 'Chosen in the return (no business income)'
    r = compute(d, PACK, T)
    old = r['regimes']['old']
    assert old['total_income'] == 0 and old['house_loss_unabsorbed'] == D('106498')
    assert not any('House-property losses exceed' in b for b in r['blockers'])
    pl = plan(d, r, PACK, T)
    items = sum((x['amount'] for x in pl['statement'] if x['section'] == 'income' and x['kind'] == 'item'), D(0))
    assert items == 0
    row = next(x for x in pl['portal_values'] if x['item'] == 'House-property loss to carry forward (8 years)')
    assert row['amount'] == D('106498')
