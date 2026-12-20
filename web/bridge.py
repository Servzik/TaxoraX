"""Runs the normal TaxoraX server code inside a browser tab (Pyodide).

There is no network server here. The page hands each request to ``handle`` and
gets the response back in memory. Nothing in the engine, rules or vault format
differs from the desktop app; this file only covers what a browser lacks:
threads, a disk, and text recognition for scanned PDFs.
"""
import asyncio
import os
import sys
import types
from pathlib import Path

VAULT = Path('/vault/local.vault')
os.environ['ITR_VAULT_PATH'] = str(VAULT)
VAULT.parent.mkdir(parents=True, exist_ok=True)

# pdfplumber imports pypdfium2 only to draw pages as pictures, which TaxoraX does not use here.
_pdfium = types.ModuleType('pypdfium2')
_pdfium.PdfiumError = type('PdfiumError', (Exception,), {})
sys.modules['pypdfium2'] = _pdfium

import anyio.to_thread  # noqa: E402


# A browser tab has no threads, so "run this in a thread" simply runs it.
async def _run_sync(func, *args, **_options):
    return func(*args)


async def _to_thread(func, /, *args, **kwargs):
    return func(*args, **kwargs)


anyio.to_thread.run_sync = _run_sync
asyncio.to_thread = _to_thread

import parsers.ocr as ocr  # noqa: E402


def _no_scans(*_args, **_kwargs):
    raise ocr.OcrUnavailable('This PDF is a scan (a picture), and the online version cannot read scans. Type the amounts, or use the desktop version, which can.')


ocr.ocr_lines = _no_scans

import api.app as server  # noqa: E402
from fastapi.responses import Response  # noqa: E402


def _file_response(path, filename=None, **_options):
    headers = {'Content-Disposition': f'attachment; filename="{filename}"'} if filename else {}
    return Response(Path(path).read_bytes(), media_type='application/octet-stream', headers=headers)


server.FileResponse = _file_response

# These need a disk that stays or an internet connection. The online version gets new rules when the site is updated.
DESKTOP_ONLY = {'/api/rules-update/preview', '/api/rules-update/apply', '/api/rules-update/undo', '/api/check-updates'}

_lifespan = None
_saved = _tried = None


def _signature():
    try:
        s = VAULT.stat()
        return s.st_mtime_ns, s.st_size, s.st_ino
    except FileNotFoundError:
        return None


async def start(vault=None):
    """Put the encrypted vault from the browser's storage in place and start the app."""
    global _lifespan, _saved
    if vault is not None:
        VAULT.write_bytes(bytes(vault))
    _saved = _signature()
    _lifespan = server.app.router.lifespan_context(server.app)
    await _lifespan.__aenter__()


def vault_change():
    """None if the vault file is as last saved. Otherwise its encrypted bytes (empty when it was
    deleted), and whether the latest request made the change or an earlier save is being retried."""
    global _tried
    now = _signature()
    if now == _saved:
        return None
    new, _tried = now != _tried, now
    return (VAULT.read_bytes() if now else b''), new


def vault_saved():
    global _saved
    _saved = _signature()


async def handle(method, path, query, headers, body):
    if path in DESKTOP_ONLY:
        return 409, [('content-type', 'application/json')], b'{"detail":"The online version gets rule changes when the site is updated. Use the desktop version to apply your own."}'
    sent = False
    status, out_headers, chunks = 500, [], []
    body = body.to_bytes() if hasattr(body, 'to_bytes') else bytes(body)

    async def receive():
        nonlocal sent
        if sent:
            return {'type': 'http.disconnect'}
        sent = True
        return {'type': 'http.request', 'body': body, 'more_body': False}

    async def send(message):
        nonlocal status, out_headers
        if message['type'] == 'http.response.start':
            status = message['status']
            out_headers = [(k.decode('latin-1'), v.decode('latin-1')) for k, v in message.get('headers', [])]
        elif message['type'] == 'http.response.body':
            chunks.append(message.get('body', b''))

    raw = [(b'host', b'127.0.0.1'), (b'content-length', str(len(body)).encode())]
    raw += [(k.lower().encode('latin-1'), v.encode('latin-1')) for k, v in headers if k.lower() not in ('host', 'content-length')]
    scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.3'}, 'http_version': '1.1', 'method': method, 'scheme': 'http',
             'path': path, 'raw_path': path.encode(), 'query_string': query.encode(), 'root_path': '', 'headers': raw,
             'client': ('127.0.0.1', 0), 'server': ('127.0.0.1', 80), 'state': {}}
    await server.app(scope, receive, send)
    return status, out_headers, b''.join(chunks)
