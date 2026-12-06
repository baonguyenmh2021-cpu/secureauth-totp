
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.activation_readiness import (
    evaluate_activation_readiness,
)
from app.database.session import get_db
from app.modules.auth.router import router as auth_router
from app.modules.two_factor.router import router as two_factor_router
from app.modules.security_lab.defenses.rate_limiter import (
    decode_identifier_key,
)
from app.modules.security_lab.service import SecurityAdapter
from app.modules.security_lab.router import router as security_lab_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize trusted application state and fail closed."""

    app.state.auth_security = None
    app.state.activation_readiness = None
    app.state.two_factor_activation_ready = False

    try:
        identifier_key = settings.SECURITY_IDENTIFIER_HMAC_KEY
        encryption_key = settings.TOTP_ENCRYPTION_KEY

        identifier_value = (
            identifier_key.get_secret_value()
            if identifier_key is not None
            else None
        )

        encryption_value = (
            encryption_key.get_secret_value()
            if encryption_key is not None
            else None
        )

        if identifier_value is not None:
            app.state.auth_security = SecurityAdapter(
                decode_identifier_key(identifier_value)
            )

        # Local QA rollout requires explicit server configuration.
        # Other environments remain closed pending separate approval.
        readiness = evaluate_activation_readiness(
            encryption_key=encryption_value,
            identifier_key=identifier_value,
            adapter_ready=isinstance(
                app.state.auth_security,
                SecurityAdapter,
            ),
            activation_approved=(
                settings.APP_ENV == "development"
                and settings.TOTP_ACTIVATION_APPROVED is True
            ),
        )

        app.state.activation_readiness = readiness

        app.state.two_factor_activation_ready = (
            readiness.activation_ready
        )

        yield

    finally:
        app.state.two_factor_activation_ready = False
        app.state.activation_readiness = None
        app.state.auth_security = None


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    description="Two-Factor Authentication System using TOTP",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(two_factor_router)
app.include_router(security_lab_router)


@app.get("/api/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@app.get("/api/health/db", tags=["System"])
def database_health_check(db: Session = Depends(get_db)):
    try:
        result = db.execute(text("SELECT 1")).scalar_one()

        if result != 1:
            raise HTTPException(
                status_code=503,
                detail="Database unavailable",
            )

        return {
            "status": "ok",
            "database": "PostgreSQL",
            "connection": "connected",
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from None
