import pytest

from shop import AmountOff, DiscountCodes, FreeDelivery, Money, PercentOff, ValidationError


def test_percent_off():
    code = PercentOff("save10", 10)
    assert code.code == "SAVE10"
    assert code.amount_off(Money(4999)) == Money(500)       # 499.9p rounds to 500p
    assert code.description == "10% off"
    assert not code.free_delivery


def test_amount_off_never_goes_below_nothing():
    code = AmountOff("FIVER", Money(500))
    assert code.amount_off(Money(2000)) == Money(500)
    assert code.amount_off(Money(300)) == Money(300)
    assert code.description == "£5.00 off"


def test_minimum_spend():
    code = AmountOff("BIG20", Money(2000), min_spend=Money(10000))
    assert code.description == "£20.00 off when you spend £100.00 or more"
    with pytest.raises(ValidationError, match="BIG20 needs a spend of at least £100.00"):
        code.amount_off(Money(9999))
    assert code.amount_off(Money(10000)) == Money(2000)


def test_free_delivery_takes_nothing_off_the_goods():
    code = FreeDelivery("SHIPFREE", min_spend=Money(2000))
    assert code.free_delivery
    assert code.amount_off(Money(2500)) == Money.zero()
    assert code.description == "Free delivery when you spend £20.00 or more"


@pytest.mark.parametrize("make", [
    lambda: PercentOff("SAVE 10", 10),
    lambda: PercentOff("", 10),
    lambda: PercentOff("ZERO", 0),
    lambda: PercentOff("TOOMUCH", 101),
    lambda: AmountOff("NOTHING", Money(0)),
])
def test_bad_codes_are_turned_away(make):
    with pytest.raises(ValidationError):
        make()


def test_codes_work_in_any_case():
    codes = DiscountCodes([PercentOff("SAVE10", 10), FreeDelivery("SHIPFREE")])
    assert len(codes) == 2
    assert codes.get(" save10 ").percent == 10
    with pytest.raises(ValidationError, match="'NOPE' isn't a valid discount code"):
        codes.get("NOPE")
    with pytest.raises(ValidationError, match="already exists"):
        codes.add(AmountOff("Save10", Money(100)))
