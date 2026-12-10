from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.config import assert_production_safe, get_settings
from app.database import SessionLocal
from app.errors import APIError, error_body
from app.providers.registry import resolve_providers
from app.routers import (
    auth,
    cases,
    crimemap,
    documents,
    health,
    library,
    people,
    review,
    statutes,
)
from app.startup import mark_interrupted_documents
from app.storage.local import build_storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    assert_production_safe(settings)
    app.state.storage = build_storage(settings)
    resolved = resolve_providers(settings)
    app.state.providers = resolved.providers
    app.state.provider_status = {
        "ocr": resolved.ocr,
        "llm": resolved.llm,
        "ocr_notice": resolved.ocr_notice,
        "llm_notice": resolved.llm_notice,
    }
    db = SessionLocal()
    try:
        mark_interrupted_documents(db)
    finally:
        db.close()
    yield


app = FastAPI(title="u-FIR API", version="0.1.0", lifespan=lifespan)
settings = get_settings()
app.add_middleware(GZipMiddleware, minimum_size=2048)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "Content-Disposition"],
)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(cases.router)
app.include_router(crimemap.router)
app.include_router(library.router)
app.include_router(review.router)
app.include_router(people.router)
app.include_router(statutes.router)


@app.exception_handler(APIError)
async def api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message, exc.details),
    )


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=error_body("validation_error", "Request validation failed.", exc.errors()),
    )


@app.exception_handler(HTTPException)
async def http_error_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return JSONResponse(status_code=exc.status_code, content=error_body("http_error", message))


@app.exception_handler(Exception)
async def unexpected_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content=error_body("internal_error", "Something went wrong."),
    )
