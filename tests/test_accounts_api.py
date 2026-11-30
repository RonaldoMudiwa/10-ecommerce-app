import pytest

from .conftest import GUEST, PASSWORD, log_in, sign_up


@pytest.fixture
def ron(client):
    return log_in(client)


@pytest.fixture
def boss(client):
    return log_in(client, "boss@example.com")


def cart_with(client, sku="SOCK-01", quantity=1):
    cart_id = client.post("/api/carts").json()["id"]
    client.post(f"/api/carts/{cart_id}/items", json={"sku": sku, "quantity": quantity})
    return cart_id


def my_checkout(client, headers, **extra):
    body = {"cart_id": cart_with(client), "payment_token": "tok_ok", **extra}
    return client.post("/api/me/checkout", json=body, headers=headers)


def test_sign_up(client):
    response = sign_up(client)
    assert response.status_code == 201
    body = response.json()
    assert (body["email"], body["is_admin"]) == ("ron@example.com", False)
    assert "password" not in response.text


def test_sign_up_problems(client):
    response = sign_up(client, password="short")
    assert (response.status_code, response.json()["code"]) == (422, "invalid")
    assert "a number" in response.json()["detail"]
    sign_up(client)
    assert "is already used" in sign_up(client).json()["detail"]


def test_log_in_and_who_am_i(client, ron):
    me = client.get("/api/me", headers=ron).json()
    assert (me["name"], me["address"]["postcode"]) == ("Ronaldo", "IP1 1AA")


def test_wrong_password(client):
    sign_up(client)
    response = client.post("/api/login", json={"email": "ron@example.com",
                                                "password": "wrong password 1"})
    assert (response.status_code, response.json()["code"]) == (401, "not_logged_in")
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"},
                                     {"Authorization": "Basic abc"}])
def test_me_needs_a_good_token(client, headers):
    response = client.get("/api/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "Please log in first."


def test_log_out(client, ron):
    assert client.post("/api/logout", headers=ron).status_code == 204
    assert client.get("/api/me", headers=ron).status_code == 401


def test_checkout_when_logged_in(client, ron):
    response = my_checkout(client, ron, discount_code="SHIPFREE")
    assert response.status_code == 201
    order = response.json()
    assert (order["total"], order["deliver_to"]["town"]) == ("7.50", "Ipswich")
    gift = {"line1": "5 Park Road", "town": "Colchester", "postcode": "CO1 1AA"}
    other = my_checkout(client, ron, address=gift).json()
    assert other["deliver_to"]["postcode"] == "CO1 1AA"
    orders = client.get("/api/me/orders", headers=ron).json()
    assert [o["id"] for o in orders] == [other["id"], order["id"]]


def test_guest_checkout_cant_use_an_accounts_email(client, ron):
    body = {"cart_id": cart_with(client), "customer": GUEST, "payment_token": "tok_ok"}
    response = client.post("/api/orders", json=body)
    assert response.status_code == 401
    assert "Please log in to use it" in response.json()["detail"]


def test_cancel_my_order_puts_the_stock_back(client, ron, shop):
    order_id = my_checkout(client, ron).json()["id"]
    assert shop.products.get("SOCK-01").stock == 59
    response = client.post(f"/api/me/orders/{order_id}/cancel", headers=ron)
    assert response.json()["status"] == "cancelled"
    assert shop.products.get("SOCK-01").stock == 60
    again = client.post(f"/api/me/orders/{order_id}/cancel", headers=ron)
    assert (again.status_code, again.json()["code"]) == (409, "order_status")


def test_cant_see_or_cancel_someone_elses_order(client, ron):
    order_id = my_checkout(client, ron).json()["id"]
    sam = log_in(client, "sam@example.com")
    response = client.post(f"/api/me/orders/{order_id}/cancel", headers=sam)
    assert response.status_code == 404
    assert client.get("/api/me/orders", headers=sam).json() == []


def test_shoppers_cant_use_admin_pages(client, ron):
    response = client.post("/api/admin/orders/1/ship", headers=ron)
    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
    assert client.post("/api/admin/orders/1/ship").status_code == 401


def test_admin_adds_and_changes_products(client, boss):
    new = {"sku": "tarp-01", "name": "Tarp", "price": "24.99", "category": "Camping", "stock": 3}
    response = client.post("/api/admin/products", json=new, headers=boss)
    assert response.status_code == 201
    assert response.json()["sku"] == "TARP-01"
    changed = client.patch("/api/admin/products/TARP-01",
                           json={"price": "19.99", "stock": 10}, headers=boss).json()
    assert (changed["price"], changed["in_stock"]) == ("19.99", 10)
    client.patch("/api/admin/products/TARP-01", json={"active": False}, headers=boss)
    assert client.get("/api/products/TARP-01").status_code == 404
    duplicate = client.post("/api/admin/products", json=new, headers=boss)
    assert "already used" in duplicate.json()["detail"]


def test_admin_ships_delivers_and_cancels(client, ron, boss, shop):
    first = my_checkout(client, ron).json()["id"]
    second = my_checkout(client, ron).json()["id"]
    assert client.get(f"/api/admin/orders/{first}", headers=boss).json()["status"] == "paid"
    assert client.post(f"/api/admin/orders/{first}/ship", headers=boss).json()["status"] == "shipped"
    delivered = client.post(f"/api/admin/orders/{first}/deliver", headers=boss).json()
    assert delivered["status"] == "delivered"
    assert client.post(f"/api/admin/orders/{second}/cancel", headers=boss).json()["status"] == \
        "cancelled"
    assert str(shop.payments.taken()) == "£11.49"      # £7.50 socks + £3.99 delivery
