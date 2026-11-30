"""Every error the API sends has the same shape.

    {"detail": "Sorry, only 2 of Family Tent left.", "code": "out_of_stock", "fields": []}

A program using the API only has to learn one shape, like every shop using
the same kind of receipt. "code" is a short word a program can check,
"detail" is a sentence for people, and "fields" says which parts of the
request were wrong, when there are any.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .exceptions import (
    AuthError,
    CartError,
    CheckoutError,
    ForbiddenError,
    NotFoundError,
    OrderError,
    OutOfStockError,
    PaymentError,
    ShopError,
    ValidationError,
)

log = logging.getLogger("shop")

# Each of our errors, the HTTP status it becomes, and its short code.
# Checked from the top, so the more specific errors come first.
ERROR_TABLE: list[tuple[type[ShopError], int, str]] = [
    (AuthError, status.HTTP_401_UNAUTHORIZED, "not_logged_in"),
    (ForbiddenError, status.HTTP_403_FORBIDDEN, "forbidden"),
    (NotFoundError, status.HTTP_404_NOT_FOUND, "not_found"),
    (OutOfStockError, status.HTTP_409_CONFLICT, "out_of_stock"),
    (OrderError, status.HTTP_409_CONFLICT, "order_status"),
    (PaymentError, status.HTTP_402_PAYMENT_REQUIRED, "payment_failed"),
    (CartError, status.HTTP_422_UNPROCESSABLE_ENTITY, "cart"),
    (CheckoutError, status.HTTP_422_UNPROCESSABLE_ENTITY, "checkout"),
    (ValidationError, status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid"),
]


def error_body(detail: str, code: str, fields: list[dict] | None = None) -> dict:
    return {"detail": detail, "code": code, "fields": fields or []}


def reply(status_code: int, detail: str, code: str, fields: list[dict] | None = None,
          headers: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=error_body(detail, code, fields),
                        headers=headers)


def status_for(error: ShopError) -> tuple[int, str]:
    for kind, status_code, code in ERROR_TABLE:
        if isinstance(error, kind):
            return status_code, code
    return status.HTTP_400_BAD_REQUEST, "shop_error"


def _field_name(location: tuple) -> str:
    # Pydantic says where a problem is like ("body", "customer", "email").
    # The first part only says which part of the request it was in.
    parts = [str(part) for part in location[1:]] or [str(part) for part in location]
    return ".".join(parts)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ShopError)
    def shop_error(request: Request, error: ShopError) -> JSONResponse:
        status_code, code = status_for(error)
        # 401 answers should say how to log in, as the HTTP rules ask.
        headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
        return reply(status_code, str(error), code, headers=headers)

    @app.exception_handler(RequestValidationError)
    def bad_request(request: Request, error: RequestValidationError) -> JSONResponse:
        """Pydantic's own errors, turned into the same shape as ours."""
        fields = [{"field": _field_name(tuple(problem["loc"])), "message": problem["msg"]}
                  for problem in error.errors()]
        names = ", ".join(dict.fromkeys(f["field"] for f in fields))
        return reply(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Please check: {names}.",
                     "invalid", fields)

    @app.exception_handler(StarletteHTTPException)
    def http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        # Things like a URL that doesn't exist (404) or the wrong method (405).
        code = "not_found" if error.status_code == 404 else "http_error"
        return reply(error.status_code, str(error.detail), code, headers=error.headers)

    @app.exception_handler(Exception)
    def crashed(request: Request, error: Exception) -> JSONResponse:
        """A bug. The details go in the log for us, never to the shopper,
        because they could show how the inside of the shop works."""
        log.error("Unexpected error on %s %s", request.method, request.url.path, exc_info=error)
        return reply(status.HTTP_500_INTERNAL_SERVER_ERROR,
                     "Something went wrong on our side. Please try again.", "server_error")
