"""
Filters for the final version - written from scratch.

  prefilter      : y[n] = x[n] - x[n-2]   (decoder pre-filter, band-pass around fs/4)
  find_peaks     : the K largest values of a correlation curve
  butter_lowpass : Butterworth low-pass design (bilinear transform)
  iir_filter     : run a cascade of 2nd-order sections (biquads)
"""
from .trig import my_sin, my_tan, PI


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
