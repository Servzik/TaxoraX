"""Generate synthetic Form 16 and AIS PDFs (fictitious names and numbers).

Used by the tests and by "Try a sample" in the app. The layout follows the
prescribed Form 16 (Rule 31) and the AIS sections closely enough to exercise
the readers; real documents should always be reviewed on screen.

    python tools/make_sample_documents.py
"""
from io import BytesIO
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]

FORM16 = [
    'FORM NO. 16',
    '[See rule 31(1)(a)]',
    'PART A',
    'Certificate under section 203 of the Income-tax Act, 1961 for tax deducted at source on salary',
    'Name and address of the Employer: EXAMPLE TECHNOLOGIES PRIVATE LIMITED, BENGALURU',
    'PAN of the Deductor AAACE0000E TAN of the Deductor BLRE12345F',
    'PAN of the Employee ABCDE1234F Assessment Year 2026-27',
    'Period with the Employer From 01-Apr-2025 To 31-Mar-2026',
    'Summary of amount paid/credited and tax deducted at source thereon in respect of the employee',
    'Quarter(s) Receipt Numbers Amount paid/credited Amount of tax deducted (Rs.) Amount of tax deposited (Rs.)',
    'Q1 QVBTXYZA 450000.00 38700.00 38700.00',
    'Q2 QVBTXYZB 450000.00 38700.00 38700.00',
    'Q3 QVBTXYZC 450000.00 38700.00 38700.00',
    'Q4 QVBTXYZD 450000.00 38700.00 38700.00',
    'Total (Rs.) 1800000.00 154800.00 154800.00',
    'PART B (Annexure)',
    'Details of Salary Paid and any other income and tax deducted',
    'Whether opting out of taxation u/s 115BAC(1A)? No',
    '1. Gross Salary',
    '(a) Salary as per provisions contained in section 17(1) 1740000.00',
    '(b) Value of perquisites under section 17(2) (as per Form No. 12BA, wherever applicable) 60000.00',
    '(c) Profits in lieu of salary under section 17(3) (as per Form No. 12BA, wherever applicable) 0.00',
    '(d) Total 1800000.00',
    '(e) Reported total amount of salary received from other employer(s) 0.00',
    '2. Less: Allowances to the extent exempt under section 10',
    '(e) House rent allowance under section 10(13A) 0.00',
    '(h) Total amount of exemption claimed under section 10 0.00',
    '3. Total amount of salary received from current employer [1(d)-2(h)] 1800000.00',
    '4. Less: Deductions under section 16',
    '(a) Standard deduction under section 16(ia) 75000.00',
    '(c) Tax on employment under section 16(iii) 0.00',
    '5. Total amount of deductions under section 16 [4(a)+4(b)+4(c)] 75000.00',
    '6. Income chargeable under the head "Salaries" [(3+1(e)-5)] 1725000.00',
    '9. Gross total income (6+8) 1725000.00',
    '10. Deductions under Chapter VI-A Gross Amount Deductible Amount',
    '(d) Total deduction under section 80C, 80CCC and 80CCD(1) 150000.00 0.00',
    '(f) Deduction in respect of contribution by Employer to pension scheme under section 80CCD (2) 0.00 0.00',
    '(g) Deduction in respect of health insurance premia under section 80D 25000.00 0.00',
    '11. Aggregate of deductible amount under Chapter VI-A 0.00',
    '12. Total taxable income (9-11) 1725000.00',
    '13. Tax on total income 145000.00',
    '16. Health and education cess 5800.00',
    '17. Tax payable (13+15+16-14) 150800.00',
    '19. Net tax payable (17-18) 150800.00',
]

AIS = [
    'Annual Information Statement (AIS)',
    'Financial Year 2025-26 Assessment Year 2026-27',
    'Part A - General Information',
    'PAN ABCDE1234F Name SAMPLE TAXPAYER',
    'Part B1 - Information relating to tax deducted or collected at source (TDS/TCS)',
    'SR. NO. INFORMATION CODE INFORMATION DESCRIPTION INFORMATION SOURCE COUNT AMOUNT',
    '1 TDS-192 Salary received (Section 192) EXAMPLE TECHNOLOGIES PRIVATE LIMITED (BLRE12345F) 4 18,00,000',
    'SR. NO. QUARTER DATE OF PAYMENT/CREDIT AMOUNT PAID/CREDITED TDS DEDUCTED TDS DEPOSITED STATUS',
    '1 Q1 (Apr-Jun) 30/06/2025 4,50,000 38,700 38,700 Active',
    '2 Q2 (Jul-Sep) 30/09/2025 4,50,000 38,700 38,700 Active',
    '3 Q3 (Oct-Dec) 31/12/2025 4,50,000 38,700 38,700 Active',
    '4 Q4 (Jan-Mar) 31/03/2026 4,50,000 38,700 38,700 Active',
    '2 TDS-194A Interest other than "Interest on securities" SAMPLE BANK LIMITED (MUMS99999A) 1 40,000',
    '1 Q4 (Jan-Mar) 31/03/2026 40,000 4,000 4,000 Active',
    '3 TDS-194 Dividend EXAMPLE INDUSTRIES LIMITED (DELE11111B) 2 3,000',
    '1 Q2 (Jul-Sep) 15/08/2025 1,800 0 0 Active',
    '2 Q4 (Jan-Mar) 10/02/2026 1,200 0 0 Active',
    'Part B2 - Information relating to Specified Financial Transactions (SFT)',
    '1 SFT-016(SB) Interest income (Savings bank) SAMPLE BANK LIMITED (AAACS0000S.AB001) 1 12,000',
    '2 SFT-016(TD) Interest income (Time deposit) SAMPLE BANK LIMITED (AAACS0000S.AB001) 1 40,000',
    '3 SFT-015 Dividend income EXAMPLE INDUSTRIES LIMITED (AAACE1111E.AZ001) 2 5,000',
    '4 SFT-018 Sale of securities and units of mutual fund SAMPLE BROKING LIMITED (AAACB2222B.AB002) 12 2,40,000',
    'Part B7 - Other Information',
    '1 TDS-194J Fees for professional or technical services SAMPLE CLIENT LLP (DELS22222C) 1 0',
]


