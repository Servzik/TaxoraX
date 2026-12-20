"""Labels and dates for an income period, derived from its id.

Two kinds of period exist:

* ``ayYYYY-YY`` – an assessment year under the Income-tax Act, 1961. The
  income is earned in the previous financial year (``ay2026-27`` covers
  1 Apr 2025 – 31 Mar 2026).
* ``tyYYYY-YY`` – a tax year under the Income-tax Act, 2025, which applies
  from 1 April 2026. Income and year coincide (``ty2026-27`` covers
  1 Apr 2026 – 31 Mar 2027) and there is no separate assessment year.

Everything a user reads about "which year" comes from here, so supporting a
new year needs a rules pack, not code changes.
"""
import re

PATTERN = re.compile(r'(ay|ty)(\d{4})-(\d{2})')

# Sections renamed by the Income-tax Act, 2025 that the planner mentions.
# Source: rules/ita2025/ty2026-27/crosswalk.csv (verified rows only).
CROSSWALK_2025 = {'87A': '156', '115BAC': '202', '44ADA': '58', '44AD': '58', '139': '263', '139(1)': '263(1)',
                  '139(4)': '263(4)', '139(5)': '263(5)', '234A': '423', '234B': '424', '234C': '425', '234F': '428'}


def valid(period: str) -> bool:
    m = PATTERN.fullmatch(period or '')
    if not m:
        return False
    start = int(m[2])
    return int(m[3]) == (start + 1) % 100


def info(period: str) -> dict:
    m = PATTERN.fullmatch(period or '')
    if not m or not valid(period):
        raise ValueError('Unknown income period: ' + str(period))
    kind, year = m[1], int(m[2])
    fy0 = year - 1 if kind == 'ay' else year
    fy1 = fy0 + 1
    fy = f'{fy0}–{str(fy1)[2:]}'
    if kind == 'ay':
        ay = f'{fy1}–{str(fy1 + 1)[2:]}'
        return {'id': period, 'kind': 'ay', 'act': '1961', 'fy0': fy0, 'fy1': fy1,
                'range': f'1 Apr {fy0}–31 Mar {fy1}', 'fy_label': f'FY {fy}', 'ay_label': f'AY {ay}',
                'year_line': f'FY {fy} · AY {ay}', 'portal_year': f'Assessment Year {ay}', 'short': f'AY {ay}',
                'fa_year': fy0, 'provisional': False}
    return {'id': period, 'kind': 'ty', 'act': '2025', 'fy0': fy0, 'fy1': fy1,
            'range': f'1 Apr {fy0}–31 Mar {fy1}', 'fy_label': f'Tax year {fy}', 'ay_label': None,
            'year_line': f'Tax year {fy} · Income-tax Act 2025', 'portal_year': f'Tax Year {fy}', 'short': f'Tax year {fy}',
            'fa_year': fy0, 'provisional': True}


def section(period: str, old: str) -> str:
    """Section number as the period's Act numbers it (1961 numbers are the default)."""
    if info(period)['act'] == '2025':
        return CROSSWALK_2025.get(old, old + ' (1961 numbering)')
    return old
