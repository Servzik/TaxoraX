"""Residential status of an individual (section 6, Income-tax Act 1961; carried into the 2025 Act).

Pure function: the answers in, the status and the reasons out. Days count every day any part of
which was spent in India (arrival and departure days both count).
"""
from pydantic import BaseModel, ConfigDict, Field


class ResidencyFacts(BaseModel):
    model_config = ConfigDict(extra='forbid')
    days_this_year: int = Field(ge=0, le=366)                 # days in India in the financial year
    days_prev4: int = Field(default=0, ge=0, le=1461)         # days in India in the 4 years before it
    citizen: bool = False                                     # Indian citizen
    pio: bool = False                                         # person of Indian origin (not a citizen)
    left_for_employment: bool = False                         # citizen who left India this year for a job abroad, or as crew of an Indian ship
    visiting: bool = False                                    # citizen or PIO living abroad who came on a visit
    indian_income_over_15l: bool = False                      # total income other than from foreign sources above ₹15 lakh
    taxed_elsewhere: bool = True                              # liable to tax in another country by residence or domicile
    nr_9_of_10: bool = False                                  # non-resident in 9 of the 10 years before this one
    days_prev7: int = Field(default=2557, ge=0, le=2557)      # days in India in the 7 years before this one


def decide(f: ResidencyFacts) -> dict:
    reasons = []
    status = None
    if f.days_this_year >= 182:
        reasons.append(f'You were in India {f.days_this_year} days this year: 182 or more makes you resident (section 6(1)(a)).')
        resident, via_120 = True, False
    elif f.days_this_year >= 60 and f.days_prev4 >= 365:
        if f.citizen and f.left_for_employment:
            resident, via_120 = False, False
            reasons.append('You left India this year for a job abroad (or as ship crew), so the 60-day test becomes 182 days, and you were here fewer days (section 6(1), Explanation 1(a)).')
        elif (f.citizen or f.pio) and f.visiting:
            if f.indian_income_over_15l and f.days_this_year >= 120:
                resident, via_120 = True, True
                reasons.append(f'You came on a visit with Indian income above ₹15 lakh: the 60-day test becomes 120 days, and you were here {f.days_this_year} days with 365+ in the previous 4 years (section 6(1), Explanation 1(b)).')
            else:
                resident, via_120 = False, False
                reasons.append('You came on a visit, so the 60-day test becomes ' + ('120' if f.indian_income_over_15l else '182') + ' days, and you were here fewer days (section 6(1), Explanation 1(b)).')
        else:
            resident, via_120 = True, False
            reasons.append(f'{f.days_this_year} days this year and {f.days_prev4} days in the 4 years before: 60 + 365 makes you resident (section 6(1)(c)).')
    else:
        resident, via_120 = False, False
        reasons.append(f'{f.days_this_year} days in India this year' + (f' and {f.days_prev4} in the 4 years before' if f.days_this_year >= 60 else '') + ': not enough for either physical-presence test.')
    if not resident and f.citizen and f.indian_income_over_15l and not f.taxed_elsewhere:
        reasons.append('You are an Indian citizen with Indian income above ₹15 lakh who is not taxed as a resident anywhere else, so you are a deemed resident, treated as not ordinarily resident (sections 6(1A) and 6(6)(d)).')
        return {'status': 'RNOR', 'reasons': reasons}
    if not resident:
        return {'status': 'NR', 'reasons': reasons}
    if via_120:
        reasons.append('Resident through the 120-day visitor rule means not ordinarily resident (section 6(6)(c)).')
        return {'status': 'RNOR', 'reasons': reasons}
    if f.nr_9_of_10:
        reasons.append('You were a non-resident in 9 of the 10 years before, so you are not ordinarily resident (section 6(6)(a)).')
        status = 'RNOR'
    elif f.days_prev7 <= 729:
        reasons.append(f'You were in India {f.days_prev7} days in the 7 years before: 729 or fewer means not ordinarily resident (section 6(6)(a)).')
        status = 'RNOR'
    else:
        reasons.append('You were not away long enough in earlier years to be “not ordinarily resident”.')
        status = 'ROR'
    return {'status': status, 'reasons': reasons}
