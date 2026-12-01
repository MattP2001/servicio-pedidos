from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app import policies


class InsufficientStock(Exception):
    def __init__(self, sku: str, requested: int, available: int) -> None:
        super().__init__(f"stock insuficiente de {sku}: se pidieron {requested}, hay {available}")
        self.sku = sku


@dataclass
class Reservation:
    order_id: str
    quantities: dict[str, int]
    expires_at: datetime


class Inventory:
    """Stock disponible y reservas de pedidos todavía no pagados."""

    def __init__(self, on_hand: dict[str, int], reservations: list[Reservation] | None = None) -> None:
        self._on_hand = dict(on_hand)
        self._reservations = {r.order_id: r for r in reservations or []}

    @property
    def on_hand(self) -> dict[str, int]:
        return dict(self._on_hand)

    @property
    def reservations(self) -> list[Reservation]:
        return list(self._reservations.values())

    def available(self, sku: str) -> int:
        reserved = sum(r.quantities.get(sku, 0) for r in self._reservations.values())
        return self._on_hand.get(sku, 0) - reserved

    def reserve(self, order_id: str, quantities: dict[str, int], now: datetime) -> Reservation:
        for sku, qty in quantities.items():
            if qty > self.available(sku):
                raise InsufficientStock(sku, qty, self.available(sku))
        reservation = Reservation(order_id, dict(quantities), now + policies.RESERVATION_TTL)
        self._reservations[order_id] = reservation
        return reservation

    def confirm(self, order_id: str) -> None:
        """El pedido se pagó: la reserva deja de vencer y el stock sale del inventario."""
        reservation = self._reservations.pop(order_id)
        for sku, qty in reservation.quantities.items():
            self._on_hand[sku] -= qty

    def release(self, order_id: str) -> None:
        self._reservations.pop(order_id, None)

    def release_expired(self, now: datetime) -> list[str]:
        expired = [oid for oid, r in self._reservations.items() if r.expires_at < now]
        for oid in expired:
            del self._reservations[oid]
        return expired
