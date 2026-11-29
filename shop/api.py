"""The web API: which URL does what.

    GET    /api/products                  list or search products
    GET    /api/products/{sku}            one product
    GET    /api/categories                every category
    POST   /api/carts                     a new, empty cart -> 201
    GET    /api/carts/{id}?code=SAVE10    the cart, priced with today's prices
    POST   /api/carts/{id}/items          add a product
    PUT    /api/carts/{id}/items/{sku}    change how many (0 takes it out)
    DELETE /api/carts/{id}/items/{sku}    take it out
    POST   /api/orders                    check out -> 201
    GET    /api/orders/{id}?email=...     look up an order

Each function is short on purpose. It reads the request, asks the shop to
do the work, and turns the answer into JSON. The rules live in the shop,
not here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response, status

from .cart import Cart
from .customers import clean_email
from .exceptions import NotFoundError, ValidationError
from .schemas import (
    CartOut,
    CheckoutIn,
    ErrorOut,
    ItemIn,
    OrderOut,
    ProductOut,
    QuantityIn,
)
from .settings import Shop

ERRORS = {code: {"model": ErrorOut} for code in (404, 409, 422)}

router = APIRouter(prefix="/api", responses=ERRORS)


def get_shop(request: Request) -> Shop:
    """Hands each endpoint the one shared shop. FastAPI calls this through Depends()."""
    return request.app.state.shop


def cart_out(shop: Shop, cart_id: str, cart: Cart, code: str | None = None) -> CartOut:
    quote = None if cart.is_empty() else shop.checkout.quote(cart, code)
    return CartOut.of(cart_id, cart, quote)


@router.get("/products", response_model=list[ProductOut], tags=["products"])
def list_products(q: str = Query("", max_length=100, description="Words in the name or description"),
                  category: str | None = Query(None, max_length=40),
                  shop: Shop = Depends(get_shop)) -> list[ProductOut]:
    return [ProductOut.of(p) for p in shop.products.search(q, category)]


@router.get("/products/{sku}", response_model=ProductOut, tags=["products"])
def get_product(sku: str, shop: Shop = Depends(get_shop)) -> ProductOut:
    product = shop.products.get(sku.upper())
    if not product.active:
        # A hidden product looks the same as one that never existed.
        raise NotFoundError(f"No product with SKU {product.sku}.")
    return ProductOut.of(product)


@router.get("/categories", response_model=list[str], tags=["products"])
def list_categories(shop: Shop = Depends(get_shop)) -> list[str]:
    return shop.products.categories()


@router.post("/carts", status_code=status.HTTP_201_CREATED, response_model=CartOut, tags=["cart"])
def create_cart(response: Response, shop: Shop = Depends(get_shop)) -> CartOut:
    cart_id, cart = shop.carts.create()
    response.headers["Location"] = f"/api/carts/{cart_id}"
    return cart_out(shop, cart_id, cart)


@router.get("/carts/{cart_id}", response_model=CartOut, tags=["cart"])
def get_cart(cart_id: str, code: str | None = Query(None, max_length=30),
             shop: Shop = Depends(get_shop)) -> CartOut:
    return cart_out(shop, cart_id, shop.carts.get(cart_id), code)


@router.post("/carts/{cart_id}/items", response_model=CartOut, tags=["cart"])
def add_item(cart_id: str, body: ItemIn, shop: Shop = Depends(get_shop)) -> CartOut:
    cart = shop.carts.get(cart_id)
    cart.add(shop.products.get(body.sku.upper()), body.quantity)
    return cart_out(shop, cart_id, cart)


@router.put("/carts/{cart_id}/items/{sku}", response_model=CartOut, tags=["cart"])
def change_item(cart_id: str, sku: str, body: QuantityIn,
                shop: Shop = Depends(get_shop)) -> CartOut:
    cart = shop.carts.get(cart_id)
    cart.set_quantity(shop.products.get(sku.upper()), body.quantity)
    return cart_out(shop, cart_id, cart)


@router.delete("/carts/{cart_id}/items/{sku}", response_model=CartOut, tags=["cart"])
def remove_item(cart_id: str, sku: str, shop: Shop = Depends(get_shop)) -> CartOut:
    cart = shop.carts.get(cart_id)
    cart.remove(sku.upper())
    return cart_out(shop, cart_id, cart)


@router.post("/orders", status_code=status.HTTP_201_CREATED, response_model=OrderOut,
             responses={402: {"model": ErrorOut, "description": "The payment didn't go through"}},
             tags=["orders"])
def place_order(body: CheckoutIn, response: Response, shop: Shop = Depends(get_shop)) -> OrderOut:
    cart = shop.carts.get(body.cart_id)
    guest = body.customer
    address = guest.address.to_address()
    customer = shop.customer_for_checkout(guest.name, guest.email, address)
    order = shop.checkout.place_order(cart, customer, body.payment_token, body.discount_code,
                                      address)
    # The cart is used up, so it's thrown away.
    shop.carts.discard(body.cart_id)
    response.headers["Location"] = f"/api/orders/{order.id}"
    return OrderOut.of(order)


@router.get("/orders/{order_id}", response_model=OrderOut, tags=["orders"])
def get_order(order_id: int, email: str = Query(max_length=120,
                                                description="The email the order was placed with"),
              shop: Shop = Depends(get_shop)) -> OrderOut:
    """Like a shop's "track my order" page: you need the order number and the email.

    A wrong email gets the same answer as a wrong number, so nobody can find
    out which order numbers exist by guessing.
    """
    order = shop.orders.find(order_id)
    customer = shop.customers.find(order.customer_id) if order else None
    try:
        matches = customer is not None and customer.email == clean_email(email)
    except ValidationError:
        matches = False
    if not matches:
        raise NotFoundError(f"No order {order_id} for that email.")
    return OrderOut.of(order)
