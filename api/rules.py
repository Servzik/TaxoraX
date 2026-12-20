from datetime import date
from pathlib import Path
import hashlib
import json
import yaml

ROOT = Path(__file__).resolve().parents[1]
def discover(root=None):
    """Every rules pack is a folder with a manifest.json: rules/<act family>/<period id>/."""
    found={}
    for manifest in sorted((root or ROOT/'rules').glob('*/*/manifest.json')):
        folder=manifest.parent
        if folder.parent.name.startswith('_'): continue
        period=json.loads(manifest.read_text(encoding='utf-8'))['id']
        if period!=folder.name: raise ValueError(f'Pack folder {folder.name} does not match its manifest id {period}')
        found[period]=folder
    return found


PACKS = discover()


def periods():
    """Available income periods, oldest first, with their user-facing labels."""
    from engine.period import info
    return [{**info(p),'status':load_pack(p)['manifest']['status']} for p in sorted(PACKS,key=lambda p:(info(p)['fy0'],p))]


def load_pack(period):
    if period not in PACKS:
        raise ValueError('Unsupported income period')
    folder=PACKS[period]
    manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    rules={}
    digest=hashlib.sha256()
    for file in sorted(folder.glob('*.yaml')):
        raw=file.read_bytes(); digest.update(raw)
        doc=yaml.safe_load(raw)
        for key in ('effective_from','effective_to','source_url','status','rules'):
            if key not in doc: raise ValueError('Incomplete rule metadata in '+file.name)
        if doc['effective_from']!=manifest['income_start'] or doc['effective_to']!=manifest['income_end']:
            raise ValueError('Rule effective dates do not match period')
        for key,value in doc['rules'].items():
            if key in rules: raise ValueError('Duplicate rule id: '+key)
            if not value.get('source_url','').startswith('https://') or value['status'] not in ('verified','unverified'):
                raise ValueError('Invalid source or status: '+key)
            rules[key]={**value,'file':file.name,'effective_from':doc['effective_from'],'effective_to':doc['effective_to']}
    manifest['content_hash']=digest.hexdigest()
    if manifest['status']=='verified':
        approval=manifest.get('approval',{})
        if approval.get('content_hash')!=digest.hexdigest() or not approval.get('reviewer') or any(v['status']!='verified' for v in rules.values()):
            manifest['status']='unverified'
    manifest['verified_rule_count']=sum(v['status']=='verified' for v in rules.values())
    manifest['unverified_rule_count']=sum(v['status']!='verified' for v in rules.values())
    return {'manifest':manifest,'rules':rules}


def staleness(pack, today: date):
    m=pack['manifest']
    reasons=[]
    if m['status']!='verified': reasons.append('Pack has not been approved.')
    if today>date.fromisoformat(m['income_end']): reasons.append('Historical income period; use only for that period.')
    if today>=date(today.year,2,1) and date.fromisoformat(m['last_source_review'])<date(today.year,2,1): reasons.append('No review since 1 February.')
    return reasons

