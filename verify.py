"""
VERIFICATION ONLY - compares our from-scratch functions with library functions.
The PDF allows library functions to verify results, never inside the solution.
Nothing in stego/ imports numpy, math, wave, struct, random or hashlib.

    python verify.py            -> numeric checks (Milestone 1 + final project)
    python verify.py --plot     -> also saves verify_plots.png and verify_final_plots.png
                                   (needs matplotlib; the final checks need scipy)
"""
import sys
import math
import wave
import numpy as np

from stego.prng import pn_sequence
from stego.dsp import cross_correlation
from stego.mathx import my_sqrt, my_log10
from stego.core import embed, extract, bit_error_rate, crc16_ccitt, utf8_encode, utf8_decode
from stego.wavio import read_wav

ok = True


def check(name, passed, detail):
    global ok
    ok = ok and passed
    print(f"[{'PASS' if passed else 'FAIL'}] {name:28s} {detail}")


# 1) cross-correlation vs numpy.correlate
rng = np.random.default_rng(0)
x = rng.standard_normal(3000); ref = rng.standard_normal(400)
ours = np.array(cross_correlation(list(x), list(ref), 200))
lib = np.correlate(x, ref, mode="valid")[:201]
err = float(np.max(np.abs(ours - lib)))
check("cross-correlation", err < 1e-9, f"max |ours - numpy.correlate| = {err:.1e}")

# 2) PN sequence properties
a = np.array(pn_sequence("key1", 65536)); b = np.array(pn_sequence("key1", 65536))
c = np.array(pn_sequence("key2", 65536))
check("PN same key -> same seq", bool(np.array_equal(a, b)), "")
check("PN balance", abs(a.mean()) < 0.02, f"mean = {a.mean():+.4f} (ideal 0)")
ac = [float(np.sum(a[:-k] * a[k:]) / (len(a) - k)) for k in (1, 2, 3)]
check("PN autocorrelation", max(abs(v) for v in ac) < 0.02, f"lags 1..3 = {np.round(ac, 4)}")
cc = float(np.sum(a * c) / len(a))
check("PN key1 vs key2", abs(cc) < 0.02, f"cross-corr = {cc:+.4f} (ideal 0)")

# 3) our math vs math module
e1 = max(abs(my_sqrt(v) - math.sqrt(v)) / math.sqrt(v) for v in (1e-6, 0.3, 2, 12345.6))
e2 = max(abs(my_log10(v) - math.log10(v)) for v in (1e-6, 0.3, 2, 12345.6))
check("sqrt / log10", e1 < 1e-12 and e2 < 1e-12, f"rel err {e1:.1e}, {e2:.1e}")

# 4) CRC standard check value, UTF-8 vs Python's encoder
check("CRC-16 check value", crc16_ccitt(b"123456789") == 0x29B1, "0x29B1 expected")
t = "Hello مرحبا 123 😀"
check("UTF-8 encode/decode", utf8_encode(t) == list(t.encode("utf-8")) and utf8_decode(utf8_encode(t)) == t, "")

# 5) our WAV reader vs the wave module
ch, fs = read_wav("samples/clean_music.wav")
with wave.open("samples/clean_music.wav", "rb") as w:
    ref_w = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, w.getnchannels()) / 32768.0
err = float(np.max(np.abs(np.array(ch).T - ref_w)))
check("WAV reader", err == 0.0, f"max diff vs wave module = {err}")

# 6) end-to-end
msg = "Verification message 123"
stego, info = embed(ch, msg, "k")
r = extract(stego, "k")
ber = bit_error_rate(info["frame_bits"], r["bits"])
check("end-to-end", r["message"] == msg and ber == 0, f"recovered {r['message']!r}, BER = {ber}")


