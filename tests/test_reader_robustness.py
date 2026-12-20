"""Trying to break the document reader: passwords, odd formats, overlaps and junk (synthetic files only)."""
import io
from decimal import Decimal as D
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from parsers.broker_reports import combine, extract as read_report
from parsers.intake import ParseFailure
from parsers.tax_documents import extract
from tools.make_sample_documents import AIS, FORM16, pdf

EX = Path(__file__).resolve().parents[1] / 'examples'
LEMONN_CSV = '''Name,SAMPLE INVESTOR
Tax Statement for stocks for financial year 2026
Realized P&L
Intraday P&L,0
Short Term P&L,"1,200.50"
Long Term P&L,-3000
Short Term Trades
Stock Name,ISIN,Quantity,Buy Date,Buy Price,Buy Value,Sell Date,Sell Price,Sell Value,Realised P&L
SAMPLE FOUR LTD,INE000D01010,10,13/11/2024,500,5000,25/06/2025,620.05,6200.5,1200.5
Long Term Trades
Stock Name,ISIN,Quantity,Buy Date,Buy Price,Buy Value,Sell Date,Sell Price,Sell Value,Realised P&L
SAMPLE FIVE LTD,INE000E01010,20,18/10/2024,1000,20000,08/12/2025,850,17000,-3000
Disclaimer
Nu Investors Private Limited (Lemonn) sample
'''


def keyed(doc):
    return {f['key']: f['value'] for f in doc['fields']}


# ------------------------------------------------------------------ passwords

def test_each_pdf_can_have_its_own_password(tmp_path):
    form16, ais = pdf(FORM16, 'employer-pw-1'), pdf(AIS, 'abcde1234f01011990')
    with TestClient(create_app(tmp_path / 'v.vault'), base_url='http://127.0.0.1:8765') as c:
        c.headers['X-ITR-Token'] = c.get('/api/session').json()['token']
        post = lambda body, pw='': c.post('/api/documents/extract', content=body, headers={'X-File-Name': 'f.pdf', 'X-PDF-Password': pw})
        r = post(form16)
        assert r.status_code == 422 and r.json()['code'] == 'password_required'
        r = post(form16, 'abcde1234f01011990')                   # the AIS password does not open Form 16
        assert r.status_code == 422 and r.json()['code'] == 'password_wrong'
        assert post(form16, 'employer-pw-1').json()['kind'] == 'form16'
        assert post(ais, 'abcde1234f01011990').json()['kind'] == 'ais'


def test_wrong_and_missing_passwords_are_told_apart():
    body = pdf(AIS, 'secret-1')
    with pytest.raises(ParseFailure) as missing:
        extract('a.pdf', body)
    with pytest.raises(ParseFailure) as wrong:
        extract('a.pdf', body, 'nope')
    assert missing.value.code == 'password_required' and wrong.value.code == 'password_wrong'


# ------------------------------------------------------------------ formats

def test_csv_and_text_tables_read_like_excel():
    d = read_report('lemonn.csv', LEMONN_CSV.encode())
    assert d['broker'] == 'Lemonn' and keyed(d) == {'stcg_111a': D('1200.50'), 'ltcg_112a': D('-3000.00')}
    tsv = LEMONN_CSV.replace(',', '\t').replace('"1\t200.50"', '1200.50')
    assert keyed(read_report('lemonn.xls', tsv.encode('utf-16')))['ltcg_112a'] == D('-3000.00')   # "xls" that is really text


def test_html_table_saved_as_xls():
    rows = [r.split(',') for r in LEMONN_CSV.replace('"1,200.50"', '1200.50').splitlines()]
    html = '<html><body><table>' + ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows) + '</table></body></html>'
    d = read_report('statement.xls', html.encode())
    assert keyed(d)['stcg_111a'] == D('1200.50') and any('matches' in i['label'] for i in d['info'])


def test_damaged_old_style_excel_gets_a_clear_message():
    # Real .xls and password-protected files are read now (tests/test_new_formats.py); a damaged one must still explain itself.
    cfb = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00' * 600
    with pytest.raises(ParseFailure) as old:
        extract('old.xls', cfb)
    assert old.value.code == 'old_xls' and 'could not be opened' in str(old.value)
    with pytest.raises(ParseFailure):
        extract('locked.xlsx', cfb + 'EncryptedPackage'.encode('utf-16-le') + b'\x00' * 50)


@pytest.mark.parametrize('body,name', [(b'', 'empty.csv'), (b'\x00\x01\x02\x03' * 400, 'binary.bin'), (b'just words, nothing else', 'note.txt'),
                                       (b'PK\x03\x04broken', 'broken.xlsx'), (b'<table><tr><td>Hello</td></tr></table>', 'page.html')])
def test_junk_is_refused_without_crashing(body, name):
    with pytest.raises(ParseFailure):
        extract(name, body)


def test_a_pdf_name_on_something_else():
    with pytest.raises(ParseFailure, match='not a PDF'):
        extract('report.pdf', (EX / 'groww-sample.xlsx').read_bytes())


# ------------------------------------------------------------------ overlaps

def test_ais_wins_for_dividends_interest_and_tds():
    ais = extract('ais.pdf', pdf(AIS, 'pw'), 'pw')
    crypto = read_report('cs.xlsx', (EX / 'coinswitch-sample.xlsx').read_bytes())
    groww = read_report('g.xlsx', (EX / 'groww-sample.xlsx').read_bytes())
    rows = {r['key']: r for r in combine([ais, crypto, groww])}
    ais_tds = keyed(ais)['tds']
    assert rows['tds']['total'] == ais_tds                                   # crypto TDS is already inside AIS
    assert [p['covered'] for p in rows['tds']['parts']] == [False, True]
    if 'dividends' in keyed(ais):
        assert rows['dividends']['total'] == keyed(ais)['dividends']
    assert rows['stcg_111a']['total'] == D('18250.40') and rows['vda_profit']['total'] == D('6000.00')   # not in AIS: added
    no_ais = {r['key']: r for r in combine([crypto, groww])}
    assert no_ais['tds']['total'] == D('640.00') and no_ais['dividends']['total'] == D('1840.00')


def test_unticked_suggestions_still_show_a_total():
    rows = combine([{'kind': 'ais', 'broker': 'AIS', 'fields': [{'key': 'salary', 'label': 'Salary', 'value': '900000', 'use': False}]}])
    assert rows[0]['use'] is False and rows[0]['total'] == D('900000')
