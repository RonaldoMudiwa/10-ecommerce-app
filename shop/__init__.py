"""Full-Stack E-commerce App.

An online shop: products, a cart, checkout and orders, with a web API and
pages on top.

    from shop import Cart, Money, Product
"""

from .cart import MAX_PER_PRODUCT, Cart, CartLine
from .exceptions import CartError, NotFoundError, OutOfStockError, ShopError, ValidationError
from .money import Money
from .products import SKU_PATTERN, InMemoryProductRepository, Product, ProductRepository

__version__ = "0.1.0"

__all__ = [
    "Money",
    "Product",
    "ProductRepository",
    "InMemoryProductRepository",
    "SKU_PATTERN",
    "Cart",
    "CartLine",
    "MAX_PER_PRODUCT",
    "ShopError",
    "ValidationError",
    "NotFoundError",
    "OutOfStockError",
    "CartError",
    "__version__",
]
