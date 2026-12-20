"""Deadline status, tax-saving ideas and a personalised filing checklist.

Everything here is derived from an existing ``compute`` result and the rules
pack. What-if savings are measured by re-running the same deterministic engine
on a modified copy of the return, so an estimate never uses a separate
formula. Nothing in this module changes the user's return.
"""
from datetime import date
from decimal import Decimal, ROUND_DOWN

from .models import Entry, Evidence, ReturnData
from .guided import selected_sources
from .lots import add_months
from .period import info as period_info, section as sec

D = Decimal
ZERO = D('0')
PORTAL = 'https://www.incometax.gov.in/iec/foportal/'


def _line(result, regime, key):
    for item in result['regimes'][regime]['trace']:
        if item['id'] == key:
            return item
    return None


def _amount(result, regime, key):
    item = _line(result, regime, key)
    return item['amount'] if item else ZERO


def _inr(value):
    value = D(value).quantize(D('1'))
    sign, digits = ('-' if value < 0 else ''), str(abs(value))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ','.join(groups + [tail])
    return f'{sign}₹{digits}'


def _fmt(day):
    return f'{day.day} {day.strftime("%b %Y")}'


def _regime_for_filing(data, result):
    """The regime the return will actually be filed under."""
    return 'old' if result['old_election_available'] and result['comparison_choice'] == 'old' else 'new'


def _simulate(data, pack, today, mutate, regime):
    """Annual tax after a hypothetical change, using the same engine."""
    from .compute import compute
    copy = data.model_copy(deep=True)
    mutate(copy)
    return compute(copy, pack, today)['regimes'][regime]['annual_tax']


def _entry(category, amount):
    return Entry(category=category, amount=D(amount), label='What-if (not saved)',
                 evidence=Evidence(source='planner simulation', confirmed=True))


# ---------------------------------------------------------------- deadlines

def deadline(data, result, pack, today):
    return _deadline(data, result, pack, today)[0]


def _deadline(data, result, pack, today):
    rules = pack['rules']
    r = lambda key: date.fromisoformat(rules[key]['value'])
    p = data.profile
    due = date.fromisoformat(result['due_date'])
    belated_end, revised_end = r('belated_end'), r('revised_end')
    regime = _regime_for_filing(data, result)
    res = result['regimes'][regime]
    balance = D(res['estimated_balance'])
    if data.guide.answers.get('already_filed') == 'yes':
        filed_on = p.filing_date
        free_until = date.fromisoformat(rules['revised_fee_after']['value'])
        notes = [f'Filing date {_fmt(filed_on)}, taken from Final checks. Make sure it matches your acknowledgement.']
        if today <= revised_end:
            notes.append(f'Found a mistake? You can file a revised return (section {sec(p.period, "139(5)")}) until {_fmt(revised_end)}'
                         + (f', with no fee until {_fmt(free_until)}.' if today <= free_until else '. A fee of ₹1,000 / ₹5,000 now applies.'))
        return {
            'stage': 'filed', 'return_kind': p.return_kind, 'due_date': due.isoformat(),
            'belated_end': belated_end.isoformat(), 'revised_end': revised_end.isoformat(),
            'last_day': None, 'days_left': None,
            'headline': f'Filed on {_fmt(filed_on)}' + (' — before the due date.' if filed_on <= due else f' — after the {_fmt(due)} due date.'),
            'consequences': [], 'notes': notes, 'interest_per_month': ZERO, 'regime': regime, 'if_filed_today': None,
        }, result
    if today <= due:
        stage, kind, last_day = 'on_time', 'original', due
        headline = f'Your return is due by {_fmt(due)}.'
    elif today <= belated_end:
        stage, kind, last_day = 'belated', 'belated', belated_end
        headline = f'The original due date ({_fmt(due)}) has passed. File a belated return by {_fmt(belated_end)}.'
    else:
        stage, kind, last_day = 'updated_only', 'updated', None
        headline = f'The belated-return window closed on {_fmt(belated_end)}. Only an updated return (ITR-U) remains.'
    days_left = (last_day - today).days if last_day else None
    year = period_info(p.period)

    # Re-run the return as if it were filed today, so a stale calculation date
    # or return type does not hide the fee and interest that now apply.
    filed_today, projected = result, None
    if stage != 'on_time':
        from .compute import compute
        copy = data.model_copy(deep=True)
        cp = copy.profile
        cp.filing_date = max(cp.filing_date, today)
        if cp.return_kind in ('original', 'belated'):
            cp.return_kind = kind if kind != 'updated' else cp.return_kind
        mandatory = D(result['regimes']['new']['total_income']) > D(rules['new_slabs']['value'][0][0]) or ((p.foreign_assets or data.foreign_assets) and p.residency not in ('NR', 'RNOR'))
        if cp.filing_required == 'unconfirmed' and mandatory:
            cp.filing_required = 'yes'
        filed_today = compute(copy, pack, today)
        sim = filed_today['regimes'][regime]
        projected = {'filing_date': cp.filing_date.isoformat(), 'fees': sim['fees'], 'interest': sim['interest'],
                     'estimated_balance': sim['estimated_balance'],
                     'assumed_filing_required': cp.filing_required != p.filing_required}

    # Cost of each additional (part) month before filing, using 234A's base.
    interest_line = _line(filed_today, regime, 'interest_234a')
    base = ZERO
    if interest_line and stage != 'on_time':
        unpaid = max(ZERO, D(interest_line['inputs']['assessed_tax']) - D(interest_line['inputs']['advance_tax']))
        base = (unpaid / 100).quantize(D('1'), rounding=ROUND_DOWN) * 100
    per_month = base * D(rules['interest_rate']['value'])

    consequences = []
    if stage != 'on_time':
        fee_line = _line(filed_today, regime, 'fees')
        late_fee = D(fee_line['inputs']['late_fee']) if fee_line else ZERO
        if late_fee:
            consequences.append(f'Late-filing fee under section {sec(p.period, "234F")}: {_inr(late_fee)}.'
                                + (' Your income is above the basic exemption, so filing is mandatory.' if projected and projected['assumed_filing_required'] else ''))
        elif filed_today['regimes'][regime]['total_income'] and p.filing_required != 'yes':
            consequences.append('No 234F fee is shown because filing may not be mandatory for you. If it is, the fee is ₹1,000 (income up to ₹5 lakh) or ₹5,000.')
        if per_month:
            consequences.append(f'Interest under section {sec(p.period, "234A")}: about {_inr(per_month)} for every month or part-month until you file.')
        consequences.append('The old tax regime cannot be chosen in a belated return. The new regime applies.')
        unabsorbed = D(result['capital_losses']['short_term_unabsorbed']) + D(result['capital_losses']['long_term_unabsorbed'])
        if unabsorbed:
            consequences.append(f'Capital losses of {_inr(unabsorbed)} cannot be carried forward from a belated return (section 80).')
        if stage == 'belated':
            consequences.append(f'After {_fmt(belated_end)} only ITR-U is possible. ITR-U adds 25–70% extra tax and cannot claim a refund.')
    notes = []
    income_end = date.fromisoformat(pack['manifest']['income_end'])
    if today <= income_end:
        notes.append(f'{year["fy_label"]} runs until {_fmt(income_end)}. Treat this as a plan: file after the year ends, once AIS and Form 26AS show the whole year.')
    if year['provisional']:
        notes.append(f'{year["fy_label"]} is under the Income-tax Act 2025. Its rules and ITR forms are provisional; dates and schedule names may change.')
    if p.return_kind != kind and p.return_kind in ('original', 'belated'):
        notes.append(f'Final checks says “{p.return_kind}”, but filing on {_fmt(today)} makes this a{"n" if kind in ("original","updated") else ""} {kind} return. Update “Type of return” so the fee and interest are right.')
    if p.filing_date < today:
        notes.append(f'Your calculation date is {_fmt(p.filing_date)}, which has passed. Set it to the day you will actually file so interest and fees are current.')
    if projected:
        balance = D(projected['estimated_balance'])
    if stage == 'belated' and balance < 0:
        notes.append(f'You are due a refund of about {_inr(-balance)}. File by {_fmt(belated_end)}: an updated return (ITR-U) cannot claim a refund.')
    return {
        'stage': stage, 'return_kind': kind, 'due_date': due.isoformat(),
        'belated_end': belated_end.isoformat(), 'revised_end': revised_end.isoformat(),
        'last_day': last_day.isoformat() if last_day else None, 'days_left': days_left,
        'headline': headline, 'consequences': consequences, 'notes': notes,
        'interest_per_month': per_month, 'regime': regime, 'if_filed_today': projected,
    }, filed_today


# ------------------------------------------------------------ the statement

CG_LABELS = {'stcg_111a': 'Short-term gains on Indian shares / equity funds (taxed at 20%)',
             'ltcg_112a': 'Long-term gains on Indian shares / equity funds (12.5% above ₹1.25 lakh)',
             'stcg_other': 'Other short-term gains (debt funds, property, gold; at your slab rate)',
             'ltcg_other': 'Other long-term gains (property, gold, unlisted; 12.5%)',
             'foreign_stcg': 'Short-term gains on foreign shares (at your slab rate)',
             'foreign_ltcg': 'Long-term gains on foreign shares (12.5%)'}


def _bands(income, slabs):
    out, bottom = [], ZERO
    for ceiling, rate in slabs:
        top = income if ceiling is None else min(income, D(ceiling))
        if top > bottom:
            out.append({'from': bottom, 'to': top, 'rate': D(rate), 'tax': ((top - bottom) * D(rate)).quantize(D('1'))})
        if ceiling is None or income <= D(ceiling):
            break
        bottom = D(ceiling)
    return out


