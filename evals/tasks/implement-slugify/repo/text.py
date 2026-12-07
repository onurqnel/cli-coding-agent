def slugify(text):
    """Turn a title into a URL slug.

    Lowercase the text, replace every run of characters that aren't ASCII
    letters or digits with a single hyphen, and strip hyphens from both ends.

    >>> slugify("Hello, World!")
    'hello-world'
    >>> slugify("  Python 3.14 -- what's new?  ")
    'python-3-14-what-s-new'
    """
    raise NotImplementedError
