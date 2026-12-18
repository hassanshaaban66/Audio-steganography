"""
Basic math written from scratch (no math / numpy).

my_abs, my_sqrt (Newton's method), my_ln / my_log10 (series),
my_round, my_clip
PI (Machin's formula), my_sin / my_cos (Taylor series), my_tan   [final project]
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


# ---------------------------------------------------------------- trigonometry
# (final project: used to design the Butterworth low-pass filter in dsp.py)
def _atan_series(x):
    """atan(x) = x - x^3/3 + x^5/5 - ...   (|x| small)"""
    total = 0.0
    term = x
    n = 1
    sign = 1.0
    while True:
        add = sign * term / n
        total += add
        if my_abs(add) < 1e-18:
            break
        term *= x * x
        n += 2
        sign = -sign
    return total


# pi by Machin's formula: pi = 16*atan(1/5) - 4*atan(1/239)
PI = 16.0 * _atan_series(1.0 / 5.0) - 4.0 * _atan_series(1.0 / 239.0)


def _reduce_angle(x):
    """Bring x into [-pi, pi]."""
    two_pi = 2.0 * PI
    k = int(x / two_pi)
    x -= k * two_pi
    if x > PI:
        x -= two_pi
    elif x < -PI:
        x += two_pi
    return x


def my_sin(x):
    """Taylor series: x - x^3/3! + x^5/5! - ..."""
    x = _reduce_angle(x)
    term = x
    total = x
    n = 1
    while my_abs(term) > 1e-18:
        term *= -x * x / ((n + 1) * (n + 2))
        total += term
        n += 2
    return total


def my_cos(x):
    """Taylor series: 1 - x^2/2! + x^4/4! - ..."""
    x = _reduce_angle(x)
    term = 1.0
    total = 1.0
    n = 0
    while my_abs(term) > 1e-18:
        term *= -x * x / ((n + 1) * (n + 2))
        total += term
        n += 2
    return total


def my_tan(x):
    return my_sin(x) / my_cos(x)
