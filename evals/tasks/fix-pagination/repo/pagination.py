def paginate(items, page, per_page):
    """Return the items on `page` (1-based), `per_page` items per page.

    A page past the end is empty.
    """
    start = page * per_page
    return items[start:start + per_page]


def page_count(total, per_page):
    """How many pages `total` items fill, `per_page` items per page."""
    return total // per_page
