"""Build the online edition: the same app, running entirely inside the visitor's browser.

    python tools/build_web.py                 build into build/web/
    python tools/build_web.py --serve 8777    build, then serve it locally
    python tools/build_web.py --update-lock   refresh web/runtime.lock.json after changing a version

The output is plain files for any static host, such as GitHub Pages. Python runs
in the page through Pyodide. Every runtime file is served from the same site as
the app, and must match the SHA-256 recorded in web/runtime.lock.json.
"""
import argparse
import hashlib
import io
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB, OUT, CACHE = ROOT / 'web', ROOT / 'build' / 'web', ROOT / 'build' / 'web-cache'
LOCK = WEB / 'runtime.lock.json'

PYODIDE = '314.0.8'
CDN = f'https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/'
CORE = ('pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip')
BUNDLED = ('fastapi', 'pydantic', 'pyyaml', 'cryptography', 'pillow', 'charset-normalizer', 'xlrd')   # built for the browser by Pyodide
PYPI = {'pdfplumber': '0.11.10', 'pdfminer.six': '20260107', 'openpyxl': '3.1.5', 'et-xmlfile': '2.0.0',
        'reportlab': '4.5.1', 'msoffcrypto-tool': '6.1.0', 'olefile': '0.47'}                          # pure Python

# The page may talk only to its own site, so nothing on it can send a return anywhere else.
CSP = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; connect-src 'self'; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'")


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'TaxoraX build'}), timeout=120) as r:
        return r.read()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def norm(name):
    return name.lower().replace('_', '-').replace('.', '-')


def update_lock():
    """Record the exact files and fingerprints the online edition uses."""
    full = json.loads(fetch(CDN + 'pyodide-lock.json'))
    by_name = {norm(k): (k, v) for k, v in full['packages'].items()}
    files, packages, seen = [], {}, set()

    def add(name):
        key = norm(name)
        if key in seen:
            return
        seen.add(key)
        original, p = by_name[key]
        for d in p['depends']:
            add(d)
        packages[original] = {**p, 'imports': []}
        files.append({'file': p['file_name'], 'url': CDN + p['file_name'], 'sha256': p['sha256']})

    for name in BUNDLED:
        add(name)
    for name, version in PYPI.items():
        meta = json.loads(fetch(f'https://pypi.org/pypi/{name}/{version}/json'))
        wheel = next(u for u in meta['urls'] if u['filename'].endswith('-none-any.whl'))
        digest = wheel['digests']['sha256']
        packages[norm(name)] = {'name': norm(name), 'version': version, 'file_name': wheel['filename'], 'install_dir': 'site', 'sha256': digest,
                          'package_type': 'package', 'imports': [], 'depends': [], 'unvendored_tests': False}
        files.append({'file': wheel['filename'], 'url': wheel['url'], 'sha256': digest})
    for name in CORE:
        files.append({'file': name, 'url': CDN + name, 'sha256': sha(fetch(CDN + name))})
    LOCK.write_text(json.dumps({'pyodide': PYODIDE, 'files': files, 'lock': {'info': full['info'], 'packages': packages}}, indent=1) + '\n',
                    encoding='utf-8', newline='\n')
    print(f'{LOCK.relative_to(ROOT)}: {len(files)} files, {len(packages)} packages')


def runtime(target):
    lock = json.loads(LOCK.read_text(encoding='utf-8'))
    CACHE.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True)
    total = 0
    for f in lock['files']:
        cached = CACHE / f"{f['sha256'][:12]}-{f['file']}"
        data = cached.read_bytes() if cached.exists() else fetch(f['url'])
        if sha(data) != f['sha256']:
            raise SystemExit(f"{f['file']} does not match its recorded fingerprint. Nothing was built.")
        if not cached.exists():
            cached.write_bytes(data)
        (target / f['file']).write_bytes(data)
        total += len(data)
    (target / 'pyodide-lock.json').write_text(json.dumps(lock['lock']), encoding='utf-8')
    return total


