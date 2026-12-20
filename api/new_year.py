"""Start the next year's rules pack from the current one.

The copy is deliberately conservative:
* every rule is marked ``unverified`` with a note saying where it came from;
* the income period, the statutory due dates and the Schedule FA calendar
  year move forward by the same number of years; nothing else changes, so no
  rate, slab or limit is guessed;
* the golden cases are copied and flagged for re-derivation;
* the pack loads and computes immediately, so the year can be used for
  planning while the Finance Act changes are applied with rules updates.
"""
from datetime import date
import json
import shutil

from engine.period import info, valid

from . import rules as rules_module

# Due-date rules move with the year. Everything else (rates, limits, the
# 31-Jan-2018 grandfathering date, MM-DD instalment days) stays as it is.
SHIFT_FILE = 'due_dates.yaml'


def _shift(iso, years):
    d = date.fromisoformat(iso)
    return d.replace(year=d.year + years).isoformat()


def new_year(source, target, today=None):
    today = today or date.today()
    if source not in rules_module.PACKS:
        raise ValueError('Unknown source pack: ' + source)
    if not valid(target):
        raise ValueError('The new period id must look like ty2027-28 or ay2027-28.')
    if target in rules_module.PACKS:
        raise ValueError(target + ' already exists.')
    src, dst = info(source), info(target)
    if src['kind'] != dst['kind']:
        raise ValueError('Copy within the same Act: an AY pack to an AY pack, or a tax-year pack to a tax-year pack.')
    years = dst['fy0'] - src['fy0']
    if years < 1:
        raise ValueError('The new period must be later than ' + source + '.')

    pack = rules_module.load_pack(source)
    folder = rules_module.PACKS[source]
    dest = folder.parent / target
    shutil.copytree(folder, dest)
    try:
        manifest = json.loads((dest / 'manifest.json').read_text(encoding='utf-8'))
        start, end = _shift(manifest['income_start'], years), _shift(manifest['income_end'], years)
        manifest.update({'id': target, 'income_start': start, 'income_end': end, 'status': 'unverified',
                         'version': '0.1.0', 'last_verified': None, 'label': dst['short'] + ' · copied, unverified',
                         'copied_from': source, 'copied_on': today.isoformat()})
        manifest.pop('approval', None)
        (dest / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        note = (f'Copied from {source} on {today.isoformat()}. Check against the Finance Act and rules for '
                f'{dst["fy_label"]} before relying on it.')
        for file in sorted(dest.glob('*.yaml')):
            doc = json.loads(file.read_text(encoding='utf-8'))
            doc['effective_from'], doc['effective_to'] = start, end
            doc['status'] = 'unverified'
            for rule_id, rule in doc['rules'].items():
                if file.name == SHIFT_FILE and isinstance(rule['value'], str) and len(rule['value']) == 10:
                    rule['value'] = _shift(rule['value'], years)
                if rule_id == 'fa_calendar_year':
                    rule['value'] = str(int(rule['value']) + years)
                rule['status'] = 'unverified'
                rule['note'] = note
            file.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        rules_module.PACKS[target] = dest
        rules_module.load_pack(target)  # must load cleanly
    except Exception:
        rules_module.PACKS.pop(target, None)
        shutil.rmtree(dest, ignore_errors=True)
        raise

    golden_src = rules_module.ROOT / 'tests' / 'golden' / source / 'cases.json'
    golden_dst = rules_module.ROOT / 'tests' / 'golden' / target / 'cases.json'
    copied_golden = False
    if golden_src.exists() and not golden_dst.exists():
        cases = json.loads(golden_src.read_text(encoding='utf-8'))
        cases['review_status'] = (f'COPIED from {source} on {today.isoformat()}: these expected values assume the law did '
                                  f'not change. Re-derive every case for {dst["fy_label"]}.')
        golden_dst.parent.mkdir(parents=True, exist_ok=True)
        golden_dst.write_text(json.dumps(cases, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        copied_golden = True
    shifted = {k: v['value'] for k, v in rules_module.load_pack(target)['rules'].items()
               if v['file'] == SHIFT_FILE or k == 'fa_calendar_year'}
    return {'period': target, 'folder': str(dest), 'income_start': start, 'income_end': end,
            'rules': len(pack['rules']), 'shifted': shifted, 'golden_copied': copied_golden}
