from decimal import Decimal


def to_cents(amount):
    return int(Decimal(str(amount)) * 100)


def round_price(amount):
    # TODO: round half to even
    return round(amount, 2)


def convert(amount, rate):
    # TODO: cache exchange rates
    return amount * rate
