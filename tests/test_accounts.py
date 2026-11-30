from datetime import datetime, timedelta, timezone

import pytest

from shop import (
    AccountService,
    Address,
    AuthError,
    InMemoryAccountStore,
    PasswordHasher,
    SqliteAccountStore,
    ValidationError,
    password_problems,
    token_hash,
)

HOME = Address("1 High Street", "Ipswich", "IP1 1AA")
PASSWORD = "correct horse 42"


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def accounts(store_kind, db, customers, clock):
    store = InMemoryAccountStore() if store_kind == "memory" else SqliteAccountStore(db)
    return AccountService(customers, store, PasswordHasher(rounds=1000), clock,
                          admin_emails=[" Boss@Example.com "])


def test_password_problems_are_listed_together():
    assert password_problems("short") == ["at least 10 characters", "a number"]
    assert password_problems("1234567890") == ["a letter"]
    assert password_problems(PASSWORD) == []


def test_hashing():
    hasher = PasswordHasher(rounds=1000)
    first, second = hasher.hash(PASSWORD), hasher.hash(PASSWORD)
    assert first != second                         # different salt each time
    assert first.startswith("pbkdf2_sha256$1000$")
    assert PASSWORD not in first
    assert hasher.verify(PASSWORD, first)
    assert not hasher.verify("wrong password 1", first)


def test_real_hasher_is_slow_on_purpose():
    assert PasswordHasher().rounds == 600_000


def test_token_hash():
    assert token_hash("abc") == token_hash("abc") != token_hash("abd")
    assert len(token_hash("abc")) == 64


def test_sign_up_and_log_in(accounts):
    ron = accounts.sign_up("Ronaldo", "ron@example.com", PASSWORD, HOME)
    assert accounts.has_account(ron)
    token, expires_at = accounts.log_in("RON@example.com", PASSWORD)
    assert len(token) > 40
    assert expires_at == datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)
    assert accounts.customer_for(token) == ron


def test_sign_up_checks_the_password(accounts):
    with pytest.raises(ValidationError, match="needs at least 10 characters, a number"):
        accounts.sign_up("Ronaldo", "ron@example.com", "short", HOME)


def test_one_account_per_email_and_guests_cant_be_taken_over(accounts, customers):
    from .conftest import make_customer
    customers.add(make_customer("Guest", "guest@example.com"))
    with pytest.raises(ValidationError, match="guest@example.com is already used"):
        accounts.sign_up("Someone", "Guest@example.com", PASSWORD, HOME)


def test_wrong_password_and_unknown_email_get_the_same_answer(accounts, customers):
    from .conftest import make_customer
    accounts.sign_up("Ronaldo", "ron@example.com", PASSWORD, HOME)
    guest = customers.add(make_customer("Guest", "guest@example.com"))
    assert not accounts.has_account(guest)
    for email, password in [("ron@example.com", "wrong password 1"),
                            ("nobody@example.com", PASSWORD),
                            ("guest@example.com", PASSWORD)]:
        with pytest.raises(AuthError, match="That email and password don't match"):
            accounts.log_in(email, password)


@pytest.mark.parametrize("token", [None, "", "made-up-token"])
def test_no_token_or_a_made_up_one(accounts, token):
    with pytest.raises(AuthError, match="Please log in first"):
        accounts.customer_for(token)


def test_log_in_runs_out(accounts, clock):
    accounts.sign_up("Ronaldo", "ron@example.com", PASSWORD, HOME)
    token, _ = accounts.log_in("ron@example.com", PASSWORD)
    clock.now += timedelta(hours=11, minutes=59)
    accounts.customer_for(token)
    clock.now += timedelta(minutes=1)
    with pytest.raises(AuthError, match="has run out"):
        accounts.customer_for(token)
    with pytest.raises(AuthError, match="Please log in first"):   # and it's gone now
        accounts.customer_for(token)


def test_log_out(accounts):
    accounts.sign_up("Ronaldo", "ron@example.com", PASSWORD, HOME)
    token, _ = accounts.log_in("ron@example.com", PASSWORD)
    other, _ = accounts.log_in("ron@example.com", PASSWORD)     # another device
    accounts.log_out(token)
    with pytest.raises(AuthError):
        accounts.customer_for(token)
    accounts.customer_for(other)                                # still logged in there


def test_admins(accounts):
    boss = accounts.sign_up("Boss", "boss@example.com", PASSWORD, HOME)
    ron = accounts.sign_up("Ronaldo", "ron@example.com", PASSWORD, HOME)
    assert accounts.is_admin(boss)
    assert not accounts.is_admin(ron)


def test_tokens_are_stored_hashed(db, clock):
    from shop import SqliteCustomerRepository
    accounts = AccountService(SqliteCustomerRepository(db), SqliteAccountStore(db),
                              PasswordHasher(1000), clock)
    accounts.sign_up("Ronaldo", "ron@example.com", PASSWORD, HOME)
    token, _ = accounts.log_in("ron@example.com", PASSWORD)
    stored = db.query("SELECT token_hash FROM sessions")[0]["token_hash"]
    assert stored == token_hash(token) != token
