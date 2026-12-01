from datetime import datetime, timedelta, timezone

import pytest

from app import policies
from app.domain.inventory import InsufficientStock, Inventory

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def test_reservation_takes_stock():
    inventory = Inventory({"SKU-1": 5})
    inventory.reserve("o-1", {"SKU-1": 3}, now=NOW)
    assert inventory.available("SKU-1") == 2


def test_cannot_reserve_more_than_available():
    inventory = Inventory({"SKU-1": 1})
    with pytest.raises(InsufficientStock):
        inventory.reserve("o-1", {"SKU-1": 2}, now=NOW)


def test_stock_reservation_expires():
    inventory = Inventory({"SKU-1": 5})
    inventory.reserve("o-1", {"SKU-1": 3}, now=NOW)
    released = inventory.release_expired(now=NOW + policies.RESERVATION_TTL + timedelta(seconds=1))
    assert released == ["o-1"]
    assert inventory.available("SKU-1") == 5


def test_confirmed_reservation_does_not_expire():
    inventory = Inventory({"SKU-1": 5})
    inventory.reserve("o-1", {"SKU-1": 3}, now=NOW)
    inventory.confirm("o-1")
    assert inventory.release_expired(now=NOW + policies.RESERVATION_TTL * 2) == []
    assert inventory.available("SKU-1") == 2
