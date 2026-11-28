from datetime import datetime, timezone

import pytest

from shop import (
    Address,
    AmountOff,
    Cart,
    CheckoutError,
    CheckoutService,
    DiscountCodes,
    FakePaymentGateway,
    FreeDelivery,
    Money,
    OrderError,
    OrderStatus,
    OutOfStockError,
    PaymentError,
    PercentOff,
    ValidationError,
)

from .conftest import make_customer

WHEN = datetime(2026, 11, 28, 18, 30, tzinfo=timezone.utc)


@pytest.fixture
def payments():
    return FakePaymentGateway()


@pytest.fixture
def checkout(store_kind, db, products, orders, payments):
    codes = DiscountCodes([PercentOff("SAVE10", 10), AmountOff("FIVER", Money(500)),
                           FreeDelivery("SHIPFREE")])
    atomic = db.transaction if store_kind == "sqlite" else None
    return CheckoutService(products, orders, payments, codes, atomic=atomic, clock=lambda: WHEN)


@pytest.fixture
def ron(customers):
    return customers.add(make_customer())


@pytest.fixture
def cart(products):
    cart = Cart()
    cart.add(products.get("SOCK-01"), 2)       # 2 x £7.50 = £15.00
    return cart


def test_quote_for_a_small_order_adds_delivery(checkout, cart):
    quote = checkout.quote(cart)
    assert (quote.subtotal, quote.discount, quote.delivery) == (Money(1500), Money(0), Money(399))
    assert quote.total == Money(1899)
    assert quote.discount_code is None


def test_quote_with_codes(checkout, cart, products):
    cart.add(products.get("TENT-2P"))           # £89.99 + £15.00 = £104.99
    quote = checkout.quote(cart, "save10")
    assert quote.discount == Money(1050)
    assert quote.delivery == Money(0)           # still over £50 after the discount
    assert quote.total == Money(9449)
    assert quote.discount_code == "SAVE10"


def test_delivery_is_worked_out_after_the_discount(checkout, products):
    cart = Cart()
    cart.add(products.get("SOCK-01"), 7)        # £52.50, minus £5 = £47.50
    assert checkout.quote(cart, "FIVER").delivery == Money(399)
    assert checkout.quote(cart, "  ").delivery == Money(0)       # a blank code is no code


def test_free_delivery_code(checkout, cart):
    quote = checkout.quote(cart, "shipfree")
    assert (quote.delivery, quote.total) == (Money(0), Money(1500))


def test_quote_uses_todays_price_not_the_carts(checkout, cart, products):
    socks = products.get("SOCK-01")
    products.update(socks.with_changes(price=Money(600)))
    assert cart.subtotal == Money(1500)              # the cart's old copy
    assert checkout.quote(cart).subtotal == Money(1200)


def test_quote_rechecks_stock(checkout, cart, products):
    products.update(products.get("SOCK-01").with_changes(stock=1))
    with pytest.raises(OutOfStockError, match="only 1 of Walking Socks left"):
        checkout.quote(cart)


def test_empty_cart(checkout):
    with pytest.raises(CheckoutError, match="Your cart is empty"):
        checkout.quote(Cart())


def test_place_order(checkout, cart, ron, products, payments, orders):
    order = checkout.place_order(cart, ron, "tok_ok")
    assert order.id == 1
    assert order.status is OrderStatus.PAID
    assert order.total == Money(1899)
    assert order.address == ron.address
    assert order.placed_at == WHEN
    assert order.payment_id == "pay_0001"
    assert products.get("SOCK-01").stock == 18
    assert payments.taken() == Money(1899)
    assert cart.is_empty()
    assert orders.for_customer(ron.id) == [order]


def test_order_to_another_address(checkout, cart, ron):
    work = Address("Vodafone Shop", "London", "sw17 0rg")
    assert checkout.place_order(cart, ron, "tok_ok", address=work).address.postcode == "SW17 0RG"


def test_a_declined_card_changes_nothing(checkout, cart, ron, products, orders):
    with pytest.raises(PaymentError, match="declined"):
        checkout.place_order(cart, ron, "tok_declined")
    assert products.get("SOCK-01").stock == 20
    assert orders.for_customer(ron.id) == []
    assert cart.quantity_of("SOCK-01") == 2         # they can try another card


