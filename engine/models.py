from datetime import date as Date
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


def uid():
    return uuid4().hex


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Model):
    source: str = Field(default="typed by me", max_length=240)
    location: str = Field(default="manual entry", max_length=160)
    snippet: str = Field(default="", max_length=2000)
    confirmed: bool = False
    confidence: Decimal = Field(default=Decimal("1"), ge=0, le=1)
    document_hash: str = ""


class Entry(Model):
    id: str = Field(default_factory=uid)
    category: str
    amount: Decimal = Field(max_digits=18, decimal_places=2)
    date: Date | None = None
    label: str = Field(default="", max_length=200)
    role: Literal["input", "observation"] = "input"
    country: str = "IN"
    currency: str = "INR"
    foreign_amount: Decimal | None = None
    fx_rate: Decimal | None = Field(default=None, gt=0)
    fx_date: Date | None = None
    fx_source: str = Field(default="", max_length=300)
    evidence: Evidence = Field(default_factory=Evidence)

    @field_validator("amount", "foreign_amount", "fx_rate")
    @classmethod
    def finite_decimal(cls, value):
        if value is not None and not value.is_finite():
            raise ValueError("A finite decimal is required")
        return value


class ForeignAsset(Model):
    id: str = Field(default_factory=uid)
    name: str = Field(max_length=200)
    country: str = "US"
    kind: Literal["custodial", "depository", "equity", "other"] = "equity"
    account_last4: str = Field(default="", max_length=4)
    opened: Date
    calendar_year: int = Field(ge=2000, le=2100)
    initial_value: Decimal = Field(ge=0)
    peak_value: Decimal = Field(ge=0)
    closing_value: Decimal = Field(ge=0)
    gross_income: Decimal = Field(default=Decimal('0'), ge=0)
    gross_proceeds: Decimal = Field(default=Decimal('0'), ge=0)
    currency: str = "INR"
    fx_evidence: str = Field(default="", max_length=300)
    evidence: Evidence = Field(default_factory=Evidence)


class ForeignTax(Model):
    id: str = Field(default_factory=uid)
    country: str = "US"
    income_source: str = Field(max_length=200)
    foreign_tax_inr: Decimal = Field(ge=0)
    treaty_cap_inr: Decimal = Field(ge=0)
    indian_tax_new: Decimal = Field(ge=0)
    indian_tax_old: Decimal = Field(ge=0)
    attribution_evidence: str = Field(min_length=1, max_length=500)
    form67_ready: bool = False
    disputed: bool = False
    evidence: Evidence = Field(default_factory=Evidence)


class Sale(Model):
    """One sale of a capital asset. Term, cost rules and exemptions are worked out in engine/sales.py."""
    id: str = Field(default_factory=uid)
    asset: Literal["listed_equity", "debt_fund", "other_fund", "house", "land", "other"]
    description: str = Field(default="", max_length=200)
    bought: Date
    sold: Date
    sale_value: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    cost: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    expenses: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    improvement: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    improvement_date: Date | None = None
    fmv: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    stamp_value: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    stt_paid: bool = True
    new_house: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    bonds_54ec: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    owns_other_houses: bool = False
    source: str = Field(default="typed by me", max_length=240)


class Arrear(Model):
    """Salary arrears received this year for an earlier year (section 89 / Rule 21A, Form 10E)."""
    id: str = Field(default_factory=uid)
    fy0: int = Field(ge=2000, le=2100)            # financial year it relates to, by its starting year
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    income: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)   # that year's total income, without these arrears
    regime: Literal["old", "new"] = "old"
    age: Literal["under60", "senior", "super_senior"] = "under60"


class Vehicle(Model):
    """A goods carriage under the presumptive scheme (section 44AE): one row per vehicle."""
    id: str = Field(default_factory=uid)
    reg_no: str = Field(default='', max_length=16, pattern=r'^[A-Za-z0-9 -]*$')
    tons: Decimal = Field(gt=0, le=100, max_digits=6, decimal_places=2)   # gross vehicle weight from the RC, in tons
    months: int = Field(ge=1, le=12)                                       # months, or part-months, owned this year
    holding: Literal['owned', 'leased', 'hired'] = 'owned'


class AlProperty(Model):
    """Land or building owned on the last day of the year, at cost (Schedule AL, part A)."""
    id: str = Field(default_factory=uid)
    description: str = Field(min_length=1, max_length=100)
    address: str = Field(default='', max_length=250)
    pin: str = Field(default='', pattern=r'^(\d{6})?$')
    cost: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class AssetsLiabilities(Model):
    """Schedule AL: what is owned and owed on the last day of the year, at cost; needed above ₹1 crore of income."""
    properties: list[AlProperty] = Field(default_factory=list, max_length=50)
    jewellery: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)       # jewellery, bullion and the like
    art: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)             # archaeological collections, drawings, paintings, sculptures, works of art
    vehicles: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)        # vehicles, yachts, boats and aircraft
    bank: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)            # bank balances, including all deposits
    shares: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)          # shares and securities
    insurance: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)       # insurance policies
    loans_given: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)     # loans and advances given
    cash: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)            # cash in hand
    firm_interest: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)   # interest in the assets of a firm or AOP
    liabilities: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)     # loans and other liabilities in relation to these assets
    reviewed: bool = False


