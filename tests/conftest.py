from datetime import date
from decimal import Decimal
import pytest
from engine.models import ReturnData,Profile,Entry,Evidence
from api.rules import load_pack

@pytest.fixture
def pack(): return load_pack('ay2026-27')

def case(values,**profile):
    defaults=dict(residency='ROR',residency_confirmed=True,income_complete=True,reconciliation_complete=True,audit='no',filing_required='yes',business_expenses_reviewed=True,filing_date=date(2026,7,31),return_kind='original')
    defaults.update(profile)
    return ReturnData(profile=Profile(**defaults),entries=[Entry(category=k,amount=Decimal(str(v)),evidence=Evidence(source='synthetic golden fixture',confirmed=True)) for k,v in values.items()])

