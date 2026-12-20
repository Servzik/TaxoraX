"""Capital gains worked out sale by sale.

For each sale the person gives what they know (dates, sale price, cost,
expenses) and this module decides the rest from the rules pack:

* short- or long-term, from the asset type and the holding period;
* the cost to use: 31 Jan 2018 value for older listed equity (grandfathering),
  1 Apr 2001 value for older property and other assets;
* the stamp-duty value in place of a lower sale price for land and buildings;
* for land or buildings bought before 23 July 2024, the lower of 12.5% tax
  without indexation and 20% with indexation;
* reinvestment exemptions: section 54 (house → house), 54F (other asset →
  house) and 54EC (land / building → specified bonds).

The result per sale is a category total that ``compute`` adds to the same
capital-gains lines as broker totals, so set-off, the 112A exemption,
surcharge and rebate rules apply exactly as before.
"""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .lots import add_months

D = Decimal
ZERO = D('0')

ASSETS = {
    'listed_equity': 'Listed shares or equity mutual fund',
    'debt_fund': 'Debt or liquid mutual fund',
    'other_fund': 'Gold, international or hybrid fund',
    'house': 'Residential house or flat',
    'land': 'Land, plot or commercial building',
    'other': 'Gold, jewellery, unlisted shares or other asset',
}
PROPERTY = ('house', 'land')
CATEGORY_LABEL = {'stcg_111a': 'Short-term, 20% (111A)', 'ltcg_112a': 'Long-term equity, 12.5% above ₹1.25 lakh (112A)',
                  'stcg_other': 'Short-term, taxed at your slab rate', 'ltcg_other': 'Long-term, 12.5% (112)'}


def fy_start(day):
    return day.year if day.month >= 4 else day.year - 1


def _money(x):
    return D(x).quantize(D('1'), rounding=ROUND_HALF_UP)


