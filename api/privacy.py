import re


def redact(value):
    s=str(value)
    s=re.sub(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b','[PAN masked]',s,flags=re.I)
    s=re.sub(r'(?<!\d)(?:\d[ -]?){12}(?!\d)','[ID masked]',s)
    s=re.sub(r'\b\d{9,18}\b','[account masked]',s)
    return s


def sanitize_tree(value):
    text_fields={'source','location','snippet','label','name','income_source','attribution_evidence','fx_source','fx_evidence','landlord_relationship','old_election_reference','filename'}
    if isinstance(value,dict): return {k:([redact(x) for x in v] if k in ('blockers','warnings','complexities') and isinstance(v,list) else redact(v) if k in text_fields and isinstance(v,str) else sanitize_tree(v)) for k,v in value.items()}
    if isinstance(value,list): return [sanitize_tree(v) for v in value]
    return value