def statement(data, result, pack, regime):
    """The computation as a CA would lay it out: income by head, tax, credits, balance.

    Every figure comes from the engine's own trace, so the rows always add up to
    the balance shown.
    """
    rules = pack['rules']
    p = data.profile
    a = {k: D(v) for k, v in result['input_totals'].items()}
    get = lambda k: a.get(k, ZERO)
    line = lambda k: _line(result, regime, k)
    amt = lambda k: D(_amount(result, regime, k))
    rows = []

    def add(section, label, amount, note='', kind='item', head=None):
        rows.append({'section': section, 'label': label, 'amount': D(amount).quantize(D('1')) if amount is not None else None, 'note': note, 'kind': kind, 'head': head})

    # Income
    sal = line('salary')['inputs']
    if get('salary'):
        parts = [f'gross {_inr(sal["gross"])}', f'− standard deduction {_inr(sal["standard_deduction"])}']
        if D(sal['HRA_exemption']): parts.append(f'− HRA {_inr(sal["HRA_exemption"])}')
        if D(sal['professional_tax']): parts.append(f'− professional tax {_inr(sal["professional_tax"])}')
        add('income', 'Salary', amt('salary'), ' '.join(parts), head='salary')
    bl = line('business')['inputs']
    parts = []  # (label, amount, note) for each business activity
    if p.business_mode == '44ada':
        parts.append((f'Freelance / professional income ({sec(p.period, "44ADA")})', max(get('freelance_receipts') * D(rules['ada_profit_rate']['value']), get('presumptive_profit')),
                      f'50% of receipts {_inr(get("freelance_receipts"))}: the other half is treated as your expenses'))
    elif p.business_mode == 'actual':
        parts.append(('Business / professional profit', get('freelance_receipts') - get('freelance_expenses'), f'receipts {_inr(get("freelance_receipts"))} − expenses {_inr(get("freelance_expenses"))}'))
    if D(bl.get('44AD_income', 0)):
        dig, cash = get('business_turnover') - get('business_cash_turnover'), get('business_cash_turnover')
        parts.append((f'Shop / business income ({sec(p.period, "44AD")})', D(bl['44AD_income']), f'6% of digital sales {_inr(dig)}' + (f' + 8% of cash sales {_inr(cash)}' if cash else '')))
    veh = result.get('vehicles') or {}
    if veh.get('rows'):
        k = len(veh['rows'])
        note = f'{k} goods vehicle' + ('s' if k != 1 else '') + ': ₹1,000 per ton a month above 12 tons, ₹7,500 a month for others'
        if veh['lower']:
            note = f'declared below the 44AE amount {_inr(veh["deemed"])}: needs books of account and a tax audit'
        elif D(veh['income']) > D(veh['deemed']):
            note = f'declared above the 44AE amount {_inr(veh["deemed"])}'
        parts.append((f'Goods vehicles ({sec(p.period, "44AE")})', D(veh['income']), note))
    if get('fno_profit'):
        parts.append(('Futures & options', get('fno_profit'), ''))
    if get('intraday_profit'):
        parts.append(('Intraday share trading (speculative)', get('intraday_profit'), ''))
    if get('trading_expenses'):
        parts.append(('Less: other trading expenses', -get('trading_expenses'), 'internet, advisory, software, depreciation'))
    losses_b = line('business_losses')
    cf = D(losses_b['inputs']['business_loss_carried_forward']) if losses_b else ZERO
    scf = D(losses_b['inputs']['speculative_loss_carried_forward']) if losses_b else ZERO
    bf_used = D(bl.get('bf_business_used', 0)) + D(bl.get('bf_speculative_used', 0))
    gross = sum((v for _, v, _ in parts), ZERO)
    if parts and abs(gross - bf_used - D(amt('business'))) <= 1:   # every line adds up: show each activity
        for label, v, note in parts:
            add('income', label, v, note, head='business')
        if bf_used:
            add('income', 'Less: business losses of earlier years (Schedule BFLA)', -bf_used, 'Brought forward from your earlier returns; they only reduce business income', head='business')
    elif parts:  # a loss limit applied somewhere: one net line, each activity named in the note
        add('income', 'Business income after setting off losses', amt('business'),
            ' + '.join(f'{label.split(" (")[0].lower()} {_inr(v)}' for label, v, _ in parts).replace('+ -', '− ').replace('₹-', '₹')
            + (f'; earlier years’ business losses used {_inr(bf_used)}' if bf_used else '')
            + '. Losses reduce other business profit first; an intraday loss only reduces intraday profit.', head='business')
    if losses_b and D(losses_b['amount']):
        add('income', 'Less: business loss set off against interest, rent and slab-rate gains', -D(losses_b['amount']), 'A business loss never reduces salary', head='business')
    if cf or scf:
        add('income', 'Business losses carried forward', ZERO, ' and '.join(x for x in (f'{_inr(cf)} business loss (8 years)' if cf else '', f'{_inr(scf)} intraday loss (4 years)' if scf else '') if x)
            + '. Only if you file by the due date; they reduce business income in later years.', head='business')
    if amt('hp_allowed'):
        left = D(result['regimes'][regime].get('house_loss_not_absorbed', 0))
        add('income', 'House property', amt('hp_allowed') + left, 'rent − municipal tax − 30% − loan interest'
            + (f'. Loss of {_inr(-amt("hp_allowed"))}: {_inr(left)} had no other income to absorb it this year, so it carries forward 8 years (section 71B), if you file by the due date' if left else ''), head='house')
    gains = line('capital_gains')['inputs']
    losses = result['capital_losses']
    for k, v in gains['categories'].items():
        if D(v):
            add('income', CG_LABELS.get(k, k), v, head='gains')
    raw_cg = {k: get(k) for k in CG_LABELS if get(k)}
    if raw_cg:
        made = '; '.join(f'{CG_LABELS[k].split(" (")[0].replace("gains", "gain" if v >= 0 else "loss")}: {_inr(abs(v))}' for k, v in raw_cg.items())
        carried = D(losses['carry_forward_short']) + D(losses['carry_forward_long'])
        note = f'{made}. Losses are set off against gains first'
        note += (f'; {_inr(carried)} of loss is left and carries forward to future years (it does not reduce your other income).' if carried else '.')
        if not any(D(v) for v in gains['categories'].values()):
            add('income', 'Capital gains', ZERO, note, head='gains')
        else:
            rows[-1]['note'] = note
    if get('vda_profit'):
        add('income', 'Crypto profit (VDA)', get('vda_profit'), 'Taxed separately at a flat 30%; crypto losses are ignored', head='special')
    if get('winnings'):
        add('income', 'Winnings (lottery, online games)', get('winnings'), 'Taxed separately at 30%', head='special')
    if get('agri_income'):
        nt = line('normal_tax')['inputs']
        add('income', 'Agricultural income (not taxed)', ZERO,
            f'{_inr(get("agri_income"))} net. ' + ('It is above ₹5,000, so it raises the rate on your other income (see the tax lines).' if nt.get('partial_integration') else 'At ₹5,000 or less, or with other income under the basic exemption, it changes nothing.'))
    other = line('other_sources')['inputs']
    if amt('other_sources'):
        bits = [(lbl, D(other.get(k, 0))) for k, lbl in (('dividends', 'Indian dividends'), ('foreign_dividends', 'foreign dividends'), ('savings_interest', 'savings interest'),
                                                        ('deposit_interest', 'deposit interest'), ('other_interest', 'other interest'), ('family_pension', 'family pension'), ('other_income', 'other income'))]
        add('income', 'Dividends, interest and other income', amt('other_sources'), ' + '.join(f'{lbl} {_inr(v)}' for lbl, v in bits if v), head='other')
    if amt('deductions'):
        add('income', 'Less: deductions (Chapter VI-A)', -amt('deductions'), ', '.join(f'{k} {_inr(v)}' for k, v in line('deductions')['inputs'].items() if D(v)))
    total = line('total_income')
    add('income', 'Total income', amt('total_income'), f'{_inr(total["inputs"]["before_rounding"])} rounded to the nearest ₹10', 'total')

    # Tax
    nt = line('normal_tax')['inputs']
    ordinary = D(nt['ordinary_taxable_income'])
    slabs = rules['new_slabs']['value'] if regime == 'new' else rules['old_slabs_' + p.age]['value']
    agri = D(nt.get('agricultural_income', 0)) if nt.get('partial_integration') else ZERO
    for b in _bands(ordinary + agri, slabs):
        span = f'{_inr(b["from"])} – {_inr(b["to"])}' if b['from'] else f'Up to {_inr(b["to"])}'
        add('tax', f'{span} at {b["rate"] * 100:.0f}%', b['tax'], '', 'band')
    if agri:
        exemption = D(slabs[0][0])
        add('tax', f'Less: tax on agricultural income + basic exemption ({_inr(agri + exemption)})', -sum((b['tax'] for b in _bands(agri + exemption, slabs)), ZERO), '', 'band')
    add('tax', f'Tax at slab rates on {_inr(ordinary)}' + (' (rate raised by agricultural income)' if agri else ''), amt('normal_tax'),
        'Agricultural income is not taxed, but it pushes your other income into higher slabs (partial integration)' if agri else 'Your income other than special-rate gains, crypto and winnings', 'subtotal')
    special = line('special_tax')['inputs']
    after = special['after_basic_exemption']
    rate_note = {'111A': ('stcg_111a', '20%'), '112A': ('ltcg_112a', '12.5% on the part above ₹1.25 lakh'), '112': (None, '12.5%'), 'VDA': ('vda_profit', '30%'), 'winnings': ('winnings', '30%')}
    relief = D(special.get('indexation_relief', 0)).quantize(D('1'))
    for k, v in special['tax_by_category'].items():
        v = D(v) + (relief if k == '112' else ZERO)   # show 12.5% before the indexation relief, which follows as its own line
        if v:
            src, rate = rate_note[k]
            base = after.get(src) if src in after else (get(src) if src else D(after.get('foreign_ltcg', 0)) + D(after.get('ltcg_other', 0)))
            add('tax', {'111A': 'Short-term equity gains', '112A': 'Long-term equity gains', '112': 'Other long-term gains', 'VDA': 'Crypto', 'winnings': 'Winnings'}[k] + f' {_inr(base)} at {rate}', v)
    if relief:
        add('tax', 'Lower tax from the 20%-with-indexation option on property', -relief)
    if amt('rebate'):
        cap = rules['rebate_' + regime + '_threshold']['value']
        add('tax', f'Less: rebate u/s {sec(p.period, "87A")}', -amt('rebate'), f'Total income is up to {_inr(cap)}, so slab tax is waived' + ('; tax on crypto, winnings and special-rate gains is not' if regime == 'new' else ''))
    if amt('surcharge'):
        add('tax', 'Surcharge', amt('surcharge'))
    if amt('cess'):
        add('tax', 'Health & education cess (4%)', amt('cess'), f'4% of {_inr(D(line("cess")["inputs"]["income_tax_after_rebate"]) + D(line("cess")["inputs"]["surcharge"]))}')
    add('tax', 'Tax for the year', amt('annual_tax'), '', 'total')

    # Credits, interest, balance
    ftc = amt('foreign_credit')
    withheld = data.guide.overseas_withholding or ZERO
    if ftc or withheld:
        why = ''
        if withheld and not ftc:
            why = 'Not claimed: Form 67 is answered No' if data.guide.answers.get('form67') == 'no' else 'Indian tax on that income is nil, so there is nothing to credit'
        add('credits', 'Less: foreign-tax credit (US tax, via Form 67)', -ftc, why or f'US tax withheld {_inr(withheld)}; the credit is capped at the Indian tax on that income')
    r89 = line('relief_89')
    if r89 and D(r89['inputs'].get('computed') or 0):
        yrs = r89['inputs']['earlier_years']
        allowed = D(r89['amount'])
        note = (f'Extra tax the arrears cause this year {_inr(D(r89["inputs"]["tax_this_year_with_arrears"]) - D(r89["inputs"]["tax_this_year_without_arrears"]))}'
                f' − extra tax in their own years {_inr(sum((D(y["extra"]) for y in yrs), ZERO))} ({", ".join(y["label"] for y in yrs)})')
        add('credits', 'Less: relief for salary arrears (section 89)', -allowed, note if allowed else f'Not claimed: worth {_inr(r89["inputs"]["computed"])}, but only with Form 10E filed before the ITR')
    for k, label in (('tds', 'TDS'), ('tcs', 'TCS'), ('advance_tax', 'Advance tax paid'), ('self_assessment', 'Self-assessment tax paid')):
        if get(k):
            add('credits', 'Less: ' + label, -get(k))
    for k, label in (('interest_234a', f'Interest for filing late ({sec(p.period, "234A")})'), ('interest_234b', f'Interest for short advance tax ({sec(p.period, "234B")})'),
                     ('interest_234c', f'Interest for late instalments ({sec(p.period, "234C")})'), ('fees', f'Late-filing fee ({sec(p.period, "234F")})')):
        if amt(k):
            add('credits', 'Add: ' + label, amt(k))
    bal = amt('balance')
    add('credits', 'Balance to pay' if bal > 0 else 'Refund due' if bal < 0 else 'Balance', abs(bal), 'Rounded to the nearest ₹10', 'total')
    return rows


