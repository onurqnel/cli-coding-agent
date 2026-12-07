import pricing


def invoice_line(customer, prices):
    return f"{customer}: {pricing.calc_total(prices, 0.2):.2f}"
