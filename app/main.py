from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import BASE_DIR, Settings
from .db import connect, init_db, seed_demo
from .llm import LLMClient, LLMError, get_llm
from .models import Decision, Draft, LeadIntake, OutputValidationError
from . import service

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def create_app(settings: Settings | None = None, llm: LLMClient | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    init_db(settings.db_path)
    if settings.seed_demo:
        seed_demo(settings.db_path)

    app = FastAPI(title="Sortir", docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.llm = llm
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")

    def get_conn():
        conn = connect(settings.db_path)
        try:
            yield conn
        finally:
            conn.close()

    def require_llm(request: Request) -> LLMClient:
        if request.app.state.llm is not None:
            return request.app.state.llm
        try:
            request.app.state.llm = get_llm(settings)
        except LLMError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return request.app.state.llm

    def call_service(fn, *args):
        try:
            return fn(*args)
        except service.NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except service.ConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except OutputValidationError as exc:
            raise HTTPException(status_code=502, detail=f"The model's reply was rejected: {exc}") from exc

    def with_audit(conn, lead: dict) -> dict:
        return {**lead, "audit": service.audit_events(conn, lead["id"])}

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "provider": settings.llm_provider,
                "provider_ready": settings.provider_ready,
                "demo": settings.seed_demo,
            },
        )

    @app.get("/api/health")
    def health(request: Request):
        return {
            "status": "ok",
            "provider": settings.llm_provider,
            "model": settings.gemini_model if settings.llm_provider == "gemini" else settings.ollama_model,
            "configured": settings.provider_ready,
        }

    @app.get("/api/leads")
    def leads(
        conn=Depends(get_conn),
        status: str = Query(default="open"),
        q: str = Query(default=""),
    ):
        return {"leads": service.list_leads(conn, status=status, query=q)}

    @app.get("/api/leads/{lead_id}")
    def lead_detail(lead_id: str, conn=Depends(get_conn)):
        try:
            lead = service.get_lead(conn, lead_id)
        except service.NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return with_audit(conn, lead)

    @app.post("/api/leads", status_code=201)
    def create_lead(payload: LeadIntake, conn=Depends(get_conn)):
        return service.create_lead(conn, payload)

    @app.post("/api/leads/{lead_id}/analyze")
    def analyze(lead_id: str, request: Request, conn=Depends(get_conn)):
        llm = require_llm(request)
        result = call_service(service.analyze_lead, conn, lead_id, llm)
        return with_audit(conn, result)

    @app.post("/api/leads/{lead_id}/draft")
    def draft(lead_id: str, request: Request, conn=Depends(get_conn)):
        llm = require_llm(request)
        result = call_service(service.generate_draft, conn, lead_id, llm)
        return with_audit(conn, result)

    @app.patch("/api/leads/{lead_id}/draft")
    def edit_draft(lead_id: str, payload: Draft, conn=Depends(get_conn)):
        result = call_service(service.save_draft, conn, lead_id, payload)
        return with_audit(conn, result)

    @app.post("/api/leads/{lead_id}/decision")
    def decision(lead_id: str, payload: Decision, conn=Depends(get_conn)):
        result = call_service(service.decide, conn, lead_id, payload)
        return with_audit(conn, result)

    @app.get("/api/stats")
    def stats(conn=Depends(get_conn)):
        return service.stats(conn)

    return app


app = create_app()
