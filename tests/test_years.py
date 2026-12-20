"""Multiple income years: labels, a new year's pack, and a Tax Year 2026-27 interview."""
import json
import shutil
from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from api import rules as rules_module
from api.app import create_app
from api.new_year import new_year
from engine.compute import compute
from engine.guided import GuidedUpdate, apply, describe
from engine.models import ReturnData, Profile
from engine.period import info, section, valid
from engine.planner import plan


def test_period_labels():
    ay, ty = info('ay2026-27'), info('ty2026-27')
    assert ay['range'] == '1 Apr 2025–31 Mar 2026' and ay['year_line'] == 'FY 2025–26 · AY 2026–27'
    assert ay['fa_year'] == 2025 and ay['portal_year'] == 'Assessment Year 2026–27' and not ay['provisional']
    assert ty['range'] == '1 Apr 2026–31 Mar 2027' and ty['fa_year'] == 2026 and ty['ay_label'] is None
    assert ty['portal_year'] == 'Tax Year 2026–27' and ty['provisional']
    assert section('ay2026-27', '234F') == '234F' and section('ty2026-27', '234F') == '428'
    assert section('ty2026-27', '139(4)') == '263(4)' and section('ty2026-27', '111A') == '111A (1961 numbering)'
    assert valid('ty2027-28') and not valid('ty2027-29') and not valid('fy2026-27')


def test_packs_are_discovered_with_labels():
    years = {y['id']: y for y in rules_module.periods()}
    assert {'ay2026-27', 'ty2026-27'} <= set(years)
    assert years['ty2026-27']['fy_label'] == 'Tax year 2026–27'


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """A private copy of rules/ and tests/golden/ so creating a year never touches the repo."""
    root = tmp_path / 'repo'
    shutil.copytree(rules_module.ROOT / 'rules', root / 'rules', ignore=shutil.ignore_patterns('_backups', '_history'))
    shutil.copytree(rules_module.ROOT / 'tests' / 'golden', root / 'tests' / 'golden')
    monkeypatch.setattr(rules_module, 'ROOT', root)
    monkeypatch.setattr(rules_module, 'PACKS', rules_module.discover(root / 'rules'))
    return root


def test_new_year_copies_shifts_dates_and_marks_unverified(sandbox):
    out = new_year('ty2026-27', 'ty2027-28', today=date(2027, 2, 2))
    assert out['income_start'] == '2027-04-01' and out['income_end'] == '2028-03-31' and out['golden_copied']
    pack = rules_module.load_pack('ty2027-28')
    r = pack['rules']
    assert r['business_due']['value'] == '2028-08-31' and r['belated_end']['value'] == '2028-12-31'
    assert r['revised_end']['value'] == '2029-03-31' and r['fa_calendar_year']['value'] == '2027'
    assert r['grandfather_date']['value'] == rules_module.load_pack('ty2026-27')['rules']['grandfather_date']['value']
    assert r['new_slabs']['value'] == rules_module.load_pack('ty2026-27')['rules']['new_slabs']['value']  # no law guessed
    assert all(v['status'] == 'unverified' for v in r.values())
    assert pack['manifest']['copied_from'] == 'ty2026-27' and pack['manifest']['status'] == 'unverified'
    golden = json.loads((sandbox / 'tests' / 'golden' / 'ty2027-28' / 'cases.json').read_text(encoding='utf-8'))
    assert 'Re-derive' in golden['review_status']
    # A return in the new year computes straight away.
    data = ReturnData(profile=Profile(period='ty2027-28', residency='ROR', residency_confirmed=True))
    data = apply(GuidedUpdate(data=data, step='sources', answers={'residency': 'ROR'}, sources=['salary']))
    data = apply(GuidedUpdate(data=data, step='salary', values={'salary': '1800000'}))
    result = compute(data, pack, date(2028, 7, 1))
    assert result['regimes']['new']['annual_tax'] == D('150800')
    assert result['due_date'] == '2028-07-31'


@pytest.mark.parametrize('source,target,message', [
    ('ty2026-27', 'ty2026-27', 'already exists'),
    ('ty2026-27', 'ay2027-28', 'same Act'),
    ('ty2026-27', 'ty2025-26', 'later'),
    ('ty2026-27', 'ty2027-29', 'look like'),
    ('ty2030-31', 'ty2031-32', 'Unknown source'),
])
def test_new_year_rejects_bad_requests(sandbox, source, target, message):
    with pytest.raises(ValueError, match=message):
        new_year(source, target)


def test_tax_year_2026_27_interview_and_plan():
    pack = rules_module.load_pack('ty2026-27')
    data = ReturnData(profile=Profile(period='ty2026-27'))
    data = apply(GuidedUpdate(data=data, step='sources', answers={'residency': 'ROR'}, sources=['freelance', 'foreign']))
    data = apply(GuidedUpdate(data=data, step='freelance', values={'freelance_receipts': '3000000'}, answers={'method': '44ada', 'eligible': 'yes'}))
    d = describe(data)
    assert d['period']['fy_label'] == 'Tax year 2026–27'
    assert '1 Apr 2026–31 Mar 2027' in d['fields']['freelance_receipts']['help']
    today = date(2026, 12, 7)
    result = compute(data, pack, today)
    assert result['regimes']['new']['total_income'] == D('1500000')
    assert any('Income-tax Act 2025' in b for b in result['blockers'])
    p = plan(data, result, pack, today)
    assert p['period']['portal_year'] == 'Tax Year 2026–27'
    assert p['deadline']['due_date'] == '2027-08-31' and p['deadline']['stage'] == 'on_time'
    assert any('runs until 31 Mar 2027' in n for n in p['deadline']['notes'])
    text = ' '.join(x for s in p['filing_steps'] for x in s['items'])
    assert 'Tax Year 2026–27' in text and '263(1)' in text and 'calendar year 2026' in text
    assert 'Assessment Year' not in text and '2025' not in text
    advance = next(i for i in p['savings'] if i['id'] == 'advance_tax')
    assert advance['horizon'] == 'this_return' and '15 March 2027' in advance['detail'] and '424/425' in advance['title']


def test_new_return_chooses_its_year(tmp_path):
    with TestClient(create_app(tmp_path / 'v.vault'), base_url='http://127.0.0.1:8765') as c:
        session = c.get('/api/session').json()
        c.headers['X-ITR-Token'] = session['token']
        assert {y['id'] for y in session['years']} >= {'ay2026-27', 'ty2026-27'}
        assert c.post('/api/unlock', json={'passphrase': 'synthetic test passphrase', 'create': True}).status_code == 200
        body = c.post('/api/returns', json={'name': 'Next year', 'period': 'ty2026-27'}).json()
        assert body['data']['profile']['period'] == 'ty2026-27'
        assert body['guide']['period']['year_line'] == 'Tax year 2026–27 · Income-tax Act 2025'
        assert body['result']['plan']['period']['fa_year'] == 2026
        assert c.post('/api/returns', json={'name': 'Bad', 'period': 'ty2099-01'}).status_code in (400, 422)


def test_cli_commands_load():
    import subprocess, sys
    for args in (['rules-new-year', '--help'], ['rules-update', '--help']):
        out = subprocess.run([sys.executable, 'cli.py', *args], cwd=rules_module.ROOT, capture_output=True, text=True)
        assert out.returncode == 0, out.stderr
