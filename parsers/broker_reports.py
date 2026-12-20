"""Read broker / exchange tax reports (Excel) into suggested amounts.

Supported layouts, learnt from real FY 2025-26 reports:

* Groww — "Capital Gains Statement for stocks" (Summary → Realised P&L, Others → Dividends)
* INDmoney — consolidated tax report (LTCG / STCG summaries with the asset-wise
  break-up, Intraday, F&O, Dividend, Schedule FSI / Form 67, Schedule FA)
* CoinSwitch — P&L statement with a "Schedule VDA" sheet

Each amount says where it was found (sheet and row). Nothing is stored; the
caller shows the amounts for review, and the person ticks what to use.
A layout that doesn't match is refused rather than guessed.
"""
import io
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256

D = Decimal
ZERO = D('0')
MAX_UNZIPPED = 120 * 1024 * 1024


class ReportFailure(ValueError):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


CFB = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'          # old .xls, or an encrypted .xlsx wrapper
ENCRYPTED = 'EncryptedPackage'.encode('utf-16-le')


# --------------------------------------------------------------- reading

def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return D(repr(v)).quantize(D('0.01')) if isinstance(v, float) else D(v).quantize(D('0.01'))
    s = str(v).strip().replace(',', '').replace('₹', '').replace('INR', '').strip()
    if s in ('', '-', '—'):
        return ZERO if s else None
    m = re.fullmatch(r'\(?(-?\d+(?:\.\d+)?)\)?', s)
    if not m:
        return None
    n = D(m.group(1))
    return (-n if s.startswith('(') and n > 0 else n).quantize(D('0.01'))


def read_workbook(body: bytes, filename: str = '', password: str = ''):
    """Sheet title → rows of (column, value), from .xlsx / .xls (locked or not), CSV / TSV, or an HTML / text table saved as .xls."""
    if body.startswith(CFB):
        body = _unlock(body, password)
        if body.startswith(CFB):
            return _read_xls(body)
    if body.startswith(b'PK\x03\x04'):
        return _read_xlsx(body)
    text = _decode(body)
    if text is None:
        raise ReportFailure('This file is not a PDF, an Excel workbook, or a CSV / text table.')
    if re.search(r'<table', text[:200000], re.I):
        return _read_html_tables(text)
    return _read_delimited(text)


def _unlock(body, password):
    """A password-protected Excel file → its plain bytes (an .xlsx inside, or a decrypted .xls)."""
    try:
        import msoffcrypto
        from msoffcrypto.exceptions import InvalidKeyError
    except ImportError:
        if ENCRYPTED in body:
            raise ReportFailure('This Excel file is password-protected and the unlocking component is not installed. Run Start TaxoraX again, or save a copy without a password.', 'encrypted_excel') from None
        return body
    try:
        office = msoffcrypto.OfficeFile(io.BytesIO(body))
        locked = office.is_encrypted()
    except Exception:
        return body
    if not locked:
        return body
    if not password:
        raise ReportFailure('This Excel file has a password. Enter it to open the file.', 'password_required')
    out = io.BytesIO()
    try:
        office.load_key(password=password)
        office.decrypt(out)
    except InvalidKeyError:
        raise ReportFailure('That password did not open this Excel file.', 'password_wrong') from None
    except Exception:
        raise ReportFailure('This password-protected Excel file could not be opened. Save a copy without a password and read that.', 'encrypted_excel') from None
    return out.getvalue()


def _read_xls(body):
    try:
        import xlrd
    except ImportError:
        raise ReportFailure('This is an old-style Excel file (.xls) and its reader is not installed. Run Start TaxoraX again, or save it as .xlsx.', 'old_xls') from None
    try:
        book = xlrd.open_workbook(file_contents=body, on_demand=True)
    except Exception:
        raise ReportFailure('This old-style Excel file (.xls) could not be opened. Save it as .xlsx and read that.', 'old_xls') from None
    sheets = {}
    for sheet in book.sheets():
        rows = []
        for r in range(sheet.nrows):
            cells = []
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    continue
                value = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        value = xlrd.xldate_as_datetime(value, book.datemode)
                    except Exception:
                        pass
                elif cell.ctype == xlrd.XL_CELL_NUMBER and float(value).is_integer():
                    value = int(value)
                if str(value).strip() != '':
                    cells.append((c, value))
            rows.append(cells)
        sheets[sheet.name.strip()] = rows
    return sheets


def _decode(body):
    if b'\x00' in body[:4096] and not body.startswith((b'\xff\xfe', b'\xfe\xff')):
        return None
    for enc in ('utf-8-sig', 'utf-16', 'cp1252'):
        try:
            return body.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _read_xlsx(body):
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise ReportFailure('This spreadsheet is too large to read safely.')
    except zipfile.BadZipFile:
        raise ReportFailure('This Excel file is damaged or not a real .xlsx file.') from None
    from openpyxl import load_workbook
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            wb = load_workbook(io.BytesIO(body), data_only=True)
    except Exception:
        raise ReportFailure('This Excel file could not be opened.') from None
    sheets = {}
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append([(j, v) for j, v in enumerate(row) if v is not None and str(v).strip() != ''])
        sheets[ws.title.strip()] = rows
    return sheets


