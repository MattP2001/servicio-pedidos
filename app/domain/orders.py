from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from app import policies
from app.domain.status import TRANSITIONS, OrderStatus

__all__ = ["InvalidTransition", "Order", "OrderLine", "OrderStatus", "Refund", "RefundNotAllowed"]


class InvalidTransition(Exception):
    def __init__(self, current: OrderStatus, target: OrderStatus) -> None:
        super().__init__(f"no se puede pasar de {current} a {target}")
        self.current = current
        self.target = target


class RefundNotAllowed(Exception):
    pass


@dataclass(frozen=True)
class OrderLine:
    sku: str
    quantity: int
    unit_price: Decimal

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError("la cantidad tiene que ser positiva")

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity


@dataclass(frozen=True)
class Refund:
    order_id: str
    amount: Decimal
    reason: str


@dataclass
class Order:
    id: str
    customer_id: str
    lines: list[OrderLine]
    status: OrderStatus = OrderStatus.PENDING
    refunds: list[Refund] = field(default_factory=list)

    @classmethod
    def create(cls, customer_id: str, lines: list[OrderLine]) -> Order:
        if not lines:
            raise ValueError("un pedido necesita al menos una línea")
        return cls(id=str(uuid.uuid4()), customer_id=customer_id, lines=list(lines))

    @property
    def total(self) -> Decimal:
        return sum((line.subtotal for line in self.lines), Decimal("0"))

    @property
    def refunded_amount(self) -> Decimal:
        return sum((r.amount for r in self.refunds), Decimal("0"))

    @property
    def refundable_amount(self) -> Decimal:
        return self.total - self.refunded_amount

    def _move_to(self, target: OrderStatus) -> None:
        if target not in TRANSITIONS[self.status]:
            raise InvalidTransition(self.status, target)
        self.status = target

    def mark_paid(self) -> None:
        self._move_to(OrderStatus.PAID)

    def ship(self) -> None:
        self._move_to(OrderStatus.SHIPPED)

    def deliver(self) -> None:
        self._move_to(OrderStatus.DELIVERED)

    def expire(self) -> None:
        """La reserva de stock venció sin pago. Solo un pedido pendiente puede expirar."""
        self._move_to(OrderStatus.EXPIRED)

    def cancel(self) -> Refund | None:
        """Cancela el pedido. Si ya estaba pagado, devuelve el reembolso total a emitir."""
        if self.status not in policies.CANCELLABLE_STATES:
            raise InvalidTransition(self.status, OrderStatus.CANCELLED)
        was_paid = self.status is OrderStatus.PAID
        self.status = OrderStatus.CANCELLED
        if not was_paid:
            return None
        return self._add_refund(self.refundable_amount, "cancelación del pedido")

    def refund(self, amount: Decimal, reason: str) -> Refund:
        """Reembolso parcial, por ejemplo por un producto dañado."""
        if self.status not in policies.PARTIAL_REFUND_STATES:
            raise RefundNotAllowed(f"no se puede reembolsar un pedido en estado {self.status}")
        if amount <= 0 or amount > self.refundable_amount:
            raise RefundNotAllowed("el monto tiene que ser positivo y no superar lo que queda por reembolsar")
        return self._add_refund(amount, reason)

    def _add_refund(self, amount: Decimal, reason: str) -> Refund:
        refund = Refund(order_id=self.id, amount=amount, reason=reason)
        self.refunds.append(refund)
        return refund
