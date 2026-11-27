"""Keeping products and customers in SQLite.

Every SQL statement uses ? placeholders. The values are sent separately
from the SQL, so text like "'; DROP TABLE products" is only ever text.
"""

from __future__ import annotations

import sqlite3

from .customers import Address, Customer, CustomerRepository
from .database import Database
from .exceptions import NotFoundError, ValidationError
from .money import Money
from .products import Product, ProductRepository


class SqliteProductRepository(ProductRepository):
    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, product: Product) -> Product:
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    "INSERT INTO products (sku, name, price_pence, category, stock, description,"
                    " active) VALUES (?, ?, ?, ?, ?, ?, ?)", self._values(product))
        except sqlite3.IntegrityError:
            raise ValidationError(f"SKU {product.sku} is already used.") from None
        return product

    def find(self, sku: str) -> Product | None:
        rows = self.db.query("SELECT * FROM products WHERE sku = ?", (sku,))
        return self._product(rows[0]) if rows else None

    def update(self, product: Product) -> Product:
        with self.db.transaction() as conn:
            changed = conn.execute(
                "UPDATE products SET name = ?, price_pence = ?, category = ?, stock = ?,"
                " description = ?, active = ? WHERE sku = ?",
                (*self._values(product)[1:], product.sku)).rowcount
        if not changed:
            raise NotFoundError(f"No product with SKU {product.sku}.")
        return product

    def all(self, include_hidden: bool = False) -> list[Product]:
        sql = "SELECT * FROM products"
        if not include_hidden:
            sql += " WHERE active = 1"
        rows = self.db.query(sql + " ORDER BY lower(name), sku")
        return [self._product(row) for row in rows]

    @staticmethod
    def _values(product: Product) -> tuple:
        return (product.sku, product.name, product.price.pence, product.category,
                product.stock, product.description, int(product.active))

    @staticmethod
    def _product(row: sqlite3.Row) -> Product:
        return Product(row["sku"], row["name"], Money(row["price_pence"]), row["category"],
                       row["stock"], row["description"], bool(row["active"]))


class SqliteCustomerRepository(CustomerRepository):
    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, customer: Customer) -> Customer:
        try:
            with self.db.transaction() as conn:
                new_id = conn.execute(
                    "INSERT INTO customers (name, email, line1, line2, town, postcode)"
                    " VALUES (?, ?, ?, ?, ?, ?)", self._values(customer)).lastrowid
        except sqlite3.IntegrityError:
            raise ValidationError(f"{customer.email} already has an account.") from None
        return customer.with_changes(id=new_id)

    def find(self, customer_id: int) -> Customer | None:
        rows = self.db.query("SELECT * FROM customers WHERE id = ?", (customer_id,))
        return self._customer(rows[0]) if rows else None

    def find_by_email(self, email: str) -> Customer | None:
        # The column is COLLATE NOCASE, so any mix of capitals matches.
        rows = self.db.query("SELECT * FROM customers WHERE email = ?", (email.strip(),))
        return self._customer(rows[0]) if rows else None

    def update(self, customer: Customer) -> Customer:
        try:
            with self.db.transaction() as conn:
                changed = conn.execute(
                    "UPDATE customers SET name = ?, email = ?, line1 = ?, line2 = ?, town = ?,"
                    " postcode = ? WHERE id = ?", (*self._values(customer), customer.id)).rowcount
        except sqlite3.IntegrityError:
            raise ValidationError(f"{customer.email} already has an account.") from None
        if not changed:
            raise NotFoundError(f"No customer with id {customer.id}.")
        return customer

    def all(self) -> list[Customer]:
        return [self._customer(row) for row in self.db.query("SELECT * FROM customers ORDER BY id")]

    @staticmethod
    def _values(customer: Customer) -> tuple:
        a = customer.address
        return (customer.name, customer.email, a.line1, a.line2, a.town, a.postcode)

    @staticmethod
    def _customer(row: sqlite3.Row) -> Customer:
        address = Address(row["line1"], row["town"], row["postcode"], row["line2"])
        return Customer(row["name"], row["email"], address, row["id"])
