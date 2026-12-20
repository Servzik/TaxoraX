from datetime import date
from decimal import Decimal as D
from pathlib import Path
import json
import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.demo import demo
from api.rules import load_pack
from engine.compute import compute
from engine.comparison import compare_portal
from engine.models import PortalSnapshot
from parsers.intake import parse_file, ParseFailure
from parsers.portal import extract_portal
from parsers import local_llm

ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('filename,count',[('freelance-14-lakh.csv',1),('broker-gains.csv',4),('dividends.csv',2),('salary-and-interest.txt',3)])
def test_downloadable_examples_stage_without_confirmation(filename,count):
    parsed=parse_file(filename,(ROOT/'examples'/filename).read_bytes())
    assert len(parsed['entries'])==count
    assert all(not e.evidence.confirmed for e in parsed['entries'])
    assert all(e.evidence.document_hash and e.evidence.location for e in parsed['entries'])


def test_portal_example_matches_without_certifying_return():
    extracted=extract_portal((ROOT/'examples/portal-comparison-sample.json').read_bytes())
    data=demo('demo-simple'); result=compute(data,load_pack('ay2026-27'),date(2026,7,31))
    snapshot=PortalSnapshot(period='ay2026-27',regime='new',source='synthetic fixture',values=extracted['values'])
    comparison=compare_portal(snapshot,result,'ay2026-27')
    assert comparison['compared']==14
    assert comparison['matched']==14
    # Matching portal totals never certifies a return; only an approved pack with no open checks gives a final figure.
    assert result['regimes']['new']['final_payable_or_refund'] == (None if result['blockers'] else result['regimes']['new']['estimated_balance'])
    assert next(x for x in comparison['rows'] if x['id']=='fees')['status']=='missing'
    snapshot.values['total_income']=D('700001')
    row=next(x for x in compare_portal(snapshot,result,'ay2026-27')['rows'] if x['id']=='total_income')
    assert row['difference']==-1 and row['status']=='difference'


def test_portal_wrong_year_unknown_shape_and_identity_not_returned():
    doc=json.loads((ROOT/'examples/portal-comparison-sample.json').read_bytes())
    doc['ITR']['ITR3']['PersonalInfo']={'PAN':'ABCDE1234F','BankAccount':'123456789012'}
    assert 'ABCDE1234F' not in json.dumps(extract_portal(json.dumps(doc).encode()))
    doc['ITR']['ITR3']['Form_ITR3']['AssessmentYear']='2025'
    with pytest.raises(ParseFailure,match='2026'):extract_portal(json.dumps(doc).encode())
    with pytest.raises(ParseFailure,match='root'):extract_portal(b'{"AIS": {}}')


def test_comparison_paths_exist_in_official_bundled_schemas():
    mappings=json.loads((ROOT/'itr_mapping/ay2026-27/comparison_paths.json').read_text())['forms']
    for form,fields in mappings.items():
        schema=json.loads(next((ROOT/'itr_mapping/ay2026-27/official').glob(f'ITR-{form[-1]}_2026_Main*.json')).read_text())
        def resolve(node):
            if '$ref' in node:
                for part in node['$ref'].split('/')[1:]:
                    schema_node=schema if part=='definitions' else schema_node
                    schema_node=schema_node[part]
                return schema_node
            return node
        for field,path in fields.items():
            node=schema
            for part in ('ITR/'+form+'/'+path).split('/'):
                node=resolve(node)['properties'][part]
            assert resolve(node)['type']=='integer',field


def suggested(**changes):
    s={'category':'freelance_receipts','amount_token':'14,00,000','page':1,'quote':'Gross receipts INR 14,00,000'}
    s.update(changes)
    return json.dumps({'suggestions':[s]})


def test_local_ai_literal_evidence_and_unconfirmed_only():
    entries=local_llm.validate_suggestions(suggested(),['Gross receipts INR 14,00,000'],'sample.txt','a'*64,'local-model')
    assert entries[0].amount==D('1400000') and not entries[0].evidence.confirmed


