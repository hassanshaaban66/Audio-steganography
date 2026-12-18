"""
VERIFICATION ONLY (final project) - checks the new from-scratch blocks against
library functions. Milestone 1 blocks are checked by verify.py.
Nothing in stego/ imports numpy, scipy, math, wave, struct, random or hashlib.

    python verify_final.py            -> numeric checks
    python verify_final.py --plot     -> also saves verify_final_plots.png (needs matplotlib)
"""
import sys
import math
import numpy as np
from scipy.signal import butter, sosfilt

from stego.trig import my_sin, my_cos, my_tan, PI
from stego.filters import butter_lowpass, iir_filter, prefilter
from stego.ecc import hamming74_encode, hamming74_decode, interleave, deinterleave
from stego.robust import embed, extract, pn_chips, SYNC_LEN, CHIP_LEN, CHIP_HOLD
from stego.core import bit_error_rate, to_mono
from stego.dsp import correlate_at
from stego.wavio import read_wav
from stego.attacks import lowpass_15k

ok = True


def check(name, passed, detail=""):
    global ok
    ok = ok and passed
    print(f"[{'PASS' if passed else 'FAIL'}] {name:28s} {detail}")


rng = np.random.default_rng(0)

# 1) trig vs math
e = max(max(abs(my_sin(v) - math.sin(v)), abs(my_cos(v) - math.cos(v))) for v in (-7, -1, 0.3, 2, 10))
check("pi / sin / cos / tan", abs(PI - math.pi) < 1e-14 and e < 1e-12
      and abs(my_tan(1.0686) - math.tan(1.0686)) < 1e-12, f"max err {e:.1e}")

# 2) Butterworth low-pass vs scipy.signal.butter + sosfilt
sig = rng.standard_normal(20000)
ours = np.array(iir_filter(list(sig), butter_lowpass(15000, 44100, 8)))
ref = sosfilt(butter(8, 15000, fs=44100, output="sos"), sig)
err = float(np.max(np.abs(ours - ref)))
check("Butterworth LPF 15 kHz", err < 1e-9, f"max |ours - scipy| = {err:.1e}")

# 3) pre-filter vs numpy
x = rng.standard_normal(1000)
lib = x.copy(); lib[2:] = x[2:] - x[:-2]
check("pre-filter x[n]-x[n-2]", float(np.max(np.abs(np.array(prefilter(list(x))) - lib))) == 0.0)

# 4) Hamming(7,4): fixes one wrong bit in every codeword; interleaver reversible
data = list(rng.integers(0, 2, 400))
code = hamming74_encode(data)
good = True
for pos in range(7):
    bad = list(code)
    for w in range(0, len(bad), 7):
        bad[w + pos] ^= 1
    dec, fixed = hamming74_decode(bad)
    good = good and dec == data and fixed == len(code) // 7
check("Hamming(7,4) + interleaver", good and deinterleave(interleave(code)) == code,
      "1 error per codeword fixed")

# 5) end-to-end, blind, SNR checked with numpy, and after the low-pass attack
ch, fs = read_wav("samples/song_100s.wav")
msg = "Final verification message 123"
stego, info = embed(ch, msg, "k")
snr_lib = 10 * np.log10(np.sum(np.array(ch) ** 2) / np.sum((np.array(stego) - np.array(ch)) ** 2))
check("SNR > 35 dB", snr_lib > 35 and abs(snr_lib - info["snr_db"]) < 1e-6,
      f"numpy {snr_lib:.2f} dB = ours {info['snr_db']:.2f} dB")
r = extract(stego, "k")
check("end-to-end (blind)", r["message"] == msg, f"recovered {r['message']!r}")
r2 = extract(lowpass_15k(stego, fs), "k")
ber = bit_error_rate(info["payload_bits"], r2["payload_bits"])
check("after low-pass 15 kHz", r2["message"] == msg and ber < 0.01, f"message BER = {ber * 100:.2f}%")
check("wrong key", not extract(stego, "wrong")["ok"], "no message")

print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")

if "--plot" in sys.argv:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(3, 1, figsize=(10, 9))
    ax[0].plot(r["sync_curve"]); ax[0].set_title("Sync cross-correlation (highest peak = start of message)")
    ax[0].set_xlabel("lag (samples)")
    y = prefilter(to_mono(stego)); u = prefilter(pn_chips("k", 80 * CHIP_LEN, "data", CHIP_HOLD))
    corr = [correlate_at(y, u[k * CHIP_LEN:(k + 1) * CHIP_LEN], r["offset"] + SYNC_LEN + k * CHIP_LEN)
            for k in range(80)]
    ax[1].stem(corr); ax[1].axhline(0, color="k")
    ax[1].set_title("Per-bit correlation (above 0 = bit 1, below 0 = bit 0), first 80 coded bits")
    n = 4096
    c0 = np.array(ch[0][:n]); s0 = np.array(stego[0][:n])
    ax[2].plot(c0, label="clean"); ax[2].plot(s0 - c0, label="hidden signal")
    ax[2].legend(); ax[2].set_title("Clean audio vs added hidden signal (first 4096 samples)")
    plt.tight_layout(); plt.savefig("verify_final_plots.png", dpi=110)
    print("saved verify_final_plots.png")

sys.exit(0 if ok else 1)
