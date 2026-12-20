"""Read Form 16 and AIS PDFs into suggested amounts for the user to review.

Nothing here changes a return. Each suggestion carries the printed line it came
from, so the review screen can show "found on this line". Anything not found
is simply absent; nothing is guessed or estimated.

Form 16 Part B follows the layout prescribed by Rule 31 (items 1 to 19), and
Part A ends with a "Total (Rs.)" row of the quarterly TDS summary. AIS is read
by its information codes (TDS-192, SFT-016(SB), ...), which the portal prints
in every AIS regardless of layout changes.
"""
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
import re

import pdfplumber

from .intake import MAX_BYTES, ParseFailure

# An amount: Indian or plain grouping, optional paise. Not part of a section number (17(1)),
# a date (30/06/2025), a year range (2026-27), a quarter (Q1) or list numbering ("1.").
AMOUNT = re.compile(r'(?<![\w(./-])(-?\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|-?\d+(?:\.\d{1,2})?)(?![\w)/.-])')
TAN = re.compile(r'\b[A-Z]{4}\d{5}[A-Z]\b')


def _amounts(text):
    out = []
    for m in AMOUNT.finditer(text):
        try:
            out.append(Decimal(m.group(1).replace(',', '')))
        except InvalidOperation:
            pass
    return out


class PasswordNeeded(ParseFailure):
    """A locked PDF: code is 'password_required' (none given) or 'password_wrong'."""
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def read_lines(body: bytes, password: str = ''):
    if len(body) > MAX_BYTES:
        raise ParseFailure('The file is larger than 15 MB.')
    if not body.startswith(b'%PDF'):
        raise ParseFailure('Please choose the PDF file itself (Form 16 from your employer, or AIS downloaded from the portal).')
    try:
        with pdfplumber.open(BytesIO(body), password=password or '') as pdf:
            if len(pdf.pages) > 300:
                raise ParseFailure('This PDF has too many pages for a Form 16 or AIS.')
            lines = []
            for page in pdf.pages:
                for line in (page.extract_text() or '').splitlines():
                    line = ' '.join(line.split())
                    if line:
                        lines.append(line)
    except ParseFailure:
        raise
    except Exception as exc:
        detail = type(exc).__name__ + repr(exc)
        if 'Password' in detail or 'Encrypt' in detail:
            if password:
                raise PasswordNeeded('That password did not open the PDF. For AIS it is your PAN in lowercase followed by your date of birth as DDMMYYYY (for example abcde1234f01011990).', 'password_wrong') from None
            raise PasswordNeeded('This PDF is password-protected. Enter its password. For AIS it is your PAN in lowercase followed by your date of birth as DDMMYYYY (for example abcde1234f01011990).', 'password_required') from None
        raise ParseFailure('This PDF could not be read. If it is a scanned image, type the amounts instead.') from None
    if sum(len(l) for l in lines) < 40:  # a scan: no text layer, so recognise the text
        from .ocr import OcrUnavailable, ocr_lines
        try:
            scanned = OcrLines(ocr_lines(body, password))
        except OcrUnavailable as exc:
            raise ParseFailure(str(exc)) from None
        except Exception:
            raise ParseFailure('This scanned PDF could not be read. Type the amounts from it instead.') from None
        if not scanned:
            raise ParseFailure('No text could be recognised in this scanned PDF. Type the amounts instead.')
        return scanned
    return lines


class OcrLines(list):
    """Lines recognised from a scanned PDF."""
    ocr = True


def detect(lines):
    head = ' '.join(lines[:80]).upper()
    compact = ' '.join(lines).upper().replace(' ', '')
    if 'FORMNO.16' in compact.replace('FORMNO16', 'FORMNO.16') or ('PARTB' in compact and 'SECTION17(1)' in compact):
        return 'form16'
    if 'ANNUAL INFORMATION STATEMENT' in head or re.search(r'\b(TDS|SFT)-\d{3}', ' '.join(lines)):
        return 'ais'
    return None


def _suggest(out, key, label, value, line, use=True, note='', entries=None):
    if value is None:
        return
    value = Decimal(value).quantize(Decimal('0.01'))
    if key in out and out[key]['use']:
        return  # first confident match wins
    out[key] = {'key': key, 'label': label, 'value': value, 'source': line[:240], 'use': use, 'note': note,
                'entries': entries or []}


