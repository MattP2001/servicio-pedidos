"""Tests de punta a punta contra Postgres. Se corren con `docker compose run --rm app pytest`."""
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.skipif("DATABASE_URL" not in os.environ, reason="necesita Postgres (docker compose)")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.db import reset_schema
    from app.main import app

    reset_schema()
    with TestClient(app) as c:
        yield c


def _product(client, sku: str = "SKU-1", on_hand: int = 5, price: str = "1500.00") -> None:
    r = client.post("/products", json={"sku": sku, "name": "Auriculares", "price": price, "on_hand": on_hand})
    assert r.status_code == 201


def _order(client, quantity: int = 2) -> dict:
    r = client.post("/orders", json={"customer_id": "c-1", "items": [{"sku": "SKU-1", "quantity": quantity}]})
    assert r.status_code == 201, r.text
    return r.json()


def _pay(client, order: dict, payment_id: str | None = None):
    return client.post(
        "/webhooks/payments",
        json={
            "payment_id": payment_id or str(uuid.uuid4()),
            "order_id": order["id"],
            "type": "payment.approved",
            "amount": order["total"],
        },
    )


def test_place_order_reserves_stock(client):
    _product(client)
    order = _order(client, quantity=2)
    assert order["status"] == "pending"
    assert order["total"] == "3000.00"
    assert client.get("/products/SKU-1").json()["available"] == 3


def test_insufficient_stock_returns_409(client):
    _product(client, on_hand=1)
    r = client.post("/orders", json={"customer_id": "c-1", "items": [{"sku": "SKU-1", "quantity": 2}]})
    assert r.status_code == 409


def test_duplicated_webhook_marks_paid_once(client):
    _product(client)
    order = _order(client)
    first = _pay(client, order, payment_id="pay-1")
    second = _pay(client, order, payment_id="pay-1")
    assert first.json() == {"duplicate": False}
    assert second.json() == {"duplicate": True}
    assert client.get(f"/orders/{order['id']}").json()["status"] == "paid"
    assert client.get("/products/SKU-1").json()["on_hand"] == 3


def test_cancel_shipped_order_returns_409(client):
    _product(client)
    order = _order(client)
    _pay(client, order)
    assert client.post(f"/orders/{order['id']}/ship").status_code == 200
    assert client.post(f"/orders/{order['id']}/cancel").status_code == 409


def test_cancel_paid_order_creates_full_refund(client):
    _product(client)
    order = _order(client)
    _pay(client, order)
    r = client.post(f"/orders/{order['id']}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"
    assert r.json()["refunds"] == [{"amount": "3000.00", "reason": "cancelación del pedido"}]


def test_partial_refund_over_amount_returns_422(client):
    _product(client)
    order = _order(client)
    _pay(client, order)
    r = client.post(f"/orders/{order['id']}/refunds", json={"amount": "5000.00", "reason": "dañado"})
    assert r.status_code == 422


def _advance_clock(monkeypatch, delta: timedelta) -> None:
    from app import service

    later = datetime.now(timezone.utc) + delta
    monkeypatch.setattr(service, "_now", lambda: later)


def test_unpaid_order_expires_and_releases_stock(client, monkeypatch):
    from app import policies

    _product(client)
    order = _order(client, quantity=2)
    _advance_clock(monkeypatch, policies.RESERVATION_TTL + timedelta(seconds=1))
    r = client.post("/jobs/expire-reservations")
    assert r.json() == {"expired": [order["id"]]}
    assert client.get(f"/orders/{order['id']}").json()["status"] == "expired"
    assert client.get("/products/SKU-1").json()["available"] == 5
    # Un pago que llega después del vencimiento no revive el pedido.
    assert _pay(client, order).status_code == 409


def test_reservation_within_ttl_is_kept(client, monkeypatch):
    from app import policies

    _product(client)
    order = _order(client, quantity=2)
    _advance_clock(monkeypatch, policies.RESERVATION_TTL - timedelta(minutes=1))
    assert client.post("/jobs/expire-reservations").json() == {"expired": []}
    assert client.get(f"/orders/{order['id']}").json()["status"] == "pending"
