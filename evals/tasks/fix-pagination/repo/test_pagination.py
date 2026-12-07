import unittest

from pagination import page_count, paginate


class PaginateTest(unittest.TestCase):
    def test_first_page(self):
        self.assertEqual(paginate([1, 2, 3, 4, 5], 1, 2), [1, 2])

    def test_last_page_can_be_partial(self):
        self.assertEqual(paginate([1, 2, 3, 4, 5], 3, 2), [5])

    def test_page_past_the_end_is_empty(self):
        self.assertEqual(paginate([1, 2, 3], 5, 2), [])

    def test_page_count_rounds_up(self):
        self.assertEqual(page_count(5, 2), 3)
        self.assertEqual(page_count(4, 2), 2)
        self.assertEqual(page_count(0, 2), 0)
