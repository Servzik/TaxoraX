"""Write sample broker reports with made-up figures, in the same layout as real FY 2025-26 reports.

    .venv\\Scripts\\python tools\\make_broker_samples.py

Creates examples/groww-sample.xlsx, lemonn-sample.xlsx, indmoney-sample.xlsx and
examples/coinswitch-sample.xlsx. No real person's data is used.
"""
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

OUT = Path(__file__).resolve().parents[1] / 'examples'


def put(ws, row, *cells, start=1):
    for i, v in enumerate(cells):
        if v is not None:
            ws.cell(row=row, column=start + i, value=v)


def groww(path):
    wb = Workbook(); ws = wb.active; ws.title = 'Sheet1'
    put(ws, 1, 'Name', 'Sample Investor'); put(ws, 2, 'Unique Client Code', 1234567890)
    put(ws, 4, 'Capital Gains Statement for stocks from 01-04-2025 To 31-03-2026')
    put(ws, 6, 'Summary'); put(ws, 8, 'Charges')
    for r, (k, v) in enumerate([('Brokerage', 820.5), ('STT', 610.0), ('Total GST', 190.4), ('Total', 1620.9)], 9):
        put(ws, r, k, v)
    put(ws, 14, 'Realised P&L'); put(ws, 15, 'Intraday P&L', 412.35); put(ws, 16, 'Short Term P&L', 18250.4); put(ws, 17, 'Long Term P&L', -5120.75)
    put(ws, 19, 'Turnover'); put(ws, 20, 'Intraday', 2310.5)
    put(ws, 22, 'Others'); put(ws, 23, 'Dividends', 1840.0); put(ws, 24, 'Buyback P&L', 0.0)
    put(ws, 26, 'Realised trades'); put(ws, 27, 'Intraday trades')
    put(ws, 28, 'Stock name', 'ISIN', 'Quantity', 'Buy date', 'Buy price', 'Buy value', 'Sell date', 'Sell price', 'Sell value', 'Realised P&L')
    put(ws, 29, 'SAMPLE LTD', 'INE000A01010', 10, '02-05-2025', 100, 1000, '02-05-2025', 141.235, 1412.35, 412.35)
    put(ws, 31, 'Short Term trades')
    put(ws, 32, 'Stock name', 'ISIN', 'Quantity', 'Buy date', 'Buy price', 'Buy value', 'Sell date', 'Sell price', 'Sell value', 'Realised P&L')
    put(ws, 33, 'SAMPLE TWO LTD', 'INE000B01010', 50, '01-06-2025', 400, 20000, '10-11-2025', 765.008, 38250.4, 18250.4)
    put(ws, 35, 'Long Term trades')
    put(ws, 36, 'Stock name', 'ISIN', 'Quantity', 'Buy date', 'Buy price', 'Buy value', 'Sell date', 'Sell price', 'Sell value', 'Realised P&L')
    put(ws, 37, 'SAMPLE THREE LTD', 'INE000C01010', 25, '01-02-2024', 600, 15000, '20-01-2026', 395.17, 9879.25, -5120.75)
    put(ws, 40, 'Disclaimer:')
    put(ws, 41, 'Sample file with made-up figures, in the layout of Groww Invest Tech Private Limited (Groww) reports.')
    wb.save(path)


def lemonn(path):
    wb = Workbook(); ws = wb.active; ws.title = 'Sheet1'
    put(ws, 1, 'Name', 'SAMPLE INVESTOR'); put(ws, 2, 'Unique Client Code', 'CS00000000')
    put(ws, 4, 'Tax Statement for stocks for financial year 2026')
    put(ws, 6, 'Charges:'); put(ws, 7, 'STT', 120); put(ws, 8, 'STAMP DUTY', 12); put(ws, 9, 'Total', 132)
    put(ws, 11, 'Realized P&L'); put(ws, 12, 'Intraday P&L', 0); put(ws, 13, 'Short Term P&L', 1200.5); put(ws, 14, 'Long Term P&L', -3000)
    put(ws, 16, 'Realized P&L'); put(ws, 18, 'Intraday')
    put(ws, 19, 'Stock Name', 'ISIN', 'Quantity', 'Buy Date', 'Buy Price', 'Buy Value', 'Sell Date', 'Sell Price', 'Sell Value', 'Realised P&L')
    put(ws, 21, 'Short Term Trades')
    put(ws, 22, 'Stock Name', 'ISIN', 'Quantity', 'Buy Date', 'Buy Price', 'Buy Value', 'Sell Date', 'Sell Price', 'Sell Value', 'Realised P&L')
    put(ws, 23, 'SAMPLE FOUR LTD', 'INE000D01010', 10, '13/11/2024', 500, 5000, '25/06/2025', 620.05, 6200.5, 1200.5)
    put(ws, 25, 'Long Term Trades')
    put(ws, 26, 'Stock Name', 'ISIN', 'Quantity', 'Buy Date', 'Buy Price', 'Buy Value', 'Sell Date', 'Sell Price', 'Sell Value', 'Realised P&L')
    put(ws, 27, 'SAMPLE FIVE LTD', 'INE000E01010', 20, '18/10/2024', 1000, 20000, '08/12/2025', 850, 17000, -3000)
    put(ws, 30, 'Disclaimer'); put(ws, 31, 'Sample file with made-up figures, in the layout of Nu Investors Private Limited (Lemonn) reports.')
    wb.save(path)


