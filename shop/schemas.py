"""What the API accepts and sends back, as Pydantic models.

These are the shapes of the JSON. FastAPI checks every request against
them before our code runs, so a quantity of "lots" gets a clear 422 error
straight away. They also build the /docs page.

Money goes out as text like "12.50", never as a float, so no pennies are
lost on the way.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from .cart import MAX_PER_PRODUCT, Cart
from .checkout import Quote
from .customers import Address
from .orders import Order
from .products import Product


class In(BaseModel):
    """Base for everything sent to the API. Unknown fields are refused,
    so a typo like "quantiy" isn't quietly ignored."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProductOut(BaseModel):
    sku: str
    name: str
    price: Decimal
    category: str
    description: str
    in_stock: int
    can_be_bought: bool

    @classmethod
    def of(cls, product: Product) -> ProductOut:
        return cls(sku=product.sku, name=product.name, price=product.price.pounds,
                   category=product.category, description=product.description,
                   in_stock=product.stock, can_be_bought=product.can_be_bought)


class ItemIn(In):
    sku: str = Field(min_length=1, max_length=20, examples=["TENT-2P"])
    quantity: int = Field(1, ge=1, le=MAX_PER_PRODUCT)


class QuantityIn(In):
    quantity: int = Field(ge=0, le=MAX_PER_PRODUCT, description="0 takes it out of the cart")


class LineOut(BaseModel):
    sku: str
    name: str
    unit_price: Decimal
    quantity: int
    total: Decimal


class CartOut(BaseModel):
    id: str
    lines: list[LineOut]
    item_count: int
    subtotal: Decimal
    discount: Decimal
    delivery: Decimal
    total: Decimal
    discount_code: str | None = None

    @classmethod
    def of(cls, cart_id: str, cart: Cart, quote: Quote | None) -> CartOut:
        """With a quote, prices are today's. An empty cart has no quote, so it's all 0."""
        zero = Decimal("0.00")
        lines = [LineOut(sku=l.sku, name=l.name, unit_price=l.unit_price.pounds,
                         quantity=l.quantity, total=l.total.pounds)
                 for l in (quote.lines if quote else ())]
        return cls(id=cart_id, lines=lines, item_count=cart.item_count,
                   subtotal=quote.subtotal.pounds if quote else zero,
                   discount=quote.discount.pounds if quote else zero,
                   delivery=quote.delivery.pounds if quote else zero,
                   total=quote.total.pounds if quote else zero,
                   discount_code=quote.discount_code if quote else None)


class AddressIn(In):
    line1: str = Field(min_length=1, max_length=100, examples=["1 High Street"])
    line2: str = Field("", max_length=100)
    town: str = Field(min_length=1, max_length=60, examples=["Ipswich"])
    postcode: str = Field(min_length=5, max_length=8, examples=["IP1 1AA"])

    def to_address(self) -> Address:
        return Address(self.line1, self.town, self.postcode, self.line2)


class AddressOut(BaseModel):
    line1: str
    line2: str
    town: str
    postcode: str

    @classmethod
    def of(cls, address: Address) -> AddressOut:
        return cls(line1=address.line1, line2=address.line2, town=address.town,
                   postcode=address.postcode)


class GuestIn(In):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=120, examples=["ron@example.com"])
    address: AddressIn


class CheckoutIn(In):
    cart_id: str = Field(min_length=1, max_length=64)
    customer: GuestIn
    payment_token: str = Field(min_length=1, max_length=100, examples=["tok_ok"],
                               description="From the payment company. tok_ok works in the demo")
    discount_code: str | None = Field(None, max_length=30)


class OrderOut(BaseModel):
    id: int
    status: str
    placed_at: datetime
    lines: list[LineOut]
    subtotal: Decimal
    discount: Decimal
    delivery: Decimal
    total: Decimal
    discount_code: str | None
    deliver_to: AddressOut

    @classmethod
    def of(cls, order: Order) -> OrderOut:
        lines = [LineOut(sku=l.sku, name=l.name, unit_price=l.unit_price.pounds,
                         quantity=l.quantity, total=l.total.pounds) for l in order.lines]
        return cls(id=order.id, status=order.status.value, placed_at=order.placed_at,
                   lines=lines, subtotal=order.subtotal.pounds, discount=order.discount.pounds,
                   delivery=order.delivery.pounds, total=order.total.pounds,
                   discount_code=order.discount_code, deliver_to=AddressOut.of(order.address))


class ErrorOut(BaseModel):
    """Every error has this shape."""

    detail: str
    code: str
    fields: list[dict] = []
