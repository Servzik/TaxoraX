.PHONY: run setup test backup wipe update-rules
ifeq ($(OS),Windows_NT)
PYTHON ?= python
VENV_PY = .venv/Scripts/python.exe
else
PYTHON ?= python3
VENV_PY = .venv/bin/python
endif
setup:
	$(PYTHON) -m venv .venv
	$(VENV_PY) -m pip install -r requirements.txt
run:
	$(PYTHON) tools/bootstrap.py
test:
	$(VENV_PY) -m pytest -q
backup:
	$(VENV_PY) cli.py backup --out "$(OUT)"
wipe:
	$(VENV_PY) cli.py wipe
update-rules:
	$(VENV_PY) cli.py update-rules ay2026-27 ty2026-27 --output rules-diff.json

