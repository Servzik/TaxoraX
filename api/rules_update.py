"""Reviewed, reversible updates to a tax-rules pack.

Government changes (a due-date extension, a corrected limit, a new slab table)
arrive as a small JSON "update file". Nothing changes until the user has seen
the preview: before/after values, the source, and the effect on every golden
case. Applying writes the rule files, keeps a full backup of the pack, and logs
the change; Undo restores the backup. Changed rules are always marked
``unverified`` until someone reviews them against the official text.

Update file format (``itr-local-rules-update/1``)::

    {
      "format": "itr-local-rules-update/1",
      "pack": "ay2026-27",
      "title": "CBDT extends ITR-3 due date to 15 September 2026",
      "published": "2026-08-20",
      "source_url": "https://incometaxindia.gov.in/...",
      "changes": {"business_due": {"value": "2026-09-15", "note": "Circular 12/2026"}}
    }
"""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import RLock
from typing import Any
from urllib.parse import urlparse
import copy
import json
import shutil

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import rules as rules_module

FORMAT = 'itr-local-rules-update/1'
OFFICIAL_HOSTS = ('incometax.gov.in', 'incometaxindia.gov.in', 'egazette.gov.in', 'indiabudget.gov.in', 'cbdt.gov.in')
_lock = RLock()


class RuleChange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    value: Any
    source_url: str | None = Field(default=None, max_length=500)
    note: str = Field(default='', max_length=500)


class RulesUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    format: str
    pack: str
    title: str = Field(min_length=3, max_length=200)
    published: date | None = None
    source_url: str = Field(max_length=500)
    changes: dict[str, RuleChange] = Field(min_length=1, max_length=80)

    @field_validator('format')
    @classmethod
    def known_format(cls, value):
        if value != FORMAT:
            raise ValueError(f'Unknown update format. Expected "{FORMAT}".')
        return value

    @field_validator('source_url')
    @classmethod
    def https_source(cls, value):
        if not value.startswith('https://'):
            raise ValueError('The source must be an https:// link to the notification, circular or Act.')
        return value


# ------------------------------------------------------------- validation

def _kind(value):
    if value is None:
        return 'none'
    if isinstance(value, list):
        return 'list'
    if isinstance(value, str):
        try:
            date.fromisoformat(value)
            return 'date'
        except ValueError:
            pass
        try:
            number = Decimal(value)
            return 'number' if number.is_finite() else 'text'
        except InvalidOperation:
            return 'text'
    return type(value).__name__


def _check_shape(rule_id, before, after, path=''):
    """The new value must have the same structure as the old one."""
    where = rule_id + path
    old, new = _kind(before), _kind(after)
    if old == 'list':
        if new != 'list' or not after:
            raise ValueError(f'{where}: expected a non-empty list like the current value.')
        template = before[0]
        for i, item in enumerate(after):
            if isinstance(template, list):
                if not isinstance(item, list) or len(item) != len(template):
                    raise ValueError(f'{where}[{i}]: each row needs {len(template)} entries, like the current value.')
                for j, cell in enumerate(item):
                    ok = {_kind(row[j]) for row in before}
                    if _kind(cell) not in ok:
                        raise ValueError(f'{where}[{i}][{j}]: expected {" or ".join(sorted(ok))}.')
            else:
                _check_shape(rule_id, template, item, f'[{i}]')
        return
    if old == 'number' and new != 'number':
        raise ValueError(f'{where}: expected a number written as text, for example "75000".')
    if old == 'date' and new != 'date':
        raise ValueError(f'{where}: expected a date as YYYY-MM-DD.')
    if old == 'number' and Decimal(after) < 0:
        raise ValueError(f'{where}: a negative value is not allowed.')
    if old not in ('number', 'date') and old != new:
        raise ValueError(f'{where}: expected the same kind of value as now ({old}).')


def _official(url):
    host = urlparse(url).hostname or ''
    return any(host == h or host.endswith('.' + h) for h in OFFICIAL_HOSTS)


def _validate(update: RulesUpdate):
    if update.pack not in rules_module.PACKS:
        raise ValueError('Unknown rules pack: ' + update.pack)
    pack = rules_module.load_pack(update.pack)
    changes, warnings = [], []
    for rule_id, change in update.changes.items():
        if rule_id not in pack['rules']:
            raise ValueError(f'"{rule_id}" is not a rule in {update.pack}. New kinds of rule need a code change, not an update file.')
        current = pack['rules'][rule_id]
        _check_shape(rule_id, current['value'], change.value)
        if change.value == current['value']:
            raise ValueError(f'{rule_id}: the new value is the same as the current one.')
        source = change.source_url or update.source_url
        if not source.startswith('https://'):
            raise ValueError(f'{rule_id}: the source must be an https:// link.')
        if not _official(source):
            warnings.append(f'{rule_id}: the source is not an official government website. Check it against the notification itself.')
        changes.append({'id': rule_id, 'file': current['file'], 'before': current['value'], 'after': change.value,
                        'legal_1961': current.get('legal_1961', ''), 'source_url': source, 'note': change.note})
    if update.published and update.published > date.today():
        warnings.append('The publication date is in the future. Check that the change is already in force.')
    return pack, changes, warnings


