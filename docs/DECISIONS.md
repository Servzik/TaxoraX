# Design decisions

- **Local only.** Tax data never goes to a server. The desktop app listens on `127.0.0.1`, and saved returns stay in an encrypted vault.
- **Online without a server.** The online version runs the same Python code in the browser through Pyodide, so there is one tax engine, not two. The vault file is the same too, and moves between versions as a backup. A hosted database was rejected: it would hold other people's tax records.
- **Rules are data.** Rates, limits and dates live in `rules/`, one pack per year, with sources and effective dates. Old packs are kept, so an old return can always be recalculated.
- **Approval is tied to content.** A pack counts as approved only while its files are byte-for-byte what was approved. Any edit returns it to unapproved.
- **Python calculates, the browser displays.** All money uses `Decimal`.
- **Unknown is not zero.** A blank answer stays unanswered, and "I need to check" keeps a to-do open.
- **Documents propose, people confirm.** Amounts read from a file are shown with their source before they are used. Amounts from a scan start unticked.
- **Unknown layouts are refused.** A reader does not guess at a report it does not recognise.
- **Say what is not covered.** Cases the app cannot calculate are flagged instead of silently left out.
- **No upload file.** The official schema needs a software ID issued to registered vendors. TaxoraX does not have one, so it helps you fill in the portal instead.
- **Optional local AI only extracts text.** It is off by default, runs on the same computer, and never calculates tax.
