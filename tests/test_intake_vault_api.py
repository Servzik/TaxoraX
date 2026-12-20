from decimal import Decimal
from io import BytesIO
from pathlib import Path
from datetime import date
import json
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from api.app import create_app
from api.vault import Vault, MAGIC
from api.privacy import redact,sanitize_tree
from api.rules import load_pack
from engine.lots import match_fifo
from parsers.intake import parse_file,ParseFailure


def test_vault_ciphertext_roundtrip_and_wrong_password(tmp_path):
    path=tmp_path/'test.vault'; v=Vault(path)
    v.create('test-only passphrase 2026')
    v.data['returns']=[{'name':'Private Example','salary':'1234567'}]; v.save()
    raw=path.read_bytes(); assert raw.startswith(MAGIC)
    assert b'Private Example' not in raw and b'1234567' not in raw
    backup=v.backup(); assert backup==path.read_bytes()
    v.lock(); assert v.data is None and v.key is None
    with pytest.raises(ValueError):v.unlock('incorrect')
    v.unlock('test-only passphrase 2026'); assert v.data['returns'][0]['name']=='Private Example'
    restored=tmp_path/'restored.vault'; restored.write_bytes(backup)
    other=Vault(restored); other.unlock('test-only passphrase 2026'); assert other.data==v.data
    corrupted=bytearray(raw); corrupted[-1]^=1; path.write_bytes(corrupted)
    v.lock()
    with pytest.raises(ValueError):v.unlock('test-only passphrase 2026')


def test_canonical_intake_preserves_provenance_and_requires_confirmation():
    result=parse_file('interest.csv',b'category,amount,label\nsavings_interest,"12,000.25",Bank\n')
    e=result['entries'][0]
    assert e.amount==Decimal('12000.25') and not e.evidence.confirmed
    assert e.evidence.location=='row 2' and len(e.evidence.document_hash)==64


@pytest.mark.parametrize('body',[b'category,amount\nsalary,100\nunknown,900\n',b'category,amount\nsalary,NaN\n',b'category,amount\nsalary,-1\n',b'category,amount\nsalary,1.001\n',b'x,y\n1,2\n'])
def test_bad_intake_is_atomic_and_loud(body):
    with pytest.raises(ParseFailure):parse_file('bad.csv',body)


def test_form_alias_text_adapter_and_unknown_json():
    for name in ['Form16.txt','Form130.txt','Form26AS.txt','Form168.txt']:
        result=parse_file(name,b'Gross salary: 1,200,000\nTotal tax deducted: 40,000\n')
        assert len(result['entries'])==2
        assert result['entries'][1].role=='observation'
        assert result['document']['warnings']
    with pytest.raises(ParseFailure,match='no validated adapter'):parse_file('ais.json',b'{"arbitraryTax":999}')
    with pytest.raises(ParseFailure,match='Multiple'):parse_file('ambiguous.txt',b'Gross salary: 100\nGross salary: 200\n')


def test_fifo_india_us_holding_and_partial_lots():
    trades=[
        {'account':'A','symbol':'INX','market':'IN','side':'BUY','date':'2024-01-01','quantity':'10','total_inr':'1000'},
        {'account':'A','symbol':'INX','market':'IN','side':'BUY','date':'2025-04-01','quantity':'10','total_inr':'2000'},
        {'account':'A','symbol':'INX','market':'IN','side':'SELL','date':'2025-06-01','quantity':'15','total_inr':'4500','stt_eligible':'true'},
        {'account':'US1','symbol':'USX','market':'US','side':'BUY','date':'2023-06-01','quantity':'2','total_inr':'5000'},
        {'account':'US1','symbol':'USX','market':'US','side':'SELL','date':'2025-06-02','quantity':'2','total_inr':'8000'},
    ]
    result=match_fifo(trades,load_pack('ay2026-27'))
    assert [(x['category'],x['amount']) for x in result]==[('ltcg_112a',Decimal('2000')),('stcg_111a',Decimal('500')),('foreign_ltcg',Decimal('3000'))]
    with pytest.raises(ValueError,match='exceeds available'):match_fifo(trades[2:],load_pack('ay2026-27'))


def test_fifo_grandfathering_needs_fmv():
    trades=[{'account':'A','symbol':'X','market':'IN','side':'BUY','date':'2017-01-01','quantity':'1','total_inr':'100'},{'account':'A','symbol':'X','market':'IN','side':'SELL','date':'2025-05-01','quantity':'1','total_inr':'200','stt_eligible':'true'}]
    with pytest.raises(ValueError,match='fair-market'):match_fifo(trades,load_pack('ay2026-27'))
    trades[0]['fmv_2018_per_unit']='180'
    assert match_fifo(trades,load_pack('ay2026-27'))[0]['amount']==Decimal('20')


def test_pii_mask_does_not_destroy_money():
    assert 'ABCDE1234F' not in redact('PAN ABCDE1234F; Aadhaar 1234 5678 9012; account 12345678901')
    assert sanitize_tree({'amount':'1000000000','source':'PAN ABCDE1234F'})=={'amount':'1000000000','source':'PAN [PAN masked]'}


@pytest.fixture
def client(tmp_path):
    app=create_app(tmp_path/'api.vault')
    with TestClient(app,base_url='http://127.0.0.1:8765') as c:
        token=c.get('/api/session').json()['token']
        c.headers['X-ITR-Token']=token
        yield c


