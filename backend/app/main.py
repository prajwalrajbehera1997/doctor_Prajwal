
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.api.routes import auth, appointments, dashboard, management, schedules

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


# Database error handler
@app.exception_handler(OperationalError)
async def database_error_handler(
    _request: Request,
    _exc: OperationalError
):
    if "YOUR_MYSQL_PASSWORD" in settings.database_url:
        detail = (
            "MySQL is running, but its password is not configured. "
            "Create clinic-management/backend/.env from .env.example, "
            "replace YOUR_MYSQL_PASSWORD with your MySQL password, "
            "then restart the backend."
        )
    else:
        detail = (
            "The clinic database connection failed. Check the username "
            "and password in backend/.env and ensure "
            "database/clinic_management.sql was imported."
        )

    return JSONResponse(
        status_code=503,
        content={"detail": detail},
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
