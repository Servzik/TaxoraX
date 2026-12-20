"""Reading Form 16 / AIS PDFs into reviewed amounts (synthetic documents only)."""
from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.rules import load_pack
from engine.compute import compute
from engine.documents import apply_document
from engine.models import ReturnData
from parsers.intake import ParseFailure
from parsers.tax_documents import extract
from tools.make_sample_documents import AIS, FORM16, pdf

PASSWORD = 'abcde1234f01011990'


def fields(result):
    return {f['key']: f for f in result['fields']}


def test_form16_reads_salary_tds_and_employer_figures():
    r = extract('f16.pdf', pdf(FORM16))
    f = fields(r)
    assert r['kind'] == 'form16' and r['meta'] == {'tan': 'BLRE12345F', 'assessment_year': '2026-27', 'old_regime': False}
    assert f['salary']['value'] == D('1800000.00') and f['salary']['use']          # 17(1) 17,40,000 + 17(2) 60,000
    assert f['tds']['value'] == D('154800.00') and 'Total (Rs.)' in f['tds']['source']
    assert 'employer_nps' not in f                                                 # 80CCD(2) deductible amount is 0
    info = {i['label']: i['value'] for i in r['info']}
    assert info['Employer’s figure for total taxable income'] == D('1725000.00')
    assert not any('previous employer' in w for w in r['warnings'])


def test_form16_old_regime_deductions_and_previous_employer():
    lines = [l.replace('u/s 115BAC(1A)? No', 'u/s 115BAC(1A)? Yes')
              .replace('80CCD (2) 0.00 0.00', '80CCD (2) 84000.00 84000.00')
              .replace('80CCD(1) 150000.00 0.00', '80CCD(1) 150000.00 150000.00')
              .replace('other employer(s) 0.00', 'other employer(s) 300000.00') for l in FORM16]
    r = extract('f16.pdf', pdf(lines))
    f = fields(r)
    assert r['meta']['old_regime'] is True
    assert f['employer_nps']['value'] == D('84000.00') and f['employer_nps']['use']
    assert f['80c']['value'] == D('150000.00') and f['80c']['use']                 # old regime -> ticked
    assert any('previous employer' in w for w in r['warnings'])


def test_ais_reads_interest_dividends_and_tds():
    r = extract('ais.pdf', pdf(AIS))
    f = fields(r)
    assert r['kind'] == 'ais'
    assert f['savings_interest']['value'] == D('12000.00')
    assert f['deposit_interest']['value'] == D('40000.00')
    assert f['dividends']['value'] == D('5000.00') and 'SFT-015' in f['dividends']['source']
    assert f['tds']['value'] == D('158800.00')                                    # 4 x 38,700 salary + 4,000 FD
    assert f['salary']['use'] is False                                            # Form 16 is the better source
    assert any('SFT-018' in i['source'] and 'not your gain' in i['label'] for i in r['info'])


def test_password_protected_ais():
    body = pdf(AIS, PASSWORD)
    with pytest.raises(ParseFailure, match='password-protected'):
        extract('ais.pdf', body)
    with pytest.raises(ParseFailure, match='did not open'):
        extract('ais.pdf', body, 'wrong')
    assert fields(extract('ais.pdf', body, PASSWORD))['tds']['value'] == D('158800.00')


@pytest.mark.parametrize('body,message', [(b'hello', 'PDF file itself'), (pdf(['A shopping list', 'Milk 2']), 'does not look like')])
def test_rejects_other_files(body, message):
    with pytest.raises(ParseFailure, match=message):
        extract('x.pdf', body)


def test_apply_fills_questions_with_document_evidence():
    data = apply_document(ReturnData(), {'salary': '1800000', 'tds': '154800'}, 'Form 16 · employer TAN BLRE12345F (reviewed)')
    assert 'salary' in data.guide.sources and data.guide.answers['deducted'] == 'yes'
    salary = next(e for e in data.entries if e.category == 'salary')
    assert salary.amount == D('1800000') and salary.evidence.source.startswith('Form 16') and salary.evidence.confirmed
    data = apply_document(data, {'savings_interest': '12000', 'deposit_interest': '40000'}, 'AIS (reviewed)')
    r = compute(data, load_pack('ay2026-27'), date(2026, 7, 20))['regimes']['new']
    assert r['total_income'] == D('1777000')                                      # 17,25,000 salary + 52,000 interest
    with pytest.raises(ValueError, match='cannot be filled'):
        apply_document(data, {'not_a_field': '1'}, 'x')
    with pytest.raises(ValueError, match='Tick at least one'):
        apply_document(data, {}, 'x')


