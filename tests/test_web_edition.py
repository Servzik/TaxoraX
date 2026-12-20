"""Online edition: the in-page bridge answers like the server, and the built page keeps its promises."""
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# The bridge replaces thread helpers for the whole process, so it runs in its own Python.
SCRIPT = r"""
import asyncio, json, sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[1] + '/web']
source = Path(sys.argv[1], 'web', 'bridge.py').read_text(encoding='utf-8').replace("'/vault/local.vault'", repr(sys.argv[2]))
import types
bridge = types.ModuleType('bridge'); exec(compile(source, 'bridge.py', 'exec'), bridge.__dict__)

async def main():
    out = {}
    await bridge.start()
    async def call(method, path, body=None, raw=None, **headers):
        data = raw if raw is not None else b'' if body is None else json.dumps(body).encode()
        h = [(k.replace('_', '-'), v) for k, v in headers.items()] + [('X-ITR-Token', out.get('token', ''))]
        if body is not None: h.append(('Content-Type', 'application/json'))
        path, _, query = path.partition('?')
        status, response_headers, content = await bridge.handle(method, path, query, h, data)
        return status, dict(response_headers), content
    s = json.loads((await call('GET', '/api/session'))[2]); out['token'] = s['token']; out['exists_first'] = s['exists']
    out['no_change'] = bridge.vault_change() is None
    out['create'] = (await call('POST', '/api/unlock', {'passphrase': 'made-up-pass-1', 'create': True}))[0]
    first, again = bridge.vault_change(), bridge.vault_change()
    out['change_new_then_retry'] = [first[1], again[1]]; out['encrypted'] = first[0].startswith(b'ITR-LOCAL-VAULT-v1')
    bridge.vault_saved(); out['saved'] = bridge.vault_change() is None
    r = await call('POST', '/api/returns', {'name': 'Made Up Name'}); out['return'] = r[0]
    changed = bridge.vault_change(); out['name_hidden'] = b'Made Up Name' not in changed[0]
    example = await call('GET', '/api/examples/form16-sample.pdf'); out['example'] = [example[0], example[2][:4].decode()]
    read = await call('POST', '/api/documents/extract', raw=example[2], X_File_Name='form16.pdf', X_PDF_Password='')
    out['form16'] = {f['key']: f['value'] for f in json.loads(read[2])['fields']}.get('salary')
    scan = Path(sys.argv[1], 'tests', 'fixtures', 'form16-scanned.pdf').read_bytes()
    scanned = await call('POST', '/api/documents/extract', raw=scan, X_File_Name='scan.pdf', X_PDF_Password='')
    out['scan'] = [scanned[0], json.loads(scanned[2])['detail']]
    out['rules_update'] = (await call('POST', '/api/rules-update/apply', {}))[0]
    out['wrong_token'] = (await bridge.handle('GET', '/api/returns', '', [], b''))[0]
    out['wipe'] = (await call('POST', '/api/wipe', {'confirmation': 'WIPE VAULT'}))[0]
    out['deleted'] = bridge.vault_change()[0] == b''
    print(json.dumps(out))
asyncio.run(main())
"""


def test_bridge_answers_requests_and_reports_vault_changes(tmp_path):
    run = subprocess.run([sys.executable, '-c', SCRIPT, str(ROOT), (tmp_path / 'local.vault').as_posix()], capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
    assert run.returncode == 0, run.stderr[-2000:]
    out = json.loads(run.stdout.strip().splitlines()[-1])
    assert out['exists_first'] is False and out['no_change'] and out['create'] == 200
    assert out['change_new_then_retry'] == [True, False]      # a retried save must not fail an unrelated request
    assert out['encrypted'] and out['saved'] and out['return'] == 200 and out['name_hidden']
    assert out['example'] == [200, '%PDF'] and out['form16'] == '1800000.00'
    assert out['scan'][0] == 422 and 'desktop version' in out['scan'][1]
    assert out['rules_update'] == 409 and out['wrong_token'] == 403
    assert out['wipe'] == 200 and out['deleted']


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    from tools.build_web import build
    out = tmp_path_factory.mktemp('site') / 'web'
    build(out, with_runtime=False)
    return out


def test_page_can_only_connect_to_its_own_site(site):
    page = (site / 'index.html').read_text(encoding='utf-8')
    policy = re.search(r'Content-Security-Policy" content="([^"]+)"', page)[1]
    rules = dict(x.strip().split(' ', 1) for x in policy.split(';'))
    assert rules['default-src'] == "'none'" and rules['connect-src'] == "'self'" and rules['img-src'] == "'self' data:"
    assert "'unsafe-eval'" not in policy and 'http' not in policy and '*' not in policy
    assert page.index('Content-Security-Policy') < page.index('<script')
    assert not re.search(r'(?:src|href)="(?:https?:)?//', page)             # nothing loaded from another site


def test_links_work_in_a_sub_folder(site):
    for f in [site / 'index.html', *(site / 'static').iterdir()]:
        text = f.read_text(encoding='utf-8')
        assert '/static/' not in text and 'href="/"' not in text, f.name
    order = re.findall(r'src="static/(\w+)\.js', (site / 'index.html').read_text(encoding='utf-8'))
    assert order == ['boot', 'app', 'guided', 'scenes', 'makeover', 'online']


def test_bundle_has_the_rules_and_nothing_private(site):
    from api.rules import load_pack
    names = zipfile.ZipFile(site / 'app.zip').namelist()
    assert 'bridge.py' in names and 'engine/compute.py' in names and 'rules/ita1961/ay2026-27/manifest.json' in names
    assert not [n for n in names if n.startswith(('data/', 'tests/', 'backups/')) or n.endswith('.vault') or '_backups' in n or '_history' in n]
    for n in names:
        if n.startswith('rules/'):
            assert zipfile.ZipFile(site / 'app.zip').read(n) == (ROOT / n).read_bytes()     # approval depends on exact bytes
    assert load_pack('ay2026-27')['manifest']['status'] == 'verified'


def test_every_runtime_file_has_a_fingerprint():
    lock = json.loads((ROOT / 'web' / 'runtime.lock.json').read_text(encoding='utf-8'))
    assert all(re.fullmatch('[0-9a-f]{64}', f['sha256']) and f['url'].startswith('https://') for f in lock['files'])
    files = {f['file'] for f in lock['files']}
    assert {p['file_name'] for p in lock['lock']['packages'].values()} <= files
    plain = lambda names: {n.lower().replace('_', '-') for n in names}
    assert plain(d for p in lock['lock']['packages'].values() for d in p['depends']) <= plain(lock['lock']['packages'])