def _entity(tail):
    """Who reported an AIS entry: the name before its (TAN/PAN), without count and amount."""
    t = re.sub(r'\s*\d+\s+-?[\d,]+(?:\.\d{1,2})?\s*$', '', tail).strip()
    t = re.sub(r'\s*\([A-Z0-9.]{8,}\)\s*$', '', t).strip()
    if ')' in t:
        t = t.rsplit(')', 1)[1].strip() or t
    return t[:80]


# ------------------------------------------------------------------ Form 16

F16 = [  # (key, pattern, take) – take 'last' amount on the line (deductible column for VI-A)
    ('s17_1', r'section\s*17\s*\(\s*1\s*\)', 'last'),
    ('s17_2', r'section\s*17\s*\(\s*2\s*\)', 'last'),
    ('s17_3', r'section\s*17\s*\(\s*3\s*\)', 'last'),
    ('other_employer', r'salary received from other employer', 'last'),
    ('hra_exempt', r'10\s*\(\s*13A\s*\)', 'last'),
    ('exempt_total', r'total amount of exemption claimed under section 10', 'last'),
    ('standard_deduction', r'16\s*\(\s*ia\s*\)', 'last'),
    ('professional_tax', r'16\s*\(\s*iii\s*\)', 'last'),
    ('salary_income', r'chargeable under the head\s*["“”]?\s*salaries', 'last'),
    ('total_80c', r'total deduction under section 80C', 'last'),
    ('s80ccd1b', r'80CCD\s*\(\s*1B\s*\)', 'last'),
    ('s80ccd2', r'80CCD\s*\(\s*2\s*\)', 'last'),
    ('s80d', r'section\s*80D(?![A-Z])', 'last'),
    ('taxable', r'total taxable income', 'last'),
    ('tax_on_income', r'tax on total income', 'last'),
    ('net_tax', r'net tax payable', 'last'),
]


