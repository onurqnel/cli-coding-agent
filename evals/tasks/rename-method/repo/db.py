class Connection:
    def __init__(self, url):
        self.url = url
        self.open = True

    def query(self, sql):
        if not self.open:
            raise RuntimeError("connection is closed")
        return f"result of {sql!r} from {self.url}"

    def close(self):
        self.open = False
