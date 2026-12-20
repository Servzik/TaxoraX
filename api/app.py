from datetime import date
from decimal import Decimal
from io import StringIO
from pathlib import Path
from threading import RLock
from contextlib import asynccontextmanager
import asyncio
from urllib.parse import urlparse
import csv, hashlib, hmac, json, os, secrets, time

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ConfigDict

from engine.catalog import catalog, FIELDS, SIGNED
from engine.models import ReturnData, Profile, Entry, Evidence, ForeignAsset, ForeignTax
from engine.compute import compute
from engine.planner import plan as build_plan
from api import rules_update
from engine.comparison import compare_portal, COMPARISON_FIELDS
from engine.residency import ResidencyFacts, decide as decide_residency
from engine.guided import GuidedUpdate, apply as apply_guided, describe as describe_guided
from engine.lots import match_fifo
from parsers.intake import parse_file, ParseFailure, MAX_BYTES
from parsers.tax_documents import extract as extract_tax_document
from api.build import code_build

BUILD = code_build()  # the code this server process is running
from engine.documents import apply_document
from parsers.portal import extract_portal
from parsers.local_llm import configuration, parse_with_local_llm
from .vault import Vault, MAGIC
from .rules import load_pack, ROOT, PACKS, staleness, periods as available_periods
from .privacy import sanitize_tree
from .worksheet import worksheet, export_xlsx, export_pdf
from .demo import demo, SAMPLES


class Unlock(BaseModel):
    passphrase: str=Field(min_length=1,max_length=1024)
    create: bool=False


class SaveReturn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    data: ReturnData
    revision: int