def parse_form16(lines):
    found, raw, meta, warnings = {}, {}, {}, []
    text = '\n'.join(lines)
    tans = [t for t in TAN.findall(text)]
    if tans:
        meta['tan'] = tans[0]
    ay = re.search(r'Assessment\s*Year\s*:?\s*(\d{4}\s*-\s*\d{2,4})', text, re.I)
    if ay:
        meta['assessment_year'] = ay.group(1).replace(' ', '')
    in_gross = False
    for i, line in enumerate(lines):
        low = line.lower()
        if re.match(r'^1\.?\s*gross\s*salary', low):
            in_gross = True
        elif re.match(r'^2\.', low):
            in_gross = False
        elif in_gross and re.match(r'^\(d\)\s*total\b', low) and 'gross_total' not in raw:
            nums = _amounts(line)
            if nums:
                raw['gross_total'] = (nums[-1], line)
        for key, pattern, _ in F16:
            if key in raw or not re.search(pattern, line, re.I):
                continue
            # Ignore the label text itself (section numbers) and use amounts after the label.
            tail = re.split(pattern, line, maxsplit=1, flags=re.I)[-1]
            nums = _amounts(tail)
            j = i + 1
            while not nums and j < min(i + 3, len(lines)) and not any(re.search(p, lines[j], re.I) for _, p, _ in F16):
                nums = _amounts(lines[j]); j += 1
            if nums:
                raw[key] = (nums[-1], line)
        if re.match(r'^total\s*\(?\s*rs\.?\s*\)?', low) and 'tds_total' not in raw:
            nums = _amounts(line)
            if len(nums) >= 2:
                raw['tds_total'] = (nums[1], line)  # paid/credited, tax deducted, tax deposited
        if 'opting out of taxation' in low and '115bac' in low:
            meta['old_regime'] = bool(re.search(r'\byes\b', low.split('115bac')[-1]))
    if not raw:
        raise ParseFailure('This looks like a Form 16, but none of its Part B lines could be read. Type the amounts from Part B instead.')
    gross = sum((raw[k][0] for k in ('s17_1', 's17_2', 's17_3') if k in raw), Decimal(0))
    if 'gross_total' in raw and raw['gross_total'][0] != gross:
        warnings.append(f'The salary parts we read add up to {gross}, but the printed total is {raw["gross_total"][0]}. We used the printed total; check item 1 of Part B.')
        gross = raw['gross_total'][0]
    if gross:
        _suggest(found, 'salary', 'Gross salary from this employer (Part B item 1: 17(1) + 17(2) + 17(3))', gross,
                 ' | '.join(raw[k][1] for k in ('s17_1', 's17_2', 's17_3') if k in raw))
    if 'tds_total' in raw:
        _suggest(found, 'tds', 'Tax deducted by this employer (Part A total)', raw['tds_total'][0], raw['tds_total'][1],
                 note='Check it also appears in Form 26AS / AIS; only TDS shown there can be claimed.')
    if 's80ccd2' in raw and raw['s80ccd2'][0]:
        _suggest(found, 'employer_nps', 'Employer contribution to NPS, 80CCD(2)', raw['s80ccd2'][0], raw['s80ccd2'][1],
                 note='Also enter your basic salary + DA in the Salary question; the deduction is capped at 14% of it.')
    if 'total_80c' in raw and raw['total_80c'][0]:
        _suggest(found, '80c', '80C / 80CCC / 80CCD(1) as declared to your employer', raw['total_80c'][0], raw['total_80c'][1],
                 use=bool(meta.get('old_regime')), note='Only matters for the old regime. Check against your own proof.')
    if 's80ccd1b' in raw and raw['s80ccd1b'][0]:
        _suggest(found, '80ccd1b', 'Additional NPS, 80CCD(1B)', raw['s80ccd1b'][0], raw['s80ccd1b'][1], use=bool(meta.get('old_regime')))
    if 's80d' in raw and raw['s80d'][0]:
        _suggest(found, '80d_self', 'Health insurance, 80D', raw['s80d'][0], raw['s80d'][1], use=bool(meta.get('old_regime')),
                 note='Form 16 may combine self and parents. Split it in the deductions question if needed.')
    info = []
    for key, label in (('other_employer', 'Salary from a previous employer reported in this Form 16 (item 1(e))'),
                       ('hra_exempt', 'HRA exemption allowed by the employer (old regime only)'),
                       ('professional_tax', 'Professional tax (old regime only)'),
                       ('standard_deduction', 'Standard deduction used by the employer'),
                       ('taxable', 'Employer’s figure for total taxable income'),
                       ('tax_on_income', 'Employer’s figure for tax on total income'),
                       ('net_tax', 'Employer’s figure for net tax payable')):
        if key in raw and raw[key][0]:
            info.append({'label': label, 'value': raw[key][0].quantize(Decimal('0.01')), 'source': raw[key][1][:240]})
    if 'other_employer' in raw and raw['other_employer'][0]:
        warnings.append('This Form 16 also reports salary from a previous employer. Upload that employer’s Form 16 as well and keep only each employer’s own salary, or the salary will be counted twice.')
    if meta.get('assessment_year') and meta['assessment_year'] not in ('2026-27', '2026-2027'):
        warnings.append(f'This Form 16 is for AY {meta["assessment_year"]}, not the year of this return.')
    if 'salary' not in found:
        warnings.append('Gross salary (Part B item 1) was not found. Type it from Part B.')
    if 'tds' not in found:
        warnings.append('The Part A tax total was not found. Take TDS from Form 26AS instead.')
    title = 'Form 16' + (f' · employer TAN {meta["tan"]}' if meta.get('tan') else '')
    return {'kind': 'form16', 'title': title, 'meta': meta, 'fields': list(found.values()), 'info': info, 'warnings': warnings}


# ---------------------------------------------------------------------- AIS
# Codes look like TDS-194A, TDS-393(1)[Table: S.No. 7], SFT-016(SB), SFT-2518-EMF(M),
# SFT-2518(Pur). Under the Income-tax Act 2025 every TDS is section 393, so the
# description ("Dividend received", "Interest ...", "Salary ...") says what the
# income is; the old 1961 codes are kept as a fallback.

CODE = re.compile(
    r'\b(?P<kind>TDS|TCS)-(?P<sec>\d{3}[A-Z]{0,3})(?:\(\d+\))?(?:\s*\[Table:\s*S\.\s*No\.\s*(?P<table>\d+)\])?'
    r'|\bSFT-(?P<sft>\d{3,4}(?:-[A-Z]+)?)(?P<sub>\s*\([A-Za-z]+\))?', re.I)
