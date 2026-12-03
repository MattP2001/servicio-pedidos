from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PaymentEvent:
    """Notificación del proveedor de pagos, tal como llega al webhook."""

    payment_id: str
    order_id: str
    type: str
    amount: Decimal


class PaymentLedger:
    """Registra eventos de pago una sola vez: el proveedor puede reenviar el mismo webhook."""

    def __init__(self, events: list[PaymentEvent] | None = None) -> None:
        self._events = {e.payment_id: e for e in events or []}

    def record(self, event: PaymentEvent) -> bool:
        """Devuelve False si el evento ya se había procesado."""
        if event.payment_id in self._events:
            return False
        self._events[event.payment_id] = event
        return True

    def paid_amount(self, order_id: str) -> Decimal:
        return sum(
            (e.amount for e in self._events.values() if e.order_id == order_id and e.type == "payment.approved"),
            Decimal("0"),
        )
