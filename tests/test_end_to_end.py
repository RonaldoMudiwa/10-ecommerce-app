"""End to end tests: the whole shop, built the way main.py builds it.

The other tests check each part on its own. These go through the shop the
way real people would, with a real database file, then "restart" the
shop to check what should be kept is kept.
"""

import pytest
from fastapi.testclient import TestClient

from shop import PasswordHasher, Settings, Shop, build_shop, load_sample_products
from shop.app import create_app

from .conftest import GUEST, PASSWORD


def open_shop(path, admins=("boss@example.com",)) -> Shop:
    """Like build_shop(), with quick password hashing for tests."""
    shop = build_shop(Settings(str(path), admins), with_samples=False)
    shop.accounts.hasher = PasswordHasher(rounds=1000)
    load_sample_products(shop.products)
    return shop


@pytest.fixture
def db_file(tmp_path):
    return tmp_path / "data" / "shop.db"


def test_a_guest_shops_on_the_website(db_file):
    shop = open_shop(db_file)
    with TestClient(create_app(shop)) as browser:
        assert "Family Tent" in browser.get("/", params={"q": "family"}).text
        browser.post("/cart/add", data={"sku": "TENT-4P"})
        browser.post("/cart/add", data={"sku": "TORCH-H", "quantity": "2"})
        cart = browser.get("/cart", params={"code": "WELCOME5"}).text
        # £249.00 + 2 x £19.99 = £288.98, minus £5 = £283.98, free delivery
        assert "£288.98" in cart and "-£5.00" in cart and "£283.98" in cart
        thanks = browser.post("/checkout", data={
            "name": "Ronaldo", "email": "ron@example.com", "line1": "1 High Street",
            "town": "Ipswich", "postcode": "IP1 1AA", "payment_token": "tok_ok",
            "code": "WELCOME5"}).text
        assert "Your order number is <strong>1</strong>" in thanks
        tracked = browser.post("/track", data={"order_id": "1", "email": "ron@example.com"})
        assert "£283.98" in tracked.text
    assert shop.products.get("TENT-4P").stock == 3
    assert str(shop.payments.taken()) == "£283.98"
    shop.db.close()


def test_a_customer_and_an_admin_use_the_api(db_file):
    shop = open_shop(db_file)
    with TestClient(create_app(shop)) as api:
        def log_in(email):
            api.post("/api/accounts", json={"name": email.split("@")[0], "email": email,
                                            "password": PASSWORD, "address": GUEST["address"]})
            token = api.post("/api/login", json={"email": email, "password": PASSWORD})
            return {"Authorization": f"Bearer {token.json()['token']}"}

        ron, boss = log_in("ron@example.com"), log_in("boss@example.com")

        # The admin puts the stove on sale and adds a new product.
        api.patch("/api/admin/products/STOVE-1", json={"price": "29.99"}, headers=boss)
        api.post("/api/admin/products", headers=boss, json={
            "sku": "MUG-01", "name": "Enamel Mug", "price": "8.50", "category": "Camping",
            "stock": 2})

        # Ron buys them.
        cart_id = api.post("/api/carts").json()["id"]
        api.post(f"/api/carts/{cart_id}/items", json={"sku": "STOVE-1"})
        api.post(f"/api/carts/{cart_id}/items", json={"sku": "MUG-01", "quantity": 2})
        order = api.post("/api/me/checkout", headers=ron,
                         json={"cart_id": cart_id, "payment_token": "tok_ok"}).json()
        # £29.99 + 2 x £8.50 = £46.99, under £50, so £3.99 delivery.
        assert (order["subtotal"], order["delivery"], order["total"]) == \
            ("46.99", "3.99", "50.98")

        # The mugs are sold out now.
        another = api.post("/api/carts").json()["id"]
        sold_out = api.post(f"/api/carts/{another}/items", json={"sku": "MUG-01"})
        assert sold_out.json()["code"] == "out_of_stock"

        # The admin ships it, so Ron can't cancel any more.
        api.post(f"/api/admin/orders/{order['id']}/ship", headers=boss)
        cancel = api.post(f"/api/me/orders/{order['id']}/cancel", headers=ron)
        assert cancel.json()["code"] == "order_status"
        assert api.get("/api/me/orders", headers=ron).json()[0]["status"] == "shipped"
    shop.db.close()


def test_a_restart_keeps_orders_accounts_and_stock_but_not_carts(db_file):
    shop = open_shop(db_file)
    with TestClient(create_app(shop)) as api:
        api.post("/api/accounts", json={"name": "Ronaldo", "email": "ron@example.com",
                                        "password": PASSWORD, "address": GUEST["address"]})
        token = api.post("/api/login", json={"email": "ron@example.com",
                                             "password": PASSWORD}).json()["token"]
        cart_id = api.post("/api/carts").json()["id"]
        api.post(f"/api/carts/{cart_id}/items", json={"sku": "BOOT-W", "quantity": 2})
        api.post("/api/me/checkout", headers={"Authorization": f"Bearer {token}"},
                 json={"cart_id": cart_id, "payment_token": "tok_ok"})
        half_full = api.post("/api/carts").json()["id"]
        api.post(f"/api/carts/{half_full}/items", json={"sku": "SOCK-01"})
    shop.db.close()

    restarted = open_shop(db_file)
    with TestClient(create_app(restarted)) as api:
        headers = {"Authorization": f"Bearer {token}"}
        orders = api.get("/api/me/orders", headers=headers).json()
        assert [o["total"] for o in orders] == ["238.00"]
        # Loading the sample products again didn't reset the stock.
        assert api.get("/api/products/BOOT-W").json()["in_stock"] == 6
        assert api.get(f"/api/carts/{half_full}").status_code == 404
    restarted.db.close()