QUARTER_ROW = re.compile(r'\bQ[1-4]\b', re.I)
OLD_CODES = {'192': 'salary', '194A': 'interest', '194': 'dividend', '194K': 'mf_income', '194S': 'vda', '194J': 'professional',
             '206CQ': 'remittance', '015': 'dividend', '018': 'sale', '017': 'purchase'}


def _nature(block):
    d = block['description'].lower()
    # Transactions first: "Sale of ... units of mutual fund" is a sale value, never income.
    if 'sale of' in d or 'redemption' in d or 'transfer of' in d and 'virtual digital' not in d:
        return 'sale'
    if 'purchase' in d:
        return 'purchase'
    if 'income' in d and ('units of mutual fund' in d or 'in respect of units' in d):
        return 'mf_income'   # IDCW from mutual funds (194K); not part of SFT-015 company dividends
    if 'dividend' in d:
        return 'dividend'
    if 'interest' in d:
        if 'saving' in d:
            return 'interest_sb'
        if any(w in d for w in ('time deposit', 'term deposit', 'fixed deposit', 'recurring')):
            return 'interest_td'
        return 'interest'
    if 'salary' in d:
        return 'salary'
    if 'virtual digital' in d:
        return 'vda'
    if 'professional' in d or 'technical' in d:
        return 'professional'
    if 'sale of' in d or 'redemption' in d:
        return 'sale'
    if 'purchase' in d:
        return 'purchase'
    code = block['code']
    if code.startswith('SFT-016'):
        return 'interest_sb' if '(SB)' in code else 'interest_td'
    return OLD_CODES.get(code.split('-', 1)[1].split('(')[0], 'other')


def _year(lines):
    head = ' '.join(lines[:12])
    ty = re.search(r'Tax\s*Year\s*\(?T\.?Y\.?\)?\s*(\d{4})\s*-\s*(\d{2})', head, re.I)
    if ty:
        return f'ty{ty.group(1)}-{ty.group(2)}'
    fy = re.search(r'Financial\s*Year\s*:?\s*(\d{4})\s*-\s*(\d{2})', head, re.I)
    if fy:
        start = int(fy.group(1))
        return f'ay{start + 1}-{str(start + 2)[2:]}'
    return None


