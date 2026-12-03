"""Lectura y escritura de los objetos de dominio en Postgres."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from app.db import order_lines, orders, payment_events, products, refunds, reservations
from app.domain.inventory import Inventory, Reservation
from app.domain.orders import Order, OrderLine, OrderStatus, Refund
from app.domain.payments import PaymentEvent


class NotFound(Exception):
    pass


def load_order(conn: Connection, order_id: str, *, for_update: bool = False) -> Order:
    query = select(orders).where(orders.c.id == order_id)
    if for_update:
        query = query.with_for_update()
    row = conn.execute(query).one_or_none()
    if row is None:
        raise NotFound(order_id)
    lines = [
        OrderLine(sku=r.sku, quantity=r.quantity, unit_price=r.unit_price)
        for r in conn.execute(select(order_lines).where(order_lines.c.order_id == order_id))
    ]
    order_refunds = [
        Refund(order_id=order_id, amount=r.amount, reason=r.reason)
        for r in conn.execute(select(refunds).where(refunds.c.order_id == order_id).order_by(refunds.c.id))
    ]
    return Order(
        id=row.id,
        customer_id=row.customer_id,
        lines=lines,
        status=OrderStatus(row.status),
        refunds=order_refunds,
    )


def insert_order(conn: Connection, order: Order) -> None:
    conn.execute(insert(orders).values(id=order.id, customer_id=order.customer_id, status=order.status.value))
    conn.execute(
        insert(order_lines),
        [{"order_id": order.id, "sku": l.sku, "quantity": l.quantity, "unit_price": l.unit_price} for l in order.lines],
    )


def save_order(conn: Connection, order: Order, previous_refunds: int) -> None:
    """Guarda el estado y los reembolsos nuevos (los que se agregaron desde que se cargó)."""
    conn.execute(update(orders).where(orders.c.id == order.id).values(status=order.status.value))
    new = order.refunds[previous_refunds:]
    if new:
        conn.execute(
            insert(refunds), [{"order_id": order.id, "amount": r.amount, "reason": r.reason} for r in new]
        )


def load_inventory(conn: Connection, skus: list[str] | None = None) -> Inventory:
    """Carga el stock bloqueando las filas: dos pedidos no pueden reservar la misma unidad."""
    query = select(products).order_by(products.c.sku).with_for_update()
    if skus is not None:
        query = query.where(products.c.sku.in_(skus))
    on_hand = {r.sku: r.on_hand for r in conn.execute(query)}
    rows = conn.execute(select(reservations).where(reservations.c.sku.in_(list(on_hand))))
    grouped: dict[str, Reservation] = {}
    for r in rows:
        res = grouped.setdefault(r.order_id, Reservation(r.order_id, {}, r.expires_at))
        res.quantities[r.sku] = r.quantity
    return Inventory(on_hand, list(grouped.values()))


def save_inventory(conn: Connection, inventory: Inventory) -> None:
    for sku, qty in inventory.on_hand.items():
        conn.execute(update(products).where(products.c.sku == sku).values(on_hand=qty))
    skus = list(inventory.on_hand)
    conn.execute(delete(reservations).where(reservations.c.sku.in_(skus)))
    rows = [
        {"order_id": r.order_id, "sku": sku, "quantity": qty, "expires_at": r.expires_at}
        for r in inventory.reservations
        for sku, qty in r.quantities.items()
    ]
    if rows:
        conn.execute(insert(reservations), rows)


def orders_with_expired_reservation(conn: Connection, now: datetime) -> list[str]:
    """Pedidos cuya reserva venció. Ordenados, para bloquearlos siempre en el mismo orden."""
    query = select(reservations.c.order_id).where(reservations.c.expires_at < now).distinct()
    return sorted(conn.execute(query).scalars())


def record_payment_event(conn: Connection, event: PaymentEvent) -> bool:
    """Inserta el evento si no existía. Devuelve False si era un reenvío."""
    result = conn.execute(
        pg_insert(payment_events)
        .values(payment_id=event.payment_id, order_id=event.order_id, type=event.type, amount=event.amount)
        .on_conflict_do_nothing(index_elements=["payment_id"])
        .returning(payment_events.c.payment_id)
    )
    return result.scalar_one_or_none() is not None
