"""The shopping cart."""

from __future__ import annotations

from dataclasses import dataclass

from .exceptions import CartError, ValidationError
from .money import Money
from .products import Product

# Stops one person buying up all the stock by mistake (or on purpose).
MAX_PER_PRODUCT = 10


@dataclass(frozen=True)
class CartLine:
    """One product in the cart and how many of it."""

    product: Product
    quantity: int

    @property
    def total(self) -> Money:
        return self.product.price * self.quantity


class Cart:
    """What a shopper wants to buy.

    The cart checks stock when things are added, but stock can still run
    out before they pay. That's why checkout checks everything again.
    """

    def __init__(self, max_per_product: int = MAX_PER_PRODUCT) -> None:
        self._lines: dict[str, CartLine] = {}
        self.max_per_product = max_per_product

    def add(self, product: Product, quantity: int = 1) -> CartLine:
        """Put some of a product in the cart, on top of any already there."""
        self._check_quantity(quantity, allow_zero=False)
        already = self.quantity_of(product.sku)
        return self._set(product, already + quantity)

    def set_quantity(self, product: Product, quantity: int) -> CartLine | None:
        """Change how many of a product are in the cart. 0 takes it out."""
        self._check_quantity(quantity, allow_zero=True)
        if product.sku not in self._lines:
            raise CartError(f"{product.name} isn't in your cart.")
        if quantity == 0:
            self.remove(product.sku)
            return None
        return self._set(product, quantity)

    def remove(self, sku: str) -> None:
        if self._lines.pop(sku, None) is None:
            raise CartError(f"{sku} isn't in your cart.")

    def clear(self) -> None:
        self._lines.clear()

    def quantity_of(self, sku: str) -> int:
        line = self._lines.get(sku)
        return line.quantity if line else 0

    @property
    def lines(self) -> list[CartLine]:
        """The lines in the order they were first added."""
        return list(self._lines.values())

    @property
    def item_count(self) -> int:
        """How many items in total, e.g. 2 tents and 3 socks is 5."""
        return sum(line.quantity for line in self._lines.values())

    @property
    def subtotal(self) -> Money:
        """The cost of everything before any discount or delivery."""
        return sum((line.total for line in self._lines.values()), Money.zero())

    def is_empty(self) -> bool:
        return not self._lines

    def __len__(self) -> int:
        return len(self._lines)

    def _set(self, product: Product, quantity: int) -> CartLine:
        if quantity > self.max_per_product:
            raise CartError(f"You can buy up to {self.max_per_product} of {product.name}.")
        product.check_available(quantity)
        # A dict keeps its order, so replacing a line keeps its place in the cart.
        line = CartLine(product, quantity)
        self._lines[product.sku] = line
        return line

    @staticmethod
    def _check_quantity(quantity: int, allow_zero: bool) -> None:
        lowest = 0 if allow_zero else 1
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < lowest:
            raise ValidationError(f"Quantity must be a whole number of at least {lowest}.")
