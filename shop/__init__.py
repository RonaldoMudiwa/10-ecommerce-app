"""Full-Stack E-commerce App.

An online shop: products, a cart, checkout and orders, with a web API and
pages on top.

    from shop import Cart, Money, Product
"""

from .accounts import (
    AccountService,
    AccountStore,
    InMemoryAccountStore,
    PasswordHasher,
    password_problems,
    token_hash,
)
from .cart import MAX_PER_PRODUCT, Cart, CartLine
from .carts import CartStore
from .customers import (
    Address,
    Customer,
    CustomerRepository,
    InMemoryCustomerRepository,
    clean_email,
    clean_postcode,
)
from .checkout import CheckoutService, Quote
from .database import MEMORY, MIGRATIONS, Database
from .delivery import DeliveryPolicy, StandardDelivery
from .discounts import AmountOff, Discount, DiscountCodes, FreeDelivery, PercentOff
from .exceptions import (
    AuthError,
    CartError,
    CheckoutError,
    ForbiddenError,
    NotFoundError,
    OrderError,
    OutOfStockError,
    PaymentError,
    ShopError,
    ValidationError,
)
from .money import Money
from .orders import InMemoryOrderRepository, Order, OrderLine, OrderRepository, OrderStatus
from .payments import FakePaymentGateway, Payment, PaymentGateway
from .products import SKU_PATTERN, InMemoryProductRepository, Product, ProductRepository
from .sample_data import load_sample_products, sample_products
from .settings import Settings, Shop, build_shop, default_codes
from .sqlite_store import (
    SqliteAccountStore,
    SqliteCustomerRepository,
    SqliteOrderRepository,
    SqliteProductRepository,
)

__version__ = "0.5.0"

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
    "Order",
    "OrderLine",
    "OrderStatus",
    "OrderRepository",
    "InMemoryOrderRepository",
    "SqliteOrderRepository",
    "Discount",
    "PercentOff",
    "AmountOff",
    "FreeDelivery",
    "DiscountCodes",
    "DeliveryPolicy",
    "StandardDelivery",
    "Payment",
    "PaymentGateway",
    "FakePaymentGateway",
    "CheckoutService",
    "CartStore",
    "AccountService",
    "AccountStore",
    "InMemoryAccountStore",
    "SqliteAccountStore",
    "PasswordHasher",
    "password_problems",
    "token_hash",
    "Shop",
    "Settings",
    "build_shop",
    "default_codes",
    "Quote",
    "ShopError",
    "ValidationError",
    "NotFoundError",
    "OutOfStockError",
    "CartError",
    "CheckoutError",
    "PaymentError",
    "OrderError",
    "AuthError",
    "ForbiddenError",
    "__version__",
]
