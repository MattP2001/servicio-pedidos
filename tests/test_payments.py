from decimal import Decimal

from app.domain.payments import PaymentEvent, PaymentLedger


def _event(payment_id: str = "pay-1", amount: str = "3000.00") -> PaymentEvent:
    return PaymentEvent(payment_id=payment_id, order_id="o-1", type="payment.approved", amount=Decimal(amount))


def test_payment_webhook_is_idempotent():
    ledger = PaymentLedger()
    assert ledger.record(_event()) is True
    assert ledger.record(_event()) is False
    assert ledger.paid_amount("o-1") == Decimal("3000.00")


def test_different_events_are_both_recorded():
    ledger = PaymentLedger()
    ledger.record(_event("pay-1", "1000.00"))
    ledger.record(_event("pay-2", "2000.00"))
    assert ledger.paid_amount("o-1") == Decimal("3000.00")
