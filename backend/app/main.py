
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import settings
from app.api.routes import auth, appointments, dashboard, management, schedules, super_admin

app = FastAPI(
    title="Smart Clinic Management API",
    version="1.0.0",
    docs_url="/docs",
)

# CORS configuration
allowed_origins = [settings.frontend_url.rstrip("/")]

if "localhost" in allowed_origins[0]:
    allowed_origins.append(
        allowed_origins[0].replace("localhost", "127.0.0.1")
    )
elif "127.0.0.1" in allowed_origins[0]:
    allowed_origins.append(
        allowed_origins[0].replace("127.0.0.1", "localhost")
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _mysql_error_code(exc: Exception) -> int | None:
    original = getattr(exc, "orig", None)
    args = getattr(original, "args", ())
    return args[0] if args and isinstance(args[0], int) else None


def _database_error_detail(exc):
    if "YOUR_MYSQL_PASSWORD" in settings.database_url:
        return (
            "DATABASE_URL still contains the example password. Configure the "
            "database connection in backend/.env, then restart the backend."
        )

    code = _mysql_error_code(exc)
    if code == 1045:
        return (
            "MySQL rejected the configured credentials. Check the username and "
            "password in backend/.env."
        )
    if code == 1049:
        return (
            "The configured database was not found. Check the database name in "
            "backend/.env."
        )
    if code == 1146:
        return (
            "The database is reachable, but a required SmartClinic table is "
            "missing. Back up the existing database and apply the migrations in "
            "database/migrations/ in date order, including "
            "2026_12_04_add_super_admin_clinic_management.sql. Do not import the "
            "fresh-install schema over an existing database."
        )
    return (
        "The clinic database connection failed. Check DATABASE_URL in "
        "backend/.env and verify that the database server is reachable."
    )


@app.exception_handler(OperationalError)
async def database_error_handler(
    _request: Request,
    exc: OperationalError
):
    return JSONResponse(
        status_code=503,
        content={"detail": _database_error_detail(exc)},
    )


@app.exception_handler(ProgrammingError)
async def database_programming_error_handler(
    _request: Request,
    exc: ProgrammingError,
):
    if _mysql_error_code(exc) != 1146:
        raise exc
    return JSONResponse(
        status_code=503,
        content={"detail": _database_error_detail(exc)},
    )


# Root endpoint
@app.get("/")
def root():
    return {
        "message": "Smart Clinic Management API is running",
        "status": "success",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health"
    }


# Chrome version compatibility endpoint
# This is a placeholder, not a real Chrome debugging endpoint.
@app.get("/json/version")
def chrome_version():
    return {
        "Browser": "FastAPI",
        "Protocol-Version": "1.0",
        "message": "Smart Clinic Management API"
    }


# Health check endpoint
@app.get("/api/health")
def health():
    return {
        "status": "healthy",
        "message": "Smart Clinic Management API is working"
    }


# Register API routes
app.include_router(auth.router, prefix="/api")
app.include_router(management.router, prefix="/api")
app.include_router(schedules.router, prefix="/api")
app.include_router(appointments.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(super_admin.router, prefix="/api")
app.include_router(super_admin.public_router, prefix="/api")