def test_extract_and_apply_endpoints(tmp_path):
    with TestClient(create_app(tmp_path / 'v.vault'), base_url='http://127.0.0.1:8765') as c:
        c.headers['X-ITR-Token'] = c.get('/api/session').json()['token']
        res = c.post('/api/documents/extract', content=pdf(AIS, PASSWORD),
                     headers={'X-File-Name': 'ais.pdf', 'X-PDF-Password': PASSWORD, 'Content-Type': 'application/pdf'})
        assert res.status_code == 200 and res.json()['kind'] == 'ais'
        assert c.post('/api/documents/extract', content=b'nope', headers={'X-File-Name': 'x'}).status_code == 422
        sample = c.get('/api/returns/demo-simple').json()['data']
        out = c.post('/api/documents/apply', json={'data': sample, 'values': {'tds': '1000'}, 'source': 'AIS (reviewed)'}).json()
        assert D(out['result']['input_totals']['tds']) == D('1000')
        assert c.get('/api/examples/form16-sample.pdf').content.startswith(b'%PDF')


def test_new_act_ais_reads_by_description():
    from tools.make_sample_documents import AIS_TY
    r = extract('ais.pdf', pdf(AIS_TY))
    f = fields(r)
    assert r['meta'] == {'period': 'ty2026-27'}
    assert f['dividends']['value'] == D('167.00')             # 142 + 25; the Inactive duplicate row is skipped
    assert f['deposit_interest']['value'] == D('60000.00')    # TDS-393 Table 5, classified by its description
    assert f['tds']['value'] == D('6000.00')
    labels = ' '.join(i['label'] for i in r['info'])
    assert 'not your gain' in labels and 'Advance tax for FY 2026-27' in labels and 'Self tax for FY 2025-26' in labels
    assert any('earlier year does not count' in w for w in r['warnings'])
    assert not any('not read automatically' in w for w in r['warnings'])


def test_mutual_fund_income_counts_as_dividend():
    lines = AIS + ['4 TDS-194K Income received in respect of units of mutual funds SAMPLE MF (MUMS88888M) 3 107',
                   '1 Q2 (Jul-Sep) 30/09/2025 107 0 0 Active']
    f = fields(extract('ais.pdf', pdf(lines)))
    assert f['dividends']['value'] == D('5107.00') and 'mutual-fund' in f['dividends']['label']


def test_redacted_layout_removes_identity():
    from parsers.tax_documents import redacted_layout
    out = redacted_layout(['Annual Information Statement (AIS - Form 168)', 'Part A - General Information', 'ABCDE1234F SAMPLE NAME',
                           '01/01/1990 9999999999 a@b.com', 'Part B1-Information', '1 TDS-393(1)[Table: S.No. 7] Dividend X (MUME22222B) 1 25',
                           'ABCDE1234F SAMPLE NAME 2026-27', 'A/c 12345678901234'])
    text = '\n'.join(out)
    assert 'SAMPLE NAME' not in text and 'ABCDE1234F' not in text and '9999999999' not in text and '12345678901234' not in text
    assert 'TDS-393' in text and '[TAN]' in text and ' 25' in text


def test_entries_listed_and_zero_tds_is_a_note():
    from tools.make_sample_documents import AIS_TY
    f = fields(extract('ais.pdf', pdf(AIS_TY)))
    assert [e['name'] for e in f['dividends']['entries']] == ['EXAMPLE MOTORS LIMITED', 'SAMPLE ENERGY LIMITED']
    only_dividends = [l for l in AIS_TY if 'Interest' not in l and '60,000' not in l]
    r = extract('ais.pdf', pdf(only_dividends))
    assert 'tds' not in fields(r)
    assert any(i['label'].startswith('No tax was deducted') for i in r['info'])