def ftc_value(data, result, pack, today):
    """What a Form 67 claim would actually be worth on these figures."""
    withheld = data.guide.overseas_withholding or ZERO
    if not withheld or data.foreign_taxes:
        return None
    from .compute import compute
    regime = _regime_for_filing(data, result)
    claimed = data.guide.answers.get('form67') == 'yes'
    if claimed:
        credit = D(result['regimes'][regime]['foreign_credit'])
    else:
        copy = data.model_copy(deep=True)
        copy.guide.answers['form67'] = 'yes'
        credit = D(compute(copy, pack, today)['regimes'][regime]['foreign_credit'])
    worth = credit >= 100
    advice = (f'Worth it: Form 67 lets you subtract about {_inr(credit)} from your tax.' if worth else
              f'Hardly worth it this year: the credit would be about {_inr(credit)}, because India taxes that income at almost nothing on your figures '
              f'(the rebate covers it). Skipping Form 67 is fine; the US tax of {_inr(withheld)} is simply not recovered.')
    return {'withheld': withheld, 'credit': credit, 'claimed': claimed, 'worth_it': worth, 'advice': advice}


# ------------------------------------------------------------ advance tax

def _floor100(value):
    return (max(ZERO, D(value)) / 100).quantize(D('1'), rounding=ROUND_DOWN) * 100


def advance_tax(data, result, pack, today):
    """Instalment plan for a year whose advance-tax dates are still running.

    Uses the year's own figures (what the person expects to earn) and the dated
    advance-tax payments already entered. None outside the payment window.
    """
    rules = pack['rules']
    n = lambda key: D(rules[key]['value'])
    p = data.profile
    start = date.fromisoformat(pack['manifest']['income_start'])
    a = {k: D(v) for k, v in result['input_totals'].items()}
    trading = a.get('fno_profit', ZERO) or a.get('intraday_profit', ZERO)
    presumptive = (p.business_mode == '44ada' or (bool(a.get('business_turnover')) and p.business_mode != 'actual')) and not trading
    schedule = rules['advance_schedule']['value']
    schedule = schedule[-1:] if presumptive else schedule
    days = [date(start.year + 1 if md.startswith('03') else start.year, int(md[:2]), int(md[3:])) for md, *_ in schedule]
    if not start <= today <= days[-1]:
        return None
    regime = _regime_for_filing(data, result)
    res = result['regimes'][regime]
    assessed = D(_line(result, regime, 'interest_234b')['inputs']['assessed_tax'])
    business = p.business_mode != 'none' or bool(trading)
    year = period_info(p.period)
    base = {'year': year['fy_label'], 'regime': regime, 'annual_tax': D(res['annual_tax']), 'foreign_credit': D(res['foreign_credit']),
            'tds_tcs': a.get('tds', ZERO) + a.get('tcs', ZERO), 'assessed': assessed, 'threshold': n('advance_threshold'),
            'provisional': pack['manifest']['status'] != 'verified'}
    if p.age != 'under60' and not business:
        return {**base, 'needed': False, 'reason': 'Resident senior citizens without business or professional income do not pay advance tax. Pay any balance as self-assessment tax before filing.'}
    if assessed < n('advance_threshold'):
        return {**base, 'needed': False, 'reason': f'Your tax after TDS and TCS is about {_inr(assessed)}, below {_inr(n("advance_threshold"))}, so no advance tax is due. Pay any balance before filing.'}
    payments = sorted((e.date, e.amount) for e in data.entries
                      if e.category == 'advance_tax' and e.role == 'input' and e.evidence.confirmed and e.date)
    paid_total = sum((amt for _, amt in payments), ZERO)
    rate = n('interest_rate')
    rows, next_row = [], None
    for (md, fraction, tolerance, months), day in zip(schedule, days):
        target = (assessed * D(fraction)).quantize(D('1'))
        paid_by = sum((amt for d, amt in payments if d <= day), ZERO)
        if day < today:
            short = max(ZERO, target - paid_by)
            charged = _floor100(short) * rate * D(months) if paid_by < assessed * D(tolerance) else ZERO
            rows.append({'due': day.isoformat(), 'share': D(fraction), 'target': target, 'paid': paid_by, 'pay': ZERO,
                         'status': 'missed' if short else 'done', 'interest': charged})
        else:
            pay = max(ZERO, target - paid_total)
            at_risk = _floor100(pay) * rate * D(months) if paid_total < assessed * D(tolerance) else ZERO
            status = 'done' if not pay else 'next' if next_row is None else 'later'
            row = {'due': day.isoformat(), 'share': D(fraction), 'target': target, 'paid': min(paid_total, target), 'pay': pay,
                   'status': status, 'interest': at_risk, 'days_left': (day - today).days}
            rows.append(row)
            if status == 'next':
                next_row = row
    missed_interest = sum((r['interest'] for r in rows if r['status'] == 'missed'), ZERO)
    due = date.fromisoformat(result['due_date'])
    from .compute import months_inclusive
    b_months = months_inclusive(date.fromisoformat(rules['assessment_start']['value']), due)
    shortfall_b = assessed - paid_total
    interest_b = _floor100(shortfall_b) * rate * D(b_months) if paid_total < assessed * n('advance_paid_tolerance') else ZERO
    notes = []
    if presumptive:
        notes.append(f'With presumptive income ({sec(p.period, "44AD")} / {sec(p.period, "44ADA")}) the whole year’s advance tax is due in one instalment, by {_fmt(days[-1])}.')
    if any(a.get(k, ZERO) for k in ('stcg_111a', 'ltcg_112a', 'stcg_other', 'ltcg_other', 'dividends', 'winnings')) or data.sales:
        notes.append('Tax on capital gains, dividends or winnings is only due from the first instalment date after you receive them. If one came late in the year, no interest applies for the earlier dates; pay its tax by the next date.')
    notes.append('This plan uses the income you entered for the whole year. Update it whenever your expected income changes; the amounts follow.')
    if base['provisional']:
        notes.append(f'{year["fy_label"]}’s rules are not yet confirmed, so treat the amounts as estimates.')
    return {**base, 'needed': True, 'presumptive': presumptive, 'instalments': rows, 'next': next_row, 'paid_total': paid_total,
            'remaining': max(ZERO, assessed - paid_total), 'missed_interest': missed_interest,
            'interest_234b': interest_b, 'months_234b': b_months, 'due_date': due.isoformat(),
            'sections': {'b': sec(p.period, '234B'), 'c': sec(p.period, '234C')},
            'pay_how': f'Portal → e-Pay Tax → New Payment → Income Tax → {year["portal_year"]} → Advance Tax (100). Then add the challan here under Taxes already paid, with its date, so the plan counts it.',
            'notes': notes}


# ------------------------------------------------------------ saving ideas

def _next_instalment(today, presumptive):
    fy_start = today.year if today.month >= 4 else today.year - 1
    schedule = [(date(fy_start + 1, 3, 15), '100%')] if presumptive else [
        (date(fy_start, 6, 15), '15%'), (date(fy_start, 9, 15), '45%'),
        (date(fy_start, 12, 15), '75%'), (date(fy_start + 1, 3, 15), '100%')]
    for day, share in schedule:
        if day >= today:
            return day, share, fy_start
    return schedule[-1][0], schedule[-1][1], fy_start