# ---------------------------------------------------------------- preview

def _golden_cases(pack_id):
    folder = rules_module.ROOT / 'tests' / 'golden' / pack_id
    path = folder / 'cases.json'
    return json.loads(path.read_text(encoding='utf-8'))['cases'] if path.exists() else []


def _golden_taxes(pack, cases):
    from engine.compute import compute
    from engine.models import Entry, Evidence, Profile, ReturnData
    period_end = date.fromisoformat(pack['manifest']['income_end'])
    out = {}
    for case in cases:
        profile = dict(residency='ROR', residency_confirmed=True, income_complete=True, reconciliation_complete=True,
                       audit='no', filing_required='yes', business_expenses_reviewed=True,
                       filing_date=date(period_end.year, 7, 31), return_kind='original', period=pack['manifest']['id'])
        profile.update(case.get('profile', {}))
        data = ReturnData(profile=Profile(**profile), entries=[
            Entry(category=k, amount=Decimal(v), evidence=Evidence(source='golden case', confirmed=True))
            for k, v in case['values'].items()])
        result = compute(data, pack, date(period_end.year, 7, 31))
        out[case['id']] = {'new': result['regimes']['new']['annual_tax'], 'old': result['regimes']['old']['annual_tax']}
    return out


def preview(update: RulesUpdate):
    pack, changes, warnings = _validate(update)
    updated = copy.deepcopy(pack)
    for change in changes:
        updated['rules'][change['id']]['value'] = change['after']
    cases = _golden_cases(update.pack)
    effect, errors = [], []
    try:
        before, after = _golden_taxes(pack, cases), _golden_taxes(updated, cases)
        for case in cases:
            b, a = before[case['id']], after[case['id']]
            if b != a:
                effect.append({'case': case['id'], 'inputs': case['values'],
                               'new_before': b['new'], 'new_after': a['new'], 'old_before': b['old'], 'old_after': a['old']})
    except Exception as exc:  # a value the engine cannot use must never be applied
        errors.append(f'The calculation failed with the new values: {exc}')
    return {'pack': update.pack, 'title': update.title, 'source_url': update.source_url,
            'official_source': _official(update.source_url), 'published': update.published,
            'changes': changes, 'warnings': warnings, 'errors': errors,
            'golden_cases': len(cases), 'golden_changed': effect, 'can_apply': not errors}


# ------------------------------------------------------------ apply / undo

def _paths(pack_id):
    folder = Path(rules_module.PACKS[pack_id])
    base = folder.parent.parent
    return folder, base / '_backups', base / '_history' / f'{pack_id}.json'


def history(pack_id):
    _, _, log = _paths(pack_id)
    return json.loads(log.read_text(encoding='utf-8')) if log.exists() else []


def _write_json(path, doc):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def apply(update: RulesUpdate, today: date | None = None):
    today = today or date.today()
    with _lock:
        result = preview(update)
        if not result['can_apply']:
            raise ValueError('This update cannot be applied: ' + '; '.join(result['errors']))
        folder, backups, log = _paths(update.pack)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        backup = backups / f'{update.pack}-{stamp}'
        backups.mkdir(parents=True, exist_ok=True)
        shutil.copytree(folder, backup)
        try:
            for change in result['changes']:
                path = folder / change['file']
                doc = json.loads(path.read_text(encoding='utf-8'))
                rule = doc['rules'][change['id']]
                rule['value'] = change['after']
                rule['status'] = 'unverified'
                rule['source_url'] = change['source_url']
                rule['note'] = f'Updated {today.isoformat()}: {update.title}. {change["note"]}'.strip()
                _write_json(path, doc)
            manifest_path = folder / 'manifest.json'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            major, minor, patch = (manifest.get('version', '0.0.0').split('.') + ['0', '0'])[:3]
            manifest['version'] = f'{major}.{minor}.{int(patch) + 1}'
            manifest['last_source_review'] = today.isoformat()
            manifest['status'] = 'unverified'
            manifest.pop('approval', None)
            _write_json(manifest_path, manifest)
            rules_module.load_pack(update.pack)  # must still load cleanly
        except Exception:
            shutil.rmtree(folder)
            shutil.copytree(backup, folder)
            raise
        entries = history(update.pack)
        entries.append({'action': 'apply', 'applied_at': datetime.now().isoformat(timespec='seconds'),
                        'title': update.title, 'published': update.published.isoformat() if update.published else None,
                        'source_url': update.source_url, 'backup': backup.name, 'version': manifest['version'],
                        'changes': [{k: c[k] for k in ('id', 'before', 'after')} for c in result['changes']]})
        log.parent.mkdir(parents=True, exist_ok=True)
        _write_json(log, entries)
        return {'applied': True, 'version': manifest['version'], 'changes': result['changes'], 'backup': backup.name}


