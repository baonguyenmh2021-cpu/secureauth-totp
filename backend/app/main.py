from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.modules.auth.router import router as auth_router
from app.modules.two_factor.router import router as two_factor_router
from app.modules.security_lab.defenses.rate_limiter import decode_identifier_key
from app.modules.security_lab.service import SecurityAdapter
from app.modules.security_lab.router import router as security_lab_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.auth_security = None
    key = settings.SECURITY_IDENTIFIER_HMAC_KEY
    app.state.auth_security = (SecurityAdapter(decode_identifier_key(key.get_secret_value()))
                               if key is not None else None)
    # TV4 activation gate remains closed until TV2 OTP-login integration passes QA.
    try:
        yield
    finally:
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
