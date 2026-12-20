from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from .privacy import redact

SCHEDULES={'salary':('S','Income chargeable under salaries'),'business':('BP','Business / professional taxable income'),'hp_allowed':('HP','Income from house property included in total'),'other_sources':('OS','Income from other sources'),'capital_gains':('CG','Capital gains after current-year set-off'),'deductions':('VI-A','Allowed Chapter VI-A deductions'),'total_income':('Part B-TI','Total taxable income'),'normal_tax':('Part B-TTI','Tax on ordinary income'),'special_tax':('SI / Part B-TTI','Tax on special-rate income'),'rebate':('Part B-TTI','Rebate / marginal relief'),'surcharge':('Part B-TTI','Surcharge'),'cess':('Part B-TTI','Health and education cess'),'foreign_credit':('FSI / TR / Form 67','Reviewed foreign-tax credit'),'payments':('TDS / TCS / IT','Indian tax credit total'),'interest_234a':('Part B-TTI','Interest under section 234A'),'interest_234b':('Part B-TTI','Interest under section 234B'),'interest_234c':('Part B-TTI','Interest under section 234C'),'fees':('Part B-TTI','Fees'),'balance':('Part B-TTI','Estimated payable (+) or refund (-)')}


def worksheet(data,result,regime):
    rows=[]
    for line in result['regimes'][regime]['trace']:
        if line['id'] in SCHEDULES:
            schedule,field=SCHEDULES[line['id']]
            rows.append({'schedule':schedule,'field':field,'amount':line['amount'],'trace_id':line['id'],'status':'DRAFT / PROVISIONAL','reference':'; '.join(x['legal_1961'] for x in line['rules'])})
    return {'title':f"{data.profile.name} · {data.profile.period} · {regime} regime",'form':result['form'],'mapping_status':'PROVISIONAL','notice':'Computation worksheet, not a complete ITR form or upload JSON. Names are schedule labels; official field mapping, full disclosures and validation remain to be reviewed.','rows':rows,'blockers':result['blockers'],'warnings':result['warnings'],'foreign_assets':[x.model_dump(mode='json') for x in data.foreign_assets]}


def safe_cell(value):
    s=redact(value)
    return "'"+s if s.startswith(('=','+','-','@')) else s


