import pytest

from shop import Cart, CartError, Money, OutOfStockError, ValidationError


def test_new_cart_is_empty():
    cart = Cart()
    assert cart.is_empty()
    assert len(cart) == 0
    assert cart.item_count == 0
    assert cart.subtotal == Money.zero()


def test_adding_works_out_the_totals(tent, socks):
    cart = Cart()
    cart.add(tent)
    line = cart.add(socks, 3)
    assert line.total == Money(2250)
    assert cart.item_count == 4
    assert cart.subtotal == Money(8999 + 2250)
    assert [line.product.sku for line in cart.lines] == ["TENT-2P", "SOCK-01"]


def test_adding_again_adds_to_what_is_there(socks):
    cart = Cart()
    cart.add(socks, 2)
    cart.add(socks, 3)
    assert cart.quantity_of("SOCK-01") == 5
    assert len(cart) == 1


def test_cant_add_more_than_in_stock(tent):
    cart = Cart()
    cart.add(tent, 4)
    with pytest.raises(OutOfStockError):
        cart.add(tent, 2)
    assert cart.quantity_of("TENT-2P") == 4


def test_limit_per_product(socks):
    cart = Cart(max_per_product=3)
    with pytest.raises(CartError, match="up to 3 of Walking Socks"):
        cart.add(socks, 4)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, "2"])
def test_quantity_to_add_must_be_a_whole_number_above_0(socks, bad):
    with pytest.raises(ValidationError, match="at least 1"):
        Cart().add(socks, bad)


def test_set_quantity_keeps_the_line_in_its_place(tent, socks):
    cart = Cart()
    cart.add(tent)
    cart.add(socks)
    cart.set_quantity(tent, 2)
    assert [(l.product.sku, l.quantity) for l in cart.lines] == [("TENT-2P", 2), ("SOCK-01", 1)]


def test_set_quantity_to_0_takes_it_out(tent):
    cart = Cart()
    cart.add(tent)
    assert cart.set_quantity(tent, 0) is None
    assert cart.is_empty()


def test_set_quantity_needs_the_product_in_the_cart(tent):
    with pytest.raises(CartError, match="isn't in your cart"):
        Cart().set_quantity(tent, 1)
    with pytest.raises(ValidationError, match="at least 0"):
        Cart().set_quantity(tent, -1)


def test_remove_and_clear(tent, socks):
    cart = Cart()
    cart.add(tent)
    cart.add(socks)
    cart.remove("TENT-2P")
    assert cart.quantity_of("TENT-2P") == 0
    with pytest.raises(CartError):
        cart.remove("TENT-2P")
    cart.clear()
    assert cart.is_empty()
