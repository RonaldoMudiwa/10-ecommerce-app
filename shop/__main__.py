"""Lets the package run as a program: python -m shop"""

import uvicorn

uvicorn.run("shop.main:app", host="127.0.0.1", port=8000)
