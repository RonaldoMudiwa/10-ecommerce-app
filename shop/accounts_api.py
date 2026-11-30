"""Endpoints for accounts, a shopper's own orders, and admins.

    POST /api/accounts                    sign up -> 201
    POST /api/login                       log in, get a token
    POST /api/logout                      log out -> 204
    GET  /api/me                          who am I?
    GET  /api/me/orders                   my orders, newest first
    POST /api/me/orders/{id}/cancel       cancel my order, if it hasn't shipped
    POST /api/me/checkout                 check out with my saved details -> 201

    POST  /api/admin/products             add a product -> 201        (admins only)
    PATCH /api/admin/products/{sku}       change price, stock, hide it...
    GET   /api/admin/orders/{id}          any order
    POST  /api/admin/orders/{id}/ship     ship, deliver or cancel any order
    POST  /api/admin/orders/{id}/deliver
    POST  /api/admin/orders/{id}/cancel

After logging in, send the token in a header with every request:
    Authorization: Bearer <token>
Like a wristband at a festival: show it at the door, no need to buy a
ticket again.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .api import get_shop
from .customers import Customer
from .exceptions import ForbiddenError, NotFoundError
from .orders import Order
from .schemas import (
    CustomerOut,
    ErrorOut,
    LogInIn,
    MyCheckoutIn,
    OrderOut,
    ProductChanges,
    ProductIn,
    ProductOut,
    SignUpIn,
    TokenOut,
)
from .settings import Shop

# auto_error=False: we decide what happens when there's no token, so the
# error has the same shape as every other one.
_bearer = HTTPBearer(auto_error=False)
ERRORS = {code: {"model": ErrorOut} for code in (401, 403, 404, 409, 422)}

router = APIRouter(prefix="/api", responses=ERRORS)
admin = APIRouter(prefix="/api/admin", tags=["admin"], responses=ERRORS)


def token_from(credentials: HTTPAuthorizationCredentials | None = Security(_bearer)) -> str | None:
    return credentials.credentials if credentials else None


def current_customer(token: str | None = Depends(token_from),
                     shop: Shop = Depends(get_shop)) -> Customer:
    return shop.accounts.customer_for(token)


def current_admin(customer: Customer = Depends(current_customer),
                  shop: Shop = Depends(get_shop)) -> Customer:
    if not shop.accounts.is_admin(customer):
        raise ForbiddenError("Only shop admins can do that.")
    return customer


def my_order(order_id: int, customer: Customer, shop: Shop) -> Order:
    """One of my orders. Someone else's looks the same as one that doesn't exist."""
    order = shop.orders.find(order_id)
    if order is None or order.customer_id != customer.id:
        raise NotFoundError(f"You have no order {order_id}.")
    return order


@router.post("/accounts", status_code=status.HTTP_201_CREATED, response_model=CustomerOut,
             tags=["accounts"])
def sign_up(body: SignUpIn, shop: Shop = Depends(get_shop)) -> CustomerOut:
    customer = shop.accounts.sign_up(body.name, body.email, body.password,
                                     body.address.to_address())
    return CustomerOut.of(customer, shop.accounts.is_admin(customer))


@router.post("/login", response_model=TokenOut, tags=["accounts"])
def log_in(body: LogInIn, shop: Shop = Depends(get_shop)) -> TokenOut:
    token, expires_at = shop.accounts.log_in(body.email, body.password)
    return TokenOut(token=token, expires_at=expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["accounts"])
def log_out(customer: Customer = Depends(current_customer), token: str = Depends(token_from),
            shop: Shop = Depends(get_shop)) -> Response:
    shop.accounts.log_out(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=CustomerOut, tags=["accounts"])
def who_am_i(customer: Customer = Depends(current_customer),
             shop: Shop = Depends(get_shop)) -> CustomerOut:
    return CustomerOut.of(customer, shop.accounts.is_admin(customer))


@router.get("/me/orders", response_model=list[OrderOut], tags=["accounts"])
def my_orders(customer: Customer = Depends(current_customer),
              shop: Shop = Depends(get_shop)) -> list[OrderOut]:
    return [OrderOut.of(order) for order in shop.orders.for_customer(customer.id)]


@router.post("/me/orders/{order_id}/cancel", response_model=OrderOut, tags=["accounts"])
def cancel_my_order(order_id: int, customer: Customer = Depends(current_customer),
                    shop: Shop = Depends(get_shop)) -> OrderOut:
    my_order(order_id, customer, shop)
    return OrderOut.of(shop.checkout.cancel(order_id))


@router.post("/me/checkout", status_code=status.HTTP_201_CREATED, response_model=OrderOut,
             tags=["accounts"])
def my_checkout(body: MyCheckoutIn, response: Response,
                customer: Customer = Depends(current_customer),
                shop: Shop = Depends(get_shop)) -> OrderOut:
    cart = shop.carts.get(body.cart_id)
    address = body.address.to_address() if body.address else None
    order = shop.checkout.place_order(cart, customer, body.payment_token, body.discount_code,
                                      address)
    shop.carts.discard(body.cart_id)
    response.headers["Location"] = f"/api/orders/{order.id}"
    return OrderOut.of(order)


@admin.post("/products", status_code=status.HTTP_201_CREATED, response_model=ProductOut)
def add_product(body: ProductIn, _: Customer = Depends(current_admin),
                shop: Shop = Depends(get_shop)) -> ProductOut:
    return ProductOut.of(shop.products.add(body.to_product()))


@admin.patch("/products/{sku}", response_model=ProductOut)
def change_product(sku: str, body: ProductChanges, _: Customer = Depends(current_admin),
                   shop: Shop = Depends(get_shop)) -> ProductOut:
    product = shop.products.get(sku.upper())
    return ProductOut.of(shop.products.update(product.with_changes(**body.changes())))


@admin.get("/orders/{order_id}", response_model=OrderOut)
def any_order(order_id: int, _: Customer = Depends(current_admin),
              shop: Shop = Depends(get_shop)) -> OrderOut:
    return OrderOut.of(shop.orders.get(order_id))


@admin.post("/orders/{order_id}/ship", response_model=OrderOut)
def ship(order_id: int, _: Customer = Depends(current_admin),
         shop: Shop = Depends(get_shop)) -> OrderOut:
    return OrderOut.of(shop.checkout.ship(order_id))


@admin.post("/orders/{order_id}/deliver", response_model=OrderOut)
def deliver(order_id: int, _: Customer = Depends(current_admin),
            shop: Shop = Depends(get_shop)) -> OrderOut:
    return OrderOut.of(shop.checkout.mark_delivered(order_id))


@admin.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: int, _: Customer = Depends(current_admin),
           shop: Shop = Depends(get_shop)) -> OrderOut:
    return OrderOut.of(shop.checkout.cancel(order_id))
