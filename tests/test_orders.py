from datetime import datetime, timezone

import pytest

from shop import (
    Address,
    Money,
    NotFoundError,
    Order,
    OrderError,
    OrderLine,
    OrderStatus,
    ValidationError,
)

from .conftest import make_customer

WHEN = datetime(2026, 11, 28, 18, 30, tzinfo=timezone.utc)
HOME = Address("1 High Street", "Ipswich", "IP1 1AA")


def make_order(customer_id=1, **changes) -> Order:
    lines = (OrderLine("TENT-2P", "Two Person Tent", Money(8999), 1),
             OrderLine("SOCK-01", "Walking Socks", Money(750), 2))
    values = dict(customer_id=customer_id, lines=lines, subtotal=Money(10499),
                  discount=Money(1050), delivery=Money.zero(), total=Money(9449), address=HOME,
                  payment_id="pay_0001", placed_at=WHEN, discount_code="SAVE10")
    values.update(changes)
    return Order(**values)


def test_an_order_adds_up():
    order = make_order()
    assert order.item_count == 3
    assert order.lines[1].total == Money(1500)
    assert order.status is OrderStatus.PAID


@pytest.mark.parametrize("changes, message", [
    ({"lines": ()}, "at least one line"),
    ({"subtotal": Money(1)}, "subtotal doesn't match"),
    ({"total": Money(1)}, "total doesn't add up"),
])
def test_an_order_that_doesnt_add_up_cant_exist(changes, message):
    with pytest.raises(ValidationError, match=message):
        make_order(**changes)


def test_status_only_moves_forwards():
    order = make_order(id=7)
    shipped = order.move_to(OrderStatus.SHIPPED)
    assert shipped.move_to(OrderStatus.DELIVERED).status is OrderStatus.DELIVERED
    with pytest.raises(OrderError, match="Order 7 is shipped and can't be cancelled"):
        shipped.move_to(OrderStatus.CANCELLED)
    cancelled = order.move_to(OrderStatus.CANCELLED)
    with pytest.raises(OrderError):
        cancelled.move_to(OrderStatus.SHIPPED)
    assert order.status is OrderStatus.PAID        # the original isn't changed


def saved_customer_id(store_kind, db):
    # SQLite checks that an order's customer really exists, so save one there.
    if store_kind == "memory":
        return 1
    from shop import SqliteCustomerRepository
    return SqliteCustomerRepository(db).add(make_customer()).id


def test_save_and_load_keeps_everything(orders, store_kind, db):
    customer_id = saved_customer_id(store_kind, db)
    saved = orders.add(make_order(customer_id))
    assert saved.id == 1
    assert orders.get(1) == saved
    assert orders.get(1).placed_at == WHEN


def test_unknown_order(orders):
    assert orders.find(5) is None
    with pytest.raises(NotFoundError, match="No order with id 5"):
        orders.get(5)
    with pytest.raises(NotFoundError):
        orders.set_status(5, OrderStatus.SHIPPED)


def test_set_status(orders, store_kind, db):
    customer_id = saved_customer_id(store_kind, db)
    orders.add(make_order(customer_id))
    orders.set_status(1, OrderStatus.SHIPPED)
    assert orders.get(1).status is OrderStatus.SHIPPED


def test_for_customer_is_newest_first(orders, store_kind, db):
    customer_id = saved_customer_id(store_kind, db)
    orders.add(make_order(customer_id))
    orders.add(make_order(customer_id, discount=Money.zero(), total=Money(10499),
                          discount_code=None))
    assert [o.id for o in orders.for_customer(customer_id)] == [2, 1]
    assert orders.for_customer(999) == []


def test_sqlite_refuses_an_order_for_a_customer_who_doesnt_exist(db):
    import sqlite3

    from shop import SqliteOrderRepository
    with pytest.raises(sqlite3.IntegrityError):
        SqliteOrderRepository(db).add(make_order(customer_id=999))
    assert db.query("SELECT COUNT(*) AS n FROM order_lines")[0]["n"] == 0
