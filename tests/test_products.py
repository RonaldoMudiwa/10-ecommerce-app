import pytest

from shop import (
    InMemoryProductRepository,
    Money,
    NotFoundError,
    OutOfStockError,
    ValidationError,
)

from .conftest import make_product


@pytest.mark.parametrize("sku", ["tent", "TENT 2", "-TENT", "TENT--2", "", "A" * 21])
def test_bad_skus_are_turned_away(sku):
    with pytest.raises(ValidationError, match="valid SKU"):
        make_product(sku=sku)


@pytest.mark.parametrize("field, value, message", [
    ("name", "  ", "needs a name"),
    ("category", "", "needs a category"),
    ("price", "0", "above £0.00"),
    ("stock", -1, "can't be -1"),
])
def test_product_checks_its_own_values(field, value, message):
    with pytest.raises(ValidationError, match=message):
        make_product(**{field: value})


def test_stock_must_be_a_whole_number():
    with pytest.raises(ValidationError):
        make_product(stock=2.5)


def test_can_be_bought(tent):
    assert tent.can_be_bought
    assert not tent.with_changes(stock=0).can_be_bought
    assert not tent.with_changes(active=False).can_be_bought


def test_check_available(tent):
    tent.check_available(5)
    with pytest.raises(OutOfStockError, match="only 5 of Two Person Tent left"):
        tent.check_available(6)
    with pytest.raises(OutOfStockError, match="Two Person Tent is out of stock"):
        tent.with_changes(stock=0).check_available(1)
    with pytest.raises(OutOfStockError, match="isn't sold any more"):
        tent.with_changes(active=False).check_available(1)


def test_with_changes_makes_a_checked_copy(tent):
    cheaper = tent.with_changes(price=Money.from_pounds("79.99"))
    assert cheaper.price == Money(7999)
    assert tent.price == Money(8999)
    with pytest.raises(ValidationError):
        tent.with_changes(stock=-3)


def test_sku_cant_be_changed(tent):
    assert tent.with_changes(sku="TENT-2P") == tent
    with pytest.raises(ValidationError, match="can't be changed"):
        tent.with_changes(sku="TENT-3P")


def test_add_find_and_get(products, tent):
    assert products.find("TENT-2P") == tent
    assert products.get("TENT-2P") == tent
    assert products.find("NOPE") is None
    with pytest.raises(NotFoundError, match="No product with SKU NOPE"):
        products.get("NOPE")


def test_sku_must_be_unique(products, tent):
    with pytest.raises(ValidationError, match="already used"):
        products.add(tent)


def test_update(products, tent):
    products.update(tent.with_changes(stock=1))
    assert products.get("TENT-2P").stock == 1
    with pytest.raises(NotFoundError):
        products.update(make_product(sku="NEW-1"))


def test_all_is_sorted_by_name_and_hides_inactive(products, tent):
    assert [p.name for p in products.all()] == ["Two Person Tent", "Walking Socks"]
    products.update(tent.with_changes(active=False))
    assert [p.sku for p in products.all()] == ["SOCK-01"]
    assert len(products.all(include_hidden=True)) == 2


def test_search_by_words_in_any_order(products):
    assert [p.sku for p in products.search("socks wool")] == ["SOCK-01"]
    assert [p.sku for p in products.search("TENT")] == ["TENT-2P"]
    assert len(products.search()) == 2
    assert products.search("hammock") == []


def test_search_by_category(products):
    assert [p.sku for p in products.search(category="camping")] == ["TENT-2P"]
    assert [p.sku for p in products.search("socks", category="Camping")] == []


def test_categories(products):
    assert products.categories() == ["Camping", "Clothing"]
    assert InMemoryProductRepository().categories() == []