def zerodha(path):
    """Documented Zerodha Tax P&L layout (section titles + trade tables); made-up figures."""
    wb = Workbook(); ws = wb.active; ws.title = 'Tradewise Exits from 2025-04-01'
    put(ws, 1, 'Client ID', 'XX0000'); put(ws, 2, 'Client Name', 'SAMPLE INVESTOR'); put(ws, 3, 'PAN', 'ABCDE1234F')
    head = ['Symbol', 'ISIN', 'Entry Date', 'Exit Date', 'Quantity', 'Buy Value', 'Sell Value', 'Profit', 'Period of Holding', 'STT']
    r = 5
    for title, trades in (('Equity - Intraday', [('SAMPLEA', 'INE000A01010', '2025-05-02', '2025-05-02', 10, 1000, 1150, 150, 0, 1),
                                                 ('SAMPLEB', 'INE000B01010', '2025-06-03', '2025-06-03', 5, 2000, 1940, -60, 0, 1),
                                                 ('SAMPLEA', 'INE000A01010', '2025-07-04', '2025-07-04', 10, 1100, 1080, -20, 0, 1)]),
                          ('Equity - Short Term', [('SAMPLEC', 'INE000C01010', '2025-01-10', '2025-09-10', 20, 20000, 23500, 3500, 243, 24)]),
                          ('Equity - Long Term', [('SAMPLED', 'INE000D01010', '2023-01-10', '2025-11-10', 30, 30000, 41000, 11000, 1035, 41)])):
        put(ws, r, title); r += 1; put(ws, r, *head); r += 1
        for t_ in trades:
            put(ws, r, *t_); r += 1
        r += 1
    fo = wb.create_sheet('F&O')
    put(fo, 1, 'F&O'); put(fo, 2, 'Symbol', 'Entry Date', 'Exit Date', 'Quantity', 'Buy Value', 'Sell Value', 'Profit')
    for i, t_ in enumerate([('NIFTY25JUNFUT', '2025-06-02', '2025-06-20', 75, 1700000, 1712000, 12000),
                            ('NIFTY25JUL24000CE', '2025-07-01', '2025-07-10', 75, 15000, 9000, -6000),
                            ('NIFTY25JUNFUT', '2025-06-21', '2025-06-25', 75, 1715000, 1711000, -4000)], 3):
        put(fo, i, *t_)
    dv = wb.create_sheet('Equity Dividends')
    put(dv, 1, 'Equity Dividends from 2025-04-01 to 2026-03-31'); put(dv, 2, 'Symbol', 'ISIN', 'Ex-Date', 'Quantity', 'Dividend Per Share', 'Net Dividend Amount')
    put(dv, 3, 'SAMPLEC', 'INE000C01010', '2025-08-01', 20, 5, 100); put(dv, 4, 'SAMPLED', 'INE000D01010', '2025-09-01', 30, 4, 120)
    put(dv, 5, 'Total Dividend Amount', None, None, None, None, 220)
    wb.save(path)