def parse_ais(lines):
    blocks, payments = [], []
    current, in_payments = None, False
    for line in lines:
        if re.match(r'^Part\s*B3', line, re.I):
            in_payments, current = True, None
            continue
        if re.match(r'^Part\s*B[0-9]', line, re.I):
            in_payments = False
        if in_payments:
            m = re.match(r'^\d+\s+(\d{4}-\d{2})\s+Income\s*Tax\s+(Self|Advance|Regular|Tax on)\b.*?(\d{2}/\d{2}/\d{4})', line, re.I)
            if m:
                nums = _amounts(line.split(m.group(2), 1)[1].split(m.group(3))[0])
                if len(nums) >= 5:
                    payments.append({'year': m.group(1), 'type': m.group(2).title(), 'amount': nums[4], 'date': m.group(3), 'line': line})
            continue
        m = CODE.search(line)
        if m:
            if m.group('kind'):
                code = f"{m.group('kind').upper()}-{m.group('sec').upper()}" + (f"[T{m.group('table')}]" if m.group('table') else '')
            else:
                code = 'SFT-' + m.group('sft').upper() + (m.group('sub').strip().upper() if m.group('sub') else '')
            tail = line[m.end():]
            nums = _amounts(tail)
            current = {'code': code, 'line': line, 'description': tail, 'amount': nums[-1] if nums else None, 'rows': []}
            current['nature'] = _nature(current)
            blocks.append(current)
            continue
        if current is None:
            continue
        nums = _amounts(line)
        if QUARTER_ROW.search(line) and len(nums) >= 2:
            if not re.search(r'\binactive\b', line, re.I):
                current['rows'].append((nums, line))
        elif current['amount'] is None and nums and not QUARTER_ROW.search(line) and not re.match(r'^SR\.?\s*NO', line, re.I):
            current['amount'] = nums[-1]
    if not blocks and not payments:
        raise ParseFailure('No AIS information codes (TDS-…, SFT-…) were found. Download the AIS as PDF from the portal (AIS → Download) and try again.')

    def pick(*natures, prefix=None):
        picked = [b for b in blocks if b['nature'] in natures and (prefix is None or b['code'].startswith(prefix))]
        return sum((b['amount'] for b in picked if b['amount'] is not None), Decimal(0)), picked

    def lines_of(picked):
        return ' | '.join(b['line'] for b in picked)

    def entries_of(picked):
        return [{'name': _entity(b['description']) or b['code'], 'amount': b['amount']} for b in picked if b['amount'] is not None]

    found, info, warnings = {}, [], []
    sb, sb_b = pick('interest_sb', prefix='SFT')
    if not sb_b:
        sb, sb_b = pick('interest_sb')
    if sb_b:
        _suggest(found, 'savings_interest', 'Savings account interest', sb, lines_of(sb_b), entries=entries_of(sb_b))
    td, td_b = pick('interest_td', prefix='SFT')
    if not td_b:
        td, td_b = pick('interest_td', 'interest', prefix='TDS')
    if td_b:
        _suggest(found, 'deposit_interest', 'Deposit and other interest', td, lines_of(td_b), entries=entries_of(td_b),
                 note='' if td_b[0]['code'].startswith('SFT') else 'Read from TDS entries, which can also include other interest. Check against your bank certificates.')
    div, div_b = pick('dividend', prefix='SFT')
    if not div_b:
        div, div_b = pick('dividend', prefix='TDS')
    mf, mf_b = pick('mf_income')
    if div_b or mf_b:
        _suggest(found, 'dividends', f'Indian dividends ({len(div_b) + len(mf_b)} entr{"y" if len(div_b) + len(mf_b) == 1 else "ies"}'
                 + (', including mutual-fund income' if mf_b else '') + ')', div + mf, lines_of(div_b + mf_b), entries=entries_of(div_b + mf_b))
    # Detail rows end with: amount paid/credited, tax deducted/collected, tax deposited (+ status).
    tds_blocks = [b for b in blocks if b['code'].startswith('TDS-')]
    tds = sum((r[0][-2] for b in tds_blocks for r in b['rows'] if len(r[0]) >= 3), Decimal(0))
    tcs = sum((r[0][-2] for b in blocks if b['code'].startswith('TCS-') for r in b['rows'] if len(r[0]) >= 3), Decimal(0))
    if tds_blocks and any(b['rows'] for b in tds_blocks) and not tds:
        info.append({'label': f'No tax was deducted on the {len(tds_blocks)} TDS entr' + ('y' if len(tds_blocks) == 1 else 'ies') + ' in this AIS', 'value': Decimal('0.00'), 'source': 'TDS deducted column'})
    elif tds_blocks and any(b['rows'] for b in tds_blocks):
        _suggest(found, 'tds', 'Total TDS deducted (all TDS entries, active rows only)', tds,
                 f'Sum of the “TDS deducted” column across {len(tds_blocks)} TDS entr{"y" if len(tds_blocks) == 1 else "ies"}',
                 use=bool(tds), note='Salary TDS is included. If you also read your Form 16, keep only one of them.' if any(b['nature'] == 'salary' for b in tds_blocks) else '')
    elif tds_blocks:
        warnings.append('TDS entries were found but not their quarterly detail rows, so the tax deducted could not be read. Take TDS from Form 26AS.')
    if tcs:
        _suggest(found, 'tcs', 'Total TCS collected', tcs, 'Sum of the “TCS collected” column across TCS entries')
    sal, sal_b = pick('salary', prefix='TDS')
    if sal_b and sal:
        _suggest(found, 'salary', 'Salary paid by employer(s)', sal, lines_of(sal_b), use=False, entries=entries_of(sal_b),
                 note='Use your Form 16 for salary when you have it. AIS shows the amount on which TDS was deducted.')
    for nature, label in (('professional', 'Professional / technical fees from Indian clients'),
                          ('vda', 'Crypto (VDA) sale value: not your gain'),
                          ('sale', 'Sale of shares / mutual-fund units: sale value, not your gain'),
                          ('purchase', 'Purchase of shares / mutual-fund units')):
        amount, picked = pick(nature)
        if picked and amount:
            info.append({'label': label + f' ({len(picked)} entr{"y" if len(picked) == 1 else "ies"})', 'value': amount.quantize(Decimal('0.01')), 'source': lines_of(picked)[:240], 'entries': entries_of(picked)})
    for p in payments:
        info.append({'label': f'Tax you paid: {p["type"]} tax for FY {p["year"]}, deposited {p["date"]}', 'value': p['amount'].quantize(Decimal('0.01')), 'source': p['line'][:240]})
    if any(p['type'] in ('Advance', 'Self') for p in payments):
        warnings.append('Tax payments are listed under “Also in this document”. Add an advance-tax or self-assessment payment for this year in Taxes already paid, with its date. A payment for an earlier year does not count here.')
    other = sorted({b['code'] for b in blocks if b['nature'] == 'other'})
    if other:
        warnings.append('Also in your AIS and not read automatically: ' + ', '.join(other) + '. Check them in the AIS itself.')
    warnings.append('AIS can contain duplicates or items that are not yours. If something is wrong, give feedback on it in the AIS screen of the portal.')
    year = _year(lines)
    return {'kind': 'ais', 'title': 'Annual Information Statement (AIS)', 'meta': {'period': year} if year else {},
            'fields': list(found.values()), 'info': info, 'warnings': warnings}


