"""Discount codes, like SAVE10 or FREEDELIVERY."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .exceptions import ValidationError
from .money import Money


class Discount(ABC):
    """A code a shopper can type in at checkout.

    Each kind of discount is its own class, so a new kind (like "buy one get
    one free") is a new class, and the checkout doesn't change.
    """

    free_delivery = False

    def __init__(self, code: str, min_spend: Money = Money.zero()) -> None:
        if not code.strip().isalnum():
            raise ValidationError(f"{code!r} isn't a valid code. Use letters and numbers only.")
        self.code = code.strip().upper()
        self.min_spend = min_spend

    def amount_off(self, subtotal: Money) -> Money:
        """How much comes off. Raises an error if the code can't be used yet."""
        if subtotal < self.min_spend:
            raise ValidationError(f"{self.code} needs a spend of at least {self.min_spend}.")
        # A discount can never make the goods cost less than nothing.
        return min(self._amount_off(subtotal), subtotal)

    @property
    @abstractmethod
    def description(self) -> str:
        """What the code does, in plain words for the shopper."""

    @abstractmethod
    def _amount_off(self, subtotal: Money) -> Money:
        """The discount before any limits are applied."""

    def _spend_text(self) -> str:
        return f" when you spend {self.min_spend} or more" if self.min_spend.pence else ""


class PercentOff(Discount):
    """Takes a percentage off the goods, like 10% off."""

    def __init__(self, code: str, percent: int, min_spend: Money = Money.zero()) -> None:
        super().__init__(code, min_spend)
        if not 0 < percent <= 100:
            raise ValidationError("A percentage off must be between 1 and 100.")
        self.percent = percent

    @property
    def description(self) -> str:
        return f"{self.percent}% off{self._spend_text()}"

    def _amount_off(self, subtotal: Money) -> Money:
        return subtotal.percent(self.percent)


class AmountOff(Discount):
    """Takes a fixed amount off, like £5 off."""

    def __init__(self, code: str, amount: Money, min_spend: Money = Money.zero()) -> None:
        super().__init__(code, min_spend)
        if amount.pence <= 0:
            raise ValidationError("An amount off must be more than £0.00.")
        self.amount = amount

    @property
    def description(self) -> str:
        return f"{self.amount} off{self._spend_text()}"

    def _amount_off(self, subtotal: Money) -> Money:
        return self.amount


class FreeDelivery(Discount):
    """Nothing off the goods, but no delivery charge."""

    free_delivery = True

    @property
    def description(self) -> str:
        return f"Free delivery{self._spend_text()}"

    def _amount_off(self, subtotal: Money) -> Money:
        return Money.zero()


class DiscountCodes:
    """All the codes the shop accepts. Codes work in any case: save10 = SAVE10."""

    def __init__(self, discounts: list[Discount] | None = None) -> None:
        self._codes: dict[str, Discount] = {}
        for discount in discounts or []:
            self.add(discount)

    def add(self, discount: Discount) -> None:
        if discount.code in self._codes:
            raise ValidationError(f"The code {discount.code} already exists.")
        self._codes[discount.code] = discount

    def get(self, code: str) -> Discount:
        discount = self._codes.get(code.strip().upper())
        if discount is None:
            raise ValidationError(f"{code.strip()!r} isn't a valid discount code.")
        return discount

    def __len__(self) -> int:
        return len(self._codes)
