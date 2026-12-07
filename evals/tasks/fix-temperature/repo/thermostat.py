from units import c_to_f

HOT_F = 86


def is_hot(celsius):
    return c_to_f(celsius) > HOT_F
