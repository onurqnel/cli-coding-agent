import unittest

from weather import describe


class WeatherTest(unittest.TestCase):
    def test_describe(self):
        self.assertEqual(describe("Oslo", 0), "Oslo: 32°F")
        self.assertEqual(describe("Cairo", 35), "Cairo: 95°F")
