import unittest

from app import run_report, shutdown
from db import Connection
from files import LogFile


class AppTest(unittest.TestCase):
    def test_shutdown_closes_both(self):
        conn, log = Connection("db://test"), LogFile("app.log")
        run_report(conn, log)
        shutdown(conn, log)
        self.assertFalse(conn.open)
        self.assertTrue(log.closed)

    def test_closed_connection_refuses_queries(self):
        conn = Connection("db://test")
        conn.close()
        with self.assertRaises(RuntimeError):
            conn.query("SELECT 1")
