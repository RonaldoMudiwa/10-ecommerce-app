import importlib

import pytest

from shop import (
    MEMORY,
    Address,
    CartStore,
    NotFoundError,
    Settings,
    build_shop,
    default_codes,
)


def test_cart_store_gives_long_random_ids():
    store = CartStore()
    first, cart = store.create()
    second, _ = store.create()
    assert first != second and len(first) >= 20
    assert store.get(first) is cart
    assert len(store) == 2


def test_unknown_or_discarded_cart():
    store = CartStore()
    cart_id, _ = store.create()
    store.discard(cart_id)
    store.discard(cart_id)              # throwing it away twice is fine
    with pytest.raises(NotFoundError, match="doesn't exist or has expired"):
        store.get(cart_id)


def test_oldest_cart_goes_when_full():
    store = CartStore(max_carts=2)
    oldest, _ = store.create()
    store.create()
    store.create()
    assert len(store) == 2
    with pytest.raises(NotFoundError):
        store.get(oldest)


def test_settings_from_the_environment():
    assert Settings.from_env({}).database == "data/shop.db"
    assert Settings.from_env({"SHOP_DB": "  "}).database == "data/shop.db"
    assert Settings.from_env({"SHOP_DB": "Memory"}).database_path == MEMORY
    assert Settings.from_env({"SHOP_DB": "x/shop.db"}).database_path == "x/shop.db"


def test_build_shop_saves_to_a_file(tmp_path):
    path = tmp_path / "shop.db"
    shop = build_shop(Settings(str(path)))
    assert len(shop.products.all()) == 12          # out of stock products are still listed
    shop.db.close()
    empty = build_shop(Settings("memory"), with_samples=False)
    assert empty.products.all() == []


def test_default_codes():
    codes = default_codes()
    assert codes.get("welcome5").description == "£5.00 off when you spend £30.00 or more"


def test_guest_checkout_reuses_a_customer_with_the_same_email(shop):
    home = Address("1 High Street", "Ipswich", "IP1 1AA")
    first = shop.customer_for_checkout("Ronaldo", "ron@example.com", home)
    again = shop.customer_for_checkout("Ron", "RON@example.com", home)
    assert first.id == again.id
    assert len(shop.customers.all()) == 1


def test_main_builds_the_app_from_settings(monkeypatch):
    monkeypatch.setenv("SHOP_DB", "memory")
    import shop.main
    module = importlib.reload(shop.main)
    assert module.app.state.shop.products.find("TENT-2P") is not None