# ======================================================================
# FINAL PROJECT checks (robust version: stego/robust.py, new parts of dsp.py / mathx.py)
# ======================================================================
print("\n--- final project ---")
from scipy.signal import butter, sosfilt
from stego.mathx import my_sin, my_cos, my_tan, PI
from stego.dsp import butter_lowpass, iir_filter, prefilter, correlate_at
from stego.robust import (embed as embed_final, extract as extract_final, pn_chips,
                          SYNC_LEN, CHIP_LEN, CHIP_HOLD,
                          hamming74_encode, hamming74_decode, interleave, deinterleave)
from stego.core import to_mono
from final_app import lowpass_15k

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
check("pre-filter x[n]-x[n-2]", float(np.max(np.abs(np.array(prefilter(list(x))) - lib))) == 0.0, "same as numpy")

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
chf, fs = read_wav("samples/song_100s.wav")
msg = "Final verification message 123"
stegof, infof = embed_final(chf, msg, "k")
snr_lib = 10 * np.log10(np.sum(np.array(chf) ** 2) / np.sum((np.array(stegof) - np.array(chf)) ** 2))
check("SNR > 35 dB", snr_lib > 35 and abs(snr_lib - infof["snr_db"]) < 1e-6,
      f"numpy {snr_lib:.2f} dB = ours {infof['snr_db']:.2f} dB")
rf = extract_final(stegof, "k")
check("end-to-end (blind)", rf["message"] == msg, f"recovered {rf['message']!r}")
r2 = extract_final(lowpass_15k(stegof, fs), "k")
ber = bit_error_rate(infof["payload_bits"], r2["payload_bits"])
check("after low-pass 15 kHz", r2["message"] == msg and ber < 0.01, f"message BER = {ber * 100:.2f}%")
check("wrong key", not extract_final(stegof, "wrong")["ok"], "no message")

print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")

if "--plot" in sys.argv:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(3, 1, figsize=(10, 9))
    ax[0].plot(r["sync_curve"]); ax[0].set_title("Sync cross-correlation (peak = start of message)")
    ax[0].set_xlabel("lag (samples)")
    corr = np.array(r["correlations"])
    ax[1].stem(corr[:80]); ax[1].axhline(0, color="k")
    ax[1].set_title("Per-bit correlation (above 0 = bit 1, below 0 = bit 0), first 80 bits")
    n = 4096
    clean0 = np.array(ch[0][:n]); st0 = np.array(stego[0][:n])
    ax[2].plot(clean0, label="clean"); ax[2].plot(st0 - clean0, label="hidden signal")
    ax[2].legend(); ax[2].set_title("Clean audio vs added hidden signal (first 4096 samples)")
    plt.tight_layout(); plt.savefig("verify_plots.png", dpi=110)
    print("saved verify_plots.png")

    # final project plots
    fig, ax = plt.subplots(3, 1, figsize=(10, 9))
    ax[0].plot(rf["sync_curve"]); ax[0].set_title("Sync cross-correlation (highest peak = start of message)")
    ax[0].set_xlabel("lag (samples)")
    y = prefilter(to_mono(stegof)); u = prefilter(pn_chips("k", 80 * CHIP_LEN, "data", CHIP_HOLD))
    corr = [correlate_at(y, u[k * CHIP_LEN:(k + 1) * CHIP_LEN], rf["offset"] + SYNC_LEN + k * CHIP_LEN)
            for k in range(80)]
    ax[1].stem(corr); ax[1].axhline(0, color="k")
    ax[1].set_title("Per-bit correlation (above 0 = bit 1, below 0 = bit 0), first 80 coded bits")
    n = 4096
    c0 = np.array(chf[0][:n]); s0 = np.array(stegof[0][:n])
    ax[2].plot(c0, label="clean"); ax[2].plot(s0 - c0, label="hidden signal")
    ax[2].legend(); ax[2].set_title("Clean audio vs added hidden signal (first 4096 samples)")
    plt.tight_layout(); plt.savefig("verify_final_plots.png", dpi=110)
    print("saved verify_final_plots.png")


sys.exit(0 if ok else 1)
