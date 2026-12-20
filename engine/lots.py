"""FIFO matching of complete, INR-valued trade history. Corporate actions excluded."""
from collections import defaultdict, deque
from datetime import date
from decimal import Decimal
import calendar


def add_months(day,months):
    month=day.month-1+months
    year=day.year+month//12; month=month%12+1
    return date(year,month,min(day.day,calendar.monthrange(year,month)[1]))


def match_fifo(trades,pack):
    lots=defaultdict(deque); results=[]
    n=lambda key: pack['rules'][key]['value']
    indexed=list(enumerate(trades))
    indexed.sort(key=lambda x:(x[1]['date'],x[0]))
    for index,t in indexed:
        if t.get('corporate_action'): raise ValueError('Corporate action: supply reviewed lot adjustments first.')
        key=(t['account'],t['symbol'],t['market'])
        quantity=Decimal(str(t['quantity'])); value=Decimal(str(t['total_inr']))
        if not quantity.is_finite() or quantity<=0 or not value.is_finite() or value<0: raise ValueError('Invalid trade quantity or value.')
        day=date.fromisoformat(t['date'])
        if t['market'] not in ('IN','US'): raise ValueError('Market must be IN or US.')
        if t['side']=='BUY':
            lots[key].append({'remaining':quantity,'unit_cost':value/quantity,'date':day,'source_row':index+2,'fmv':Decimal(str(t.get('fmv_2018_per_unit') or '0'))})
        elif t['side']=='SELL':
            if t['market']=='IN' and str(t.get('stt_eligible','')).lower() not in ('true','yes','1'): raise ValueError('Indian equity sale needs explicit 111A/112A STT eligibility.')
            remaining=quantity
            while remaining:
                if not lots[key]: raise ValueError('Sale exceeds available FIFO lots for '+t['symbol']+'. Include opening acquisitions.')
                lot=lots[key][0]; matched=min(remaining,lot['remaining']); proceeds=value*matched/quantity
                cost=lot['unit_cost']*matched
                long=day>add_months(lot['date'],int(n('listed_months') if t['market']=='IN' else n('foreign_shares_months')))
                if t['market']=='IN' and long and lot['date']<=date.fromisoformat(n('grandfather_date')):
                    if lot['fmv']<=0: raise ValueError('31 January 2018 fair-market value required for grandfathering.')
                    cost=max(cost,min(lot['fmv']*matched,proceeds))
                category=('ltcg_112a' if long else 'stcg_111a') if t['market']=='IN' else ('foreign_ltcg' if long else 'foreign_stcg')
                if pack['manifest']['income_start']<=day.isoformat()<=pack['manifest']['income_end']:
                    results.append({'category':category,'amount':(proceeds-cost).quantize(Decimal('.01')),'date':day.isoformat(),'label':t['symbol']+' FIFO','country':t['market'],'acquired':lot['date'].isoformat(),'buy_row':lot['source_row'],'sell_row':index+2,'quantity':str(matched),'proceeds':str(proceeds),'cost':str(cost)})
                remaining-=matched; lot['remaining']-=matched
                if lot['remaining']==0: lots[key].popleft()
        else: raise ValueError('Trade side must be BUY or SELL.')
    return results