def indmoney(path):
    wb = Workbook(); first = wb.active; wb.remove(first)

    def head(ws, col=1):
        put(ws, 4, 'Client Name:', 'SAMPLE INVESTOR', start=col); put(ws, 5, 'Client PAN:', 'ABCDE1234F', start=col)
        put(ws, 6, 'Financial Year:', '2025-26', start=col)
        put(ws, 8, 'Report Scope and Portfolio Coverage', start=col)
        put(ws, 10, 'Asset Class', 'Account Coverage Scope', 'Data Current As Of', 'Action Required', start=col)
        put(ws, 11, 'Mutual Funds', 'All Brokers', '31/03/2026', 'None', start=col)
        put(ws, 12, 'Indian Stocks', 'INDmoney Only', '31/03/2026', 'None', start=col)
        put(ws, 13, 'US Stocks', 'INDmoney Only', '31/03/2026', 'None', start=col)

    lt = wb.create_sheet('LTCG'); head(lt)
    put(lt, 16, 'Long Term Capital Gains Summary')
    put(lt, 18, 'Asset Category', 'Sell Value\n(a)', 'Buy Value\n(b)', 'Expense\n(c)', 'Disallowed Losses (u/s 94(8))\n(d)', 'Taxable Gains/Losses\n(a -b -c + d)', 'ITR Sections')
    put(lt, 19, 'Equity', 90000, 60000, 100, 0, 29900, 'Schedule CG u/s LTCG - 112A')
    put(lt, 20, 'Non-Equity (Listed)', 0, 0, 0, 0, 0, 'Schedule CG u/s LTCG -112 (listed)')
    put(lt, 21, 'Non-Equity (Others)', 50000, 41000, 20, 0, 8980, 'Schedule CG u/s LTCG - Others')
    put(lt, 22, 'Total', 140000, 101000, 120, 0, 38880)
    put(lt, 25, 'Asset - Wise Break - Up'); put(lt, 27, 'Asset Category', 'Taxable Gains/Losses')
    for r, (k, v) in enumerate([('Equity', None), ('- Indian Stocks', 21900), ('- ETFs', 0), ('- Mutual Funds', 8000), ('Non-Equity (Listed)', None),
                                ('- ETFs', 0), ('Non-Equity (Others)', None), ('- US Stocks', 8980), ('- Mutual Funds', 0), ('Total', 38880)], 28):
        put(lt, r, k, v)
    put(lt, 40, 'Quaterly Break - Up')

    st = wb.create_sheet('STCG'); head(st, 2)
    put(st, 16, 'Short Term Capital Gains Summary', start=2)
    put(st, 18, 'Asset Category', 'Sell Value\n(a)', 'Buy Value\n(b)', 'Expense\n(c)', 'Disallowed Losses (u/s 94(8))\n(d)', 'Taxable Gains/Losses\n(a -b -c + d)', 'ITR Sections', start=2)
    put(st, 19, 'Equity', 30000, 33000, 50, 0, -3050, 'Schedule CG u/s STCG - 111A', start=2)
    put(st, 20, 'Non - Equity', 25000, 20000, 40, 0, 6460, 'Schedule CG u/s STCG - Other', start=2)
    put(st, 21, 'Total', 55000, 53000, 90, 0, 3410, start=2)
    put(st, 24, 'Asset - Wise Break - Up', start=2); put(st, 26, 'Asset Category', 'Taxable Gains/Losses', start=2)
    for r, (k, v) in enumerate([('Equity', None), ('- Indian Stocks', -3050), ('- ETFs', 0), ('- Mutual Funds', 0), ('Non - Equity', None),
                                ('- US Stocks', 4960), ('- ETFs', 0), ('- Mutual Funds', 1500), ('- Rights Entitlements', 0), ('Total', 3410)], 27):
        put(st, r, k, v, start=2)
    put(st, 39, 'Quaterly Break - Up', start=2)

    dv = wb.create_sheet('Dividend'); put(dv, 6, 'Financial Year:', '2025-26'); put(dv, 9, 'Dividend Summary')
    put(dv, 11, 'Particulars', 'Amount (₹)', 'ITR Section')
    for r, (k, v) in enumerate([('Indian Stocks', 1200), ('US Stocks', 3000.5), ('Mutual Funds', 300), ('Buybacks', 0), ('Total', 4500.5)], 12):
        put(dv, r, k, v)
    it = wb.create_sheet('Intraday'); put(it, 8, 'Intraday Summary'); put(it, 10, 'Particulars', 'Amount')
    put(it, 11, 'Gross Gains/Losses (a)', 0); put(it, 12, 'Total Expense (b)', 0); put(it, 13, 'Taxable Gains/Losses (a - b)', 0)
    fo = wb.create_sheet('F&O'); put(fo, 9, 'F&O Summary')
    put(fo, 11, 'Asset', 'Gross Gains/Losses (a)', 'Expense (b)', 'Taxable Gains/Losses (a-b)', 'Turnover')
    put(fo, 12, 'Options', 0, 0, 0, 0); put(fo, 13, 'Futures', 0, 0, 0, 0); put(fo, 14, 'Total', 0, 0, 0, 0)
    fsi = wb.create_sheet('Schedule FSI'); put(fsi, 8, 'Schedule FSI (Foreign Sourced Income)')
    put(fsi, 12, 'Sl. No.', 'Country Code', 'Tax Identification Number', 'Sl. No.', 'Head of Income', 'Income (INR)', 'Tax paid outside India (INR)', 'Tax payable in India (INR)', 'Tax relief')
    put(fsi, 13, None, None, None, None, '(a)', '(b)', '(c)', '(d)', '(e)')
    put(fsi, 14, 1, '002\nUnited States of America', 'TIN', 'iv', 'Other Sources', 3001, 750, '*', 'Lower of (c) or (d)')
    put(fsi, 15, 'Total', None, None, None, None, 3001, 750)
    fa = wb.create_sheet('Schedule FA'); put(fa, 6, 'Report as on Date:', '31st December, 2025'); put(fa, 8, 'Schedule FA (Foreign Assets)')
    put(fa, 10, 'A2. Details of Foreign Custodial Accounts held')
    put(fa, 12, 'Country Name', 'Country Code', 'Name of financial institution', 'Address of financial institution', 'ZIP Code', 'Account Number', 'Status', 'Account Opening date', 'Peak Balance During the Period', 'Closing Balance', 'Gross amount paid/credited')
    put(fa, 14, 'United States of America', '002', 'Sample Custodian LLC', 'Sample address', '00000', '000111', 'Beneficial owner', '2023-05-10', 52000, 18000, '-')
    put(fa, 16, 'A3. Details of Foreign Equity and Debt Interest')
    put(fa, 18, 'Country Name', 'Country Code', 'Name of the entity', 'Address of the entity', 'ZIP Code', 'Nature of entity', 'Date of acquiring interest', 'Initial value of investment', 'Peak value of investment', 'Closing Balance', 'Total gross amount paid/credited', 'Total gross proceeds from sale', 'Broker Name')
    put(fa, 19, 'United States of America', '002', 'Sample Corp A', 'USA', '99999', 'Company', datetime(2023, 6, 1), 20000, 31000, 28000, 400, 0, 'Sample')
    put(fa, 20, 'United States of America', '002', 'Sample Corp B', 'USA', '99999', 'Company', datetime(2024, 2, 15), 15000, 16000, 0, 0, 19960, 'Sample')
    wb.save(path)


