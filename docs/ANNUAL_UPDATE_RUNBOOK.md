# Annual rule update runbook

No unattended update may activate tax rules. Network access is optional and user-triggered. Never send financial documents or vault contents to a source server.

## Triggers

- Union Budget (usually 1 February): identify proposals, never enact them early.
- Finance Act assent and its separate commencement dates.
- CBDT circulars, notifications and Rules amendments throughout the year.
- ITR forms, corrigenda, JSON schemas and validation rules (typically March–July).
- Cost Inflation Index notification; TDS/TCS changes; due-date extensions.
- Changes in broker, AIS/TIS and salary-certificate layouts.

## Review sequence

1. Back up the encrypted vault. Record the current Git commit, pack version and hashes. Work in a separate branch.
2. Retrieve official text from incometax.gov.in, incometaxindia.gov.in or egazette.gov.in. Save publication date, notification number, retrieval date, exact effective period and SHA-256 of original bytes. A blocked download is not a successful retrieval. Keep separate source-content and review dates.
3. Classify every item as enacted, proposed, contradicted, superseded or unresolved. Tax year, financial year, assessment year and form year must not be conflated.
4. Copy a pack to a new effective period; never modify a historic pack in place without a correction version and regression evidence. Preserve the two Act families.
5. Propose a patch to values, eligibility conditions, legal references and dates. Include source evidence for each changed rule. Amendments may change semantics, not only amounts.
6. Import/review the official section/form navigator. The current crosswalk is a partial, source-reviewed table, not a complete import.
7. Download the relevant ITR schema and validation documents; record hashes. Diff required fields, enums, schedule presence, numeric constraints and validation rules. Update `itr_mapping` and test exported worksheets. Keep mapping PROVISIONAL until this is complete.
8. Add de-identified real parser fixtures only with permission, record their year/layout and expected outputs. No generated fixture establishes support for an actual bank or broker layout.
9. Extend golden cases with a written calculation. Obtain an independent Department-calculator or CA check with the checker, date, input set and result recorded. Never label agent arithmetic as independent review.
10. Run `python cli.py update-rules ay2026-27 ty2026-27 --output rules-diff.json`. This produces a review list and runs the full suite for both packs. Resolve every failure and validate affected UI/export paths.
11. Present each sourced change for the user's approval. Do not mark a rule or pack `verified` merely because tests pass. Preserve a reviewer/date/decision/evidence entry per change. Update the approved content hash only after approval of that exact content. The loader rejects stale approvals.
12. Write a CHANGELOG section titled **what changes for me this year**, with affected profiles, income categories, action items and known gaps. Tag the release and retain the prior pack and regression fixtures.

## Activation checklist

- No unresolved rule used as an authoritative filing figure.
- Appropriate Act and income period selected; no stale due-date extension copied forward.
- All sources available or explicitly reported missing; no fabricated source hashes.
- Both regime totals reconcile; rounding, rebate exclusions and marginal relief tested.
- Foreign-source, residency, treaty, exchange-date and FA calendar-year handling reviewed separately.
- Full worksheet/schema validation complete for supported forms.
- Independent golden checks and per-change user approvals attached to the exact pack hash.

Until every check passes, the pack stays unverified. Calculations can be inspected as a draft, but no final payable or refund is shown.

