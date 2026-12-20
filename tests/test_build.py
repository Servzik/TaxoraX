"""A running server reports which code it runs, and notices when the files change under it."""
from fastapi.testclient import TestClient

import api.app as app_module
from api.app import create_app
from api.build import code_build


def test_session_reports_build_and_outdated(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / 'v.vault'), base_url='http://127.0.0.1:8765') as c:
        s = c.get('/api/session').json()
        assert s['build'] == code_build() and s['outdated'] is False
        monkeypatch.setattr(app_module, 'code_build', lambda: 'changed-code')
        assert c.get('/api/session').json()['outdated'] is True
