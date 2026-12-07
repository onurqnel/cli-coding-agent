import unittest

import csvlite
from loader import load_header, load_rows


class CsvTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(csvlite.parse(" a , b "), ["a", "b"])

    def test_parse_all_skips_blank_lines(self):
        self.assertEqual(csvlite.parse_all("a,b\n\nc,d"), [["a", "b"], ["c", "d"]])

    def test_reparse(self):
        self.assertEqual(csvlite.reparse([["a ", " b"]]), [["a", "b"]])

    def test_loader(self):
        text = "x,y\n1,2\n"
        self.assertEqual(load_header(text), ["x", "y"])
        self.assertEqual(load_rows(text), [["1", "2"]])