# New-format AIS (Form 168, Income-tax Act 2025): every TDS is section 393, so the
# description says what the income is. Layout follows a real Tax Year 2026-27 AIS;
# all names and amounts here are fictitious.
AIS_TY = [
    'Annual Information Statement (AIS - Form 168) Tax Year (T.Y.) 2026-27',
    'Part A - General Information',
    'ABCDE1234F XXXX XXXX 1234 SAMPLE TAXPAYER',
    '------ Annual Information Statement (Part B) ------',
    '(All amount values are in INR)',
    'Part B1-Information relating to tax deducted or collected at source',
    'Dividend',
    'SR. NO. INFORMATION CODE INFORMATION DESCRIPTION INFORMATION SOURCE COUNT AMOUNT',
    '1 TDS-393(1)[Table: S.No. 7] Dividend received (Section 393(1) [Table: S.No. 7]) EXAMPLE MOTORS LIMITED (CHEE11111A) 1 142',
    'SR. NO. QUARTER DATE OF PAYMENT/CREDIT AMOUNT PAID/CREDITED TDS DEDUCTED TDS DEPOSITED STATUS',
    '1 Q1(Apr-Jun) 03/06/2026 142 0 0 Active',
    'SR. NO. INFORMATION CODE INFORMATION DESCRIPTION INFORMATION SOURCE COUNT AMOUNT',
    '2 TDS-393(1)[Table: S.No. 7] Dividend received (Section 393(1) [Table: S.No. 7]) SAMPLE ENERGY LIMITED (MUME22222B) 1 25',
    'SR. NO. QUARTER DATE OF PAYMENT/CREDIT AMOUNT PAID/CREDITED TDS DEDUCTED TDS DEPOSITED STATUS',
    '1 Q1(Apr-Jun) 20/05/2026 25 0 0 Active',
    '2 Q1(Apr-Jun) 20/05/2026 25 0 0 Inactive',
    'Interest',
    'SR. NO. INFORMATION CODE INFORMATION DESCRIPTION INFORMATION SOURCE COUNT AMOUNT',
    '3 TDS-393(1)[Table: S.No. 5] Interest other than interest on securities (Section 393(1) [Table: S.No. 5]) SAMPLE BANK LIMITED (MUMS99999A) 1 60,000',
    'SR. NO. QUARTER DATE OF PAYMENT/CREDIT AMOUNT PAID/CREDITED TDS DEDUCTED TDS DEPOSITED STATUS',
    '1 Q2(Jul-Sep) 30/09/2026 60,000 6,000 6,000 Active',
    'Part B2-Information relating to specified financial transaction (SFT)',
    'Sale of securities and units of mutual fund',
    'SR. NO. INFORMATION CODE INFORMATION DESCRIPTION INFORMATION SOURCE COUNT AMOUNT',
    '1 SFT-2518-EMF(M) Sale of unit of equity oriented mutual fund (RTA) SAMPLE RTA LIMITED (AAACR3333R) 15 74,973.00',
    'Purchase of securities and units of mutual funds',
    '2 SFT-2518(Pur) Purchase of mutual funds (SFT - 2518) SAMPLE RTA LIMITED (AAACR3333R) 2 24,999',
    'Part B3-Information relating to payment of taxes',
    'SR. NO. FINANCIAL MAJOR HEAD MINOR HEAD TAX (A) SURCHARGE (B) EDUCATION OTHERS (D) TOTAL (A+B+C BSR CODE DATE OF CHALLAN',
    '1 2025-26 Income Tax Self 150 0 0 0 150 0510002 13/07/2026 64280',
    '2 2026-27 Income Tax Advance 10,000 0 0 0 10,000 0510002 15/09/2026 11111',
    'Part B4-Information relating to demand and refund',
]


def pdf(lines, password=None):
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, encrypt=password)
    y = 800
    for line in lines:
        if y < 50:
            c.showPage(); y = 800
        c.setFont('Helvetica', 8)
        c.drawString(36, y, line)
        y -= 14
    c.save()
    return buf.getvalue()


def main():
    out = ROOT / 'examples'
    (out / 'form16-sample.pdf').write_bytes(pdf(FORM16))
    (out / 'ais-sample.pdf').write_bytes(pdf(AIS))
    (out / 'ais-locked-sample.pdf').write_bytes(pdf(AIS, 'abcde1234f01011990'))   # made-up PAN + date of birth
    print('Wrote examples/form16-sample.pdf, ais-sample.pdf and ais-locked-sample.pdf (password abcde1234f01011990)')


if __name__ == '__main__':
    main()
