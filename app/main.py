from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import service
from app.db import create_schema
from app.domain.inventory import InsufficientStock
from app.domain.orders import InvalidTransition, Order, RefundNotAllowed
from app.domain.payments import PaymentEvent
from app.repository import NotFound


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    create_schema()
    yield


app = FastAPI(title="Servicio de pedidos", lifespan=lifespan)


class ProductIn(BaseModel):
    sku: str
    name: str
    price: Decimal = Field(gt=0, decimal_places=2)
    on_hand: int = Field(ge=0)


class ItemIn(BaseModel):
    sku: str
    quantity: int = Field(gt=0)


class OrderIn(BaseModel):
    customer_id: str
    items: list[ItemIn] = Field(min_length=1)


class PaymentEventIn(BaseModel):
    payment_id: str
    order_id: str
    type: str
    amount: Decimal


class RefundIn(BaseModel):
    amount: Decimal = Field(gt=0, decimal_places=2)
    reason: str = Field(min_length=1)


def _order_out(order: Order) -> dict:
    return {
        "id": order.id,
        "customer_id": order.customer_id,
        "status": order.status.value,
        "total": f"{order.total:.2f}",
        "lines": [
            {"sku": l.sku, "quantity": l.quantity, "unit_price": f"{l.unit_price:.2f}"} for l in order.lines
        ],
        "refunds": [{"amount": f"{r.amount:.2f}", "reason": r.reason} for r in order.refunds],
    }


@app.exception_handler(NotFound)
async def _not_found(_: Request, exc: NotFound) -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": str(exc)}})


@app.exception_handler(InvalidTransition)
async def _invalid_transition(_: Request, exc: InvalidTransition) -> JSONResponse:
    return JSONResponse(status_code=409, content={"error": {"code": "invalid_transition", "message": str(exc)}})


@app.exception_handler(InsufficientStock)
async def _no_stock(_: Request, exc: InsufficientStock) -> JSONResponse:
    return JSONResponse(status_code=409, content={"error": {"code": "insufficient_stock", "message": str(exc)}})


@app.exception_handler(RefundNotAllowed)
async def _refund_not_allowed(_: Request, exc: RefundNotAllowed) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": {"code": "refund_not_allowed", "message": str(exc)}})


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/products", status_code=201)
def create_product(body: ProductIn) -> dict:
    service.create_product(body.sku, body.name, body.price, body.on_hand)
    return {"sku": body.sku}


@app.get("/products/{sku}")
def get_product(sku: str) -> dict:
    product = service.get_product(sku)
    return {**product, "price": f"{product['price']:.2f}"}


@app.post("/orders", status_code=201)
def place_order(body: OrderIn) -> dict:
    items: dict[str, int] = {}
    for item in body.items:
        items[item.sku] = items.get(item.sku, 0) + item.quantity
    return _order_out(service.place_order(body.customer_id, items))


@app.get("/orders/{order_id}")
def get_order(order_id: str) -> dict:
    return _order_out(service.get_order(order_id))


@app.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str) -> dict:
    return _order_out(service.cancel_order(order_id))


@app.post("/orders/{order_id}/ship")
def ship_order(order_id: str) -> dict:
    return _order_out(service.ship_order(order_id))


@app.post("/orders/{order_id}/deliver")
def deliver_order(order_id: str) -> dict:
    return _order_out(service.deliver_order(order_id))


@app.post("/orders/{order_id}/refunds")
def refund_order(order_id: str, body: RefundIn) -> dict:
    return _order_out(service.refund_order(order_id, body.amount, body.reason))


@app.post("/jobs/expire-reservations")
def expire_reservations() -> dict:
    """Pensado para un scheduler que lo llame cada minuto."""
    return {"expired": service.expire_reservations()}


@app.post("/webhooks/payments")
def payment_webhook(body: PaymentEventIn) -> dict:
    # TODO: verificar la firma del proveedor antes de confiar en el cuerpo.
    if body.type not in {"payment.approved", "payment.rejected"}:
        raise HTTPException(status_code=422, detail="tipo de evento desconocido")
    processed = service.handle_payment_event(
        PaymentEvent(payment_id=body.payment_id, order_id=body.order_id, type=body.type, amount=body.amount)
    )
    return {"duplicate": not processed}
