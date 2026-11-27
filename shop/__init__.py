"""Full-Stack E-commerce App.

An online shop: products, a cart, checkout and orders, with a web API and
pages on top.

    from shop import Cart, Money, Product
"""

from .cart import MAX_PER_PRODUCT, Cart, CartLine
from .customers import (
    Address,
    Customer,
    CustomerRepository,
    InMemoryCustomerRepository,
    clean_email,
    clean_postcode,
)
from .database import MEMORY, MIGRATIONS, Database
from .exceptions import CartError, NotFoundError, OutOfStockError, ShopError, ValidationError
from .money import Money
from .products import SKU_PATTERN, InMemoryProductRepository, Product, ProductRepository
from .sample_data import load_sample_products, sample_products
from .sqlite_store import SqliteCustomerRepository, SqliteProductRepository

__version__ = "0.2.0"

__all__ = [
    "Money",
    "Product",
    "ProductRepository",
    "InMemoryProductRepository",
    "SKU_PATTERN",
    "SqliteProductRepository",
    "sample_products",
    "load_sample_products",
    "Address",
    "Customer",
    "CustomerRepository",
    "InMemoryCustomerRepository",
    "SqliteCustomerRepository",
    "clean_email",
    "clean_postcode",
    "Database",
    "MEMORY",
    "MIGRATIONS",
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