def savings(data, result, pack, today, info=None):
    rules = pack['rules']
    n = lambda key: D(rules[key]['value'])
    p, a = data.profile, {k: D(v) for k, v in result['input_totals'].items()}
    get = lambda k: a.get(k, ZERO)
    regime = _regime_for_filing(data, result)
    res = result['regimes'][regime]
    tax = D(res['annual_tax'])
    due = date.fromisoformat(result['due_date'])
    late = today > due or p.return_kind == 'belated'
    selected = set(selected_sources(data))
    ideas = []

    def add(key, title, detail, saving=None, horizon='this_return', caution=''):
        ideas.append({'id': key, 'title': title, 'detail': detail,
                      'saving': D(saving).quantize(D('1')) if saving is not None else None,
                      'horizon': horizon, 'caution': caution})

    # 1. Old vs new regime (only when deductions were actually compared).
    compared = data.guide.answers.get('compare_old') == 'yes' or any(get(k) for k in ('80c', '80ccd1b', '80d_self', '80d_parents', 'hra_received', 'self_interest'))
    new_tax, old_tax = D(result['regimes']['new']['annual_tax']), D(result['regimes']['old']['annual_tax'])
    if compared and old_tax < new_tax:
        diff = new_tax - old_tax
        if late:
            add('regime', 'The old regime would have cost less, but a late return cannot use it',
                f'With your deductions the old regime is about {_inr(diff)} cheaper. A belated return must use the new regime. For next year, file by the due date'
                + (' and submit Form 10-IEA before that date (needed with business/professional income).' if p.business_mode != 'none' else '.'),
                diff, 'next_year')
        else:
            add('regime', f'Choose the old regime and save about {_inr(diff)}',
                'Choose the old regime in the return.'
                + (' With business/professional income you must also file Form 10-IEA before the due date.' if p.business_mode != 'none' else ' Salaried taxpayers choose it in the ITR itself, filed by the due date.'),
                diff, caution='Keep proof of every deduction (80C receipts, 80D premiums, rent receipts).')
    elif compared and new_tax < old_tax:
        add('regime', 'The new regime is already your cheaper option',
            f'Even with the deductions you entered, the old regime would cost about {_inr(old_tax - new_tax)} more. No action needed.', None, 'info')

    # 2. 44ADA: declaring more than the minimum / method comparison.
    receipts = get('freelance_receipts')
    if p.business_mode == '44ada' and receipts:
        if get('presumptive_profit') > receipts * n('ada_profit_rate'):
            after = _simulate(data, pack, today, lambda d: setattr(d, 'entries', [e for e in d.entries if e.category != 'presumptive_profit']), regime)
            if tax - after > 0:
                add('ada_minimum', f'Declaring the 44ADA minimum (50%) would save about {_inr(tax - after)}',
                    f'You entered a higher profit of {_inr(get("presumptive_profit"))}. Section 44ADA only requires 50% of receipts ({_inr(receipts * n("ada_profit_rate"))}).',
                    tax - after, caution='Declare a higher figure only if you intend to. It cannot be reduced again after filing.')
        expenses = get('freelance_expenses')
        if expenses > receipts * n('ada_profit_rate'):
            def to_actual(d):
                d.profile.business_mode = 'actual'
                d.profile.business_expenses_reviewed = True
            after = _simulate(data, pack, today, to_actual, regime)
            if tax - after > 0:
                add('actual_method', f'Your real expenses exceed 50%; the actual-profit method could save about {_inr(tax - after)}',
                    f'Your expenses of {_inr(expenses)} are more than half of your receipts. Declaring actual profit below 50% is allowed.',
                    tax - after, caution='Declaring less than 50% requires books of account and a tax audit (section 44AB(e)) once income exceeds the basic exemption. The due date then moves to 31 October. Compare the audit fee with the saving.')
    if p.business_mode == 'actual' and receipts and get('freelance_expenses') < receipts * n('ada_profit_rate'):
        limit = n('ada_digital_limit') if get('cash_receipts') <= receipts * n('ada_cash_limit') else n('ada_base_limit')
        if receipts <= limit:
            def to_ada(d):
                d.profile.business_mode = '44ada'
                d.profile.eligible_profession_confirmed = True
            after = _simulate(data, pack, today, to_ada, regime)
            if tax - after > 0:
                add('use_44ada', f'Switching to 44ADA could save about {_inr(tax - after)}',
                    'Your expenses are under 50% of receipts. Under 44ADA only half of your receipts is taxed, and you do not need to maintain books of account.',
                    tax - after, caution='Only for the professions listed in section 44AA(1), such as engineering, technical consultancy, legal, medical and accountancy. Check that your work qualifies.')

    # 2b. 44AD: digital receipts are taxed on 6% instead of 8%.
    if get('business_cash_turnover') > 0:
        cash = get('business_cash_turnover')
        def go_digital(d):
            for e in d.entries:
                if e.category == 'business_cash_turnover':
                    e.amount = ZERO
        after = _simulate(data, pack, today, go_digital, regime)
        if tax - after > 0:
            add('digital_sales', f'Take payments digitally: about {_inr(tax - after)} a year less tax',
                f'Under 44AD, sales received by UPI, card or bank transfer are taxed on 6% profit, cash sales on 8%. Your {_inr(cash)} of cash sales, received digitally instead, would save about {_inr(tax - after)}'
                + ('. Keeping cash at 5% or less of receipts also raises the 44AD limit from ₹2 crore to ₹3 crore.' if cash > get('business_turnover') * D('0.05') else '.'),
                tax - after, 'next_year')

    # 3. Advance tax: for this year if it is still running, otherwise for the current year.
    i_b, i_c = _amount(result, regime, 'interest_234b'), _amount(result, regime, 'interest_234c')
    assessed = D(_line(result, regime, 'interest_234b')['inputs']['assessed_tax'])
    presumptive = (p.business_mode == '44ada' or (get('business_turnover') and p.business_mode != 'actual')) and not get('fno_profit') and not get('intraday_profit')
    advance_exempt = p.age != 'under60' and p.business_mode == 'none'
    in_year = date.fromisoformat(pack['manifest']['income_start']) <= today <= date.fromisoformat(pack['manifest']['income_end'])
    b_sec, c_sec = sec(p.period, '234B'), sec(p.period, '234C')
    if assessed >= n('advance_threshold') and not advance_exempt:
        day, share, fy = _next_instalment(today, presumptive)
        plan = (f'Pay the whole year’s tax as advance tax by 15 March {fy + 1} (44ADA allows a single instalment).' if presumptive
                else f'Next instalment: {share} of the year’s tax by {_fmt(day)}; the final instalment is due 15 March {fy + 1}.')
        if in_year:
            detail = (f'On these figures your tax for {period_info(p.period)["fy_label"]} is about {_inr(assessed)} after TDS. {plan} '
                      f'Paying on time avoids interest under sections {b_sec}/{c_sec}' + (f' (about {_inr(i_b + i_c)} if you pay only when filing)' if i_b + i_c else '')
                      + '. Pay through e-Pay Tax as “Advance Tax (100)”.')
            add('advance_tax', f'Pay advance tax for this year and avoid {b_sec}/{c_sec} interest', detail, (i_b + i_c) or None, 'this_return')
        else:
            detail = (f'This year you are paying {_inr(i_b + i_c)} interest under sections {b_sec}/{c_sec} because advance tax was not paid. ' if i_b + i_c else '') +                      f'If your FY {fy}–{str(fy + 1)[2:]} income is similar, your tax will be about {_inr(assessed)} after TDS. {plan} Pay it through e-Pay Tax as “Advance Tax (100)”.'
            add('advance_tax', f'Pay advance tax on time and avoid {b_sec}/{c_sec} interest', detail, (i_b + i_c) or None, 'next_year')

    # 4. Filing late: each month adds 234A interest.
    info = info or deadline(data, result, pack, today)
    if info['interest_per_month'] and info['stage'] not in ('on_time', 'filed'):
        add('file_now', f'Pay and file this month to stop about {_inr(info["interest_per_month"])} of interest a month',
            f'Interest under section {sec(p.period, "234A")} runs until the month you file, and a part-month counts as a full month. Paying the remaining tax and filing before the month ends avoids another month of interest.',
            info['interest_per_month'])

    # 5. Indian equity: use the yearly ₹1.25 lakh LTCG exemption.
    if 'india' in selected or get('ltcg_112a') or get('stcg_111a'):
        exemption = n('ltcg_112a_exemption')
        used = max(ZERO, min(exemption, get('ltcg_112a')))
        unused = exemption - used
        fy = today.year if today.month >= 4 else today.year - 1
        add('ltcg_harvest', f'Use your {_inr(exemption)} tax-free long-term gain every year',
            (f'In {period_info(p.period)["fy_label"]} you used {_inr(used)} of the {_inr(exemption)} exemption under section 112A. ' if used else f'You did not use the section 112A exemption in {period_info(p.period)["fy_label"]}. ')
            + f'Before 31 March {fy + 1}, you can sell equity shares or equity funds held over 12 months with gains up to {_inr(exemption)} and buy them back. The gain is tax-free and your cost base rises, so future tax is lower.',
            exemption * n('ltcg_rate') * (1 + n('cess')), 'next_year',
            caution='The saving is the most you could save. Brokerage, STT, exit loads and the 12-month holding clock restarting on repurchase all apply. This is not a recommendation to buy or sell any security.')
    left = D(result['capital_losses'].get('carry_forward_short', 0)) + D(result['capital_losses'].get('carry_forward_long', 0))
    if left:
        fy = today.year if today.month >= 4 else today.year - 1
        add('use_losses', f'You have {_inr(left)} of capital losses to use against future gains',
            f'After this year, {_inr(result["capital_losses"]["carry_forward_short"])} short-term and {_inr(result["capital_losses"]["carry_forward_long"])} long-term loss carry forward. '
            f'Gains you book in FY {fy}–{str(fy + 1)[2:]} are reduced by these losses first, so that much gain is effectively tax-free. Long-term losses only reduce long-term gains. '
            'Each year’s loss expires 8 years after it arose, and the carry-forward only survives if every return is filed by its due date.',
            None, 'next_year')
    special = _line(result, regime, 'special_tax')
    taxed_gains = sum((D(special['inputs']['tax_by_category'][k]) for k in ('111A', '112', '112A')), ZERO) if special else ZERO
    if taxed_gains:
        fy = today.year if today.month >= 4 else today.year - 1
        add('loss_harvest', 'Set realised losses against gains before the year ends',
            f'This year you pay {_inr(taxed_gains)} tax on capital gains. In FY {fy}–{str(fy + 1)[2:]}, any losses you book before 31 March {fy + 1} are set off against that year’s gains. Short-term losses can reduce both short- and long-term gains; unused losses carry forward 8 years if you file on time.',
            None, 'next_year', caution='Only worth doing on positions you would exit anyway. This is not investment advice.')

    # 5b. Property and other long-term sales: 54EC bonds and a new house (54 / 54F).
    rows = {r['id']: r for r in result.get('sales', [])}
    cap54ec = n('s54ec_cap') - sum((x.bonds_54ec for x in data.sales if x.asset in ('house', 'land')), ZERO)
    for sale in data.sales:
        row = rows.get(sale.id)
        if not row or row['term'] != 'long' or row['issues']:
            continue
        left = row['option']['taxable_indexed'] if row['option'] and row['option']['better'] == 'indexed' else row['taxable']
        if left <= 0:
            continue
        if sale.asset in ('house', 'land') and cap54ec > 0:
            last = add_months(sale.sold, int(rules['s54ec_months']['value']))
            if today <= last:
                put = min(left, cap54ec)
                def bonds(d, sid=sale.id, put=put):
                    for x in d.sales:
                        if x.id == sid:
                            x.bonds_54ec = x.bonds_54ec + put
                after = _simulate(data, pack, today, bonds, regime)
                if tax - after > 0:
                    add('bonds_54ec_' + sale.id[:8], f'Buy {_inr(put)} of 54EC bonds by {_fmt(last)} and save about {_inr(tax - after)}',
                        f'The long-term gain on “{row["name"]}” is exempt to the extent you invest it in specified bonds (REC, PFC, IRFC and similar) within 6 months of the sale, up to ₹50 lakh in a year.',
                        tax - after, caution='The bonds are locked in for 5 years and their interest is taxable. This is not investment advice.')
        if today <= due and not sale.new_house and not (sale.asset != 'house' and sale.owns_other_houses):
            house = left if sale.asset == 'house' else row['full_value'] - row['expenses']
            def new_home(d, sid=sale.id, house=house):
                for x in d.sales:
                    if x.id == sid:
                        x.new_house = house
            after = _simulate(data, pack, today, new_home, regime)
            if tax - after > 0:
                section_no = '54' if sale.asset == 'house' else '54F'
                add('new_house_' + sale.id[:8], f'Reinvest in a house (section {section_no}) and save up to {_inr(tax - after)}',
                    (f'Buying a residential house for {_inr(house)} or more' if sale.asset == 'house' else f'Putting the whole sale amount ({_inr(house)}) into a residential house')
                    + ' within 2 years of the sale (or building one within 3 years) makes the gain tax-free. If you have not bought it by the due date, deposit the amount in a Capital Gains Account Scheme at a bank before filing.',
                    tax - after, caution='Only one new house in India. Selling it within 3 years brings the tax back. Section 54F needs the whole net sale amount invested for a full exemption, and you must not own more than one other house.')

    # 5c. Crypto sold but no TDS entered: exchanges deduct 1% (194S) on every sale.
    if get('vda_profit') > 0 and not get('tds'):
        add('crypto_tds', 'Claim the 1% TDS your crypto exchange deducted',
            f'Indian exchanges deduct 1% TDS (section {sec(p.period, "194S")}) on every crypto sale, even a loss-making one. It is your money: entered under Taxes already paid → TDS, it reduces what you pay. '
            'Find it in the exchange’s tax report (the “TDS deducted” column) or in Form 26AS under the exchange’s company name (Bitcipher Labs LLP is CoinSwitch).',
            None, 'this_return')

    # 6. Foreign tax credit not yet claimed.
    withheld = data.guide.overseas_withholding or ZERO
    foreign_income = get('foreign_dividends')
    claimed = data.guide.answers.get('form67') == 'yes' or any(c.evidence.confirmed and c.form67_ready for c in data.foreign_taxes)
    if withheld and foreign_income and not claimed and tax:
        total = D(res['total_income']) or D('1')
        indian_on_it = foreign_income * tax / total
        credit = min(withheld, indian_on_it)
        if credit >= 100:
            add('ftc', f'Claim credit for tax withheld abroad: up to about {_inr(credit)}',
                f'Overseas tax of {_inr(withheld)} was withheld on your dividends. Under Rule 128, India gives credit up to the Indian tax on that income (about {_inr(indian_on_it)} at your average rate). File Form 67 with your broker tax statement before the ITR, then claim the credit in Schedule TR / FSI.',
                credit, caution='Form 67 must be filed before you file the return. US brokers usually withhold 25% from Indian residents who have a W-8BEN on file (the India–US treaty rate). The credit can never be more than the Indian tax on that income.')
    if 'foreign' in selected and not get('tcs') and data.guide.answers.get('collected') == 'unknown':
        add('tcs', 'Check Form 26AS for TCS on money you sent abroad',
            'Banks collect TCS on overseas remittances above ₹10 lakh a year (for example, funding a US broker account). That TCS is your tax credit. Enter it under Taxes already paid so it is not lost.', None, 'this_return')

    # 7. Salaried: employer NPS under the new regime (80CCD(2), 14%).
    salary = get('salary')
    if salary and not get('employer_nps') and D(result['regimes']['new']['ordinary_income']) > n('rebate_new_threshold'):
        contribution = (salary * D('0.10')).quantize(D('1000'), rounding=ROUND_DOWN)
        if contribution:
            def nps(d):
                d.entries = d.entries + [_entry('employer_nps', contribution), _entry('nps_salary', salary)]
            after = _simulate(data, pack, today, nps, 'new')
            gain = new_tax - after
            if gain > 0:
                add('employer_nps', f'Ask your employer for NPS under 80CCD(2): about {_inr(gain)} a year saved',
                    f'The employer’s NPS contribution (up to 14% of basic + DA) is deductible even in the new regime. As an example, restructuring {_inr(contribution)} of your salary this way would cut your tax by about {_inr(gain)}.',
                    gain, 'next_year', caution='The money is locked in NPS until retirement. The example assumes your basic + DA is high enough for this contribution.')

    order = {'this_return': 0, 'next_year': 1, 'info': 2}
    ideas.sort(key=lambda x: (order[x['horizon']], -(x['saving'] or ZERO)))
    return ideas


