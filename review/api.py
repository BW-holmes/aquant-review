from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from . import knowledge, service
from .provider import ModelError
from .settings import database


@asynccontextmanager
async def lifespan(app):
    service.initialize()
    yield


app = FastAPI(title="A 股历史信号复盘与年报问答", version="1.0", lifespan=lifespan)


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
    return {"service": "aquant-review", "version": "1.0"}


@app.get("/snapshot")
def snapshot():
    return service.overview()


@app.get("/market")
def market(day: date):
    return service.market_history(day.isoformat())


@app.get("/factors")
def factors(day: date, factor: str = "rsi_14"):
    return service.factors(day.isoformat(), factor)


@app.get("/signal")
def get_signal(day: date):
    return service.signal_view(day.isoformat())


@app.post("/signal")
def predict(req: SignalRequest):
    return service.signal(req.day.isoformat(), req.live)


@app.get("/evaluation")
def evaluation():
    return service.assessment_result()


@app.get("/backtest")
def run_backtest(fee_bps: float = Query(10, ge=0, le=100)):
    return service.simulation(fee_bps)


@app.get("/documents")
def documents(as_of: date):
    return knowledge.documents(as_of.isoformat())


@app.get("/documents/{doc_id}/original")
def original(doc_id: str):
    with database() as conn:
        doc = conn.execute("SELECT ext,url,original FROM doc_info WHERE id=?", (doc_id,)).fetchone()
    if not doc:
        raise HTTPException(404, "没有这份文档。")
    if doc["url"]:
        return RedirectResponse(doc["url"])
    return Response(doc["original"], media_type="application/pdf" if doc["ext"] == ".pdf" else "text/plain")


@app.post("/upload")
def upload(file: UploadFile = File(...), published: date = Form(...),
           first_page: int = Form(1, ge=1), last_page: int | None = Form(None, ge=1)):
    limit = 16 * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "单份上传文档上限为 16 MB。")
    return knowledge.ingest(file.filename or "", data, published.isoformat(), first_page, last_page)


@app.post("/ask")
def ask(req: AskRequest):
    return knowledge.ask(req.question, req.as_of.isoformat(), req.live)
