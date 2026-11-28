"""Taking payments.

A real shop never sees card numbers. The shopper's browser sends the card
straight to a payment company (like Stripe), which gives back a token
like "tok_abc123". Our server only ever sees that token. So the gateway
here takes a token, not a card.
"""

from __future__ import annotations

import itertools
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .exceptions import PaymentError
from .money import Money


@dataclass(frozen=True)
class Payment:
    """Proof that money was taken."""

    id: str
    amount: Money


class PaymentGateway(ABC):
    """Something that can take money and give it back."""

    @abstractmethod
    def charge(self, amount: Money, token: str, reference: str) -> Payment:
        """Take the money. Raises PaymentError if it doesn't go through."""

    @abstractmethod
    def refund(self, payment: Payment) -> None:
        """Give all the money from a payment back."""


class FakePaymentGateway(PaymentGateway):
    """Pretends to take payments, for tests and the demo. No real money moves.

    "tok_ok" always works and "tok_declined" is always declined, like the
    test cards real payment companies give developers.
    """

    GOOD_TOKEN = "tok_ok"
    DECLINED_TOKEN = "tok_declined"

    def __init__(self) -> None:
        self.charges: list[Payment] = []
        self.refunds: list[Payment] = []
        self._numbers = itertools.count(1)

    def charge(self, amount: Money, token: str, reference: str) -> Payment:
        if token == self.DECLINED_TOKEN:
            raise PaymentError("Your card was declined. No money has been taken.")
        if token != self.GOOD_TOKEN:
            raise PaymentError("We couldn't read your payment details. Please try again.")
        if amount.pence <= 0:
            raise PaymentError("There's nothing to pay.")
        payment = Payment(f"pay_{next(self._numbers):04d}", amount)
        self.charges.append(payment)
        return payment

    def refund(self, payment: Payment) -> None:
        if payment not in self.charges:
            raise PaymentError(f"There's no payment {payment.id} to refund.")
        if payment in self.refunds:
            raise PaymentError(f"Payment {payment.id} was already refunded.")
        self.refunds.append(payment)

    def taken(self) -> Money:
        """All the money taken, minus refunds."""
        kept = [p.amount for p in self.charges if p not in self.refunds]
        return sum(kept, Money.zero())
