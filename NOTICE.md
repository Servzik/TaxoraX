# Notices

TaxoraX
Copyright © 2026 [Servzik](https://github.com/Servzik)

TaxoraX is free software under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only), without any warranty. Servzik may also offer it under a separate commercial license.

## Government material

`itr_mapping/ay2026-27/official/` holds the ITR-1 and ITR-3 JSON schemas published by the Income Tax Department of India on its [downloads page](https://www.incometax.gov.in/iec/foportal/downloads/income-tax-returns). They belong to the department, are included unchanged for reference and testing, and are **not** covered by the TaxoraX license.

TaxoraX is an independent project. It is not affiliated with, endorsed by or approved by the Income Tax Department, the CBDT or the Government of India.

## Names

Groww, Zerodha, INDmoney, Upstox, Angel One, Lemonn, CoinSwitch, CoinDCX, WazirX, Vested, CAMS, KFintech and other names belong to their owners. They are used only to say where a report comes from.

## Libraries

Desktop setup installs these from PyPI. They are not bundled in this repository. The online version serves most of them, with their license files, alongside [Pyodide](https://github.com/pyodide/pyodide) (MPL-2.0), which runs Python in the browser. Exact files and sources are listed in [web/runtime.lock.json](web/runtime.lock.json).

| Library | License |
|---|---|
| FastAPI, Pydantic, PyYAML, pdfplumber, openpyxl, msoffcrypto-tool | MIT |
| Uvicorn, ReportLab, xlrd, HTTPX | BSD |
| cryptography | Apache-2.0 or BSD-3-Clause |
| RapidOCR, python-multipart | Apache-2.0 |
| pytest | MIT |
| Hypothesis | MPL-2.0 |
