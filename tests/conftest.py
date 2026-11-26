"""Things many tests share."""

import pytest

from shop import InMemoryProductRepository, Money, Product


def make_product(sku="TENT-2P", name="Two Person Tent", price="89.99", category="Camping",
                 stock=5, **extra) -> Product:
    return Product(sku, name, Money.from_pounds(price), category, stock, **extra)


@pytest.fixture
def tent() -> Product:
    return make_product()


@pytest.fixture
def socks() -> Product:
    return make_product("SOCK-01", "Walking Socks", "7.50", "Clothing", 20,
                        description="Warm wool socks for long walks")


@pytest.fixture
def products(tent, socks) -> InMemoryProductRepository:
    repo = InMemoryProductRepository()
    repo.add(tent)
    repo.add(socks)
    return repo
