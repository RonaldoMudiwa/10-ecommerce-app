import pytest

from shop import MIGRATIONS, Database, SqliteProductRepository, load_sample_products, sample_products

from .conftest import make_product


def test_new_database_runs_every_migration(db):
    assert db.version == len(MIGRATIONS)
    tables = {row["name"] for row in db.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"products", "customers"} <= tables


def test_migrations_only_run_once(tmp_path):
    path = tmp_path / "shop.db"
    Database(path, ["CREATE TABLE a (x)"]).close()
    db = Database(path, ["CREATE TABLE a (x)", "CREATE TABLE b (y)"])
    assert db.version == 2
    db.close()


def test_data_is_kept_in_the_file(tmp_path):
    path = tmp_path / "folder" / "shop.db"
    db = Database(path)
    SqliteProductRepository(db).add(make_product())
    db.close()
    again = Database(path)
    assert SqliteProductRepository(again).get("TENT-2P").name == "Two Person Tent"
    again.close()


def test_a_failed_transaction_changes_nothing(db):
    products = SqliteProductRepository(db)
    with pytest.raises(RuntimeError):
        with db.transaction():
            products.add(make_product())
            raise RuntimeError("something broke half way")
    assert products.find("TENT-2P") is None


def test_inner_failure_undoes_the_lot_if_it_reaches_the_outside(db):
    products = SqliteProductRepository(db)
    with pytest.raises(RuntimeError):
        with db.transaction():
            products.add(make_product("A-1"))
            with db.transaction():
                products.add(make_product("B-1"))
                raise RuntimeError
    assert products.all() == []


def test_inner_failure_can_be_caught_and_the_rest_kept(db):
    products = SqliteProductRepository(db)
    with db.transaction():
        products.add(make_product("A-1"))
        try:
            with db.transaction():
                products.add(make_product("B-1"))
                raise RuntimeError
        except RuntimeError:
            pass
    assert [p.sku for p in products.all()] == ["A-1"]


def test_sql_injection_is_just_text(db):
    products = SqliteProductRepository(db)
    assert products.find("x' OR '1'='1") is None
    products.add(make_product(name="Robert'); DROP TABLE products;--"))
    assert products.get("TENT-2P").name == "Robert'); DROP TABLE products;--"


def test_database_checks_values_too(db):
    # Even if someone skips the Product class, the table itself refuses bad stock.
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction() as conn:
            conn.execute("INSERT INTO products VALUES ('X-1', 'X', 100, 'C', -1, '', 1)")


def test_sample_products_load_once(db):
    products = SqliteProductRepository(db)
    assert load_sample_products(products) == len(sample_products()) == 12
    products.update(products.get("TENT-2P").with_changes(stock=1))
    assert load_sample_products(products) == 0
    assert products.get("TENT-2P").stock == 1        # not reset by loading again
    assert not products.get("MAP-OS").can_be_bought