def export_xlsx(data,result,regime):
    sheet=worksheet(data,result,regime)
    wb=Workbook(); ws=wb.active; ws.title='Draft worksheet'
    ws.append(['TAXORAX — DRAFT COMPUTATION WORKSHEET'])
    ws.append([safe_cell(sheet['title'])]); ws.append([sheet['notice']])
    ws.append(['Schedule','Field','INR','Rule reference','Status'])
    for row in sheet['rows']:
        ws.append([row['schedule'],row['field'],row['amount'],row['reference'],row['status']])
    ws.column_dimensions['A'].width=22; ws.column_dimensions['B'].width=55; ws.column_dimensions['C'].width=22; ws.column_dimensions['D'].width=42; ws.column_dimensions['E'].width=25
    ws.freeze_panes='C5'; ws.auto_filter.ref=f'A4:E{ws.max_row}'
    for row in ws.iter_rows(min_row=5): row[2].number_format='#,##0.00;[Red](#,##0.00)'
    raw=wb.create_sheet('Inputs and evidence'); raw.append(['Category','Amount INR','Role','Confirmed','Source','Location','Exchange evidence'])
    for e in data.entries: raw.append([e.category,e.amount,e.role,e.evidence.confirmed,safe_cell(e.evidence.source),safe_cell(e.evidence.location),safe_cell(e.fx_source)])
    gaps=wb.create_sheet('Review gaps'); gaps.append(['Severity','Issue'])
    for x in result['blockers']: gaps.append(['BLOCKER',safe_cell(x)])
    for x in result['warnings']: gaps.append(['REVIEW',safe_cell(x)])
    plan=result.get('plan') or {}
    if plan.get('statement'):
        st=wb.create_sheet('Computation'); st.append(['Part','Line','INR','How it was worked out'])
        for r_ in plan['statement']: st.append([{'income':'Income','tax':'Tax','credits':'Paid and credits'}.get(r_['section'],r_['section']),safe_cell(r_['label']),r_['amount'],safe_cell(r_['note'])])
    if plan.get('portal_values'):
        pv=wb.create_sheet('Fill the portal'); pv.append(['Portal section','Schedule','Item','Value','Note','Where it comes from'])
        for r_ in plan['portal_values']: pv.append([r_['section'],safe_cell(r_['schedule']),safe_cell(r_['item']),r_['text'] if r_.get('text') else r_['amount'],safe_cell(r_['note']),{'prefilled':'Pre-filled, check','type':'Type this','check':'Portal calculates'}.get(r_['source'],r_['source'])])
    audit=result.get('audit') or {}
    if audit.get('applies') or audit.get('books') or data.vehicles or data.entries and any(e.category in ('fno_profit','intraday_profit','business_turnover','freelance_receipts') for e in data.entries):
        ca=wb.create_sheet('CA hand-off'); ca.append(['Item','Value','Notes'])
        a_=result['input_totals']
        rows_=[('Tax audit required (44AB)','Yes' if audit.get('applies') else 'No','; '.join(audit.get('reasons') or [])),
               ('Books of account required (44AA)','Yes' if audit.get('books') else 'No','Based on this year only; check the two years before'),
               ('Business turnover used for 44AB',audit.get('turnover'),'F&O + intraday (+ non-presumptive business)'),
               ('F&O net P&L (after brokerage, STT, charges)',a_.get('fno_profit'),''),('F&O turnover (ICAI 2022)',a_.get('fno_turnover'),''),
               ('Intraday P&L',a_.get('intraday_profit'),''),('Intraday turnover',a_.get('intraday_turnover'),''),
               ('Other trading expenses',a_.get('trading_expenses'),'Bills to be verified'),
               ('Professional receipts',a_.get('freelance_receipts'),data.profile.business_mode),('Professional expenses (actual method)',a_.get('freelance_expenses'),''),
               ('Goods vehicles (44AE): number / deemed profit / declared',f"{len(data.vehicles)} / {(result.get('vehicles') or {}).get('deemed','0')} / {(result.get('vehicles') or {}).get('income','0')}",'Each vehicle is listed in “Fill the portal”'),
               ('44AD turnover / cash part',f"{a_.get('business_turnover','0')} / {a_.get('business_cash_turnover','0')}",''),
               ('Business loss brought forward',a_.get('bf_business_loss'),'From Schedule CFL of earlier returns'),('Intraday loss brought forward',a_.get('bf_speculative_loss'),''),
               ('Business loss carried forward',(result.get('business_losses') or {}).get('carried_forward'),'Only if the return is filed by the due date'),
               ('Intraday loss carried forward',(result.get('business_losses') or {}).get('speculative_carried_forward'),''),
               ('Due date used',result.get('due_date'),'31 October for audit cases; audit report one month earlier')]
        for r_ in rows_: ca.append([r_[0],safe_cell(str(r_[1])) if r_[1] is not None else '',safe_cell(r_[2])])
    fa=wb.create_sheet('Foreign assets'); fa.append(['Name','Country','Type','Calendar year','Initial INR','Peak INR','Closing INR','Gross income INR','Gross proceeds INR','FX evidence','Confirmed'])
    for a in data.foreign_assets: fa.append([safe_cell(a.name),a.country,a.kind,a.calendar_year,a.initial_value,a.peak_value,a.closing_value,a.gross_income,a.gross_proceeds,safe_cell(a.fx_evidence),a.evidence.confirmed])
    for sh in wb:
        sh.sheet_view.showGridLines=False
        sh.freeze_panes=sh.freeze_panes or 'A2'
        for cell in sh[4 if sh==ws else 1]:
            cell.fill=PatternFill('solid',fgColor='14283E'); cell.font=Font(color='FFFFFF',bold=True)
        for row in sh:
            for cell in row: cell.alignment=Alignment(vertical='top',wrap_text=True)
        if sh!=ws:
            for col in sh.columns: sh.column_dimensions[col[0].column_letter].width=(90 if col[0].column_letter=='B' else 15) if sh==gaps else 48 if col[0].column_letter in ('B','C') and sh.title in ('Computation','Fill the portal','CA hand-off') else 26
        sh.sheet_properties.pageSetUpPr.fitToPage=True
        sh.page_setup.orientation='landscape'; sh.page_setup.paperSize=sh.PAPERSIZE_A4; sh.page_setup.fitToWidth=1; sh.page_setup.fitToHeight=0
    out=BytesIO(); wb.save(out); return out.getvalue()


def export_pdf(data,result,regime):
    sheet=worksheet(data,result,regime); out=BytesIO()
    styles=getSampleStyleSheet()
    styles['BodyText'].fontSize=9; styles['BodyText'].leading=13
    def para(s):
        clean=redact(s).translate(str.maketrans({'₹':'INR ','−':'-','→':'->','–':'-','—':'-','≤':'<=','≥':'>='}))
        return Paragraph(escape(clean),styles['BodyText'])
    story=[Paragraph('TAXORAX · DRAFT',styles['Title']),para(sheet['title']),Spacer(1,10),para(sheet['notice']),Spacer(1,14)]
    rows=[[para('Schedule'),para('Field'),para('Amount (INR)')]]
    for row in sheet['rows']: rows.append([para(row['schedule']),para(row['field']),para(f"{row['amount']:,.2f}")])
    table=Table(rows,colWidths=[82,285,120],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dbe9f4')),('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),8),('LINEBELOW',(0,0),(-1,-1),.3,colors.HexColor('#ccd5df'))]))
    story+=[table,Spacer(1,16),Paragraph('Unresolved items',styles['Heading2'])]
    for x in result['blockers']+result['warnings']: story += [para('• '+x),Spacer(1,5)]
    story += [Spacer(1,12),Paragraph('Trace and rule references',styles['Heading2'])]
    for line in result['regimes'][regime]['trace']:
        story += [para(f"{line['label']}: INR {line['amount']:,.2f}"),para(line['formula'])]
        for ref in line['rules']: story.append(para(ref['id']+' · '+ref['legal_1961']+' · '+ref['status']+' · '+ref['source_url']))
        story.append(Spacer(1,7))
    def footer(canvas,doc):
        canvas.setFont('Helvetica',8); canvas.drawString(42,25,'Computation aid. Verify with the portal before filing.'); canvas.drawRightString(A4[0]-42,25,str(doc.page))
    SimpleDocTemplate(out,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=40,bottomMargin=42).build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()