def coinswitch(path):
    wb = Workbook(); rep = wb.active; rep.title = 'Report'
    put(rep, 1, 'Trade Report Summary', start=2); put(rep, 5, 'Period:', '01-Apr-2025 - 31-Mar-2026', start=2)
    put(rep, 6, 'Financial Year:', '2025-2026', start=2)
    put(rep, 14, 'Summary Contracts - Future', start=2); put(rep, 15, 'Total Value Traded:', 0, start=2); put(rep, 16, 'Profit from Trade:', 0, start=2)
    put(rep, 18, 'Summary Contracts - Options', start=2); put(rep, 19, 'Total Value Traded:', 0, start=2); put(rep, 20, 'Profit from Trade:', 0, start=2)
    v = wb.create_sheet('Schedule VDA')
    put(v, 2, 'Statement Name:', 'Schedule VDA', start=2); put(v, 4, 'Period:', '01-Apr-2025 - 31-Mar-2026', start=2); put(v, 5, 'Financial Year:', '2025-2026', start=2)
    put(v, 8, 'Symbol', 'S. No', 'Date of Acquisition', 'Date of Transfer', 'Head under which income to be taxed', 'Cost of Acquisition', 'Consideration Received',
        'Income from transfer of Virtual Digital Asset', 'TDS Deducted for the Transfer under Income Tax', 'Fees Charged', start=2)
    put(v, 9, 1, 2, 3, 4, 5, 6, 7, '8 (6-7)', 9, 10, start=2)
    put(v, 10, 'btc', 1, '2025-01-02 10:00:00', '2025-06-01 10:00:00', 'Capital Gain', 40000, 46000, 6000, 460, 300, start=2)
    put(v, 11, 'eth', 2, '2025-02-02 10:00:00', '2025-07-01 10:00:00', 'Capital Gain', 20000, 18000, -2000, 180, 150, start=2)
    wb.create_sheet('Boost')
    wb.save(path)


if __name__ == '__main__':
    groww(OUT / 'groww-sample.xlsx'); lemonn(OUT / 'lemonn-sample.xlsx'); zerodha(OUT / 'zerodha-sample.xlsx'); indmoney(OUT / 'indmoney-sample.xlsx'); coinswitch(OUT / 'coinswitch-sample.xlsx')
    print('wrote sample broker reports to', OUT)
