from datetime import date
from decimal import Decimal
from engine.models import ReturnData,Profile,Entry,Evidence,ForeignAsset


SAMPLES = {
    'demo-simple': 'Sample · ₹14 lakh freelance',
    'demo': 'Sample · freelance & investments',
}


def demo(sample_id='demo'):
    if sample_id == 'demo-simple':
        # A hypothetical timely return. Never attest to the user's actual eligibility.
        profile = Profile(
            id=sample_id, name=SAMPLES[sample_id], residency='ROR',
            residency_confirmed=True, business_mode='44ada',
            eligible_profession_confirmed=True, income_types=['business'],
            audit='no', filing_required='yes', filing_date=date(2026,7,31),
            return_kind='original', income_complete=True, reconciliation_complete=True,
        )
        return ReturnData(profile=profile, entries=[Entry(
            id='demo-simple-receipts', category='freelance_receipts',
            amount=Decimal('1400000'), label='Hypothetical software engineering receipts',
            evidence=Evidence(source='illustrative test, not personal records',
                snippet='Assumes eligible professional services, 50% declared profit, no other income, and timely filing.',
                confirmed=True),
        )])
    if sample_id != 'demo':
        raise ValueError('Unknown sample.')
    profile=Profile(id='demo',name='Sample · freelance & investments',residency='ROR',residency_confirmed=True,business_mode='44ada',eligible_profession_confirmed=True,foreign_assets=True,audit='no',filing_required='yes',filing_date=date(2026,9,23),return_kind='belated',income_complete=True)
    values=[('freelance_receipts','3000000'),('stcg_111a','90000'),('ltcg_112a','180000'),('foreign_ltcg','260000'),('foreign_dividends','25000'),('savings_interest','18000'),('80c','150000'),('tds','20000'),('tcs','100000')]
    entries=[Entry(id='demo-'+k,category=k,amount=Decimal(v),label='Illustrative data',evidence=Evidence(source='sample data — not your return',confirmed=True)) for k,v in values]
    entries.append(Entry(id='demo-observed',category='foreign_dividends',amount=Decimal('29000'),role='observation',evidence=Evidence(source='sample broker statement',confirmed=True)))
    return ReturnData(profile=profile,entries=entries)
