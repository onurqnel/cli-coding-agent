def parse(line):
    """Split one comma-separated line into stripped fields."""
    return [field.strip() for field in line.split(",")]


def parse_all(text):
    """Split every non-empty line of `text` into fields."""
    return [parse(line) for line in text.splitlines() if line.strip()]


def reparse(rows):
    """Join rows back into lines and split them again, normalising spacing."""
    return [parse(",".join(row)) for row in rows]
