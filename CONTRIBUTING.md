# Contributing

Thanks for helping. Bug reports, corrections to tax rules and readers for more broker reports are all useful.

## The one firm rule

**Never commit or upload real tax data**: no PAN, Aadhaar, account numbers, real Form 16, AIS or broker files, and no vault. Use made-up figures, like the files in `examples/`.

## License of your contribution

TaxoraX is published under AGPL-3.0, and Servzik may also offer it under a commercial license. By opening a pull request you confirm that:

- the work is yours, or you have the right to submit it;
- it may be published under AGPL-3.0;
- Servzik may also include it in versions offered under a commercial license.

You keep the copyright in your work. If you don't agree to this, please open an issue describing the idea instead.

## Set up

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
.venv\Scripts\python cli.py run
```

On macOS or Linux, use `.venv/bin/python`.

## The online version

```powershell
.venv\Scripts\python tools\build_web.py --serve 8777
```

Then open <http://127.0.0.1:8777/TaxoraX/>. It uses the same `ui/`, `api/`, `engine/` and `rules/` as the desktop app; `web/` holds only what differs. Pushing to `main` publishes it once the tests pass.

## Changing a tax rule

1. Rates, limits and dates live in `rules/`, not in the code. Every rule needs a link to its source, ideally an official one.
2. Follow [docs/UPDATING_RULES.md](docs/UPDATING_RULES.md). Any edit to a rules pack removes its approval. That is intended: leave it unapproved in your pull request.
3. Add a test with the expected tax worked out by hand, and write the working in the test.

## Adding a broker report

1. Make a sample with invented figures (see `tools/make_broker_samples.py`).
2. A reader should refuse a layout it does not recognise. It must not guess.
3. Where the report has a summary, check it against the trade list.

## Code

- Money is always `Decimal`, never a float, and is calculated on the Python side.
- Words on screen are for someone filing for the first time. Say where a number is found and what to do next.
- All tests should pass before you open a pull request.

To check TaxoraX against your own 143(1) intimation, put a case in `tests/private/`. Git ignores that folder, so it stays on your computer. Copy the format from `tests/golden/ay2026-27/cases.json` and add `"period": "ay2026-27"`.
