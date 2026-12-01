"""Casos de uso: cada función abre una transacción y aplica las reglas del dominio."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import insert, select

from app import repository as repo
from app.db import engine, products
from app.domain.orders import Order, OrderLine
from app.domain.payments import PaymentEvent


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_product(sku: str, name: str, price: Decimal, on_hand: int) -> None:
    with engine().begin() as conn:
        conn.execute(insert(products).values(sku=sku, name=name, price=price, on_hand=on_hand))


def get_product(sku: str) -> dict:
    with engine().begin() as conn:
        row = conn.execute(select(products).where(products.c.sku == sku)).one_or_none()
        if row is None:
            raise repo.NotFound(sku)
        inventory = repo.load_inventory(conn, [sku])
        return {
            "sku": row.sku,
            "name": row.name,
            "price": row.price,
            "on_hand": row.on_hand,
            "available": inventory.available(sku),
        }


def place_order(customer_id: str, items: dict[str, int]) -> Order:
    with engine().begin() as conn:
        inventory = repo.load_inventory(conn, sorted(items))
        inventory.release_expired(_now())
        prices = {r.sku: r.price for r in conn.execute(select(products).where(products.c.sku.in_(list(items))))}
        missing = set(items) - set(prices)
        if missing:
            raise repo.NotFound(", ".join(sorted(missing)))
        order = Order.create(
            customer_id, [OrderLine(sku=sku, quantity=qty, unit_price=prices[sku]) for sku, qty in items.items()]
        )
        repo.insert_order(conn, order)
        inventory.reserve(order.id, items, now=_now())
        repo.save_inventory(conn, inventory)
        return order


def get_order(order_id: str) -> Order:
    with engine().begin() as conn:
        return repo.load_order(conn, order_id)


def handle_payment_event(event: PaymentEvent) -> bool:
    """Procesa la notificación del proveedor. Devuelve False si ya se había procesado."""
    with engine().begin() as conn:
        order = repo.load_order(conn, event.order_id, for_update=True)
        if not repo.record_payment_event(conn, event):
            return False
        if event.type == "payment.approved":
            order.mark_paid()
            inventory = repo.load_inventory(conn, [l.sku for l in order.lines])
            inventory.confirm(order.id)
            repo.save_inventory(conn, inventory)
            repo.save_order(conn, order, previous_refunds=len(order.refunds))
        return True


def _mutate(order_id: str, change: Callable[[Order], object]) -> Order:
    with engine().begin() as conn:
        order = repo.load_order(conn, order_id, for_update=True)
        previous = len(order.refunds)
        change(order)
        repo.save_order(conn, order, previous_refunds=previous)
        return order


def cancel_order(order_id: str) -> Order:
    with engine().begin() as conn:
        order = repo.load_order(conn, order_id, for_update=True)
        previous = len(order.refunds)
        was_pending = order.status.value == "pending"
        order.cancel()
        if was_pending:
            inventory = repo.load_inventory(conn, [l.sku for l in order.lines])
            inventory.release(order.id)
            repo.save_inventory(conn, inventory)
        repo.save_order(conn, order, previous_refunds=previous)
        return order


def ship_order(order_id: str) -> Order:
    return _mutate(order_id, lambda o: o.ship())


def deliver_order(order_id: str) -> Order:
    return _mutate(order_id, lambda o: o.deliver())


def refund_order(order_id: str, amount: Decimal, reason: str) -> Order:
    return _mutate(order_id, lambda o: o.refund(amount, reason))
