from prices import price_of, total


def receipt(items: list[str]) -> str:
    lines = [f"{item}: {price_of(item) or 0}" for item in items]
    lines.append(f"total: {total(items)}")
    return "\n".join(lines)
