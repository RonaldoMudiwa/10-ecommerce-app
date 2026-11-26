"""Products the shop sells, and where they're kept."""

from __future__ import annotations

import re
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace

from .exceptions import NotFoundError, OutOfStockError, ValidationError
from .money import Money

# Like "TENT-2P" or "SOCK-01": capital letters, numbers and dashes.
SKU_PATTERN = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")


@dataclass(frozen=True)
class Product:
    """One thing the shop sells.

    The sku is the shop's own code for it. It never changes, so orders can
    point to it even if the name or price does.
    """

    sku: str
    name: str
    price: Money
    category: str
    stock: int = 0
    description: str = ""
    active: bool = True

    def __post_init__(self) -> None:
        if not SKU_PATTERN.match(self.sku or "") or len(self.sku) > 20:
            raise ValidationError(f"{self.sku!r} isn't a valid SKU, try something like TENT-2P.")
        if not self.name.strip():
            raise ValidationError("A product needs a name.")
        if not self.category.strip():
            raise ValidationError("A product needs a category.")
        if self.price.pence <= 0:
            raise ValidationError(f"{self.name} needs a price above £0.00.")
        if not isinstance(self.stock, int) or self.stock < 0:
            raise ValidationError(f"Stock for {self.name} can't be {self.stock!r}.")

    @property
    def can_be_bought(self) -> bool:
        return self.active and self.stock > 0

    def check_available(self, quantity: int) -> None:
        """Raise an error unless this many can be bought right now."""
        if not self.active:
            raise OutOfStockError(f"{self.name} isn't sold any more.")
        if self.stock == 0:
            raise OutOfStockError(f"Sorry, {self.name} is out of stock.")
        if quantity > self.stock:
            raise OutOfStockError(f"Sorry, only {self.stock} of {self.name} left.")

    def with_changes(self, **changes) -> Product:
        """A copy with some fields changed. The checks run again on the copy."""
        if "sku" in changes and changes["sku"] != self.sku:
            raise ValidationError("A product's SKU can't be changed.")
        return replace(self, **changes)


class ProductRepository(ABC):
    """Where products are kept. Tests use the memory one, the shop uses a database."""

    @abstractmethod
    def add(self, product: Product) -> Product:
        """Save a new product. Raises ValidationError if the SKU is taken."""

    @abstractmethod
    def find(self, sku: str) -> Product | None:
        """The product with this SKU, or None."""

    @abstractmethod
    def update(self, product: Product) -> Product:
        """Save changes to a product that already exists."""

    @abstractmethod
    def all(self, include_hidden: bool = False) -> list[Product]:
        """Every product, sorted by name. Hidden (inactive) ones only if asked."""

    def get(self, sku: str) -> Product:
        """Like find(), but raises NotFoundError instead of giving None."""
        product = self.find(sku)
        if product is None:
            raise NotFoundError(f"No product with SKU {sku}.")
        return product

    def search(self, text: str = "", category: str | None = None) -> list[Product]:
        """Products for sale whose name or description has the text in it."""
        words = text.lower().split()
        found = []
        for product in self.all():
            haystack = f"{product.name} {product.description}".lower()
            if category and product.category.lower() != category.lower():
                continue
            if all(word in haystack for word in words):
                found.append(product)
        return found

    def categories(self) -> list[str]:
        return sorted({product.category for product in self.all()})


class InMemoryProductRepository(ProductRepository):
    """Keeps products in a dictionary. Quick, and gone when the program stops."""

    def __init__(self) -> None:
        self._products: dict[str, Product] = {}
        # The website will serve several people at once, so changes take turns.
        self._lock = threading.Lock()

    def add(self, product: Product) -> Product:
        with self._lock:
            if product.sku in self._products:
                raise ValidationError(f"SKU {product.sku} is already used.")
            self._products[product.sku] = product
        return product

    def find(self, sku: str) -> Product | None:
        return self._products.get(sku)

    def update(self, product: Product) -> Product:
        with self._lock:
            if product.sku not in self._products:
                raise NotFoundError(f"No product with SKU {product.sku}.")
            self._products[product.sku] = product
        return product

    def all(self, include_hidden: bool = False) -> list[Product]:
        products = [p for p in self._products.values() if include_hidden or p.active]
        return sorted(products, key=lambda p: (p.name.lower(), p.sku))