def undo(pack_id):
    if pack_id not in rules_module.PACKS:
        raise ValueError('Unknown rules pack: ' + pack_id)
    with _lock:
        folder, backups, log = _paths(pack_id)
        entries = history(pack_id)
        undone = {e['backup'] for e in entries if e['action'] == 'undo'}
        target = next((e for e in reversed(entries) if e['action'] == 'apply' and e['backup'] not in undone), None)
        if not target:
            raise ValueError('There is no applied update to undo.')
        source = backups / target['backup']
        if not source.is_dir():
            raise ValueError('The backup for that update is missing; restore the rules folder manually.')
        shutil.rmtree(folder)
        shutil.copytree(source, folder)
        rules_module.load_pack(pack_id)
        entries.append({'action': 'undo', 'applied_at': datetime.now().isoformat(timespec='seconds'),
                        'title': 'Undid: ' + target['title'], 'backup': target['backup']})
        _write_json(log, entries)
        return {'undone': target['title']}


def summary(pack_id):
    pack = rules_module.load_pack(pack_id)
    m = pack['manifest']
    return {'pack': pack_id, 'label': m.get('label', pack_id), 'version': m.get('version'), 'status': m['status'],
            'last_source_review': m.get('last_source_review'), 'format': FORMAT, 'history': history(pack_id),
            'rules': [{'id': k, 'value': v['value'], 'status': v['status'], 'file': v['file'],
                       'legal_1961': v.get('legal_1961', ''), 'note': v.get('note', ''), 'source_url': v['source_url']}
                      for k, v in sorted(pack['rules'].items())]}


# ---------------------------------------------------------------- approval

def approve(pack_id, reviewer, evidence, rule_ids=None, today: date | None = None):
    """Record a human review: mark rules verified and, if every rule is, approve the pack.

    The approval stores the content hash of the rule files, so any later edit
    (including a rules update) automatically drops the pack back to unverified.
    """
    today = today or date.today()
    if not reviewer.strip() or not evidence.strip():
        raise ValueError('Approval needs the reviewer’s name and the evidence that was checked.')
    with _lock:
        pack = rules_module.load_pack(pack_id)
        targets = list(rule_ids) if rule_ids else [k for k, v in pack['rules'].items() if v['status'] != 'verified']
        unknown = [k for k in targets if k not in pack['rules']]
        if unknown:
            raise ValueError('Unknown rule ids: ' + ', '.join(unknown))
        folder, backups, log = _paths(pack_id)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        backup = backups / f'{pack_id}-{stamp}'
        backups.mkdir(parents=True, exist_ok=True)
        shutil.copytree(folder, backup)
        try:
            for file in sorted({pack['rules'][k]['file'] for k in targets}):
                path = folder / file
                doc = json.loads(path.read_text(encoding='utf-8'))
                for k in targets:
                    if k in doc['rules']:
                        doc['rules'][k]['status'] = 'verified'
                        doc['rules'][k]['note'] = (doc['rules'][k].get('note', '') + f' Reviewed {today.isoformat()} by {reviewer}: {evidence}').strip()
                if all(r['status'] == 'verified' for r in doc['rules'].values()):
                    doc['status'] = 'verified'
                _write_json(path, doc)
            checked = rules_module.load_pack(pack_id)
            manifest_path = folder / 'manifest.json'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            all_verified = all(v['status'] == 'verified' for v in checked['rules'].values())
            if all_verified:
                manifest['status'] = 'verified'
                manifest['last_verified'] = today.isoformat()
                manifest['approval'] = {'reviewer': reviewer, 'date': today.isoformat(), 'evidence': evidence,
                                        'content_hash': checked['manifest']['content_hash']}
            _write_json(manifest_path, manifest)
            final = rules_module.load_pack(pack_id)
        except Exception:
            shutil.rmtree(folder)
            shutil.copytree(backup, folder)
            raise
        entries = history(pack_id)
        entries.append({'action': 'apply', 'applied_at': datetime.now().isoformat(timespec='seconds'),
                        'title': f'Approved by {reviewer}: ' + ('whole pack' if all_verified else ', '.join(targets)),
                        'source_url': '', 'backup': backup.name, 'version': manifest.get('version'),
                        'changes': [{'id': k, 'before': 'unverified', 'after': 'verified'} for k in targets]})
        log.parent.mkdir(parents=True, exist_ok=True)
        _write_json(log, entries)
        return {'pack': pack_id, 'verified_rules': targets, 'pack_status': final['manifest']['status']}
