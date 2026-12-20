<div align="center">

# TaxoraX

**File your own Indian income-tax return. Plain questions in, portal-ready numbers out, and nothing leaves your device.**

### [Open TaxoraX in your browser →](https://servzik.github.io/TaxoraX/)

or [download the desktop version](https://github.com/Servzik/TaxoraX/releases/latest)

Developed by [Servzik](https://github.com/Servzik)

[![Tests](https://github.com/Servzik/TaxoraX/actions/workflows/tests.yml/badge.svg)](https://github.com/Servzik/TaxoraX/actions/workflows/tests.yml)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-256b5b.svg)](LICENSE)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-256b5b.svg)

![TaxoraX home screen](docs/images/home.jpg)

</div>

TaxoraX asks about your income in everyday language, reads your Form 16, AIS and broker reports, works out the tax under both regimes, and shows exactly what to type on the Income Tax portal.

It runs on your own device, either in your browser or as a desktop app. There is no account, no cloud and no tracking.

> **Please read:** TaxoraX is a free helper, not a tax adviser, and it is not connected to or approved by the Income Tax Department. No tax professional has reviewed its rules. Check its figures against the portal before you file, and ask a chartered accountant about anything unusual.

## Get started

### Online

Open **<https://servzik.github.io/TaxoraX/>**. There is nothing to install. The first visit downloads about 30 MB, so use Wi-Fi if you can.

The page brings the whole tax engine into your browser and works there. Your return and documents are **never uploaded**.

### Online or desktop?

| | Online | Desktop |
|---|---|---|
| Install | Nothing | Python 3.12 or newer |
| Where your returns are kept | In that browser, on that device, encrypted | In a file on your computer, encrypted |
| **You lose them if** | You clear browsing data. Safari can also delete them after 7 days without a visit | You delete the folder |
| Scanned (photo) PDFs | No | Yes |
| Works without internet | No | Yes, after setup |

With either one, download an **Encrypted backup** and keep it somewhere safe. A backup from one opens in the other.

### Desktop

**You need** [Python 3.12 or newer](https://www.python.org/downloads/). On Windows, tick **Add python.exe to PATH** while installing.

**Windows**

1. Download the ZIP from the [latest release](https://github.com/Servzik/TaxoraX/releases/latest) and unzip it.
2. Double-click **`Start TaxoraX.cmd`**. If Windows shows a blue "protected your PC" box, choose **More info → Run anyway**.
3. The first start installs what it needs, which takes a few minutes. TaxoraX then opens in your browser.

Keep the black window open while you use it. Close it to stop TaxoraX.

**macOS and Linux**

```bash
git clone https://github.com/Servzik/TaxoraX.git
cd TaxoraX
python3 tools/bootstrap.py
```

Then open <http://127.0.0.1:8765>.

The desktop version needs the internet only for the first setup. After that it works offline.

## How it works

| | |
|---|---|
| **1. Your details** | One kind of income at a time. Every amount has **Where do I find this?**, with steps for Groww, Zerodha, INDmoney, Upstox, Angel One, CAMS / KFintech, crypto exchanges, AIS and Form 26AS. |
| **2. Your estimate** | What you owe or get back, old vs new regime, a line-by-line working, what is left to do, and ways to save tax. |
| **3. File it** | Every value in the order the portal asks for it, with copy buttons, and a checklist through to e-verification. |

![The tax estimate](docs/images/estimate.jpg)

![Fill the portal](docs/images/file-it.jpg)

## What it covers

**Forms:** ITR-1, ITR-2, ITR-3 and ITR-4 for individuals, and updated returns (ITR-U).

**Income**
- Salary and pension, HRA, arrears relief (section 89), family pension
- Freelance and professional work (44ADA or actual profit), small business (44AD), goods vehicles (44AE)
- Rent and home loans
- Shares, mutual funds, property and gold, with grandfathering, indexation and sections 54, 54F and 54EC
- Foreign shares and dividends, foreign-tax credit and Schedule FA
- Crypto, intraday and F&O, including losses
- Interest, dividends, winnings and agricultural income

**Reads these files on your computer**
- Form 16 and AIS PDFs, including password-protected and scanned ones
- Tax reports from Groww, INDmoney, Lemonn, CoinSwitch and Zerodha

**Also:** advance-tax planner, Schedule AL, tax-audit check with a hand-off file for your CA, and residency tests for NRI and RNOR.

### Years

| Year | Status |
|---|---|
| **FY 2025–26 (AY 2026–27)** | Supported. Rules approved by the developer. |
| **Tax year 2026–27** (Income-tax Act 2025) | **Provisional.** Estimates only: the rules are not approved yet. |

### Known limits

- It does not file for you or create an upload file. That needs a software ID issued by the department, so you type the values into the portal.
- Lower tax-treaty (DTAA) rates for non-residents are not applied.
- ITR-U interest is an estimate when an earlier return exists.
- The Zerodha reader follows Zerodha's published layout and has not been tried on a real file.
- HUFs, firms and companies are not supported.

## Your privacy

- Returns are encrypted with AES-256-GCM, using a key made from your passphrase. The desktop version keeps them in `data/local.vault`. The online version keeps the same encrypted file in your browser's storage.
- The online page is blocked from connecting to any site but its own, so it can't send your details elsewhere in the background.
- **If you forget the passphrase, nobody can recover the file.** Keep a copy from **My returns → Encrypted backup**.
- The desktop version only answers to your own computer (`127.0.0.1`).
- Document passwords are used once and never saved.
- Exported worksheets are normal, readable files. Store them carefully.

More in [SECURITY.md](SECURITY.md).

## How the numbers are checked

The test suite includes results from the department's own calculator, hand-worked cases and randomly generated returns. One real ITR-3 was also matched to its 143(1) intimation, to the rupee. [docs/VERIFICATION.md](docs/VERIFICATION.md) lists what has been checked independently and what has not.

## For developers

```powershell
.venv\Scripts\python -m pytest -q
```

| Folder | What it holds |
|---|---|
| `engine/` | Tax calculation and planning, using exact decimals |
| `rules/` | Rates, limits and dates for each year, each with its source |
| `parsers/` | Form 16, AIS and broker-report readers |
| `api/` | Local FastAPI server and the encrypted vault |
| `ui/` | The interface: plain JavaScript and CSS, no build step |
| `web/` | What the online version adds. `tools/build_web.py` builds it |
| `tests/` | Automated tests |

- [User guide](docs/MANUAL_GUIDE.md)
- [Updating tax rules and adding a year](docs/UPDATING_RULES.md)
- [Design decisions](docs/DECISIONS.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

## License and credits

Copyright © 2026 **[Servzik](https://github.com/Servzik)**, who created and develops TaxoraX.

It is free software under the [GNU Affero General Public License v3.0](LICENSE). In short:

- Anyone may use, change and share it, including at work.
- If you share it, or run a changed version that other people use over a network, you must give them your source code under the same license and keep the credit to Servzik.
- It comes with no warranty.

**Want to use it in a closed-source product?** That needs a separate commercial license. Ask [Servzik](https://github.com/Servzik) by opening an issue, without confidential details.

The ITR schemas in `itr_mapping/` belong to the Income Tax Department and are not covered by that license. See [NOTICE.md](NOTICE.md).