class UpdatedReturn(Model):
    """Facts for an updated return, ITR-U (sections 139(8A) and 140B)."""
    earlier_return: Literal['unknown', 'yes', 'no'] = 'unknown'   # an original, belated or revised return was filed
    earlier_tax: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)             # total tax liability in that return (after rebate, with cess)
    earlier_tax_paid: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)        # self-assessment tax paid with that return
    earlier_interest_paid: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)   # interest paid with that return
    refund_received: Decimal = Field(default=Decimal('0'), ge=0, max_digits=18, decimal_places=2)         # refund issued on that return, with its interest
    barred: Literal['unknown', 'no', 'yes'] = 'unknown'          # search, survey, assessment, prosecution, information received
    notice_148: bool = False                                      # filing in reply to a section 148 notice
    already_updated: bool = False
    reviewed: bool = False


class Profile(Model):
    id: str = Field(default_factory=uid)
    name: str = Field(default="My return", min_length=1, max_length=80)
    period: str = Field(default="ay2026-27", pattern=r"^(ay|ty)\d{4}-\d{2}$")
    residency: Literal["ROR", "RNOR", "NR", "UNCONFIRMED"] = "UNCONFIRMED"
    age: Literal["under60", "senior", "super_senior"] = "under60"
    days_in_india: int | None = Field(default=None, ge=0, le=366)
    days_previous4: int | None = Field(default=None, ge=0, le=1461)
    residency_confirmed: bool = False
    business_mode: Literal["none", "actual", "44ada"] = "none"
    eligible_profession_confirmed: bool = False
    business_44ad_confirmed: bool = False
    business_expenses_reviewed: bool = False
    income_types: list[str] = Field(default_factory=lambda: ["business", "investments", "foreign"])
    hra_city: str = "Other"
    hra_same_period_confirmed: bool = False
    landlord_relationship: str = ""
    employer_government: bool = False
    self_loan_eligible: bool = False
    house_count: int = Field(default=0, ge=0, le=100)
    foreign_assets: bool = False
    foreign_tax_reviewed: bool = False
    director: bool = False
    unlisted_shares: bool = False
    deferred_esop: bool = False
    tds_194n: bool = False
    carry_forward_loss: bool = False
    complexities: list[str] = Field(default_factory=list)
    audit: Literal["no", "yes", "unconfirmed"] = "unconfirmed"
    filing_required: Literal["yes", "no", "unconfirmed"] = "unconfirmed"
    filing_date: Date = Field(default_factory=Date.today)
    return_kind: Literal["original", "belated", "revised", "updated"] = "belated"
    old_election_confirmed: bool = False
    old_election_reference: str = ""
    income_complete: bool = False
    reconciliation_complete: bool = False
    advance_income_even: bool = False
    prior_refund: Decimal | None = Field(default=None, ge=0)


class PortalSnapshot(Model):
    period: str = Field(pattern=r'^(ay|ty)\d{4}-\d{2}$')
    regime: Literal['new', 'old']
    source: str = Field(min_length=1, max_length=240)
    captured_on: Date = Field(default_factory=Date.today)
    document_hash: str = Field(default='', max_length=64)
    values: dict[str, Decimal] = Field(max_length=30)

    @field_validator('values')
    @classmethod
    def validate_values(cls, values):
        from .comparison import COMPARISON_FIELDS
        for key, amount in values.items():
            if key not in COMPARISON_FIELDS or not amount.is_finite() or abs(amount) > Decimal('99999999999999') or amount.as_tuple().exponent < -2:
                raise ValueError('Invalid comparison field or amount.')
            if amount < 0 and key not in ('business', 'balance'):
                raise ValueError('Negative value not allowed for this comparison field.')
        if not values:
            raise ValueError('Enter at least one portal total.')
        return values


class ParkedIncome(Model):
    """Reversible source switch; these records never enter the computation."""
    entries: list[Entry] = Field(default_factory=list, max_length=20000)
    foreign_assets: list[ForeignAsset] = Field(default_factory=list, max_length=1000)
    foreign_taxes: list[ForeignTax] = Field(default_factory=list, max_length=1000)
    business_mode: Literal['none', 'actual', '44ada'] = 'none'
    sales: list[Sale] = Field(default_factory=list, max_length=500)
    arrears: list['Arrear'] = Field(default_factory=list, max_length=20)
    vehicles: list['Vehicle'] = Field(default_factory=list, max_length=50)


class Guide(Model):
    started: bool = False
    sources: list[Literal['freelance', 'business', 'salary', 'india', 'sales', 'foreign', 'interest', 'trading', 'property', 'other']] = Field(default_factory=list, max_length=10)
    completed: list[str] = Field(default_factory=list, max_length=16)
    answers: dict[str, str] = Field(default_factory=dict, max_length=48)
    overseas_withholding: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    parked: dict[Literal['freelance','business','salary','india','sales','foreign','interest','trading','property','other'], ParkedIncome] = Field(default_factory=dict, max_length=10)


class ReturnData(Model):
    profile: Profile = Field(default_factory=Profile)
    entries: list[Entry] = Field(default_factory=list, max_length=20000)
    foreign_assets: list[ForeignAsset] = Field(default_factory=list, max_length=1000)
    foreign_taxes: list[ForeignTax] = Field(default_factory=list, max_length=1000)
    portal_snapshots: list[PortalSnapshot] = Field(default_factory=list, max_length=2)
    sales: list[Sale] = Field(default_factory=list, max_length=500)
    arrears: list[Arrear] = Field(default_factory=list, max_length=20)
    vehicles: list[Vehicle] = Field(default_factory=list, max_length=50)
    al: AssetsLiabilities = Field(default_factory=AssetsLiabilities)
    updated: UpdatedReturn = Field(default_factory=UpdatedReturn)
    guide: Guide = Field(default_factory=Guide)
