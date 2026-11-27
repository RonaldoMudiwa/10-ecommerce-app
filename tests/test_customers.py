import pytest

from shop import Address, NotFoundError, ValidationError, clean_email, clean_postcode

from .conftest import make_customer


@pytest.mark.parametrize("typed, kept", [
    ("ip12ab", "IP1 2AB"), (" sw17 0rg ", "SW17 0RG"), ("M1 1AE", "M1 1AE"), ("EC1A1BB", "EC1A 1BB"),
])
def test_postcodes_are_tidied(typed, kept):
    assert clean_postcode(typed) == kept


@pytest.mark.parametrize("bad", ["", "12345", "IP1", "IP1 2A", None])
def test_bad_postcodes(bad):
    with pytest.raises(ValidationError, match="isn't a UK postcode"):
        clean_postcode(bad)


def test_emails_are_tidied_and_checked():
    assert clean_email("  Ron@Example.COM ") == "ron@example.com"
    for bad in ("ron", "ron@", "@x.com", "ron @x.com", "ron@x", None):
        with pytest.raises(ValidationError, match="doesn't look like an email"):
            clean_email(bad)


def test_address():
    address = Address("Flat 2", "Ipswich", "ip4 1aa", line2="5 Park Road")
    assert address.postcode == "IP4 1AA"
    assert address.lines() == ["Flat 2", "5 Park Road", "Ipswich", "IP4 1AA"]
    assert Address("1 Road", "Leeds", "LS1 1AA").lines() == ["1 Road", "Leeds", "LS1 1AA"]
    with pytest.raises(ValidationError, match="first line and a town"):
        Address(" ", "Ipswich", "IP4 1AA")


def test_customer_checks_its_values():
    assert make_customer(email="RON@Example.com").email == "ron@example.com"
    with pytest.raises(ValidationError, match="needs a name"):
        make_customer(name="")


def test_add_gives_ids_in_order(customers):
    first = customers.add(make_customer())
    second = customers.add(make_customer("Sam", "sam@example.com"))
    assert (first.id, second.id) == (1, 2)
    assert customers.get(2) == second
    assert [c.name for c in customers.all()] == ["Ronaldo Test", "Sam"]


def test_email_must_be_unique_whatever_the_case(customers):
    customers.add(make_customer())
    with pytest.raises(ValidationError, match="already has an account"):
        customers.add(make_customer("Other", "RON@example.com"))


def test_find_by_email_ignores_case(customers):
    saved = customers.add(make_customer())
    assert customers.find_by_email(" Ron@Example.com") == saved
    assert customers.find_by_email("nobody@example.com") is None


def test_find_and_get_unknown(customers):
    assert customers.find(99) is None
    with pytest.raises(NotFoundError, match="No customer with id 99"):
        customers.get(99)


def test_update(customers):
    saved = customers.add(make_customer())
    moved = saved.with_changes(address=Address("9 New Road", "Ipswich", "IP2 9ZZ"))
    customers.update(moved)
    assert customers.get(saved.id).address.postcode == "IP2 9ZZ"


def test_update_cant_steal_an_email(customers):
    customers.add(make_customer())
    sam = customers.add(make_customer("Sam", "sam@example.com"))
    with pytest.raises(ValidationError, match="already has an account"):
        customers.update(sam.with_changes(email="ron@example.com"))
    customers.update(sam.with_changes(name="Samuel"))   # keeping your own email is fine


def test_update_unknown(customers):
    with pytest.raises(NotFoundError):
        customers.update(make_customer(id=42))
