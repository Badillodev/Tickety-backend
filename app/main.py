import logging
from threading import Lock

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.database import Base, engine
from app.routers import events, audit, venues, tickets, auth, orders
from app.middleware.audit import AuditMiddleware
from fastapi.middleware.cors import CORSMiddleware
from app.config import config, ENVIRONMENT, DEBUG, FRONTEND_URL

app = FastAPI(title="Event Ticketing API")
logger = logging.getLogger(__name__)
_tables_initialized = False
_initialization_lock = Lock()


# =========================
# CREATE TABLES
# =========================
def initialize_tables():
    global _tables_initialized
    with _initialization_lock:
        if not _tables_initialized:
            Base.metadata.create_all(bind=engine)
            _tables_initialized = True


try:
    initialize_tables()
except SQLAlchemyError:
    logger.exception("Database unavailable during startup; initialization will be retried")


# =========================
# MIDDLEWARE
# =========================
app.add_middleware(AuditMiddleware)


# =========================
# ROUTERS
# =========================
app.include_router(events.router)
app.include_router(tickets.router)
app.include_router(audit.router)
app.include_router(venues.router)
app.include_router(auth.router)
app.include_router(orders.router)


@app.get("/")
def root():
    return {"message": "API Ticketing System Running"}


@app.get("/health/database")
def database_health():
    try:
        initialize_tables()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Database health check failed")
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable"},
            headers={"Cache-Control": "no-store"},
        )

    return JSONResponse(content={"status": "ok"}, headers={"Cache-Control": "no-store"})


app = CORSMiddleware(
    app=app,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://tickety-493223.ew.r.appspot.com",
        "https://tickety-493223.appspot.com",
        *([FRONTEND_URL] if FRONTEND_URL else []),
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)