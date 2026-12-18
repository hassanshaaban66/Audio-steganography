"""
DSP blocks  (CORE BLOCK 2: cross-correlation) - pure Python, no libraries.

  rms               : loudness of a block
  whiten            : y[n] = x[n] - x[n-1]   (high-pass pre-whitening)
  correlate_at      : sum_n x[lag+n] * ref[n]        (one lag)
  cross_correlation : r[l] = sum_n x[l+n] * ref[n]   (all lags 0..max_lag)
  find_peak         : position of the largest |r| and a confidence score

Final project additions (at the end of this file):
  prefilter         : y[n] = x[n] - x[n-2]   (decoder pre-filter, band-pass around fs/4)
  find_peaks        : the K largest values of a correlation curve
  butter_lowpass    : Butterworth low-pass design (bilinear transform)
  iir_filter        : run a cascade of 2nd-order sections (biquads)
"""
from .mathx import my_abs, my_sqrt, my_sin, my_tan, PI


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


# ================================================================ final project filters
def prefilter(x):
    """y[n] = x[n] - x[n-2]

    Music has most of its energy at low frequencies, which would drown the
    correlation. This filter has zeros at 0 Hz and at fs/2 and passes the
    middle band (peak at fs/4 = 11 kHz), where our PN code has its energy.
    It also ignores the top band that MP3 and the 15 kHz low-pass destroy."""
    y = [0.0] * len(x)
    for n in range(len(x)):
        if n >= 2:
            y[n] = x[n] - x[n - 2]
        else:
            y[n] = x[n]
    return y


def find_peaks(r, k):
    """Indices of the k largest values of r (largest first)."""
    chosen = []
    for _ in range(k):
        best_i = -1
        best_v = None
        for i in range(len(r)):
            if i in chosen:
                continue
            if best_v is None or r[i] > best_v:
                best_v = r[i]
                best_i = i
        if best_i < 0:
            break
        chosen.append(best_i)
    return chosen


def butter_lowpass(fc, fs, order=8):
    """Digital Butterworth low-pass filter, designed from scratch.

    Each pair of analog Butterworth poles gives one 2nd-order section with
        Q_k = 1 / (2 sin((2k-1) pi / (2*order)))      k = 1 .. order/2
    The bilinear transform (with pre-warping, K = tan(pi*fc/fs)) maps it to
        H(z) = (b0 + b1 z^-1 + b2 z^-2) / (1 + a1 z^-1 + a2 z^-2)
    Returns a list of sections (b0, b1, b2, a1, a2)."""
    if order % 2 != 0:
        raise ValueError("order must be even")
    K = my_tan(PI * fc / fs)
    K2 = K * K
    sections = []
    for k in range(1, order // 2 + 1):
        Q = 1.0 / (2.0 * my_sin((2 * k - 1) * PI / (2.0 * order)))
        D = 1.0 + K / Q + K2
        b0 = K2 / D
        sections.append((b0, 2.0 * b0, b0,
                         2.0 * (K2 - 1.0) / D,
                         (1.0 - K / Q + K2) / D))
    return sections


def iir_filter(x, sections):
    """Apply the biquad cascade (Direct Form I):
       y[n] = b0 x[n] + b1 x[n-1] + b2 x[n-2] - a1 y[n-1] - a2 y[n-2]"""
    y = x
    for (b0, b1, b2, a1, a2) in sections:
        out = [0.0] * len(y)
        x1 = x2 = y1 = y2 = 0.0
        for n in range(len(y)):
            x0 = y[n]
            y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            out[n] = y0
            x2 = x1
            x1 = x0
            y2 = y1
            y1 = y0
        y = out
    return y