def evaluate(sale, pack, resident=True):
    """One sale → term, category, gain, exemptions, indexation option and any issue to fix."""
    rules = pack['rules']
    r = lambda k: rules[k]['value']
    m = pack['manifest']
    start, end = date.fromisoformat(m['income_start']), date.fromisoformat(m['income_end'])
    issues, notes = [], []
    name = sale.description or ASSETS[sale.asset]
    if not start <= sale.sold <= end:
        issues.append(f'“{name}” was sold on {sale.sold:%d %b %Y}, outside this income year ({start:%d %b %Y} – {end:%d %b %Y}). Remove it or move it to the right year’s return.')
    if sale.bought > sale.sold:
        issues.append(f'“{name}”: the purchase date is after the sale date.')

    # Term
    deemed_short = sale.asset == 'debt_fund' and sale.bought >= date.fromisoformat(r('specified_fund_date'))
    months = int(r('listed_months')) if sale.asset == 'listed_equity' else int(r('unlisted_months'))
    long_after = add_months(sale.bought, months)
    term = 'short' if deemed_short or sale.sold <= long_after else 'long'
    if deemed_short:
        notes.append('Debt-fund units bought on or after 1 April 2023 are always short-term (section 50AA), however long you held them.')
    if sale.asset == 'other_fund':
        notes.append('Fund units count as long-term after 24 months. If this is an exchange-traded fund (ETF), check the term on your broker’s capital-gains statement.')

    # Sale value: stamp-duty value for land / buildings (50C)
    full = sale.sale_value
    if sale.asset in PROPERTY and sale.stamp_value and sale.stamp_value > sale.sale_value * (1 + D(r('stamp_value_tolerance'))):
        full = sale.stamp_value
        notes.append(f'The stamp-duty value ({_money(sale.stamp_value)}) is more than 110% of the price, so it is taken as the sale value (section 50C).')

    # Cost
    cost = sale.cost
    grandfather = date.fromisoformat(r('grandfather_date'))
    base_2001 = date.fromisoformat(r('cii_base_date'))
    if sale.asset == 'listed_equity' and term == 'long' and sale.bought <= grandfather:
        if sale.fmv is None:
            issues.append(f'“{name}” was bought on or before 31 Jan 2018: enter its value on 31 Jan 2018 (highest price that day × units). It usually lowers the gain.')
        else:
            cost = max(sale.cost, min(sale.fmv, full))
            if cost != sale.cost:
                notes.append('Cost raised to the 31 January 2018 value (grandfathering, section 55(2)(ac)).')
    elif sale.asset != 'listed_equity' and sale.bought < base_2001:
        if sale.fmv is not None and sale.fmv > sale.cost:
            cost = sale.fmv
            notes.append('Cost taken as the value on 1 April 2001' + (' (it cannot be more than the stamp-duty value on that date).' if sale.asset in PROPERTY else '.'))
        elif sale.fmv is None:
            notes.append('Bought before 1 April 2001: you may use its value on 1 April 2001 as the cost, which usually lowers the gain. Enter it if you have a valuation.')
    improvement = sale.improvement if sale.asset not in ('listed_equity', 'debt_fund', 'other_fund') else ZERO
    if improvement and sale.improvement_date and sale.improvement_date < base_2001:
        improvement = ZERO
        notes.append('Improvements made before 1 April 2001 are not deductible.')
    gain = full - cost - improvement - sale.expenses

    # Indexation option: land / building bought before 23 July 2024
    indexed = None
    if sale.asset in PROPERTY and term == 'long' and sale.bought < date.fromisoformat(r('indexation_cutoff')) and not resident:
        notes.append('The 20%-with-indexation option is only for residents. As a non-resident, the gain is taxed at 12.5% without indexation.')
    elif sale.asset in PROPERTY and term == 'long' and sale.bought < date.fromisoformat(r('indexation_cutoff')):
        cii = r('cii')
        sold_index = cii.get(str(fy_start(sale.sold)))
        bought_index = cii.get(str(max(fy_start(sale.bought), 2001)))
        if improvement and not sale.improvement_date:
            issues.append(f'“{name}”: enter when the improvement was made; indexation depends on its year.')
        elif sold_index is None or bought_index is None:
            notes.append(f'The cost inflation index for FY {fy_start(sale.sold)}–{str(fy_start(sale.sold) + 1)[2:]} is not in the rules yet, so the 20%-with-indexation option is not compared. Tax shown is 12.5% without indexation.')
        else:
            idx_cost = cost * D(sold_index) / D(bought_index)
            idx_impr = improvement * D(sold_index) / D(cii[str(max(fy_start(sale.improvement_date), 2001))]) if improvement else ZERO
            indexed = {'cost': _money(idx_cost), 'improvement': _money(idx_impr), 'gain': _money(full - idx_cost - idx_impr - sale.expenses),
                       'index_sold': sold_index, 'index_bought': bought_index}

    # Exemptions (long-term gains only)
    cap54 = D(r('s54_cap'))
    net = full - sale.expenses

    def exempt(g):
        out = {'54': ZERO, '54F': ZERO, '54EC': ZERO}
        if g <= 0 or term != 'long':
            return out
        if sale.new_house:
            if sale.asset == 'house':
                out['54'] = min(g, sale.new_house, cap54)
            elif not sale.owns_other_houses and net > 0:
                out['54F'] = min(g, g * min(sale.new_house, cap54) / net)
        if sale.bonds_54ec and sale.asset in PROPERTY:
            out['54EC'] = min(g - out['54'] - out['54F'], sale.bonds_54ec, D(r('s54ec_cap')))
        return {k: _money(v) for k, v in out.items()}

    if term == 'short' and (sale.new_house or sale.bonds_54ec):
        notes.append('Reinvestment exemptions (54, 54F, 54EC) only apply to long-term gains, so none is applied.')
    if sale.bonds_54ec and sale.asset not in PROPERTY:
        notes.append('Section 54EC bonds only exempt gains on land or buildings.')
    if sale.new_house and sale.asset != 'house' and sale.owns_other_houses and term == 'long':
        notes.append('Section 54F is not available when you owned more than one other house on the sale date.')
    ex = exempt(gain)
    taxable = gain - sum(ex.values(), ZERO) if gain > 0 else gain
    option = None
    if indexed:
        ex_i = exempt(indexed['gain'])
        taxable_i = max(ZERO, indexed['gain'] - sum(ex_i.values(), ZERO))
        rate, idx_rate = D(r('ltcg_rate')), D(r('indexed_ltcg_rate'))
        tax_plain, tax_indexed = _money(max(ZERO, taxable) * rate), _money(taxable_i * idx_rate)
        option = {'taxable_indexed': _money(taxable_i), 'exemptions_indexed': ex_i, 'tax_plain': tax_plain, 'tax_indexed': tax_indexed,
                  'better': 'indexed' if tax_indexed < tax_plain else 'plain', 'saving': max(ZERO, tax_plain - tax_indexed)}
    if sale.bonds_54ec and sale.asset in PROPERTY and term == 'long':
        last = add_months(sale.sold, int(r('s54ec_months')))
        notes.append(f'54EC bonds must be bought by {last:%d %b %Y} (6 months from the sale) and held 5 years.')
    if sale.new_house and term == 'long':
        notes.append('The new house must be bought within 1 year before or 2 years after the sale, or built within 3 years. Money not yet spent must be deposited in a Capital Gains Account Scheme before the return’s due date.')

    if sale.asset == 'listed_equity':
        category = ('stcg_111a' if term == 'short' else 'ltcg_112a') if sale.stt_paid else ('stcg_other' if term == 'short' else 'ltcg_other')
    else:
        category = 'stcg_other' if term == 'short' else 'ltcg_other'
    return {'id': sale.id, 'name': name, 'asset': sale.asset, 'asset_label': ASSETS[sale.asset], 'term': term,
            'deemed_short': deemed_short, 'long_after': long_after.isoformat(), 'category': category, 'category_label': CATEGORY_LABEL[category],
            'full_value': _money(full), 'cost_used': _money(cost), 'improvement': _money(improvement), 'expenses': _money(sale.expenses),
            'gain': _money(gain), 'exemptions': ex, 'taxable': _money(taxable), 'indexed': indexed, 'option': option,
            'issues': issues, 'notes': notes}


def summarise(sales, pack, resident=True):
    """All sales → category totals for compute, plus the per-sale working."""
    rows = [evaluate(s, pack, resident) for s in sales]
    totals = {}
    for row in rows:
        totals[row['category']] = totals.get(row['category'], ZERO) + row['taxable']
    issues = [i for row in rows for i in row['issues']]
    bonds = sum((s.bonds_54ec for s in sales if s.asset in PROPERTY), ZERO)
    if bonds > D(pack['rules']['s54ec_cap']['value']):
        issues.append('54EC bonds are limited to ₹50 lakh in a financial year across all sales. Reduce the amounts entered.')
    eligible = [r for r in rows if r['option']]
    indexation = {'eligible_taxable': sum((max(ZERO, r['taxable']) for r in eligible), ZERO),
                  'indexed_taxable': sum((r['option']['taxable_indexed'] for r in eligible), ZERO)}
    return {'rows': rows, 'totals': totals, 'issues': issues, 'indexation': indexation}
