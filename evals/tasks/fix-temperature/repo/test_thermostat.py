import unittest

from thermostat import is_hot


class ThermostatTest(unittest.TestCase):
    def test_is_hot(self):
        self.assertTrue(is_hot(31))
        self.assertFalse(is_hot(29))
