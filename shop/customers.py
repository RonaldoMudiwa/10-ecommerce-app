"""Customers and their delivery addresses."""

from __future__ import annotations

import re
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace

from .exceptions import NotFoundError, ValidationError

# Simple checks. They catch typos, not every possible fake.
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
# A UK postcode, like "IP1 2AB" or "SW17 0RG". The space is optional when typed.
POSTCODE_PATTERN = re.compile(r"^([A-Z]{1,2}[0-9][A-Z0-9]?) ?([0-9][A-Z]{2})$")


def clean_email(email: str) -> str:
    """Trims spaces and makes it lower case, so Ron@X.com and ron@x.com match."""
    email = (email or "").strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise ValidationError(f"{email!r} doesn't look like an email address.")
    return email


def clean_postcode(postcode: str) -> str:
    """Upper case with one space in the right place: "ip12ab" becomes "IP1 2AB"."""
    match = POSTCODE_PATTERN.match((postcode or "").strip().upper())
    if not match:
        raise ValidationError(f"{postcode!r} isn't a UK postcode.")
    return f"{match.group(1)} {match.group(2)}"


@dataclass(frozen=True)
class Address:
    """Where an order gets delivered."""

    line1: str
    town: str
    postcode: str
    line2: str = ""

    def __post_init__(self) -> None:
        if not self.line1.strip() or not self.town.strip():
            raise ValidationError("An address needs a first line and a town.")
        # A frozen dataclass can't set its own fields the normal way, so this
        # is how the tidied up postcode gets saved.
        object.__setattr__(self, "postcode", clean_postcode(self.postcode))

    def lines(self) -> list[str]:
        """The address as it would go on an envelope."""
        return [part for part in (self.line1, self.line2, self.town, self.postcode) if part]


@dataclass(frozen=True)
class Customer:
    """Someone who shops with us. The id is given when they're first saved."""

    name: str
    email: str
    address: Address
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValidationError("A customer needs a name.")
        object.__setattr__(self, "email", clean_email(self.email))

    def with_changes(self, **changes) -> Customer:
        return replace(self, **changes)


class CustomerRepository(ABC):
    """Where customers are kept."""

    @abstractmethod
    def add(self, customer: Customer) -> Customer:
        """Save a new customer and give back a copy with its id.

        Raises ValidationError if the email is already used.
        """

    @abstractmethod
    def find(self, customer_id: int) -> Customer | None:
        """The customer with this id, or None."""

    @abstractmethod
    def find_by_email(self, email: str) -> Customer | None:
        """The customer with this email (any case), or None."""

    @abstractmethod
    def update(self, customer: Customer) -> Customer:
        """Save changes to a customer that already exists."""

    @abstractmethod
    def all(self) -> list[Customer]:
        """Every customer, oldest first."""

    def get(self, customer_id: int) -> Customer:
        customer = self.find(customer_id)
        if customer is None:
            raise NotFoundError(f"No customer with id {customer_id}.")
        return customer


class InMemoryCustomerRepository(CustomerRepository):
    """Keeps customers in a dictionary, for tests."""

    def __init__(self) -> None:
        self._customers: dict[int, Customer] = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def add(self, customer: Customer) -> Customer:
        with self._lock:
            if self._email_taken(customer.email):
                raise ValidationError(f"{customer.email} already has an account.")
            saved = customer.with_changes(id=self._next_id)
            self._customers[saved.id] = saved
            self._next_id += 1
        return saved

    def find(self, customer_id: int) -> Customer | None:
        return self._customers.get(customer_id)

    def find_by_email(self, email: str) -> Customer | None:
        email = email.strip().lower()
        return next((c for c in self._customers.values() if c.email == email), None)

    def update(self, customer: Customer) -> Customer:
        with self._lock:
            if customer.id not in self._customers:
                raise NotFoundError(f"No customer with id {customer.id}.")
            if self._email_taken(customer.email, ignore_id=customer.id):
                raise ValidationError(f"{customer.email} already has an account.")
            self._customers[customer.id] = customer
        return customer

    def all(self) -> list[Customer]:
        return [self._customers[key] for key in sorted(self._customers)]

    def _email_taken(self, email: str, ignore_id: int | None = None) -> bool:
        return any(c.email == email and c.id != ignore_id for c in self._customers.values())
