from csvlite import parse, parse_all


def load_header(text):
    return parse(text.splitlines()[0])


def load_rows(text):
    return parse_all(text)[1:]
