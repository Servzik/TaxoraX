"""Portal observations never become computation inputs or approve tax rules."""
from decimal import Decimal

COMPARISON_FIELDS = {
    'salary': 'Taxable salary',
    'business': 'Taxable business / professional profit',
    'total_income': 'Total taxable income',
    'normal_tax': 'Tax at normal rates',
    'special_tax': 'Tax at special rates',
    'rebate': 'Rebate under section 87A',
    'surcharge': 'Surcharge after marginal relief',
    'cess': 'Health and education cess',
    'annual_tax': 'Tax including cess, before relief / credits',
    'foreign_credit': 'Allowed foreign-tax credit (sections 90 / 91)',
    'payments': 'Total Indian taxes paid / TDS / TCS',
    'interest_234a': 'Interest under section 234A',
    'interest_234b': 'Interest under section 234B',
    'interest_234c': 'Interest under section 234C',
    'fees': 'Total late / revised filing fees',
    'balance': 'Payable (+) or refund (-)',
}


def compare_portal(snapshot, result, period):
    if snapshot.period != period:
        raise ValueError('Portal snapshot and computation income periods differ.')
    lines = {x['id']: x['amount'] for x in result['regimes'][snapshot.regime]['trace']}
    rows = []
    for key, label in COMPARISON_FIELDS.items():
        observed = snapshot.values.get(key)
        calculated = lines.get(key)
        difference = None if observed is None or calculated is None else calculated - observed
        rows.append({'id': key, 'label': label, 'app': calculated, 'portal': observed,
                     'difference': difference, 'status': 'missing' if difference is None else 'match' if difference == 0 else 'difference'})
    compared = [x for x in rows if x['difference'] is not None]
    return {'regime': snapshot.regime, 'source': snapshot.source,
            'matched': sum(x['status'] == 'match' for x in compared),
            'compared': len(compared), 'rows': rows,
            'status': 'differences' if any(x['status'] == 'difference' for x in compared) else 'entered totals match' if compared else 'no totals',
            'notice': 'Exact comparison of entered totals only. Missing fields stay unknown. Matching does not validate the full return or approve the rules pack.'}
