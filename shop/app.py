"""Building the FastAPI app.

create_app() puts the pieces together. Tests call it with their own shop
(in memory, with a fake payment company), so every test gets a fresh one.
"""

from __future__ import annotations

from fastapi import FastAPI

from . import __version__
from .accounts_api import admin as admin_router
from .accounts_api import router as accounts_router
from .api import router
from .database import Database
from .errors import add_error_handlers
from .pages import router as pages_router
from .sample_data import load_sample_products
from .settings import Shop

DESCRIPTION = """
An online outdoor gear shop. The products are made up, and payments are
pretend: use the token `tok_ok` (or `tok_declined` to see a declined card).

Money is sent as text like `"12.50"`, so no pennies are lost to rounding.
Every error comes back as `{"detail": ..., "code": ..., "fields": [...]}`.
"""


def create_app(shop: Shop | None = None) -> FastAPI:
    if shop is None:
        shop = Shop(Database())
        load_sample_products(shop.products)
    app = FastAPI(title="Outdoor Shop", version=__version__, description=DESCRIPTION)
    app.state.shop = shop
    app.include_router(router)
    app.include_router(accounts_router)
    app.include_router(admin_router)
    app.include_router(pages_router)
    add_error_handlers(app)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        """A quick "are you alive?" check, used by servers and monitoring."""
        return {"status": "ok", "version": __version__}

    return app
