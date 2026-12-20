"""Read a rupee amount the way people write it.

Accepted: 5,00,000 · 500000 · ₹5,00,000 · Rs. 5,00,000 · INR 500000 · 5000/- · 5 lakh · 5L ·
1.2 crore · 1.2 cr · 50k · 50 thousand · -2,000 · −2,000 (typographic minus) · (2,000) (a loss).
Refused, with a reason: words, scientific notation (1e5), NaN, more than two decimal places.
"""
import re
from decimal import Decimal, InvalidOperation

UNITS = {'k': 1000, 'thousand': 1000, 'l': 100000, 'lac': 100000, 'lacs': 100000, 'lakh': 100000, 'lakhs': 100000,
         'cr': 10 ** 7, 'crore': 10 ** 7, 'crores': 10 ** 7}
LIMIT = Decimal('99999999999999')
_CURRENCY = re.compile(r'^(?:₹|rs\.?|inr)\s*', re.I)
_NUMBER = re.compile(r'((?:\d[\d,]*)?\.?\d+)\s*(k|thousand|l|lacs?|lakhs?|cr|crores?)?', re.I)


class AmountError(ValueError):
    pass


def parse_amount(raw, signed=False):
    """'' → None; otherwise a Decimal with at most two decimal places (or AmountError)."""
    s = str(raw if raw is not None else '').strip()
    if not s:
        return None
    s = s.replace('−', '-').replace('–', '-').replace('—', '-').replace(' ', ' ')
    negative = False
    if s.startswith('(') and s.endswith(')'):
        negative, s = True, s[1:-1].strip()
    s = _CURRENCY.sub('', s)
    if s.startswith('-'):
        negative, s = not negative, s[1:].strip()
    elif s.startswith('+'):
        s = s[1:].strip()
    s = _CURRENCY.sub('', s)
    s = re.sub(r'/-$', '', s).strip()
    m = _NUMBER.fullmatch(s)
    if not m or (',' in m.group(1) and not re.fullmatch(r'\d{1,3}(,\d{2,3})*(\.\d+)?|\d+', m.group(1))):
        raise AmountError('Enter an amount in rupees, like 5,00,000 or 5 lakh.')
    try:
        value = Decimal(m.group(1).replace(',', ''))
    except InvalidOperation:
        raise AmountError('Enter an amount in rupees, like 5,00,000 or 5 lakh.') from None
    if m.group(2):
        value *= UNITS[m.group(2).lower()]
    if value == value.to_integral_value():
        value = value.quantize(Decimal('1'))
    elif value.as_tuple().exponent < -2:
        raise AmountError('Use at most two decimal places (paise).')
    if negative and value:
        if not signed:
            raise AmountError('Only a gain or loss can be negative. Remove the minus sign.')
        value = -value
    if abs(value) > LIMIT:
        raise AmountError('That amount is too large. Check for extra digits.')
    return value
