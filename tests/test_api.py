from decimal import Decimal

import pytest

from .conftest import GUEST


@pytest.fixture
def cart_id(client):
    return client.post("/api/carts").json()["id"]


def add(client, cart_id, sku, quantity=1):
    return client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": quantity})


def checkout(client, cart_id, token="tok_ok", code=None, guest=GUEST):
    return client.post("/api/orders", json={"cart_id": cart_id, "customer": guest,
                                            "payment_token": token, "discount_code": code})


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_list_and_search_products(client):
    everything = client.get("/api/products").json()
    assert len(everything) == 12
    tent = next(p for p in everything if p["sku"] == "TENT-2P")
    assert tent["price"] == "89.99"                  # money is text, not a float
    assert [p["sku"] for p in client.get("/api/products", params={"q": "tent"}).json()] == \
        ["TENT-4P", "TENT-2P"]
    footwear = client.get("/api/products", params={"category": "footwear"}).json()
    assert {p["sku"] for p in footwear} == {"BOOT-W", "SHOE-T"}


def test_one_product_and_categories(client, shop):
    assert client.get("/api/products/sock-01").json()["name"] == "Walking Socks"
    map_case = client.get("/api/products/MAP-OS").json()
    assert (map_case["in_stock"], map_case["can_be_bought"]) == (0, False)
    assert client.get("/api/categories").json() == ["Accessories", "Camping", "Clothing", "Footwear"]


def test_hidden_and_unknown_products_are_not_found(client, shop):
    shop.products.update(shop.products.get("TENT-4P").with_changes(active=False))
    for sku in ("TENT-4P", "NOPE"):
        response = client.get(f"/api/products/{sku}")
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"


def test_new_cart_is_empty(client):
    response = client.post("/api/carts")
    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"/api/carts/{body['id']}"
    assert (body["lines"], body["item_count"], body["total"]) == ([], 0, "0.00")


def test_add_change_and_remove(client, cart_id):
    body = add(client, cart_id, "tent-2p").json()
    assert body["lines"][0]["name"] == "Two Person Tent"
    body = add(client, cart_id, "SOCK-01", 2).json()
    assert (body["subtotal"], body["delivery"], body["total"]) == ("104.99", "0.00", "104.99")
    body = client.put(f"/api/carts/{cart_id}/items/TENT-2P", json={"quantity": 0}).json()
    assert (body["subtotal"], body["delivery"], body["total"]) == ("15.00", "3.99", "18.99")
    body = client.delete(f"/api/carts/{cart_id}/items/SOCK-01").json()
    assert body["item_count"] == 0


def test_cart_with_a_code(client, cart_id):
    add(client, cart_id, "TENT-2P")
    body = client.get(f"/api/carts/{cart_id}", params={"code": "save10"}).json()
    assert (body["discount"], body["total"], body["discount_code"]) == ("9.00", "80.99", "SAVE10")
    bad = client.get(f"/api/carts/{cart_id}", params={"code": "FREEMONEY"})
    assert bad.status_code == 422
    assert "isn't a valid discount code" in bad.json()["detail"]


@pytest.mark.parametrize("sku, quantity, status, code", [
    ("TENT-4P", 5, 409, "out_of_stock"),
    ("MAP-OS", 1, 409, "out_of_stock"),
    ("NOPE", 1, 404, "not_found"),
    ("SOCK-01", 11, 422, "invalid"),
    ("SOCK-01", 0, 422, "invalid"),
])
def test_adding_things_that_cant_be_added(client, cart_id, sku, quantity, status, code):
    response = add(client, cart_id, sku, quantity)
    assert response.status_code == status
    assert response.json()["code"] == code


def test_errors_say_which_field(client, cart_id):
    response = client.post(f"/api/carts/{cart_id}/items", json={"sku": "X", "quantiy": 2})
    body = response.json()
    assert response.status_code == 422
    assert body["detail"] == "Please check: quantiy."
    assert body["fields"][0]["field"] == "quantiy"


def test_cart_errors(client, cart_id):
    assert client.get("/api/carts/nope").status_code == 404
    response = client.delete(f"/api/carts/{cart_id}/items/SOCK-01")
    assert (response.status_code, response.json()["code"]) == (422, "cart")


def test_place_an_order(client, cart_id, shop):
    add(client, cart_id, "BOOT-W")
    add(client, cart_id, "SOCK-01", 3)
    response = checkout(client, cart_id, code="save10")
    assert response.status_code == 201
    order = response.json()
    assert response.headers["location"] == f"/api/orders/{order['id']}"
    assert (order["subtotal"], order["discount"], order["total"]) == ("141.50", "14.15", "127.35")
    assert order["status"] == "paid"
    assert order["deliver_to"]["postcode"] == "IP1 1AA"
    assert shop.products.get("BOOT-W").stock == 7
    # The cart is used up.
    assert client.get(f"/api/carts/{cart_id}").status_code == 404


def test_look_up_an_order_needs_the_right_email(client, cart_id):
    add(client, cart_id, "SOCK-01")
    order_id = checkout(client, cart_id).json()["id"]
    found = client.get(f"/api/orders/{order_id}", params={"email": "RON@example.com"})
    assert Decimal(found.json()["total"]) == Decimal("11.49")
    for email in ("sam@example.com", "not an email"):
        wrong = client.get(f"/api/orders/{order_id}", params={"email": email})
        assert wrong.status_code == 404
    assert client.get("/api/orders/999", params={"email": "ron@example.com"}).status_code == 404


def test_declined_card(client, cart_id, shop):
    add(client, cart_id, "SOCK-01")
    response = checkout(client, cart_id, token="tok_declined")
    assert (response.status_code, response.json()["code"]) == (402, "payment_failed")
    assert shop.products.get("SOCK-01").stock == 60
    assert client.get(f"/api/carts/{cart_id}").json()["item_count"] == 1   # cart kept


def test_empty_cart_and_bad_details(client, cart_id):
    response = checkout(client, cart_id)
    assert (response.status_code, response.json()["code"]) == (422, "checkout")
    add(client, cart_id, "SOCK-01")
    bad = dict(GUEST, address=dict(GUEST["address"], postcode="12345"))
    response = checkout(client, cart_id, guest=bad)
    assert (response.status_code, response.json()["code"]) == (422, "invalid")
    assert "isn't a UK postcode" in response.json()["detail"]


def test_unknown_url_and_wrong_method(client):
    assert client.get("/api/nothing").json()["code"] == "not_found"
    response = client.delete("/api/products")
    assert (response.status_code, response.json()["code"]) == (405, "http_error")


def test_a_bug_never_shows_its_details(shop):
    from fastapi.testclient import TestClient

    from shop.app import create_app

    def broken(*args, **kwargs):
        raise RuntimeError("secret database password in this message")
    shop.products.search = broken
    with TestClient(create_app(shop), raise_server_exceptions=False) as client:
        response = client.get("/api/products")
    assert response.status_code == 500
    assert "secret" not in response.text
    assert response.json()["code"] == "server_error"


def test_create_app_without_a_shop_has_the_sample_products():
    from fastapi.testclient import TestClient

    from shop.app import create_app
    with TestClient(create_app()) as client:
        assert len(client.get("/api/products").json()) == 12


def test_status_for_an_unlisted_error():
    from shop import ShopError
    from shop.errors import status_for
    assert status_for(ShopError("odd")) == (400, "shop_error")
