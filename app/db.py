"""Esquema y conexión a Postgres.

Por ahora el esquema se crea al arrancar con `create_all`. Pasar a migraciones (Alembic) está
pendiente: con una sola versión del esquema no hacía falta todavía.
"""
import os

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    create_engine,
    func,
)
from sqlalchemy.engine import Engine

metadata = MetaData()

products = Table(
    "products",
    metadata,
    Column("sku", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("price", Numeric(12, 2), nullable=False),
    Column("on_hand", Integer, nullable=False),
)

orders = Table(
    "orders",
    metadata,
    Column("id", String, primary_key=True),
    Column("customer_id", String, nullable=False),
    Column("status", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

order_lines = Table(
    "order_lines",
    metadata,
    Column("order_id", String, ForeignKey("orders.id"), primary_key=True),
    Column("sku", String, ForeignKey("products.sku"), primary_key=True),
    Column("quantity", Integer, nullable=False),
    Column("unit_price", Numeric(12, 2), nullable=False),
)

reservations = Table(
    "reservations",
    metadata,
    Column("order_id", String, ForeignKey("orders.id"), primary_key=True),
    Column("sku", String, ForeignKey("products.sku"), primary_key=True),
    Column("quantity", Integer, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

# La clave primaria por payment_id hace idempotente al webhook (el proveedor entrega at-least-once),
# también con dos entregas del mismo pago procesándose a la vez.
payment_events = Table(
    "payment_events",
    metadata,
    Column("payment_id", String, primary_key=True),
    Column("order_id", String, ForeignKey("orders.id"), nullable=False),
    Column("type", String, nullable=False),
    Column("amount", Numeric(12, 2), nullable=False),
    Column("received_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

refunds = Table(
    "refunds",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("order_id", String, ForeignKey("orders.id"), nullable=False),
    Column("amount", Numeric(12, 2), nullable=False),
    Column("reason", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

_engine: Engine | None = None


def engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    return _engine


def create_schema() -> None:
    metadata.create_all(engine())


def reset_schema() -> None:
    """Solo para tests."""
    metadata.drop_all(engine())
    metadata.create_all(engine())
