"""Local HTTP transport. Business rules belong to the shared core, not here.

The backend is injectable so HTTP tests never need API keys or an inbox. The
default backend is imported at app creation, keeping the CLI usable without
the optional web dependencies.
"""
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import grok_profile
from .sources import MAX_SOURCE_PDF_BYTES
from .web_core import CoreRequestError

STATIC = Path(__file__).with_name("static")


class StartRun(BaseModel):
    company: str = Field(min_length=1, max_length=300)
    domain: str | None = Field(default=None, max_length=253)
    view: Literal["ae", "sdr", "abm"] = "ae"


class Action(BaseModel):
    """The core validates action-specific fields; the transport limits size."""

    data: dict[str, Any] = Field(default_factory=dict)


class CompanySearch(BaseModel):
    q: str = Field(default="", max_length=300)


class OutreachHistoryUpdate(BaseModel):
    operation: Literal["confirm", "reply"]
    reply_tag: str | None = Field(default=None, max_length=50)
    text: str | None = Field(default=None, max_length=10000)


class ClearHistory(BaseModel):
    run_ids: list[str]


class TrackAccount(BaseModel):
    tracked: bool


class GmailConnectionChange(BaseModel):
    operation: Literal["connect", "disconnect"]


def create_app(backend=None, *, offline=False):
    if backend is None:
        from .web_core import CoreBackend

        backend = CoreBackend(offline=offline)

    app = FastAPI(title="Account Cracker", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    app.state.backend = backend

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        # No cross-origin writes to a local agent with filesystem access.
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail": "Cross-origin request denied"}, status_code=403)
            length = request.headers.get("content-length", "0")
            limit = MAX_SOURCE_PDF_BYTES if request.url.path.endswith("/research-source") else 1_000_000
            if not length.isdigit() or int(length) > limit:
                return JSONResponse({"detail": "Request is too large"}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(FileNotFoundError)
    async def missing_file(_request, _error):
        return JSONResponse({"detail": "Run or resource not found"}, status_code=404)

    @app.exception_handler(ValueError)
    async def invalid_value(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.exception_handler(NotImplementedError)
    async def unavailable(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=503)

    @app.exception_handler(CoreRequestError)
    async def research_error(_request, error):
        return JSONResponse(
            {"detail": str(error), "run_id": error.run_id, "step": error.step},
            status_code=502,
        )

    @app.post("/api/companies")
    def companies(body: CompanySearch):
        return backend.search(body.q)

    @app.get("/api/runs")
    def runs(limit: int | None = Query(default=None, ge=0)):
        return backend.runs(limit=limit)

    @app.post("/api/history/clear")
    def clear_history(body: ClearHistory):
        backend.clear_history(body.run_ids)
        return {"ok": True}

    @app.get("/api/tracked-accounts")
    def tracked_accounts():
        return backend.tracked_accounts()

    @app.post("/api/runs/{run_id}/track-account")
    def track_account(run_id: str, body: TrackAccount):
        validate_run_id(run_id)
        return backend.track_account(run_id, body.tracked)

    @app.get("/api/gtm-engineer")
    def gtm_engineer():
        return backend.gtm_engineer()

    @app.post("/api/runs")
    def start(body: StartRun):
        if not body.company.strip():
            raise HTTPException(400, "Enter a company name or domain")
        return backend.start(body.company.strip(), domain=body.domain, view=body.view)

    @app.post("/api/research-jobs", status_code=202)
    def start_job(body: StartRun):
        if not body.company.strip():
            raise HTTPException(400, "Enter a company name or domain")
        return backend.start_job(body.company.strip(), domain=body.domain, view=body.view)

    @app.get("/api/research-jobs/{job_id}")
    def research_job(job_id: str, after: int | None = Query(default=None, ge=0), final_only: bool = False):
        validate_run_id(job_id)
        return backend.job(job_id, after=after, final_only=final_only)

    @app.post("/api/runs/{run_id}/retry-section/{section}", status_code=202)
    def retry_section(run_id: str, section: str):
        validate_run_id(run_id)
        return backend.retry_section(run_id, section)

    def validate_run_id(run_id):
        import re

        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run_id):
            raise HTTPException(400, "Invalid run id")

    @app.get("/api/runs/{run_id}")
    def run(run_id: str):
        validate_run_id(run_id)
        return backend.get(run_id)

    @app.get("/api/runs/{run_id}/trace")
    def trace(run_id: str):
        validate_run_id(run_id)
        return JSONResponse(
            backend.trace(run_id),
            headers={"Content-Disposition": f'attachment; filename="{run_id}-trace.json"'},
        )

    @app.get("/api/runs/{run_id}/outreach-history")
    def outreach_history(run_id: str):
        validate_run_id(run_id)
        return backend.outreach_history(run_id)

    @app.get("/api/connections/gmail")
    def gmail_connection():
        from .gmail import reply_status

        return reply_status()

    @app.post("/api/connections/gmail/client")
    async def install_gmail_client(request: Request):
        from .gmail import install_desktop_client
        import json

        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 65536:
                raise HTTPException(413, "Choose the small JSON file downloaded from Google Cloud.")
            raw.extend(chunk)
        try:
            document = json.loads(raw)
        except (ValueError, UnicodeError):
            raise HTTPException(400, "Choose a valid Google Desktop OAuth JSON file.") from None
        return install_desktop_client(document)

    @app.post("/api/connections/gmail")
    def change_gmail_connection(body: GmailConnectionChange):
        from .gmail import connect_replies, disconnect_replies

        return connect_replies() if body.operation == "connect" else disconnect_replies()

    @app.post("/api/runs/{run_id}/gmail-replies")
    def sync_gmail_replies(run_id: str, body: Action):
        validate_run_id(run_id)
        return backend.sync_gmail_replies(run_id)

    @app.post("/api/runs/{run_id}/research-source")
    async def add_research_source(run_id: str, request: Request, url: str = Query(min_length=1, max_length=2048)):
        validate_run_id(run_id)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_SOURCE_PDF_BYTES:
                raise HTTPException(413, "Choose a PDF file up to 20 MB.")
            body.extend(chunk)
        if body and request.headers.get("content-type") != "application/pdf":
            raise HTTPException(415, "Choose a PDF file.")
        return await run_in_threadpool(backend.rerun_with_source, run_id, url=url, pdf=bytes(body) if body else None)

    @app.post("/api/runs/{run_id}/outreach-history/{outcome_id}")
    def update_outreach_history(run_id: str, outcome_id: str, body: OutreachHistoryUpdate):
        validate_run_id(run_id)
        backend.update_outreach_history(
            run_id, outcome_id, operation=body.operation, reply_tag=body.reply_tag, text=body.text,
        )
        return {"saved": True}

    @app.post("/api/runs/{run_id}/{operation}")
    def action(run_id: str, operation: str, body: Action):
        validate_run_id(run_id)
        if operation not in backend.operations:
            raise HTTPException(404, "Unknown action")
        return backend.action(run_id, operation, body.data)

    @app.get("/api/settings")
    def settings():
        return backend.settings()

    @app.post("/api/settings")
    def save_settings(body: Action):
        return backend.save_settings(body.data)

    @app.get("/api/runs/{run_id}/export")
    def export(run_id: str, format: Literal["md", "csv"] = "md"):
        validate_run_id(run_id)
        content = backend.export(run_id, format)
        return Response(
            content,
            media_type="text/csv" if format == "csv" else "text/markdown",
            headers={"Content-Disposition": f'attachment; filename="{run_id}.{format}"'},
        )

    @app.get("/grok/setup")
    def grok_setup():
        return FileResponse(STATIC / "grok-setup.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/grok/profile")
    def grok_preferences():
        return grok_profile.read_profile()

    @app.post("/api/grok/profile")
    def save_grok_preferences(body: grok_profile.Update):
        return grok_profile.save_profile(body)

    if STATIC.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        path = STATIC / "index.html"
        if not path.is_file():
            raise HTTPException(503, "The interface is not installed")
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    return app


def serve(*, host="127.0.0.1", port=8000, offline=False):
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("This local workspace must bind to 127.0.0.1 or localhost")
    import uvicorn

    uvicorn.run(create_app(offline=offline), host=host, port=port)
