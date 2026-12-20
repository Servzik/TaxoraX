"""Conservative local adapters; extraction is staging, never confirmation."""
from io import BytesIO, StringIO
from pathlib import Path
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import csv, json, re, zipfile

import pdfplumber
from openpyxl import load_workbook
from engine.catalog import FIELDS, SIGNED
from engine.models import Entry, Evidence

MAX_BYTES=15*1024*1024
MAX_ROWS=20000


class ParseFailure(ValueError): pass


def money(value):
    text=str(value).strip().replace(',','').replace('₹','').replace('Rs.','').strip()
    if text.startswith('(') and text.endswith(')'): text='-'+text[1:-1]
    try:
        val=Decimal(text)
        if not val.is_finite() or val.as_tuple().exponent < -2: raise InvalidOperation()
        return val
    except (InvalidOperation, ValueError): raise ParseFailure('Expected a finite amount with at most two decimal places.') from None


def parse_rows(rows,filename,digest):
    entries=[]
    for i,row in enumerate(rows,start=2):
        if i>MAX_ROWS+1: raise ParseFailure('Too many rows. Split the file.')
        if not any(v not in (None,'') for v in row.values()): continue
        row={str(k).strip().lower():v for k,v in row.items() if k is not None}
        if not {'category','amount'}<=set(row):
            raise ParseFailure('Unrecognized columns. Use the template with category and amount. Found: '+', '.join(row.keys())[:300])
        cat=str(row['category']).strip()
        if cat not in FIELDS: raise ParseFailure(f'Row {i}: unknown category {cat!r}. No rows were imported.')
        amount=money(row['amount'])
        if amount<0 and cat not in SIGNED: raise ParseFailure(f'Row {i}: negative value is not allowed for {cat}.')
        args={k:row[k] for k in ['date','country','currency','foreign_amount','fx_rate','fx_date','fx_source','label','role'] if row.get(k) not in ('',None)}
        if 'date' in args: args['date']=str(args['date'])[:10]
        try:
            entries.append(Entry(category=cat,amount=amount,**args,evidence=Evidence(source=filename,location=f'row {i}',snippet=json.dumps(row,default=str)[:2000],document_hash=digest,confidence=Decimal('1'),confirmed=False)))
        except ValueError: raise ParseFailure(f'Row {i}: invalid date, role, amount or exchange-rate fields. No rows imported.') from None
    if not entries: raise ParseFailure('The file has no data rows.')
    return entries


def parse_json(body,filename,digest):
    try: doc=json.loads(body,parse_float=Decimal)
    except (ValueError,UnicodeDecodeError): raise ParseFailure('Invalid JSON.') from None
    if isinstance(doc,dict) and doc.get('format')=='itr-local-entries-v1' and isinstance(doc.get('entries'),list):
        return parse_rows(doc['entries'],filename,digest),[]
    # Deliberately do not infer tax amounts from arbitrary numeric JSON keys.
    keys=', '.join(list(doc)[:15]) if isinstance(doc,dict) else type(doc).__name__
    raise ParseFailure('This AIS/TIS or portal JSON version has no validated adapter. Found top-level fields: '+keys+'. Use the CSV template or manual entry; no numbers were imported.')


def parse_text(text,filename,digest):
    # Anchored aggregate labels only; different layouts fail rather than guess columns.
    patterns=[
        ('freelance_receipts',r'^\s*(?:Gross professional receipts|Freelance gross receipts)\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*$','input'),
        ('dividends',r'^\s*Indian dividends gross\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*$','input'),
        ('salary',r'^\s*(?:Gross salary|Total amount of salary received)\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*$','input'),
        ('tds',r'^\s*(?:Total tax deducted|Total TDS)\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*$','observation'),
        ('deposit_interest',r'^\s*(?:Total interest paid|Interest on deposits)\s*[:=]\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*$','input'),
    ]
    entries=[]
    pages=text.split('\f')
    for cat,pattern,role in patterns:
        hits=[]
        for page,content in enumerate(pages,start=1):
            for row,line in enumerate(content.splitlines(),start=1):
                match=re.match(pattern,line,re.I)
                if match: hits.append((page,row,line,match[1]))
        if len(hits)>1: raise ParseFailure('Multiple '+cat+' totals found. Use the source and template to avoid duplicate or partial totals.')
        for page,row,line,value in hits:
            entries.append(Entry(category=cat,amount=money(value),role=role,evidence=Evidence(source=filename,location=f'page {page}, line {row}',snippet=line,document_hash=digest,confidence=Decimal('.70'))))
    if not entries: raise ParseFailure('No supported totals were found. This layout is unsupported; use the CSV template/manual entry. Scanned PDFs require local OCR, which is not enabled.')
    return entries,['Only labelled aggregate totals were extracted. All other lines are unparsed. Review the complete document before marking intake complete.']


