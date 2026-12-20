# Security and privacy

## Reporting a problem

Please report security problems privately: open the **Security** tab of this repository and choose **Report a vulnerability**. Do not open a public issue for them.

**Never attach real tax documents, PAN, Aadhaar, bank details or a vault file** to an issue, a pull request or a report. Use made-up figures. The files in `examples/` are safe to use.

## How your data is protected

**Both versions**

- Saved returns are encrypted with AES-256-GCM. The key is derived from your passphrase with scrypt.
- Form 16, AIS and broker reports are read on your device. Document passwords stay in memory and are not saved.
- The vault locks after a period without activity.
- There are no analytics, and no fonts or scripts are loaded from other sites.

**Desktop**

- The server listens on `127.0.0.1` and refuses requests addressed to any other host. Each session needs its own token.
- The encrypted vault is the file `data/local.vault`. No unencrypted database is written.

**Online**

- There is no TaxoraX server. The page downloads the program, and everything runs inside your browser.
- The encrypted vault is kept in that browser's storage (IndexedDB), on that device. Nobody can read or recover it without your passphrase, including the developer.
- A content security policy blocks the page, and its background worker, from connecting to any other site.
- Every third-party file is served from the same site and must match a recorded SHA-256 fingerprint when the site is built.
- GitHub hosts the page, so like any web host it can see that your device visited. It does not receive your return.

The desktop version goes online only to install its libraries, and when a developer runs the rule-source check. Links to official pages open in your browser.

## What it cannot protect against

- Someone using your computer while the vault is unlocked, or malware on it.
- A forgotten passphrase. It cannot be recovered or reset.
- Cleared browser data, for the online version. Keep an encrypted backup.
- A change to the program itself. With the online version you get whatever is currently published, so you trust this repository each time you open it. If that matters to you, use a desktop release, which changes only when you update it.
- Files you export. Worksheets and the CA hand-off file are not encrypted.

## Supported version

Fixes go into the latest version on the `main` branch.
