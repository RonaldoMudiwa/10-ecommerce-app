import pytest

from shop import FakePaymentGateway, Money, Payment, PaymentError, StandardDelivery


def test_standard_delivery_is_free_from_50_pounds():
    delivery = StandardDelivery()
    assert delivery.cost(Money(4999)) == Money(399)
    assert delivery.cost(Money(5000)) == Money.zero()
    assert delivery.describe() == "Delivery £3.99, free when you spend £50.00 or more"


def test_delivery_that_is_never_free():
    delivery = StandardDelivery(Money(250), free_from=None)
    assert delivery.cost(Money(1_000_000)) == Money(250)
    assert delivery.describe() == "Delivery £2.50"


def test_a_good_payment():
    gateway = FakePaymentGateway()
    first = gateway.charge(Money(1000), "tok_ok", "order 1")
    second = gateway.charge(Money(250), "tok_ok", "order 2")
    assert (first.id, second.id) == ("pay_0001", "pay_0002")
    assert gateway.taken() == Money(1250)


@pytest.mark.parametrize("token, message", [
    ("tok_declined", "declined. No money has been taken"),
    ("4111111111111111", "couldn't read your payment details"),
])
def test_bad_payments(token, message):
    gateway = FakePaymentGateway()
    with pytest.raises(PaymentError, match=message):
        gateway.charge(Money(1000), token, "order 1")
    assert gateway.charges == []


def test_nothing_to_pay():
    with pytest.raises(PaymentError, match="nothing to pay"):
        FakePaymentGateway().charge(Money(0), "tok_ok", "order 1")


def test_refunds():
    gateway = FakePaymentGateway()
    payment = gateway.charge(Money(1000), "tok_ok", "order 1")
    gateway.refund(payment)
    assert gateway.taken() == Money.zero()
    with pytest.raises(PaymentError, match="already refunded"):
        gateway.refund(payment)
    with pytest.raises(PaymentError, match="no payment pay_9999"):
        gateway.refund(Payment("pay_9999", Money(1000)))
