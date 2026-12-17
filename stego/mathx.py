"""
Basic math written from scratch (no math / numpy).

my_abs, my_sqrt (Newton's method), my_ln / my_log10 (series),
my_round, my_clip
"""


def my_abs(x):
    return -x if x < 0 else x


def my_sqrt(x):
    """Square root by Newton's method:  g_new = (g + x/g) / 2"""
    if x <= 0:
        return 0.0
    g = x if x >= 1.0 else 1.0          # starting guess
    for _ in range(100):
        new_g = 0.5 * (g + x / g)
        if my_abs(new_g - g) <= 1e-15 * new_g:
            return new_g
        g = new_g
    return g


def my_ln(x):
    """Natural log.
    1) bring x into [1, 2) by dividing / multiplying by 2:  x = m * 2^k
    2) ln(m) = 2 * (z + z^3/3 + z^5/5 + ...)  with  z = (m-1)/(m+1)
    3) ln(x) = ln(m) + k * ln(2)"""
    if x <= 0:
        raise ValueError("ln of non-positive number")
    k = 0
    while x >= 2.0:
        x /= 2.0
        k += 1
    while x < 1.0:
        x *= 2.0
        k -= 1
    return _ln_series(x) + k * _LN2


def _ln_series(m):
    z = (m - 1.0) / (m + 1.0)
    z2 = z * z
    term = z
    total = 0.0
    n = 1
    while True:
        add = term / n
        total += add
        if my_abs(add) < 1e-17:
            break
        term *= z2
        n += 2
    return 2.0 * total


_LN2 = _ln_series(2.0)
_LN10 = None


def my_log10(x):
    global _LN10
    if _LN10 is None:
        _LN10 = my_ln(10.0)
    return my_ln(x) / _LN10


def my_round(x):
    """Round to nearest integer (halves away from zero)."""
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def my_clip(x, lo, hi):
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x
