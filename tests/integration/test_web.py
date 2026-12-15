"""Web interface smoke test (mock mode, fictional users)."""
from __future__ import annotations

import importlib
import re
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SYN = Path(__file__).resolve().parents[2] / "eval" / "datasets" / "synthetic"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    d = tmp_path_factory.mktemp("web")
    mp = pytest.MonkeyPatch()
    mp.setenv("CSA_DB_URL", f"sqlite:///{(d / 'w.db').as_posix()}")
    mp.setenv("CSA_DATA_DIR", str(d))
    mp.setenv("CSA_LLM_MODE", "mock")
    mp.delenv("CSA_ALLOW_LIVE", raising=False)
    mp.delenv("CSA_ALLOW_CLOUD", raising=False)
    import app.config
    import app.main as m
    importlib.reload(app.config)
    m = importlib.reload(m)
    with TestClient(m.app) as c:
        yield c
    mp.undo()


def _login(c, uid):
    c.cookies.clear()
    c.post("/login", data={"user_id": uid}, follow_redirects=False)
    html = c.get("/").text
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def _wait(c, run_id, states, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        html = c.get(f"/runs/{run_id}/panel").text
        st = re.search(r'상태:</b> <span class="tag">([a-z_]+)', html).group(1)
        if st in states:
            return st, html
        time.sleep(0.2)
    raise AssertionError(f"timeout; last state {st}")


def test_login_required(client):
    client.cookies.clear()
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_full_flow_and_controls(client):
    csrf = _login(client, "u-reviewer-01")
    assert "Cloud 비활성" in client.get("/").text
    pdf = (SYN / "S01.pdf").read_bytes()
    form = {"csrf": csrf, "mode": "mock", "per_container": "18", "unit": "L", "count": "2", "location_id": "loc-flam"}
    r = client.post("/runs", data={**form, "csrf": "bad"}, files={"file": ("../../evil.pdf", pdf, "application/pdf")}, follow_redirects=False)
    assert r.status_code == 403
    r = client.post("/runs", data=form, files={"file": ("../../evil.pdf", pdf, "application/pdf")}, follow_redirects=False)
    assert r.status_code == 303
    run_id = r.headers["location"].rsplit("/", 1)[1]
    st, html = _wait(client, run_id, {"waiting_for_approval", "failed", "blocked"})
    assert st == "waiting_for_approval"
    assert "Mock — 실제 모델 호출 아님" in html
    assert "승인자 계정으로 로그인해야" in html
    h = re.search(r"<code>([0-9a-f]{64})</code>", html).group(1)
    # reviewer cannot approve
    r = client.post(f"/runs/{run_id}/decision", data={"csrf": csrf, "package_hash": h, "decision": "approved"})
    assert r.status_code == 409
    csrf2 = _login(client, "u-approver-01")
    r = client.post(f"/runs/{run_id}/decision", data={"csrf": csrf2, "package_hash": "0" * 64, "decision": "approved"})
    assert r.status_code == 409
    r = client.post(f"/runs/{run_id}/decision", data={"csrf": csrf2, "package_hash": h, "decision": "approved"}, follow_redirects=False)
    assert r.status_code == 303
    st, html = _wait(client, run_id, {"completed", "failed", "blocked"})
    assert st == "completed", html[:2000]
    links = re.findall(r'href="/documents/([0-9a-f-]+)"', html)
    assert len(links) == 3
    r = client.get(f"/documents/{links[0]}")
    assert r.status_code == 200 and len(r.content) > 1000
    assert "evil" not in r.headers.get("content-disposition", "")


def test_upload_rejected_not_pdf(client):
    csrf = _login(client, "u-reviewer-01")
    r = client.post("/runs", data={"csrf": csrf, "mode": "mock"}, files={"file": ("a.pdf", b"MZ\x90\x00", "application/pdf")})
    assert r.status_code == 400 and "not_pdf" in r.text


def test_live_mode_refused_when_not_enabled(client):
    csrf = _login(client, "u-reviewer-01")
    r = client.post("/runs", data={"csrf": csrf, "mode": "cloud", "data_class": "fictional", "allow_external": "yes"},
                    files={"file": ("a.pdf", (SYN / "S04.pdf").read_bytes(), "application/pdf")}, follow_redirects=False)
    assert r.status_code == 400 and "Cloud 모드 비활성" in r.text     # no run, no external call


def test_bundled_sample_run_without_upload(client):
    csrf = _login(client, "u-reviewer-01")
    r = client.post("/runs", data={"csrf": csrf, "mode": "mock", "sample": "S01"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/runs/")


def test_unknown_sample_and_missing_input_rejected(client):
    csrf = _login(client, "u-reviewer-01")
    assert client.post("/runs", data={"csrf": csrf, "mode": "mock", "sample": "../../.env"}).status_code == 400
    assert client.post("/runs", data={"csrf": csrf, "mode": "mock"}).status_code == 400


def test_public_mode_disables_upload_and_local(client, monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "PUBLIC", True)
    csrf = _login(client, "u-reviewer-01")
    html = client.get("/").text
    assert 'type="file"' not in html and 'value="local"' not in html and "교육용 개념 증명" in html
    pdf = (SYN / "S01.pdf").read_bytes()
    r = client.post("/runs", data={"csrf": csrf, "mode": "mock"}, files={"file": ("a.pdf", pdf, "application/pdf")})
    assert r.status_code == 400 and "업로드" in r.text
    r = client.post("/runs", data={"csrf": csrf, "mode": "local", "sample": "S01"})
    assert r.status_code == 400
    r = client.post("/runs", data={"csrf": csrf, "mode": "mock", "sample": "S01"}, follow_redirects=False)
    assert r.status_code == 303
