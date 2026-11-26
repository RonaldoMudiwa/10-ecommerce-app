# E-commerce App

An online shop built in Python, from the back to the front: products,
stock, a shopping cart, checkout and orders, then a web API and web pages
on top.

Project 10 of a 12 week portfolio. Weeks 1 to 9 covered OOP, databases,
web APIs, NLP, search and data analysis. This week puts a lot of that
together into one full-stack app.

## Status

Day 1 of 7. Money, products, a product store with search, and a shopping
cart. 58 tests.

## Getting started

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pytest --cov
```

## Money in whole pennies

```python
from shop import Money

price = Money.from_pounds("12.99")
print(price * 3)              # £38.97
print(price.percent(10))      # £1.30
```

`Money` keeps whole pennies (`1299`, not `12.99`). Computers store
decimals like 0.10 slightly wrongly, so adding prices as floats can end up
a penny out. Whole numbers are always exact. It's like a till counting
coins instead of weighing them.

A few rules make mistakes hard to make:

- It can't be changed once made. `price * 3` gives a new `Money`.
- It won't take a float like `0.1`, only text or `Decimal`, and it turns
  away amounts with more than 2 decimal places.
- `percent()` rounds half a penny up, the way shops normally do.
- `str()` shows it the way people expect: `£1,234.56`.

## Products

```python
from shop import InMemoryProductRepository, Money, Product

tent = Product("TENT-2P", "Two Person Tent", Money.from_pounds("89.99"), "Camping", stock=5)

products = InMemoryProductRepository()
products.add(tent)
products.search("tent")                 # words can be in any order
products.search(category="camping")
products.get("TENT-2P")                 # NotFoundError if there's no such product
```

- Each product has a **SKU**, the shop's own code for it, like `TENT-2P`.
  It never changes, so an old order can still point to the product even
  if its name or price changes later. It's like a barcode.
- A product **checks its own values** when it's made: a proper SKU, a
  name, a category, a price above £0 and stock of 0 or more. A product
  that breaks the rules can't exist.
- It **can't be changed** once made. `with_changes(stock=1)` gives a
  checked copy instead, and refuses to change the SKU.
- `active=False` hides a product from the shop without deleting it, so
  old orders still make sense.

`ProductRepository` is the base class for anywhere products are kept.
Today there's a memory version for tests. Tomorrow adds a SQLite one, and
nothing that uses it will need to change.

## The cart

```python
from shop import Cart

cart = Cart()
cart.add(tent)
cart.add(socks, 3)
cart.set_quantity(tent, 2)     # 0 takes it out
print(cart.item_count)         # 5
print(cart.subtotal)           # £202.48
```

| What it checks | Why |
| --- | --- |
| Quantity is a whole number of at least 1 | You can't buy half a tent or -2 socks |
| There's enough in stock | Adding 2 tents when 1 is left gives "Sorry, only 1 of Two Person Tent left." |
| No more than 10 of one product | Stops someone buying up all the stock |
| The product is still sold | Hidden products can't be added |

Adding the same product again adds to the line that's already there,
like dropping another pack of socks into a real basket. Lines stay in the
order they were added.

The cart checks stock when you add things, but somebody else could buy
the last tent before you pay. So the checkout (Day 3) checks everything
again. Never trust a cart.

## Project layout

```
shop/
  money.py        Money in whole pennies
  products.py     Product, and where products are kept
  cart.py         the shopping cart
  exceptions.py   the shop's own errors
tests/            one test file for each module
```

## Week plan

| Day | Focus |
| --- | --- |
| 1 | Money, products, the product store and the shopping cart |
| 2 | Customers, and storing everything in SQLite |
| 3 | Checkout, orders, discount codes, delivery and payments |
| 4 | A web API with FastAPI |
| 5 | Customer accounts, logging in and admin |
| 6 | Web pages for the shop |
| 7 | End to end tests and README |
