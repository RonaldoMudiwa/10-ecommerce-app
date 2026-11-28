"""How much delivery costs."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .money import Money


class DeliveryPolicy(ABC):
    """Works out the delivery charge. Swap it to change how delivery is priced."""

    @abstractmethod
    def cost(self, goods: Money) -> Money:
        """The delivery charge for an order whose goods cost this much."""

    @abstractmethod
    def describe(self) -> str:
        """The rule in plain words, to show in the cart."""


class StandardDelivery(DeliveryPolicy):
    """A flat charge, free once the goods reach a set amount."""

    def __init__(self, price: Money = Money(399), free_from: Money | None = Money(5000)) -> None:
        self.price = price
        self.free_from = free_from

    def cost(self, goods: Money) -> Money:
        if self.free_from is not None and goods >= self.free_from:
            return Money.zero()
        return self.price

    def describe(self) -> str:
        if self.free_from is None:
            return f"Delivery {self.price}"
        return f"Delivery {self.price}, free when you spend {self.free_from} or more"
