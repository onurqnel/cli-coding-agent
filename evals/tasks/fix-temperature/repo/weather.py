from units import c_to_f


def describe(city, celsius):
    return f"{city}: {c_to_f(celsius):.0f}°F"
