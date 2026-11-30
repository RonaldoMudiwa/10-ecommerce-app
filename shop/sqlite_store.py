"""Keeping products, customers, orders and accounts in SQLite.

Every SQL statement uses ? placeholders. The values are sent separately
from the SQL, so text like "'; DROP TABLE products" is only ever text.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from .accounts import AccountStore
from .customers import Address, Customer, CustomerRepository
from .database import Database
from .exceptions import NotFoundError, ValidationError
from .money import Money
from .orders import Order, OrderLine, OrderRepository, OrderStatus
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


class SqliteOrderRepository(OrderRepository):
    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, order: Order) -> Order:
        a = order.address
        # The order and its lines are saved together, or not at all.
        with self.db.transaction() as conn:
            order_id = conn.execute(
                "INSERT INTO orders (customer_id, subtotal_pence, discount_pence, delivery_pence,"
                " total_pence, line1, line2, town, postcode, payment_id, placed_at, status,"
                " discount_code) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (order.customer_id, order.subtotal.pence, order.discount.pence,
                 order.delivery.pence, order.total.pence, a.line1, a.line2, a.town, a.postcode,
                 order.payment_id, order.placed_at.isoformat(), order.status.value,
                 order.discount_code)).lastrowid
            conn.executemany(
                "INSERT INTO order_lines VALUES (?, ?, ?, ?, ?, ?)",
                [(order_id, position, line.sku, line.name, line.unit_price.pence, line.quantity)
                 for position, line in enumerate(order.lines)])
        return order.with_id(order_id)

    def find(self, order_id: int) -> Order | None:
        rows = self.db.query("SELECT * FROM orders WHERE id = ?", (order_id,))
        return self._order(rows[0]) if rows else None

    def set_status(self, order_id: int, status: OrderStatus) -> None:
        with self.db.transaction() as conn:
            changed = conn.execute("UPDATE orders SET status = ? WHERE id = ?",
                                   (status.value, order_id)).rowcount
        if not changed:
            raise NotFoundError(f"No order with id {order_id}.")

    def for_customer(self, customer_id: int) -> list[Order]:
        rows = self.db.query("SELECT * FROM orders WHERE customer_id = ? ORDER BY id DESC",
                             (customer_id,))
        return [self._order(row) for row in rows]

    def _order(self, row: sqlite3.Row) -> Order:
        lines = tuple(
            OrderLine(line["sku"], line["name"], Money(line["unit_price_pence"]), line["quantity"])
            for line in self.db.query(
                "SELECT * FROM order_lines WHERE order_id = ? ORDER BY position", (row["id"],)))
        return Order(
            customer_id=row["customer_id"], lines=lines, subtotal=Money(row["subtotal_pence"]),
            discount=Money(row["discount_pence"]), delivery=Money(row["delivery_pence"]),
            total=Money(row["total_pence"]),
            address=Address(row["line1"], row["town"], row["postcode"], row["line2"]),
            payment_id=row["payment_id"], placed_at=datetime.fromisoformat(row["placed_at"]),
            status=OrderStatus(row["status"]), discount_code=row["discount_code"], id=row["id"])


class SqliteAccountStore(AccountStore):
    def __init__(self, db: Database) -> None:
        self.db = db

    def save_password(self, customer_id: int, password_hash: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO accounts VALUES (?, ?)",
                         (customer_id, password_hash))

    def password_hash(self, customer_id: int) -> str | None:
        rows = self.db.query("SELECT password_hash FROM accounts WHERE customer_id = ?",
                             (customer_id,))
        return rows[0]["password_hash"] if rows else None

    def add_session(self, hashed_token: str, customer_id: int, expires_at: datetime) -> None:
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                         (hashed_token, customer_id, expires_at.isoformat()))

    def find_session(self, hashed_token: str) -> tuple[int, datetime] | None:
        rows = self.db.query("SELECT * FROM sessions WHERE token_hash = ?", (hashed_token,))
        if not rows:
            return None
        return rows[0]["customer_id"], datetime.fromisoformat(rows[0]["expires_at"])

    def end_session(self, hashed_token: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hashed_token,))
