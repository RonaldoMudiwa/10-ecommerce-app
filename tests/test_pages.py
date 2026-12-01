import pytest

ADDRESS = {"name": "Ronaldo", "email": "ron@example.com", "line1": "1 High Street",
           "town": "Ipswich", "postcode": "ip1 1aa", "payment_token": "tok_ok"}


def add(client, sku="SOCK-01", quantity="1"):
    return client.post("/cart/add", data={"sku": sku, "quantity": quantity})


def test_shop_front_lists_everything(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "12 products" in page.text
    assert "Two Person Tent" in page.text and "£89.99" in page.text
    assert "no real money is taken" in page.text


def test_search_and_category(client):
    page = client.get("/", params={"q": "tent"})
    assert "2 products" in page.text and "Walking Socks" not in page.text
    page = client.get("/", params={"category": "Footwear"})
    assert "2 products" in page.text and "<option selected>Footwear</option>" in page.text
    assert "Nothing matches" in client.get("/", params={"q": "hammock"}).text


def test_out_of_stock_has_no_add_button(client):
    page = client.get("/products/map-os")
    assert "Out of stock" in page.text
    assert 'action="/cart/add"' not in page.text


def test_product_page_and_not_found(client, shop):
    assert "12 in stock" in client.get("/products/TENT-2P").text
    shop.products.update(shop.products.get("TENT-4P").with_changes(active=False))
    for sku in ("TENT-4P", "NOPE"):
        page = client.get(f"/products/{sku}")
        assert page.status_code == 404
        assert "can&#39;t find that product" in page.text


def test_names_are_escaped(client, shop):
    from shop import Money, Product
    shop.products.add(Product("XSS-1", "<script>alert(1)</script>", Money(100), "Camping", 1))
    page = client.get("/")
    assert "<script>alert(1)</script>" not in page.text
    assert "&lt;script&gt;" in page.text


def test_add_to_cart_sets_a_safe_cookie_and_redirects(client):
    response = client.post("/cart/add", data={"sku": "SOCK-01"}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/cart"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_cart_page_shows_totals(client):
    add(client, "TENT-2P")
    add(client, "SOCK-01", "2")
    page = client.get("/cart")
    assert "Cart (3)" in page.text
    assert "£104.99" in page.text            # subtotal and total, free delivery
    assert "free when you spend £50.00" in page.text


def test_cart_with_a_code(client):
    add(client, "TENT-2P")
    page = client.get("/cart", params={"code": "save10"})
    assert "Discount (SAVE10)" in page.text and "-£9.00" in page.text
    assert 'href="/checkout?code=save10"' in page.text
    bad = client.get("/cart", params={"code": "NOPE"})
    assert bad.status_code == 422
    assert "isn&#39;t a valid discount code" in bad.text
    assert "£89.99" in bad.text              # the cart still shows, without the code


def test_update_and_remove(client):
    add(client, "SOCK-01")
    client.post("/cart/update", data={"sku": "SOCK-01", "quantity": "4"})
    assert "Cart (4)" in client.get("/cart").text
    client.post("/cart/remove", data={"sku": "sock-01"})
    client.post("/cart/remove", data={"sku": "SOCK-01"})       # twice is fine
    assert "Your cart is empty" in client.get("/cart").text


@pytest.mark.parametrize("sku, quantity, status, message", [
    ("TENT-4P", "9", 409, "only 4 of Family Tent left"),
    ("SOCK-01", "lots", 422, "isn&#39;t a whole number"),
    ("NOPE", "1", 404, "No product with SKU NOPE"),
])
def test_cart_problems_are_explained(client, sku, quantity, status, message):
    page = add(client, sku, quantity)
    assert page.status_code == status
    assert message in page.text


def test_updating_with_no_cart(client):
    page = client.post("/cart/update", data={"sku": "SOCK-01", "quantity": "1"})
    assert page.status_code == 422
    assert "isn&#39;t in your cart" in page.text


def test_empty_cart_cant_check_out(client):
    assert client.get("/checkout", follow_redirects=False).headers["location"] == "/cart"
    response = client.post("/checkout", data=ADDRESS, follow_redirects=False)
    assert response.headers["location"] == "/cart"


def test_checkout_page(client):
    add(client, "SOCK-01", "2")
    page = client.get("/checkout")
    assert "total to pay <strong>£18.99</strong>" in page.text
    assert "Pay £18.99" in page.text
    page = client.get("/checkout", params={"code": "shipfree"})
    assert "(with SHIPFREE)" in page.text
    assert client.get("/checkout", params={"code": "NOPE"}).status_code == 422


def test_place_an_order(client, shop):
    add(client, "BOOT-W")
    add(client, "SOCK-01", "3")
    page = client.post("/checkout", data=dict(ADDRESS, code="SAVE10"))
    assert page.status_code == 200
    assert "Thank you, your order is placed!" in page.text
    assert "Total paid</th><th class=\"money\">£127.35" in page.text
    assert "IP1 1AA" in page.text
    assert shop.products.get("BOOT-W").stock == 7
    # The cart is gone, so pressing refresh can't place it twice.
    assert "Your cart is empty" in client.get("/cart").text
    again = client.post("/checkout", data=ADDRESS, follow_redirects=False)
    assert again.status_code == 303


def test_declined_card_keeps_what_was_typed(client, shop):
    add(client)
    page = client.post("/checkout", data=dict(ADDRESS, payment_token="tok_declined"))
    assert page.status_code == 402
    assert "declined" in page.text
    assert 'value="1 High Street"' in page.text
    assert shop.products.get("SOCK-01").stock == 60


def test_bad_postcode(client):
    add(client)
    page = client.post("/checkout", data=dict(ADDRESS, postcode="12345"))
    assert page.status_code == 422
    assert "isn&#39;t a UK postcode" in page.text


def test_checkout_error_when_the_code_stops_working(client, shop):
    # The code was fine on the cart page, but the shop removed it before they paid.
    add(client)
    shop.checkout.codes = type(shop.codes)()
    page = client.post("/checkout", data=dict(ADDRESS, code="SAVE10"))
    assert page.status_code == 422
    assert "isn&#39;t a valid discount code" in page.text
    assert 'value="Ronaldo"' in page.text


def test_track_an_order(client):
    add(client)
    client.post("/checkout", data=ADDRESS)
    assert "Order number" in client.get("/track").text
    page = client.post("/track", data={"order_id": " 1 ", "email": "RON@example.com"})
    assert "Order 1" in page.text and "Status: <strong>paid</strong>" in page.text
    for order_id, email in [("1", "sam@example.com"), ("x", "ron@example.com"),
                            ("2", "ron@example.com")]:
        wrong = client.post("/track", data={"order_id": order_id, "email": email})
        assert wrong.status_code in (404, 422)
        assert 'name="order_id"' in wrong.text