# --------------------------------------------------------- filing checklist

def filing_steps(data, result, pack, today, info=None):
    p = data.profile
    a = {k: D(v) for k, v in result['input_totals'].items()}
    get = lambda k: a.get(k, ZERO)
    info = info or deadline(data, result, pack, today)
    regime = info['regime']
    res = result['regimes'][regime]
    balance = D(res['estimated_balance'])
    selected = set(selected_sources(data))
    form = result['form'].replace(' candidate', '')
    foreign = ('foreign' in selected or bool(data.foreign_assets) or p.foreign_assets) and p.residency not in ('NR', 'RNOR')
    year = period_info(p.period)
    section = {'original': sec(p.period, '139(1)') + ' – On or before due date', 'belated': sec(p.period, '139(4)') + ' – Belated',
               'updated': 'Updated return'}[info['return_kind']]
    steps = []

    def step(key, title, items, when=''):
        steps.append({'id': key, 'title': title, 'items': items, 'when': when})

    if info['stage'] == 'filed':
        step('after', 'After filing', [
            'Download the acknowledgement (ITR-V) from e-File → Income Tax Returns → View Filed Returns, and check it says “e-Verified”.',
            'Watch your email for the section 143(1) intimation. Compare its “As computed” column with your return; a difference means an adjustment or demand.',
            'If there is a demand, pay it through e-Pay Tax (Regular Assessment Tax 400) or reply to it under Pending Actions → Response to Outstanding Demand.',
            'Respond to any “defective return” notice under 139(9) within the time given.',
            'Keep all documents and this app’s worksheet for at least 6 years.'])
        step('revise', 'If you find a mistake', [
            f'File a revised return under section 139(5) by {_fmt(date.fromisoformat(info["revised_end"]))}. It replaces the original completely, so fill in every schedule again.',
            'Pay any extra tax first (Self-Assessment Tax 300), then add the challan in Schedule IT.',
            'Quote the original acknowledgement number and filing date in Part A – General.'])
        return steps

    docs = ['Annual Information Statement (AIS) and Taxpayer Information Summary (TIS): portal → Services → AIS.',
            'Form 26AS (TDS / TCS / tax paid): portal → e-File → Income Tax Returns → View Form 26AS.']
    if 'business' in selected:
        docs.append(f'Sales for {year["range"]} split into digital and cash receipts (GST returns or your billing app), and 31 Mar {year["fy1"]} figures: cash in hand, bank balance, amounts customers owe you, amounts you owe suppliers, and stock. ITR-4 asks for these even under 44AD.')
    if data.vehicles:
        docs.append('Goods vehicles: each registration certificate (RC) for the gross vehicle weight and registration number, and the purchase or sale dates (or the hire-purchase, lease or hire agreement) for the months you had each one.')
    if (result.get('audit') or {}).get('applies'):
        docs.append('Tax audit: your books of account (cash book, bank book, ledger), the broker contract notes and P&L, and the expense bills. Give them, with the CA hand-off pack from this app, to a chartered accountant early: the audit report is due a month before the 31 October return date.')
    if 'freelance' in selected or p.business_mode != 'none':
        docs.append(f'Invoices and bank credits for {year["range"]}, plus your 31 Mar {year["fy1"]} bank balance, cash in hand, unpaid invoices (sundry debtors) and unpaid bills (creditors). 44ADA filers must report these balances.')
    if 'salary' in selected or get('salary'):
        docs.append('Form 16 from every employer.' + (' For salary arrears: the employer’s statement of which years they relate to, and each of those years’ ITR or computation for its total income.' if data.arrears else ''))
    if 'india' in selected:
        docs.append('Broker Tax P&L (capital gains), the scrip-wise long-term statement for Schedule 112A, and the dividend report.')
    if foreign:
        docs.append(f'Foreign broker statements for calendar year {year["fa_year"]} (1 Jan – 31 Dec): opening, peak and closing values, dividends, sale proceeds and Form 1042-S or the tax-withholding statement. These are needed for Schedule FA and Form 67.')
    if 'interest' in selected:
        docs.append('Interest certificates from each bank / post office.')
    if p.residency in ('NR', 'RNOR'):
        docs.append('Your passport (entry and exit stamps) or travel record, to count the days in India this year and in earlier years: the return asks for them.'
                    + (' For a lower tax-treaty rate: a Tax Residency Certificate from your country of residence and Form 10F filed on the portal.' if p.residency == 'NR' else ''))
    if any(x.asset in ('house', 'land') for x in data.sales):
        docs.append('For each property sold: sale deed and purchase deed, the stamp-duty value, improvement bills, brokerage / legal fee receipts, the buyer’s name, PAN and share, and the 1% TDS certificate (Form 16B) from the buyer. Proof of any new house or 54EC bonds bought.')
    elif data.sales:
        docs.append('Capital-gains statements from your fund house / CAMS / KFintech or broker for the funds and assets you sold.')
    step('gather', 'Collect your documents', docs)

    step('reconcile', 'Match your figures with AIS and 26AS', [
        'Every income line in AIS should appear in your return. If AIS shows something wrong, submit feedback on it in the AIS screen.',
        'TDS and TCS you claim must match Form 26AS. A missing credit means the deductor has not filed; ask them to correct it.',
        'Tick “I checked the amounts against my bank / broker reports and AIS / 26AS” in Final checks once done.'])

    if data.arrears:
        step('form10e', 'File Form 10E before the return (salary arrears relief)', [
            f'Portal → e-File → Income Tax Forms → File Income Tax Forms → Form 10E, {year["portal_year"]}.',
            'Annexure I: enter, for each earlier year, its total income and the arrears that belong to it (as in “Salary” here).',
            'Submit and e-verify Form 10E first. Then claim the same relief in the ITR (Relief u/s 89); without Form 10E the department disallows it.'])
    if foreign and data.guide.overseas_withholding:
        step('form67', 'File Form 67 before the return (foreign tax credit)', [
            f'Portal → e-File → Income Tax Forms → File Income Tax Forms → Form 67, {year["portal_year"]}.',
            'Attach the foreign broker’s tax statement / Form 1042-S showing the tax withheld.',
            'Submit and e-verify Form 67 before you submit the ITR, or the credit can be refused.'])

    pay_items = []
    if balance > 0:
        interest, fees = D(res['interest']), D(res['fees'])
        split = f' That is roughly {_inr(balance - interest - fees)} tax, {_inr(interest)} interest and {_inr(fees)} fee.' if interest or fees else ''
        grows = ' Interest grows each month you wait.' if info['interest_per_month'] else ''
        pay_items = [
            f'Amount to pay if you file on {_fmt(today if info["if_filed_today"] else p.filing_date)}: about {_inr(balance)}, after the TDS/TCS you entered.{split}{grows}',
            f'Portal → e-File → e-Pay Tax → New Payment → Income Tax → {year["portal_year"]} → Type of payment: Self-Assessment Tax (300).',
            'Enter the tax, interest and fee amounts in their separate boxes on the challan. Pay by net banking, UPI or debit card.',
            'Save the challan receipt (BSR code, date, challan number). The return pre-fills it in Schedule IT after a day or two; otherwise enter it yourself.',
            'Pay before you submit the return. A return with tax still unpaid is treated as defective.']
    elif balance < 0:
        pay_items = [f'No tax to pay. You should get a refund of about {_inr(-balance)}.',
                     'Portal → Profile → My Bank Account: make sure the refund account is pre-validated and has PAN linked.']
    else:
        pay_items = ['Nothing left to pay on the current figures.']
    step('pay', 'Pay the remaining tax (or check your refund account)', pay_items)

    file_items = [
        f'Log in to {PORTAL} with your PAN and password (or Aadhaar OTP).',
        f'e-File → Income Tax Returns → File Income Tax Return → {year["portal_year"]} → Online → Individual.',
        f'Choose {form}. Filing section: {section}.' + (' Form names and sections for this year are provisional until the department publishes them.' if year['provisional'] else ''),
        'Check the pre-filled personal details, address and bank accounts.',
        f'Regime: {"new regime (the default; a belated return cannot use the old regime)" if regime == "new" else "old regime (only valid with a timely return and, with business income, Form 10-IEA)"}.']
    if p.business_mode == '44ada':
        file_items.append(f'Nature of business: pick the profession code that matches your work. Gross receipts {_inr(get("freelance_receipts"))} go in the 44ADA row of Part A-P&L (no-accounts case) and Schedule BP; declared profit {_inr(_amount(result, regime, "business"))}.')
    if 'salary' in selected:
        file_items.append('Schedule S: copy each employer’s figures from Form 16 Part B.')
    if 'india' in selected or 'foreign' in selected or data.sales:
        file_items.append('Schedule CG and Schedule 112A: enter gains from your broker reports; sale-wise rows are needed for 112A.')
    if any(x.asset in ('house', 'land') for x in data.sales):
        file_items.append('Schedule CG, land or building: one block per property, with the buyer’s details, the address and the 54 / 54F / 54EC working. The 1% TDS the buyer deducted appears in Schedule TDS3 (Form 16B / 26QB).')
    if 'interest' in selected or get('dividends') or get('foreign_dividends'):
        file_items.append('Schedule OS: interest and gross dividends (before any tax withheld).')
    if foreign:
        file_items.append(f'Schedule FA (calendar year {year["fa_year"]}): every foreign account and holding, even with no sale. Schedule FSI and TR: foreign income and tax credit. Leaving out foreign assets can attract a penalty under the Black Money Act, even when no tax is due.')
    file_items.append('Schedule TDS/TCS/IT: check that every credit and your self-assessment challan appear.')
    if p.return_kind == 'updated' and result.get('updated_return'):
        up = result['updated_return']
        step('itru', 'Pay first, then file the updated return (ITR-U)', [
            f'Pay {_inr(up["payable"])} through e-Pay Tax as self-assessment tax (300) for this assessment year. That covers the tax, interest, fee and the {D(up["rate"]) * 100:.0f}% additional tax.',
            'Then file it: e-File → Income Tax Returns → File Income Tax Return → this assessment year → “Updated return under section 139(8A)”. Choose the reason for updating (income not reported, wrong head of income, and so on).',
            'Enter the challan details in the ITR-U. One updated return is allowed per year, so check every figure first.'])
    step('fill', f'Fill {form} on the portal', file_items, 'Use “Fill the portal” above: copy each value and tick it off.')

    step('compare', 'Compare the portal totals with this app', [
        f'Part B-TI total income should be about {_inr(res["total_income"])}; Part B-TTI tax liability about {_inr(res["annual_tax"])}.',
        'Use “Enter portal totals” on the estimate screen to compare each line.',
        'Investigate any difference before you submit. It usually means a missing income line or credit.'])

    step('submit', 'Validate, preview and submit', [
        'Click Proceed to Validation and fix any errors the portal lists.',
        'Preview the return, download the PDF for your records, then Proceed to Verification.'])

    step('verify', 'E-verify within 30 days', [
        'Choose e-Verify now → Aadhaar OTP (mobile linked to Aadhaar), net banking or a bank/demat EVC.',
        'An unverified return is treated as never filed. If you verify after 30 days, the return counts as filed on the verification date, which can make it late.'],
        'Same day is best')

    step('after', 'After filing', [
        'Download the acknowledgement (ITR-V) from e-File → Income Tax Returns → View Filed Returns.',
        'Watch your email for the section 143(1) intimation. It compares your figures with the department’s figures.',
        'Respond to any “defective return” notice under 139(9) within the time given.',
        'Keep all documents and this app’s worksheet for at least 6 years.'])
    return steps


