class LogFile:
    def __init__(self, path):
        self.path = path
        self.lines = []
        self.closed = False

    def write(self, line):
        self.lines.append(line)

    def close(self):
        self.closed = True
