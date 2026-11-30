"""The shop's own errors.

Everything the shop raises on purpose comes from ShopError, so the parts
that talk to people (later the website) can catch one thing and show a
friendly message instead of a crash.
"""


class ShopError(Exception):
    """Base class for every error the shop raises on purpose."""


class ValidationError(ShopError):
    """A value doesn't make sense, like a negative price or an empty name."""


class NotFoundError(ShopError):
    """Something was asked for that doesn't exist, like an unknown product."""


class OutOfStockError(ShopError):
    """Someone wants more of a product than the shop has."""


class CartError(ShopError):
    """The cart can't do what was asked, like removing a product that isn't in it."""


class CheckoutError(ShopError):
    """An order can't be placed, like checking out an empty cart."""


class PaymentError(ShopError):
    """The payment didn't go through, like a declined card."""


class OrderError(ShopError):
    """An order can't change like that, like shipping a cancelled order."""


class AuthError(ShopError):
    """Not logged in, a wrong password, or a log in that has run out."""


class ForbiddenError(ShopError):
    """Logged in, but not allowed to do this, like a shopper trying to change prices."""
