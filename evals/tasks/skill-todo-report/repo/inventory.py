STOCK = {"apple": 10, "bread": 0}


def remove(item, count):
    # TODO: handle negative stock
    STOCK[item] -= count
    return STOCK[item]