@pytest.mark.parametrize('changes',[{'category':'execute_shell'},{'amount_token':'140000'},{'page':2},{'quote':'fabricated quote'}])
def test_local_ai_rejects_unproven_suggestions(changes):
    with pytest.raises(ParseFailure):
        local_llm.validate_suggestions(suggested(**changes),['Gross receipts INR 14,00,000'],'sample.txt','a'*64,'local-model')


def test_local_ai_refuses_foreign_currency_and_scans():
    with pytest.raises(ParseFailure,match='Foreign-currency'):local_llm.read_pages('sample.txt',b'USD 100 in dividends')
    with pytest.raises(ParseFailure,match='No text'):local_llm.read_pages('sample.txt',b'  ')


def test_local_ai_disabled_and_remote_models_refused(monkeypatch):
    monkeypatch.delenv('ITR_LOCAL_LLM_ENABLED',raising=False)
    monkeypatch.setenv('ITR_LOCAL_LLM_MODEL','local-model')
    with pytest.raises(ParseFailure,match='disabled'):local_llm.parse_with_local_llm('sample.txt',b'Gross receipts INR 14,00,000')
    monkeypatch.setattr(local_llm,'_request',lambda *a,**k:{'remote_host':'https://remote.invalid','details':{'format':'gguf'},'model_info':{'x':1}})
    with pytest.raises(ParseFailure,match='local GGUF'):local_llm.ensure_local_model('local-model')


def test_local_ai_end_to_end_with_mocked_local_response(monkeypatch):
    monkeypatch.setenv('ITR_LOCAL_LLM_ENABLED','1');monkeypatch.setenv('ITR_LOCAL_LLM_MODEL','test-local')
    calls=[]
    def request(path,body=None,timeout=10):
        calls.append((path,body))
        if path=='/api/show': return {'details':{'format':'gguf'},'model_info':{'general.architecture':'test'}}
        return {'message':{'content':suggested()}}
    monkeypatch.setattr(local_llm,'_request',request)
    parsed=local_llm.parse_with_local_llm('sample.txt',b'Gross receipts INR 14,00,000')
    assert len(parsed['entries'])==1 and not parsed['entries'][0].evidence.confirmed
    assert [x[0] for x in calls]==['/api/show','/api/chat']
    assert calls[1][1]['format']['type']=='object'


def test_offline_manual_comparison_and_snapshot_persistence(tmp_path,monkeypatch):
    import socket
    def forbidden(*a,**k): raise AssertionError('Core operation tried to connect to a network service')
    monkeypatch.setattr(socket,'create_connection',forbidden)
    with TestClient(create_app(tmp_path/'private.vault'),base_url='http://127.0.0.1') as c:
        c.headers['X-ITR-Token']=c.get('/api/session').json()['token']
        assert c.get('/api/returns/demo-simple').status_code==200
        assert c.get('/api/examples/broker-gains.csv').status_code==200
        assert c.get('/api/examples/not-allowed').status_code==404
        assert c.post('/api/unlock',json={'passphrase':'synthetic passphrase only','create':True}).status_code==200
        p=c.post('/api/returns',json={'name':'Synthetic test'}).json();data=p['data'];rid=data['profile']['id']
        data['portal_snapshots']=[{'period':'ay2026-27','regime':'new','source':'typed portal reference','values':{'total_income':'0'}}]
        saved=c.put('/api/returns/'+rid,json={'data':data,'revision':p['revision']}).json()
        assert saved['result']['portal_comparisons'][0]['matched']==1
        assert saved['data']['entries']==[]
        assert b'typed portal reference' not in (tmp_path/'private.vault').read_bytes()
        data=saved['data'];data['profile']['income_complete']=True;data['entries']=[{'category':'freelance_receipts','amount':'1400000'}]
        revised=c.put('/api/returns/'+rid,json={'data':data,'revision':saved['revision']}).json()
        assert not revised['data']['profile']['income_complete']
        assert revised['result']['pending_count']==1
        before=revised['revision'];data=revised['data'];data['portal_snapshots'][0]['period']='ty2026-27'
        assert c.put('/api/returns/'+rid,json={'data':data,'revision':before}).status_code==400
        assert c.get('/api/returns/'+rid).json()['revision']==before
