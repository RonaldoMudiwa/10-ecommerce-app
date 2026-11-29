"""Money, stored as whole pennies.

Floats can't hold amounts like 0.10 exactly, so adding prices with them
can end up a penny out. Whole pennies are always exact.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .exceptions import ValidationError


@dataclass(frozen=True, order=True)
class Money:
    """An amount of money in pounds and pence. It can't be changed once made."""

    pence: int

    def __post_init__(self) -> None:
        # bool is a kind of int in Python, so it has to be turned away by name.
        if not isinstance(self.pence, int) or isinstance(self.pence, bool):
            raise ValidationError(f"Money needs whole pennies, not {self.pence!r}.")

    @classmethod
    def from_pounds(cls, amount: str | int | Decimal) -> Money:
        """Money("12.99") style: from pounds, with at most 2 decimal places."""
        if isinstance(amount, float):
            raise ValidationError("Give pounds as text or Decimal, not a float.")
        try:
            pounds = Decimal(str(amount).strip().lstrip("£"))
        except InvalidOperation:
            raise ValidationError(f"{amount!r} isn't an amount of money.") from None
        if not pounds.is_finite() or pounds != pounds.quantize(Decimal("0.01")):
            raise ValidationError(f"{amount!r} has more than 2 decimal places.")
        return cls(int(pounds * 100))

    @classmethod
    def zero(cls) -> Money:
        return cls(0)

    def __add__(self, other: Money) -> Money:
        return Money(self.pence + other.pence)

    def __sub__(self, other: Money) -> Money:
        return Money(self.pence - other.pence)

    def __mul__(self, times: int) -> Money:
        if not isinstance(times, int) or isinstance(times, bool):
            return NotImplemented
        return Money(self.pence * times)

    __rmul__ = __mul__

    def percent(self, rate: int | Decimal) -> Money:
        """rate% of this amount, rounded to the nearest penny (half a penny goes up)."""
        exact = Decimal(self.pence) * Decimal(rate) / 100
        return Money(int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))

    def is_negative(self) -> bool:
        return self.pence < 0

    @property
    def pounds(self) -> Decimal:
        """Like Decimal("12.50"), always with 2 decimal places."""
        return (Decimal(self.pence) / 100).quantize(Decimal("0.01"))

    def __str__(self) -> str:
        sign = "-" if self.pence < 0 else ""
        whole, pence = divmod(abs(self.pence), 100)
        return f"{sign}£{whole:,}.{pence:02d}"
