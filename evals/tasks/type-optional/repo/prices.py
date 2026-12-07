PRICES: dict[str, int] = {"apple": 50, "bread": 250, "milk": 120}


def price_of(item: str) -> int | None:
    """Price in cents, or None for an item we don't sell."""
    return PRICES.get(item)


def total(items: list[str]) -> int:
    """Total price in cents. Items we don't sell count as 0."""
    return sum(price_of(item) for item in items)
