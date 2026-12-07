"""Web API: local-only, safe headers, input checked, answers built."""
import pytest
from fastapi.testclient import TestClient

import app as webapp


@pytest.fixture(scope="module")
def client(dirs, monkeypatch_module):
    e, c = dirs
    monkeypatch_module.setenv("EXPORTS_DIR", str(e))
    monkeypatch_module.setenv("COMPANY_DIR", str(c))
    return TestClient(webapp.app)


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch(); yield mp; mp.undo()


def test_security_headers(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


def test_products_listed(client):
    r = client.get("/api/products")
    assert r.status_code == 200 and len(r.json()) >= 1


def test_explain_without_ai(client, tmp_path, monkeypatch):
    monkeypatch.setattr(webapp.ai, "LOG_FILE", tmp_path / "l.jsonl")
    pid = client.get("/api/products").json()[0]["id"]
    r = client.post("/api/explain", json={"product": pid, "use_ai": False})
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["mode"] == "fallback"
    assert body["comparison"]["items_changed"]


def test_bad_product_input_rejected(client):
    assert client.post("/api/explain", json={"product": "<script>"}).status_code == 422
    assert client.post("/api/explain", json={"product": "999999"}).status_code == 404


def test_cross_site_post_refused(client):
    r = client.post("/api/setup/save", json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_large_request_refused(client):
    r = client.post("/api/explain", content=b"x" * 70000, headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_status_never_returns_full_key(client, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake-test-key-1234567890abcdefWXYZ")
    body = client.get("/api/status").text
    assert "fake-test-key-1234567890" not in body and "WXYZ" in body