def test_a_bad_code_stops_the_order_before_paying(checkout, cart, ron, payments):
    with pytest.raises(ValidationError, match="isn't a valid discount code"):
        checkout.place_order(cart, ron, "tok_ok", code="FREEMONEY")
    assert payments.charges == []


def test_money_is_given_back_if_saving_fails(checkout, cart, ron, payments, products, monkeypatch):
    def broken_save(order):
        raise RuntimeError("the disk is full")
    monkeypatch.setattr(checkout.orders, "add", broken_save)
    with pytest.raises(RuntimeError):
        checkout.place_order(cart, ron, "tok_ok")
    assert len(payments.charges) == 1
    assert payments.taken() == Money.zero()
    assert not cart.is_empty()


def test_customer_must_be_saved(checkout, cart):
    with pytest.raises(ValidationError, match="must be saved"):
        checkout.place_order(cart, make_customer(), "tok_ok")


def test_two_shoppers_cant_both_buy_the_last_one(checkout, products, customers):
    products.update(products.get("TENT-2P").with_changes(stock=1))
    first, second = Cart(), Cart()
    first.add(products.get("TENT-2P"))
    second.add(products.get("TENT-2P"))         # both carts had it when they added it
    ron = customers.add(make_customer())
    sam = customers.add(make_customer("Sam", "sam@example.com"))
    checkout.place_order(first, ron, "tok_ok")
    with pytest.raises(OutOfStockError, match="Two Person Tent is out of stock"):
        checkout.place_order(second, sam, "tok_ok")
    assert products.get("TENT-2P").stock == 0


def test_ship_and_deliver(checkout, cart, ron, orders):
    order = checkout.place_order(cart, ron, "tok_ok")
    assert checkout.ship(order.id).status is OrderStatus.SHIPPED
    assert checkout.mark_delivered(order.id).status is OrderStatus.DELIVERED
    assert orders.get(order.id).status is OrderStatus.DELIVERED


def test_cancel_puts_stock_back_and_refunds(checkout, cart, ron, products, payments, orders):
    order = checkout.place_order(cart, ron, "tok_ok")
    cancelled = checkout.cancel(order.id)
    assert cancelled.status is OrderStatus.CANCELLED
    assert orders.get(order.id).status is OrderStatus.CANCELLED
    assert products.get("SOCK-01").stock == 20
    assert payments.taken() == Money.zero()


def test_cant_cancel_once_shipped(checkout, cart, ron, products, payments):
    order = checkout.place_order(cart, ron, "tok_ok")
    checkout.ship(order.id)
    with pytest.raises(OrderError, match="is shipped and can't be cancelled"):
        checkout.cancel(order.id)
    assert products.get("SOCK-01").stock == 18
    assert payments.taken() == Money(1899)


def test_a_failed_cancel_changes_nothing_in_sqlite(db, tent, socks, monkeypatch):
    # Only SQLite can undo changes that were already made, so this test uses it on its own.
    from shop import SqliteCustomerRepository, SqliteOrderRepository, SqliteProductRepository
    products = SqliteProductRepository(db)
    products.add(socks)
    payments = FakePaymentGateway()
    checkout = CheckoutService(products, SqliteOrderRepository(db), payments,
                               atomic=db.transaction)
    ron = SqliteCustomerRepository(db).add(make_customer())
    cart = Cart()
    cart.add(socks, 2)
    order = checkout.place_order(cart, ron, "tok_ok")

    def broken_refund(payment):
        raise RuntimeError("the payment company is down")
    monkeypatch.setattr(payments, "refund", broken_refund)
    with pytest.raises(RuntimeError):
        checkout.cancel(order.id)
    assert products.get("SOCK-01").stock == 18
    assert checkout.orders.get(order.id).status is OrderStatus.PAID


def test_default_settings(products, orders, payments):
    service = CheckoutService(products, orders, payments)
    assert len(service.codes) == 0
    with service.atomic():
        with service.atomic():          # the same lock can be taken again inside
            pass
    assert isinstance(service.clock(), datetime)