def create_app(vault_path=None):
    @asynccontextmanager
    async def lifespan(app):
        async def expire_idle_vault():
            while True:
                await asyncio.sleep(15)
                with mutex:
                    if vault.unlocked and time.monotonic()-state['last_touch']>900:
                        vault.lock()
        task=asyncio.create_task(expire_idle_vault())
        try: yield
        finally:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass
    app=FastAPI(title='TaxoraX',docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
    vault=Vault(vault_path or os.environ.get('ITR_VAULT_PATH',str(ROOT/'data'/'local.vault')))
    token=secrets.token_urlsafe(32)
    state={'revision':0,'last_touch':time.monotonic(),'failures':0,'retry_after':0.0}
    mutex=RLock()
    app.state.vault=vault
    app.state.csrf_token=token

    @app.middleware('http')
    async def local_boundary(request,call_next):
        host=request.headers.get('host','')
        if host.split(':')[0] not in ('127.0.0.1','localhost'):
            return JSONResponse({'detail':'Only loopback access is allowed.'},status_code=403)
        origin=request.headers.get('origin')
        if origin and (urlparse(origin).netloc!=host or urlparse(origin).scheme!='http'):
            return JSONResponse({'detail':'Cross-origin requests are denied.'},status_code=403)
        if request.headers.get('sec-fetch-site')=='cross-site':
            return JSONResponse({'detail':'Cross-site requests are denied.'},status_code=403)
        if request.url.path.startswith('/api/') and request.url.path!='/api/session':
            if not hmac.compare_digest(request.headers.get('x-itr-token',''),token):
                return JSONResponse({'detail':'Reload this local app to establish a session.'},status_code=403)
        try: size=int(request.headers.get('content-length','0'))
        except ValueError: return JSONResponse({'detail':'Invalid body length.'},status_code=400)
        if size>MAX_BYTES+1024*1024:
            return JSONResponse({'detail':'Request exceeds the 15 MB upload limit.'},status_code=413)
        if vault.unlocked and time.monotonic()-state['last_touch']>900:
            vault.lock()
        response=await call_next(request)
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request,exc):
        # Pydantic's normal errors contain input values. Never echo financial IDs/passwords.
        return JSONResponse({'detail':'Invalid input. Check required fields, amounts (at most two decimal places), dates and selected values.'},status_code=422)

    @app.exception_handler(ValueError)
    async def value_error(request,exc):
        return JSONResponse({'detail':str(exc)},status_code=400)

    def require_vault():
        if not vault.unlocked: raise HTTPException(423,'Vault is locked. Unlock it to continue.')
        state['last_touch']=time.monotonic()

    def find_return(return_id):
        if return_id in SAMPLES: return demo(return_id)
        require_vault()
        for item in vault.data['returns']:
            if item['profile']['id']==return_id: return ReturnData.model_validate(item)
        raise HTTPException(404,'Return not found.')

    def summary(data):
        pack=load_pack(data.profile.period)
        today=date.today()
        result=compute(data,pack,today)
        result['plan']=build_plan(data,result,pack,today)
        result['portal_comparisons']=[compare_portal(s,result,data.profile.period) for s in data.portal_snapshots]
        return {'data':sanitize_tree(data.model_dump(mode='json')),'result':sanitize_tree(json.loads(json.dumps(result,default=str))),'guide':sanitize_tree(describe_guided(data)),'revision':state['revision']}

    @app.get('/api/session')
    def session():
        return {'build':BUILD,'outdated':code_build()!=BUILD,'token':token,'exists':vault.path.exists(),'unlocked':vault.unlocked,'revision':state['revision'],'periods':[load_pack(p)['manifest'] for p in PACKS],'years':available_periods(),'catalog':catalog(),'today':date.today().isoformat(),'local_ai':configuration(),'comparison_fields':COMPARISON_FIELDS}

    @app.post('/api/unlock')
    def unlock(body:Unlock):
        with mutex:
            if time.monotonic()<state['retry_after']: raise HTTPException(429,'Wait a minute before retrying.')
            try:
                if body.create: vault.create(body.passphrase)
                else: vault.unlock(body.passphrase)
                state['failures']=0; state['last_touch']=time.monotonic()
            except (ValueError,FileNotFoundError):
                state['failures']+=1
                if state['failures']>=5: state['retry_after']=time.monotonic()+60
                raise HTTPException(400,'Could not unlock/create the vault. Check the passphrase, existing vault, and minimum 12-character length for a new vault.') from None
            return {'unlocked':True}

    @app.post('/api/lock')
    def lock():
        with mutex: vault.lock()
        return {'unlocked':False}

    @app.get('/api/returns')
    def returns():
        require_vault()
        return [{'id':x['profile']['id'],'name':sanitize_tree(x['profile'])['name'],'period':x['profile']['period']} for x in vault.data['returns']]

    @app.post('/api/returns')
    def new_return(profile:Profile):
        with mutex:
            require_vault()
            if profile.id in SAMPLES: raise HTTPException(400,'This ID is reserved for a sample.')
            if any(x['profile']['id']==profile.id for x in vault.data['returns']): raise HTTPException(409,'Return already exists.')
            data=ReturnData(profile=profile)
            vault.data['returns'].append(data.model_dump(mode='json')); vault.save(); state['revision']+=1
            return summary(data)

    @app.get('/api/returns/{return_id}')
    def get_return(return_id:str): return summary(find_return(return_id))

    @app.put('/api/returns/{return_id}')
    def save_return(return_id:str,body:SaveReturn):
        with mutex:
            require_vault()
            if body.revision!=state['revision']: raise HTTPException(409,'This return changed in another tab. Reload before saving.')
            if body.data.profile.id!=return_id: raise HTTPException(400,'Return ID mismatch.')
            if len({s.regime for s in body.data.portal_snapshots}) != len(body.data.portal_snapshots) or any(s.period!=body.data.profile.period for s in body.data.portal_snapshots):
                raise HTTPException(400,'Use at most one comparison per regime for the same income period.')
            for e in body.data.entries:
                if e.category not in FIELDS or (e.amount<0 and e.category not in SIGNED): raise HTTPException(400,'Invalid category or negative amount.')
            for index,item in enumerate(vault.data['returns']):
                if item['profile']['id']==return_id:
                    if item.get('entries')!=body.data.model_dump(mode='json')['entries']:
                        body.data.profile.income_complete=False
                        body.data.profile.reconciliation_complete=False
                    vault.data['returns'][index]=body.data.model_dump(mode='json'); vault.save(); state['revision']+=1
                    return summary(body.data)
            raise HTTPException(404,'Return not found.')

    @app.post('/api/preview')
    def preview(data:ReturnData):
        # Pure what-if computation. Never writes profile, entries or vault.
        return summary(data)

    @app.post('/api/residency')
    def residency(facts:ResidencyFacts):
        # Pure: works out section 6 status from the days and facts given; stores nothing.
        return decide_residency(facts)

    @app.post('/api/guided/apply')
    def guided_apply(update:GuidedUpdate):
        return summary(apply_guided(update))

    class DocumentApply(BaseModel):
        model_config=ConfigDict(extra='forbid')
        data:ReturnData
        values:dict[str,str]=Field(max_length=20)
        source:str=Field(min_length=1,max_length=200)
        holdings:list[dict]=Field(default_factory=list,max_length=1000)

    class ReportField(BaseModel):
        model_config=ConfigDict(extra='ignore')
        key:str=Field(max_length=40); label:str=Field(max_length=200); value:str=Field(max_length=30)
        use:bool=True; source:str=Field(default='',max_length=400); note:str=Field(default='',max_length=400)

    class ReportDoc(BaseModel):
        model_config=ConfigDict(extra='ignore')
        broker:str=Field(default='',max_length=60)
        kind:str=Field(default='',max_length=40)
        fields:list[ReportField]=Field(max_length=40)

    class ReportCombine(BaseModel):
        model_config=ConfigDict(extra='forbid')
        docs:list[ReportDoc]=Field(min_length=1,max_length=12)

    @app.post('/api/documents/extract')
    async def documents_extract(request:Request):
        # Read a Form 16 / AIS PDF in memory and return suggested amounts. Nothing is stored.
        body=bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body)>MAX_BYTES: raise HTTPException(413,'File exceeds 15 MB.')
        from urllib.parse import unquote
        filename=unquote(request.headers.get('x-file-name','document.pdf'))
        password=request.headers.get('x-pdf-password','')
        try:
            result=await asyncio.to_thread(extract_tax_document,filename,bytes(body),password)
        except ParseFailure as exc:
            return JSONResponse({'detail':str(exc),'code':getattr(exc,'code',None)},status_code=422)
        finally:
            password=''; body=bytearray()
        return sanitize_tree(json.loads(json.dumps(result,default=str)))

    @app.post('/api/documents/apply')
    def documents_apply(body:DocumentApply):
        try: return summary(apply_document(body.data,body.values,body.source,body.holdings))
        except ValueError as exc: raise HTTPException(422,str(exc)) from None

    @app.post('/api/documents/combine')
    def documents_combine(body:ReportCombine):
        # Several broker reports → one total per amount, keeping each report's part (Decimal arithmetic).
        from parsers.broker_reports import combine, ReportFailure
        try: rows=combine([d.model_dump() for d in body.docs])
        except ReportFailure as exc: raise HTTPException(422,str(exc)) from None
        return sanitize_tree(json.loads(json.dumps(rows,default=str)))

    @app.post('/api/portal-extract')
    async def portal_extract(request:Request):
        body=bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body)>MAX_BYTES: raise HTTPException(413,'File exceeds 15 MB.')
        try: return extract_portal(bytes(body))
        except ParseFailure as exc: raise HTTPException(422,str(exc)) from None

    @app.get('/api/examples/{name}')
    def example(name:str):
        allowed={'freelance-14-lakh.csv','broker-gains.csv','dividends.csv','salary-and-interest.txt','portal-comparison-sample.json','README.md','form16-sample.pdf','ais-sample.pdf','ais-locked-sample.pdf','groww-sample.xlsx','lemonn-sample.xlsx','zerodha-sample.xlsx','indmoney-sample.xlsx','coinswitch-sample.xlsx'}
        if name not in allowed: raise HTTPException(404,'Unknown example.')
        return FileResponse(ROOT/'examples'/name,filename=name)

    @app.post('/api/returns/{return_id}/import')
    async def upload(return_id:str,request:Request):
        require_vault()
        # bytes are streamed into RAM with a hard bound; multipart spooling is avoided.
        body=bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body)>MAX_BYTES: raise HTTPException(413,'File exceeds 15 MB.')
        filename=request.headers.get('x-file-name','document')
        from urllib.parse import unquote
        filename=unquote(filename)
        password=request.headers.get('x-pdf-password','')
        mode=request.headers.get('x-import-mode','entries')
        data=find_return(return_id)
        try:
            if mode=='local-ai':
                import asyncio
                parsed=await asyncio.to_thread(parse_with_local_llm,filename,bytes(body),password)
            elif mode=='trades':
                trades=list(csv.DictReader(StringIO(bytes(body).decode('utf-8-sig'))))
                required={'account','symbol','market','side','date','quantity','total_inr'}
                if not trades or not required<=set(trades[0]): raise ParseFailure('Use the FIFO trades template; include opening acquisitions.')
                matches=match_fifo(trades,load_pack(data.profile.period))
                digest=hashlib.sha256(body).hexdigest()
                entries=[Entry(category=m['category'],amount=m['amount'],date=m['date'],label=m['label'],country=m['country'],evidence=Evidence(source=filename,location=f"buy row {m['buy_row']}, sale row {m['sell_row']}",snippet=json.dumps(m,default=str),document_hash=digest,confidence=Decimal('.9'))) for m in matches]
                parsed={'entries':entries,'document':{'id':digest,'filename':filename,'sha256':digest,'adapter':'fifo-trades-v1','warnings':['INR values, STT eligibility, foreign conversion and corporate actions must be reviewed. Opening lots stay in source, only this period sales are staged.'],'rows':len(entries),'status':'needs_review'}}
            elif mode=='entries':
                parsed=parse_file(filename,bytes(body),password)
            else:
                raise ParseFailure('Unknown import mode.')
        except (ParseFailure,ValueError,KeyError,UnicodeDecodeError) as exc:
            raise HTTPException(422,str(exc) if not isinstance(exc,KeyError) else 'Missing required trade column.') from None
        finally:
            password=''
        with mutex:
            data=find_return(return_id)
            if any(d['id']==parsed['document']['id'] and d['return_id']==return_id for d in vault.data['documents']): raise HTTPException(409,'This exact document was already imported into this return.')
            if len(data.entries)+len(parsed['entries'])>20000: raise HTTPException(422,'Return exceeds 20,000 entries. Nothing imported.')
            data.entries.extend(parsed['entries'])
            data.profile.income_complete=False; data.profile.reconciliation_complete=False
            for index,item in enumerate(vault.data['returns']):
                if item['profile']['id']==return_id: vault.data['returns'][index]=data.model_dump(mode='json')
            # Original bytes and parsed snippets are encrypted together, never plaintext files.
            import base64
            parsed['document'].update(return_id=return_id,body_b64=base64.b64encode(body).decode('ascii'))
            vault.data['documents'].append(parsed['document']); vault.save(); state['revision']+=1
            return {**summary(data),'import':sanitize_tree({k:v for k,v in parsed['document'].items() if k!='body_b64'})}

    @app.get('/api/returns/{return_id}/documents')
    def documents(return_id:str):
        require_vault()
        return sanitize_tree([{k:v for k,v in d.items() if k!='body_b64'} for d in vault.data['documents'] if d['return_id']==return_id])

    @app.get('/api/rules/{period}')
    def rules(period:str):
        pack=load_pack(period)
        return {**pack,'staleness':staleness(pack,date.today())}

    @app.get('/api/rules-update/{period}')
    def rules_update_summary(period:str):
        return json.loads(json.dumps(rules_update.summary(period),default=str))

    @app.post('/api/rules-update/preview')
    def rules_update_preview(update:rules_update.RulesUpdate):
        return json.loads(json.dumps(rules_update.preview(update),default=str))

    @app.post('/api/rules-update/apply')
    def rules_update_apply(update:rules_update.RulesUpdate):
        return json.loads(json.dumps(rules_update.apply(update),default=str))

    @app.post('/api/rules-update/undo')
    async def rules_update_undo(request:Request):
        body=await request.json()
        return rules_update.undo(str(body.get('pack','')))

    @app.post('/api/check-updates')
    async def check_updates(request:Request):
        body=await request.json()
        pack=load_pack(body.get('period',''))
        from concurrent.futures import ThreadPoolExecutor
        from urllib.request import Request as URLRequest, urlopen
        import asyncio
        allowed={'www.incometax.gov.in','incometax.gov.in','www.incometaxindia.gov.in','incometaxindia.gov.in','wmstatic-prd.incometaxindia.gov.in'}
        def check(source):
            item={'id':source['id'],'url':source['url'],'status':'unreachable'}
            try:
                if urlparse(source['url']).hostname not in allowed: return item
                with urlopen(URLRequest(source['url'],headers={'User-Agent':'TaxoraX explicit source check'}),timeout=8) as response:
                    if urlparse(response.url).hostname not in allowed: return item
                    raw=response.read(8*1024*1024+1)
                if len(raw)>8*1024*1024: item['status']='too large; review manually'; return item
                digest=hashlib.sha256(raw).hexdigest()
                item['status']='unchanged' if digest==source['sha256'] else 'changed; review required' if source['sha256'] else 'retrieved; no baseline hash'
                item['sha256']=digest
            except Exception: pass
            return item
        def batch():
            with ThreadPoolExecutor(max_workers=4) as pool: return list(pool.map(check,pack['manifest']['sources']))
        return {'sources':await asyncio.to_thread(batch),'rules_modified':False}

    @app.get('/api/returns/{return_id}/worksheet')
    def get_worksheet(return_id:str,regime:str='new'):
        if regime not in ('new','old'): raise HTTPException(400,'Unknown regime.')
        data=find_return(return_id); result=compute(data,load_pack(data.profile.period),date.today())
        return json.loads(json.dumps(worksheet(data,result,regime),default=str))

    @app.get('/api/returns/{return_id}/export/{format}')
    def export(return_id:str,format:str,regime:str='new'):
        if regime not in ('new','old'): raise HTTPException(400,'Unknown regime.')
        data=find_return(return_id); pack=load_pack(data.profile.period); result=compute(data,pack,date.today())
        result['plan']=build_plan(data,result,pack,date.today())
        if format=='xlsx': content=export_xlsx(data,result,regime); mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        elif format=='pdf': content=export_pdf(data,result,regime); mime='application/pdf'
        else: raise HTTPException(400,'Choose PDF or XLSX. Official upload JSON is disabled.')
        return Response(content,media_type=mime,headers={'Content-Disposition':f'attachment; filename="itr-draft-{data.profile.period}-{regime}.{format}"'})

    @app.get('/api/templates/{kind}')
    def template(kind:str):
        if kind=='trades':
            content='account,symbol,market,side,date,quantity,total_inr,stt_eligible,fmv_2018_per_unit\n'
        elif kind=='entries':
            content='category,amount,label,date,role,country,currency,foreign_amount,fx_rate,fx_date,fx_source\n'
        else: raise HTTPException(404,'Unknown template.')
        return Response(content,media_type='text/csv',headers={'Content-Disposition':f'attachment; filename="itr-{kind}-template.csv"'})

    @app.get('/api/backup')
    def backup():
        require_vault()
        return Response(vault.backup(),media_type='application/octet-stream',headers={'Content-Disposition':'attachment; filename="itr-backup.vault"'})

    @app.post('/api/restore')
    async def restore(request:Request):
        if vault.path.exists(): raise HTTPException(409,'A vault exists. Restore only into a fresh data directory; preserve your existing vault.')
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>MAX_BYTES: raise HTTPException(413,'Backup exceeds browser restore size. Use CLI restore.')
        if not raw.startswith(MAGIC): raise HTTPException(422,'Invalid backup format.')
        vault.path.parent.mkdir(parents=True,exist_ok=True)
        with open(vault.path,'xb') as f: f.write(raw)
        return {'restored':True,'unlocked':False}

    @app.post('/api/wipe')
    async def wipe(request:Request):
        require_vault(); body=await request.json()
        if body.get('confirmation')!='WIPE VAULT': raise HTTPException(400,'Type WIPE VAULT to confirm.')
        with mutex: vault.wipe(); state['revision']+=1
        return {'wiped':True,'note':'Deletes the encrypted local file. External backups and filesystem snapshots are unaffected.'}

    @app.get('/')
    def index(): return FileResponse(ROOT/'ui'/'index.html')
    app.mount('/static',StaticFiles(directory=ROOT/'ui',check_dir=False),name='static')
    return app


app=create_app()
