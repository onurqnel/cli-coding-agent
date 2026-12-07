from db import Connection
from files import LogFile


def run_report(conn: Connection, log: LogFile) -> str:
    result = conn.query("SELECT 1")
    log.write(result)
    return result


def shutdown(conn: Connection, log: LogFile) -> None:
    log.write("shutting down")
    conn.close()
    log.close()