def regime_comparison(data, result, pack, today, info):
    """Old vs new: totals, what the old regime gives, break-even and eligibility.

    The break-even is found by re-running the engine with an extra uncapped
    deduction, so it reflects slabs, rebate, cess and surcharge exactly.
    """
    p = data.profile
    a = {k: D(v) for k, v in result['input_totals'].items()}
    get = lambda k: a.get(k, ZERO)
    new, old = result['regimes']['new'], result['regimes']['old']
    nt, ot = D(new['annual_tax']), D(old['annual_tax'])
    lines = {l['id']: l for l in old['trace']}
    sal = lines['salary']['inputs']
    dedu = lines['deductions']
    items = []

    def item(label, amount, note=''):
        if amount and D(amount) > 0:
            items.append({'label': label, 'amount': D(amount).quantize(D('1')), 'note': note})
    item('HRA exemption', sal.get('HRA_exemption'), 'Rent you pay, against the HRA in your salary')
    item('Professional tax', sal.get('professional_tax'))
    for key, label in (('80C', '80C: EPF, PPF, ELSS, life insurance, home-loan principal, tuition'), ('80CCD(1B)', 'Extra NPS, 80CCD(1B)'),
                       ('80D_self', 'Health insurance, self and family (80D)'), ('80D_parents', 'Health insurance, parents (80D)'),
                       ('80E', 'Education-loan interest (80E)'), ('80G_reviewed', 'Donations (80G)'), ('80TTA/TTB', 'Savings / deposit interest (80TTA / 80TTB)')):
        item(label, dedu['inputs'].get(key))
    hp_new = D(result['regimes']['new']['trace'][[l['id'] for l in new['trace']].index('house_property')]['amount'])
    hp_old = D(lines['house_property']['amount'])
    item('Home-loan interest on the home you live in', hp_new - hp_old if hp_new > hp_old else ZERO, 'Old regime only, up to ₹2 lakh')
    old_total = sum((i['amount'] for i in items), ZERO)
    entered = any(get(k) for k in ('80c', '80ccd1b', '80d_self', '80d_parents', '80e', '80g', 'hra_received', 'rent_paid', 'self_interest', 'professional_tax'))

    break_even, impossible = None, False
    if ot > nt:
        def old_tax_with(extra):
            def add(d):
                d.entries = d.entries + [_entry('80g', extra)]
            return D(_simulate(data, pack, today, add, 'old'))
        hi = D(old['ordinary_income'])
        if hi <= 0 or old_tax_with(hi) > nt:
            impossible = True
        else:
            lo = ZERO
            for _ in range(24):
                mid = ((lo + hi) / 2).quantize(D('1'))
                if old_tax_with(mid) <= nt:
                    hi = mid
                else:
                    lo = mid
                if hi - lo <= 500:
                    break
            break_even = (hi / 1000).quantize(D('1'), rounding='ROUND_CEILING') * 1000

    business = p.business_mode != 'none' or bool(get('fno_profit')) or bool(get('intraday_profit'))
    late = info['stage'] in ('belated', 'updated_only') or p.return_kind != 'original'
    due = _fmt(date.fromisoformat(info['due_date']))
    if late and info['stage'] != 'filed':
        eligible, how = False, 'A belated or updated return must use the new regime. The old regime needs a return filed by the due date.'
    elif business:
        eligible, how = True, f'With business or professional income, file Form 10-IEA on the portal before {due}, then file the return by that date. You can switch back from the old regime to the new only once in your lifetime.'
    else:
        eligible, how = True, f'Choose “Old regime” in Final checks, then pick the old regime in the ITR itself and file by {due}. You can choose again every year.'
    cheaper = 'new' if nt < ot else 'old' if ot < nt else 'same'
    return {'new_tax': nt, 'old_tax': ot, 'cheaper': cheaper, 'difference': abs(nt - ot), 'chosen': result['comparison_choice'],
            'deductions_entered': entered, 'old_items': items, 'old_total': old_total,
            'break_even': break_even, 'impossible': impossible, 'eligible': eligible, 'how': how}


