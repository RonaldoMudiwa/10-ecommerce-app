# E-commerce App

An online shop built in Python, from the back to the front: products,
stock, a shopping cart, checkout and orders, then a web API and web pages
on top.

Project 10 of a 12 week portfolio. Weeks 1 to 9 covered OOP, databases,
web APIs, NLP, search and data analysis. This week puts a lot of that
together into one full-stack app.

## Status

Finished (version 1.0.0). Money, products with search, a shopping cart,
customers, SQLite storage, a full checkout (discount codes, delivery,
payments, orders, shipping and cancelling), a web API with FastAPI,
accounts with logging in and admin, and web pages for shoppers. 261
tests, 100% coverage.

## Getting started

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pytest --cov
python -m shop                  # the shop is at http://127.0.0.1:8000, the API at /docs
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
There's a memory version for tests and a SQLite version for the real
shop, and nothing that uses them needs to know which one it has.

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
the last tent before you pay. So the checkout checks everything again.
Never trust a cart.

## Customers

```python
from shop import Address, Customer, InMemoryCustomerRepository

ron = Customer("Ronaldo", " Ron@Example.com ", Address("1 High Street", "Ipswich", "ip11aa"))
print(ron.email)               # ron@example.com
print(ron.address.postcode)    # IP1 1AA

customers = InMemoryCustomerRepository()
ron = customers.add(ron)       # gives back a copy with an id
customers.find_by_email("RON@example.com")
```

- **Emails are tidied** (spaces off, lower case) so `Ron@Example.com` and
  `ron@example.com` are the same person, and one email can only have one
  account.
- **Postcodes are checked and tidied.** `ip11aa` becomes `IP1 1AA`. A
  courier can't deliver to "12345".
- The checks are simple on purpose. They catch typos, not every fake
  address. The only real test of an email is sending something to it.

## The database

```python
from shop import Database, SqliteProductRepository, load_sample_products

db = Database("data/shop.db")          # or Database() for one that lives in memory
products = SqliteProductRepository(db)
load_sample_products(products)         # 12 made up products
```

**Migrations.** The tables are made by a list of numbered steps. The
database remembers how many have run (`PRAGMA user_version`), so a shop
that already has data only gets the new steps. Step 2 adds the orders
tables. It's like ticking off steps on a recipe card, so you
never add the eggs twice.

**Transactions.** `with db.transaction():` means everything inside
happens completely or not at all. If anything fails half way, it's all
undone. Transactions can sit inside each other: only the outside one
saves. This matters most at checkout, where taking stock and saving the
order must happen together or not at all.

**Safe SQL.** Every statement uses `?` placeholders, so the values never
become part of the SQL. A product called `Robert'); DROP TABLE products;--`
is stored as a funny name, not run as a command. There's a test for that.

**Two layers of checks.** `Product` checks its values, and the table has
its own `CHECK` rules too (price above 0, stock not below 0). So even
code that skips the `Product` class can't save nonsense.

**One connection, shared safely.** The web API (Day 4) will answer
several people at once on different threads, so the connection has a
lock and they take turns.

**Same rules, two stores.** Every product and customer test runs twice,
once against the memory store and once against SQLite. If they ever
behaved differently, a test would fail.

### The sample products

`load_sample_products()` adds 12 **made up** outdoor gear products (tents,
boots, jackets...). One, the Folding Map Case, has no stock on purpose,
to show what "out of stock" looks like. Running it twice is safe:
products that are already there are left alone.

## Checkout

```python
from shop import (AmountOff, CheckoutService, DiscountCodes, FakePaymentGateway,
                  FreeDelivery, Money, PercentOff)

codes = DiscountCodes([
    PercentOff("SAVE10", 10),
    AmountOff("WELCOME5", Money.from_pounds("5"), min_spend=Money.from_pounds("30")),
    FreeDelivery("SHIPFREE"),
])
checkout = CheckoutService(products, orders, FakePaymentGateway(), codes,
                           atomic=db.transaction)

quote = checkout.quote(cart, "save10")       # what it would cost, before paying
order = checkout.place_order(cart, ron, "tok_ok", code="save10")
```

