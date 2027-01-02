import socket

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.deps import Db
from app.metrics import measure, metrics
from app.routers import admin, auth, catalog, checkout, me

app = FastAPI(
    title="Camp Membership API",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
for router in (auth.router, catalog.router, me.router, checkout.router, admin.router):
    app.include_router(router, prefix="/api")
app.middleware("http")(measure)
app.add_api_route("/metrics", metrics, include_in_schema=False)

HOSTNAME = socket.gethostname()

FIELD_MESSAGES = {
    "name": "Enter your name.",
    "email": "That email doesn’t look right.",
    "phone": "That phone number doesn’t look right.",
    "password": "The password needs at least 8 characters.",
    "photo": "That photo can’t be used. Try another one.",
    "price": "The price must be more than 0.",
    "title": "Write a title.",
    "message": "Write a message.",
}


@app.middleware("http")
async def served_by(request: Request, call_next):
    """Tunjukkan replika mana yang menjawab, supaya pembagian beban terlihat."""
    response = await call_next(request)
    response.headers["X-Served-By"] = HOSTNAME
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    field = str(exc.errors()[0]["loc"][-1])
    return JSONResponse(
        {"detail": FIELD_MESSAGES.get(field, "Something in that request isn’t valid.")},
        status_code=422,
    )


@app.get("/api/health", tags=["sistem"])
def health() -> dict[str, str]:
    """Liveness: prosesnya hidup. `version` menunjukkan versi yang sedang berjalan."""
    return {"status": "ok", "version": get_settings().app_version}


@app.get("/api/ready", tags=["sistem"])
def ready(db: Db) -> dict[str, str]:
    """Readiness: database bisa dihubungi."""
    try:
        db.execute(text("select 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "The database isn’t ready.") from exc
    return {"status": "ready"}