def _cells(values):
    return [(j, v.strip()) for j, v in enumerate(values) if v is not None and str(v).strip() != '']


def _read_delimited(text):
    import csv
    lines = text.splitlines()
    if not lines or len(text) > 30_000_000:
        raise ReportFailure('This text file is empty or too large.')
    sample = '\n'.join(lines[:50])
    delim = max(('\t', ',', ';', '|'), key=lambda d: sample.count(d))
    rows = [_cells(r) for r in csv.reader(lines, delimiter=delim)]
    return {'Sheet1': rows}


def _read_html_tables(text):
    from html.parser import HTMLParser

    class Tables(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tables, self.row, self.cell, self.in_cell = [], None, [], False

        def handle_starttag(self, tag, attrs):
            if tag == 'table':
                self.tables.append([])
            elif tag == 'tr' and self.tables:
                self.row = []
            elif tag in ('td', 'th') and self.row is not None:
                self.in_cell, self.cell = True, []

        def handle_endtag(self, tag):
            if tag in ('td', 'th') and self.row is not None and self.in_cell:
                self.row.append(' '.join(''.join(self.cell).split()))
                self.in_cell = False
            elif tag == 'tr' and self.row is not None and self.tables:
                self.tables[-1].append(_cells(self.row))
                self.row = None

        def handle_data(self, data):
            if self.in_cell:
                self.cell.append(data)

    p = Tables()
    p.feed(text)
    rows = [r for t in p.tables for r in t]
    if not rows:
        raise ReportFailure('No table was found in this file.')
    return {'Sheet1': rows}


def _text(v):
    return re.sub(r'\s+', ' ', str(v)).strip()


class Sheet:
    def __init__(self, name, rows):
        self.name, self.rows = name, rows

    def find(self, pattern, start=0, stop=None):
        rx = re.compile(pattern, re.I)
        for i in range(start, len(self.rows) if stop is None else min(stop, len(self.rows))):
            if any(isinstance(v, str) and rx.search(_text(v)) for _, v in self.rows[i]):
                return i
        return None

    def value(self, pattern, start=0, stop=None, column=None):
        """Number to the right of the first cell matching pattern: (amount, 'Sheet · row label')."""
        i = self.find(pattern, start, stop)
        if i is None:
            return None, None
        row = self.rows[i]
        label_col = next(j for j, v in row if isinstance(v, str) and re.search(pattern, _text(v), re.I))
        cells = [(j, v) for j, v in row if j > label_col]
        if column is not None:
            cells = [(j, v) for j, v in cells if j == column]
        for _, v in cells:
            n = _num(v)
            if n is not None:
                return n, f'{self.name} · {_text(next(v for j, v in row if j == label_col))[:60]}'
        return None, None

    def header_col(self, row_index, pattern):
        for j, v in self.rows[row_index]:
            if isinstance(v, str) and re.search(pattern, _text(v), re.I):
                return j
        return None


def _period_from(text):
    """'2025-26' / '2025-2026' / 'from 01-04-2025 To 31-03-2026' → period id."""
    text = text or ''
    d = re.search(r'\b(\d{2})[-/](\d{2})[-/](20\d{2})\b', text)
    m = re.search(r'(20\d{2})\s*-\s*(?:20)?(\d{2})\b', text)
    if d:
        fy0 = int(d.group(3)) if int(d.group(2)) >= 4 else int(d.group(3)) - 1
    elif m:
        fy0 = int(m.group(1))
    else:
        return None
    return f'ty{fy0}-{str(fy0 + 1)[2:]}' if fy0 >= 2026 else f'ay{fy0 + 1}-{str(fy0 + 2)[2:]}'


def _add(out, key, label, value, source, note='', use=True):
    if value is None:
        return
    out.append({'key': key, 'label': label, 'value': D(value).quantize(D('0.01')), 'source': source, 'use': use, 'note': note, 'entries': []})


# --------------------------------------------------------------- stock P&L statements (Groww, Lemonn and alike)

BROKER_NAMES = ((r'\bGroww\b', 'Groww'), (r'\bLemonn\b|Nu Investors', 'Lemonn'), (r'\bZerodha\b', 'Zerodha'), (r'\bUpstox\b', 'Upstox'),
                (r'Angel One|Angel Broking', 'Angel One'), (r'\bDhan\b', 'Dhan'), (r'\b5paisa\b', '5paisa'))


def _pnl_sheet(sheets):
    """The sheet with a 'Realised / Realized P&L' summary holding Short Term and Long Term P&L rows."""
    for name, rows in sheets.items():
        sh = Sheet(name, rows)
        top = sh.find(r'^Reali[sz]ed P&L$')
        if top is not None and sh.find(r'^Short Term P&L$', top, top + 12) is not None and sh.find(r'^Long Term P&L$', top, top + 12) is not None:
            return sh, top
    return None, None


def _is_pnl_statement(sheets):
    return _pnl_sheet(sheets)[0] is not None


def _trade_sums(sh):
    """Sum of the 'Realised P&L' column under each trades section, and the latest sale date."""
    sums, counts, latest, section = {}, {}, None, None
    col = None
    for i, row in enumerate(sh.rows):
        texts = [_text(v) for _, v in row if isinstance(v, str)]
        title = next((t for t in texts if re.match(r'^(Intraday|Short Term|Long Term)( trades)?$', t, re.I)), None)
        if title and len(row) == 1:
            section, col = title.split()[0].lower() if title.lower().startswith('intraday') else ('short' if title.lower().startswith('short') else 'long'), None
            continue
        if section and any(re.fullmatch(r'Reali[sz]ed P&L', t, re.I) for t in texts) and any(re.fullmatch(r'Sell Date', t, re.I) for t in texts):
            col = next(j for j, v in row if isinstance(v, str) and re.fullmatch(r'Reali[sz]ed P&L', _text(v), re.I))
            sell = next(j for j, v in row if isinstance(v, str) and re.fullmatch(r'Sell Date', _text(v), re.I))
            continue
        if section and col is not None:
            vals = dict(row)
            n = _num(vals.get(col))
            if n is None or len(row) < 4:
                continue
            sums[section] = sums.get(section, ZERO) + n
            counts[section] = counts.get(section, 0) + 1
            d = vals.get(sell)
            m = re.match(r'(\d{2})[-/](\d{2})[-/](20\d{2})', _text(d)) if isinstance(d, str) else None
            day = date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else (d.date() if isinstance(d, datetime) else d if isinstance(d, date) else None)
            if day and (latest is None or day > latest):
                latest = day
    return sums, counts, latest


def parse_pnl_statement(sheets, filename=''):
    sh, top = _pnl_sheet(sheets)
    rows = sh.rows
    alltext = ' '.join(_text(v) for row in rows for _, v in row if isinstance(v, str))
    broker = next((label for pattern, label in BROKER_NAMES if re.search(pattern, alltext, re.I)), 'Broker')
    head = ' '.join(_text(v) for row in rows[:8] for _, v in row)
    fields, info, warnings = [], [], []
    stop = sh.find(r'^Reali[sz]ed (P&L|trades)$', top + 1) or sh.find(r'^(Intraday|Short Term|Long Term)( trades)?$', top + 4) or top + 20
    summary = {}
    for key, pattern, label, note in (
            ('stcg_111a', r'^Short Term P&L$', 'Short-term gain / loss on shares', ''),
            ('ltcg_112a', r'^Long Term P&L$', 'Long-term gain / loss on shares', 'Before the ₹1.25 lakh exemption; we apply it.'),
            ('intraday_profit', r'^Intraday P&L$', 'Intraday profit / loss', '')):
        v, src = sh.value(pattern, top, stop)
        summary[key] = v
        if v is not None and (v or key != 'intraday_profit'):
            _add(fields, key, label, v, src.replace(sh.name, 'Summary'), note)
    div, src = sh.value(r'^Dividends$', top, stop)
    _add(fields, 'dividends', f'Dividends from Indian companies ({broker} only)', div, src and src.replace(sh.name, 'Summary'),
         'Your AIS lists dividends from every demat account. If you read the AIS, use its total instead.')
    turnover, src = sh.value(r'^Intraday$', sh.find(r'^Turnover$', top, stop) or top, stop)
    if turnover:
        info.append({'label': 'Intraday turnover (enter it in the return next to the intraday profit)', 'value': turnover, 'source': src})
    charges, src = sh.value(r'^Total$', sh.find(r'^Charges:?$') or 0, top)
    if charges:
        info.append({'label': 'Brokerage and charges already taken into the P&L above', 'value': charges, 'source': src})
    if not fields:
        raise ReportFailure('This stocks report has no Short Term / Long Term P&L summary we recognise.')
    # Cross-check the summary against the trade list in the same file.
    sums, counts, latest = _trade_sums(sh)
    for key, section, what in (('stcg_111a', 'short', 'short-term'), ('ltcg_112a', 'long', 'long-term'), ('intraday_profit', 'intraday', 'intraday')):
        if section in sums and summary.get(key) is not None and abs(sums[section] - summary[key]) > 1:
            warnings.append(f'The {what} total in the summary ({summary[key]}) does not match the sum of its trades ({sums[section]}). Check the report before using it.')
    if counts and not any('does not match' in w for w in warnings):
        listed = ', '.join(f'{n} {k}{"-term" if k != "intraday" else ""} trade{"s" if n != 1 else ""}' for k, n in counts.items())
        info.append({'label': f'Checked: the summary matches the {listed} listed in this report', 'value': None, 'source': 'Trade list'})
    period = _period_from(head) if re.search(r'\d{2}[-/]\d{2}[-/]20\d{2}|20\d{2}\s*-\s*\d{2}', head) else None
    if not period and latest:
        fy0 = latest.year if latest.month >= 4 else latest.year - 1
        period = f'ty{fy0}-{str(fy0 + 1)[2:]}' if fy0 >= 2026 else f'ay{fy0 + 1}-{str(fy0 + 2)[2:]}'
    if broker == 'Groww':
        warnings.append('This is the stocks report only. Mutual funds bought on Groww are in a separate report (Reports → Tax filing → Capital gains: Mutual funds).')
    if broker == 'Lemonn':
        warnings.append('Lemonn is CoinSwitch’s stock app. Your crypto is in CoinSwitch’s separate crypto tax report.')
    if broker == 'Broker':
        warnings.append('We could not tell which broker this is from. Check the figures against the report before using them.')
    title = f'{broker} · {"Capital gains statement" if broker == "Groww" else "Tax statement"} (stocks)'
    return {'broker': broker if broker != 'Broker' else (filename.rsplit('.', 1)[0][:30] or 'Broker'), 'kind': 'stocks_pnl', 'title': title,
            'meta': {'period': period} if period else {}, 'fields': fields, 'info': info, 'warnings': warnings}


# --------------------------------------------------------------- INDmoney

def _is_indmoney(sheets):
    return {'LTCG', 'STCG', 'Dividend'} <= set(sheets) and any(
        'Capital Gains Summary' in _text(v) for row in sheets['LTCG'][:30] for _, v in row)


def _breakup(sh, title_pattern):
    """Asset-wise break-up: {(group, item): (amount, source)} e.g. ('Non-Equity (Others)', 'US Stocks')."""
    start = sh.find(r'Asset\s*-\s*Wise Break\s*-\s*Up')
    out, group = {'_sheet': sh.name}, None
    if start is None:
        return out
    for i in range(start + 1, min(start + 25, len(sh.rows))):
        cells = sh.rows[i]
        if not cells:
            continue
        label = _text(cells[0][1])
        if re.match(r'^(Total|Quaterly|Quarterly)', label, re.I):
            break
        if label.lower().startswith('asset category'):
            continue
        if label.startswith('-'):
            amount = next((_num(v) for _, v in cells[1:] if _num(v) is not None), None)
            out[(group, label.lstrip('- ').strip())] = (amount or ZERO, f'{sh.name} · {group} · {label.lstrip("- ").strip()}')
        else:
            group = re.sub(r'\s*-\s*', '-', label)  # "Non - Equity" → "Non-Equity"
    return out


def parse_indmoney(sheets):
    fields, info, warnings = [], [], []
    fy = next((_text(v) for row in sheets['LTCG'][:10] for j, v in row if re.search(r'20\d{2}-\d{2}', _text(v))), '')
    lt, st = Sheet('LTCG', sheets['LTCG']), Sheet('STCG', sheets['STCG'])
    lb, sb = _breakup(lt, 'LTCG'), _breakup(st, 'STCG')
    if len(lb) < 2 or len(sb) < 2:
        raise ReportFailure('This INDmoney report has no asset-wise break-up we recognise.')
    pick = lambda b, group, item: b.get((group, item), (ZERO, None))

    def total(b, pairs):
        amt, src = ZERO, []
        for g, it in pairs:
            a, s = pick(b, g, it)
            if a:
                amt += a
                src.append(s)
        return amt, ' + '.join(src) or f'{b.get("_sheet", "")} · {pairs[0][0]} (nothing sold)'

    # Indian equity (stocks, equity ETFs, equity funds)
    a, s = total(sb, [('Equity', 'Indian Stocks'), ('Equity', 'ETFs'), ('Equity', 'Mutual Funds')])
    _add(fields, 'stcg_111a', 'Short-term gain / loss on Indian shares, equity ETFs and funds', a, s or 'STCG · Equity')
    a, s = total(lb, [('Equity', 'Indian Stocks'), ('Equity', 'ETFs'), ('Equity', 'Mutual Funds')])
    _add(fields, 'ltcg_112a', 'Long-term gain / loss on Indian shares, equity ETFs and funds', a, s or 'LTCG · Equity', 'Before the ₹1.25 lakh exemption; we apply it.')
    # Non-equity: debt / other funds and listed non-equity ETFs
    a, s = total(sb, [('Non-Equity', 'ETFs'), ('Non-Equity', 'Mutual Funds'), ('Non-Equity', 'Rights Entitlements')])
    if a:
        _add(fields, 'stcg_other', 'Short-term gain on debt / other funds and ETFs (slab rate)', a, s)
    a, s = total(lb, [('Non-Equity (Listed)', 'ETFs'), ('Non-Equity (Others)', 'Mutual Funds')])
    if a:
        info.append({'label': 'Long-term gain on debt / other funds and ETFs (12.5%): add these sale by sale in “Sold a house, land, gold or a fund”', 'value': a, 'source': s})
    # US stocks
    a, s = pick(sb, 'Non-Equity', 'US Stocks')
    _add(fields, 'foreign_stcg', 'US stocks held up to 24 months', a, s or 'STCG · US Stocks')
    a, s = pick(lb, 'Non-Equity (Others)', 'US Stocks')
    _add(fields, 'foreign_ltcg', 'US stocks held more than 24 months', a, s or 'LTCG · US Stocks')
    # Dividends
    dv = Sheet('Dividend', sheets['Dividend'])
    top = dv.find(r'Dividend Summary') or 0
    ind, s1 = dv.value(r'^Indian Stocks$', top, top + 10)
    mf, s2 = dv.value(r'^Mutual Funds$', top, top + 10)
    _add(fields, 'dividends', 'Dividends from Indian stocks and funds (INDmoney only)', (ind or ZERO) + (mf or ZERO), ' + '.join(x for x in (s1, s2) if x) or 'Dividend',
         'Your AIS lists dividends from every demat account. If you read the AIS, use its total instead.')
    us, s = dv.value(r'^US Stocks$', top, top + 10)
    _add(fields, 'foreign_dividends', 'US dividends (before US tax)', us, s, 'Already the full dividend: the US tax is not added back.')
    # US tax withheld (Schedule FSI, else Form 67)
    withheld, s = None, None
    if 'Schedule FSI' in sheets:
        fsi = Sheet('Schedule FSI', sheets['Schedule FSI'])
        h = fsi.find(r'Tax paid outside India')
        col = fsi.header_col(h, r'Tax paid outside India') if h is not None else None
        t = fsi.find(r'^Total$', (h or 0) + 1)
        if col is not None and t is not None:
            withheld = next((_num(v) for j, v in fsi.rows[t] if j == col), None)
            s = 'Schedule FSI · Total · Tax paid outside India'
    if withheld is None and 'Form 67' in sheets:
        f67 = Sheet('Form 67', sheets['Form 67'])
        h = f67.find(r'Tax paid outside India')
        col = f67.header_col(h, r'Tax paid outside India') if h is not None else None
        if col is not None:
            withheld = sum((_num(v) or ZERO for r in f67.rows[h + 2:h + 12] for j, v in r if j == col and _num(v) is not None), ZERO)
            s = 'Form 67 · Tax paid outside India'
    if withheld:
        _add(fields, 'foreign_tax_withheld', 'US tax taken from your dividends', withheld, s, 'Recorded as tax paid abroad. A credit also needs Form 67.')
    # Intraday and F&O
    if 'Intraday' in sheets:
        v, s = Sheet('Intraday', sheets['Intraday']).value(r'^Taxable Gains/Losses')
        if v:
            _add(fields, 'intraday_profit', 'Intraday profit / loss (INDmoney)', v, s)
    if 'F&O' in sheets:
        fo = Sheet('F&O', sheets['F&O'])
        top = fo.find(r'F&O Summary') or 0
        h = fo.find(r'Taxable Gains/Losses', top)
        col = fo.header_col(h, r'Taxable Gains/Losses') if h is not None else None
        t = fo.find(r'^Total$', (h or 0) + 1, (h or 0) + 6)
        v = next((_num(x) for j, x in fo.rows[t] if j == col), None) if t is not None and col is not None else None
        if v:
            _add(fields, 'fno_profit', 'F&O profit / loss (INDmoney)', v, 'F&O · Total · Taxable Gains/Losses')
    # Coverage note from the report itself
    cov = Sheet('LTCG', sheets['LTCG'])
    c = cov.find(r'^Mutual Funds$', cov.find(r'Report Scope') or 0)
    if c is not None:
        cells = [_text(v) for _, v in cov.rows[c]]
        asof = re.fullmatch(r'(\d{2})/(\d{2})/(20\d{2})', cells[2]) if len(cells) >= 3 else None
        fy0 = int(re.search(r'(20\d{2})', fy).group(1)) if re.search(r'(20\d{2})', fy) else None
        stale = asof and fy0 and (int(asof.group(3)), int(asof.group(2)), int(asof.group(1))) < (fy0 + 1, 3, 31)
        if len(cells) >= 3 and cells[1] == 'All Brokers' and stale:
            warnings.append(f'Mutual-fund data in this report is current as of {cells[2]}. If you sold funds after that, refresh it in the INDmoney app first.')
    warnings.append('Indian and US stocks here are only those held on INDmoney. Add your other brokers’ reports too.')
    holdings = parse_schedule_fa(sheets) if 'Schedule FA' in sheets else []
    if holdings:
        info.append({'label': f'Schedule FA: {len(holdings)} foreign holding row(s) (account + each share purchase), ready to add to Foreign holdings', 'value': len(holdings), 'source': 'Schedule FA', 'count': True})
    return {'broker': 'INDmoney', 'kind': 'indmoney_tax', 'title': 'INDmoney · Consolidated tax report',
            'meta': {'period': _period_from(fy)} if _period_from(fy) else {}, 'fields': fields, 'info': info, 'warnings': warnings, 'holdings': holdings}


def _iso(v):
    if isinstance(v, (datetime, date)):
        return (v.date() if isinstance(v, datetime) else v).isoformat()
    m = re.match(r'(\d{4}-\d{2}-\d{2})', _text(v))
    return m.group(1) if m else None


def parse_schedule_fa(sheets):
    """INDmoney 'Schedule FA' sheet → ForeignAsset-shaped dicts (values already in rupees)."""
    sh = Sheet('Schedule FA', sheets['Schedule FA'])
    asof = next((_text(v) for row in sh.rows[:8] for _, v in row if re.search(r'December,?\s*20\d{2}', _text(v))), '')
    year = int(re.search(r'(20\d{2})', asof).group(1)) if asof else None
    if not year:
        return []
    out = []
    for table, kind in (('A2', 'custodial'), ('A3', 'equity')):
        t = sh.find(r'^' + table + r'\.')
        if t is None:
            continue
        h = sh.find(r'^Country Name$', t, t + 4)
        if h is None:
            continue
        cols = {k: sh.header_col(h, p) for k, p in (
            ('name', r'^Name of'), ('opened', r'opening date|Date of acquiring'), ('initial', r'Initial value'),
            ('peak', r'Peak'), ('closing', r'Closing'), ('income', r'Gross amount paid'), ('proceeds', r'gross proceeds'), ('code', r'Country Code'))}
        for r in sh.rows[h + 1:]:
            if not r:
                continue
            first = _text(r[0][1])
            if re.match(r'^A\d\.|^Notes?|^Disclaimer', first, re.I):
                break
            if not re.search(r'America|^\d{3}$', first + ' '.join(_text(v) for _, v in r[:2])):
                continue
            get = lambda k: next((v for j, v in r if j == cols.get(k)), None)
            opened = _iso(get('opened'))
            name = _text(get('name') or '')
            if not opened or not name:
                continue
            out.append({'name': name[:200], 'country': 'US', 'kind': kind, 'opened': opened, 'calendar_year': year,
                        'initial_value': str(_num(get('initial')) or ZERO), 'peak_value': str(_num(get('peak')) or ZERO),
                        'closing_value': str(_num(get('closing')) or ZERO), 'gross_income': str(_num(get('income')) or ZERO),
                        'gross_proceeds': str(_num(get('proceeds')) or ZERO)})
    return out


# --------------------------------------------------------------- CoinSwitch / crypto

def _vda_sheet(sheets):
    if 'Schedule VDA' in sheets:
        return Sheet('Schedule VDA', sheets['Schedule VDA'])
    for name, rows in sheets.items():
        sh = Sheet(name, rows)
        if sh.find(r'Income from transfer') is not None:
            return sh
    return None


def _is_vda_report(sheets):
    return _vda_sheet(sheets) is not None


def parse_vda(sheets):
    sh = _vda_sheet(sheets)
    h = sh.find(r'Income from transfer')
    if h is None:
        raise ReportFailure('This crypto report has no Schedule VDA table we recognise.')
    inc = sh.header_col(h, r'Income from transfer')
    tds = sh.header_col(h, r'^TDS')
    fees = sh.header_col(h, r'Fees')
    profit, loss, tds_total, fee_total, n = ZERO, ZERO, ZERO, ZERO, 0
    for r in sh.rows[h + 2:]:
        vals = dict(r)
        v = _num(vals.get(inc))
        if v is None:
            continue
        n += 1
        profit += max(ZERO, v)
        loss += min(ZERO, v)
        tds_total += _num(vals.get(tds)) or ZERO if tds is not None else ZERO
        fee_total += _num(vals.get(fees)) or ZERO if fees is not None else ZERO
    if not n:
        raise ReportFailure('The Schedule VDA sheet has no sales in it.')
    head = ' '.join(_text(v) for row in sh.rows[:8] for _, v in row)
    fields, info = [], []
    _add(fields, 'vda_profit', f'Crypto profit ({n} sale{"s" if n != 1 else ""}, profitable ones only)', profit, 'Schedule VDA · Income from transfer (positive rows)')
    if tds is not None:
        _add(fields, 'tds', 'Crypto TDS (1% under section 194S)', tds_total, 'Schedule VDA · TDS Deducted',
             'Adds to any other TDS you have. If you also have salary, client or bank TDS, add those in Taxes already paid.')
    if loss:
        info.append({'label': 'Crypto losses (cannot be set off against anything, so not used)', 'value': loss, 'source': 'Schedule VDA'})
    if fee_total:
        info.append({'label': 'Exchange fees (not deductible from crypto profit)', 'value': fee_total, 'source': 'Schedule VDA · Fees'})
    warnings = []
    rep = Sheet('Report', sheets['Report']) if 'Report' in sheets else None
    if rep:
        for pattern, what in ((r'Summary Contracts - Future', 'futures'), (r'Summary Contracts - Options', 'options')):
            i = rep.find(pattern)
            v, _ = rep.value(r'Profit from Trade', i or 0, (i or 0) + 4) if i is not None else (None, None)
            if v:
                warnings.append(f'You also have crypto {what} profit or loss ({v}). This app does not calculate crypto derivatives: ask a tax professional how to report it.')
    broker = 'CoinSwitch' if any('coinswitch' in _text(v).lower() for rows in sheets.values() for row in rows[:40] for _, v in row) or 'Boost' in sheets else 'Crypto exchange'
    return {'broker': broker, 'kind': 'vda_report', 'title': f'{broker} · Crypto tax report (Schedule VDA)',
            'meta': {'period': _period_from(head)} if _period_from(head) else {}, 'fields': fields, 'info': info, 'warnings': warnings}


# --------------------------------------------------------------- sectioned trade reports (Zerodha-style)
# Layout learnt from published documentation of Zerodha's Console "Tax P&L" (section titles such as
# "Equity - Short Term", each followed by a trade table with Symbol and Profit / Taxable Profit columns),
# not from a real file: totals are shown for checking, with a warning.

SECTION_TITLES = (
    (r'^equity\s*-\s*intraday$|^intraday(\s+trades)?$|^speculative', 'intraday'),
    (r'^equity\s*-\s*short\s*term$', 'short'),
    (r'^equity\s*-\s*long\s*term$', 'long'),
    (r'^(equity\s*-\s*)?(f\s*&\s*o|futures(\s*(and|&)\s*options)?|options|derivatives)(\s+trades)?$', 'fno'),
    (r'^mutual\s*funds$', 'mf'),
    (r'^equity\s*dividends', 'dividends'),
)
PROFIT_COLS = (r'^taxable\s*profit$', r'^profit$', r'^reali[sz]ed\s*p\s*&\s*l$', r'^net\s*p\s*&\s*l$', r'^p\s*&\s*l$')
NAME_COLS = (r'^symbol$', r'^scrip', r'^contract', r'^instrument', r'^stock\s*name$')


def _sections(sheets):
    """[(kind, sheet, title, rows as dicts)] for every titled trade table."""
    found = []
    for name, rows in sheets.items():
        i = 0
        while i < len(rows):
            row = rows[i]
            title = _text(row[0][1]) if len(row) == 1 and isinstance(row[0][1], str) else ''
            kind = next((k for pattern, k in SECTION_TITLES if title and re.search(pattern, title, re.I)), None)
            if not kind:
                i += 1
                continue
            j = i + 1
            while j < len(rows) and not rows[j]:
                j += 1
            if j >= len(rows):
                break
            header = {c: _text(v) for c, v in rows[j] if isinstance(v, str)}
            table = []
            k = j + 1
            while k < len(rows) and rows[k]:
                first = _text(rows[k][0][1])
                if len(rows[k]) == 1 and any(re.search(p, first, re.I) for p, _ in SECTION_TITLES):
                    break
                if not re.match(r'^(total|dividends are credited)', first, re.I):
                    table.append({header.get(c, c): v for c, v in rows[k]})
                k += 1
            found.append((kind, name, title, header, table))
            i = k
    return found


def _col(header, patterns):
    return next((h for h in header.values() if any(re.search(p, h, re.I) for p in patterns)), None)


def _is_sectioned(sheets):
    return any(_col(h, PROFIT_COLS) or (kind == 'dividends' and _col(h, (r'dividend amount',))) for kind, _, _, h, _ in _sections(sheets))


def parse_sectioned(sheets, filename=''):
    alltext = ' '.join(_text(v) for rows in sheets.values() for row in rows[:20] for _, v in row if isinstance(v, str))
    broker = next((label for pattern, label in BROKER_NAMES if re.search(pattern, alltext, re.I)), None)
    sections = _sections(sheets)
    if not broker and any(t.lower().startswith('equity - ') for _, _, t, _, _ in sections):
        broker = 'Zerodha'
    broker = broker or 'Broker'
    fields, info, warnings = [], [], []
    sums, turnover, latest = {}, {}, None
    for kind, sheet, title, header, table in sections:
        if kind == 'dividends':
            col = _col(header, (r'net\s*dividend\s*amount', r'dividend\s*amount', r'^amount$'))
            if col:
                sums['dividends'] = sums.get('dividends', ZERO) + sum((_num(r.get(col)) or ZERO for r in table), ZERO)
            continue
        pcol, ncol = _col(header, PROFIT_COLS), _col(header, NAME_COLS)
        if not pcol:
            continue
        per_name = {}
        for r in table:
            v = _num(r.get(pcol))
            if v is None:
                continue
            sums[kind] = sums.get(kind, ZERO) + v
            key = _text(r.get(ncol, '')) if ncol else str(len(per_name))
            per_name[key] = per_name.get(key, ZERO) + v
            ex = _col(header, (r'^exit\s*date$', r'^sell\s*date$', r'^date$'))
            day = _iso(r.get(ex)) if ex else None
            if day and (latest is None or day > latest):
                latest = day
        turnover[kind] = turnover.get(kind, ZERO) + sum((abs(v) for v in per_name.values()), ZERO)
    src = lambda k: next((f'{sheet} · {title}' for kind, sheet, title, _, _ in sections if kind == k), k)
    if 'short' in sums:
        _add(fields, 'stcg_111a', 'Short-term gain / loss on shares and equity funds', sums['short'], src('short'))
    if 'long' in sums:
        _add(fields, 'ltcg_112a', 'Long-term gain / loss on shares and equity funds', sums['long'], src('long'), 'Before the ₹1.25 lakh exemption; we apply it. The report uses the 31 Jan 2018 value for older shares.')
    if 'intraday' in sums:
        _add(fields, 'intraday_profit', 'Intraday profit / loss', sums['intraday'], src('intraday'))
        _add(fields, 'intraday_turnover', 'Intraday turnover (absolute P&L per stock)', turnover['intraday'], src('intraday'))
    if 'fno' in sums:
        _add(fields, 'fno_profit', 'F&O profit / loss', sums['fno'], src('fno'), 'Check that brokerage and charges are already deducted in this figure.')
        _add(fields, 'fno_turnover', 'F&O turnover (absolute P&L per contract)', turnover['fno'], src('fno'))
    if 'dividends' in sums:
        _add(fields, 'dividends', f'Dividends ({broker} only)', sums['dividends'], src('dividends'), 'Your AIS lists dividends from every demat account. If you read the AIS, use its total instead.')
    if 'mf' in sums:
        info.append({'label': 'Mutual fund gains in this report: equity funds go with shares, debt funds in “Sold a house, land, gold or a fund”', 'value': sums['mf'], 'source': src('mf')})
    if not fields:
        raise ReportFailure('This report has trade sections we could not total. Use “Where do I find this?” and type the totals.')
    warnings.append(f'This {broker} layout was matched from the broker’s published report format, not tested on a real file. Compare each total with the report before using it.')
    period = _period_from(alltext) if re.search(r'20\d{2}\s*-\s*\d{2}|\d{2}[-/]\d{2}[-/]20\d{2}', alltext) else None
    if not period and latest:
        y, m = int(latest[:4]), int(latest[5:7])
        fy0 = y if m >= 4 else y - 1
        period = f'ty{fy0}-{str(fy0 + 1)[2:]}' if fy0 >= 2026 else f'ay{fy0 + 1}-{str(fy0 + 2)[2:]}'
    return {'broker': broker, 'kind': 'sectioned_pnl', 'title': f'{broker} · Tax P&L (trade sections)', 'meta': {'period': period} if period else {},
            'fields': fields, 'info': info, 'warnings': warnings}


# --------------------------------------------------------------- entry points

def extract(filename: str, body: bytes, password: str = ''):
    sheets = read_workbook(body, filename, password)
    if _is_indmoney(sheets):
        result = parse_indmoney(sheets)
    elif _is_pnl_statement(sheets):
        result = parse_pnl_statement(sheets, filename)
    elif _is_vda_report(sheets):
        result = parse_vda(sheets)
    elif _is_sectioned(sheets):
        result = parse_sectioned(sheets, filename)
    elif 'Spot Trades' in sheets:
        raise ReportFailure('This is CoinSwitch’s transaction statement (a list of trades). Read CoinSwitch’s P&L / tax report instead, '
                            'the one with a “Schedule VDA” sheet: it has the profit and the TDS already worked out.')
    else:
        first = next((_text(v) for rows in sheets.values() for row in rows[:10] for _, v in row if isinstance(v, str) and len(_text(v)) > 12), '')
        raise ReportFailure('We don’t recognise this report yet'
                            + (f' (sheets: {", ".join(list(sheets)[:6])}; it starts “{first[:70]}”)' if sheets else '') + '. '
                            'Supported: stock tax P&L statements with Short Term / Long Term P&L rows (Groww, Lemonn), trade-section reports like Zerodha’s Tax P&L, the INDmoney consolidated tax report, '
                            'and crypto reports with a “Schedule VDA” sheet (CoinSwitch). For anything else, use “Where do I find this?” and type the totals.')
    result['filename'] = filename[:120]
    result['sha256'] = sha256(body).hexdigest()
    result.setdefault('holdings', [])
    return result


# When an AIS is read too, it is the complete record for these amounts: other documents' figures
# for them are shown but not added (AIS already contains them, e.g. crypto TDS and broker dividends).
AIS_COVERS = ('dividends', 'savings_interest', 'deposit_interest', 'tds', 'tcs')


def combine(docs):
    """Several documents → one total per amount, keeping each document's part."""
    has_ais = any(d.get('kind') == 'ais' for d in docs)
    order, rows = [], {}
    for i, doc in enumerate(docs):
        for f in doc.get('fields', []):
            try:
                v = D(str(f['value']))
            except (InvalidOperation, KeyError):
                raise ReportFailure('A document amount is not a valid number.') from None
            covered = has_ais and doc.get('kind') != 'ais' and f['key'] in AIS_COVERS
            use = bool(f.get('use', True)) and not covered
            if f['key'] not in rows:
                order.append(f['key'])
                rows[f['key']] = {'key': f['key'], 'label': f['label'], 'total': ZERO, 'use': False, 'parts': []}
            row = rows[f['key']]
            row['parts'].append({'doc': i, 'broker': doc.get('broker', ''), 'value': v, 'source': f.get('source', ''),
                                 'note': f.get('note', ''), 'use': use, 'covered': covered})
            if use:
                row['total'] += v
                row['use'] = True
    for row in rows.values():
        if not row['use']:  # nothing ticked by default (e.g. AIS salary): offer the figure, unticked
            row['total'] = sum((p['value'] for p in row['parts'] if not p['covered']), ZERO)
    return [rows[k] for k in order]