def parse_file(filename,body,password=''):
    filename=Path(filename.replace('\\','/')).name[:200]
    if not body or len(body)>MAX_BYTES: raise ParseFailure('Upload a non-empty file up to 15 MB.')
    digest=sha256(body).hexdigest()
    suffix=Path(filename).suffix.lower()
    warnings=[]
    if suffix in ('.csv','.tsv'):
        try: text=body.decode('utf-8-sig')
        except UnicodeDecodeError: raise ParseFailure('CSV must be UTF-8. Re-save the file as UTF-8 CSV.') from None
        entries=parse_rows(csv.DictReader(StringIO(text),delimiter='\t' if suffix=='.tsv' else ','),filename,digest)
        adapter='canonical-table-v1'
    elif suffix=='.xlsx':
        try:
            with zipfile.ZipFile(BytesIO(body)) as z:
                if sum(x.file_size for x in z.infolist())>60*1024*1024: raise ParseFailure('Workbook expands beyond the safe intake limit.')
            wb=load_workbook(BytesIO(body),read_only=True,data_only=False)
            ws=wb.active
            if ws.max_row>MAX_ROWS+1 or ws.max_column>30: raise ParseFailure('Workbook is too large. Use a focused input sheet.')
            iterator=ws.iter_rows(values_only=True)
            headers=next(iterator)
            rows=[]
            for row in iterator:
                if any(isinstance(v,str) and v.startswith('=') for v in row): raise ParseFailure('Formula cells cannot be imported. Paste reviewed values into the template.')
                rows.append(dict(zip(headers,row)))
            entries=parse_rows(rows,filename,digest)
            if len(wb.sheetnames)>1: warnings.append('Only the active sheet was parsed. Review the remaining sheets.')
            wb.close()
        except ParseFailure: raise
        except Exception: raise ParseFailure('Could not read XLSX. Use an unencrypted workbook or CSV template.') from None
        adapter='canonical-xlsx-v1'
    elif suffix=='.json':
        entries,warnings=parse_json(body,filename,digest); adapter='canonical-json-v1'
    elif suffix=='.pdf':
        try:
            with pdfplumber.open(BytesIO(body),password=password or None) as pdf:
                if len(pdf.pages)>200: raise ParseFailure('PDF has more than 200 pages; split it first.')
                text='\f'.join(p.extract_text() or '' for p in pdf.pages)
        except ParseFailure: raise
        except Exception: raise ParseFailure('Could not open PDF. Check the password (often DOB in DDMMYYYY for 26AS). The password is not stored.') from None
        entries,warnings=parse_text(text,filename,digest); adapter='labelled-pdf-totals-v1'
    elif suffix in ('.txt','.html','.htm'):
        try: text=body.decode('utf-8-sig')
        except UnicodeDecodeError: raise ParseFailure('Text must be UTF-8.') from None
        if suffix!='.txt': text=re.sub(r'<[^>]+>',' ',text)
        entries,warnings=parse_text(text,filename,digest); adapter='labelled-text-totals-v1'
    else:
        raise ParseFailure('Unsupported file type. Accepted: CSV, TSV, XLSX, JSON, text, HTML and text-based PDF. No data imported.')
    return {'entries':entries,'document':{'id':digest,'filename':filename,'sha256':digest,'adapter':adapter,'rows':len(entries),'warnings':warnings,'status':'needs_review'}}
