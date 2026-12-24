"""Guards for the public demo deployment (PUBLIC_DEMO=1, e.g. on Hugging Face Spaces).

All of them are off by default, so a local run behaves exactly as described in the README. When PUBLIC_DEMO is on:
- every visitor only sees the sessions created from their own browser (X-Client-Id header);
- model-calling routes are rate-limited per IP and per day, so a public link cannot run up the API bill;
- uploads are capped in size and page count, and URL imports only fetch from a few paper hosts (no SSRF);
- the PDFs in DEMO_PAPERS_DIR are indexed at startup, so the "try a sample paper" button answers at once.
"""
from __future__ import annotations

import io
import logging
import os
import re
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException, Request

from .config import settings  # noqa: F401  (importing config applies backend/.env first)

log = logging.getLogger("paperlens.public")


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


PUBLIC_DEMO = _flag("PUBLIC_DEMO")
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
MAX_UPLOAD_MB = _int("PUBLIC_MAX_UPLOAD_MB", 20)
MAX_PAGES = _int("PUBLIC_MAX_PAGES", 40)
URL_HOSTS = {h.strip().lower() for h in os.getenv(
    "PUBLIC_URL_HOSTS", "arxiv.org,www.arxiv.org,export.arxiv.org,aclanthology.org,openreview.net").split(",") if h.strip()}
DEMO_PAPERS_DIR = os.getenv("DEMO_PAPERS_DIR", "").strip()

# (requests per IP per hour, requests for the whole server per day)
LIMITS = {
    "turn": (_int("PUBLIC_TURNS_PER_IP_HOUR", 40), _int("PUBLIC_TURNS_PER_DAY", 400)),
    "upload": (_int("PUBLIC_UPLOADS_PER_IP_HOUR", 4), _int("PUBLIC_UPLOADS_PER_DAY", 25)),
}

_CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class _Window:
    """Sliding-window counters kept in memory (one server process, so this is enough for a demo)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, seconds: float) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > seconds:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True


_window = _Window()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def client_id(request: Request) -> str | None:
    value = request.headers.get("x-client-id", "").strip()
    return value if _CLIENT_ID.match(value) else None


def rate_limit(request: Request, kind: str) -> None:
    """Raise 429 when this IP (per hour) or the whole demo (per day) has used up its budget for `kind`."""
    if not PUBLIC_DEMO:
        return
    per_ip, per_day = LIMITS[kind]
    if not _window.allow(f"{kind}:ip:{client_ip(request)}", per_ip, 3600):
        raise HTTPException(429, "This public demo limits how many requests one visitor can make per hour. "
                                 "Please try again later, or run PaperLens locally (see the README).")
    if not _window.allow(f"{kind}:day", per_day, 86400):
        raise HTTPException(429, "The public demo has reached today's usage limit. Please try again tomorrow, "
                                 "or run PaperLens locally (see the README).")


def check_pdf(data: bytes) -> None:
    """Size and page caps for uploads to the public demo (each page costs embedding and summary calls)."""
    if not PUBLIC_DEMO:
        return
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(400, f"The public demo accepts PDFs up to {MAX_UPLOAD_MB} MB. "
                                 "Run PaperLens locally for larger files.")
    try:
        from pypdf import PdfReader
        pages = len(PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return  # not a readable PDF: register_upload / ingestion report that with their own messages
    if pages > MAX_PAGES:
        raise HTTPException(400, f"The public demo accepts papers up to {MAX_PAGES} pages (this one has {pages}). "
                                 "Run PaperLens locally for longer documents.")


def check_url(url: str) -> None:
    """On the public server, only fetch from known paper hosts, so the server cannot be used to reach other machines."""
    if not PUBLIC_DEMO:
        return
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in URL_HOSTS:
        raise HTTPException(400, "The public demo only opens https links from: " + ", ".join(sorted(URL_HOSTS))
                                 + ". Download the PDF and upload it instead.")


def preload_demo_papers() -> None:
    """Index the sample PDFs in the background at startup, so the server answers requests meanwhile."""
    if not DEMO_PAPERS_DIR or not settings.api_key:
        return
    folder = Path(DEMO_PAPERS_DIR)
    if not folder.is_dir():
        log.warning("DEMO_PAPERS_DIR %s does not exist", folder)
        return

    def run() -> None:
        from .ingest import register_upload, run_ingestion
        for path in sorted(folder.glob("*.pdf")):
            try:
                meta = register_upload(path.read_bytes(), path.name)
                if meta.get("status") != "ready":
                    log.info("indexing demo paper %s", path.name)
                    run_ingestion(meta["paper_id"])
            except Exception:  # a broken sample must not stop the server
                log.exception("could not index demo paper %s", path.name)

    threading.Thread(target=run, name="demo-papers", daemon=True).start()
