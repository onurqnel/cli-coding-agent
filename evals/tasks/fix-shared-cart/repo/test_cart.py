import unittest

from cart import Cart


class CartTest(unittest.TestCase):
    def test_add_and_total(self):
        cart = Cart()
        cart.add("apple", 50)
        cart.add("bread", 250)
        self.assertEqual(cart.total(), 300)

    def test_new_cart_is_empty(self):
        Cart().add("milk", 120)
        self.assertEqual(Cart().items, [])