def test_api_end_to_end_multiple_returns_confirmation_export_backup(client,tmp_path):
    c=client
    assert c.get('/api/returns').status_code==423
    assert c.post('/api/unlock',json={'passphrase':'synthetic test passphrase','create':True}).status_code==200
    payload=c.post('/api/returns',json={'name':'Synthetic Freelance','business_mode':'actual','residency':'ROR'}).json()
    rid=payload['data']['profile']['id']
    other=c.post('/api/returns',json={'name':'Family salary','business_mode':'none'}).json()
    assert len(c.get('/api/returns').json())==2
    payload=c.get('/api/returns/'+rid).json()
    data=payload['data'];data['entries']=[{'category':'freelance_receipts','amount':'2400000','evidence':{'source':'typed by me','confirmed':False}}]
    saved=c.put('/api/returns/'+rid,json={'data':data,'revision':payload['revision']})
    assert saved.status_code==200, saved.text
    assert saved.json()['result']['regimes']['new']['total_income']=='0'
    assert saved.json()['result']['pending_count']==1
    payload=saved.json(); payload['data']['entries'][0]['evidence']['confirmed']=True
    saved=c.put('/api/returns/'+rid,json={'data':payload['data'],'revision':payload['revision']}).json()
    assert Decimal(saved['result']['regimes']['new']['total_income'])==Decimal('2400000')
    assert c.put('/api/returns/'+rid,json={'data':payload['data'],'revision':payload['revision']}).status_code==409
    assert c.get('/api/returns/'+other['data']['profile']['id']).json()['data']['entries']==[]
    body=b'category,amount,label\ntds,10000,withholding\n'
    imported=c.post('/api/returns/'+rid+'/import',content=body,headers={'X-File-Name':'example.csv','Content-Type':'application/octet-stream'})
    assert imported.status_code==200,imported.text
    assert imported.json()['result']['pending_count']==1
    assert c.post('/api/returns/'+rid+'/import',content=body,headers={'X-File-Name':'example.csv'}).status_code==409
    pdf=c.get('/api/returns/'+rid+'/export/pdf'); assert pdf.status_code==200 and pdf.content.startswith(b'%PDF')
    xlsx=c.get('/api/returns/'+rid+'/export/xlsx'); assert xlsx.status_code==200
    wb=load_workbook(BytesIO(xlsx.content)); assert 'Draft worksheet' in wb.sheetnames and 'Inputs and evidence' in wb.sheetnames
    backup=c.get('/api/backup'); assert backup.content.startswith(MAGIC) and b'Synthetic Freelance' not in backup.content
    assert c.get('/api/returns/'+rid+'/export/json').status_code==400
    assert c.post('/api/lock').status_code==200
    assert c.get('/api/returns/'+rid).status_code==423
    assert c.post('/api/unlock',json={'passphrase':'synthetic test passphrase'}).status_code==200
    assert len(c.get('/api/returns/'+rid).json()['data']['entries'])==2


def test_api_csrf_origin_and_validation_redaction(client):
    c=client
    assert c.post('/api/lock',headers={'X-ITR-Token':'bad'}).status_code==403
    assert c.get('/api/session',headers={'Origin':'https://evil.example'}).status_code==403
    assert c.get('/api/session',headers={'Host':'evil.example'}).status_code==403
    assert c.get('/api/session',headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
    result=c.post('/api/unlock',json={'passphrase':{'secret':'ABCDE1234F'}})
    assert result.status_code==422 and 'ABCDE1234F' not in result.text
    assert "frame-ancestors 'none'" in c.get('/').headers['content-security-policy']
    assert c.get('/').headers['cache-control']=='no-store'


def test_wipe_requires_exact_phrase_and_restore_does_not_overwrite(client):
    c=client;c.post('/api/unlock',json={'passphrase':'synthetic test passphrase','create':True})
    backup=c.get('/api/backup').content
    assert c.post('/api/restore',content=backup).status_code==409
    assert c.post('/api/wipe',json={'confirmation':'oops'}).status_code==400
    assert c.post('/api/wipe',json={'confirmation':'WIPE VAULT'}).status_code==200
    assert c.post('/api/restore',content=backup).status_code==200
    assert c.post('/api/unlock',json={'passphrase':'synthetic test passphrase'}).status_code==200


def test_both_packs_load_and_approval_is_bound_to_content():
    for year in ['ay2026-27','ty2026-27']:
        p=load_pack(year)
        m=p['manifest']
        if m['status']=='verified':
            assert m['approval']['reviewer'] and m['approval']['content_hash']==m['content_hash']
            assert all(v['status']=='verified' for v in p['rules'].values())
        else:
            assert m['status']=='unverified'
        assert len(p['manifest']['content_hash'])==64
        assert all(v['source_url'] and v['effective_from'] and v['effective_to'] for v in p['rules'].values())
    assert load_pack('ty2026-27')['manifest']['status']=='unverified'  # 2025-Act year not yet reviewed


def test_simple_demo_and_preview_need_no_vault_and_never_save(client):
    payload = client.get('/api/returns/demo-simple').json()
    assert Decimal(payload['result']['regimes']['new']['annual_tax']) == 0
    data = payload['data']
    data['entries'][0]['amount'] = '2400000'
    preview = client.post('/api/preview',json=data).json()
    assert Decimal(preview['result']['regimes']['new']['total_income']) == Decimal('1200000')
    assert Decimal(preview['result']['regimes']['new']['annual_tax']) == 0
    assert client.get('/api/returns/demo-simple').json()['data']['entries'][0]['amount'] == '1400000'
    assert client.get('/api/session').json()['exists'] is False
