def format_report(title: str, rows: list[tuple[str, int]], width: int = 30) -> str:
    """A title line, then one line per row with the value right-aligned to `width`."""
    lines = [title, "=" * width]
    for name, value in rows:
        lines.append(f"{name}{value:>{width - len(name)}}")
    return "\n".join(lines)
