"""Rules updates: validated preview, applied with backup, reversible."""
import json
import shutil
from datetime import date

import pytest

from api import rules as rules_module
from api import rules_update as ru


@pytest.fixture
def packs(tmp_path, monkeypatch):
    """Work on a copy of the rules so the real pack is never touched."""
    src = rules_module.PACKS['ay2026-27']
    dest = tmp_path / 'rules' / 'ita1961' / 'ay2026-27'
    shutil.copytree(src, dest)
    monkeypatch.setitem(rules_module.PACKS, 'ay2026-27', dest)
    return dest


def update(**changes):
    return ru.RulesUpdate(format=ru.FORMAT, pack='ay2026-27', title='CBDT extends due date',
                          published=date(2026, 8, 20), source_url='https://incometaxindia.gov.in/circular-test',
                          changes={k: ru.RuleChange(value=v) for k, v in changes.items()})


def test_due_date_extension_preview_apply_undo(packs):
    up = update(business_due='2026-09-15')
    pv = ru.preview(up)
    assert pv['can_apply'] and pv['official_source']
    assert pv['changes'][0]['before'] == '2026-08-31' and pv['changes'][0]['after'] == '2026-09-15'
    assert pv['golden_changed'] == []  # a date change does not alter annual tax

    out = ru.apply(up, today=date(2026, 8, 21))
    pack = rules_module.load_pack('ay2026-27')
    assert pack['rules']['business_due']['value'] == '2026-09-15'
    assert pack['rules']['business_due']['status'] == 'unverified'
    assert pack['manifest']['version'] == '0.1.1' and out['version'] == '0.1.1'
    assert ru.history('ay2026-27')[-1]['changes'] == [{'id': 'business_due', 'before': '2026-08-31', 'after': '2026-09-15'}]

    ru.undo('ay2026-27')
    pack = rules_module.load_pack('ay2026-27')
    assert pack['rules']['business_due']['value'] == '2026-08-31'
    assert pack['manifest']['version'] == '0.1.0'
    with pytest.raises(ValueError, match='no applied update'):
        ru.undo('ay2026-27')


def test_rate_change_shows_golden_case_effect(packs):
    # A higher new-regime standard deduction changes salaried golden cases only.
    pv = ru.preview(update(standard_new='100000'))
    changed = {c['case'] for c in pv['golden_changed']}
    assert 'salary_zero_point' not in changed  # still fully rebated
    assert pv['can_apply']
    slabs = rules_module.load_pack('ay2026-27')['rules']['new_slabs']['value']
    wider = [list(r) for r in slabs]
    wider[0][0] = '500000'
    pv = ru.preview(update(new_slabs=wider))
    assert {'surcharge_50_lakh_edge', 'surcharge_1_crore_edge'} <= {c['case'] for c in pv['golden_changed']}


@pytest.mark.parametrize('changes,message', [
    ({'business_due': '15/09/2026'}, 'YYYY-MM-DD'),
    ({'standard_new': 'seventy five'}, 'number'),
    ({'standard_new': '-1'}, 'negative'),
    ({'new_slabs': [['400000', '0', 'x']]}, 'entries'),
    ({'not_a_rule': '1'}, 'not a rule'),
    ({'business_due': '2026-08-31'}, 'same as the current'),
])
def test_rejects_bad_values(packs, changes, message):
    with pytest.raises(ValueError, match=message):
        ru.preview(update(**changes))


def test_rejects_wrong_format_and_plain_http(packs):
    with pytest.raises(ValueError):
        ru.RulesUpdate(format='other', pack='ay2026-27', title='x x x', source_url='https://incometax.gov.in', changes={'cess': {'value': '0.05'}})
    with pytest.raises(ValueError):
        ru.RulesUpdate(format=ru.FORMAT, pack='ay2026-27', title='x x x', source_url='http://incometax.gov.in', changes={'cess': {'value': '0.05'}})


def test_unofficial_source_warns(packs):
    up = update(cess='0.05')
    up.source_url = 'https://example.com/news'
    pv = ru.preview(up)
    assert pv['warnings'] and not pv['official_source']


def test_example_update_file_is_valid(packs):
    path = rules_module.ROOT / 'rules' / 'updates' / 'EXAMPLE-due-date-extension.json'
    pv = ru.preview(ru.RulesUpdate(**json.loads(path.read_text(encoding='utf-8'))))
    assert pv['can_apply']


def test_approval_verifies_pack_and_any_edit_revokes_it(packs):
    ru.apply(update(cess='0.05'), today=date(2026, 12, 6))  # leaves at least one unverified rule
    out = ru.approve('ay2026-27', 'Test reviewer', 'synthetic evidence', today=date(2026, 12, 7))
    assert 'cess' in out['verified_rules']
    assert out['pack_status'] == 'verified'
    assert rules_module.load_pack('ay2026-27')['manifest']['approval']['reviewer'] == 'Test reviewer'
    ru.apply(update(business_due='2026-09-15'), today=date(2026, 12, 8))
    assert rules_module.load_pack('ay2026-27')['manifest']['status'] == 'unverified'
    with pytest.raises(ValueError, match='reviewer'):
        ru.approve('ay2026-27', ' ', 'x')