def extract(filename: str, body: bytes, password: str = ''):
    if filename.lower().endswith('.pdf') and not body.startswith(b'%PDF'):
        raise ParseFailure('Please choose the PDF file itself (Form 16 from your employer, or AIS downloaded from the portal). This file is named .pdf but is not a PDF.')
    if not body.startswith(b'%PDF'):  # a spreadsheet / table report from a broker or exchange
        from .broker_reports import ReportFailure, extract as extract_report
        try:
            return extract_report(filename, body, password)
        except ReportFailure as exc:
            failure = ParseFailure(str(exc))
            failure.code = getattr(exc, 'code', None)
            raise failure from None
    lines = read_lines(body, password)
    kind = detect(lines)
    if kind == 'form16':
        result = parse_form16(lines)
    elif kind == 'ais':
        result = parse_ais(lines)
    else:
        raise ParseFailure('This does not look like a Form 16 or an AIS. Check the file and try again.')
    if getattr(lines, 'ocr', False):
        result['meta']['ocr'] = True
        result['warnings'].insert(0, 'This PDF is a scan, so its text was recognised by the computer. Nothing is ticked: compare each amount with the document, then tick the ones that match.')
        for field in result['fields']:
            field['use'] = False
            field['note'] = ('Read from a scan: check every digit. ' + field.get('note', '')).strip()
    result['filename'] = filename[:120]
    result['sha256'] = sha256(body).hexdigest()
    return result


# ------------------------------------------------------- layout inspection

PERSONAL = re.compile(r'(name|address|date of birth|dob|mobile|e-?mail|aadhaar|father|flat|road|pin ?code|locality)', re.I)


def redacted_layout(lines):
    """Lines of a document with personal identifiers removed, for diagnosing
    a new layout. Codes, headings, amounts and row structure are kept."""
    out, in_part_a = [], True
    for line in lines:
        if re.match(r'^Part\s*B', line, re.I) or CODE.search(line):
            in_part_a = False
        if in_part_a and not re.search(r'annual information statement|form no', line, re.I):
            out.append('[identity section line removed]')
            continue
        if re.search(r'(?<![(\w.])[A-Z]{5}\d{4}[A-Z](?![.\w)])', line) and not CODE.search(line):
            out.append('[line with PAN removed]')
            continue
        if PERSONAL.search(line) and not CODE.search(line):
            out.append('[personal line removed]')
            continue
        line = re.sub(r'\b[A-Z]{5}\d{4}[A-Z]\.[A-Z]{2}\d{3}\b', '[REPORTING-ENTITY-ID]', line)
        line = re.sub(r'\b[A-Z]{5}\d{4}[A-Z]\b', '[PAN]', line)
        line = re.sub(r'\b[A-Z]{4}\d{5}[A-Z]\b', '[TAN]', line)
        line = re.sub(r'\b\d{9,}\b', '[NUMBER]', line)
        line = re.sub(r'[\w.+-]+@[\w-]+\.[\w.]+', '[EMAIL]', line)
        out.append(line)
    return out
