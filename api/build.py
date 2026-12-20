"""A short fingerprint of the Python code, so a running server can tell it is out of date.

The web pages are served fresh from disk, but Python code is only read when the
server starts. After an update the launcher compares this fingerprint with the
running server's and restarts it, and the page shows a banner meanwhile.
"""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ('api', 'engine', 'parsers')


def code_build() -> str:
    digest = hashlib.sha256()
    files = [ROOT / 'cli.py'] + [f for folder in FOLDERS for f in sorted((ROOT / folder).glob('*.py'))]
    for f in files:
        try:
            digest.update(f.relative_to(ROOT).as_posix().encode() + b'\0' + f.read_bytes() + b'\0')
        except OSError:
            continue
    return digest.hexdigest()[:12]


if __name__ == '__main__':
    print(code_build())
