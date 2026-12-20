# Keeping the tax rules up to date

Tax rules live in `rules/` as plain JSON files, one pack per year (`rules/ita1961/ay2026-27/`). The engine reads them on every calculation, so an update takes effect immediately.

## When the government changes something during the year

Typical examples: CBDT extends a due date, a corrigendum fixes a limit, or a Finance Act amendment changes a rate.

**In the app:** open **Tax rules & updates** at the bottom of any screen.

- **Due-date extension:** pick the date, type the new date, a one-line description and the link to the circular. Then select **Preview this change**.
- **Anything else:** load an update file (below).

The preview shows:
- each rule's current and new value;
- whether the link is an official government site;
- how many of the test cases change their tax. A due-date change should change none; a slab change should.

**Apply this update** then:
- writes the new values, marked `unverified`;
- raises the pack version;
- keeps a full backup in `rules/_backups/`;
- logs the change in `rules/_history/`;
- recalculates your return.

**Undo** (inside Update history) restores the backup.

**From the command line:**

```powershell
.venv\Scripts\python cli.py rules-update preview my-update.json
.venv\Scripts\python cli.py rules-update apply my-update.json
.venv\Scripts\python cli.py rules-update undo ay2026-27
.venv\Scripts\python cli.py rules-update history ay2026-27
```

## Update file format

```json
{
  "format": "itr-local-rules-update/1",
  "pack": "ay2026-27",
  "title": "CBDT Circular 12/2026: ITR-3 due date extended",
  "published": "2026-08-20",
  "source_url": "https://incometaxindia.gov.in/...",
  "changes": {
    "business_due": { "value": "2026-09-15", "note": "Circular 12/2026 para 2" },
    "standard_new": { "value": "75000" }
  }
}
```

- Rule ids are listed under **All current rule values** in the dialog, and in the JSON files.
- A new value must have the same shape as the old one:
  - numbers as text (`"75000"`, `"0.04"`);
  - dates as `YYYY-MM-DD`;
  - slab tables as `[["400000","0"], ..., [null,"0.30"]]`.
- Unknown rule ids, wrong formats, negative amounts and no-op changes are rejected.
- `source_url` must be `https://`. Non-government sites are allowed but flagged.

See `rules/updates/EXAMPLE-due-date-extension.json`. It is only an example: don't apply it as it stands.

## A new tax year

Each year is a rules pack folder: `rules/<Act>/<period>/`. The app finds packs automatically, and every year-specific label comes from the period id:
- dates and the FY / AY or tax-year wording;
- the Schedule FA calendar year;
- portal menu names;
- section numbers under the 2025 Act.

Period ids:
- `ay2026-27` is an assessment year under the 1961 Act: income from 1 Apr 2025 to 31 Mar 2026.
- `ty2026-27` is a tax year under the Income-tax Act 2025, which applies from 1 April 2026: income from 1 Apr 2026 to 31 Mar 2027.
- Later years continue as `ty2027-28`, `ty2028-29`, and so on.

To start a year:

```powershell
.venv\Scripts\python cli.py rules-new-year ty2026-27 ty2027-28
```

This command:
- copies the pack;
- moves the income period, the statutory due dates and the Schedule FA year forward;
- leaves every rate, slab and limit as it was, marking every rule `unverified`;
- copies the golden test cases with a note to re-derive them.

The new year appears straight away under **Start my return → Which year's income?**. Then:

1. Write an update file with the Finance Act changes (slabs, rebate, limits, rates) and preview it. Check the golden-case effect, then apply.
2. Re-derive the expected values in `tests/golden/<period>/cases.json` and run the tests.
3. When the department publishes that year's ITR forms, check the schedule names used in **File it → What to type on the portal**.
4. Follow `docs/ANNUAL_UPDATE_RUNBOOK.md` for the full review.

A change that needs a new kind of rule, rather than a new value, needs a code change.

## Always

- Check every change against the official notification or Act text. A passing test only proves the arithmetic is unchanged.
- Updated rules stay marked `unverified` until they have been reviewed.
