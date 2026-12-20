"""Broker / exchange Excel reports: read, combine, review and apply (sample files with made-up figures)."""
import io
import zipfile
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.rules import load_pack
from engine.compute import compute
from engine.documents import apply_document
from engine.models import ReturnData
from parsers.broker_reports import ReportFailure, combine, extract

EX = Path(__file__).resolve().parents[1] / 'examples'


def read(name):
    return extract(name, (EX / name).read_bytes())


def values(doc):
    return {f['key']: f['value'] for f in doc['fields']}


def test_groww_summary_rows():
    d = read('groww-sample.xlsx')
    assert d['broker'] == 'Groww' and d['meta']['period'] == 'ay2026-27'
    assert values(d) == {'stcg_111a': D('18250.40'), 'ltcg_112a': D('-5120.75'), 'intraday_profit': D('412.35'), 'dividends': D('1840.00')}
    assert any('Intraday turnover' in i['label'] and i['value'] == D('2310.50') for i in d['info'])
    assert next(f for f in d['fields'] if f['key'] == 'stcg_111a')['source'] == 'Summary · Short Term P&L'


def test_indmoney_uses_the_asset_wise_break_up():
    d = read('indmoney-sample.xlsx')
    v = values(d)
    assert v['ltcg_112a'] == D('29900.00')            # Indian stocks 21,900 + equity funds 8,000
    assert v['stcg_111a'] == D('-3050.00')
    assert v['stcg_other'] == D('1500.00')            # debt fund, not US stocks
    assert v['foreign_stcg'] == D('4960.00') and v['foreign_ltcg'] == D('8980.00')
    assert v['dividends'] == D('1500.00')             # Indian stocks 1,200 + funds 300
    assert v['foreign_dividends'] == D('3000.50') and v['foreign_tax_withheld'] == D('750.00')
    assert 'intraday_profit' not in v and 'fno_profit' not in v      # zero sheets add nothing
    assert len(d['holdings']) == 3 and d['holdings'][0]['kind'] == 'custodial' and d['holdings'][2]['gross_proceeds'] == '19960.00'
    assert not any('current as of' in w for w in d['warnings'])      # coverage runs to 31 March


def test_crypto_report_counts_only_profits_and_finds_tds():
    d = read('coinswitch-sample.xlsx')
    assert d['broker'] == 'CoinSwitch'
    assert values(d) == {'vda_profit': D('6000.00'), 'tds': D('640.00')}
    assert any('losses' in i['label'] and i['value'] == D('-2000.00') for i in d['info'])


def test_combining_reports_adds_each_amount_and_keeps_the_parts():
    rows = {r['key']: r for r in combine([read('groww-sample.xlsx'), read('indmoney-sample.xlsx'), read('coinswitch-sample.xlsx')])}
    assert rows['stcg_111a']['total'] == D('15200.40')
    assert [(p['broker'], p['value']) for p in rows['ltcg_112a']['parts']] == [('Groww', D('-5120.75')), ('INDmoney', D('29900.00'))]
    assert rows['tds']['total'] == D('640.00')


def test_applying_combined_amounts_and_holdings():
    docs = [read('groww-sample.xlsx'), read('indmoney-sample.xlsx'), read('coinswitch-sample.xlsx')]
    totals = {r['key']: str(r['total']) for r in combine(docs)}
    data = ReturnData()
    data.profile.residency, data.profile.residency_confirmed = 'ROR', True
    data = apply_document(data, totals, 'Groww + INDmoney + CoinSwitch reports (reviewed)', docs[1]['holdings'])
    assert {'india', 'trading', 'foreign'} <= set(data.guide.sources) and data.guide.answers['deducted'] == 'yes'
    assert data.guide.overseas_withholding == D('750.00') and data.guide.answers['withholding'] == 'yes'
    assert len(data.foreign_assets) == 3 and 'assets' in data.guide.completed
    r = compute(data, load_pack('ay2026-27'), date(2026, 7, 20))
    assert D(r['input_totals']['ltcg_112a']) == D('24779.25')                     # a negative part is fine
    assert not any('Schedule FA' in b for b in r['blockers'])
    again = apply_document(data, {}, 'Groww + INDmoney + CoinSwitch reports (reviewed)', docs[1]['holdings'])
    assert len(again.foreign_assets) == 3                                        # same report replaces, never duplicates


