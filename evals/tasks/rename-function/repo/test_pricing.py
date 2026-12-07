import unittest

from cart import Cart
from invoice import invoice_line
from pricing import calc_total


class PricingTest(unittest.TestCase):
    def test_calc_total(self):
        self.assertEqual(calc_total([1.0, 2.5], 0.1), 3.85)

    def test_cart(self):
        cart = Cart()
        cart.add(2)
        cart.add(3)
        self.assertEqual(cart.total(), 5)

    def test_invoice_line(self):
        self.assertEqual(invoice_line("Bo", [5, 5]), "Bo: 12.00")
