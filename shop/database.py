"""The SQLite database: opening it, setting up its tables, and transactions."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

# Each step changes the tables a little. They run once each, in order, and
# the database remembers how many have run (PRAGMA user_version). A shop
# that already has data just gets the new steps.
# Like a recipe card where you tick off each step as you go.
MIGRATIONS: list[str] = [
    # 1: products and customers
    """
    CREATE TABLE products (
        sku          TEXT PRIMARY KEY,
        name         TEXT NOT NULL,
        price_pence  INTEGER NOT NULL CHECK (price_pence > 0),
        category     TEXT NOT NULL,
        stock        INTEGER NOT NULL CHECK (stock >= 0),
        description  TEXT NOT NULL DEFAULT '',
        active       INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE customers (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        name      TEXT NOT NULL,
        email     TEXT NOT NULL UNIQUE COLLATE NOCASE,
        line1     TEXT NOT NULL,
        line2     TEXT NOT NULL DEFAULT '',
        town      TEXT NOT NULL,
        postcode  TEXT NOT NULL
    );
    """,
    # 2: orders, and the lines in each order
    """
    CREATE TABLE orders (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id     INTEGER NOT NULL REFERENCES customers (id),
        subtotal_pence  INTEGER NOT NULL,
        discount_pence  INTEGER NOT NULL,
        delivery_pence  INTEGER NOT NULL,
        total_pence     INTEGER NOT NULL,
        line1           TEXT NOT NULL,
        line2           TEXT NOT NULL DEFAULT '',
        town            TEXT NOT NULL,
        postcode        TEXT NOT NULL,
        payment_id      TEXT NOT NULL,
        placed_at       TEXT NOT NULL,
        status          TEXT NOT NULL,
        discount_code   TEXT
    );
    CREATE TABLE order_lines (
        order_id          INTEGER NOT NULL REFERENCES orders (id),
        position          INTEGER NOT NULL,
        sku               TEXT NOT NULL,
        name              TEXT NOT NULL,
        unit_price_pence  INTEGER NOT NULL,
        quantity          INTEGER NOT NULL CHECK (quantity > 0),
        PRIMARY KEY (order_id, position)
    );
    CREATE INDEX orders_by_customer ON orders (customer_id);
    """,
    # 3: passwords and log in sessions
    """
    CREATE TABLE accounts (
        customer_id    INTEGER PRIMARY KEY REFERENCES customers (id),
        password_hash  TEXT NOT NULL
    );
    CREATE TABLE sessions (
        token_hash   TEXT PRIMARY KEY,
        customer_id  INTEGER NOT NULL REFERENCES customers (id),
        expires_at   TEXT NOT NULL
    );
    """,
]

MEMORY = ":memory:"


class Database:
    """One connection to the shop's database, shared safely between threads.

    Use ":memory:" for a database that only lives while the program runs.
    """

    def __init__(self, path: str | Path = MEMORY, migrations: Sequence[str] = MIGRATIONS) -> None:
        if str(path) != MEMORY:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # The web server answers people on different threads, so the
        # connection is shared, and the lock makes them take turns.
        self._connection = sqlite3.connect(str(path), check_same_thread=False,
                                           isolation_level=None)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.RLock()
        self._depth = 0
        self._migrate(migrations)

    @property
    def version(self) -> int:
        return self._connection.execute("PRAGMA user_version").fetchone()[0]

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Everything inside happens completely or not at all.

        Transactions can sit inside each other. Only the outer one saves,
        and an error anywhere undoes the lot. Like a bank transfer: the
        money leaves one account and reaches the other, or neither happens.
        """
        with self._lock:
            outer = self._depth == 0
            savepoint = f"step_{self._depth}"
            self._connection.execute("BEGIN IMMEDIATE" if outer else f"SAVEPOINT {savepoint}")
            self._depth += 1
            try:
                yield self._connection
            except BaseException:
                self._connection.execute("ROLLBACK" if outer else f"ROLLBACK TO {savepoint}")
                if not outer:
                    self._connection.execute(f"RELEASE {savepoint}")
                raise
            else:
                self._connection.execute("COMMIT" if outer else f"RELEASE {savepoint}")
            finally:
                self._depth -= 1

    def query(self, sql: str, params: Sequence = ()) -> list[sqlite3.Row]:
        """Run a SELECT and give back every row."""
        with self._lock:
            return self._connection.execute(sql, params).fetchall()

    def close(self) -> None:
        self._connection.close()

    def _migrate(self, migrations: Sequence[str]) -> None:
        for number, script in enumerate(migrations, start=1):
            if number <= self.version:
                continue
            # executescript() can't run inside our transaction, so each step
            # carries its own, and sets the version in the same go.
            self._connection.executescript(
                f"BEGIN; {script}; PRAGMA user_version = {number}; COMMIT;")
