from decimal import Decimal

from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import admin, auth, cart, catalog, orders
from .database import database, settings

if not Decimal("0") <= settings.delivery_charge <= Decimal("100000") or settings.delivery_charge.as_tuple().exponent < -2:
    raise RuntimeError("DELIVERY_CHARGE must be a non-negative amount with up to two decimal places.")

app = FastAPI(title="TRINETHRA – Dress to Express")
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url.rstrip("/")],
                   allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Content-Type", "X-CSRF-Token"])


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
        for item in error.errors()
    ]})


@app.middleware("http")
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/api/health")
def health(db=Depends(database)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "delivery_charge": settings.delivery_charge,
        "payment_test_mode": settings.payment_mode == "test",
        "payment_mode": settings.payment_mode,
    }


for module in (auth, catalog, cart, orders, admin):
    app.include_router(module.router, prefix="/api")

