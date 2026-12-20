# Security and privacy

## Reporting a problem

Please report security problems privately: open the **Security** tab of this repository and choose **Report a vulnerability**. Do not open a public issue for them.

**Never attach real tax documents, PAN, Aadhaar, bank details or a vault file** to an issue, a pull request or a report. Use made-up figures. The files in `examples/` are safe to use.

## How your data is protected

- The server listens on `127.0.0.1` and refuses requests addressed to any other host. Each session needs its own token.
- Saved returns are stored in `data/local.vault`, encrypted with AES-256-GCM. The key is derived from your passphrase with scrypt. No unencrypted database is written.
- The vault locks after a period without activity.
- Form 16, AIS and broker reports are read on your computer, including scanned ones. Document passwords stay in memory and are not saved.
- There are no analytics, and no fonts or scripts are loaded from other sites.

TaxoraX goes online only to install its libraries, and when a developer runs the rule-source check. Links to official pages open in your browser.

## What it cannot protect against

- Someone using your computer while the vault is unlocked, or malware on it.
- A forgotten passphrase. It cannot be recovered or reset.
- Files you export. Worksheets and the CA hand-off file are not encrypted.

## Supported version

Fixes go into the latest version on the `main` branch.
