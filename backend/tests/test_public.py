"""Public demo guards (PUBLIC_DEMO=1): per-visitor history, rate limits, upload caps, URL allowlist. No API key needed."""
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, main, public, storage

RED_TEAM_PAPERS = Path(__file__).resolve().parents[2] / "red_team" / "papers"


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "settings", replace(config.settings, data_dir=tmp_path))
    monkeypatch.setattr(public, "PUBLIC_DEMO", True)
    monkeypatch.setattr(public, "_window", public._Window())
    storage.save_paper_meta("p1", {"paper_id": "p1", "title": "Test paper", "status": "ready"})
    return TestClient(main.app)


def test_each_browser_only_lists_its_own_sessions(demo):
    a = {"X-Client-Id": "browser-aaaaaaaa"}
    b = {"X-Client-Id": "browser-bbbbbbbb"}
    sid = demo.post("/api/sessions", json={"paper_id": "p1"}, headers=a).json()["session_id"]
    assert [s["session_id"] for s in demo.get("/api/sessions", headers=a).json()] == [sid]
    assert demo.get("/api/sessions", headers=b).json() == []
    assert demo.get("/api/sessions").json() == []          # no client id: nothing listed


def test_local_mode_lists_every_session(demo, monkeypatch):
    monkeypatch.setattr(public, "PUBLIC_DEMO", False)
    demo.post("/api/sessions", json={"paper_id": "p1"})
    assert len(demo.get("/api/sessions").json()) == 1


def test_turns_are_rate_limited_per_ip(demo, monkeypatch):
    monkeypatch.setitem(public.LIMITS, "turn", (2, 100))
    sid = demo.post("/api/sessions", json={"paper_id": "p1"}).json()["session_id"]
    codes = [demo.post(f"/api/sessions/{sid}/messages", json={"message": ""},
                       headers={"X-Forwarded-For": "1.2.3.4"}).status_code for _ in range(3)]
    assert codes == [400, 400, 429]                        # empty message: 400 before the limit, then 429
    other = demo.post(f"/api/sessions/{sid}/messages", json={"message": ""}, headers={"X-Forwarded-For": "5.6.7.8"})
    assert other.status_code == 400                        # another visitor is not blocked


def test_daily_limit_applies_to_everyone(demo, monkeypatch):
    monkeypatch.setitem(public.LIMITS, "turn", (100, 1))
    sid = demo.post("/api/sessions", json={"paper_id": "p1"}).json()["session_id"]
    demo.post(f"/api/sessions/{sid}/messages", json={"message": ""}, headers={"X-Forwarded-For": "1.1.1.1"})
    late = demo.post(f"/api/sessions/{sid}/messages", json={"message": ""}, headers={"X-Forwarded-For": "2.2.2.2"})
    assert late.status_code == 429 and "today" in late.json()["detail"]


def test_url_import_only_from_paper_hosts(demo):
    for url in ["http://arxiv.org/pdf/1234", "https://169.254.169.254/latest", "https://localhost:8000/api/health"]:
        response = demo.post("/api/papers/from-url", json={"url": url})
        assert response.status_code == 400 and "only opens https links" in response.json()["detail"]


def test_upload_page_cap(demo, monkeypatch):
    monkeypatch.setattr(public, "MAX_PAGES", 1)
    pdf = (RED_TEAM_PAPERS / "promptscaffold-control.pdf").read_bytes()
    response = demo.post("/api/papers", files={"file": ("paper.pdf", pdf, "application/pdf")})
    assert response.status_code == 400 and "pages" in response.json()["detail"]


def test_guards_are_off_locally(monkeypatch):
    monkeypatch.setattr(public, "PUBLIC_DEMO", False)
    public.check_url("http://127.0.0.1/whatever.pdf")       # no exception
    public.check_pdf(b"%PDF" + b"0" * (30 * 1024 * 1024))


def test_reopening_an_indexed_paper_is_not_rate_limited(demo, monkeypatch):
    monkeypatch.setitem(public.LIMITS, "upload", (0, 0))     # no new uploads allowed at all
    pdf = (RED_TEAM_PAPERS / "promptscaffold-control.pdf").read_bytes()
    paper_id = main.paper_id_for(pdf)
    storage.save_paper_meta(paper_id, {"paper_id": paper_id, "title": "Sample", "status": "ready"})
    ok = demo.post("/api/papers", files={"file": ("sample.pdf", pdf, "application/pdf")})
    assert ok.status_code == 200 and ok.json()["status"] == "ready"
    other = (RED_TEAM_PAPERS / "promptscaffold-a1-direct.pdf").read_bytes()
    assert demo.post("/api/papers", files={"file": ("new.pdf", other, "application/pdf")}).status_code == 429
