"""Settings, and putting the whole shop together.

Settings come from environment variables, so the same code can use a test
database on one computer and the real one on another without changing.

    SHOP_DB=data/shop.db        where the database file lives (the default)
    SHOP_DB=memory              keep everything in memory, lost on restart
    SHOP_ADMIN_EMAILS=a@x.com   accounts with these emails are admins (comma separated)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterable, Mapping

from .accounts import AccountService, PasswordHasher
from .carts import CartStore
from .checkout import CheckoutService
from .customers import Address, Customer, CustomerRepository, clean_email
from .database import MEMORY, Database
from .delivery import StandardDelivery
from .discounts import AmountOff, DiscountCodes, FreeDelivery, PercentOff
from .exceptions import AuthError, NotFoundError, ValidationError
from .money import Money
from .orders import Order, OrderRepository
from .payments import FakePaymentGateway, PaymentGateway
from .products import ProductRepository
from .sample_data import load_sample_products
from .sqlite_store import (
    SqliteAccountStore,
    SqliteCustomerRepository,
    SqliteOrderRepository,
    SqliteProductRepository,
)

DEFAULT_DB = "data/shop.db"


@dataclass(frozen=True)
class Settings:
    database: str = DEFAULT_DB
    admin_emails: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        admins = tuple(e.strip() for e in env.get("SHOP_ADMIN_EMAILS", "").split(",") if e.strip())
        return cls(database=env.get("SHOP_DB", "").strip() or DEFAULT_DB, admin_emails=admins)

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
                 codes: DiscountCodes | None = None, admin_emails: Iterable[str] = (),
                 hasher: PasswordHasher | None = None) -> None:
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
        self.accounts = AccountService(self.customers, SqliteAccountStore(db), hasher,
                                       admin_emails=admin_emails)

    def customer_for_checkout(self, name: str, email: str, address: Address) -> Customer:
        """The customer with this email, or a new one. Lets people check out as a guest.

        An email that belongs to an account has to log in, so nobody can
        add orders to someone else's account.
        """
        found = self.customers.find_by_email(email)
        if found is None:
            return self.customers.add(Customer(name, email, address))
        if self.accounts.has_account(found):
            raise AuthError("That email has an account. Please log in to use it.")
        return found

    def order_for_email(self, order_id: int, email: str) -> Order:
        """Like a "track my order" page: the order number and the email must match.

        A wrong email gets the same answer as a wrong number, so nobody can
        find out which order numbers exist by guessing.
        """
        order = self.orders.find(order_id)
        customer = self.customers.find(order.customer_id) if order else None
        try:
            matches = customer is not None and customer.email == clean_email(email)
        except ValidationError:
            matches = False
        if not matches:
            raise NotFoundError(f"No order {order_id} for that email.")
        return order


def build_shop(settings: Settings, with_samples: bool = True) -> Shop:
    shop = Shop(Database(settings.database_path), admin_emails=settings.admin_emails)
    if with_samples:
        load_sample_products(shop.products)
    return shop
