"""
Trigonometry written from scratch (no math module).

  PI     : Machin's formula  pi = 16 atan(1/5) - 4 atan(1/239)
  my_sin : Taylor series  x - x^3/3! + x^5/5! - ...
  my_cos : Taylor series  1 - x^2/2! + x^4/4! - ...
  my_tan : sin / cos
Used to design the Butterworth low-pass filter (stego/filters.py).
"""
from .mathx import my_abs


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
