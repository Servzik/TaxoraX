"""Put reviewed amounts from a Form 16 or AIS into the return.

The user has already seen and ticked each amount. Each goes through the same
guided-question path as a typed amount, so the usual checks apply (a detailed
record is never overwritten by an annual total) and the evidence records the
document it came from.
"""
from decimal import Decimal, InvalidOperation

from .amounts import AmountError, parse_amount
from .catalog import SIGNED
from .guided import GROUPS, GuidedUpdate, SOURCES, apply as apply_step
from .models import Evidence, ForeignAsset, ReturnData

# question group that owns each amount a document can fill
STEP_OF = {key: step for step, keys in GROUPS.items() for key in keys}
STEP_OF['foreign_tax_withheld'] = 'foreign'


def apply_document(data: ReturnData, values: dict, source: str, holdings: list | None = None) -> ReturnData:
    if not values and not holdings:
        raise ValueError('Tick at least one amount to use.')
    clean = {}
    for key, raw in values.items():
        if key not in STEP_OF:
            raise ValueError('This amount cannot be filled from a document: ' + key)
        try:
            amount = parse_amount(raw, signed=key in SIGNED)
        except AmountError as exc:
            raise ValueError(f'{key}: {exc}') from None
        if amount is None:
            raise ValueError('Enter a valid rupee amount for ' + key)
        clean[key] = str(amount)
    data = data.model_copy(deep=True)
    data.guide.started = True
    by_step = {}
    for key, value in clean.items():
        by_step.setdefault(STEP_OF[key], {})[key] = value
    # Make sure the income type is ticked, so its question appears.
    for step in by_step:
        if step in SOURCES and step not in data.guide.sources:
            data.guide.sources = [k for k in SOURCES if k in set(data.guide.sources) | {step}]
    for step, step_values in by_step.items():
        answers = {}
        if step == 'payments':
            if 'tds' in step_values and Decimal(step_values['tds']) > 0:
                answers['deducted'] = 'yes'
            if 'tcs' in step_values and Decimal(step_values['tcs']) > 0:
                answers['collected'] = 'yes'
        if step == 'deductions':
            data.guide.answers['compare_old'] = 'yes'
        if step == 'foreign' and Decimal(step_values.get('foreign_tax_withheld', '0')) > 0:
            answers['withholding'] = 'yes'
        data = apply_step(GuidedUpdate(data=data, step=step, values=step_values, answers=answers, source=source[:200]))
    if holdings:
        data = _add_holdings(data, holdings, source)
    return data


def _add_holdings(data, holdings, source):
    """Schedule FA rows from a broker report replace earlier rows from the same report."""
    label = source[:200]
    assets = [ForeignAsset(**{k: h[k] for k in ('name', 'country', 'kind', 'opened', 'calendar_year', 'initial_value', 'peak_value',
                                                 'closing_value', 'gross_income', 'gross_proceeds')},
                           fx_evidence='Values already in rupees in the broker’s Schedule FA report',
                           evidence=Evidence(source=label, location='Schedule FA sheet', confirmed=True)) for h in holdings]
    data = data.model_copy(deep=True)
    data.foreign_assets = [a for a in data.foreign_assets if a.evidence.source != label] + assets
    data.profile.foreign_assets = True
    if 'foreign' not in data.guide.sources:
        data.guide.sources = [k for k in SOURCES if k in set(data.guide.sources) | {'foreign'}]
    return apply_step(GuidedUpdate(data=data, step='assets', answers={'holdings_2025': 'yes', 'assets_reviewed': 'yes'}, source=label))
