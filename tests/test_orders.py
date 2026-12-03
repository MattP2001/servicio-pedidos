from decimal import Decimal

import pytest

from app import policies
from app.domain.orders import InvalidTransition, Order, OrderLine, OrderStatus


def _order(status: OrderStatus = OrderStatus.PENDING) -> Order:
    order = Order.create(customer_id="c-1", lines=[OrderLine(sku="SKU-1", quantity=2, unit_price=Decimal("1500.00"))])
    order.status = status
    return order


def test_order_lifecycle_transitions():
    order = _order()
    order.mark_paid()
    order.ship()
    order.deliver()
    assert order.status is OrderStatus.DELIVERED


def test_pending_order_cannot_be_shipped():
    with pytest.raises(InvalidTransition):
        _order().ship()


def test_total_is_sum_of_lines():
    order = Order.create(
        customer_id="c-1",
        lines=[
            OrderLine(sku="A", quantity=2, unit_price=Decimal("10.50")),
            OrderLine(sku="B", quantity=1, unit_price=Decimal("4.00")),
        ],
    )
    assert order.total == Decimal("25.00")


def test_cancel_allowed_until_policy_state():
    shipped = _order(OrderStatus.SHIPPED)
    assert OrderStatus.SHIPPED not in policies.CANCELLABLE_STATES
    with pytest.raises(InvalidTransition):
        shipped.cancel()


def test_refund_full_on_cancel():
    order = _order(OrderStatus.PAID)
    refund = order.cancel()
    assert order.status is OrderStatus.CANCELLED
    assert refund is not None and refund.amount == order.total


def test_cancel_unpaid_order_has_no_refund():
    order = _order(OrderStatus.PENDING)
    assert order.cancel() is None
    assert order.status is OrderStatus.CANCELLED


def test_partial_refund_reduces_refundable_amount():
    order = _order(OrderStatus.DELIVERED)
    order.refund(Decimal("1000.00"), reason="un producto llegó dañado")
    assert order.refundable_amount == Decimal("2000.00")


def test_pending_order_expires():
    order = _order()
    order.expire()
    assert order.status is OrderStatus.EXPIRED


def test_paid_order_cannot_expire():
    with pytest.raises(InvalidTransition):
        _order(OrderStatus.PAID).expire()


def test_reservation_lasts_fifteen_minutes():
    # Confirmado por el Product Owner.
    assert policies.RESERVATION_TTL.total_seconds() == 15 * 60
