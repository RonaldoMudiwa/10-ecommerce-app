"""The app that the web server runs.

    uvicorn shop.main:app --reload

Then open http://127.0.0.1:8000/docs to try every endpoint in the browser.
The shop is saved in data/shop.db unless SHOP_DB says otherwise.
"""

from .app import create_app
from .settings import Settings, build_shop

app = create_app(build_shop(Settings.from_env()))
