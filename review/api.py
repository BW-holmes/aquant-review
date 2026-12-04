from contextlib import asynccontextmanager
from datetime import date
import os

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from . import auth, auth_api, knowledge, service
from .provider import ModelError
from .settings import database


@asynccontextmanager
async def lifespan(app):
    service.initialize()
    yield


app = FastAPI(title="A 股历史信号复盘与年报问答", version="1.1", lifespan=lifespan)
web_port = os.getenv("AQUANT_WEB_PORT", "8501")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[f"http://127.0.0.1:{web_port}", f"http://localhost:{web_port}"],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth_api.router)
research_routes = APIRouter(dependencies=[Depends(auth_api.current_user)])


@app.exception_handler(auth.AuthError)
async def access_error(request: Request, exc: auth.AuthError):
    headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else {}
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)}, headers=headers)


@app.exception_handler(ModelError)
async def upstream_error(request: Request, exc: ModelError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(ValueError)
async def invalid_value(request: Request, exc: ValueError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


class SignalRequest(BaseModel):
    day: date
    live: bool = False


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1600)
    as_of: date = Field(default_factory=date.today)
    live: bool = False


@app.get("/health")
def health():
    return {"service": "aquant-review", "version": app.version}


@research_routes.get("/snapshot")
def snapshot():
    return service.overview()


@research_routes.get("/market")
def market(day: date):
    return service.market_history(day.isoformat())


@research_routes.get("/factors")
def factors(day: date, factor: str = "rsi_14"):
    return service.factors(day.isoformat(), factor)


@research_routes.get("/signal")
def get_signal(day: date):
    return service.signal_view(day.isoformat())


@research_routes.post("/signal")
def predict(req: SignalRequest, user: dict = Depends(auth_api.current_user)):
    return service.signal(req.day.isoformat(), req.live, allow_generation=auth.can_research(user))


@research_routes.get("/evaluation")
def evaluation():
    return service.assessment_result()


@research_routes.get("/backtest")
def run_backtest(fee_bps: float = Query(10, ge=0, le=100)):
    return service.simulation(fee_bps)


@research_routes.get("/documents")
def documents(as_of: date):
    return knowledge.documents(as_of.isoformat())


@research_routes.get("/documents/{doc_id}/original")
def original(doc_id: str):
    with database() as conn:
        doc = conn.execute("SELECT ext,url,original FROM doc_info WHERE id=?", (doc_id,)).fetchone()
    if not doc:
        raise HTTPException(404, "没有这份文档。")
    if doc["url"]:
        return RedirectResponse(doc["url"])
    return Response(doc["original"], media_type="application/pdf" if doc["ext"] == ".pdf" else "text/plain")


@research_routes.post("/upload", dependencies=[Depends(auth_api.researcher)])
def upload(file: UploadFile = File(...), published: date = Form(...),
           first_page: int = Form(1, ge=1), last_page: int | None = Form(None, ge=1)):
    limit = 16 * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "单份上传文档上限为 16 MB。")
    return knowledge.ingest(file.filename or "", data, published.isoformat(), first_page, last_page)


@research_routes.post("/ask")
def ask(req: AskRequest, user: dict = Depends(auth_api.current_user)):
    return knowledge.ask(req.question, req.as_of.isoformat(), req.live, allow_generation=auth.can_research(user))


app.include_router(research_routes)
