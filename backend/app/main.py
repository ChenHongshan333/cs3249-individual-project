"""HTTP API for the React frontend. Thin layer: every route calls a function in core.py or ingest.py."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from . import core, public, storage
from .config import API_KEY_SOURCE, settings
from .ingest import IngestError, fetch_pdf_from_url, paper_id_for, register_upload, run_ingestion


@asynccontextmanager
async def lifespan(_: FastAPI):
    public.preload_demo_papers()  # no-op unless DEMO_PAPERS_DIR is set (public demo)
    yield


app = FastAPI(title="PaperLens API", version="2.0", lifespan=lifespan)

# Only needed when the frontend is served from another origin (e.g. GitHub Pages -> Hugging Face Space).
# Locally the Vite proxy makes every request same-origin, so CORS_ORIGINS stays empty.
if public.CORS_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=public.CORS_ORIGINS, allow_methods=["*"],
                       allow_headers=["*"], expose_headers=["Content-Disposition"])


@app.exception_handler(core.UserInputError)
async def user_error(_, exc: core.UserInputError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(IngestError)
async def ingest_error(_, exc: IngestError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


class UrlUpload(BaseModel):
    url: str


class SessionCreate(BaseModel):
    paper_id: str
    reading_goal: str = ""
    research_context: str = ""
    language: str = "English"


class SessionPatch(BaseModel):
    reading_goal: str | None = None
    research_context: str | None = None
    language: str | None = None


class MessageIn(BaseModel):
    message: str


class JudgmentIn(BaseModel):
    verdict: str
    rationale: str


@app.get("/api/health")
def health():
    return {"ok": True, "api_key_configured": bool(settings.api_key), "api_key_source": API_KEY_SOURCE,
            "public_demo": public.PUBLIC_DEMO, "config": settings.public()}


# ------------------------------------------------------------------ papers

def _already_indexed(data: bytes) -> bool:
    meta = storage.load_paper_meta(paper_id_for(data))
    return bool(meta and meta.get("status") == "ready")


def _start_ingestion(meta: dict, background: BackgroundTasks) -> dict:
    if meta.get("status") != "ready":
        storage.update_paper_meta(meta["paper_id"], status="queued", error=None)
        background.add_task(run_ingestion, meta["paper_id"])
    return storage.load_paper_meta(meta["paper_id"])


@app.post("/api/papers")
async def upload_paper(request: Request, background: BackgroundTasks, file: UploadFile = File(...)):
    data = await file.read()
    public.check_pdf(data)
    if not _already_indexed(data):  # re-opening an indexed paper (e.g. a sample) costs nothing, so it is not limited
        public.rate_limit(request, "upload")
    meta = register_upload(data, file.filename or "paper.pdf")
    return _start_ingestion(meta, background)


@app.post("/api/papers/from-url")
def upload_paper_url(body: UrlUpload, request: Request, background: BackgroundTasks):
    public.check_url(body.url)
    public.rate_limit(request, "upload")
    data, name = fetch_pdf_from_url(body.url)
    public.check_pdf(data)
    meta = register_upload(data, name)
    return _start_ingestion(meta, background)


@app.get("/api/papers/{paper_id}")
def paper_status(paper_id: str):
    meta = storage.load_paper_meta(paper_id)
    if not meta:
        raise HTTPException(404, "Unknown paper")
    meta.pop("trace", None)
    return meta


@app.post("/api/papers/{paper_id}/retry")
def retry_paper(paper_id: str, request: Request, background: BackgroundTasks):
    public.rate_limit(request, "upload")
    meta = storage.load_paper_meta(paper_id)
    if not meta or not storage.paper_pdf_path(paper_id).exists():
        raise HTTPException(404, "Unknown paper; please upload it again.")
    storage.update_paper_meta(paper_id, status="queued", error=None, failed_stage=None)
    background.add_task(run_ingestion, paper_id)
    return storage.load_paper_meta(paper_id)


@app.get("/api/papers/{paper_id}/pdf")
def paper_pdf(paper_id: str):
    path = storage.paper_pdf_path(paper_id)
    if not path.exists():
        raise HTTPException(404, "Unknown paper")
    return FileResponse(path, media_type="application/pdf")


# ------------------------------------------------------------------ sessions

@app.get("/api/sessions")
def sessions(request: Request):
    # Public demo: each browser only lists its own sessions (session IDs stay unguessable either way).
    owner = public.client_id(request) if public.PUBLIC_DEMO else None
    return [{"session_id": s["session_id"], "paper_id": s["paper_id"], "paper_title": s.get("paper_title", ""),
             "reading_goal": s.get("reading_goal", ""), "updated_at": s.get("updated_at"),
             "first_question": next((m["text"] for m in s.get("messages", []) if m["role"] == "user"), "")}
            for s in core.list_visible_sessions()
            if not public.PUBLIC_DEMO or (owner and s.get("client_id") == owner)]


@app.post("/api/sessions")
def create_session(body: SessionCreate, request: Request):
    return core.create_session(body.paper_id, body.reading_goal, body.research_context, body.language,
                               client_id=public.client_id(request) if public.PUBLIC_DEMO else None)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    session = storage.load_session(session_id)
    if not session or session.get("deleted_at"):
        raise HTTPException(404, "Unknown session")
    return session


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    return core.delete_session(session_id)


@app.patch("/api/sessions/{session_id}")
def patch_session(session_id: str, body: SessionPatch):
    return core.update_session(session_id, body.reading_goal, body.research_context, body.language)


@app.post("/api/sessions/{session_id}/messages")
def send_message(session_id: str, body: MessageIn, request: Request):
    public.rate_limit(request, "turn")
    return core.run_turn(session_id, body.message)


@app.post("/api/sessions/{session_id}/critical-review")
def critical_review(session_id: str, request: Request):
    public.rate_limit(request, "turn")
    return core.run_critical_review(session_id)


@app.post("/api/sessions/{session_id}/judgment")
def judgment(session_id: str, body: JudgmentIn, request: Request):
    public.rate_limit(request, "turn")
    return core.submit_judgment(session_id, body.verdict, body.rationale)


@app.post("/api/sessions/{session_id}/note")
def note(session_id: str, request: Request):
    public.rate_limit(request, "turn")
    return core.generate_note(session_id)


@app.put("/api/sessions/{session_id}/note")
def edit_note(session_id: str, body: dict):
    return core.save_note(session_id, body)


@app.get("/api/sessions/{session_id}/export")
def export(session_id: str):
    data = core.export_session(session_id)
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="paperlens-{session_id}.json"'})


@app.get("/api/sessions/{session_id}/note.md")
def note_markdown(session_id: str):
    text = core.note_markdown(session_id)
    return Response(text, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="paperlens-note-{session_id}.md"'})
