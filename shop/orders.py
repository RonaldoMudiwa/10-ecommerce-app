"""Orders: what was bought, by whom, for how much, and where it's up to."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum

from .customers import Address
from .exceptions import NotFoundError, OrderError, ValidationError
from .money import Money


class OrderStatus(Enum):
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

    def can_move_to(self, other: OrderStatus) -> bool:
        return other in _NEXT[self]


# Where each status can go next. A delivered parcel can't be "un-shipped",
# and a cancelled order stays cancelled. Like a parcel tracker that only
# moves forwards.
_NEXT = {
    OrderStatus.PAID: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


@dataclass(frozen=True)
class OrderLine:
    """One product in an order.

    The name and price are copied in when the order is placed. If the shop
    changes the price next week, this order still shows what was paid.
    """

    sku: str
    name: str
    unit_price: Money
    quantity: int

    @property
    def total(self) -> Money:
        return self.unit_price * self.quantity


@dataclass(frozen=True)
class Order:
    customer_id: int
    lines: tuple[OrderLine, ...]
    subtotal: Money
    discount: Money
    delivery: Money
    total: Money
    address: Address
    payment_id: str
    placed_at: datetime
    status: OrderStatus = OrderStatus.PAID
    discount_code: str | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.lines:
            raise ValidationError("An order needs at least one line.")
        if self.subtotal != sum((line.total for line in self.lines), Money.zero()):
            raise ValidationError("The order's subtotal doesn't match its lines.")
        if self.total != self.subtotal - self.discount + self.delivery:
            raise ValidationError("The order's total doesn't add up.")

    @property
    def item_count(self) -> int:
        return sum(line.quantity for line in self.lines)

    def move_to(self, status: OrderStatus) -> Order:
        """A copy with the new status. Raises OrderError if that move isn't allowed."""
        if not self.status.can_move_to(status):
            raise OrderError(f"Order {self.id} is {self.status.value} and can't be "
                             f"{status.value}.")
        return replace(self, status=status)

    def with_id(self, order_id: int) -> Order:
        return replace(self, id=order_id)


class OrderRepository(ABC):
    """Where orders are kept."""

    @abstractmethod
    def add(self, order: Order) -> Order:
        """Save a new order and give back a copy with its id."""

    @abstractmethod
    def find(self, order_id: int) -> Order | None:
        """The order with this id, or None."""

    @abstractmethod
    def set_status(self, order_id: int, status: OrderStatus) -> None:
        """Save an order's new status. Only the status can change after an order is placed."""

    @abstractmethod
    def for_customer(self, customer_id: int) -> list[Order]:
        """One customer's orders, newest first."""

    def get(self, order_id: int) -> Order:
        order = self.find(order_id)
        if order is None:
            raise NotFoundError(f"No order with id {order_id}.")
        return order


class InMemoryOrderRepository(OrderRepository):
    def __init__(self) -> None:
        self._orders: dict[int, Order] = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def add(self, order: Order) -> Order:
        with self._lock:
            saved = order.with_id(self._next_id)
            self._orders[saved.id] = saved
            self._next_id += 1
        return saved

    def find(self, order_id: int) -> Order | None:
        return self._orders.get(order_id)

    def set_status(self, order_id: int, status: OrderStatus) -> None:
        with self._lock:
            order = self.get(order_id)
            self._orders[order_id] = replace(order, status=status)

    def for_customer(self, customer_id: int) -> list[Order]:
        mine = [o for o in self._orders.values() if o.customer_id == customer_id]
        return sorted(mine, key=lambda o: o.id, reverse=True)
