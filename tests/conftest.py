"""Things many tests share."""

import pytest

from shop import (
    Address,
    Customer,
    Database,
    InMemoryCustomerRepository,
    InMemoryProductRepository,
    Money,
    Product,
    SqliteCustomerRepository,
    SqliteProductRepository,
)


def make_product(sku="TENT-2P", name="Two Person Tent", price="89.99", category="Camping",
                 stock=5, **extra) -> Product:
    return Product(sku, name, Money.from_pounds(price), category, stock, **extra)


def make_customer(name="Ronaldo Test", email="ron@example.com", **extra) -> Customer:
    return Customer(name, email, Address("1 High Street", "Ipswich", "IP1 1AA"), **extra)


@pytest.fixture
def tent() -> Product:
    return make_product()


@pytest.fixture
def socks() -> Product:
    return make_product("SOCK-01", "Walking Socks", "7.50", "Clothing", 20,
                        description="Warm wool socks for long walks")


@pytest.fixture
def db():
    database = Database()
    yield database
    database.close()


# Every test that uses these runs twice: once with the memory store and once
# with SQLite. Both must follow the same rules, so either can be used.
@pytest.fixture(params=["memory", "sqlite"])
def store_kind(request):
    return request.param


@pytest.fixture
def products(store_kind, db, tent, socks):
    repo = InMemoryProductRepository() if store_kind == "memory" else SqliteProductRepository(db)
    repo.add(tent)
    repo.add(socks)
    return repo


@pytest.fixture
def customers(store_kind, db):
    if store_kind == "memory":
        return InMemoryCustomerRepository()
    return SqliteCustomerRepository(db)


@pytest.fixture
def orders(store_kind, db):
    from shop import InMemoryOrderRepository, SqliteOrderRepository
    return InMemoryOrderRepository() if store_kind == "memory" else SqliteOrderRepository(db)


@pytest.fixture
def shop():
    """A whole shop in memory, with the made up products."""
    from shop import PasswordHasher, Shop, load_sample_products
    # Few hashing rounds so the tests stay quick. The real shop uses 600,000.
    the_shop = Shop(Database(), admin_emails=["boss@example.com"],
                    hasher=PasswordHasher(rounds=1000))
    load_sample_products(the_shop.products)
    yield the_shop
    the_shop.db.close()


@pytest.fixture
def client(shop):
    from fastapi.testclient import TestClient

    from shop.app import create_app
    with TestClient(create_app(shop)) as test_client:
        yield test_client


GUEST = {"name": "Ronaldo", "email": "ron@example.com",
         "address": {"line1": "1 High Street", "town": "Ipswich", "postcode": "ip1 1aa"}}


PASSWORD = "correct horse 42"


def sign_up(client, email="ron@example.com", password=PASSWORD):
    return client.post("/api/accounts", json={"name": "Ronaldo", "email": email,
                                              "password": password, "address": GUEST["address"]})


def log_in(client, email="ron@example.com", password=PASSWORD) -> dict:
    """Signs up and logs in. Gives the header to send with each request."""
    sign_up(client, email, password)
    token = client.post("/api/login", json={"email": email, "password": password}).json()["token"]
    return {"Authorization": f"Bearer {token}"}
