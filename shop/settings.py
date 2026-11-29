"""Settings, and putting the whole shop together.

Settings come from environment variables, so the same code can use a test
database on one computer and the real one on another without changing.

    SHOP_DB=data/shop.db        where the database file lives (the default)
    SHOP_DB=memory              keep everything in memory, lost on restart
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

from .carts import CartStore
from .checkout import CheckoutService
from .customers import Address, Customer, CustomerRepository
from .database import MEMORY, Database
from .delivery import StandardDelivery
from .discounts import AmountOff, DiscountCodes, FreeDelivery, PercentOff
from .money import Money
from .orders import OrderRepository
from .payments import FakePaymentGateway, PaymentGateway
from .products import ProductRepository
from .sample_data import load_sample_products
from .sqlite_store import SqliteCustomerRepository, SqliteOrderRepository, SqliteProductRepository

DEFAULT_DB = "data/shop.db"


@dataclass(frozen=True)
class Settings:
    database: str = DEFAULT_DB

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        return cls(database=env.get("SHOP_DB", "").strip() or DEFAULT_DB)

    @property
    def database_path(self) -> str:
        return MEMORY if self.database.lower() == "memory" else self.database


def default_codes() -> DiscountCodes:
    """The made up codes the demo shop accepts."""
    return DiscountCodes([
        PercentOff("SAVE10", 10),
        AmountOff("WELCOME5", Money(500), min_spend=Money(3000)),
        FreeDelivery("SHIPFREE"),
    ])


class Shop:
    """Every part of the shop in one place, so the web app only needs this."""

    def __init__(self, db: Database, payments: PaymentGateway | None = None,
                 codes: DiscountCodes | None = None) -> None:
        self.db = db
        self.products: ProductRepository = SqliteProductRepository(db)
        self.customers: CustomerRepository = SqliteCustomerRepository(db)
        self.orders: OrderRepository = SqliteOrderRepository(db)
        self.payments = payments or FakePaymentGateway()
        self.codes = codes or default_codes()
        self.delivery = StandardDelivery()
        self.carts = CartStore()
        self.checkout = CheckoutService(self.products, self.orders, self.payments, self.codes,
                                        self.delivery, atomic=db.transaction)

    def customer_for_checkout(self, name: str, email: str, address: Address) -> Customer:
        """The customer with this email, or a new one. Lets people check out as a guest."""
        found = self.customers.find_by_email(email)
        return found or self.customers.add(Customer(name, email, address))


def build_shop(settings: Settings, with_samples: bool = True) -> Shop:
    shop = Shop(Database(settings.database_path))
    if with_samples:
        load_sample_products(shop.products)
    return shop
