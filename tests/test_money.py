from decimal import Decimal

import pytest

from shop import Money, ValidationError


@pytest.mark.parametrize("text, pence", [
    ("12.99", 1299), ("£5", 500), (" 0.10 ", 10), (3, 300), (Decimal("1.5"), 150), ("-2.00", -200),
])
def test_from_pounds(text, pence):
    assert Money.from_pounds(text) == Money(pence)


@pytest.mark.parametrize("bad", ["12.999", "ten", "", "NaN", "Infinity"])
def test_from_pounds_turns_away_bad_amounts(bad):
    with pytest.raises(ValidationError):
        Money.from_pounds(bad)


def test_floats_are_not_allowed():
    with pytest.raises(ValidationError, match="not a float"):
        Money.from_pounds(0.1)


@pytest.mark.parametrize("bad", [1.5, "100", True, None])
def test_pence_must_be_a_whole_number(bad):
    with pytest.raises(ValidationError):
        Money(bad)


def test_adding_and_taking_away():
    assert Money(1000) + Money(250) == Money(1250)
    assert Money(1000) - Money(250) == Money(750)
    assert (Money(100) - Money(300)).is_negative()


def test_times_a_whole_number_either_way_round():
    assert Money(799) * 3 == Money(2397)
    assert 3 * Money(799) == Money(2397)


def test_cant_multiply_by_a_float_or_bool():
    with pytest.raises(TypeError):
        Money(100) * 1.5
    with pytest.raises(TypeError):
        Money(100) * True


def test_percent_rounds_half_a_penny_up():
    assert Money(1000).percent(10) == Money(100)
    assert Money(1005).percent(10) == Money(101)     # 100.5p becomes 101p
    assert Money(999).percent(Decimal("12.5")) == Money(125)


def test_comparing():
    assert Money(100) < Money(200)
    assert max(Money(5), Money(50)) == Money(50)


def test_showing_money():
    assert str(Money(1234567)) == "£12,345.67"
    assert str(Money(5)) == "£0.05"
    assert str(Money(-250)) == "-£2.50"
    assert Money.zero().pounds == Decimal("0")
    assert Money(1999).pounds == Decimal("19.99")
