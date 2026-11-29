"""Keeping shoppers' carts while they browse.

Each cart gets a long random id, like a cloakroom ticket. Whoever has the
ticket can use the cart, and nobody can guess someone else's.
"""

from __future__ import annotations

import secrets
import threading

from .cart import Cart
from .exceptions import NotFoundError


class CartStore:
    """Carts by id, kept in memory.

    Carts are only kept while the server runs, like baskets in a real shop:
    if the shop shuts, the baskets are emptied. Orders, which matter, are
    saved in the database.
    """

    def __init__(self, max_carts: int = 10_000) -> None:
        self._carts: dict[str, Cart] = {}
        self.max_carts = max_carts
        self._lock = threading.Lock()

    def create(self) -> tuple[str, Cart]:
        cart_id = secrets.token_urlsafe(16)
        with self._lock:
            if len(self._carts) >= self.max_carts:
                # Stops someone filling the server's memory with empty carts.
                # The oldest cart goes first (a dict remembers the order things went in).
                self._carts.pop(next(iter(self._carts)))
            self._carts[cart_id] = Cart()
        return cart_id, self._carts[cart_id]

    def get(self, cart_id: str) -> Cart:
        cart = self._carts.get(cart_id)
        if cart is None:
            raise NotFoundError("That cart doesn't exist or has expired.")
        return cart

    def discard(self, cart_id: str) -> None:
        with self._lock:
            self._carts.pop(cart_id, None)

    def __len__(self) -> int:
        return len(self._carts)
