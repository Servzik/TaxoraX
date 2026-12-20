"""Selected AY 2026-27 totals from official ITR-1 / ITR-3 paths.

This is not whole-return validation, prefill import or a filing adapter.
"""
import json
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from .intake import ParseFailure, money, MAX_BYTES

ROOT = Path(__file__).resolve().parents[1]


def at(doc, path):
    for key in path.split('/'):
        if not isinstance(doc, dict) or key not in doc:
            return None
        doc = doc[key]
    return doc


def extract_portal(body):
    if not body or len(body) > MAX_BYTES:
        raise ParseFailure('Choose an ITR JSON file up to 15 MB.')
    try:
        doc = json.loads(body, parse_float=Decimal)
    except (ValueError, UnicodeDecodeError):
        raise ParseFailure('Invalid JSON.') from None
    if not isinstance(doc, dict) or not isinstance(doc.get('ITR'), dict):
        raise ParseFailure('Expected a prepared ITR JSON with an ITR root. AIS and prefill JSON are not supported here.')
    forms = [key for key in ('ITR1', 'ITR3') if key in doc['ITR']]
    if len(forms) != 1:
        raise ParseFailure('Only a single AY 2026-27 ITR-1 or ITR-3 is supported for total comparison.')
    form = forms[0]
    base = doc['ITR'][form]
    year = at(base, 'Form_' + form + '/AssessmentYear')
    if year != '2026':
        raise ParseFailure('This adapter supports AssessmentYear 2026 (AY 2026-27) only.')
    mappings = json.loads((ROOT/'itr_mapping/ay2026-27/comparison_paths.json').read_text())['forms'][form]
    values, found = {}, {}
    for key, path in mappings.items():
        value = at(base, path)
        if value is not None:
            if isinstance(value, bool) or isinstance(value, (list, dict)):
                raise ParseFailure('A mapped portal total is not numeric.')
            values[key] = str(money(value))
            found[key] = 'ITR/' + form + '/' + path
    if 'total_income' not in values:
        raise ParseFailure('Prepared total income is missing. This may be a prefill or unsupported JSON layout.')
    # Neither a missing refund nor a missing payable is silently made zero.
    taxroot = 'PartB_TTI/' if form == 'ITR3' else ''
    due = at(base, taxroot + 'TaxPaid/BalTaxPayable')
    refund = at(base, taxroot + 'Refund/RefundDue')
    if due is not None and refund is not None:
        if money(due) < 0 or money(refund) < 0 or (money(due) and money(refund)):
            raise ParseFailure('Conflicting payable and refund amounts.')
        values['balance'] = str(money(due) - money(refund))
    return {'period': 'ay2026-27', 'form': form.replace('ITR', 'ITR-'), 'values': values,
            'paths': found, 'document_hash': sha256(body).hexdigest(),
            'notice': 'Selected totals extracted. Confirm the regime and amounts. Original JSON and identity fields are not retained.'}
