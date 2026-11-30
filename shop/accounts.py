"""Customer accounts: passwords, logging in and out, and admins.

The same ideas as Week 4's authentication system, kept small:
passwords are hashed and salted, log in tokens are random, and only a
hash of each token is stored.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Callable, Iterable

from .checkout import utc_now
from .customers import Address, Customer, CustomerRepository, clean_email
from .exceptions import AuthError, ValidationError

MIN_PASSWORD = 10


def password_problems(password: str) -> list[str]:
    """Everything wrong with a password, all at once, so people can fix it in one go."""
    problems = []
    if len(password) < MIN_PASSWORD:
        problems.append(f"at least {MIN_PASSWORD} characters")
    if not any(c.isalpha() for c in password):
        problems.append("a letter")
    if not any(c.isdigit() for c in password):
        problems.append("a number")
    return problems


class PasswordHasher:
    """Turns a password into a hash that can be checked but not reversed.

    A hash is like a fingerprint: you can check if a finger matches, but
    you can't rebuild the finger from the print. The salt is a random bit
    added to each password, so two people with the same password get
    different hashes. Doing it hundreds of thousands of times makes
    guessing slow for an attacker, but it's still quick for one log in.
    """

    def __init__(self, rounds: int = 600_000) -> None:
        self.rounds = rounds

    def hash(self, password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, self.rounds)
        return f"pbkdf2_sha256${self.rounds}${salt.hex()}${digest.hex()}"

    def verify(self, password: str, stored: str) -> bool:
        _, rounds, salt, expected = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        # compare_digest takes the same time however many letters match,
        # so the answer's timing gives nothing away.
        return hmac.compare_digest(digest.hex(), expected)


def token_hash(token: str) -> str:
    """Only this is stored. If the database leaked, the tokens still couldn't be used."""
    return hashlib.sha256(token.encode()).hexdigest()


class AccountStore(ABC):
    """Where password hashes and log in sessions are kept."""

    @abstractmethod
    def save_password(self, customer_id: int, password_hash: str) -> None: ...

    @abstractmethod
    def password_hash(self, customer_id: int) -> str | None:
        """None means the customer has no account (they only checked out as a guest)."""

    @abstractmethod
    def add_session(self, hashed_token: str, customer_id: int, expires_at: datetime) -> None: ...

    @abstractmethod
    def find_session(self, hashed_token: str) -> tuple[int, datetime] | None:
        """The customer id and expiry time, or None."""

    @abstractmethod
    def end_session(self, hashed_token: str) -> None: ...


class InMemoryAccountStore(AccountStore):
    def __init__(self) -> None:
        self._passwords: dict[int, str] = {}
        self._sessions: dict[str, tuple[int, datetime]] = {}
        self._lock = threading.Lock()

    def save_password(self, customer_id: int, password_hash: str) -> None:
        with self._lock:
            self._passwords[customer_id] = password_hash

    def password_hash(self, customer_id: int) -> str | None:
        return self._passwords.get(customer_id)

    def add_session(self, hashed_token: str, customer_id: int, expires_at: datetime) -> None:
        with self._lock:
            self._sessions[hashed_token] = (customer_id, expires_at)

    def find_session(self, hashed_token: str) -> tuple[int, datetime] | None:
        return self._sessions.get(hashed_token)

    def end_session(self, hashed_token: str) -> None:
        with self._lock:
            self._sessions.pop(hashed_token, None)


class AccountService:
    """Signing up, logging in and out, and checking who's logged in."""

    def __init__(self, customers: CustomerRepository, store: AccountStore,
                 hasher: PasswordHasher | None = None, clock: Callable[[], datetime] | None = None,
                 session_length: timedelta = timedelta(hours=12),
                 admin_emails: Iterable[str] = ()) -> None:
        self.customers = customers
        self.store = store
        self.hasher = hasher or PasswordHasher()
        self.clock = clock or utc_now
        self.session_length = session_length
        self.admin_emails = {clean_email(email) for email in admin_emails}
        # Used when the email is unknown, so a wrong email takes as long as a
        # wrong password. Otherwise the timing would show which emails have accounts.
        self._dummy_hash = self.hasher.hash(secrets.token_hex(8))

    def sign_up(self, name: str, email: str, password: str, address: Address) -> Customer:
        problems = password_problems(password)
        if problems:
            raise ValidationError("Your password needs " + ", ".join(problems) + ".")
        if self.customers.find_by_email(email) is not None:
            # A real shop would email a link to prove the address is yours,
            # so a guest's past orders can't be taken over by someone else.
            raise ValidationError(f"{clean_email(email)} is already used. Try logging in.")
        customer = self.customers.add(Customer(name, email, address))
        self.store.save_password(customer.id, self.hasher.hash(password))
        return customer

    def has_account(self, customer: Customer) -> bool:
        return self.store.password_hash(customer.id) is not None

    def log_in(self, email: str, password: str) -> tuple[str, datetime]:
        """Gives back a new token and when it runs out."""
        customer = self.customers.find_by_email(email)
        stored = self.store.password_hash(customer.id) if customer else None
        # The same message either way, so nobody can find out who has an account.
        if not self.hasher.verify(password, stored or self._dummy_hash) or stored is None:
            raise AuthError("That email and password don't match.")
        token = secrets.token_urlsafe(32)
        expires_at = self.clock() + self.session_length
        self.store.add_session(token_hash(token), customer.id, expires_at)
        return token, expires_at

    def customer_for(self, token: str | None) -> Customer:
        """The logged in customer for this token. Raises AuthError if there isn't one."""
        if not token:
            raise AuthError("Please log in first.")
        hashed = token_hash(token)
        session = self.store.find_session(hashed)
        if session is None:
            raise AuthError("Please log in first.")
        customer_id, expires_at = session
        if self.clock() >= expires_at:
            self.store.end_session(hashed)
            raise AuthError("Your log in has run out. Please log in again.")
        return self.customers.get(customer_id)

    def log_out(self, token: str) -> None:
        self.store.end_session(token_hash(token))

    def is_admin(self, customer: Customer) -> bool:
        return customer.email in self.admin_emails
