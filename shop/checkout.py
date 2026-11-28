"""Checkout: turning a cart into a paid order, and looking after orders after that."""

from __future__ import annotations

import threading
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .cart import Cart
from .customers import Address, Customer
from .delivery import DeliveryPolicy, StandardDelivery
from .discounts import DiscountCodes
from .exceptions import CheckoutError, ValidationError
from .money import Money
from .orders import Order, OrderLine, OrderRepository, OrderStatus
from .payments import Payment, PaymentGateway
from .products import ProductRepository


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Quote:
    """What the order would cost right now, before paying."""

    lines: tuple[OrderLine, ...]
    subtotal: Money
    discount: Money
    delivery: Money
    discount_code: str | None = None

    @property
    def total(self) -> Money:
        return self.subtotal - self.discount + self.delivery


class CheckoutService:
    """Places orders, and ships or cancels them.

    Everything it needs is passed in, so tests can give it a fake payment
    gateway and a fixed clock, and the real shop can give it SQLite.

    `atomic` is what makes a group of changes all-or-nothing. With SQLite
    it's the database's transaction. The default is a simple lock, which is
    enough for the memory stores in tests.
    """

    def __init__(self, products: ProductRepository, orders: OrderRepository,
                 payments: PaymentGateway, codes: DiscountCodes | None = None,
                 delivery: DeliveryPolicy | None = None,
                 atomic: Callable[[], AbstractContextManager] | None = None,
                 clock: Callable[[], datetime] = utc_now) -> None:
        self.products = products
        self.orders = orders
        self.payments = payments
        self.codes = codes or DiscountCodes()
        self.delivery = delivery or StandardDelivery()
        self.clock = clock
        if atomic is None:
            # One lock, shared by every checkout this service does.
            lock = threading.RLock()

            def atomic() -> AbstractContextManager:
                return lock
        self.atomic = atomic

    def quote(self, cart: Cart, code: str | None = None) -> Quote:
        """Works out the cost using today's prices and stock, not the cart's copy.

        The cart might be old: a price could have changed or the last one
        could have been sold since it was added. So everything is looked
        up again here.
        """
        if cart.is_empty():
            raise CheckoutError("Your cart is empty.")
        lines = []
        for line in cart.lines:
            product = self.products.get(line.product.sku)
            product.check_available(line.quantity)
            lines.append(OrderLine(product.sku, product.name, product.price, line.quantity))
        subtotal = sum((line.total for line in lines), Money.zero())

        discount, free_delivery, used_code = Money.zero(), False, None
        if code and code.strip():
            chosen = self.codes.get(code)
            discount = chosen.amount_off(subtotal)
            free_delivery = chosen.free_delivery
            used_code = chosen.code
        # Delivery is worked out on what they pay for the goods, after the discount.
        delivery = Money.zero() if free_delivery else self.delivery.cost(subtotal - discount)
        return Quote(tuple(lines), subtotal, discount, delivery, used_code)

    def place_order(self, cart: Cart, customer: Customer, payment_token: str,
                    code: str | None = None, address: Address | None = None) -> Order:
        """Check everything, take the payment, take the stock and save the order.

        All of it happens or none of it does. The card is charged before
        any stock is taken, so a declined card changes nothing. If anything
        fails after the charge, the money is given back. The cart is
        emptied only when it all worked.
        """
        if customer.id is None:
            raise ValidationError("The customer must be saved before they can order.")
        with self.atomic():
            # Inside the lock, so two people can't both buy the last tent.
            quote = self.quote(cart, code)
            payment = self.payments.charge(quote.total, payment_token,
                                           reference=f"customer {customer.id}")
            try:
                for line in quote.lines:
                    product = self.products.get(line.sku)
                    self.products.update(product.with_changes(stock=product.stock - line.quantity))
                order = self.orders.add(Order(
                    customer_id=customer.id, lines=quote.lines, subtotal=quote.subtotal,
                    discount=quote.discount, delivery=quote.delivery, total=quote.total,
                    address=address or customer.address, payment_id=payment.id,
                    placed_at=self.clock(), discount_code=quote.discount_code))
            except Exception:
                self.payments.refund(payment)
                raise
        cart.clear()
        return order

    def ship(self, order_id: int) -> Order:
        return self._move(order_id, OrderStatus.SHIPPED)

    def mark_delivered(self, order_id: int) -> Order:
        return self._move(order_id, OrderStatus.DELIVERED)

    def cancel(self, order_id: int) -> Order:
        """Cancel an order that hasn't shipped: stock goes back and the money is refunded."""
        with self.atomic():
            order = self.orders.get(order_id).move_to(OrderStatus.CANCELLED)
            for line in order.lines:
                # Products are hidden, never deleted, so the product is always still there.
                product = self.products.get(line.sku)
                self.products.update(product.with_changes(stock=product.stock + line.quantity))
            self.orders.set_status(order_id, OrderStatus.CANCELLED)
            self.payments.refund(Payment(order.payment_id, order.total))
        return order

    def _move(self, order_id: int, status: OrderStatus) -> Order:
        with self.atomic():
            order = self.orders.get(order_id).move_to(status)
            self.orders.set_status(order_id, status)
        return order