def portal_values(data, result, regime):
    """What to enter on the portal, grouped in the order the portal asks for it.

    Each row says whether the portal usually pre-fills it from AIS / Form 16
    ('prefilled': check it), whether you type it ('type'), or whether the
    portal calculates it ('check': compare with this figure).
    """
    p = data.profile
    a = {k: D(v) for k, v in result['input_totals'].items()}
    get = lambda k: a.get(k, ZERO)
    amt = lambda key: _amount(result, regime, key)
    form = str(result.get('form', '')).replace(' candidate', '')
    simple = form in ('ITR-1', 'ITR-4')
    S = {  # section names in portal order
        'general': 'Personal information' if simple else 'Part A – General',
        'income': 'Gross total income' if simple else 'Income schedules',
        'foreign': 'Foreign income and assets',
        'losses': 'Losses',
        'al': 'Assets and liabilities (Schedule AL)',
        'deductions': 'Total deductions' if simple else 'Deductions (Schedule VI-A)',
        'paid': 'Tax paid',
        'totals': 'Total tax liability' if simple else 'Part B – totals to compare',
    }
    rows = []

    def row(section, schedule, item, value, note='', source='type', text=None):
        if text is None and (value is None or D(value) == 0):
            return
        key, n = f'{schedule}|{item}', 2
        while any(x['key'] == key for x in rows):
            key, n = f'{schedule}|{item}|{n}', n + 1
        rows.append({'key': key, 'section': S[section], 'schedule': schedule, 'item': item,
                     'amount': None if text is not None else D(value).quantize(D('1')), 'text': text, 'note': note, 'source': source})

    old = regime == 'old'
    row('general', 'Filing status' if simple else 'Part A · Filing status', 'Opting out of the new tax regime?', None,
        'Answer Yes only for the old regime' + (' (with business income, quote your Form 10-IEA)' if p.business_mode != 'none' and old else ''),
        'type', 'Yes (old regime)' if old else 'No (new regime)')

    # salary
    sal = {l['id']: l for l in result['regimes'][regime]['trace']}['salary']['inputs']
    row('income', 'Salary' if simple else 'Schedule S', 'Gross salary', get('salary'), 'Pre-filled from Form 16 / AIS: check every employer', 'prefilled')
    if old:
        row('income', 'Salary' if simple else 'Schedule S', 'HRA exempt under 10(13A)', sal.get('HRA_exemption'), 'Fill the HRA working: rent paid, basic + DA, city', 'type')
        row('income', 'Salary' if simple else 'Schedule S', 'Professional tax, 16(iii)', sal.get('professional_tax'))
    row('income', 'Salary' if simple else 'Schedule S', 'Standard deduction, 16(ia)', sal.get('standard_deduction'), 'The portal fills this in', 'check')
    # house property
    hp_lines = {l['id']: l for l in result['regimes'][regime]['trace']}
    if get('rent_annual_value') or get('self_interest') or get('let_interest'):
        if get('rent_annual_value'):
            row('income', 'House property' if simple else 'Schedule HP', 'Gross rent received (let-out property)', get('rent_annual_value'), 'Also needs the tenant’s name and the property address', 'type')
            row('income', 'House property' if simple else 'Schedule HP', 'Municipal tax paid', get('municipal_tax'))
            row('income', 'House property' if simple else 'Schedule HP', 'Interest on loan (let-out property)', get('let_interest'))
        if get('self_interest') and old:
            row('income', 'House property' if simple else 'Schedule HP', 'Interest on loan (self-occupied)', min(get('self_interest'), D('200000') if p.self_loan_eligible else D('30000')), 'Choose “Self-occupied”; old regime only', 'type')
        row('income', 'House property' if simple else 'Schedule HP', 'Income from house property', hp_lines['hp_allowed']['amount'], 'Calculated by the portal', 'check')
    # business
    if p.business_mode == '44ada':
        row('income', 'Part A-P&L · item 62', 'Gross receipts from profession (44ADA)', get('freelance_receipts'), 'Bank / electronic receipts row; cash in its own row')
        row('income', 'Part A-P&L · item 62', 'Presumptive income (44ADA)', max(get('freelance_receipts') * D('0.5'), get('presumptive_profit')))
    elif p.business_mode == 'actual':
        row('income', 'Part A-P&L', 'Gross receipts from profession', get('freelance_receipts'))
        row('income', 'Part A-P&L', 'Expenses (reviewed)', get('freelance_expenses'))
    if get('business_turnover'):
        sch = 'Schedule BP · 44AD' if simple else 'Part A-P&L · 44AD'
        row('income', sch, 'Gross turnover received digitally (6%)', get('business_turnover') - get('business_cash_turnover'), 'Account-payee cheque, bank transfer, UPI, card; received by the due date')
        row('income', sch, 'Gross turnover received in cash / other modes (8%)', get('business_cash_turnover'))
        row('income', sch, 'Presumptive income under 44AD', D(_line(result, regime, 'business')['inputs'].get('44AD_income', 0)), 'At least 6% / 8%; the portal checks it')
        row('income', 'Schedule BP · financial particulars' if simple else 'Part A-BS (no-accounts case)', 'Year-end figures: cash, bank, debtors, creditors, stock', None, 'Needed for 44AD: from your bank statement and stock register', 'type', 'From your 31 March records')
    up = result.get('updated_return')
    if up:
        row('totals', 'Part B-ATI', 'Return filed earlier for this year?', None, 'With its acknowledgement number and date if yes', 'type', 'Yes' if up['earlier_return'] == 'yes' else 'No')
        row('totals', 'Part B-ATI', 'Refund received on the earlier return (added back)', up['refund_added'])
        row('totals', 'Part B-ATI', 'Self-assessment tax paid with the earlier return', up['earlier_tax_paid'])
        row('totals', 'Part B-ATI', 'Tax payable on the updated return', up['tax'], 'After TDS, TCS and advance tax')
        row('totals', 'Part B-ATI', 'Interest (234A / 234B / 234C)', up['interest'], 'Estimate: the portal computes it to the filing date')
        row('totals', 'Part B-ATI', 'Fee (234F)', up['fee'])
        row('totals', 'Part B-ATI', f'Additional income-tax (section 140B, {D(up["rate"]) * 100:.0f}%)', up['additional'], 'Of tax + interest payable')
        row('totals', 'Part B-ATI', 'Total to pay before filing (after tax already paid for it)', up['payable'], 'Pay by challan first; the ITR-U needs the challan details')
    if p.residency in ('NR', 'RNOR'):
        row('general', 'Part A · Residential status', 'Residential status', None,
            'Also asked: days in India this year and in the 4 years before' + (', your country of residence and its tax identification number' if p.residency == 'NR' else ''), 'type',
            'Non-resident' if p.residency == 'NR' else 'Resident but not ordinarily resident')
    if (result.get('schedule_al') or {}).get('needed'):
        al = data.al
        note = 'At cost on 31 March' + ('; assets in India only (non-resident)' if p.residency in ('NR', 'RNOR') else '')
        if not al.reviewed:
            row('al', 'Schedule AL', 'Assets and liabilities at cost', None, 'Fill Schedule AL in Final checks first', 'type', 'Not filled yet')
        for i, x in enumerate(al.properties, 1):
            row('al', 'Schedule AL · A', f'Land or building {i}: {x.description}', x.cost, (x.address + (' ' + x.pin if x.pin else '')).strip() or note)
        for key, sch, label in (('jewellery', 'B(i)', 'Jewellery, bullion and similar'), ('art', 'B(ii)', 'Archaeological collections, paintings, sculptures, works of art'),
                                ('vehicles', 'B(iii)', 'Vehicles, yachts, boats and aircraft'), ('bank', 'B(iv)(a)', 'Bank balances, including all deposits'),
                                ('shares', 'B(iv)(b)', 'Shares and securities'), ('insurance', 'B(iv)(c)', 'Insurance policies'), ('loans_given', 'B(iv)(d)', 'Loans and advances given'),
                                ('cash', 'B(iv)(e)', 'Cash in hand'), ('firm_interest', 'C', 'Interest in the assets of a firm or AOP'),
                                ('liabilities', 'D', 'Liabilities in relation to these assets')):
            row('al', 'Schedule AL · ' + sch, label, getattr(al, key), note)
    veh = result.get('vehicles') or {}
    if veh.get('rows'):
        sch = 'Schedule BP · 44AE' if simple else 'Part A-P&L · 44AE'
        hold = {'owned': 'owned', 'leased': 'leased', 'hired': 'hired'}
        for i, v in enumerate(veh['rows'], 1):
            row('income', sch, f'Vehicle {i}: {v["reg_no"] or "registration no. from the RC"} · {hold[v["holding"]]} · {D(v["tons"]).normalize():f} tons · {v["months"]} month' + ('s' if v['months'] != 1 else ''),
                v['amount'], ('Heavy goods vehicle: ₹1,000 × tons × months' if v['heavy'] else '₹7,500 × months') + '; a part month counts as a full month')
        row('income', sch, 'Presumptive income under 44AE (total)', veh['income'], 'Declared below the 44AE amount: books and a tax audit are needed' if veh['lower'] else 'The portal checks it against the table')
    audit = result.get('audit') or {}
    if not simple and (get('fno_profit') or get('intraday_profit') or p.business_mode == 'actual' or get('business_turnover') or veh.get('rows')):
        row('general', 'Part A · Audit information', 'Liable to maintain books of account (section 44AA)?', None, 'Based on this year’s income and turnover', 'type', 'Yes' if audit.get('books') else 'No')
        row('general', 'Part A · Audit information', 'Liable for audit (section 44AB)?', None, '; '.join(audit.get('reasons') or []) or 'Turnover and receipts are within the limits', 'type', 'Yes' if audit.get('applies') else 'No')
    row('income', 'Part A-P&L · F&O', 'F&O turnover', get('fno_turnover'), 'Absolute sum of profit and loss per contract (ICAI Guidance Note)')
    row('income', 'Part A-P&L · item 65', 'Intraday (speculative) turnover', get('intraday_turnover'))
    row('income', 'Part A-P&L · expenses', 'Other trading expenses', get('trading_expenses'), 'Internet, advisory, software, depreciation; keep bills')
    row('income', 'Part A-P&L · item 65', 'Net income from speculative activity (intraday)', get('intraday_profit'), 'Also enter the intraday turnover from your broker report')
    row('income', 'Part A-P&L · item 12d', 'Income from F&O trading', get('fno_profit'), 'Also enter F&O turnover')
    # capital gains
    row('income', 'Schedule CG · A3', 'Short-term gain on listed equity (111A)', get('stcg_111a'))
    row('income', 'Schedule CG · A6', 'Short-term gain taxed at slab rates (debt/liquid funds, foreign shares)', get('stcg_other') + get('foreign_stcg'))
    row('income', 'Schedule CG · B3 / B9', 'Long-term gain on foreign shares (112, 12.5%)', get('foreign_ltcg'))
    row('income', 'LTCG 112A' if simple else 'Schedule CG · B4 / 112A', 'Long-term gain on listed equity (112A)', get('ltcg_112a'), 'Sale value and cost from your broker’s report' if simple else 'Scrip-wise rows in Schedule 112A')
    row('income', 'Schedule CG · B (other assets)', 'Long-term gain on property, gold, unlisted shares, older debt funds (112, 12.5%)', get('ltcg_other'),
        'The total of the sales below that are long-term' if data.sales else '')
    for sale in data.sales:
        x = next((r for r in result.get('sales', []) if r['id'] == sale.id), None)
        if not x:
            continue
        land = sale.asset in ('house', 'land')
        where = ('Schedule CG · ' + ('A1' if x['term'] == 'short' else 'B1') + ' · land / building') if land else 'Schedule CG · ' + ('112A' if x['category'] == 'ltcg_112a' else x['category_label'])
        name = x['name']
        if land:
            row('income', where, f'{name}: full value of consideration', x['full_value'], 'Higher of the price and the stamp-duty value. Also enter the buyer’s name, PAN, share and the property address')
            idx = x['indexed'] if x['option'] else None
            row('income', where, f'{name}: cost of acquisition', x['cost_used'],
                f'Bought before 23 Jul 2024: where the portal asks for the indexed cost, it is {_inr(idx["cost"])} (index {idx["index_sold"]} ÷ {idx["index_bought"]})' if idx else '')
            row('income', where, f'{name}: cost of improvement', x['improvement'], f'Indexed: {_inr(idx["improvement"])}' if idx and idx['improvement'] else '')
            row('income', where, f'{name}: transfer expenses', x['expenses'], 'Brokerage, legal fees, stamp duty you paid as seller')
        elif sale.asset == 'listed_equity' and x['category'] == 'ltcg_112a' and sale.bought <= date(2018, 1, 31):
            row('income', 'Schedule 112A', f'{name}: value on 31 Jan 2018', sale.fmv, 'Grandfathered sale: enter it scrip-wise with the ISIN and units')
        for section_no, amount in x['exemptions'].items():
            row('income', where, f'{name}: exemption under section {section_no}', amount, 'Date and amount of the new house / bonds, or the CGAS deposit')
        opt = x['option']
        row('income', where, f'{name}: {"gain" if x["taxable"] >= 0 else "loss"} ({"short" if x["term"] == "short" else "long"}-term)', abs(x['taxable']),
            x['category_label'] + (f'. With indexation the gain is {_inr(opt["taxable_indexed"])} and 20% of it is lower, so that tax applies' if opt and opt['better'] == 'indexed' else ''), 'check')
    row('income', 'Schedule VDA', 'Crypto gains (115BBH, 30%)', get('vda_profit'), 'One row per sale: dates, cost, sale value')
    # other sources
    os_ = 'Other sources' if simple else 'Schedule OS'
    row('income', os_ + ' · 1a' if not simple else os_, 'Dividends (Indian + foreign, gross)', get('dividends') + get('foreign_dividends'), 'Pre-filled from AIS: check it', 'prefilled')
    row('income', os_ + ' · 1b(i)' if not simple else os_, 'Interest from savings accounts', get('savings_interest'), 'Pre-filled from AIS: check every bank', 'prefilled')
    row('income', os_ + ' · 1b(ii)' if not simple else os_, 'Interest on deposits', get('deposit_interest'), 'Pre-filled from AIS', 'prefilled')
    row('income', os_ + ' · 1b' if not simple else os_, 'Other interest', get('other_interest'))
    row('income', os_, 'Family pension', get('family_pension'), 'The 57(iia) deduction is calculated by the portal')
    row('income', os_, 'Any other income', get('other_income'))
    row('income', os_, 'Winnings (lottery, online games)', get('winnings'), 'Taxed at 30% (115BB / 115BBJ)')
    row('income', 'Schedule EI', 'Net agricultural income', get('agri_income'), 'Gross agricultural receipts, cultivation expenses and land details are asked here', 'type')
    # foreign
    if get('foreign_dividends') or get('foreign_stcg') or get('foreign_ltcg'):
        row('foreign', 'Schedule FSI', 'Foreign income (dividends + gains)', get('foreign_dividends') + max(ZERO, get('foreign_stcg')) + max(ZERO, get('foreign_ltcg')))
        row('foreign', 'Schedule FSI', 'Tax paid outside India', data.guide.overseas_withholding or ZERO)
        row('foreign', 'Schedule TR / FSI', 'Relief claimed u/s 90 (foreign-tax credit)', amt('foreign_credit'), 'Lower of foreign tax and Indian tax on that income')
    # losses
    losses = result['capital_losses']
    bf = losses.get('brought_forward', {})
    row('losses', 'Schedule BFLA', 'Earlier years’ short-term loss set off this year', bf.get('short_used'), 'Enter against the gains it reduces')
    row('losses', 'Schedule BFLA', 'Earlier years’ long-term loss set off this year', bf.get('long_used'))
    bi = _line(result, regime, 'business')['inputs']
    row('losses', 'Schedule BFLA', 'Earlier years’ business loss set off this year', D(bi.get('bf_business_used', 0)), 'Against business income only')
    row('losses', 'Schedule BFLA', 'Earlier years’ intraday loss set off this year', D(bi.get('bf_speculative_used', 0)), 'Against intraday profit only')
    lb = _line(result, regime, 'business_losses')
    if lb:
        row('losses', 'Schedule CFL', 'Business loss to carry forward (8 years)', D(lb['inputs']['business_loss_carried_forward']), 'This year’s plus earlier years’ unused; only if filed by the due date')
        row('losses', 'Schedule CFL', 'Intraday loss to carry forward (4 years)', D(lb['inputs']['speculative_loss_carried_forward']), 'Only if filed by the due date')
    row('losses', 'Schedule CFL', 'House-property loss to carry forward (8 years)', D(result['regimes'][regime].get('house_loss_unabsorbed', 0)), 'Above the ₹2 lakh set-off limit, or with no other income to absorb it (section 71B)')
    row('losses', 'Schedule CFL', 'This year’s short-term capital loss to carry forward', losses['short_term_unabsorbed'], 'Only if filed by the due date')
    row('losses', 'Schedule CFL', 'This year’s long-term capital loss to carry forward', losses['long_term_unabsorbed'], 'Only if filed by the due date')
    row('losses', 'Schedule CFL', 'Earlier years’ short-term loss still unused', bf.get('short_remaining'), 'Keep it against its original year')
    row('losses', 'Schedule CFL', 'Earlier years’ long-term loss still unused', bf.get('long_remaining'), 'Keep it against its original year')
    # deductions
    dl = {l['id']: l for l in result['regimes'][regime]['trace']}['deductions']['inputs']
    vi = 'Chapter VI-A' if simple else 'Schedule VI-A'
    row('deductions', vi, '80CCD(2): employer’s NPS contribution', dl.get('employer_nps'), 'Allowed in both regimes', 'prefilled')
    if old:
        for k, label in (('80C', '80C: EPF, PPF, ELSS, insurance, principal, tuition'), ('80CCD(1B)', '80CCD(1B): additional NPS'),
                         ('80D_self', '80D: health insurance (self / family)'), ('80D_parents', '80D: health insurance (parents)'),
                         ('80E', '80E: education-loan interest'), ('80G_reviewed', '80G: donations'), ('80TTA/TTB', '80TTA / 80TTB: savings interest')):
            row('deductions', vi, label, dl.get(k), 'Schedule 80C / 80D / 80G may ask for policy, PRAN or donee details' if k in ('80C', '80D_self', '80D_parents', '80G_reviewed') else '')
    # taxes paid
    row('paid', 'Tax paid · TDS' if simple else 'Schedule TDS2 / TDS1', 'TDS', get('tds'), 'Pre-filled from 26AS; check each deductor', 'prefilled')
    row('paid', 'Tax paid · TCS' if simple else 'Schedule TCS', 'TCS', get('tcs'), 'Pre-filled from 26AS', 'prefilled')
    row('paid', 'Tax paid · Advance / self-assessment' if simple else 'Schedule IT', 'Advance tax paid', get('advance_tax'), 'Pre-filled from your challans; check BSR code and date', 'prefilled')
    row('paid', 'Tax paid · Advance / self-assessment' if simple else 'Schedule IT', 'Self-assessment tax paid', get('self_assessment'), 'Pre-filled a day or two after you pay', 'prefilled')
    # totals: the portal calculates these
    tt = 'Tax computation' if simple else 'Part B-TTI'
    row('totals', 'Part B-TI · 14' if not simple else 'Total income', 'Total income', amt('total_income'), '', 'check')
    row('totals', tt + (' · 2a' if not simple else ''), 'Tax at normal rates', amt('normal_tax'), '', 'check')
    row('totals', tt + (' · 2b' if not simple else ''), 'Tax at special rates', amt('special_tax'), '', 'check')
    row('totals', tt + (' · 2e' if not simple else ''), 'Rebate u/s 87A', amt('rebate'), '', 'check')
    row('totals', tt + (' · 2g' if not simple else ''), 'Surcharge', amt('surcharge'), '', 'check')
    row('totals', tt + (' · 2h' if not simple else ''), 'Health and education cess', amt('cess'), '', 'check')
    row('totals', tt + (' · 2i' if not simple else ''), 'Gross tax liability', amt('annual_tax'), '', 'check')
    row('totals', tt + (' · 6a' if not simple else ''), 'Relief u/s 89 (salary arrears)', amt('relief_89'), 'Must match the Form 10E you filed', 'type')
    row('totals', tt + (' · 6b' if not simple else ''), 'Relief u/s 90', amt('foreign_credit'), '', 'check')
    row('totals', tt + (' · 8' if not simple else ''), 'Interest (234A/B/C) and fee (234F)', amt('interest_234a') + amt('interest_234b') + amt('interest_234c') + amt('fees'), '', 'check')
    balance = D(result['regimes'][regime]['estimated_balance'])
    rows.append({'key': 'balance', 'section': S['totals'], 'schedule': tt if simple else 'Part B-TTI · 11 / 12',
                 'item': 'Tax payable' if balance > 0 else 'Refund' if balance < 0 else 'Balance', 'amount': abs(balance), 'text': None,
                 'note': 'The portal should show the same figure. If it does not, look for a missing income line or credit.', 'source': 'check'})
    return rows


def plan(data: ReturnData, result: dict, pack: dict, today: date):
    info, current = _deadline(data, result, pack, today)
    return {'period': period_info(data.profile.period), 'deadline': info,
            'savings': savings(data, current, pack, today, info),
            'filing_steps': filing_steps(data, current, pack, today, info),
            'portal_values': portal_values(data, current, info['regime']),
            'regimes': regime_comparison(data, current, pack, today, info),
            'advance': advance_tax(data, current, pack, today),
            'statement': statement(data, result, pack, _regime_for_filing(data, result)),  # same figures as the headline
            'ftc': ftc_value(data, current, pack, today)}