```
1 x Waterproof Walking Boots     £119.00
3 x Walking Socks                 £22.50
Subtotal £141.50  Discount -£14.15  Delivery £0.00  Total £127.35
```

`place_order()` does five things, in this order:

1. **Looks everything up again.** The cart might be old. The price could
   have changed, or someone else could have bought the last one. So the
   order uses today's price and today's stock, not the cart's copy.
2. **Works out the total:** goods, minus any discount, plus delivery.
3. **Takes the payment.** If the card is declined, it stops here and
   nothing has changed.
4. **Takes the stock and saves the order.** If either fails, the money is
   given back.
5. **Empties the cart**, only once everything worked.

All of it happens inside one transaction (`atomic`), so it's all or
nothing, and two people can't both buy the last tent. One gets it, the
other gets "Sorry, Two Person Tent is out of stock." There's a test for
exactly that.

### Discount codes

| Code type | Example | Notes |
| --- | --- | --- |
| `PercentOff` | 10% off | Rounded to the nearest penny |
| `AmountOff` | £5 off | Never takes the goods below £0 |
| `FreeDelivery` | No delivery charge | Nothing off the goods |

Any of them can have a minimum spend ("£5 off when you spend £30.00 or
more"). Codes work in any case, so `save10` is the same as `SAVE10`. Each
kind of discount is its own class behind a `Discount` base class, so a new
kind, like "buy one get one free", is one new class and the checkout
doesn't change.

### Delivery

`StandardDelivery` charges £3.99, free when the goods come to £50 or more.
It's worked out on what they pay **after** the discount, so a £5 code
can't be used to sneak under the free delivery line and get both. It sits
behind a `DeliveryPolicy` base class, so it can be swapped for something
like "next day £6.99".

### Payments

A real shop never sees card numbers. The shopper's browser sends the card
straight to a payment company (like Stripe), which gives back a **token**
like `tok_abc123`. Our server only ever sees that token. It's like a
cloakroom ticket: the ticket gets you your coat back, but it isn't the
coat.

`PaymentGateway` is the base class. `FakePaymentGateway` pretends to take
payments for tests and demos, and no real money moves: `tok_ok` always
works and `tok_declined` is always declined, like the test cards real
payment companies give developers.

## Orders

```python
checkout.ship(order.id)
checkout.mark_delivered(order.id)
checkout.cancel(order.id)        # only before it ships: stock goes back, money is refunded
orders.for_customer(ron.id)      # newest first
```

An order only moves forwards, like a parcel tracker:

```
PAID ---> SHIPPED ---> DELIVERED
  |
  +-----> CANCELLED
```

You can't cancel an order that's already in the van, and a cancelled
order stays cancelled. Trying gives a clear error, like "Order 7 is
shipped and can't be cancelled."

Each order line **copies the name and price** when the order is placed.
If the shop changes the price next week, the order still shows what was
really paid, like a till receipt.

An order also checks that it adds up: the lines must match the subtotal,
and subtotal minus discount plus delivery must match the total. An order
with wrong sums can't be made at all.

## The web API

```bash
python -m shop
```

Then open **http://127.0.0.1:8000/docs**. FastAPI builds that page
itself, and every endpoint can be tried from it. The shop is saved in
`data/shop.db` (set `SHOP_DB=memory` to keep it in memory instead), and
the 12 made up products are added the first time.

| Method and URL | What it does |
| --- | --- |
| `GET /api/products?q=tent&category=Camping` | List or search products |
| `GET /api/products/{sku}` | One product |
| `GET /api/categories` | Every category |
| `POST /api/carts` | A new, empty cart (201) |
| `GET /api/carts/{id}?code=SAVE10` | The cart, priced with today's prices and the code |
| `POST /api/carts/{id}/items` | Add a product: `{"sku": "TENT-2P", "quantity": 1}` |
| `PUT /api/carts/{id}/items/{sku}` | Change how many: `{"quantity": 2}` (0 takes it out) |
| `DELETE /api/carts/{id}/items/{sku}` | Take it out |
| `POST /api/orders` | Check out (201) |
| `GET /api/orders/{id}?email=...` | Look up an order |

Checking out sends the cart, the shopper's details and a payment token:

```json
{
  "cart_id": "ue5VJJ64ga6QMDB26UtYsQ",
  "customer": {"name": "Ronaldo", "email": "ron@example.com",
               "address": {"line1": "1 High Street", "town": "Ipswich", "postcode": "IP1 1AA"}},
  "payment_token": "tok_ok",
  "discount_code": "SAVE10"
}
```

A few things worth knowing:

- **Money is sent as text**, like `"89.99"`, never as a float, so no
  pennies get lost on the way.
- **Carts have long random ids**, like a cloakroom ticket nobody can
  guess. They're kept in memory, like baskets in a real shop: if the shop
  shuts, they're emptied. Orders are what's saved in the database.
- **Guest checkout:** a shopper doesn't need an account. Using the same
  email again links the order to the same customer.
- **Looking up an order needs the order number and the email**, like a
  "track my order" page. A wrong email gets the same answer as a wrong
  number, so nobody can find out which order numbers exist by guessing.
- **Unknown fields are refused**, so a typo like `"quantiy"` gets a clear
  error instead of being ignored.
- **Discount codes for the demo:** `SAVE10` (10% off), `WELCOME5` (£5 off
  when you spend £30) and `SHIPFREE` (free delivery). Payments are pretend:
  `tok_ok` works and `tok_declined` is declined.

### Errors

Every error has the same shape, so a program using the API only has to
learn one:

```json
{"detail": "Sorry, only 4 of Family Tent left.", "code": "out_of_stock", "fields": []}
```

| What went wrong | Status | code |
| --- | --- | --- |
| No such product, cart or order | 404 | `not_found` |
| Not enough stock | 409 | `out_of_stock` |
| The card was declined | 402 | `payment_failed` |
| Bad details, like a wrong postcode or an unknown code | 422 | `invalid` |
| Empty cart, or taking out something that isn't there | 422 | `checkout` / `cart` |
| A bug on our side | 500 | `server_error` (the details go in our log, never to the shopper) |

Each endpoint is a few lines: read the request, ask the shop, send back
JSON. The rules all live in the classes from Days 1 to 3, so the API
can't break them. `Shop` puts every part together in one place, and
`create_app(shop)` lets the tests build an app with a fresh shop in
memory.

## Accounts and admin

```bash
set SHOP_ADMIN_EMAILS=boss@example.com     # Windows. Accounts with this email are admins
python -m shop
```

| Method and URL | What it does |
| --- | --- |
| `POST /api/accounts` | Sign up: name, email, password and address (201) |
| `POST /api/login` | Log in with email and password, get a token |
| `POST /api/logout` | Log out (204) |
| `GET /api/me` | Who am I? |
| `GET /api/me/orders` | My orders, newest first |
| `POST /api/me/checkout` | Check out with my saved details (201) |
| `POST /api/me/orders/{id}/cancel` | Cancel my order, if it hasn't shipped |
| `POST /api/admin/products` | Add a product (admins only) |
| `PATCH /api/admin/products/{sku}` | Change a price or stock, or hide a product |
| `GET /api/admin/orders/{id}` | See any order |
| `POST /api/admin/orders/{id}/ship`, `/deliver`, `/cancel` | Move any order along |

After logging in, send the token with every request:

```
Authorization: Bearer <token>
```

It works like a wristband at a festival: show it at the gate and you're
in, with no need to buy another ticket. On the `/docs` page, click
**Authorize** and paste the token in.

How it's kept safe (the same ideas as Week 4, kept small):

- **Passwords are hashed, never stored.** A hash is like a fingerprint:
  you can check a finger matches, but you can't rebuild the finger from
  the print. Each password gets its own random salt, and the hashing is
  done 600,000 times, so guessing is slow for an attacker but one log in
  is still quick.
- **Password rules** (10 characters, a letter and a number) are all
  listed at once, so people can fix everything in one go.
- **Only a hash of each token is stored.** If the database leaked, the
  tokens in it couldn't be used.
- **Log ins run out after 12 hours.** Logging out on one device doesn't
  log you out everywhere else.
- **"That email and password don't match"** is the answer for a wrong
  password and for an unknown email, and both take the same time. So
  nobody can use the log in page to find out who shops here.
- **You only ever see your own orders.** Someone else's order looks
  exactly like one that doesn't exist (404), not "forbidden", which would
  give away that it's there.
- **Guests can't use an account's email.** Otherwise anyone could add
  orders to your account. And you can't sign up with an email that guests
  have already used: a real shop would first email you a link to prove
  the address is yours.
- **Admins are set by the `SHOP_ADMIN_EMAILS` setting**, not by anything
  sent to the API, so nobody can make themselves an admin.

| Status | code | When |
| --- | --- | --- |
| 401 | `not_logged_in` | No token, a wrong one, or it ran out |
| 403 | `forbidden` | Logged in, but not an admin |
| 409 | `order_status` | Like cancelling an order that's already shipped |

## The web pages

Run `python -m shop` and open **http://127.0.0.1:8000** in a browser.

| Page | What's on it |
| --- | --- |
| `/` | Every product, with search and a category filter |
| `/products/{sku}` | One product, with how many are left |
| `/cart` | The cart: change how many, remove things, add a discount code |
| `/checkout` | Name, address and a pretend card, then pay |
| `/track` | Look up an order with its number and email |

The pages are made with **Jinja2 templates**: HTML files with gaps that
get filled in, like a mail merge letter. `base.html` has the header and
style, and every other page fills in its own middle part. There's no
JavaScript: every button is a normal HTML form, so it works in any
browser.

The pages use **the same `Shop` as the API**, so a rule like "no more
than 10 of one product" can never be different on the website and in the
API.

A few details that matter:

- **The cart id lives in a cookie**, like a cloakroom ticket. It's
  `HttpOnly`, so scripts on the page can't read it, and `SameSite=Lax`,
  so another website can't make your browser send our forms with it.
- **Everything is escaped.** A product called `<script>` shows up as
  text, and can't run as code. There's a test for that.
- **Post, then redirect.** After adding to the cart, the browser is sent
  to the cart page with a 303 redirect. Pressing refresh then just
  reloads the cart, instead of adding the same thing again.
- **Mistakes are explained on the page**, not as a crash: "Sorry, only 4
  of Family Tent left." If paying fails, the checkout form comes back
  with what was typed, so nothing has to be typed twice.
- **The thank you page is shown straight after paying.** Refreshing it
  can't order twice, because the cart is gone by then.
- **Tracking an order needs its number and the email**, the same rule as
  the API (both use `Shop.order_for_email()`).

## How it's built

```
   Browser                          Another program
      |                                    |
  pages.py  (HTML forms)            api.py, accounts_api.py  (JSON)
      |                                    |
      +-----------------+------------------+
                        |
                      Shop          one place that joins everything up
                        |
   +----------+---------+---------+-------------+
   |          |         |         |             |
 Cart    CheckoutService  AccountService   DiscountCodes, DeliveryPolicy,
 CartStore    |              |             PaymentGateway
              |              |
   ProductRepository  OrderRepository  CustomerRepository  AccountStore
              |              |              |                  |
              +--------------+------+-------+------------------+
                                    |
                           Database (SQLite)
```

The layers only talk downwards. The pages and the API never touch the
database. They ask `Shop`, which asks the services, which use the
repositories. It's like a restaurant: customers talk to waiters, waiters
talk to the kitchen, and only the kitchen opens the fridge.

The main ideas:

- **Base classes as plugs.** `ProductRepository`, `OrderRepository`,
  `CustomerRepository`, `AccountStore`, `Discount`, `DeliveryPolicy` and
  `PaymentGateway` each say what a piece must do. The memory and SQLite
  stores pass the same tests, and a real payment company could replace
  the fake one without the checkout changing.
- **Values that check themselves.** `Money`, `Product`, `Customer`,
  `Address` and `Order` can't be made with bad values, and can't be
  changed once made.
- **Everything passed in.** The checkout is given its stores, payment
  company, clock and transaction, so tests can hand it fakes.
- **All or nothing.** Paying, taking stock and saving the order happen in
  one transaction.
- **Never trust what comes in.** The cart is re-checked at checkout,
  unknown JSON fields are refused, SQL uses placeholders, and HTML is
  escaped.

## Tests

```bash
pytest            # 261 tests
pytest --cov      # 100% line and branch coverage
```

- **Every store is tested twice:** once in memory and once in SQLite.
- **API tests** use FastAPI's `TestClient` with a fresh shop in memory,
  so each test starts clean.
- **Page tests** post real forms and check the HTML, including that
  `<script>` in a product name is escaped.
- **`test_end_to_end.py`** goes through the shop like real people, with
  a real database file: a guest shops on the website with a discount
  code; an admin changes a price and adds a product, a customer buys
  them, the admin ships it and the customer can no longer cancel; then
  the shop is "restarted" to check orders, accounts and stock are kept
  and carts aren't.
- Password hashing uses 1,000 rounds in tests (600,000 in the real shop),
  so the tests stay quick.
- The tests never go online and no real money moves. The build fails if
  coverage drops below 95%.

## What I learned this week

- **How the layers of a full-stack app fit together**: pages and API on
  top, a service layer with the rules, and the database at the bottom.
- **Never trust the cart.** Prices and stock can change between adding
  something and paying for it, so checkout looks everything up again.
- **Transactions**, and why paying, taking stock and saving the order
  must all happen or none of them.
- **Race conditions:** two people buying the last tent at once, and how a
  lock or a transaction stops both getting it.
- **One set of rules, two ways in.** The API and the web pages share the
  same `Shop`, so they can never disagree.
- **Small security details add up:** hashed passwords and tokens, the
  same answer for a wrong email and a wrong password, 404 instead of 403
  for other people's orders, HttpOnly and SameSite cookies, escaping HTML.
- **Look at the real thing.** Opening the pages in a browser showed
  problems the tests couldn't, like an address box with no label.
- **Check your own sums.** Twice a test's hand-worked number was wrong,
  not the code. One had forgotten the £3.99 delivery.

## Project layout

```
shop/
  money.py        Money in whole pennies
  products.py     Product, and where products are kept
  cart.py         the shopping cart
  customers.py    Customer, Address, and where customers are kept
  database.py     the SQLite connection, migrations and transactions
  sqlite_store.py products, customers, orders and accounts saved in SQLite
  sample_data.py  12 made up products for demos
  discounts.py    discount codes
  delivery.py     delivery charges
  payments.py     taking payments and refunds
  orders.py       Order, its status, and where orders are kept
  checkout.py     turning a cart into a paid order, shipping and cancelling
  carts.py        shoppers' carts by id, while they browse
  settings.py     settings from the environment, and Shop, which joins it all up
  schemas.py      the JSON the API accepts and sends back
  api.py          the API endpoints for products, carts and orders
  accounts.py     passwords, log ins and admins
  accounts_api.py the API endpoints for accounts, my orders and admin
  errors.py       one shape for every error
  pages.py        the web pages for shoppers
  templates/      the HTML templates for the pages
  app.py          builds the FastAPI app
  main.py         the app the web server runs
  exceptions.py   the shop's own errors
tests/            one test file for each part, plus end to end tests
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