def app_bundle():
    """The Python code, rules and samples, in a byte-for-byte repeatable zip."""
    files = [p for folder in ('api', 'engine', 'parsers') for p in (ROOT / folder).rglob('*.py')]
    files += [p for p in (ROOT / 'rules').rglob('*') if p.is_file() and not {'_backups', '_history'} & set(p.relative_to(ROOT).parts)]
    files += [p for p in (ROOT / 'examples').iterdir() if p.is_file()]
    files += list((ROOT / 'itr_mapping').glob('*/*.yaml')) + list((ROOT / 'itr_mapping').glob('*/*.json'))
    files += [ROOT / 'cli.py']
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(files):
            info = zipfile.ZipInfo(p.relative_to(ROOT).as_posix(), (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())
        z.writestr(zipfile.ZipInfo('bridge.py', (2026, 1, 1, 0, 0, 0)), (WEB / 'bridge.py').read_bytes())
    return buffer.getvalue()


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise SystemExit(f'Expected {count} of {old!r}, found {text.count(old)}. Update tools/build_web.py.')
    return text.replace(old, new)


def build(out=OUT, with_runtime=True):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    size = runtime(out / 'pyodide') if with_runtime else 0
    bundle = app_bundle()
    (out / 'app.zip').write_bytes(bundle)

    static = out / 'static'
    shutil.copytree(ROOT / 'ui', static, ignore=shutil.ignore_patterns('index.html'))
    for name in ('boot.js', 'engine.js', 'online.js', 'online.css'):
        shutil.copy(WEB / name, static / name)
    for p in static.glob('*.css'):
        p.write_text(p.read_text(encoding='utf-8').replace('/static/', ''), encoding='utf-8', newline='\n')
    for p in static.glob('*.js'):
        text = p.read_text(encoding='utf-8').replace('/static/', 'static/').replace('href="/"', 'href="./"')
        p.write_text(text, encoding='utf-8', newline='\n')

    # One version for everything, so a cached old script never meets a new engine.
    digest = hashlib.sha256(bundle)
    for p in sorted(static.iterdir()):
        digest.update(p.name.encode() + p.read_bytes())
    digest.update(LOCK.read_bytes())
    version = digest.hexdigest()[:12]

    page = (ROOT / 'ui' / 'index.html').read_text(encoding='utf-8')
    for name in ('style.css', 'guided.css', 'makeover.css'):
        page = replace(page, f'href="/static/{name}"', f'href="static/{name}?v={version}"')
    for name in ('app.js', 'guided.js', 'scenes.js', 'makeover.js'):
        page = replace(page, f'src="/static/{name}"', f'src="static/{name}?v={version}"')
    page = replace(page, 'href="/static/favicon.svg"', 'href="static/favicon.svg"')
    page = replace(page, '<meta charset="UTF-8">', f'<meta charset="UTF-8"><meta http-equiv="Content-Security-Policy" content="{CSP}"><meta name="referrer" content="no-referrer">')
    page = replace(page, '  <script src="static/app.js', f'  <script src="static/boot.js?v={version}" data-version="{version}" defer></script>\n  <script src="static/app.js')
    page = replace(page, '</head>', f'  <link rel="stylesheet" href="static/online.css?v={version}">\n  <script src="static/online.js?v={version}" defer></script>\n</head>')
    page = replace(page, '<p>Opening your local workspace…</p>', '<p id="boot-text">Getting TaxoraX ready in your browser…</p><div class="boot-bar"><i id="boot-bar"></i></div><p class="boot-note">The first visit downloads the tax engine. After that it opens faster.</p>')
    if '/static/' in page:
        raise SystemExit('A /static/ link was left in the page.')
    (out / 'index.html').write_text(page, encoding='utf-8', newline='\n')
    (out / '.nojekyll').write_text('', encoding='utf-8')
    for name in ('LICENSE', 'NOTICE.md'):
        shutil.copy(ROOT / name, out / name)
    print(f'Built {out} version {version}: runtime {size / 1e6:.1f} MB, app {len(bundle) / 1e6:.2f} MB')


def serve(port):
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Handler(SimpleHTTPRequestHandler):
        extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.mjs': 'text/javascript', '.js': 'text/javascript', '.wasm': 'application/wasm'}

        def translate_path(self, path):   # same sub-folder as GitHub Pages: /TaxoraX/
            return super().translate_path(path[len('/TaxoraX'):] if path.startswith('/TaxoraX') else '/missing')

        def log_message(self, *args):
            pass

    print(f'http://127.0.0.1:{port}/TaxoraX/', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), partial(Handler, directory=str(OUT))).serve_forever()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Build the online edition')
    parser.add_argument('--update-lock', action='store_true')
    parser.add_argument('--serve', type=int, metavar='PORT')
    args = parser.parse_args()
    if args.update_lock:
        update_lock()
        sys.exit()
    build()
    if args.serve:
        serve(args.serve)
