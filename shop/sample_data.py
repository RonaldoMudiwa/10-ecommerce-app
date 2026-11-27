"""Made up products, so the shop has something on its shelves for demos.

None of these are real products or real prices.
"""

from __future__ import annotations

from .money import Money
from .products import Product, ProductRepository

# sku, name, price in pounds, category, stock, description
_ROWS = [
    ("TENT-2P", "Two Person Tent", "89.99", "Camping", 12,
     "Light dome tent that sleeps two and packs down small"),
    ("TENT-4P", "Family Tent", "249.00", "Camping", 4,
     "Four person tent with two bedrooms and a porch"),
    ("BAG-3S", "Three Season Sleeping Bag", "59.50", "Camping", 15,
     "Warm down to about 0C, good for spring to autumn"),
    ("STOVE-1", "Camping Stove", "34.99", "Camping", 20,
     "Small gas stove that boils a litre of water in four minutes"),
    ("BOOT-W", "Waterproof Walking Boots", "119.00", "Footwear", 8,
     "Leather boots with a waterproof lining and a grippy sole"),
    ("SHOE-T", "Trail Running Shoes", "84.00", "Footwear", 10,
     "Light shoes for running on muddy paths"),
    ("JKT-RAIN", "Rain Jacket", "74.99", "Clothing", 14,
     "Packable waterproof jacket with a hood"),
    ("FLC-01", "Fleece Jumper", "29.99", "Clothing", 25,
     "Warm fleece to wear under a jacket"),
    ("SOCK-01", "Walking Socks", "7.50", "Clothing", 60,
     "Warm wool socks for long walks"),
    ("TORCH-H", "Head Torch", "19.99", "Accessories", 30,
     "Bright head torch with a red light mode"),
    ("BTL-1L", "Water Bottle", "12.00", "Accessories", 40,
     "One litre steel bottle that keeps drinks cold"),
    ("MAP-OS", "Folding Map Case", "9.99", "Accessories", 0,
     "Waterproof case for a map. Out of stock on purpose, to test that"),
]


def sample_products() -> list[Product]:
    return [Product(sku, name, Money.from_pounds(price), category, stock, description)
            for sku, name, price, category, stock, description in _ROWS]


def load_sample_products(products: ProductRepository) -> int:
    """Add the made up products that aren't there yet. Gives how many were added.

    Running it twice is safe: products already there are left alone, so
    their stock isn't reset.
    """
    added = 0
    for product in sample_products():
        if products.find(product.sku) is None:
            products.add(product)
            added += 1
    return added
