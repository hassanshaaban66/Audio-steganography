"""
DSP blocks  (CORE BLOCK 2: cross-correlation) - pure Python, no libraries.

  rms               : loudness of a block
  whiten            : y[n] = x[n] - x[n-1]   (high-pass pre-whitening)
  correlate_at      : sum_n x[lag+n] * ref[n]        (one lag)
  cross_correlation : r[l] = sum_n x[l+n] * ref[n]   (all lags 0..max_lag)
  find_peak         : position of the largest |r| and a confidence score
"""
from .mathx import my_abs, my_sqrt


def rms(x, start, end):
    """Root-mean-square of x[start:end]."""
    if end > len(x):
        end = len(x)
    n = end - start
    if n <= 0:
        return 0.0
    total = 0.0
    for i in range(start, end):
        total += x[i] * x[i]
    return my_sqrt(total / n)


def whiten(x):
    """First-difference filter. Removes the strong low frequencies of the
    music while the white PN code keeps its energy."""
    y = [0.0] * len(x)
    if len(x) == 0:
        return y
    y[0] = x[0]
    for n in range(1, len(x)):
        y[n] = x[n] - x[n - 1]
    return y


def correlate_at(x, ref, lag):
    """Correlation at one lag: multiply sample by chip and add up."""
    total = 0.0
    n_x = len(x)
    for n in range(len(ref)):
        i = lag + n
        if i >= n_x:
            break
        total += x[i] * ref[n]
    return total


def cross_correlation(x, ref, max_lag):
    """r[l] = sum_{n=0}^{N-1} x[l+n] * ref[n]   for l = 0 .. max_lag"""
    N = len(ref)
    if max_lag > len(x) - N:
        max_lag = len(x) - N
    r = []
    for lag in range(max_lag + 1):
        total = 0.0
        for n in range(N):
            total += x[lag + n] * ref[n]
        r.append(total)
    return r


def find_peak(r):
    """Return (index of the largest |r|, confidence).
    confidence = how many standard deviations the peak is above the mean."""
    if len(r) == 0:
        return 0, 0.0
    best_i = 0
    best_v = my_abs(r[0])
    total = 0.0
    for i in range(len(r)):
        v = my_abs(r[i])
        total += v
        if v > best_v:
            best_v = v
            best_i = i
    mean = total / len(r)
    var = 0.0
    for i in range(len(r)):
        d = my_abs(r[i]) - mean
        var += d * d
    std = my_sqrt(var / len(r)) + 1e-12
    return best_i, (best_v - mean) / std
