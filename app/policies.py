"""Reglas de negocio que define el Product Owner.

Todo lo que depende de una decisión de negocio vive acá y no repartido por el código, para que
cambiar una regla sea cambiar un valor.
"""
from datetime import timedelta

from app.domain.status import OrderStatus

# Cuánto se guarda el stock de un pedido sin pagar antes de liberarlo.
# Supuesto mío, a confirmar con el Product Owner.
RESERVATION_TTL = timedelta(minutes=30)

# Estados desde los que el cliente puede cancelar. Una vez despachado, no.
CANCELLABLE_STATES = frozenset({OrderStatus.PENDING, OrderStatus.PAID})

# Estados en los que se aceptan reembolsos parciales (por ejemplo, un producto dañado).
PARTIAL_REFUND_STATES = frozenset({OrderStatus.PAID, OrderStatus.SHIPPED, OrderStatus.DELIVERED})