def test_unknown_or_unsafe_files_are_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('[Content_Types].xml', '<x/>')
    with pytest.raises(ReportFailure):
        extract('odd.xlsx', buf.getvalue())
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('big.xml', b'0' * (130 * 1024 * 1024))
    with pytest.raises(ReportFailure, match='too large'):
        extract('bomb.xlsx', bomb.getvalue())
    with pytest.raises(ReportFailure):
        extract('not.xlsx', b'hello')


def test_extract_and_combine_endpoints(tmp_path):
    with TestClient(create_app(tmp_path / 'v.vault'), base_url='http://127.0.0.1:8765') as c:
        c.headers['X-ITR-Token'] = c.get('/api/session').json()['token']
        res = c.post('/api/documents/extract', content=(EX / 'groww-sample.xlsx').read_bytes(), headers={'X-File-Name': 'groww.xlsx'})
        assert res.status_code == 200 and res.json()['broker'] == 'Groww'
        doc = res.json()
        out = c.post('/api/documents/combine', json={'docs': [doc, doc]}).json()
        assert {r['key']: r['total'] for r in out}['stcg_111a'] in ('36500.80', '36500.8')
        assert c.get('/api/examples/indmoney-sample.xlsx').content.startswith(b'PK')


def test_lemonn_statement_year_from_sale_dates_and_trade_check():
    d = read('lemonn-sample.xlsx')
    assert d['broker'] == 'Lemonn' and d['kind'] == 'stocks_pnl'
    assert d['meta']['period'] == 'ay2026-27'          # "financial year 2026" is ambiguous; sales in Jun / Dec 2025 decide
    assert values(d) == {'stcg_111a': D('1200.50'), 'ltcg_112a': D('-3000.00')}   # zero intraday adds nothing
    assert any('matches the 1 short-term trade, 1 long-term trade' in i['label'] for i in d['info'])
    g = read('groww-sample.xlsx')
    assert g['broker'] == 'Groww' and not any('does not match' in w for w in g['warnings'])


def test_summary_that_disagrees_with_its_trades_is_flagged():
    from openpyxl import load_workbook
    wb = load_workbook(EX / 'lemonn-sample.xlsx')
    wb.active['B14'] = -2500          # summary long-term no longer equals the trade list (-3000)
    buf = io.BytesIO(); wb.save(buf)
    d = extract('edited.xlsx', buf.getvalue())
    assert any('long-term total in the summary' in w and 'does not match' in w for w in d['warnings'])


def test_transaction_statement_points_to_the_pnl_report():
    from openpyxl import Workbook
    wb = Workbook(); wb.active.title = 'Spot Trades'; wb.active['A1'] = 'Personal Information'
    buf = io.BytesIO(); wb.save(buf)
    with pytest.raises(ReportFailure, match='Schedule VDA'):
        extract('Transaction Statement.xlsx', buf.getvalue())


def test_zerodha_trade_sections_add_up_and_work_out_turnover():
    d = read('zerodha-sample.xlsx')
    assert d['broker'] == 'Zerodha' and d['meta']['period'] == 'ay2026-27'
    v = values(d)
    assert v['stcg_111a'] == D('3500') and v['ltcg_112a'] == D('11000') and v['dividends'] == D('220')
    assert v['intraday_profit'] == D('70')                            # 150 − 60 − 20
    assert v['intraday_turnover'] == D('190')                         # |150 − 20| + |−60|: per stock, not per trade
    assert v['fno_profit'] == D('2000') and v['fno_turnover'] == D('14000')   # |12000 − 4000| + |−6000|
    assert any('not tested on a real file' in w for w in d['warnings'])


def test_zerodha_turnover_flows_into_the_return():
    d = read('zerodha-sample.xlsx')
    data = ReturnData()
    data.profile.residency, data.profile.residency_confirmed = 'ROR', True
    data = apply_document(data, {k: str(v) for k, v in values(d).items()}, 'Zerodha Tax P&L (reviewed)')
    assert 'trading' in data.guide.sources
    r = compute(data, load_pack('ay2026-27'), date(2026, 7, 20))
    assert r['form'] == 'ITR-3' and D(r['audit']['turnover']) == D('14190') and r['audit']['applies'] is False
