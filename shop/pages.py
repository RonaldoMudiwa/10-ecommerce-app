"""The shop's web pages, for people using a browser.

    /                    the shop front, with search
    /products/{sku}      one product
    /cart                the cart (add, update and remove are forms that post back)
    /checkout            name, address and pretend card, then pay
    /track               look up an order with its number and email

The pages use the same Shop as the API, so a rule like "only 10 of one
product" can never be different on the website and in the API.

The cart's id is kept in a cookie, like the ticket a cloakroom gives you.
The cookie is HttpOnly (page scripts can't read it) and SameSite=Lax (other
websites can't make your browser post to our forms with it).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from .api import get_shop
from .cart import MAX_PER_PRODUCT, Cart
from .customers import Address
from .errors import status_for
from .exceptions import NotFoundError, ShopError, ValidationError
from .settings import Shop

CART_COOKIE = "cart_id"
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

router = APIRouter(include_in_schema=False)


def find_cart(request: Request, shop: Shop) -> Cart | None:
    """This browser's cart, or None if it hasn't got one (or it's expired)."""
    cart_id = request.cookies.get(CART_COOKIE)
    if not cart_id:
        return None
    try:
        return shop.carts.get(cart_id)
    except NotFoundError:
        return None


def render(request: Request, shop: Shop, page: str, status_code: int = 200,
           **context) -> HTMLResponse:
    """Fills in a template. Jinja escapes everything, so a product called
    <script> shows as text and can't run as code."""
    cart = find_cart(request, shop)
    context.setdefault("error", None)
    return templates.TemplateResponse(request, page, {"cart_count": cart.item_count if cart else 0,
                                                      "max_quantity": MAX_PER_PRODUCT, **context},
                                      status_code=status_code)


def show_error(request: Request, shop: Shop, error: ShopError, page: str = "error.html",
               **context) -> HTMLResponse:
    status_code, _ = status_for(error)
    return render(request, shop, page, status_code, error=str(error), **context)


def back_to_cart() -> RedirectResponse:
    # 303 tells the browser to load the cart page normally afterwards, so
    # pressing refresh doesn't send the form again. This is called
    # Post/Redirect/Get.
    return RedirectResponse("/cart", status_code=303)


def whole_number(text: str) -> int:
    try:
        return int(text.strip())
    except ValueError:
        raise ValidationError(f"{text!r} isn't a whole number.") from None


@router.get("/", response_class=HTMLResponse)
def shop_front(request: Request, q: str = Query("", max_length=100),
               category: str = Query("", max_length=40),
               shop: Shop = Depends(get_shop)) -> HTMLResponse:
    return render(request, shop, "index.html", products=shop.products.search(q, category or None),
                  categories=shop.products.categories(), q=q, category=category)


@router.get("/products/{sku}", response_class=HTMLResponse)
def product_page(request: Request, sku: str, shop: Shop = Depends(get_shop)) -> HTMLResponse:
    product = shop.products.find(sku.upper())
    if product is None or not product.active:
        return show_error(request, shop, NotFoundError("Sorry, we can't find that product."))
    return render(request, shop, "product.html", product=product)


@router.post("/cart/add")
def add_to_cart(request: Request, sku: str = Form(max_length=20), quantity: str = Form("1"),
                shop: Shop = Depends(get_shop)) -> Response:
    cart_id = request.cookies.get(CART_COOKIE)
    cart = find_cart(request, shop)
    if cart is None:
        cart_id, cart = shop.carts.create()
    try:
        cart.add(shop.products.get(sku.upper()), whole_number(quantity))
    except ShopError as error:
        return show_error(request, shop, error)
    response = back_to_cart()
    response.set_cookie(CART_COOKIE, cart_id, httponly=True, samesite="lax")
    return response


@router.post("/cart/update")
def update_cart(request: Request, sku: str = Form(max_length=20), quantity: str = Form(),
                shop: Shop = Depends(get_shop)) -> Response:
    cart = find_cart(request, shop) or Cart()
    try:
        cart.set_quantity(shop.products.get(sku.upper()), whole_number(quantity))
    except ShopError as error:
        return show_error(request, shop, error)
    return back_to_cart()


@router.post("/cart/remove")
def remove_from_cart(request: Request, sku: str = Form(max_length=20),
                     shop: Shop = Depends(get_shop)) -> Response:
    cart = find_cart(request, shop)
    sku = sku.upper()
    # Removing something that's already gone (like after pressing back) is fine.
    if cart is not None and cart.quantity_of(sku):
        cart.remove(sku)
    return back_to_cart()


@router.get("/cart", response_class=HTMLResponse)
def cart_page(request: Request, code: str = Query("", max_length=30),
              shop: Shop = Depends(get_shop)) -> HTMLResponse:
    cart = find_cart(request, shop)
    context = {"code": code, "delivery_rule": shop.delivery.describe(), "quote": None}
    if cart is None or cart.is_empty():
        return render(request, shop, "cart.html", **context)
    try:
        context["quote"] = shop.checkout.quote(cart, code)
    except ShopError as error:
        # Show the cart without the code, and say what was wrong with it.
        context.update(quote=shop.checkout.quote(cart), code="")
        return render(request, shop, "cart.html", status_for(error)[0], error=str(error), **context)
    return render(request, shop, "cart.html", **context)


EMPTY_FORM = dict.fromkeys(("name", "email", "line1", "line2", "town", "postcode"), "")


@router.get("/checkout", response_class=HTMLResponse)
def checkout_page(request: Request, code: str = Query("", max_length=30),
                  shop: Shop = Depends(get_shop)) -> Response:
    cart = find_cart(request, shop)
    if cart is None or cart.is_empty():
        return back_to_cart()
    try:
        quote = shop.checkout.quote(cart, code)
    except ShopError as error:
        return show_error(request, shop, error)
    return render(request, shop, "checkout.html", quote=quote, code=code, form=EMPTY_FORM)


@router.post("/checkout", response_class=HTMLResponse)
def place_order(request: Request, name: str = Form(max_length=80),
                email: str = Form(max_length=120), line1: str = Form(max_length=100),
                line2: str = Form("", max_length=100), town: str = Form(max_length=60),
                postcode: str = Form(max_length=8), payment_token: str = Form(max_length=100),
                code: str = Form("", max_length=30),
                shop: Shop = Depends(get_shop)) -> Response:
    form = {"name": name, "email": email, "line1": line1, "line2": line2, "town": town,
            "postcode": postcode}
    cart = find_cart(request, shop)
    if cart is None or cart.is_empty():
        return back_to_cart()
    try:
        address = Address(line1, town, postcode, line2)
        customer = shop.customer_for_checkout(name, email, address)
        order = shop.checkout.place_order(cart, customer, payment_token, code, address)
    except ShopError as error:
        # Show the form again with what they typed, so nothing has to be typed twice.
        try:
            quote = shop.checkout.quote(cart, code)
        except ShopError:
            quote = None
        return show_error(request, shop, error, "checkout.html", quote=quote, code=code,
                          form=form)
    shop.carts.discard(request.cookies[CART_COOKIE])
    # Shown straight away rather than redirecting, so the order can't be
    # opened by anyone else from a link. Pressing refresh is safe: the cart
    # is gone, so the order can't be placed twice.
    response = render(request, shop, "order.html", order=order, thanks=True)
    response.delete_cookie(CART_COOKIE)
    return response


@router.get("/track", response_class=HTMLResponse)
def track_page(request: Request, shop: Shop = Depends(get_shop)) -> HTMLResponse:
    return render(request, shop, "track.html", order_id="", email="")


@router.post("/track", response_class=HTMLResponse)
def track_order(request: Request, order_id: str = Form(max_length=12),
                email: str = Form(max_length=120), shop: Shop = Depends(get_shop)) -> HTMLResponse:
    try:
        order = shop.order_for_email(whole_number(order_id), email)
    except ShopError as error:
        return show_error(request, shop, error, "track.html", order_id=order_id, email=email)
    return render(request, shop, "order.html", order=order, thanks=False)
